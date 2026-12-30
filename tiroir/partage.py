"""Les réglages dans un fichier : pour les donner à un collègue, ou les retrouver sur un autre ordinateur.

Le fichier ne dit rien des documents ni de cet ordinateur : ni dossiers, ni modèle d'IA, ni messagerie connectée.
Un fichier reçu vient peut-être de quelqu'un d'autre : le service contrôle tout comme une saisie, et ignore ce qu'il ne connaît pas.
"""

from __future__ import annotations

import json
from datetime import date

from . import nommage
from .categories import BASE, propre
from .recit import enumerer

FORMAT = 1
IA = ("usage", "repos", "resumes", "reponses")
MAIL = ("surveiller", "filtres", "tous", "texte", "remonter", "frequence")
NOMS = {
    "nom": "Nom des fichiers et rangement", "regles": "Règles", "categories": "Catégories", "messagerie": "E-mails à prendre", "mes_noms": "Vos noms",
    "rythme": "Fréquence et alertes", "assistant": "Assistant", "affichage": "Affichage",
}
SIMPLES = {"nom": ("modele",), "rythme": ("frequence", "alertes", "alerte_jours"), "affichage": ("theme", "affichage", "noms")}  # réglages repris tels quels
EXEMPLE = {
    "type": "facture", "date_document": "2026-12-15", "emetteur": "Fournisseur A", "numero": "F2451",
    "objet": "Entretien chaudière", "total_ttc": 248.4, "date_echeance": "2027-01-14",
}
JOURS = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")


# --------------------------------------------------------------------------- écrire


def exporter(base, version: str, quand: str) -> bytes:
    r, toutes = base.reglages(), base.categories.toutes()
    citees = {c for x in r["regles"] for c in (x["si"]["type"], x["categorie"])}
    groupes = {g: {c: r[c] for c in cles} for g, cles in SIMPLES.items()}
    groupes["assistant"] = {c: r["ia"][c] for c in IA}
    groupes["categories"] = [{"cle": c, "nom": x["nom"]} for c, x in toutes.items() if c not in BASE and (x["origine"] == "utilisateur" or c in citees)]
    groupes["regles"] = [{c: v for c, v in x.items() if c != "id"} for x in r["regles"]]
    groupes["mes_noms"] = r["mes_noms"]
    if r["messagerie"]["filtres"] or r["messagerie"]["tous"]:
        groupes["messagerie"] = {c: r["messagerie"][c] for c in MAIL}
    contenu = {"application": "Tiroir", "contenu": "réglages", "format": FORMAT, "version": version, "date": quand, "reglages": {g: groupes[g] for g in NOMS if groupes.get(g)}}
    return json.dumps(contenu, ensure_ascii=False, indent=2).encode()


# --------------------------------------------------------------------------- lire


def ouvrir(texte: object) -> dict:
    """Le fichier reçu, réduit à ce que Tiroir connaît. Lève ValueError avec une explication pour l'utilisateur."""
    try:
        f = json.loads(str(texte or ""))
    except (ValueError, RecursionError):
        f = None
    if not isinstance(f, dict) or f.get("application") != "Tiroir" or not isinstance(f.get("reglages"), dict):
        raise ValueError("Ce fichier n'est pas un fichier de réglages de Tiroir.")
    if not isinstance(f.get("format"), int) or f["format"] > FORMAT:
        raise ValueError("Ce fichier vient d'une version plus récente de Tiroir. Mettez Tiroir à jour, puis réessayez.")
    groupes = {g: f["reglages"][g] for g in NOMS if f["reglages"].get(g)}
    for g, v in groupes.items():
        if not isinstance(v, list if g in ("regles", "categories", "mes_noms") else dict):
            raise ValueError("Ce fichier est abîmé : il n'a pas été chargé.")
    try:
        quand = date.fromisoformat(str(f.get("date"))[:10]).isoformat()
    except ValueError:
        quand = ""
    return {"date": quand, "groupes": groupes}


def categories(groupes: dict) -> dict[str, str]:
    """Clé dans le fichier → nom. La même catégorie peut avoir une autre clé ici."""
    noms = {str(c["cle"]): propre(str(c["nom"])[:60]) for c in groupes.get("categories", [])[:100]}
    return {c: n for c, n in noms.items() if n and c not in BASE}


def reglages(groupes: dict, r: dict) -> dict:
    """Ce qui devient un réglage ordinaire. Les noms de l'utilisateur s'ajoutent aux siens."""
    res = {c: groupes[g][c] for g, cles in SIMPLES.items() if g in groupes for c in cles if c in groupes[g]}
    if "assistant" in groupes:
        res["ia"] = {c: v for c, v in groupes["assistant"].items() if c in IA}
    if "mes_noms" in groupes:
        res["mes_noms"] = list(dict.fromkeys([*r["mes_noms"], *map(str, groupes["mes_noms"])]))
    return res


def regles(groupes: dict, r: dict, vers: dict[str, str]) -> list[dict]:
    """Les règles d'ici, puis celles du fichier qui n'y sont pas déjà. `vers` : clé de catégorie dans le fichier → clé ici."""
    def ici(c: object) -> str:
        c = str(c or "")
        return c if not c or c in BASE else vers.get(c, "?")

    recues = [{**{c: v for c, v in x.items() if c != "id"}, "categorie": ici(x.get("categorie")), "si": {**x["si"], "type": ici(x["si"].get("type"))}} for x in groupes.get("regles", [])]
    deja = [{c: v for c, v in x.items() if c != "id"} for x in r["regles"]]
    return [*r["regles"], *(x for x in recues if x not in deja)]


def messagerie(groupes: dict, r: dict) -> dict:
    ici, recu = r["messagerie"], {c: v for c, v in groupes["messagerie"].items() if c in MAIL}
    lignes = [*ici["filtres"], *(f for f in recu.get("filtres", []) if f not in ici["filtres"])]
    surveiller = recu.get("surveiller", "deux") if not ici["filtres"] or recu.get("surveiller") == ici["surveiller"] else "deux"
    return {**ici, **recu, "filtres": lignes, "surveiller": surveiller}


# --------------------------------------------------------------------------- expliquer


def _suite(noms: list[str], maxi: int = 6) -> str:
    return ", ".join(noms[:maxi]) + (f" et {len(noms) - maxi} de plus" if len(noms) > maxi else "")


def _rythme(f: dict) -> str:
    return {
        "continu": "Dès l'arrivée", "heure": "Toutes les heures", "jour": f"Chaque jour à {f['heure']}",
        "semaine": f"Chaque {JOURS[f['jour']]} à {f['heure']}", "manuel": "À la demande",
    }[f["mode"]]


def decrire(groupes: dict, prets: dict, regles_: list[dict]) -> list[dict]:
    """Une ligne par groupe, en mots simples. `prets` : les réglages contrôlés."""
    def dire(g: str) -> str:
        if g == "nom":
            return f"Par exemple : {nommage.nom_fichier(EXEMPLE, prets['modele'], '.pdf')}"
        if g == "regles":
            return _suite([x["nom"] for x in regles_])
        if g == "categories":
            return _suite(list(categories(groupes).values()))
        if g == "messagerie":
            m = prets["messagerie"]
            lignes = [" + ".join(filter(None, (f["expediteur"], f["titre"] and f"titre « {f['titre']} »"))) for f in m["filtres"]]
            return "Tous les e-mails avec une pièce jointe" if m["tous"] else _suite(lignes)
        if g == "mes_noms":
            return _suite([str(n) for n in groupes[g]])
        if g == "rythme":
            a = prets["alertes"]
            quoi = [*(["à l'arrivée d'un devis ou d'une facture"] if a["documents"] else []), *([f"{prets['alerte_jours']} jours avant une échéance"] if a["echeances"] else []), *(["si une source se déconnecte"] if a["sources"] else [])]
            return f"{_rythme(prets['frequence'])}, " + (f"alerte {enumerer(quoi)}" if quoi else "sans alerte")
        if g == "assistant":
            return f"Réponses {'développées' if prets['ia']['reponses'] == 'developpees' else 'courtes'}, {'un' if prets['ia']['resumes'] else 'sans'} résumé par document"
        return {"auto": "Couleurs de Windows", "clair": "Thème clair", "sombre": "Thème sombre"}[prets["theme"]] + (", noms d'origine" if prets["noms"] == "origine" else "")

    return [{"cle": g, "nom": NOMS[g], "detail": d} for g in groupes if (d := dire(g))]
