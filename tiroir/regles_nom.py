"""Règles de l'utilisateur : quels fichiers, sous quel nom, dans quel dossier et à quel moment.

Une règle a des conditions sur le fichier (son nom, son extension), connues sans le lire, et des conditions sur son contenu
(catégorie, expéditeur, mots du texte), connues après la lecture. La première règle qui convient l'emporte.
Une règle peut viser des fichiers que Tiroir ne sait pas lire (plans, vidéos, archives) : ils sont renommés sans être lus.
"""

from __future__ import annotations

import fnmatch
import re
import time
from pathlib import Path

from . import nommage
from .regles import cle, sans_accent

JAMAIS = {  # fichiers en cours de copie, raccourcis et programmes : aucune règle ne les prend
    "", ".tmp", ".crdownload", ".part", ".partial", ".download", ".opdownload", ".lock", ".ini", ".lnk", ".url", ".exe", ".dll", ".msi", ".bat", ".cmd", ".ps1", ".vbs", ".js",
    ".scr", ".sys", ".db", ".db-wal", ".db-shm", ".ds_store",
}
MODES = ("continu", "heure", "jour", "semaine", "manuel")
CONDITIONS = {"nom": "", "extensions": [], "type": "", "emetteur": "", "texte": ""}


# --------------------------------------------------------------------------- contrôle


def verifier_frequence(f: object) -> dict:
    if not isinstance(f, dict) or f.get("mode") not in MODES or not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", str(f.get("heure", "20:00"))):
        raise ValueError("Cette fréquence n'est pas valide.")
    return {"mode": f["mode"], "heure": str(f.get("heure", "20:00")), "jour": min(max(int(f.get("jour") or 0), 0), 6)}


def verifier_modele(m: dict) -> dict:
    if not isinstance(m, dict) or not m.get("elements") or any(e not in nommage.ELEMENTS and not str(e).startswith("texte:") for e in m["elements"]):
        raise ValueError("Le nom doit contenir au moins un élément.")
    if m.get("separateur") not in ("_", "-", " ", " - ") or m.get("espaces") not in ("-", " ", "_") or m.get("format_date") not in nommage.FORMATS_DATE:
        raise ValueError("Ce modèle de nom n'est pas valide.")
    if any(d not in nommage.DOSSIERS and not str(d).startswith("texte:") for d in m.get("dossiers", [])):
        raise ValueError("Ce rangement n'est pas valide.")
    return {c: m[c] for c in ("elements", "separateur", "espaces", "format_date")} | {"dossiers": list(m.get("dossiers", []))}


def verifier(regles: object, categories: dict) -> list[dict]:
    """Règles contrôlées et complétées. Lève ValueError avec une explication pour l'utilisateur."""
    res, vues = [], set()
    if not isinstance(regles, list) or len(regles) > 50:
        raise ValueError("Cinquante règles au plus.")
    for r in regles:
        si = {**CONDITIONS, **{c: v for c, v in (r.get("si") or {}).items() if c in CONDITIONS}}
        nom = " ".join(str(r.get("nom") or "").split())[:60] or "Règle sans nom"
        ext = si["extensions"] if isinstance(si["extensions"], list) else re.split(r"[\s,;]+", str(si["extensions"]))
        si = {c: " ".join(str(v or "").split())[:200] for c, v in si.items() if c != "extensions"} | {"extensions": list(dict.fromkeys(e for e in ("." + str(x).strip().lower().lstrip("*. ") for x in ext) if e != "."))[:30]}
        if refusees := [e for e in si["extensions"] if e in JAMAIS or not re.fullmatch(r"\.[a-z0-9]{1,12}", e)]:
            raise ValueError(f"Règle « {nom} » : Tiroir ne touche pas aux fichiers {', '.join(refusees)}.")
        if not any(si.values()):
            raise ValueError(f"Règle « {nom} » : indiquez au moins une condition.")
        for c in (si["type"], r.get("categorie") or ""):
            if c and c not in categories:
                raise ValueError(f"Règle « {nom} » : cette catégorie n'existe plus.")
        ident = r.get("id")
        if not isinstance(ident, int) or ident in vues:
            ident = max([int(time.time() * 1000), *vues]) + 1
        vues.add(ident)
        res.append({
            "id": ident, "nom": nom, "actif": r.get("actif", True) is True, "si": si, "categorie": r.get("categorie") or "", "direct": r.get("direct") is True,
            "modele": verifier_modele(r["modele"]) if r.get("modele") else None,
            "frequence": verifier_frequence(r["frequence"]) if r.get("frequence") and sur_fichier({"si": si}) else None,
        })
    return res


# --------------------------------------------------------------------------- correspondance


def sur_fichier(r: dict) -> bool:
    return bool(r["si"]["nom"] or r["si"]["extensions"])


def _ressemble(attendu: str, nom: str) -> bool:
    """« facture, invoice » : l'un de ces mots. « scan_* » : toute la forme du nom, avec ou sans l'extension."""
    n = sans_accent(nom).lower()
    for m in sans_accent(attendu).lower().split(","):
        m = m.strip()
        if m and (any(fnmatch.fnmatchcase(x, m) for x in (n, Path(n).stem)) if set("*?") & set(m) else m in n):
            return True
    return False


def _contient(attendu: str, texte: str) -> bool:
    t = f" {cle(texte)} "
    return any(cle(m) and f" {cle(m)}" in t for m in attendu.split(","))


def _fichier_convient(si: dict, nom: str) -> bool:
    return (not si["extensions"] or Path(nom).suffix.lower() in si["extensions"]) and (not si["nom"] or _ressemble(si["nom"], nom))


def pour_fichier(regles: list[dict], nom: str) -> dict | None:
    """Règle qui prend ce fichier d'après son nom, sans l'ouvrir."""
    if Path(nom).suffix.lower() in JAMAIS:
        return None
    return next((r for r in regles if r["actif"] and sur_fichier(r) and _fichier_convient(r["si"], nom)), None)


def convient(r: dict, d: dict) -> bool:
    si = r["si"]
    return (
        _fichier_convient(si, d["origine"])
        and (not si["type"] or d["type"] in (si["type"], r["categorie"] or si["type"]))  # déjà passé dans la catégorie voulue par la règle
        and (not si["emetteur"] or _contient(si["emetteur"], d["emetteur"] or ""))
        and (not si["texte"] or _contient(si["texte"], d["texte"] or ""))
    )


def choisir(regles: list[dict], d: dict) -> dict | None:
    """Première règle active dont toutes les conditions sont remplies par ce document."""
    return next((r for r in regles if r["actif"] and convient(r, d)), None)


def remplacer_categorie(regles: list[dict], ancienne: str, nouvelle: str) -> list[dict]:
    """Une catégorie supprimée est remplacée dans les règles aussi."""
    return [{**r, "categorie": nouvelle if r["categorie"] == ancienne else r["categorie"], "si": {**r["si"], "type": nouvelle if r["si"]["type"] == ancienne else r["si"]["type"]}} for r in regles]
