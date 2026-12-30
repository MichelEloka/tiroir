"""Mesure la qualité de lecture sur des documents dont les réponses sont connues.

Usage : python scripts/evaluer.py [dossier] [--ia moteur:modele] [--sans-carte]
Fonctionne aussi avec les échantillons du client, s'ils sont accompagnés d'un attendu.json.
"""

import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))
from tiroir import regles, systeme  # noqa: E402
from tiroir.traitement import Tiroir  # noqa: E402


def main() -> int:
    args = sys.argv[1:]
    ia = args[args.index("--ia") + 1] if "--ia" in args else ""
    libres = [a for a in args if not a.startswith("--") and a != ia]
    source = Path(libres[0]) if libres else RACINE / "exemples"
    attendu = json.loads((source / "attendu.json").read_text("utf-8"))
    tmp = Path(tempfile.mkdtemp(prefix="tiroir-eval-"))
    shutil.copytree(source, tmp / "entree")
    t = Tiroir(tmp / "donnees")
    config = {"connectee": False}
    if ia:
        moteur, modele = ia.split(":", 1)
        config = {"connectee": True, "auto": False, "moteur": moteur, "modele": modele, "usage": "econome", "repos": 60, "carte_graphique": "--sans-carte" not in args}
    t.base.regler(pret=True, entree=str(tmp / "entree"), sortie=str(tmp / "sortie"), frequence={"mode": "manuel"}, mes_noms=["Société Modèle"], ia=config)
    for f in (tmp / "entree").iterdir():
        os.utime(f, (time.time() - 60,) * 2)
    debut, pic = time.time(), 0
    t.analyser_dossier()
    while t._un_document():
        pic = max(pic, t.lecteur.memoire())
    duree = time.time() - debut
    justes = total = faux_classes = 0
    docs = t.base.lire("SELECT * FROM documents ORDER BY id")
    for d in docs:
        v = attendu.get(d["origine"], {})
        if v.get("doublon"):
            total += 1
            justes += any(x["empreinte"] == d["empreinte"] and x["statut"] == "doublon" for x in docs)
            continue
        if d["statut"] == "doublon":
            continue
        erreurs = {}
        for c, bon in v.items():
            if c == "a_verifier":
                total += 1
                justes += d["statut"] == "verifier"
                continue
            total += 1
            lu = d[c]
            ok = abs((lu or 0) - bon) < 0.005 if isinstance(bon, float) and lu is not None else regles.cle(str(lu)) == regles.cle(str(bon))
            justes += ok
            if not ok:
                erreurs[c] = (lu, bon)
        if erreurs and d["statut"] == "classe":
            faux_classes += 1
        if erreurs or d["statut"] != "classe" or "-v" in args:
            print(f"{d['origine']:32} {d['statut']:9} {d['methode']:8} {d['duree_ms'] / 1000:5.1f}s ia={d['avec_ia']} {erreurs or ''} {[x[1] for x in json.loads(d['doutes'])]}")
    n = {s: sum(d["statut"] == s for d in docs) for s in ("classe", "verifier", "doublon", "erreur")}
    print(f"\nChamps justes : {justes}/{total}  |  {n}  |  classés avec une erreur : {faux_classes}  |  {duree:.0f} s, lecture {pic / 1e6:.0f} Mo au plus")
    print(f"Service : {systeme.memoire_service() / 1e6:.0f} Mo")
    t.arreter()
    t.base.fermer()
    shutil.rmtree(tmp, ignore_errors=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
