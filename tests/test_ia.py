"""L'IA doit être prête sans que l'utilisateur ait quoi que ce soit à régler."""

import json

import pytest

from tiroir import ia as mod_ia
from tiroir.ia import Go, avis, besoin, classer


def m(nom, go, moteur="llamacpp", totale=16):
    t = int(go * Go)
    return {"moteur": moteur, "modele": nom, "nom": nom, "taille": t, "avis": avis(moteur, t, int(totale * Go))}


@pytest.mark.parametrize("totale, attendu", [
    (4, ["2b"]),               # petit PC : seulement le petit, en dernier recours
    (8, ["2b", "4b"]),         # le 4b tient mais serait lent
    (16, ["4b", "2b", "12b"]),
    (32, ["4b", "2b", "12b"]),  # le 12b tient en mémoire, mais sans carte graphique il serait trop lent
])
def test_le_modele_suit_la_taille_de_l_ordinateur(totale, attendu):
    assert [x["modele"] for x in classer([m("12b", 6.5, totale=totale), m("2b", 1.28, totale=totale), m("4b", 2.74, totale=totale)])] == attendu


@pytest.fixture
def pc(t, monkeypatch):
    """Ordinateur simulé : modèles présents et mémoire libre."""
    etat = {"modeles": [], "libre": 10 * Go}
    monkeypatch.setattr(t.ia, "modeles", lambda: etat["modeles"])
    monkeypatch.setattr(mod_ia.systeme, "memoire", lambda: {"totale": 16 * Go, "libre": etat["libre"]})
    return etat


def choisi(t):
    return t.base.reglages()["ia"]["modele"]


def test_connexion_sans_rien_demander(t, pc):
    t.ia.adapter()
    assert t.ia.etat()["etat"] == "absente" and not t.ia.disponible()
    pc["modeles"] = [m("2b", 1.28), m("4b", 2.74)]
    t.ia.adapter()
    assert t.ia.etat()["etat"] == "veille" and choisi(t) == "4b" and t.ia.memoire() == 0
    pc["modeles"] = []  # modèle supprimé : l'application continue sans IA
    t.ia.adapter()
    assert t.ia.etat()["etat"] == "absente"


def test_memoire_occupee_prend_un_modele_plus_petit(t, pc):
    pc["modeles"] = [m("2b", 1.28), m("4b", 2.74)]
    pc["libre"] = besoin(int(2 * Go))
    t.ia.adapter()
    assert choisi(t) == "2b"
    pc["libre"] = 10 * Go
    t.ia.adapter()
    assert choisi(t) == "4b"


def test_modele_trop_lourd_jamais_connecte_seul(t, pc):
    pc["modeles"] = [m("30b", 17)]
    t.ia.adapter()
    assert t.ia.etat()["etat"] == "absente"


def test_le_choix_de_l_utilisateur_est_respecte(t, pc):
    pc["modeles"] = [m("2b", 1.28), m("4b", 2.74)]
    t.ia.regler(auto=False, moteur="llamacpp", modele="2b")
    t.ia.adapter()
    assert choisi(t) == "2b"
    t.ia.regler(auto=True, connectee=False)
    t.ia.adapter()
    assert choisi(t) == "2b" and t.ia.etat()["etat"] == "deconnectee"


def test_reveil_avec_le_modele_qui_tient_en_memoire(t, pc, monkeypatch):
    """Au moment de démarrer le moteur, le choix est refait avec la mémoire réellement libre."""
    pc["modeles"] = [m("2b", 1.28), m("4b", 2.74)]
    t.ia.adapter()
    pc["libre"] = besoin(int(2 * Go))
    monkeypatch.setattr(t.ia, "executable", lambda: None)
    with pytest.raises(mod_ia.IaIndisponible):
        list(t.ia.flux([{"role": "user", "content": "x"}]))
    assert choisi(t) == "2b"


def test_ollama_absent_ne_ralentit_pas(t, monkeypatch):
    import time

    monkeypatch.setenv("OLLAMA_HOST", "127.0.0.1:9")
    debut = time.perf_counter()
    t.ia.modeles()
    assert time.perf_counter() - debut < 0.6


@pytest.mark.parametrize("lu, bon", [("704,56 €", 704.56), ("1 201,81", 1201.81), ("2617.30", 2617.3), (782.08, 782.08), (None, None), ("illisible", None)])
def test_montants_recopies_avec_leurs_centimes(t, monkeypatch, lu, bon):
    monkeypatch.setattr(t.ia, "flux", lambda *a, **k: iter([json.dumps({"total_ttc": lu})]))
    assert mod_ia.extraire(t.ia, "texte", ["total_ttc"], []) == {"total_ttc": bon}


@pytest.mark.parametrize("lu, bon", [("N° F2603", "F2603"), ("Facture n° TF/2026009", "TF/2026009"), ("F2603", "F2603"), ("NOTE-12", "NOTE-12")])
def test_numero_sans_son_intitule(t, monkeypatch, lu, bon):
    monkeypatch.setattr(t.ia, "flux", lambda *a, **k: iter([json.dumps({"numero": lu})]))
    assert mod_ia.extraire(t.ia, "texte", ["numero"], []) == {"numero": bon}
