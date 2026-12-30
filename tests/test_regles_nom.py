"""Règles de l'utilisateur : quels fichiers, quel nom, quel dossier, quand."""

from datetime import datetime, timedelta

import pytest
from conftest import segs, traiter

from tiroir import regles_nom
from test_categories import CONTRAT, finir, s  # noqa: F401
from test_serveur import appel
from test_traitement import fichiers

MODELE = {"elements": ["objet", "date"], "separateur": "_", "espaces": "-", "format_date": "AAAA-MM", "dossiers": ["texte:Énergie", "annee"]}


@pytest.fixture
def regler(t):
    def _regler(*regles):
        r = regles_nom.verifier(list(regles), t.base.categories.toutes())
        t.base.regler(regles=r)
        return r

    return _regler


def regle(**x):
    return {"nom": "Essai", "actif": True, **x}


@pytest.mark.parametrize("si, nom, oui", [
    ({"nom": "scan_*"}, "Scan_0012.pdf", True), ({"nom": "scan_*"}, "mon_scan_1.pdf", False), ({"nom": "facture, invoice"}, "ma Invoice 12.pdf", True), ({"nom": "été"}, "photos ete.zip", True),
    ({"extensions": ["PDF", "*.dwg"]}, "plan.DWG", True), ({"extensions": "pdf dwg"}, "plan.dxf", False), ({"nom": "plan", "extensions": ["dwg"]}, "notes.dwg", False), ({"nom": "plan-?.dwg"}, "plan-3.dwg", True),
])
def test_conditions_sur_le_fichier(si, nom, oui):
    r = regles_nom.verifier([regle(si=si)], {})
    assert (regles_nom.pour_fichier(r, nom) is not None) == oui


def test_regles_refusees(t):
    c = t.base.categories.toutes()
    for r, mot in ((regle(si={}), "condition"), (regle(si={"extensions": [".exe"]}), ".exe"), (regle(si={"nom": "a"}, categorie="inconnue"), "catégorie"),
                   (regle(si={"nom": "a"}, modele={**MODELE, "elements": []}), "élément"), (regle(si={"nom": "a"}, frequence={"mode": "jour", "heure": "25:00"}), "fréquence"), (regle(si={"extensions": ["a/b"]}), "a/b")):
        with pytest.raises(ValueError, match=mot):
            regles_nom.verifier([r], c)
    assert regles_nom.pour_fichier(regles_nom.verifier([regle(si={"nom": "*"})], c), "raccourci.lnk") is None  # jamais, même demandé par « * »
    assert regles_nom.verifier([regle(si={"texte": "x"}, frequence={"mode": "jour", "heure": "08:00"})], c)[0]["frequence"] is None  # il faut lire le fichier pour savoir


def test_nom_dossier_et_categorie_de_la_regle(t, poser, regler, tmp_path):
    t.base.categories.creer("Énergie")
    [r] = regler(regle(si={"type": "facture", "emetteur": "plomberie"}, categorie="energie", modele={**MODELE, "elements": ["emetteur", "date", "texte:chauffage"]}))
    poser("a.pdf")
    poser("b.pdf", CONTRAT)
    a, b = traiter(t)
    assert (a["type"], a["regle"], a["statut"]) == ("energie", r["id"], "classe") and b["regle"] is None
    assert "Énergie/2026/Plomberie-Imaginaire-SARL_2026-11_chauffage.pdf" in fichiers(tmp_path / "sortie")
    assert "règle « Essai »" in "".join(j["action"] for j in t.base.lire("SELECT action FROM journal"))


def test_format_inconnu_renomme_sans_etre_ouvert(t, poser, regler, tmp_path):
    lus = []
    t.lecteur.lire = lambda *a: lus.append(a)
    f = poser("Plan atelier.dwg")
    assert traiter(t) == []  # sans règle, Tiroir l'ignore
    regler(regle(si={"extensions": ["dwg"]}, categorie="autre", direct=True, modele={**MODELE, "elements": ["texte:Plan", "origine"], "dossiers": ["texte:Plans"]}))
    [d] = traiter(t)
    assert d["statut"] == "classe" and not lus and f.exists()
    assert fichiers(tmp_path / "sortie") == ["Plans/Plan_Plan-atelier.dwg"]


def test_fichier_non_lu_sans_categorie_ne_demande_rien(t, poser, regler, tmp_path):
    regler(regle(si={"extensions": ["zip"]}, modele={**MODELE, "elements": ["date", "origine"], "dossiers": []}))
    poser("archive.zip")
    [d] = traiter(t)
    assert (d["statut"], d["type"]) == ("classe", "autre") and fichiers(tmp_path / "sortie")[0].endswith("_archive.zip")


def test_une_regle_hebdomadaire_attend_son_jour(s, t, poser):  # noqa: F811
    poser("a.zip")
    demain = (datetime.now().weekday() + 1) % 7
    r = regle(si={"extensions": ["zip"]}, frequence={"mode": "semaine", "heure": "08:00", "jour": demain})
    [r] = appel(s, "PUT", "/api/regles", {"regles": [r]})[1]["regles"]
    assert not t._passage_du() and t.prochain.weekday() == demain
    r["frequence"] = {"mode": "continu", "heure": "08:00", "jour": 0}
    appel(s, "PUT", "/api/regles", {"regles": [r]})
    assert t.prochain <= datetime.now() + timedelta(minutes=1)


def test_direct_ne_demande_rien(t, poser, regler):
    flou = segs("Zorglub", "quelques mots sans titre")
    poser("a.pdf", flou)
    regler(regle(si={"nom": "vrac"}, direct=True))
    poser("vrac 1.pdf", flou + segs("autre"))
    assert [d["statut"] for d in traiter(t)] == ["verifier", "classe"]


def test_premiere_regle_active_gagne(t, poser, regler):
    a, b, c = regler(regle(si={"nom": "a"}, actif=False), regle(nom="B", si={"extensions": ["pdf"]}), regle(nom="C", si={"nom": "a"}))
    poser("a.pdf")
    assert traiter(t)[0]["regle"] == b["id"]


def test_chaque_regle_a_son_heure(t, poser, regler):
    t.base.regler(frequence={"mode": "manuel"})
    r, _ = regler(regle(si={"nom": "releve"}, frequence={"mode": "continu"}), regle(si={"nom": "archive"}, frequence={"mode": "semaine", "heure": "08:00", "jour": 0}))
    poser("releve 1.pdf")
    poser("autre.pdf", CONTRAT)
    assert t._passage_du() and r["id"] in t.dus and "dossier" not in t.dus
    t.base.regler(passages={str(x["id"]): datetime.now().isoformat() for x in t.base.reglages()["regles"]})
    assert not t._passage_du() and t.prochain <= datetime.now() + timedelta(minutes=1)
    assert t.analyser_dossier([r["id"]]) == 1
    finir(t)
    assert [d["origine"] for d in t.base.lire("SELECT origine FROM documents")] == ["releve 1.pdf"]
    assert t.nouveaux() == 1  # l'autre attend toujours
    assert t.analyser_dossier() == 1  # « Analyser maintenant » prend tout


def test_essai_et_application_aux_documents_deja_ranges(s, t, poser, tmp_path):  # noqa: F811
    poser("a.pdf")
    poser("b.pdf", CONTRAT)
    traiter(t)
    poser("c.pdf")
    r = regle(si={"emetteur": "plomberie"}, modele=MODELE)
    v = appel(s, "POST", "/api/regles/essai", {"regle": r})[1]
    assert v["ranges"] == 1 and v["attente"] == 0 and v["exemples"][0]["dossier"].startswith("Énergie") and v["exemples"][0]["avant"] == "a.pdf"
    assert appel(s, "POST", "/api/regles/essai", {"regle": regle(si={"nom": "c"})})[1]["fichiers"] == ["c.pdf"]
    assert appel(s, "PUT", "/api/regles", {"regles": [regle(si={})]})[0].status == 400
    [r] = appel(s, "PUT", "/api/regles", {"regles": [r]})[1]["regles"]
    assert not [f for f in fichiers(tmp_path / "sortie") if f.startswith("Énergie")]  # enregistrer une règle ne touche à rien
    assert appel(s, "POST", f"/api/regles/{r['id']}/appliquer", {})[1]["documents"] == 1
    finir(t)
    assert len([f for f in fichiers(tmp_path / "sortie") if f.startswith("Énergie/2026/")]) == 1 and len(fichiers(tmp_path / "sortie")) == 2


def test_supprimer_une_categorie_corrige_les_regles(t, regler):
    t.base.categories.creer("Plan")
    regler(regle(si={"type": "plan"}, categorie="plan"))
    t.changer_categorie("plan", vers="courrier")
    [r] = t.base.reglages()["regles"]
    assert (r["si"]["type"], r["categorie"]) == ("courrier", "courrier")
