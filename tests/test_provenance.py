"""Nom du fichier, jour et heure : jamais perdus, toujours retrouvables, et donnés sans approximation."""

import os
from datetime import datetime
from email.message import EmailMessage

import pytest
from conftest import FACTURE, segs, traiter

from tiroir import assistant
from tiroir.assistant import provenance

COURRIER = segs("Mairie d'Exempleville", "Exempleville, le 14 décembre 2026", "Objet : travaux de voirie", "La rue Inventée sera fermée du 11 au 15 janvier.")


def demander(t, question, joints=()):
    ev = list(assistant.repondre(t.base, t.ia, t.passages, question, list(joints)))
    return "".join(e.get("texte", "") for e in ev), next(e for e in ev if "sources" in e)


@pytest.fixture
def deux(t, poser):
    f = poser("scan_0042.pdf", FACTURE)
    os.utime(f, (datetime(2026, 12, 28, 16, 32).timestamp(),) * 2)
    g = poser("scan_0043.pdf", COURRIER)
    os.utime(g, (datetime(2026, 12, 29, 9, 5).timestamp(),) * 2)
    traiter(t)
    for nom, recu in (("scan_0042.pdf", "2026-12-28T20:00:07"), ("scan_0043.pdf", "2026-12-29T14:05:30")):
        t.base.ecrire("UPDATE documents SET recu=? WHERE origine=?", recu, nom)
    for d in t.base.lire("SELECT id FROM documents WHERE statut='verifier'"):
        t.valider(d["id"], {})
    return t


def test_tout_est_garde(deux):
    d = deux.base.un("SELECT * FROM documents WHERE origine='scan_0042.pdf'")
    assert (d["date_fichier"], d["recu"], d["source"]) == ("2026-12-28T16:32:00", "2026-12-28T20:00:07", "dossier")
    p = provenance(d, deux.base.reglages())
    for x in ("reçu le 28 décembre 2026 à 20 h 00", "fichier créé le 28 décembre 2026 à 16 h 32", "« scan_0042.pdf »", "rangé dans "):
        assert x in p


@pytest.mark.parametrize("question", ["Que dit scan_0043.pdf ?", "que contient le fichier SCAN_0043 ?", "Combien coûte scan_0043.pdf ?"])
def test_recherche_par_nom_de_fichier(deux, question):
    assert [d["origine"] for d in demander(deux, question)[1]["sources"]] == ["scan_0043.pdf"]


def test_recherche_par_nom_de_classement(deux):
    nom = os.path.basename(deux.base.un("SELECT sortie FROM documents WHERE origine='scan_0042.pdf'")["sortie"])
    assert nom != "scan_0042.pdf"
    assert [d["origine"] for d in demander(deux, f"Résume {nom}")[1]["sources"]] == ["scan_0042.pdf"]


def test_fichier_inconnu(deux):
    texte, ev = demander(deux, "Que dit scan_9999.pdf ?")
    assert texte == "Je n'ai aucun fichier nommé « scan_9999.pdf »." and not ev["sources"]


@pytest.mark.parametrize("question, attendus", [
    ("documents reçus le 29 décembre 2026", ["scan_0043.pdf"]), ("documents reçus le 28/12/2026 à 20h", ["scan_0042.pdf"]),
    ("documents reçus le 28/12/2026 à 9h", []), ("documents scannés le 28 décembre 2026 entre 16h et 17h", ["scan_0042.pdf"]),
    ("documents reçus le 29 décembre 2026 à 14h05", ["scan_0043.pdf"]), ("factures du 4 novembre 2026", ["scan_0042.pdf"]),
    ("courriers reçus par e-mail", []),
])
def test_recherche_par_jour_et_heure(deux, question, attendus):
    texte, ev = demander(deux, question)
    assert [d["origine"] for d in ev["sources"]] == attendus and ev["methode"] == "calcul", texte


@pytest.mark.parametrize("question", ["Quand ai-je reçu scan_0043.pdf ?", "Quand ai-je reçu le courrier sur les travaux de voirie ?", "À quelle heure est arrivé le courrier de la mairie ?"])
def test_date_et_heure_exactes_sans_ia(deux, question):
    texte, ev = demander(deux, question)
    assert "reçu le 29 décembre 2026 à 14 h 05" in texte and "scan_0043.pdf" in texte and ev["methode"] == "calcul"


def test_le_dernier_n_en_donne_qu_un(deux):
    texte, ev = demander(deux, "Quand ai-je reçu le dernier document ?")
    assert [d["origine"] for d in ev["sources"]] == ["scan_0043.pdf"] and "14 h 05" in texte
    deux.base.ecrire("UPDATE documents SET type='courrier'")
    assert len(demander(deux, "Quand ai-je reçu le dernier courrier ?")[1]["sources"]) == 1


def test_ou_est_range(deux):
    texte, _ = demander(deux, "Où est rangée la facture de Plomberie Imaginaire ?")
    d = deux.base.un("SELECT sortie FROM documents WHERE origine='scan_0042.pdf'")
    assert os.path.basename(d["sortie"]) in texte and os.path.basename(os.path.dirname(d["sortie"])) in texte


def test_l_ia_recoit_la_source_complete(deux, monkeypatch):
    vus = []
    monkeypatch.setattr(deux.ia, "flux", lambda m, **k: vus.append(m) or iter(["Du 11 au 15 janvier."]))
    deux.base.regler(ia={"connectee": True, "auto": False, "moteur": "ollama", "modele": "essai"})
    demander(deux, "Pourquoi la rue Inventée sera-t-elle fermée ?")
    recu = vus[0][-1]["content"]
    for x in ("scan_0043.pdf", "reçu le 29 décembre 2026 à 14 h 05", "fichier créé le 29 décembre 2026 à 9 h 05", "daté du 14 décembre 2026", "[page 1]"):
        assert x in recu, x
    assert "nom du fichier" in vus[0][0]["content"]
    deux.base.regler(ia={"connectee": False})


def test_meme_nom_deux_jours_de_suite(t, tmp_path):
    """Beaucoup de scanners réutilisent le même nom : le jour départage."""
    ids = []
    for jour, contenu in ((28, FACTURE), (29, COURRIER)):
        f = tmp_path / f"d{jour}" / "scan.pdf"
        f.parent.mkdir()
        f.write_bytes(str(jour).encode() * 30)
        t.lecteur.contenu["scan.pdf"] = contenu
        ids += t.recevoir(f, "dossier")
        t.base.changer(ids[-1], recu=f"2026-12-{jour}T10:00:00")
        while t._un_document():
            pass
    assert {d["id"] for d in demander(t, "Que dit scan.pdf ?")[1]["sources"]} == set(ids)
    assert [d["id"] for d in demander(t, "Que dit le scan.pdf reçu le 28 décembre 2026 ?")[1]["sources"]] == ids[:1]


def test_piece_jointe_d_un_courriel(t, tmp_path):
    m = EmailMessage()
    m["From"], m["Subject"], m["Date"] = "contact@papeterie.example", "Votre facture", "Tue, 01 Dec 2026 08:15:00 +0100"
    m.set_content("Bonjour")
    m.add_attachment(b"x" * 4000, maintype="application", subtype="pdf", filename="FA-7.pdf")
    f = tmp_path / "message.eml"
    f.write_bytes(m.as_bytes())
    (i,) = t.recevoir(f, "dossier")
    d = t.base.document(i)
    assert datetime.fromisoformat(d["date_fichier"]).timestamp() == datetime.fromisoformat("2026-12-01T08:15:00+01:00").timestamp()
    note = t.base.un("SELECT action FROM journal WHERE document=?", i)["action"]
    assert "Votre facture" in note and "contact@papeterie.example" in note and "par e-mail" in provenance(d, t.base.reglages())


def test_fichier_depose_dans_la_fenetre_garde_son_heure(t):
    quand = datetime(2026, 12, 1, 7, 45).timestamp()
    (i,) = t.recevoir(t.deposer("photo.jpg", b"y" * 50, quand), "depot")
    assert t.base.document(i)["date_fichier"] == "2026-12-01T07:45:00"


def test_consulter_par_classement(deux):
    from tiroir import tableau

    c = tableau.classement(deux.base, {})
    assert c["types"] == {"facture": 1, "courrier": 1} and c["annees"] == [{"annee": "2026", "n": 2}] and len(c["emetteurs"]) == 2
    c = tableau.classement(deux.base, {"type": "facture"})
    assert c["types"] == {"facture": 1, "courrier": 1} and [e["n"] for e in c["emetteurs"]] == [1]
    d = deux.base.un("SELECT id FROM documents WHERE origine='scan_0043.pdf'")["id"]
    assert "\x02voirie\x03" in tableau.extraits(deux.base, "voirie", [d])[d]


def test_export_garde_date_et_heure(deux):
    import io
    import zipfile

    from tiroir import tableau, tableur

    x = zipfile.ZipFile(io.BytesIO(tableur.exporter(tableau.lister(deux.base, {})["documents"]))).read("xl/worksheets/sheet1.xml").decode()
    jours = (datetime(2026, 12, 29, 14, 5, 30) - datetime(1899, 12, 30)).total_seconds() / 86400
    assert "scan_0043.pdf" in x and f"<v>{jours:.6f}</v>" in x


# ---- les deux noms

def test_les_deux_noms_sont_en_memoire(deux):
    d = deux.base.un("SELECT id, sortie FROM documents WHERE origine='scan_0042.pdf'")
    noms = lambda: [p["texte"] for p in deux.base.lire("SELECT texte FROM passages WHERE document=? AND rang=-2", d["id"])]  # noqa: E731
    nouveau = os.path.splitext(os.path.basename(d["sortie"]))[0].replace("_", " ").replace("-", " ")
    assert noms() == [f"{nouveau} / scan 0042"]
    assert d["id"] in [p["document"] for p in deux.passages.chercher("scan_0042")] and deux.passages.etat()["passages"] == deux.base.un("SELECT COUNT(*) n FROM passages WHERE rang>=0")["n"]
    deux.valider(d["id"], {"emetteur": "Papeterie Rebaptisée"})  # le nouveau nom change : la mémoire suit
    assert len(noms()) == 1 and "Papeterie Rebaptisée" in noms()[0] and "scan 0042" in noms()[0]
    deux.annuler(d["id"])
    assert noms() == ["scan 0042"]  # plus rangé : il n'a que son nom d'origine


@pytest.mark.parametrize("question", [
    "Comment s'appelle maintenant scan_0042.pdf ?", "Quel est le nouveau nom de scan_0042 ?", "Quel est l'ancien nom de la facture de Plomberie Imaginaire ?",
    "Comment s'appelait la facture de Plomberie Imaginaire ?", "Quel est le nom d'origine de la facture de Plomberie Imaginaire ?", "En quoi a été renommé le fichier « scan_0042 » ?",
])
def test_question_sur_un_nom(deux, question):
    nom = os.path.basename(deux.base.un("SELECT sortie FROM documents WHERE origine='scan_0042.pdf'")["sortie"])
    texte, ev = demander(deux, question)
    assert texte == f"« {nom} » : c'est son nom actuel. À l'origine, ce fichier s'appelait « scan_0042.pdf »." and ev["methode"] == "calcul"  # le nouveau d'abord


@pytest.mark.parametrize("question, but", [
    ("Comment s'appelle le client mécontent ?", ""), ("Quel est le nouveau nom de la société Exemple ?", ""), ("Comment s'appelle le directeur de la régie ?", ""),
    ("Comment s'appelle le fournisseur de la facture F2451 ?", ""), ("Quels documents ont été renommés ?", "nom"), ("Quel est le nom du fichier ?", "source"),
])
def test_un_nom_de_personne_n_est_pas_un_nom_de_fichier(question, but):
    vu = assistant.comprendre(question, [])["but"]
    assert vu == but if but else vu != "nom"


def test_tri_par_nom(deux):
    from tiroir import tableau
    nouveaux = [os.path.basename(d["sortie"]) for d in tableau.lister(deux.base, {"tri": "nom"})["documents"]]
    assert nouveaux == sorted(nouveaux, key=str.lower) and [d["origine"] for d in tableau.lister(deux.base, {"tri": "origine"})["documents"]] == ["scan_0042.pdf", "scan_0043.pdf"]
