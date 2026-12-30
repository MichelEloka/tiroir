"""Les conversations sont gardées, datées, classées, retrouvées, et oubliées quand on le demande."""

import json
import sqlite3
from datetime import date
from pathlib import Path

import pytest
from test_assistant import rempli  # noqa: F401
from test_passages import avec_modele, lettres  # noqa: F401

from tiroir import assistant
from tiroir.base import Base
from tiroir.conversations import ECHEC
from tiroir.regles import cle
from tiroir.traitement import Tiroir

J = date(2026, 12, 30)


def poser(t, question, conversation=None):
    ev = list(assistant.repondre(t.base, t.ia, t.passages, question, [], conversation))
    while t.passages.avancer():
        pass
    tete = next(e for e in ev if "sources" in e)
    return ev[0]["conversation"], "".join(e.get("texte", "") for e in ev), tete


def dater(t, conversation, jour):
    """Vieillit une conversation, comme si elle avait eu lieu ce jour-là."""
    for table, champs in (("messages", ["quand"]), ("souvenirs", ["quand"]), ("conversations", ["debut", "fin"])):
        for c in champs:
            t.base.ecrire(f"UPDATE {table} SET {c}=? || substr({c},11) WHERE {'id' if table == 'conversations' else 'conversation'}=?", jour, conversation)


@pytest.mark.parametrize("question, reste, periode", [
    ("De quoi avons-nous parlé hier ?", [], "hier"),
    ("Qu'est-ce que je t'avais demandé sur le bail ?", ["bail"], ""),
    ("Tu te souviens du code du copieur ?", ["code", "copieur"], ""),
    ("Que m'as-tu dit sur la facture de la plomberie en novembre ?", ["facture", "plomberie", "imaginaire", "sarl"], "en novembre 2026"),
])
def test_questions_sur_les_conversations(question, reste, periode):
    c = assistant.comprendre(question, ["Plomberie Imaginaire SARL"], J)
    assert (c["but"], c["reste"], c["periode"]) == ("conversation", reste, periode)


@pytest.mark.parametrize("question", ["Quel courrier demande un échange de compteur ?", "Que dit la mairie ?", "Quelle lettre parle d'une conversation téléphonique ?"])
def test_questions_sur_les_documents(question):
    assert assistant.comprendre(question, [], J)["but"] != "conversation"


@pytest.mark.parametrize("texte, attendu", [
    ("Retiens que le copieur est au bureau 12", "le copieur est au bureau 12"), ("Peux-tu noter que Mme Exemple part en mars ?", "Mme Exemple part en mars ?"),
    ("Note : code 4521", "code 4521"), ("Rappelle-toi qu'il faut relancer la mairie", "il faut relancer la mairie"),
    ("Quelle est la note du contrôle ?", None), ("Retiens-tu la caution ?", None),
])
def test_notes_reconnues(texte, attendu):
    m = assistant.NOTE.match(texte)
    assert (m and m[1].strip()) == attendu


def test_refus_de_l_ia_non_transmis():
    for r in ("Je ne trouve pas cette information dans vos documents.", "Le numéro n'est pas indiqué.", "Les documents ne mentionnent pas de parapluie."):
        assert ECHEC.search(f" {cle(r)} "), r
    for r in ("La garantie ne couvre pas le vol.", "La fibre sera interrompue le 19 janvier."):
        assert not ECHEC.search(f" {cle(r)} "), r


def test_conversation_gardee_et_classee(rempli):  # noqa: F811
    c, _, _ = poser(rempli, "Combien reste-t-il à payer ?")
    meme, _, _ = poser(rempli, "Quand auront lieu les travaux de voirie ?", c)
    autre, _, _ = poser(rempli, "Combien de courriers ?")
    assert meme == c != autre
    l = rempli.passages.conversations.lister()
    assert [(x["id"], x["titre"], x["questions"], x["sujet"]) for x in l] == [(autre, "Combien de courriers ?", 1, "courrier"), (c, "Combien reste-t-il à payer ?", 2, "facture")]
    assert all(x["debut"][:10] == date.today().isoformat() and "T" in x["fin"] for x in l)
    courrier = rempli.base.un("SELECT id FROM documents WHERE type='courrier'")["id"]
    assert {x["id"] for x in rempli.passages.conversations.lister(document=courrier)} == {c, autre}
    assert rempli.passages.conversations.lister("travaux de voirie")[0]["id"] == c


def test_retrouver_par_date_puis_oublier(rempli):  # noqa: F811
    hier = (date.today() - assistant.timedelta(days=1)).isoformat()
    c, _, _ = poser(rempli, "Quand auront lieu les travaux de voirie ?")
    dater(rempli, c, hier)
    poser(rempli, "Combien reste-t-il à payer ?")
    _, texte, tete = poser(rempli, "De quoi avons-nous parlé hier ?")
    assert tete["methode"] == "souvenir" and [s["question"] for s in tete["souvenirs"]] == ["Quand auront lieu les travaux de voirie ?"]
    assert assistant.jolie_date(hier) in texte
    assert rempli.base.un("SELECT COUNT(*) n FROM souvenirs WHERE question LIKE '%hier%'")["n"] == 0  # parler des conversations n'apprend rien
    rempli.passages.conversations.supprimer(c)
    assert "aucun échange hier" in poser(rempli, "De quoi avons-nous parlé hier ?")[1]
    assert not rempli.base.lire("SELECT 1 FROM messages WHERE conversation=?", c) and not rempli.base.lire("SELECT 1 FROM souvenirs_mots WHERE souvenirs_mots MATCH 'voirie'")
    rempli.passages.conversations.supprimer()
    assert [rempli.base.un(f"SELECT COUNT(*) n FROM {x}")["n"] for x in ("conversations", "messages", "souvenirs")] == [0, 0, 0]


def test_note_retrouvee_dans_une_autre_conversation(rempli):  # noqa: F811
    c, texte, _ = poser(rempli, "Retiens que le code du copieur est 4521")
    assert texte.startswith("C'est noté, le ") and rempli.passages.conversations.lister()[0]["sujet"] == "note"
    _, texte, tete = poser(rempli, "Quel est le code du copieur ?")
    assert "le code du copieur est 4521" in texte and tete["souvenirs"][0]["conversation"] == c


def test_l_ia_recoit_l_echange_date_mais_pas_les_anciens_totaux(rempli, monkeypatch):  # noqa: F811
    vus = []
    monkeypatch.setattr(rempli.ia, "flux", lambda m, **k: vus.append(m) or iter(["Les travaux de voirie ont lieu du 11 au 15 janvier." if "voirie" in m[-1]["content"].split("Question :")[-1] else "Une seule facture attend."]))
    rempli.base.regler(ia={"connectee": True, "auto": False, "moteur": "ollama", "modele": "essai"})
    c, _, _ = poser(rempli, "Quand auront lieu les travaux de voirie ?")
    dater(rempli, c, "2026-11-02")
    poser(rempli, "Combien reste-t-il à payer ?")
    _, _, tete = poser(rempli, "Les travaux de voirie finissent quand ?")
    envoi = vus[-2][-1]["content"]  # la suite de la réponse est demandée ensuite
    assert "Échange du 2 novembre 2026 à" in envoi and "du 11 au 15 janvier" in envoi and "reste à payer" not in envoi.lower()
    assert [m["role"] for m in vus[-2]] == ["system", "user"] and tete["souvenirs"][0]["conversation"] == c  # nouvelle conversation : pas de suite de l'autre
    assert all(s["genre"] in ("ia", "note") for s in tete["souvenirs"])


def test_messages_de_la_version_precedente(tmp_path):
    d = tmp_path / "donnees"
    d.mkdir()
    k = sqlite3.connect(d / "tiroir.db")
    k.executescript((Path(__file__).parent / "schema_1.sql").read_text("utf-8"))
    ancien = [("user", "Qui répare la chaudière ?", {}, "2026-12-01T09:00:00"), ("assistant", "Plomberie Imaginaire.", {"sources": [], "methode": "ia"}, "2026-12-01T09:00:09"),
              ("user", "Total de novembre", {}, "2026-12-02T10:00:00"), ("assistant", "120 €", {"sources": [], "methode": "calcul"}, "2026-12-02T10:00:01")]
    k.executemany("INSERT INTO messages(role,contenu,extra,quand) VALUES(?,?,?,?)", [(r, c, json.dumps(x), q) for r, c, x, q in ancien])
    k.commit(), k.close()
    for _ in range(2):  # une seule fois, même après un redémarrage
        t = Tiroir(d)
        assert [(c["titre"], c["fin"], c["questions"]) for c in t.passages.conversations.lister()] == [("Total de novembre", "2026-12-02T10:00:00", 1), ("Qui répare la chaudière ?", "2026-12-01T09:00:00", 1)]
        assert [(s["question"], s["genre"], s["utile"]) for s in t.base.lire("SELECT * FROM souvenirs ORDER BY id")] == [("Qui répare la chaudière ?", "ia", 1), ("Total de novembre", "calcul", 0)]
        t.arreter(), t.base.fermer()
    assert isinstance(t.base, Base)


@avec_modele
def test_note_retrouvee_par_le_sens(lettres):  # noqa: F811
    poser(lettres, "Retiens que la voiture de service est au garage")
    poser(lettres, "Retiens que le code de l'alarme change le 1er mars")
    for question, attendu in (("Où est le véhicule de l'entreprise ?", "voiture de service"), ("Quand faut-il un nouveau code pour l'alarme ?", "code de l'alarme")):
        assert attendu in poser(lettres, question)[2]["souvenirs"][0]["question"], question
    c, _, tete = poser(lettres, "Quand la fibre sera-t-elle interrompue ?")
    assert tete["souvenirs"] == []
    trouve = lettres.passages.conversations.retrouver("coupure d'internet")[0]
    assert trouve["conversation"] == c and ", page 1 : " in trouve["reponse"] and "19 janvier" in trouve["reponse"]
