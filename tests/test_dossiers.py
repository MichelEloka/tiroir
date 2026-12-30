"""Autant de dossiers d'entrée que voulu, chacun avec son dossier de sortie."""

import os
import shutil
import time
from email.message import EmailMessage
from pathlib import Path

import pytest

from conftest import FACTURE, traiter
from test_serveur import appel, s  # noqa: F401
from test_traitement import fichiers
from tiroir import dossiers
from tiroir.assistant import provenance

AUTRE, URGENTE = ([{**x, "t": x["t"].replace("FA-7", n)} for x in FACTURE] for n in ("FA-8", "FA-9"))


@pytest.fixture
def trois(t, tmp_path):
    """Accueil → sortie ; Atelier → sa propre sortie ; Atelier/Urgent, à l'intérieur, → une autre encore."""
    for d in ("atelier/urgent", "classement atelier", "urgences"):
        (tmp_path / d).mkdir(parents=True)
    t.base.regler(autres=[
        {"entree": str(tmp_path / "atelier"), "sortie": str(tmp_path / "classement atelier")},
        {"entree": str(tmp_path / "atelier/urgent"), "sortie": str(tmp_path / "urgences")},
    ])

    def deposer(chemin, octets=None, contenu=None):
        f = tmp_path / chemin
        f.write_bytes(octets or chemin.encode() * 20)
        os.utime(f, (time.time() - 60,) * 2)
        if contenu:
            t.lecteur.contenu[f.name] = contenu
        return f

    return deposer


def test_chaque_entree_a_sa_sortie(t, trois, tmp_path):
    trois("entree/a.pdf"), trois("atelier/b.pdf", contenu=AUTRE), trois("atelier/urgent/c.pdf", contenu=URGENTE)
    assert t.nouveaux() == 3 and sorted(t.nouveaux_par_dossier().values()) == [1, 1, 1]
    docs = traiter(t)
    assert [Path(d["dossier"]).name for d in docs] == ["atelier", "urgent", "entree"] and len(docs) == 3  # « urgent » n'est pas lu deux fois
    assert len(fichiers(tmp_path / "sortie")) == len(fichiers(tmp_path / "classement atelier")) == len(fichiers(tmp_path / "urgences")) == 1
    assert fichiers(tmp_path / "classement atelier")[0].startswith("Factures/2026/")
    assert t.nouveaux() == 0 and traiter(t) == docs


def test_les_copies_ne_sont_jamais_reprises(t, trois, tmp_path):
    """Une sortie placée dans un autre dossier d'entrée : ses copies ne sont pas de nouveaux documents."""
    t.base.regler(sortie=str(tmp_path / "atelier" / "classés"))
    trois("entree/a.pdf")
    traiter(t)
    assert len(fichiers(tmp_path / "atelier/classés")) == 1 and t.nouveaux() == 0


def test_les_pieces_jointes_suivent_le_dossier_de_leur_e_mail(t, trois, tmp_path):
    m = EmailMessage()
    m["Subject"], m["From"] = "Votre facture", "contact@menuiserie.example"
    m.set_content("Bonjour")
    m.add_attachment(b"facture" * 50, maintype="application", subtype="pdf", filename="piece.pdf")
    t.lecteur.contenu["piece.pdf"] = AUTRE
    trois("atelier/message.eml", bytes(m))
    [d] = traiter(t)
    assert d["origine"] == "piece.pdf" and len(fichiers(tmp_path / "classement atelier")) == 1 and fichiers(tmp_path / "sortie") == []


def test_un_fichier_depose_dans_tiroir_suit_le_premier_dossier(s, t, trois, tmp_path):  # noqa: F811
    assert appel(s, "POST", "/api/import?nom=x.pdf", b"facture" * 9)[0].status == 200
    [d] = traiter(t)
    assert d["dossier"] is None and len(fichiers(tmp_path / "sortie")) == 1


def test_retirer_un_dossier_laisse_ses_documents_a_leur_place(s, t, trois, tmp_path):  # noqa: F811
    trois("atelier/b.pdf", contenu=AUTRE)
    [d] = traiter(t)
    assert appel(s, "PUT", "/api/reglages", {"autres": []})[0].status == 200
    trois("atelier/plus tard.pdf")
    assert t.nouveaux() == 0  # il n'est plus regardé
    assert appel(s, "POST", f"/api/documents/{d['id']}/valider", {"date_document": "2025-03-01"})[0].status == 200
    assert fichiers(tmp_path / "classement atelier")[0].startswith("Factures/2025/") and fichiers(tmp_path / "sortie") == []
    assert not (tmp_path / "classement atelier/Factures/2026").exists()  # le dossier vidé disparaît, dans la bonne sortie
    t.annuler(d["id"])
    assert fichiers(tmp_path / "classement atelier") == [] and not (tmp_path / "classement atelier/Devis").exists()


def test_un_document_a_verifier_garde_la_sortie_de_son_dossier_retire(t, trois, tmp_path):
    trois("atelier/b.pdf", contenu=AUTRE[:2])
    [d] = traiter(t)
    assert d["statut"] == "verifier"
    t.base.regler(autres=[])
    t.valider(d["id"], {"type": "courrier", "date_document": "2026-11-04"})
    assert len(fichiers(tmp_path / "classement atelier")) == 1 and fichiers(tmp_path / "sortie") == []


def test_les_copies_d_une_sortie_retiree_ne_sont_pas_reprises(t, trois, tmp_path):
    t.base.regler(autres=[{"entree": str(tmp_path / "atelier"), "sortie": str(tmp_path / "entree" / "classement atelier")}])
    trois("atelier/b.pdf", contenu=AUTRE)
    traiter(t)
    t.base.regler(autres=[])
    assert len(fichiers(tmp_path / "entree/classement atelier")) == 1 and t.nouveaux() == 0
    trois("entree/classement atelier/ajouté à la main.pdf")
    assert t.nouveaux() == 1


def test_changer_la_sortie_d_un_seul_dossier(t, trois, tmp_path):
    trois("atelier/b.pdf", contenu=AUTRE)
    [d] = traiter(t)
    autres = t.base.reglages()["autres"]
    t.base.regler(autres=[{**autres[0], "sortie": str(tmp_path / "nouveau")}, autres[1]])
    assert len(fichiers(tmp_path / "classement atelier")) == 1  # rien ne bouge tout seul
    t.valider(d["id"], {"date_document": "2025-03-01"})
    assert len(fichiers(tmp_path / "nouveau")) == 1 and fichiers(tmp_path / "classement atelier") == []


def test_un_dossier_disparu_n_arrete_pas_les_autres(s, t, trois, tmp_path):  # noqa: F811
    trois("entree/a.pdf")
    shutil.rmtree(tmp_path / "atelier")
    assert t.analyser_dossier() == 1 and "2 dossiers d'entrée sont introuvables" in t.message_dossier and "« atelier »" in t.message_dossier
    assert appel(s, "PUT", "/api/reglages", {"autres": t.base.reglages()["autres"][:1]})[0].status == 200  # on peut quand même changer les réglages
    t.analyser_dossier()
    assert t.message_dossier == "Le dossier d'entrée « atelier » est introuvable." and not (tmp_path / "atelier").exists()


def test_couples_refuses(s, t, tmp_path):  # noqa: F811
    e, o = str(tmp_path / "entree"), str(tmp_path / "sortie")
    b, p = str(tmp_path / "b"), str(tmp_path / "classement b")
    for autres in (
        "x", [1], [{"entree": b}], [{"entree": b, "sortie": "relatif"}], [{"entree": e, "sortie": p}], [{"entree": e.upper(), "sortie": p}], [{"entree": o, "sortie": p}],
        [{"entree": o + "\\dedans", "sortie": p}], [{"entree": b, "sortie": e}], [{"entree": b, "sortie": str(tmp_path)}], [{"entree": b, "sortie": p}, {"entree": b, "sortie": o}],
        [{"entree": f"{b}{n}", "sortie": o} for n in range(dossiers.MAXIMUM)],
    ):
        r, v = appel(s, "PUT", "/api/reglages", {"autres": autres})
        assert r.status == 400 and v["erreur"] and t.base.reglages()["autres"] == [], autres
    r, v = appel(s, "PUT", "/api/reglages", {"autres": [{"entree": f" {b} ", "sortie": o, "inconnu": 1}]})  # la même sortie pour deux entrées
    assert r.status == 200 and v["reglages"]["autres"] == [{"entree": b, "sortie": o}] and v["nuage"]["autres"] == [{"entree": "", "sortie": ""}]


def test_analyser_et_ouvrir_un_seul_dossier(s, t, trois, tmp_path, monkeypatch):  # noqa: F811
    ouverts = []
    monkeypatch.setattr("tiroir.systeme.ouvrir", lambda p: ouverts.append(str(p)))
    trois("entree/a.pdf"), trois("atelier/b.pdf", contenu=AUTRE)
    atelier = str(tmp_path / "atelier")
    v = appel(s, "GET", "/api/entree")[1]
    assert v == {"nouveaux": 2, "dossiers": {atelier: 1, str(tmp_path / "entree"): 1}}
    assert appel(s, "POST", "/api/analyser", {"source": "entree", "dossier": atelier})[1]["documents"] == 1 and t.nouveaux() == 1
    assert appel(s, "POST", "/api/ouvrir-dossier", {"lieu": "entree", "dossier": atelier})[0].status == 200 and ouverts == [atelier]
    assert appel(s, "POST", "/api/ouvrir-dossier", {"lieu": "sortie", "dossier": str(tmp_path / "urgences")})[0].status == 200
    for corps in ({"lieu": "entree", "dossier": "C:\\Windows"}, {"lieu": "sortie", "dossier": atelier}):
        assert appel(s, "POST", "/api/ouvrir-dossier", corps)[0].status == 404
    assert appel(s, "POST", "/api/analyser", {"source": "entree", "dossier": "C:\\Windows"})[0].status == 404
    traiter(t)
    assert appel(s, "POST", "/api/ouvrir-dossier", {"lieu": "documents"})[0].status == 409  # dans deux sorties : on ne choisit pas à sa place


def test_l_assistant_dit_d_ou_vient_un_document(t, trois):
    trois("atelier/b.pdf", contenu=AUTRE)
    [d] = traiter(t)
    dit = provenance(d, t.base.reglages())
    assert "arrivé dans le dossier « atelier »" in dit and "rangé dans classement atelier › Factures › 2026" in dit
    seul = {**t.base.reglages(), "entree": t.base.reglages()["autres"][0]["entree"], "sortie": t.base.reglages()["autres"][0]["sortie"], "autres": []}
    dit = provenance(d, seul)
    assert "arrivé dans" not in dit and "rangé dans Factures › 2026" in dit


# --------------------------------------------------------------------------- sortie principale


def test_les_fichiers_glisses_vont_dans_la_sortie_principale(s, t, trois, tmp_path):  # noqa: F811
    r, e = appel(s, "PUT", "/api/reglages", {"principale": str(tmp_path / "Principal")})
    assert r.status == 200 and (tmp_path / "Principal").is_dir() and e["reglages"]["autres"][0]["sortie"] == str(tmp_path / "classement atelier")
    appel(s, "PUT", "/api/reglages", {"sortie": str(tmp_path / "sortie")})  # le premier dossier reprend la sienne
    trois("entree/a.pdf"), trois("atelier/b.pdf", contenu=AUTRE)
    t.lecteur.contenu["x.pdf"] = URGENTE
    assert appel(s, "POST", "/api/import?nom=x.pdf", b"facture" * 9)[0].status == 200
    docs = traiter(t)
    assert len(fichiers(tmp_path / "sortie")) == len(fichiers(tmp_path / "classement atelier")) == len(fichiers(tmp_path / "Principal")) == 1
    glisse = next(d for d in docs if d["origine"] == "x.pdf")
    assert Path(glisse["racine"]) == tmp_path / "Principal"
    assert dossiers.situer(Path(glisse["sortie"]).parent, t.base.reglages()) == "Principal › Factures › 2026"


def test_les_dossiers_qui_partagent_la_sortie_principale_la_suivent(s, t, trois, tmp_path):  # noqa: F811
    nouvelle = str(tmp_path / "Disque neuf")
    appel(s, "PUT", "/api/reglages", {"autres": [*t.base.reglages()["autres"], {"entree": str(tmp_path / "scans 2"), "sortie": str(tmp_path / "sortie")}]})
    r = appel(s, "PUT", "/api/reglages", {"principale": nouvelle})[1]["reglages"]
    assert r["sortie"] == r["principale"] == r["autres"][2]["sortie"] == nouvelle and r["autres"][0]["sortie"] == str(tmp_path / "classement atelier")
    r = appel(s, "PUT", "/api/reglages", {"sortie": str(tmp_path / "à part")})[1]["reglages"]  # l'inverse n'est pas vrai
    assert r["principale"] == nouvelle


def test_sortie_principale_refusee(s, t, trois, tmp_path):  # noqa: F811
    for mauvaise in ("", "Classés", str(tmp_path)):  # le dernier contient les dossiers d'entrée
        r, e = appel(s, "PUT", "/api/reglages", {"principale": mauvaise})
        assert r.status == 400 and "sortie" in e["erreur"], mauvaise
    r, e = appel(s, "PUT", "/api/reglages", {"principale": str(tmp_path / "Principal")})
    assert appel(s, "PUT", "/api/reglages", {"entree": str(tmp_path / "Principal" / "scans")})[0].status == 400


def test_premier_lancement_une_seule_sortie(s, t, tmp_path):  # noqa: F811
    t.base.regler(pret=False, entree="", sortie="")
    for sortie in ("un", "deux"):  # l'utilisateur revient en arrière et change d'avis
        appel(s, "PUT", "/api/reglages", {"entree": str(tmp_path / "e"), "sortie": str(tmp_path / sortie)})
    r = appel(s, "PUT", "/api/reglages", {"entree": str(tmp_path / "e"), "sortie": str(tmp_path / "deux"), "pret": True})[1]["reglages"]
    assert r["principale"] == r["sortie"] == str(tmp_path / "deux")
