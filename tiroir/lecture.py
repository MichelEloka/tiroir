"""Pilote le processus de lecture : démarré au besoin, arrêté dès que le lot est fini."""

from __future__ import annotations

import json
import os
import queue
import subprocess
import threading
import time
from pathlib import Path

from . import systeme

DELAI = 180


class Lecteur:
    def __init__(self):
        self.p: subprocess.Popen | None = None
        self.reponses: queue.Queue = queue.Queue()
        self.verrou = threading.Lock()  # une demande à la fois : la file de lecture et l'assistant partagent ce processus
        self.dernier, self.refus, self.ocr = 0.0, 0.0, False

    def _demarrer(self) -> None:
        self.p = systeme.lancer(
            systeme.commande_python("ouvrier"),
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            env={**os.environ, "PYTHONUTF8": "1", "OMP_NUM_THREADS": "2"},
        )
        self.reponses = queue.Queue()

        def ecouter(sortie, reponses):
            for ligne in sortie:
                reponses.put(ligne)
            reponses.put(None)

        threading.Thread(target=ecouter, args=(self.p.stdout, self.reponses), daemon=True).start()

    def lire(self, chemin: Path, apercu: Path, coeurs: int) -> dict:
        rep = self.demander({"chemin": str(chemin), "apercu": str(apercu), "coeurs": coeurs}, DELAI)
        self.ocr |= rep.get("methode") == "ocr"
        return rep

    def demander(self, demande: dict, delai: float, patience: float = -1) -> dict:
        """Une demande, une réponse. `patience` : secondes d'attente si le processus est déjà occupé (-1 : sans limite)."""
        if patience > 0 and time.time() - self.refus < 15:
            patience = 0.2  # on vient déjà d'attendre pour la même question
        if not self.verrou.acquire(timeout=patience):
            self.refus = time.time()
            return {"ok": False, "erreur": "Occupé"}
        try:
            if self.p is None or self.p.poll() is not None:
                self._demarrer()
            p, reponses = self.p, self.reponses
            try:
                p.stdin.write((json.dumps(demande) + "\n").encode())
                p.stdin.flush()
                ligne = reponses.get(timeout=delai)
            except (OSError, ValueError, queue.Empty):
                ligne = None
            self.dernier = time.time()
            if ligne is None:
                self.arreter()
                return {"ok": False, "erreur": "La lecture a échoué ou pris trop de temps."}
            return json.loads(ligne)
        finally:
            self.verrou.release()

    def alleger(self) -> None:
        """Rend la mémoire de l'OCR, sans couper une recherche en cours."""
        with self.verrou:
            if self.ocr:
                self.arreter()

    def memoire(self) -> int:
        return systeme.memoire_processus(self.p.pid) if self.p and self.p.poll() is None else 0

    def arreter(self) -> None:
        p, self.p, self.ocr = self.p, None, False
        if p and p.poll() is None:
            try:
                p.stdin.close()  # fin normale : le processus sort de sa boucle
                p.wait(3)
            except (OSError, subprocess.TimeoutExpired):
                import psutil

                for q in [*psutil.Process(p.pid).children(recursive=True), p]:
                    q.kill()
