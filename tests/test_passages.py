import json
import time
from pathlib import Path

import pytest
from conftest import segs, traiter
from evaluer_recherche import LETTRES, ORDINAIRES, segments

from tiroir import assistant, systeme
from tiroir.lecture import Lecteur
from tiroir.passages import MAXI, Passages, decouper, racines

MODELE = systeme.racine() / "vecteurs"
avec_modele = pytest.mark.skipif(not (MODELE / "reseau.onnx").is_file(), reason="modèle absent : python scripts/preparer_vecteurs.py")


def test_decoupage_garde_tout_le_texte_et_sa_place():
    s = segments(*LETTRES["bail"])
    p = decouper(s)
    assert len(p) > 1 and all(len(x["texte"]) <= MAXI for x in p)
    assert {i for x in p for l in x["segments"] for i in l} == set(range(len(s)))
    for x in p:
        lignes = x["texte"].split("\n")
        assert len(lignes) == len(x["segments"]) and all(s[i]["t"] in t for t, l in zip(lignes, x["segments"]) for i in l)


def test_un_passage_ne_traverse_jamais_deux_pages():
    s = segs("Première page, avec assez de mots pour faire un passage", "Suite") + [x | {"p": 1} for x in segs("Seconde page, avec assez de mots aussi")]
    assert [(x["page"], x["segments"]) for x in decouper(s)] == [(0, [[0], [1]]), (1, [[2]])]


def test_decoupage_des_cas_limites():
    assert decouper([]) == [] and len(decouper(segs("Bref"))) == 1
    longue = decouper(segs("mot " * 500))
    assert len(longue) == 1  # une seule ligne interminable reste entière : le modèle la coupera


def test_racines():
    assert racines("Quelles sont les assurances du 12 janvier 2027 ?") == ["assuran", "janvi", "2027"]


def test_les_passages_suivent_la_vie_du_document(t, poser):
    poser("a.pdf", segs("Mairie d'Exempleville", "Objet : travaux de voirie dans la rue Inventée"))
    traiter(t)
    d = t.base.un("SELECT id FROM documents")["id"]
    assert [p["document"] for p in t.passages.chercher("travaux de voirie")] == [d]
    t.lecteur.contenu["a.pdf"] = segs("Mairie d'Exempleville", "Objet : inscription à la cantine")
    t.annuler(d), t.relancer(d), traiter(t)
    assert not t.passages.chercher("travaux de voirie") and t.passages.chercher("inscription cantine")
    t.ignorer(d)
    assert not t.passages.chercher("inscription cantine")
    assert t.base.un("SELECT COUNT(*) n FROM passages WHERE rang>=0")["n"] == 1


def test_les_documents_deja_lus_sont_appris_sans_relecture(t, poser):
    """Mise à jour depuis une version sans passages."""
    poser("a.pdf")
    traiter(t)
    t.base.ecrire("DELETE FROM passages"), t.base.ecrire("INSERT INTO passages_mots(passages_mots) VALUES('delete-all')")
    assert not t.passages.chercher("Plomberie Imaginaire")
    while t._un_document():
        pass
    assert t.passages.chercher("Plomberie Imaginaire")


def test_une_panne_du_modele_n_arrete_rien(t, poser):
    t.passages.panne = False
    poser("a.pdf")
    traiter(t)
    assert t.passages.panne and t.passages.chercher("Plomberie Imaginaire")


def test_l_assistant_n_attend_pas_la_fin_d_un_gros_lot():
    """Pendant l'OCR, la recherche attend un peu, une seule fois, puis se contente des mots."""
    lecteur = Lecteur()
    with lecteur.verrou:
        debut = time.perf_counter()
        assert not any(lecteur.demander({"chercher": "x"}, 5, patience=0.5)["ok"] for _ in range(4))
        assert time.perf_counter() - debut < 1.6
    assert lecteur.p is None


@pytest.fixture
def lettres(t):
    """Les lettres fictives, apprises avec le vrai modèle."""
    t.lecteur = Lecteur()
    t.passages = Passages(t.base, t.lecteur.demander, lambda: 2, MODELE)
    t.noms = {}
    for nom, x in LETTRES.items():
        s = segments(*x)
        i = t.base.ajouter(empreinte=nom, origine=nom, chemin=nom, source="essai", statut="classe", type="courrier", emetteur=x[0], date_document="2026-12-14",
                           segments=json.dumps(s), texte="\n".join(y["t"] for y in s))
        t.base.indexer(i)
        t.noms[i] = nom
    while t.passages.avancer():
        pass
    return t


@avec_modele
def test_recherche_par_le_sens(lettres):
    assert lettres.passages.etat() == {"passages": lettres.passages.etat()["passages"], "attente": 0, "souvenirs": 0, "sens": True, "resumes": 0, "a_resumer": lettres.passages.etat()["a_resumer"]}
    for question, attendu in [*ORDINAIRES, ("Est-ce que mes lunettes sont prises en charge ?", "mutuelle"), ("Quel salarié doit voir un docteur ?", "medecine")]:
        assert lettres.noms[lettres.passages.chercher(question)[0]["document"]] == attendu, question
    un = next(iter(lettres.noms))
    assert {p["document"] for p in lettres.passages.chercher("Qui a gagné le match ?", [un], mini=-1)} == {un}


@avec_modele
def test_l_assistant_montre_le_passage(lettres):
    ev = list(assistant.repondre(lettres.base, lettres.ia, lettres.passages, "Quand serons-nous privés d'internet ?", []))
    e = next(x for x in ev if "sources" in x)
    d = e["sources"][0]
    x, s = e["extraits"][d["id"]], json.loads(lettres.base.document(d["id"])["segments"])
    assert lettres.noms[d["id"]] == "telecom" and x["texte"].startswith("… ") and "Réseau Fantôme" not in x["texte"]  # l'en-tête est passé
    assert any("fibre sera interrompu le mardi 19 janvier" in s[i]["t"] for i in x["segments"]) and len(x["segments"]) == 2
    garde = json.loads(lettres.base.un("SELECT extra FROM messages ORDER BY id DESC")["extra"])
    assert garde["extraits"][str(d["id"])] == e["extraits"][d["id"]]


@avec_modele
def test_l_ia_ne_recoit_que_l_utile(lettres, monkeypatch):
    vus = []
    monkeypatch.setattr(lettres.ia, "flux", lambda m, **k: vus.append(m[-1]["content"]) or iter(["Oui."]))
    lettres.base.regler(ia={"connectee": True, "auto": False, "moteur": "ollama", "modele": "essai"})
    list(assistant.repondre(lettres.base, lettres.ia, lettres.passages, "Qui a reçu de la vaisselle cassée ?", []))
    assert "assiettes" in vus[0] and len(vus[0]) < assistant.BUDGET + 1500
    lettres.base.regler(ia={"connectee": False})


def test_les_textes_sont_appris_avant_l_ia(t, poser, monkeypatch):
    """L'IA peut mettre plusieurs minutes : l'assistant ne doit pas l'attendre pour connaître les documents."""
    ordre = []
    monkeypatch.setattr(t.ia, "disponible", lambda: True)
    monkeypatch.setattr(t.lecteur, "demander", lambda d, *a, **k: ordre.append("passages") or {"ok": True, "vecteurs": ["AAA="] * len(d["vecteurs"])})
    monkeypatch.setattr(t, "_completer", lambda i: ordre.append("ia") or t.base.changer(i, statut="verifier"))
    for n in "ab":
        poser(f"{n}.pdf", segs("Bonjour", f"Lettre {n} sans expéditeur"))
    t.analyser_dossier()
    assert t.passages.en_retard()
    while t._un_document():
        pass
    assert ordre == ["passages", "ia", "ia"] and not t.passages.en_retard()
