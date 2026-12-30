"""Téléchargement d'un modèle d'IA, seulement si l'utilisateur l'a choisi. C'est la seule chose que Tiroir va chercher sur Internet.

Aucun document ni aucune information n'est envoyé. Le fichier est repris là où il s'est arrêté, puis son empreinte est contrôlée.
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


class Refuse(Exception):
    """Message affichable tel quel."""


class Telechargement:
    def __init__(self, dossier: Path, prevenir, fini):
        self.dossier, self.prevenir, self.fini = dossier / "modeles", prevenir, fini
        self.note = self.dossier / "a-telecharger.txt"  # choix fait dans l'installateur, ou téléchargement coupé par un arrêt
        self.verrou, self.stop = threading.Lock(), threading.Event()
        self.modele: dict | None = None
        self.fait, self.erreur = 0, ""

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
            cible, partiel = self.dossier / m["fichier"], self.dossier / f"{m['fichier']}.partiel"
            try:
                if not cible.is_file():
                    self._recevoir(m, partiel, stop)
                    if stop.is_set():
                        return
                    partiel.replace(cible)
                self.note.unlink(missing_ok=True)
                self.modele = None
            except Refuse as e:
                self.erreur = str(e)
            except (urllib.error.URLError, http.client.HTTPException, TimeoutError, ConnectionError):
                self.erreur = "Le téléchargement s'est interrompu. Vérifiez la connexion à Internet, puis réessayez : il reprendra où il en était."
            except OSError as e:
                self.erreur = f"Le modèle n'a pas pu être enregistré ({e.strerror or type(e).__name__})."
        if not self.erreur:
            self.fini(m)
        self.prevenir()

    def _recevoir(self, m: dict, partiel: Path, stop: threading.Event) -> None:
        empreinte, self.fait = hashlib.sha256(), 0
        if partiel.exists():
            if partiel.stat().st_size > m["taille"]:
                partiel.unlink()
            else:
                with open(partiel, "rb") as f:
                    while bloc := f.read(MORCEAU):
                        empreinte.update(bloc)
                        self.fait += len(bloc)
        if shutil.disk_usage(self.dossier).free < m["taille"] - self.fait + 500_000_000:
            raise Refuse(f"Il manque de la place sur le disque : ce modèle demande {m['taille'] / (1 << 30):.1f} Go.".replace(".", ",", 1))
        if self.fait < m["taille"]:
            adresse = f"{ADRESSE}/{m['depot']}/resolve/{m['revision']}/{m['fichier']}"
            entetes = {"User-Agent": "Tiroir", **({"Range": f"bytes={self.fait}-"} if self.fait else {})}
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
                    if self.fait > m["taille"]:
                        break
                    if time.time() - dernier > 1:
                        dernier = time.time()
                        self.prevenir()
        if self.fait < m["taille"]:
            raise ConnectionError
        if empreinte.hexdigest() != m["sha256"]:
            partiel.unlink(missing_ok=True)
            raise Refuse("Le fichier reçu ne correspond pas au modèle attendu : il a été effacé. Réessayez plus tard.")
