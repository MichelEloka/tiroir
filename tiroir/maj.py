"""Mises à jour de Tiroir, prises parmi les versions publiées sur GitHub.

Tiroir lit la liste des versions quand sa fenêtre s'ouvre (réglable) et quand l'utilisateur le demande. Il n'envoie rien sur lui ni sur ses documents.
Rien n'est téléchargé ni installé sans son accord. Le fichier reçu doit avoir l'empreinte annoncée par GitHub, sinon il est effacé.
L'installateur remplace ensuite Tiroir : « /MAJ » affiche seulement l'avancement, puis rouvre la fenêtre.
"""

from __future__ import annotations

import hashlib
import http.client
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from datetime import date
from functools import lru_cache
from pathlib import Path

from . import __version__
from .base import Base, maintenant
from .telechargement import AGENT, Reception, Refuse

PUBLICATION = "https://github.com/MichelEloka/tiroir/releases/download/"
LISTE = "https://api.github.com/repos/MichelEloka/tiroir/releases?per_page=30"
if _essai := os.environ.get("TIROIR_MAJ"):  # serveur d'essai
    PUBLICATION, LISTE = f"{_essai}/", f"{_essai}/versions"
RECENTE = 3600  # une vérification automatique par heure suffit


def numero(version: str) -> tuple[int, ...]:
    """« v0.4.1 » → (0, 4, 1). Une version d'essai (« 1.0.0-beta ») ou illisible n'est jamais proposée : ()."""
    m = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", version or "")
    return tuple(map(int, m.groups())) if m else ()


def points(texte: str) -> list[str]:
    """Lignes à puces d'un texte Markdown, sans mise en forme : elles sont affichées telles quelles."""
    res = []
    for l in (texte or "").splitlines():
        if m := re.match(r"[-*] +(.+)", l):
            t = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", m[1])
            res.append(re.sub(r"\*\*|`", "", t).strip()[:400])
    return res[:30]


@lru_cache(1)
def journal() -> list[dict]:
    """CHANGELOG.md, livré avec l'application : la plus récente d'abord."""
    ici = Path(__file__)
    f = next((f for f in (ici.with_name("CHANGELOG.md"), ici.parent.parent / "CHANGELOG.md") if f.is_file()), None)
    if not f:
        return []
    blocs = re.split(r"^## (\d+\.\d+\.\d+)(?: — (.+))?$", f.read_text("utf-8"), flags=re.M)
    return [{"version": v, "date": d or "", "points": points(t)} for v, d, t in zip(blocs[1::3], blocs[2::3], blocs[3::3])]


def lire_versions(publiees: object) -> list[dict]:
    """Versions plus récentes que celle-ci, la plus récente d'abord. Sans fichier contrôlable, une version est ignorée."""
    res = []
    for p in publiees if isinstance(publiees, list) else []:
        n = numero(p.get("tag_name"))
        if not n or n <= numero(__version__) or p.get("draft") or p.get("prerelease"):
            continue
        version = ".".join(map(str, n))
        nom = f"Tiroir-Installation-{version}.exe"
        a = next((a for a in p.get("assets") or [] if a.get("name") == nom), {})
        empreinte = re.fullmatch(r"sha256:([0-9a-f]{64})", a.get("digest") or "")
        if empreinte and str(a.get("browser_download_url")).startswith(PUBLICATION) and isinstance(a.get("size"), int):
            res.append({"version": version, "date": str(p.get("published_at") or "")[:10], "points": points(p.get("body")),
                        "fichier": nom, "taille": a["size"], "adresse": a["browser_download_url"], "sha256": empreinte[1]})
    return sorted(res, key=lambda v: numero(v["version"]), reverse=True)


def installee() -> bool:
    """Vrai si Tiroir vient de son installateur, le seul à pouvoir le remplacer proprement."""
    return bool(getattr(sys, "frozen", False)) and Path(sys.executable).with_name("Désinstaller Tiroir.exe").exists()


def lancer_installateur(fichier: Path) -> subprocess.Popen:
    """Hors du groupe de processus de Tiroir, qui va être fermé."""
    return subprocess.Popen(
        [str(fichier), "/MAJ"], cwd=fichier.parent, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        env={c: v for c, v in os.environ.items() if not c.startswith("_PYI")},
    )


class MiseAJour(Reception):
    """phase : « » (rien en cours), « telechargement », « prete » (attend l'accord), « installation »."""

    def __init__(self, dossier: Path, base: Base, prevenir):
        super().__init__(dossier / "mises-a-jour", prevenir)
        self.base, self.phase = base, ""
        self.versions: list[dict] = []
        self.verifiee: str | None = None
        self.heure = 0.0

    def _regler(self, **v) -> None:
        self.base.regler(maj={**self.base.reglages()["maj"], **v})

    def demarrer(self) -> None:
        r = self.base.reglages()
        if r["maj"]["tentee"]:
            if numero(r["maj"]["tentee"]) > numero(__version__):
                self.erreur = f"La mise à jour vers la version {r['maj']['tentee']} n'a pas abouti. Tiroir {__version__} a été remis en place : vos réglages et vos documents sont intacts."
            self._regler(tentee="")
        if not r["pret"]:  # première installation : il n'y a rien à annoncer
            self._regler(vue=__version__)
        self._nettoyer()

    def _nettoyer(self) -> None:
        self._ranger(lambda f: (m := re.match(r"Tiroir-Installation-([\d.]+)\.exe", f.name)) and numero(m[1]) > numero(__version__))

    def _ranger(self, garder) -> None:
        for f in self.dossier.iterdir():
            if not garder(f):
                try:
                    f.unlink()
                except OSError:
                    pass  # l'installateur se ferme à peine : à la prochaine occasion

    def etat(self) -> dict:
        d = self.versions[0] if self.versions else None
        reportee = self.base.reglages()["maj"]["reportee"] == date.today().isoformat()
        return {
            "version": d and d["version"], "taille": d["taille"] if d else 0,
            "correction": bool(d) and numero(d["version"])[:2] == numero(__version__)[:2],
            "versions": [{c: v[c] for c in ("version", "date", "points")} for v in self.versions],
            "phase": self.phase, "fait": self.fait, "erreur": self.erreur, "verifiee": self.verifiee,
            "proposer": self.phase != "" or (bool(d or self.erreur) and not reportee),
        }

    def nouveautes(self) -> list[dict]:
        """Ce qui a changé depuis la dernière version utilisée, tant que l'utilisateur ne l'a pas lu."""
        vue = self.base.reglages()["maj"]["vue"]
        if vue == __version__:
            return []
        res = [v for v in journal() if numero(vue) < numero(v["version"]) <= numero(__version__)]
        return res if vue else res[:1]  # avant la 0.4.0, Tiroir ne notait pas la version utilisée

    def lues(self) -> None:
        self._regler(vue=__version__)
        self._nettoyer()

    # ---- recherche

    def verifier(self, auto: bool = False) -> None:
        """À l'ouverture (auto), une absence d'Internet ne dérange pas l'utilisateur."""
        if self.phase:
            return
        if auto and (not self.base.reglages()["maj"]["auto"] or time.time() - self.heure < RECENTE):
            return
        if not auto:
            self.erreur = ""
            self._regler(reportee="")
        try:
            demande = urllib.request.Request(LISTE, headers=AGENT | {"Accept": "application/vnd.github+json"})
            with urllib.request.urlopen(demande, timeout=10) as r:
                self.versions = lire_versions(json.loads(r.read(5_000_000)))
        except urllib.error.HTTPError as e:
            e.close()
            if not auto:
                raise Refuse("GitHub, qui publie les mises à jour, ne répond pas pour l'instant. Réessayez plus tard.") from None
        except (OSError, ValueError, http.client.HTTPException):
            if not auto:
                raise Refuse("Impossible de chercher une mise à jour. Vérifiez la connexion à Internet, puis réessayez.") from None
        else:
            self.verifiee, self.heure = maintenant(), time.time()
        self.prevenir()

    def plus_tard(self) -> None:
        """Repoussée : Tiroir la proposera à nouveau demain, ou quand l'utilisateur la demandera."""
        if self.phase in ("telechargement", "installation"):
            return
        self.phase, self.erreur = "", ""
        self._regler(reportee=date.today().isoformat())
        self.prevenir()

    # ---- téléchargement, puis installation

    def telecharger(self) -> None:
        if self.phase or not self.versions:
            return
        if not installee():
            self._rater("Cette copie de Tiroir n'a pas été posée par son installateur : téléchargez la nouvelle version sur sa page GitHub.")
            return
        self.phase, self.fait, self.erreur, self.stop = "telechargement", 0, "", threading.Event()
        threading.Thread(target=self._travail, args=(self.versions[0], self.stop), name="mise à jour", daemon=True).start()
        self.prevenir()

    def _travail(self, v: dict, stop: threading.Event) -> None:
        with self.verrou:
            self._ranger(lambda f: f.name.startswith(v["fichier"]))  # efface une version dépassée
            recu = not stop.is_set() and self.obtenir(v["adresse"], v["fichier"], v["taille"], v["sha256"], stop)
            if stop.is_set():
                return
            self.phase = "prete" if recu else ""
        self.prevenir()

    def annuler(self) -> None:
        if self.phase != "telechargement":
            return
        self.stop.set()
        with self.verrou:
            self.phase, self.fait = "", 0
            self._ranger(lambda f: f.suffix != ".partiel")
        self._regler(reportee=date.today().isoformat())
        self.prevenir()

    def arreter(self) -> None:
        self.stop.set()

    def installer(self) -> None:
        if self.phase != "prete":
            return
        v = self.versions[0]
        fichier = self.dossier / v["fichier"]
        self.phase = "installation"
        try:
            with open(fichier, "rb") as f:  # contrôlé une dernière fois : il a pu attendre plusieurs jours
                if hashlib.file_digest(f, "sha256").hexdigest() != v["sha256"]:
                    raise Refuse("Le fichier de mise à jour a changé depuis son téléchargement : il a été effacé. Réessayez.")
            self._regler(tentee=v["version"])
            p = lancer_installateur(fichier)
        except Refuse as e:
            fichier.unlink(missing_ok=True)
            self._rater(str(e))
        except OSError as e:
            self._rater(f"Windows n'a pas laissé la mise à jour s'ouvrir ({e.strerror or type(e).__name__}). Rien n'a été changé.")
        else:
            threading.Thread(target=self._surveiller, args=(p,), name="installateur", daemon=True).start()
            self.prevenir()

    def _surveiller(self, p: subprocess.Popen) -> None:
        """L'installateur ferme Tiroir pour le remplacer. S'il se termine avant, il n'a rien fait."""
        p.wait()
        if not self.stop.wait(3):
            self._rater("La mise à jour a été interrompue. Rien n'a été changé.")

    def _rater(self, message: str) -> None:
        self.phase, self.erreur = "", message
        self._regler(tentee="")
        self.prevenir()
