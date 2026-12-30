"""Une mise à jour ne doit jamais perdre les données du client."""

import json
import sqlite3
from pathlib import Path

import pytest

from tiroir import __main__ as programme
from tiroir import base, systeme
from tiroir.base import Base, DonneesTropRecentes

ANCIEN = (Path(__file__).parent / "schema_1.sql").read_text("utf-8")


@pytest.fixture
def ancienne(tmp_path):
    f = tmp_path / "tiroir.db"
    c = sqlite3.connect(f)
    c.executescript(ANCIEN)
    c.execute("INSERT INTO documents(empreinte,origine,chemin,source,recu,emetteur) VALUES('e','a.pdf','c','dossier','2026-12-01','Papeterie Fictive')")
    c.execute("INSERT INTO reglages VALUES('sortie','\"C:/Classés\"')")
    c.commit()
    c.close()
    return f


def forme(b):
    return {t["name"]: [(c["name"], c["type"]) for c in b.lire(f"PRAGMA table_info({t['name']})")] for t in b.lire("SELECT name FROM sqlite_master WHERE type='table'")}


def test_premiere_version_vers_la_version_actuelle(ancienne, tmp_path):
    """Les scripts d'EVOLUTIONS doivent donner exactement les mêmes tables qu'une installation neuve."""
    b, neuve = Base(ancienne), Base(tmp_path / "neuve.db")
    assert forme(b) == forme(neuve)
    assert b.document(1)["emetteur"] == "Papeterie Fictive" and b.reglages()["sortie"] == "C:/Classés"
    assert b.un("PRAGMA user_version") == neuve.un("PRAGMA user_version") == {"user_version": 1 + len(base.EVOLUTIONS)}
    b.fermer(), neuve.fermer()


def test_les_documents_deja_ranges_connaissent_leurs_dossiers(ancienne):
    c = sqlite3.connect(ancienne)
    c.execute("INSERT INTO reglages VALUES('entree',?)", (json.dumps("C:\\Scans\\"),))
    for n, (chemin, source) in enumerate((("c:\\scans\\2026\\a.pdf", "dossier"), ("C:\\Scans perso\\b.pdf", "dossier"), ("C:\\Scans\\c.pdf", "depot"))):
        c.execute("INSERT INTO documents(empreinte,origine,chemin,source,recu) VALUES(?,'x',?,?,'2026-12-01')", (str(n), chemin, source))
    c.commit(), c.close()
    b = Base(ancienne)
    assert [(d["dossier"], d["racine"]) for d in b.lire("SELECT dossier, racine FROM documents ORDER BY id")] == [(None, None), ("C:\\Scans\\", "C:/Classés"), (None, None), (None, None)]
    b.fermer()


def test_conversion_avec_sauvegarde(ancienne, monkeypatch):
    Base(ancienne).fermer()
    monkeypatch.setattr(base, "EVOLUTIONS", [*base.EVOLUTIONS, "ALTER TABLE documents ADD COLUMN note TEXT; UPDATE documents SET note='ok'"])
    b = Base(ancienne)
    assert b.document(1)["note"] == "ok"
    b.fermer()
    copie = max(ancienne.parent.glob("*-sauvegarde-v*.db"))
    c = sqlite3.connect(copie)
    assert c.execute("SELECT emetteur FROM documents").fetchall() == [("Papeterie Fictive",)]
    c.close()


def test_conversion_ratee_ne_change_rien(ancienne, monkeypatch):
    Base(ancienne).fermer()
    monkeypatch.setattr(base, "EVOLUTIONS", [*base.EVOLUTIONS, "ALTER TABLE documents ADD COLUMN note TEXT; UPDATE absente SET x=1"])
    with pytest.raises(sqlite3.Error):
        Base(ancienne)
    monkeypatch.undo()
    b = Base(ancienne)
    assert "note" not in b.document(1) and b.document(1)["emetteur"] == "Papeterie Fictive"
    b.fermer()


def test_retour_a_une_version_plus_ancienne_refuse(ancienne):
    b = Base(ancienne)
    b.c.execute("PRAGMA user_version=99")
    b.fermer()
    avant = ancienne.read_bytes()
    with pytest.raises(DonneesTropRecentes):
        Base(ancienne)
    assert ancienne.read_bytes() == avant


def test_le_service_explique_pourquoi_il_ne_demarre_pas(ancienne):
    b = Base(ancienne)
    b.c.execute("PRAGMA user_version=99")
    b.fermer()
    with pytest.raises(SystemExit) as e:
        programme.service(ancienne.parent)
    assert e.value.code == 1 and "version plus récente" in (ancienne.parent / "erreur.txt").read_text("utf-8").split("\n")[0]


def test_ancien_service_remplace_apres_une_mise_a_jour(tmp_path, monkeypatch):
    arretes, etats = [], iter([{"version": "0.0.9"}, {"version": programme.__version__}])
    (tmp_path / "service.json").write_text(json.dumps({"port": 1, "cle": "c", "pid": 1}))
    monkeypatch.setattr(programme, "appeler", lambda *a: next(etats))
    monkeypatch.setattr(programme, "arreter_service", lambda i: arretes.append(i["version"]))
    monkeypatch.setattr(programme.subprocess, "Popen", lambda *a, **k: type("P", (), {"poll": lambda self: None})())
    assert programme.demarrer_service(tmp_path)["version"] == programme.__version__ and arretes == ["0.0.9"]


@pytest.mark.skipif(not systeme.WINDOWS, reason="Windows seulement")
def test_desinstaller_ne_retire_que_son_demarrage(monkeypatch):
    import winreg

    monkeypatch.delenv("TIROIR_DEMARRAGE", raising=False)
    monkeypatch.setattr(systeme, "CLE_DEMARRAGE", r"Software\Tiroir-essai")
    systeme.oublier_demarrage()  # rien à retirer : pas d'erreur
    systeme.demarrage_auto(True)
    systeme.oublier_demarrage()
    assert not systeme.demarrage_auto()
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, systeme.CLE_DEMARRAGE) as k:
        winreg.SetValueEx(k, "Tiroir", 0, winreg.REG_SZ, '"D:\\Autre\\Tiroir.exe" --role=service')
    systeme.oublier_demarrage()
    assert systeme.demarrage_auto()
    winreg.DeleteKey(winreg.HKEY_CURRENT_USER, systeme.CLE_DEMARRAGE)


@pytest.mark.parametrize("avant, connectee, auto", [
    ({"connectee": False, "modele": ""}, True, True),          # jamais réglée en 0.1.0 : elle se connecte seule
    ({"connectee": True, "modele": "choisi"}, True, False),    # choisie à la main : inchangée
    ({"connectee": False, "modele": "choisi"}, False, False),  # coupée exprès : elle le reste
])
def test_l_ia_apres_la_mise_a_jour(ancienne, avant, connectee, auto):
    c = sqlite3.connect(ancienne)
    c.execute("INSERT INTO reglages VALUES('ia',?)", (json.dumps({"moteur": "", "usage": "econome", **avant}),))
    c.commit(), c.close()
    b = Base(ancienne)
    ia = b.reglages()["ia"]
    assert (ia["connectee"], ia["auto"], ia["modele"]) == (connectee, auto, avant["modele"])
    b.fermer()
