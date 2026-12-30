"""L'analyse demandée à la main : tout, une seule source, ou un autre dossier."""

import os
import threading
import time

import pytest

from conftest import traiter
from test_serveur import appel, s  # noqa: F401
from tiroir import serveur


@pytest.fixture
def ailleurs(tmp_path):
    d = tmp_path / "clé USB"
    (d / "2025").mkdir(parents=True)

    def ecrire(*noms):
        for n in noms:
            (d / n).write_bytes(n.encode() * 20)
            os.utime(d / n, (time.time() - 60,) * 2)
        return d

    return ecrire


@pytest.fixture
def boite(t, monkeypatch):
    """Une messagerie reliée, dont on compte les lectures."""
    lectures = []
    t.base.regler(messagerie={**t.base.reglages()["messagerie"], "actif": True, "client": "thunderbird"})
    monkeypatch.setattr(t.messagerie, "relever", lambda: lectures.append(1))
    return lectures


def test_tout_ou_une_seule_source(s, t, poser, boite):  # noqa: F811
    poser("a.pdf")
    assert appel(s, "POST", "/api/analyser", {"source": "messagerie"})[1] == {"documents": 0, "messagerie": True}
    assert len(boite) == 1 and t.nouveaux() == 1
    assert appel(s, "POST", "/api/analyser", {"source": "entree"})[1] == {"documents": 1, "messagerie": False}
    assert len(boite) == 1
    poser("b.pdf")
    assert appel(s, "POST", "/api/analyser", {})[1] == {"documents": 1, "messagerie": True}
    assert len(boite) == 2
    assert appel(s, "POST", "/api/analyser", {"source": "lune"})[0].status == 400


def test_messagerie_non_reliee(s, t):  # noqa: F811
    assert appel(s, "POST", "/api/analyser", {"source": "messagerie"})[0].status == 409
    assert appel(s, "POST", "/api/analyser", {})[1] == {"documents": 0, "messagerie": False}


def test_avant_la_mise_en_route_rien_n_est_lu(s, t):  # noqa: F811
    t.base.regler(pret=False, entree="", sortie="")
    assert appel(s, "POST", "/api/analyser", {})[0].status == 409


def test_un_autre_dossier(s, t, ailleurs):  # noqa: F811
    d = ailleurs("scan.pdf", "2025/ancien.pdf", "programme.exe")
    demande = {"source": "dossier", "chemin": str(d)}
    assert appel(s, "POST", "/api/analyser", demande)[1]["documents"] == 2
    assert [x["origine"] for x in traiter(t)] == ["ancien.pdf", "scan.pdf"]
    assert (d / "scan.pdf").exists() and (d / "2025/ancien.pdf").exists()  # rien n'est déplacé
    assert appel(s, "POST", "/api/analyser", demande)[1]["documents"] == 0  # ni pris deux fois


def test_beaucoup_de_fichiers_demande_confirmation(s, t, ailleurs, monkeypatch):  # noqa: F811
    monkeypatch.setattr(serveur, "BEAUCOUP", 2)
    d = ailleurs("a.pdf", "b.pdf", "c.pdf")
    demande = {"source": "dossier", "chemin": str(d)}
    assert appel(s, "POST", "/api/analyser", demande)[1] == {"documents": 3, "messagerie": False, "a_confirmer": True}
    assert not t.base.lire("SELECT id FROM documents")
    assert appel(s, "POST", "/api/analyser", {**demande, "confirme": True})[1]["documents"] == 3


@pytest.mark.parametrize("chemin, code", [("", 404), ("relatif", 404), (r"C:\n'existe pas", 404), (os.environ.get("SystemDrive", "C:") + "\\", 400)])
def test_dossier_refuse(s, chemin, code):  # noqa: F811
    assert appel(s, "POST", "/api/analyser", {"source": "dossier", "chemin": chemin})[0].status == code


def test_deux_passages_en_meme_temps_ne_prennent_rien_en_double(t, poser):
    for n in range(15):
        poser(f"{n}.pdf")
    fils = [threading.Thread(target=t.analyser_dossier) for _ in range(4)]
    for f in fils:
        f.start()
    for f in fils:
        f.join()
    assert [x["statut"] for x in t.base.lire("SELECT statut FROM documents")] == ["attente"] * 15


def test_theme_dans_la_page_des_l_ouverture(s, t):  # noqa: F811
    assert b"data-theme" not in appel(s, "GET", "/")[1]
    t.base.regler(theme="sombre")
    assert b'<html lang="fr" data-theme="sombre">' in appel(s, "GET", "/")[1]
    t.base.regler(theme='"><script>')
    assert b"data-theme" not in appel(s, "GET", "/")[1]
