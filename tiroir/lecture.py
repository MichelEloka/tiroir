"""Pilote le processus de lecture : démarré au besoin, arrêté dès que le lot est fini."""

from __future__ import annotations

import json
import os
import queue
import subprocess
import threading
from pathlib import Path

from . import systeme

DELAI = 180


class Lecteur:
    def __init__(self):
        self.p: subprocess.Popen | None = None
        self.reponses: queue.Queue = queue.Queue()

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
        if self.p is None or self.p.poll() is not None:
            self._demarrer()
        try:
            self.p.stdin.write((json.dumps({"chemin": str(chemin), "apercu": str(apercu), "coeurs": coeurs}) + "\n").encode())
            self.p.stdin.flush()
            ligne = self.reponses.get(timeout=DELAI)
        except (OSError, queue.Empty):
            ligne = None
        if ligne is None:
            self.arreter()
            return {"ok": False, "erreur": "La lecture a échoué ou pris trop de temps."}
        return json.loads(ligne)

    def memoire(self) -> int:
        return systeme.memoire_processus(self.p.pid) if self.p and self.p.poll() is None else 0

    def arreter(self) -> None:
        p, self.p = self.p, None
        if p and p.poll() is None:
            try:
                p.stdin.close()  # fin normale : le processus sort de sa boucle
                p.wait(3)
            except (OSError, subprocess.TimeoutExpired):
                import psutil

                for q in [*psutil.Process(p.pid).children(recursive=True), p]:
                    q.kill()
