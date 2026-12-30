"""Vérifie que chaque programme livré trouve ses bibliothèques sur un Windows ordinaire, sans Visual C++ installé."""

import os
import sys
from pathlib import Path

import pefile

A_LIVRER = ("msvcp140", "vcruntime140", "concrt140", "vcomp140", "vccorlib140", "mfc", "python", "libomp")
systeme = {f.name.lower() for f in Path(os.environ["SystemRoot"], "System32").iterdir() if f.suffix.lower() in (".dll", ".drv")}


def importees(f: Path) -> set[str]:
    pe = pefile.PE(str(f), fast_load=True)
    pe.parse_data_directories([pefile.DIRECTORY_ENTRY[x] for x in ("IMAGE_DIRECTORY_ENTRY_IMPORT", "IMAGE_DIRECTORY_ENTRY_DELAY_IMPORT")])
    r = {e.dll.decode().lower() for t in ("DIRECTORY_ENTRY_IMPORT", "DIRECTORY_ENTRY_DELAY_IMPORT") for e in getattr(pe, t, [])}
    pe.close()
    return r


manque = {}
for racine in map(Path, sys.argv[1:]):  # chaque dossier doit se suffire à lui-même
    fichiers = [f for f in racine.rglob("*") if f.suffix.lower() in (".exe", ".dll", ".pyd")]
    livrees = {f.name.lower() for f in fichiers}
    for f in fichiers:
        for n in importees(f) - livrees:
            if n.startswith(("api-ms-win-", "ext-ms-")) or (n in systeme and not n.startswith(A_LIVRER)):
                continue
            manque.setdefault((racine.name, n), []).append(f.name)
    print(f"{racine.name} : {len(fichiers)} fichiers contrôlés")
for (r, n), f in sorted(manque.items()):
    print(f"MANQUE dans {r} : {n} (demandé par {', '.join(f[:3])}{'…' if len(f) > 3 else ''})")
sys.exit(bool(manque))
