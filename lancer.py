"""Lance Tiroir sans dépendre du dossier courant (utilisé par le raccourci et le démarrage de Windows)."""

import os
import sys
from pathlib import Path

if not getattr(sys, "frozen", False):
    racine = Path(__file__).resolve().parent
    sys.path.insert(0, str(racine))
    os.environ["PYTHONPATH"] = str(racine)

from tiroir.__main__ import main  # noqa: E402

if __name__ == "__main__":
    main()
