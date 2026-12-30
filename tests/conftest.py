import json
import os
import sys
import time
from pathlib import Path

import pytest

os.environ["OLLAMA_HOST"] = "127.0.0.1:9"  # les essais ne doivent pas dépendre des modèles installés sur ce PC
os.environ["TIROIR_MAJ"] = "http://127.0.0.1:9"  # ni d'Internet
os.environ["TIROIR_DEMARRAGE"] = os.devnull  # ni démarrage avec Windows
os.environ["TIROIR_NOTIFICATIONS"] = os.devnull  # aucune alerte à l'écran pendant les essais

RACINE = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(RACINE), str(RACINE / "scripts"), str(RACINE / "tests")]

from tiroir.traitement import Tiroir  # noqa: E402


def segs(*lignes):
    """Chaque ligne est un texte, ou plusieurs cellules séparées par « | »."""
    res = []
    for n, l in enumerate(lignes):
        for k, c in enumerate(l.split("|")):
            res.append(dict(p=0, x=0.1 + 0.3 * k, y=0.04 + n * 0.03, w=0.25, h=0.015, t=c.strip(), s=1.0))
    return res


FACTURE = segs("Plomberie Imaginaire SARL|FACTURE", "contact@plomberie-imaginaire.example|N° FA-7", "x|Date : 04/11/2026", "x|Échéance : 04/12/2026",
               "Total HT|100,00 €", "TVA 20 %|20,00 €", "Total TTC|120,00 €")


class LecteurFactice:
    """Remplace le processus de lecture : renvoie les segments prévus pour chaque fichier."""

    p = None

    def __init__(self):
        self.contenu = {}

    def lire(self, chemin, apercu, coeurs):
        s = self.contenu.get(Path(chemin).name, FACTURE)
        if s == "panne":
            return {"ok": False, "erreur": "essai"}
        return {"ok": True, "pages": 1, "apercus": 0, "segments": s, "methode": "ocr", "facturx": None, "ms": 5}

    def demander(self, demande, delai, patience=-1):
        return {"ok": False, "erreur": "essai"}  # sans vecteurs : la recherche par mots prend le relais

    def alleger(self):
        pass

    def arreter(self):
        pass

    def memoire(self):
        return 0


@pytest.fixture
def t(tmp_path):
    tiroir = Tiroir(tmp_path / "donnees")
    tiroir.lecteur = LecteurFactice()
    tiroir.messagerie.presentes = float("inf"), []  # aucune messagerie, quel que soit le PC des essais
    (tmp_path / "entree").mkdir()
    (tmp_path / "sortie").mkdir()
    tiroir.base.regler(pret=True, entree=str(tmp_path / "entree"), sortie=str(tmp_path / "sortie"), frequence={"mode": "manuel"}, mes_noms=["Société Modèle"])
    yield tiroir
    tiroir.arreter()
    tiroir.base.fermer()


@pytest.fixture
def poser(t, tmp_path):
    def _poser(nom, contenu=None, octets=None):
        import os

        f = tmp_path / "entree" / nom
        f.write_bytes(octets or nom.encode() * 20)
        os.utime(f, (time.time() - 60,) * 2)
        if contenu is not None:
            t.lecteur.contenu[f.name] = contenu
        return f

    return _poser


def traiter(t):
    t.analyser_dossier()
    while t._un_document():
        pass
    return t.base.lire("SELECT * FROM documents ORDER BY id")


def doutes(d):
    return [x[0] for x in json.loads(d["doutes"])]
