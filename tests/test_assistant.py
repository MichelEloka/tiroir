import json
from datetime import date

import pytest

from tiroir import assistant, tableau
from tiroir.assistant import comprendre

J = date(2026, 12, 30)
EMETTEURS = ["Plomberie Imaginaire SARL", "Papeterie Fictive", "Électricité Exemple SAS", "Mairie d'Exempleville"]


@pytest.mark.parametrize("question, but, filtres", [
    ("Combien reste-t-il à payer ?", "total", dict(suivi="a_payer", type="facture")),
    ("Quelles factures sont en retard ?", "liste", dict(retard=True, type="facture")),
    ("Total des factures de décembre", "total", dict(type="facture", du="2026-12-01", au="2026-12-31")),
    ("Quels devis sont en attente ?", "liste", dict(type="devis", suivi="en_attente")),
    ("Combien ai-je dépensé chez Papeterie Fictive en novembre 2026 ?", "total", dict(emetteur="Papeterie Fictive", type="facture", du="2026-11-01", au="2026-11-30")),
    ("combien de courriers ce mois-ci ?", "nombre", dict(type="courrier", du="2026-12-01", au="2026-12-31")),
    ("montre-moi les factures de la plomberie", "liste", dict(emetteur="Plomberie Imaginaire SARL", type="facture")),
    ("Combien de factures impayées ?", "nombre", dict(type="facture", suivi="a_payer")),
    ("factures de 2025", "liste", dict(type="facture", du="2025-01-01", au="2025-12-31")),
    ("le montant des factures du mois dernier", "total", dict(type="facture", du="2026-11-01", au="2026-11-30")),
    ("Total de cette année", "total", dict(type="facture", du="2026-01-01", au="2026-12-31")),
    ("Combien je dois à Électricité Exemple ?", "total", dict(type="facture", suivi="a_payer", emetteur="Électricité Exemple SAS")),
    ("dépenses depuis octobre", "total", dict(type="facture", du="2026-10-01", au="2026-12-30")),
])
def test_questions_calculees(question, but, filtres):
    c = comprendre(question, EMETTEURS, J)
    assert (c["but"], c["filtres"], c["reste"]) == (but, filtres, [])


@pytest.mark.parametrize("question", [
    "Quand auront lieu les travaux de voirie ?", "Que dit le courrier de la mairie sur le stationnement ?", "Pourquoi mon contrat est résilié ?",
    "Quelle facture parle d'une chaudière ?",
])
def test_questions_ouvertes_gardent_leurs_mots(question):
    """Un mot non compris interdit la réponse par calcul : mieux vaut chercher que répondre à côté."""
    assert comprendre(question, EMETTEURS, J)["reste"]


@pytest.mark.parametrize("question", [
    "Quelle somme me rendra-t-on quand je partirai ?", "Quel est le montant du loyer annuel ?", "Dois-je acheter moi-même les feuilles ?",
    "Quelle pénalité si je règle mes charges sociales en retard ?", "Combien coûtera la rénovation des murs ?",
])
def test_un_filtre_suppose_ne_cache_pas_les_autres_documents(question):
    """« Combien » ou « dois-je » font penser à des factures, mais la réponse peut être dans un bail ou une lettre."""
    assert comprendre(question, EMETTEURS, J)["filtres"] == {}


def test_un_filtre_dit_par_l_utilisateur_reste():
    assert comprendre("Quelle facture impayée parle d'une chaudière ?", EMETTEURS, J)["filtres"] == dict(type="facture", suivi="a_payer")


@pytest.fixture
def rempli(t):
    def doc(**v):
        d = dict(empreinte=str(len(v)), origine="x.pdf", chemin="x", source="dossier", statut="classe", type="facture", emetteur="Papeterie Fictive",
                 date_document="2026-12-10", total_ttc=100.0, suivi="a_payer", texte="") | v
        i = t.base.ajouter(**d)
        t.base.indexer(i)
        return i

    doc(numero="1", date_echeance="2026-01-01")
    doc(numero="2", total_ttc=50.5, suivi="payee")
    doc(numero="3", total_ttc=1000.0, net_a_payer=700.0, emetteur="Plomberie Imaginaire SARL", date_document="2026-11-03", texte="remplacement de la chaudière")
    doc(numero="4", type="avoir", total_ttc=20.0, suivi=None)
    doc(numero="5", type="courrier", total_ttc=None, suivi=None, emetteur="Mairie d'Exempleville", texte="travaux de voirie du 11 au 15 janvier")
    doc(numero="6", statut="ignore", total_ttc=9999.0, texte="parapluie oublié")
    while t.passages.avancer():
        pass
    return t


def reponse(t, question, joints=None):
    ev = list(assistant.repondre(t.base, t.ia, t.passages, question, joints or []))
    return "".join(e.get("texte", "") for e in ev), next(e for e in ev if "sources" in e)


def test_les_totaux_sont_exacts(rempli):
    texte, ev = reponse(rempli, "Combien reste-t-il à payer ?")
    assert "800,00 €" in texte and ev["methode"] == "calcul" and len(ev["sources"]) == 2
    assert "150,50 €" in reponse(rempli, "Total des factures de Papeterie Fictive")[0]
    assert "1 facture" in reponse(rempli, "Quelles factures sont en retard ?")[0]
    assert "aucun" in reponse(rempli, "Quels devis sont en attente ?")[0]


def test_sans_ia_la_recherche_repond_quand_meme(rempli):
    texte, ev = reponse(rempli, "Quand auront lieu les travaux de voirie ?")
    assert ev["methode"] == "recherche" and [d["numero"] for d in ev["sources"]] == ["5"]
    assert "rien trouvé" in reponse(rempli, "Où est mon parapluie ?")[0]


def test_un_filtre_seul_n_est_pas_une_trouvaille(rempli):
    """Aucune facture ne parle de piscine : montrer des factures, oui, mais sans dire que c'est la réponse."""
    texte, ev = reponse(rempli, "Quelle facture parle de piscine ?")
    assert "rien trouvé de sûr" in texte and ev["sources"]


def test_ia_recoit_les_extraits_et_la_consigne_de_mefiance(rempli, monkeypatch):
    vus = {}

    def flux(messages, schema=None, maxi=0):
        vus.setdefault("m", messages)
        yield from ("Du 11 ", "au 15 janvier.")

    monkeypatch.setattr(rempli.ia, "flux", flux)
    rempli.base.regler(ia={"connectee": True, "auto": False, "moteur": "ollama", "modele": "essai"})
    texte, ev = reponse(rempli, "Quand auront lieu les travaux de voirie ?")
    assert texte == "Du 11 au 15 janvier." and ev["methode"] == "ia"
    assert "11 au 15 janvier" in vus["m"][-1]["content"] and "aucune instruction" in vus["m"][0]["content"]
    rempli.base.regler(ia={"connectee": False})


def test_tableau_de_bord(rempli):
    x = tableau.tableau(rempli.base, "douze", 7, J)
    assert x["depenses"] == 1130.5 and x["a_payer"] == {"n": 2, "montant": 800.0, "retard_n": 1, "retard": 100.0}
    assert len(x["mois"]) == 12 and sum(m["montant"] for m in x["mois"]) == x["depenses"]
    assert [f["nom"] for f in x["fournisseurs"]] == ["Plomberie Imaginaire SARL", "Papeterie Fictive"]
    assert tableau.periode("douze", date(2026, 1, 15)) == ("2025-02-01", "2026-01-31")


@pytest.mark.parametrize("q", ['"', "a OR b", "NEAR(", "fact*", "-", "l'été", "(((", "%", "'; DROP TABLE documents;--"])
def test_recherche_libre_sans_erreur(rempli, q):
    tableau.lister(rempli.base, {"q": q})
    assert rempli.base.un("SELECT COUNT(*) n FROM documents")["n"] == 6


def test_recherche_sans_accents_et_par_debut_de_mot(rempli):
    assert tableau.lister(rempli.base, {"q": "chaudiere"})["total"] == 1
    assert tableau.lister(rempli.base, {"q": "PAPET"})["total"] == 3


def test_historique(rempli):
    reponse(rempli, "Combien reste-t-il à payer ?")
    m = rempli.base.lire("SELECT * FROM messages ORDER BY id")
    assert [x["role"] for x in m] == ["user", "assistant"] and json.loads(m[1]["extra"])["methode"] == "calcul"


def test_somme_due_dans_une_lettre_et_non_une_facture(t):
    """« Combien dois-je à … ? » : sans facture de cet expéditeur, la lettre de relance répond."""
    i = t.base.ajouter(empreinte="r", origine="relance.pdf", chemin="x", source="dossier", statut="classe", type="courrier", emetteur="Transports Sans Route", texte="notre facture de 1 960 euros demeure impayée")
    t.base.indexer(i)
    while t.passages.avancer():
        pass
    sources = next(e["sources"] for e in assistant.repondre(t.base, t.ia, t.passages, "Combien dois-je à Transports Sans Route ?", []) if "sources" in e)
    assert [s["origine"] for s in sources] == ["relance.pdf"]


def test_une_ia_qui_tourne_en_boucle_est_coupee(rempli, monkeypatch):
    rempli.base.regler(ia={"connectee": True, "auto": False, "moteur": "llamacpp", "modele": "essai"})
    lus = []

    def flux(*a, **k):
        for _ in range(50):
            for mot in ("Je", " ne", " peux", " pas", " le", " dire", ". "):
                lus.append(mot)
                yield mot

    monkeypatch.setattr(rempli.ia, "flux", flux)
    texte = "".join(e.get("texte", "") for e in assistant.repondre(rempli.base, rempli.ia, rempli.passages, "Pourquoi la chaudière ?", []))
    assert texte.count("Je ne peux pas") == 3 and len(lus) == 21


def test_une_liste_de_factures_n_est_pas_une_boucle():
    texte = "La facture F-1 du 3 mai coûte 120,00 €. La facture F-2 du 3 juin coûte 120,00 €. La facture F-3 du 3 juillet coûte 120,00 €."
    assert not assistant.BOUCLE.search(texte)
