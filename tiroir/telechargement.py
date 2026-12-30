"""Ce que Tiroir va chercher sur Internet : un modèle d'IA ou une mise à jour, seulement si l'utilisateur l'a demandé.

Aucun document ni aucune information n'est envoyé. Un fichier est repris là où il s'est arrêté, puis son empreinte est contrôlée.
"""

from __future__ import annotations

import hashlib
import http.client
import os
import shutil
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

from .catalogue import PAR_ID

ADRESSE = os.environ.get("TIROIR_MODELES", "https://huggingface.co")  # l'empreinte est contrôlée, quelle que soit l'adresse
MORCEAU = 1 << 20
AGENT = {"User-Agent": "Tiroir"}


class Refuse(Exception):
    """Message affichable tel quel."""


class Reception:
    """Reçoit un fichier dans un dossier. Un seul à la fois, et jamais mis en place avant d'être contrôlé."""

    def __init__(self, dossier: Path, prevenir):
        self.dossier, self.prevenir = dossier, prevenir
        self.verrou, self.stop = threading.Lock(), threading.Event()
        self.fait, self.erreur = 0, ""

    def obtenir(self, adresse: str, nom: str, taille: int, sha256: str, stop: threading.Event) -> bool:
        """Vrai si le fichier est là. Sinon, l'erreur est dans « erreur », ou l'utilisateur a arrêté."""
        cible, partiel = self.dossier / nom, self.dossier / f"{nom}.partiel"
        try:
            if not cible.is_file():
                self._recevoir(adresse, partiel, taille, sha256, stop)
                if stop.is_set():
                    return False
                partiel.replace(cible)
            return True
        except Refuse as e:
            self.erreur = str(e)
        except (urllib.error.URLError, http.client.HTTPException, TimeoutError, ConnectionError):
            self.erreur = "Le téléchargement s'est interrompu. Vérifiez la connexion à Internet, puis réessayez : il reprendra où il en était."
        except OSError as e:
            self.erreur = f"Le fichier n'a pas pu être enregistré ({e.strerror or type(e).__name__})."
        return False

    def _recevoir(self, adresse: str, partiel: Path, taille: int, sha256: str, stop: threading.Event) -> None:
        empreinte, self.fait = hashlib.sha256(), 0
        if partiel.exists():
            if partiel.stat().st_size > taille:
                partiel.unlink()
            else:
                with open(partiel, "rb") as f:
                    while bloc := f.read(MORCEAU):
                        empreinte.update(bloc)
                        self.fait += len(bloc)
        if shutil.disk_usage(self.dossier).free < taille - self.fait + 500_000_000:
            raise Refuse(f"Il manque de la place sur le disque : il faut {(taille + 500_000_000) / (1 << 30):.1f} Go libres.".replace(".", ",", 1))
        if self.fait < taille:
            entetes = AGENT | ({"Range": f"bytes={self.fait}-"} if self.fait else {})
            dernier = 0.0
            with urllib.request.urlopen(urllib.request.Request(adresse, headers=entetes), timeout=30) as r, open(partiel, "ab") as f:
                if self.fait and r.status != 206:  # le serveur renvoie tout depuis le début
                    f.truncate(0)
                    empreinte, self.fait = hashlib.sha256(), 0
                while bloc := r.read(MORCEAU):
                    if stop.is_set():
                        return
                    f.write(bloc)
                    empreinte.update(bloc)
                    self.fait += len(bloc)
                    if self.fait > taille:
                        break
                    if time.time() - dernier > 1:
                        dernier = time.time()
                        self.prevenir()
        if self.fait < taille:
            raise ConnectionError
        if empreinte.hexdigest() != sha256:
            partiel.unlink(missing_ok=True)
            raise Refuse("Le fichier reçu n'est pas celui attendu : il a été effacé. Réessayez plus tard.")


class Telechargement(Reception):
    """Le modèle d'IA choisi par l'utilisateur."""

    def __init__(self, dossier: Path, prevenir, fini):
        super().__init__(dossier / "modeles", prevenir)
        self.fini = fini
        self.note = self.dossier / "a-telecharger.txt"  # choix fait dans l'installateur, ou téléchargement coupé par un arrêt
        self.modele: dict | None = None

    def etat(self) -> dict | None:
        m = self.modele
        return m and {"id": m["id"], "nom": m["nom"], "fait": self.fait, "total": m["taille"], "erreur": self.erreur}

    def reprendre(self) -> None:
        """Au démarrage : continue ce que l'utilisateur avait demandé."""
        try:
            ident = self.note.read_text("utf-8").strip()
        except OSError:
            return
        if ident in PAR_ID:
            self.demander(ident)
        else:
            self.note.unlink(missing_ok=True)

    def demander(self, ident: str) -> None:
        self.annuler(garder=ident)
        self.modele, self.fait, self.erreur, self.stop = PAR_ID[ident], 0, "", threading.Event()
        self.note.write_text(ident, "utf-8")
        threading.Thread(target=self._travail, args=(self.modele, self.stop), name="modele", daemon=True).start()
        self.prevenir()

    def annuler(self, garder: str = "") -> None:
        """Arrête et efface ce qui a été reçu, sauf si l'on redemande le même modèle."""
        self.stop.set()
        with self.verrou:  # attend la fin de l'écriture en cours
            self.modele = None
            self.note.unlink(missing_ok=True)
            for f in self.dossier.glob("*.partiel"):
                if not garder or f.stem != PAR_ID[garder]["fichier"]:
                    f.unlink(missing_ok=True)
        self.prevenir()

    def arreter(self) -> None:
        """Fermeture de Tiroir : la suite sera reprise au prochain démarrage."""
        self.stop.set()

    def _travail(self, m: dict, stop: threading.Event) -> None:
        with self.verrou:
            if stop.is_set():
                return
            if self.obtenir(f"{ADRESSE}/{m['depot']}/resolve/{m['revision']}/{m['fichier']}", m["fichier"], m["taille"], m["sha256"], stop):
                self.note.unlink(missing_ok=True)
                self.modele = None
            elif stop.is_set():
                return
        if not self.erreur:
            self.fini(m)
        self.prevenir()
