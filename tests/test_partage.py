"""Les réglages passent d'un ordinateur à un autre dans un fichier, sans rien dire des documents ni de l'ordinateur."""

import json

import pytest
from conftest import traiter
from test_serveur import appel, s  # noqa: F401 (« s » est le serveur d'essai)

from tiroir.base import DEFAUTS

MODELE = {"elements": ["emetteur", "date", "texte:compta"], "separateur": " - ", "espaces": " ", "format_date": "JJ-MM-AAAA", "dossiers": ["annee", "texte:Achats"]}


def regler_tout(s, tmp_path):
    bons = [
        appel(s, "PUT", "/api/reglages", {
            "entree": str(tmp_path / "Scans de Paul"), "sortie": str(tmp_path / "Classement"), "modele": MODELE, "mes_noms": ["Menuiserie Exemple"], "alerte_jours": 15, "theme": "sombre",
            "frequence": {"mode": "semaine", "heure": "07:30", "jour": 2}, "ia": {"reponses": "courtes", "carte_graphique": False}, "coeurs": 1,
        }),
        appel(s, "POST", "/api/categories", {"nom": "Bon de sortie"}),
        appel(s, "PUT", "/api/messagerie", {"surveiller": "titres", "filtres": [{"titre": "^facture", "motif": True}]}),
    ]
    cle = bons[1][1]["cle"]
    bons.append(appel(s, "PUT", "/api/regles", {"regles": [{"nom": "Sorties", "si": {"nom": "sortie_*"}, "categorie": cle, "modele": MODELE, "frequence": {"mode": "jour", "heure": "06:00"}}]}))
    assert all(r.status == 200 for r, _ in bons), bons
    return cle


def exporter(s):
    r, b = appel(s, "GET", "/api/reglages.json")
    assert r.status == 200 and "Reglages-Tiroir_" in r.headers["Content-Disposition"]
    return b if isinstance(b, dict) else json.loads(b)


def charger(s, f, groupes=None):
    return appel(s, "POST", "/api/reglages/importer", {"contenu": f if isinstance(f, str) else json.dumps(f), "groupes": groupes})


def neuf(t):
    """Le même service, comme sur un autre ordinateur."""
    t.base.ecrire("DELETE FROM reglages")
    t.base.ecrire("DELETE FROM categories")


def test_le_fichier_ne_dit_rien_de_l_ordinateur_ni_des_documents(s, t, poser, tmp_path):  # noqa: F811
    poser("bail secret.pdf")
    traiter(t)
    regler_tout(s, tmp_path)
    t.base.regler(ia={**t.base.reglages()["ia"], "moteur": "local", "modele": "modele-de-paul.gguf"})
    texte = json.dumps(exporter(s), ensure_ascii=False)
    for secret in ("Scans de Paul", "Classement", "modele-de-paul", "bail secret", "coeurs", "carte_graphique", "passages", "actif\": true, \"client", tmp_path.name):
        assert secret not in texte, secret


def test_aller_retour_sur_un_autre_ordinateur(s, t, tmp_path):  # noqa: F811
    regler_tout(s, tmp_path)
    avant, f = t.base.reglages(), exporter(s)
    neuf(t)
    r, v = charger(s, f)
    lignes = {g["cle"]: g["detail"] for g in v["groupes"]}
    assert r.status == 200 and set(lignes) == {"nom", "regles", "categories", "messagerie", "mes_noms", "rythme", "assistant", "affichage"}
    assert lignes["regles"] == "Sorties" and lignes["categories"] == "Bon de sortie" and lignes["rythme"] == "Chaque mercredi à 07:30, alerte à l'arrivée d'un devis ou d'une facture, 15 jours avant une échéance et si une source se déconnecte"
    assert "Fournisseur A - 15-12-2026 - compta.pdf" in lignes["nom"]
    assert t.base.reglages() == DEFAUTS and "bon-de-sortie" not in t.base.categories.toutes()  # lire ne change rien
    assert charger(s, f, list(lignes))[0].status == 200
    apres = t.base.reglages()
    for c in ("modele", "mes_noms", "alerte_jours", "theme", "frequence"):
        assert apres[c] == avant[c], c
    assert apres["ia"]["reponses"] == "courtes" and apres["ia"]["carte_graphique"] and apres["coeurs"] == 0 and apres["entree"] == ""
    assert apres["messagerie"] == avant["messagerie"] and not apres["messagerie"]["actif"]
    regle = apres["regles"][0]
    assert regle["categorie"] in t.base.categories.toutes() and {**regle, "id": 0} == {**avant["regles"][0], "id": 0}
    assert apres["passages"][str(regle["id"])]  # la règle du matin attend demain matin


def test_rien_n_est_perdu_ni_ajoute_deux_fois(s, t, tmp_path):  # noqa: F811
    regler_tout(s, tmp_path)
    f = exporter(s)
    neuf(t)
    appel(s, "POST", "/api/categories", {"nom": "Bons de sortie"})  # la même, au pluriel
    appel(s, "PUT", "/api/reglages", {"mes_noms": ["Cabinet Modèle"], "theme": "clair"})
    appel(s, "PUT", "/api/regles", {"regles": [{"nom": "La mienne", "si": {"extensions": ["dwg"]}}]})
    appel(s, "PUT", "/api/messagerie", {"surveiller": "expediteurs", "filtres": [{"expediteur": "@assureur.fr"}]})
    for _ in range(2):
        assert charger(s, f, ["regles", "messagerie", "mes_noms"])[0].status == 200
    r = t.base.reglages()
    assert [x["nom"] for x in r["regles"]] == ["La mienne", "Sorties"] and len({x["id"] for x in r["regles"]}) == 2
    assert r["mes_noms"] == ["Cabinet Modèle", "Menuiserie Exemple"] and r["theme"] == "clair"  # groupe non choisi
    assert r["messagerie"]["surveiller"] == "deux" and [(x["expediteur"], x["titre"]) for x in r["messagerie"]["filtres"]] == [("@assureur.fr", ""), ("", "^facture")]
    assert sum("ortie" in c["nom"] for c in t.base.categories.toutes().values()) == 1


@pytest.mark.parametrize("fichier", ["", "bonjour", "[]", "{}", '{"application": "Autre", "reglages": {}}', "[" * 5000])
def test_un_autre_fichier_est_refuse(s, fichier):  # noqa: F811
    r, v = charger(s, fichier)
    assert r.status == 400 and "n'est pas un fichier de réglages" in v["erreur"]


def test_date_du_fichier(s):  # noqa: F811
    f = {"application": "Tiroir", "format": 1, "reglages": {"mes_noms": ["Menuiserie Exemple"]}}
    for d, attendu in (("2026-12-30T10:00:00", "2026-12-30"), ("hier", ""), (3, ""), (None, "")):
        assert charger(s, {**f, "date": d})[1]["date"] == attendu


def test_fichier_plus_recent(s):  # noqa: F811
    r, v = charger(s, {"application": "Tiroir", "format": 99, "reglages": {}})
    assert r.status == 400 and "Mettez Tiroir à jour" in v["erreur"]


@pytest.mark.parametrize("groupes", [
    {"nom": {"modele": {**MODELE, "dossiers": ["../.."]}}}, {"nom": {"modele": {**MODELE, "separateur": "/"}}}, {"nom": {"modele": 3}}, {"nom": [1]},
    {"rythme": {"frequence": {"mode": "jour", "heure": "99:00"}}}, {"rythme": {"alerte_jours": "beaucoup"}}, {"affichage": {"theme": "<script>"}}, {"affichage": {"theme": ["clair"]}},
    {"regles": [{"nom": "Piège", "si": {"extensions": ["exe"]}}]}, {"regles": [{"nom": "Sans condition"}]}, {"regles": [3]}, {"regles": [{"nom": "x", "si": {"nom": "a", "type": "inconnue"}}]},
    {"regles": [{"nom": f"r{i}", "si": {"nom": str(i)}} for i in range(51)]}, {"messagerie": {"filtres": [{"titre": "(a+)+$", "motif": True}]}}, {"messagerie": {"filtres": 5}},
    {"messagerie": {"remonter": None}}, {"categories": [{"nom": "Sans clé"}]}, {"assistant": {"repos": {}}}, {"mes_noms": {"a": 1}},
])
def test_fichier_abime_ou_piege(s, t, groupes):  # noqa: F811
    """Un groupe douteux fait refuser tout le fichier : rien n'est changé à moitié."""
    neuf(t)
    f = {"application": "Tiroir", "format": 1, "reglages": {"mes_noms": ["Intrus"], "categories": [{"cle": "intrus", "nom": "Intrus"}], **groupes}}
    for voulus in (None, ["mes_noms", "categories", *groupes]):
        r, v = charger(s, f, voulus)
        assert r.status == 400 and v["erreur"], groupes
    assert t.base.reglages() == DEFAUTS and not any(c["nom"] == "Intrus" for c in t.base.categories.toutes().values())


def test_ce_qui_est_inconnu_ou_propre_a_l_ordinateur_est_ignore(s, t):  # noqa: F811
    neuf(t)
    f = {"application": "Tiroir", "format": 1, "reglages": {
        "dossiers": {"entree": "C:\\Windows"}, "nom": {"modele": {**MODELE, "dossiers": ["texte:..\\..\\Windows"]}, "entree": "C:\\Windows", "pret": True},
        "assistant": {"modele": "autre.gguf", "connectee": False, "reponses": "courtes"}, "messagerie": {"actif": True, "client": "outlook", "tous": True},
    }}
    assert charger(s, f, ["dossiers", "nom", "assistant", "messagerie"])[0].status == 200
    r = t.base.reglages()
    assert r["entree"] == "" and not r["pret"] and r["ia"]["modele"] == "" and r["ia"]["connectee"] and r["ia"]["reponses"] == "courtes"
    assert not r["messagerie"]["actif"] and r["messagerie"]["client"] == "" and r["messagerie"]["tous"]
    dossier = appel(s, "POST", "/api/apercu-nom", {})[1]["dossier"]
    assert ".." not in dossier and "\\" not in dossier and ":" not in dossier


# ---- noms affichés et dossiers ouverts


def test_ouvrir_les_dossiers_et_montrer_les_fichiers(s, t, poser, monkeypatch, tmp_path):  # noqa: F811
    ouverts = []
    monkeypatch.setattr("tiroir.systeme.ouvrir", lambda p: ouverts.append(str(p)))
    monkeypatch.setattr("tiroir.systeme.montrer", lambda p: ouverts.append(str(p)), raising=False)
    assert appel(s, "POST", "/api/ouvrir-dossier", {"lieu": "documents"})[0].status == 404  # rien n'est rangé
    poser("a.pdf")
    d = t.base.document(traiter(t)[0]["id"])
    for lieu in ("entree", "sortie"):
        assert appel(s, "POST", "/api/ouvrir-dossier", {"lieu": lieu})[0].status == 200
    assert ouverts == [t.base.reglages()["entree"], t.base.reglages()["sortie"]]
    if d["sortie"]:
        assert appel(s, "POST", "/api/ouvrir-dossier", {"lieu": "documents"})[0].status == 200
        assert ouverts[-1] == str(__import__("pathlib").Path(d["sortie"]).parent)
    assert appel(s, "POST", "/api/ouvrir-dossier", {"lieu": "C:\\Windows"})[0].status == 404
    for corps, attendu in (({}, d["sortie"] or d["chemin"]), ({"original": True}, d["chemin"])):
        assert appel(s, "POST", f"/api/documents/{d['id']}/montrer", corps)[0].status == 200
        assert ouverts[-1] == attendu


def test_choix_des_noms_affiches(s, t):  # noqa: F811
    assert appel(s, "PUT", "/api/reglages", {"noms": "origine"})[1]["reglages"]["noms"] == "origine"
    assert appel(s, "PUT", "/api/reglages", {"noms": "autre"})[0].status == 400
