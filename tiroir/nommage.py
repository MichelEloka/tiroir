"""Composition du nom des fichiers et des dossiers, compatible avec Windows."""

from __future__ import annotations

import re
from pathlib import Path

ELEMENTS = {
    "date": "Date",
    "type": "Type",
    "emetteur": "Expéditeur",
    "numero": "Numéro",
    "objet": "Objet",
    "montant": "Montant TTC",
    "echeance": "Échéance",
    "origine": "Nom d'origine",
}
DOSSIERS = {"type": "Type", "annee": "Année", "mois": "Mois", "emetteur": "Expéditeur"}
NOMS_TYPES = {"facture": "Facture", "avoir": "Avoir", "devis": "Devis", "courrier": "Courrier", "autre": "Autre"}
DOSSIERS_TYPES = {"facture": "Factures", "avoir": "Avoirs", "devis": "Devis", "courrier": "Courriers", "autre": "Autres"}
FORMATS_DATE = {"AAAA-MM-JJ": "{a}-{m}-{j}", "AAAAMMJJ": "{a}{m}{j}", "JJ-MM-AAAA": "{j}-{m}-{a}", "AAAA-MM": "{a}-{m}"}
MOIS = "Janvier Février Mars Avril Mai Juin Juillet Août Septembre Octobre Novembre Décembre".split()
RESERVES = re.compile(r"^(con|prn|aux|nul|com\d|lpt\d)$", re.I)

MODELE_DEFAUT = {
    "elements": ["date", "type", "emetteur", "numero"],
    "separateur": "_",
    "espaces": "-",
    "format_date": "AAAA-MM-JJ",
    "dossiers": ["type", "annee"],
}


def nettoyer(t: object, longueur: int = 60) -> str:
    """Retire ce que Windows refuse, et tout ce qui pourrait sortir du dossier de sortie."""
    t = re.sub(r'[<>:"/\\|?*\x00-\x1f\x7f]', " ", str(t or ""))
    t = re.sub(r"\s+", " ", t)[:longueur].strip(" .-_")
    return f"{t}_" if RESERVES.match(t) else t


def _date(iso: str | None, modele: dict) -> str:
    if not iso:
        return ""
    a, m, j = iso.split("-")
    return FORMATS_DATE.get(modele.get("format_date"), FORMATS_DATE["AAAA-MM-JJ"]).format(a=a, m=m, j=j)


def nom_fichier(champs: dict, modele: dict, extension: str, origine: str = "") -> str:
    ttc = champs.get("total_ttc")
    valeurs = {
        "date": _date(champs.get("date_document"), modele),
        "type": NOMS_TYPES.get(champs.get("type"), "Autre"),
        "emetteur": champs.get("emetteur"),
        "numero": champs.get("numero"),
        "objet": champs.get("objet"),
        "montant": f"{ttc:.2f}€".replace(".", ",") if ttc is not None else "",
        "echeance": _date(champs.get("date_echeance"), modele),
        "origine": Path(origine).stem,
    }
    morceaux = []
    for e in modele.get("elements") or MODELE_DEFAUT["elements"]:
        texte = nettoyer(e[6:] if e.startswith("texte:") else valeurs.get(e))
        if texte:
            espace = modele.get("espaces", "-")
            morceaux.append(re.sub(r" ?- ?| ", lambda m: "-" if "-" in m[0] else espace, texte) if espace != " " else texte)
    base = modele.get("separateur", "_").join(morceaux)[:150].strip(" .") or nettoyer(Path(origine).stem) or "document"
    return f"{base}_{extension.lower()}" if RESERVES.match(base) else base + extension.lower()


def sous_dossier(champs: dict, modele: dict) -> Path:
    iso = champs.get("date_document")
    valeurs = {
        "type": DOSSIERS_TYPES.get(champs.get("type"), "Autres"),
        "annee": iso[:4] if iso else "Sans date",
        "mois": f"{iso[5:7]} {MOIS[int(iso[5:7]) - 1]}" if iso else "Sans date",
        "emetteur": nettoyer(champs.get("emetteur")) or "Expéditeur inconnu",
    }
    return Path(*[valeurs[d] for d in modele.get("dossiers", []) if d in valeurs])


def chemin_libre(dossier: Path, nom: str) -> Path:
    """Ajoute (2), (3)… plutôt que d'écraser un fichier existant."""
    cible, n = dossier / nom, 2
    while cible.exists():
        cible = dossier / f"{Path(nom).stem} ({n}){Path(nom).suffix}"
        n += 1
    return cible
