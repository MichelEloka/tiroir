"""Catégories créées toutes seules, corrigées par l'utilisateur, et suivies partout : disque, recherche, assistant, exports."""

import json
import threading
from pathlib import Path

import pytest
from conftest import FACTURE, segs, traiter

from tiroir import assistant, regles, tableur
from tiroir.categories import Categories, feminin, pluriel, propre
from tiroir.serveur import Serveur
from test_serveur import appel
from test_traitement import brancher, fichiers  # noqa: F401

CONTRAT = segs("CONTRAT DE MAINTENANCE", "Entre Ascenseurs Imaginaires SAS et Société Modèle", "Le prestataire visite l'installation chaque mois.", "Chaque facture est payable à trente jours.", "Fait à Ville, le 3 février 2026")
MENU = segs("Cantine de l'Exemple", "Lundi : velouté de courge, poulet rôti", "Mardi : salade de lentilles, poisson")


@pytest.fixture
def s(t):
    srv = Serveur(t, "cle-secrete")
    threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
    yield srv
    srv.shutdown()
    srv.server_close()


def noms(t):
    return [c["pluriel"] for c in t.base.categories.toutes().values()]


def finir(t):
    while t._un_document():
        pass


@pytest.mark.parametrize("nom, attendu", [
    ("Contrat", "Contrats"), ("Bulletin de paie", "Bulletins de paie"), ("Relevé de compte", "Relevés de compte"), ("Avis d'imposition", "Avis d'imposition"), ("Tableau", "Tableaux"),
    ("Procès-verbal", "Procès-verbaux"), ("Compte rendu", "Comptes rendus"), ("CV", "CV"), ("E-mail", "E-mails"), ("Devis", "Devis"), ("État des lieux", "États des lieux"), ("Note interne", "Notes internes"),
])
def test_pluriel(nom, attendu):
    assert pluriel(nom) == attendu


def test_noms_et_genres():
    assert propre("  bon_de_commande. ") == "Bon de commande" and propre("???") == "" and propre("12") == ""
    assert feminin("Attestation") and feminin("Garantie") and not feminin("Contrat")


# ------------------------------------------------------------------ création automatique


def test_une_categorie_nait_avec_son_premier_document(t, poser, tmp_path):
    assert noms(t) == ["Factures", "Devis", "Courriers", "Avoirs", "Autres"]
    poser("a.pdf", CONTRAT)
    [d] = traiter(t)
    assert (d["type"], d["statut"], d["date_document"]) == ("contrat", "classe", "2026-02-03") and noms(t)[-2] == "Contrats"
    assert fichiers(tmp_path / "sortie")[0].startswith("Contrats/2026/2026-02-03_Contrat")
    assert "Nouvelle catégorie : Contrats" in [j["action"] for j in t.base.lire("SELECT * FROM journal")]
    poser("b.pdf", CONTRAT + segs("suite"))
    traiter(t)
    assert noms(t).count("Contrats") == 1


@pytest.mark.parametrize("propose, attendu", [
    ("menu", "Menu"), ("lettre de rappel", "Courrier"), ("Bulletin de salaire", "Bulletin de paie"), ("factures", "Facture"), ("contrat de travail", "Contrat"), ("compte-rendu", "Compte rendu"), ("CV", "CV"),
    ("document", None), ("document informatif", None), ("Divers", None), ("lettre 2026", "Courrier"), ("un nom beaucoup trop long pour un onglet", None), ("answer", None), ("", None), ("12", None),
])
def test_proposition_de_l_ia(t, propose, attendu):
    c = t.base.categories
    cle = c.adopter(propose)
    assert (cle and c.toutes()[cle]["nom"]) == attendu
    assert c.adopter(propose) == cle  # la deuxième fois, rien de nouveau


def test_l_ia_cree_la_categorie_et_le_petit_modele_non(t, poser, brancher):  # noqa: F811
    brancher({"type": "menu"})
    poser("a.pdf", MENU)
    [d] = traiter(t)
    assert (d["type"], d["statut"]) == ("menu", "classe") and d["date_document"] == d["date_fichier"][:10]
    t.base.regler(ia={**t.base.reglages()["ia"], "modele": "Qwen3.5-0.8B-Q8_0.gguf"})
    t.ia.dernier_usage = 0
    f = poser("b.pdf", segs("Goûter de fin d'année", "Tarte : 6 pommes, 80 g de sucre", "Cuire quarante minutes."))
    monde = {"type": "recette"}
    brancher(monde)
    t.base.regler(ia={**t.base.reglages()["ia"], "modele": "Qwen3.5-0.8B-Q8_0.gguf"})
    assert f.exists() and traiter(t)[1]["statut"] == "verifier" and "Recettes" not in noms(t)
    assert t.base.categories.adopter("contrat", inedite=False) == "contrat"


def test_le_format_suffit_sans_ia(t, poser, brancher):  # noqa: F811
    ia = brancher({"type": "planning"})
    poser("a.pptx", segs("Projet d'atelier", "Calendrier et budget"))
    poser("b.csv", segs("Client | Ville", "Atelier Fictif | Exempleville"))
    assert [d["type"] for d in traiter(t)] == ["presentation", "tableau"] and not ia.demandes


def test_date_du_titre(t, poser):
    poser("a.pdf", segs("Compte rendu de la réunion d'équipe du 12 mars 2026", "Présents : Camille, Alix", "Prochaine réunion le 9 avril 2026."))
    [d] = traiter(t)
    assert (d["type"], d["date_document"]) == ("compte-rendu", "2026-03-12")


def test_nombre_de_categories_limite(t):
    c = t.base.categories
    for n in range(40):
        c.adopter("Genre " + "abcdefghij"[n // 10] + "abcdefghij"[n % 10])
    assert len(c.toutes()) == 5 + 30
    assert c.creer("Voulue") == "voulue"  # l'utilisateur, lui, n'est pas limité


# ------------------------------------------------------------------ corrections de l'utilisateur


def test_deplacer_met_tout_a_jour(t, poser, tmp_path):
    poser("a.pdf", MENU)
    [d] = traiter(t)
    assert d["statut"] == "verifier"
    menus = t.base.categories.creer("Menus")
    assert t.deplacer([d["id"]], menus) == {"deplaces": 1, "a_verifier": 0}
    d = t.base.document(d["id"])
    assert d["statut"] == "classe" and fichiers(tmp_path / "sortie")[0].startswith("Menus/")
    assert d["emetteur"] is None, "un expéditeur seulement deviné ne doit pas être retenu"
    assert t.base.un("SELECT rowid FROM recherche WHERE recherche MATCH 'menus'")["rowid"] == d["id"]
    ev = list(assistant.repondre(t.base, t.ia, t.passages, "combien de menus ?", []))
    assert "1 menu" in "".join(e.get("texte", "") for e in ev), ev
    # le prochain au même titre y va tout seul
    poser("b.pdf", MENU + segs("Mercredi : quiche"))
    assert traiter(t)[1]["type"] == menus


def test_renommer_puis_supprimer(t, poser, tmp_path):
    poser("a.pdf", CONTRAT)
    [d] = traiter(t)
    assert t.changer_categorie("contrat", nom="Convention") == 1
    finir(t)
    [f] = fichiers(tmp_path / "sortie")
    assert f.startswith("Conventions/2026/2026-02-03_Convention") and noms(t)[-2] == "Conventions"
    assert t.base.un("SELECT rowid FROM recherche WHERE recherche MATCH 'conventions'")
    t.changer_categorie("contrat", vers="courrier")
    finir(t)
    [f] = fichiers(tmp_path / "sortie")
    assert f.startswith("Courriers/") and "Conventions" not in noms(t) and t.base.document(d["id"])["type"] == "courrier"
    assert not (tmp_path / "sortie/Conventions").exists()
    poser("b.pdf", CONTRAT + segs("suite"))  # ni les règles ni l'IA ne la recréent
    assert traiter(t)[1]["type"] == "courrier" and t.base.categories.adopter("contrat") == "courrier"
    assert t.base.categories.creer("Contrat") == "contrat"  # mais l'utilisateur peut la vouloir de nouveau


def test_categories_d_origine_protegees(t):
    c = t.base.categories
    for essai in (lambda: c.renommer("facture", "Note"), lambda: c.supprimer("autre", "facture"), lambda: c.creer("factures"), lambda: c.creer("  "), lambda: c.renommer("inconnue", "X y")):
        with pytest.raises(ValueError):
            essai()
    c.creer("Plan")
    with pytest.raises(ValueError):
        c.supprimer("plan", "inconnue")


def test_titre_contradictoire_oublie(t):
    c = t.base.categories
    c.apprendre("cantine de l exemple", "courrier")
    assert c.apprises() == {"cantine de l exemple": "courrier"}
    c.apprendre("cantine de l exemple", "autre")
    assert c.apprises() == {}


def test_une_facture_deplacee_perd_son_suivi_et_revient(t, poser):
    poser("a.pdf")
    [d] = traiter(t)
    t.deplacer([d["id"]], t.base.categories.creer("Archive"))
    assert t.base.document(d["id"])["suivi"] is None
    assert t.deplacer([d["id"]], "facture")["deplaces"] == 1
    assert t.base.document(d["id"])["suivi"] == "a_payer"


def test_oublier_efface_tout_sauf_l_original(t, poser, tmp_path):
    f = poser("a.pdf", CONTRAT)
    [d] = traiter(t)
    t.oublier(d["id"])
    assert f.exists() and fichiers(tmp_path / "sortie") == []
    for table, colonne in (("documents", "id"), ("passages", "document"), ("journal", "document"), ("recherche", "rowid")):
        assert not t.base.lire(f"SELECT * FROM {table} WHERE {colonne}=?", d["id"]), table
    assert not t.base.lire("SELECT rowid FROM passages_mots WHERE passages_mots MATCH 'prestataire'")
    assert traiter(t) == []  # il n'est pas repris au passage suivant


def test_export_avec_le_nom_de_la_categorie(t, poser):
    poser("a.pdf", CONTRAT)
    import io
    import zipfile

    x = tableur.exporter(traiter(t), t.base.categories.toutes())
    assert "Contrat" in zipfile.ZipFile(io.BytesIO(x)).read("xl/worksheets/sheet1.xml").decode()


# ------------------------------------------------------------------ service


def test_routes(s, t, poser):
    poser("a.pdf", CONTRAT)
    poser("b.pdf", MENU)
    a, b = (d["id"] for d in traiter(t))
    e = appel(s, "GET", "/api/etat")[1]
    assert {"cle": "contrat", "pluriel": "Contrats"}.items() <= next(c for c in e["categories"] if c["cle"] == "contrat").items()
    r, v = appel(s, "POST", "/api/documents/deplacer", {"documents": [a, b], "nouvelle": "Vie du local"})
    assert r.status == 200 and v["deplaces"] == 2 and t.base.document(b)["type"] == "vie-du-local"
    assert len(appel(s, "GET", "/api/documents?type=vie-du-local")[1]["documents"]) == 2
    assert appel(s, "POST", "/api/categories", {"nom": "Vie du local"})[0].status == 400
    assert appel(s, "POST", "/api/categories/vie-du-local", {"nom": "Local"})[0].status == 200
    assert appel(s, "DELETE", "/api/categories/facture?vers=autre")[0].status == 400
    assert appel(s, "DELETE", "/api/categories/vie-du-local?vers=vie-du-local")[0].status == 400
    assert appel(s, "DELETE", "/api/categories/vie-du-local?vers=contrat")[0].status == 200
    finir(t)
    assert {t.base.document(i)["type"] for i in (a, b)} == {"contrat"}
    assert appel(s, "POST", "/api/documents/deplacer", {"documents": [a], "type": "inconnue"})[0].status == 400
    assert appel(s, "POST", "/api/documents/oublier", {"documents": [b]})[0].status == 200 and t.base.document(b) is None


def test_telecharger_un_document(s, t, poser):
    f = poser("a.pdf")
    [d] = traiter(t)
    r, octets = appel(s, "GET", f"/api/documents/{d['id']}/fichier")
    assert r.status == 200 and octets == f.read_bytes() and Path(d["sortie"]).name[:10] in r.headers["Content-Disposition"]


def test_document_complet(s, t, poser):
    poser("a.pdf", FACTURE)
    [d] = traiter(t)
    v = appel(s, "GET", f"/api/documents/{d['id']}")[1]
    assert v["mail"] is None and v["regle_nom"] is None and json.dumps(v)
    assert regles.TYPES[0] == v["type"] and isinstance(t.base.categories, Categories)
