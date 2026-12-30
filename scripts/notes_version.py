"""Texte d'une version publiée sur GitHub, tiré de CHANGELOG.md. Tiroir l'affiche à l'utilisateur avant la mise à jour.

Usage : python scripts/notes_version.py v0.4.0 [Tiroir-Installation-0.4.0.exe]
Refuse un numéro différent de celui de tiroir/__init__.py ou absent du journal.
"""

import hashlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tiroir import __version__  # noqa: E402
from tiroir.maj import journal  # noqa: E402


def notes(etiquette: str, fichier: Path | None = None) -> str:
    if etiquette != f"v{__version__}":
        raise SystemExit(f"L'étiquette {etiquette} ne correspond pas à la version {__version__} de tiroir/__init__.py.")
    v = next((v for v in journal() if v["version"] == __version__), None)
    if not v or not v["points"]:
        raise SystemExit(f"CHANGELOG.md ne décrit pas la version {__version__}.")
    lignes = [f"- {p}" for p in v["points"]] + [
        "", "**Installer** : télécharger le fichier `.exe` ci-dessous et l'ouvrir. Windows 10 ou 11, en 64 bits, sans mot de passe administrateur.",
        "", "**Mettre à jour** : depuis la version 0.4.0, Tiroir le propose lui-même. Avant, ouvrir ce fichier par-dessus la version installée. Les réglages et les documents sont conservés.",
    ]
    if fichier:
        with open(fichier, "rb") as f:
            lignes += ["", f"SHA-256 : `{hashlib.file_digest(f, 'sha256').hexdigest()}`"]
    return "\n".join(lignes) + "\n"


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print(notes(sys.argv[1], Path(sys.argv[2]) if len(sys.argv) > 2 else None), end="")
