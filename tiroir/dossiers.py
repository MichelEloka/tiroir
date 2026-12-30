"""Les dossiers d'entrée, autant que l'utilisateur en veut, et le dossier de sortie de chacun.

Le dossier de sortie principal reçoit ce qui n'arrive d'aucun d'eux : fichiers glissés dans Tiroir, e-mails, dossier analysé une seule fois.
"""

from pathlib import Path

MAXIMUM = 100


def couples(r: dict) -> list[tuple[Path, Path]]:
    return [(Path(x["entree"]), Path(x["sortie"])) for x in (r, *r["autres"]) if x["entree"] and x["sortie"]]


def entrees(r: dict) -> list[Path]:
    return [e for e, _ in couples(r)]


def principale(r: dict) -> Path:
    return Path(r["principale"] or r["sortie"])


def sorties(r: dict) -> list[Path]:
    """La principale d'abord. Sans répétition : plusieurs entrées peuvent partager la même sortie."""
    return list(dict.fromkeys([*([principale(r)] if r["principale"] or r["sortie"] else []), *(s for _, s in couples(r))]))


def arrivee(fichier: Path, r: dict) -> Path | None:
    """Dossier d'entrée où se trouve ce fichier. Si l'un est dans l'autre, le plus précis l'emporte."""
    return max((e for e in entrees(r) if fichier.is_relative_to(e)), key=lambda e: len(e.parts), default=None)


def sortie_de(d: dict, r: dict) -> Path:
    """Où ranger ce document. Si son dossier d'entrée n'est plus dans la liste, il garde la sortie qu'il avait."""
    if d.get("dossier"):
        for e, s in couples(r):
            if e == Path(d["dossier"]):
                return s
        if d.get("racine") and Path(d["racine"]).is_dir():
            return Path(d["racine"])
    return principale(r)


def situer(dossier: Path, r: dict) -> str:
    """« Factures › 2026 », précédé du dossier de sortie quand il y en a plusieurs."""
    racines = sorties(r)
    racine = max((s for s in racines if dossier.is_relative_to(s)), key=lambda s: len(s.parts), default=None)
    if racine is None:
        return str(dossier)
    parties = dossier.relative_to(racine).parts
    if len(racines) > 1:
        return " › ".join((racine.name or str(racine), *parties))
    return " › ".join(parties) or "le dossier de sortie"
