"""Transforme un texte en vecteur : deux textes de sens proche ont des vecteurs proches, même avec d'autres mots.

Le dictionnaire et la table des mots restent sur le disque et ne sont lus que pour les mots rencontrés :
le modèle entier pèse plus de 100 Mo, mais n'en occupe qu'une petite partie en mémoire.
Les fichiers sont fabriqués par scripts/preparer_vecteurs.py. Ce module ne tourne que dans le processus de lecture.
"""

from __future__ import annotations

import sqlite3
import time
from functools import lru_cache
from pathlib import Path

DIMENSION = 384
MAXI = 512  # mots lus par passage


class Dictionnaire:
    """Découpage « BPE » : part des lettres et réunit les morceaux dans l'ordre appris par le modèle."""

    def __init__(self, fichier: Path):
        self.c = sqlite3.connect(f"{fichier.resolve().as_uri()}?mode=ro&immutable=1", uri=True, check_same_thread=False)
        self.debut, self.fin, self.vide = (self._numero(m) for m in ("<bos>", "<eos>", "<pad>"))
        self.mot = lru_cache(maxsize=20_000)(self._mot)

    def _numero(self, m: str) -> int | None:
        r = self.c.execute("SELECT i FROM mots WHERE m=?", (m,)).fetchone()
        return r[0] if r else None

    def _rang(self, a: str, b: str) -> int | None:
        r = self.c.execute("SELECT r FROM fusions WHERE p=?", (f"{a} {b}",)).fetchone()
        return r[0] if r else None

    def _mot(self, mot: str) -> tuple[int, ...]:
        s: list[str] = []
        for lettre in mot:
            s += [lettre] if self._numero(lettre) is not None else [f"<0x{o:02X}>" for o in lettre.encode()]
        rangs = [self._rang(a, b) for a, b in zip(s, s[1:])]
        while any(r is not None for r in rangs):
            i = min((r, i) for i, r in enumerate(rangs) if r is not None)[1]
            s[i : i + 2] = [s[i] + s[i + 1]]
            del rangs[i]
            if i > 0:
                rangs[i - 1] = self._rang(s[i - 1], s[i])
            if i < len(rangs):
                rangs[i] = self._rang(s[i], s[i + 1])
        return tuple(n for m in s if (n := self._numero(m)) is not None)

    def numeros(self, texte: str) -> list[int]:
        ids = [self.debut]
        for mot in texte.split():
            ids += self.mot("▁" + mot[:200])
            if len(ids) >= MAXI:
                break
        return [*ids[: MAXI - 1], self.fin]


class Vecteurs:
    def __init__(self, dossier: Path, coeurs: int):
        import numpy as np
        import onnxruntime as ort

        self.dictionnaire = Dictionnaire(dossier / "dictionnaire.db")
        self.mots, self.echelles = (np.load(dossier / f"{n}.npy", mmap_mode="r") for n in ("mots", "echelles"))
        o = ort.SessionOptions()
        o.intra_op_num_threads, o.inter_op_num_threads, o.enable_cpu_mem_arena = coeurs, 1, False
        self.reseau = ort.InferenceSession(str(dossier / "reseau.onnx"), o, providers=["CPUExecutionProvider"])

    def calculer(self, textes: list[str], lot: int = 8):
        """Un vecteur de longueur 1 par texte."""
        import numpy as np

        res = np.zeros((len(textes), DIMENSION), np.float32)
        ids = [self.dictionnaire.numeros(t) for t in textes]
        ordre = sorted(range(len(ids)), key=lambda i: len(ids[i]))  # des textes de même taille ensemble : moins de vide à calculer
        for k in range(0, len(ordre), lot):
            groupe = ordre[k : k + lot]
            n = max(len(ids[i]) for i in groupe)
            grille = np.array([ids[i] + [self.dictionnaire.vide] * (n - len(ids[i])) for i in groupe], np.int64)
            masque = np.array([[1] * len(ids[i]) + [0] * (n - len(ids[i])) for i in groupe], np.int64)
            entree = self.mots[grille].astype(np.float32) * self.echelles[grille]
            sortie = self.reseau.run(None, {"mots": entree, "attention_mask": masque})[0]
            v = (sortie * masque[..., None]).sum(1) / masque.sum(1, keepdims=True)
            res[groupe] = v / np.linalg.norm(v, axis=1, keepdims=True)
        return res


def etalonner(dossier: Path, coeurs: int) -> float:
    """Durée d'un calcul fixe, de même nature que celui d'un modèle d'IA. Sert à estimer sa vitesse sur cet ordinateur."""
    v, textes = Vecteurs(dossier, coeurs), ["Le présent contrat est conclu pour une durée de trois ans, renouvelable par tacite reconduction. " * 6] * 16
    v.calculer(textes)  # premier passage à vide : chargement
    durees = []
    for _ in range(3):
        debut = time.perf_counter()
        v.calculer(textes)
        durees.append(time.perf_counter() - debut)
    return min(durees)
