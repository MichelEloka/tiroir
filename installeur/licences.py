"""Rassemble les licences de tout ce qui est livré avec Tiroir (elles exigent d'accompagner le logiciel)."""

import re
import sys
from importlib.metadata import PackageNotFoundError, distribution
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent


def nom(exigence: str) -> str:
    return re.match(r"[\w.-]+", exigence)[0]


def livrees() -> list:
    """Bibliothèques de requirements.txt et celles dont elles dépendent."""
    a_voir = [nom(x) for x in (RACINE / "requirements.txt").read_text("utf-8").splitlines() if x.strip() and not x.startswith("#")]
    vues = {}
    while a_voir:
        n = re.sub(r"[-_.]+", "-", a_voir.pop()).lower()
        if n in vues:
            continue
        try:
            vues[n] = distribution(n)
        except PackageNotFoundError:  # dépendance d'un autre système
            continue
        a_voir += [nom(x) for x in vues[n].requires or [] if "extra ==" not in x]
    return [vues[n] for n in sorted(vues)]


blocs = []
for d in livrees():
    textes = [f.locate().read_text("utf-8", "replace") for f in d.files or [] if re.search(r"licen[cs]e|notice|copying", f.name, re.I) and f.suffix in ("", ".txt", ".md", ".rst")]
    m = d.metadata
    blocs.append((f"{m['Name']} {d.version}", "\n\n".join(textes) or f"Licence : {m.get('License-Expression') or m.get('License') or ', '.join(m.get_all('Classifier', []))}"))
blocs.append((f"Python {sys.version.split()[0]}", (Path(sys.base_prefix) / "LICENSE.txt").read_text("utf-8")))
blocs += [(f"Moteur d'IA : {f.stem}", f.read_text("utf-8", "replace")) for f in [*sorted((RACINE / "installeur/licences").glob("*.txt")), RACINE / "moteur/LICENSE-LLVM-OpenMP"]]
blocs.append(("Recherche par le sens : bekko-embedding-v1-a8m", (RACINE / "vecteurs/LICENCE.txt").read_text("utf-8")))
modules = RACINE / "interface/node_modules"
for p in ("react", "react-dom", "scheduler", "lucide-react", "@fontsource-variable/radio-canada", "@fontsource-variable/radio-canada-big"):
    blocs.append((f"Interface : {p}", (modules / p / "LICENSE").read_text("utf-8")))

trait = "=" * 78
Path(sys.argv[1]).write_text("Tiroir utilise les logiciels libres suivants.\n\n" + "\n\n".join(f"{trait}\n{t}\n{trait}\n\n{x.strip()}" for t, x in blocs) + "\n", "utf-8-sig", newline="\r\n")
print(f"{len(blocs)} licences rassemblées")
