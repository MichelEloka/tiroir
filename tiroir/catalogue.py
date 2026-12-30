"""Les modèles d'IA proposés, et celui qui convient à cet ordinateur.

Les chiffres viennent de scripts/evaluer_ia.py : mêmes questions, mêmes documents fictifs et mêmes consignes que l'application.
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path

from . import noms_ia, systeme

Go = 1 << 30
REFERENCE = 0.166  # secondes : durée de vecteurs.etalonner sur le PC de référence (4 cœurs lents d'un Core Ultra, 3 utilisés, sans carte graphique)
PETIT = 7 * Go  # un PC vendu avec moins de 8 Go : Windows montre toujours un peu moins que la mémoire vendue
RESERVE, CONFORT = 2.5 * Go, 4.5 * Go  # ce que Windows et Tiroir occupent, puis avec un navigateur et un traitement de texte
LENT, TROP_LENT = 40, 150  # secondes d'attente pour une réponse
ECART = 3  # bonnes réponses : en dessous, la différence entre deux modèles n'est pas significative et le plus rapide est conseillé

# Du plus léger au plus lourd. `secondes` : chargement et réponse sur le PC de référence, sans le complément. `justes` : moyenne de trois passages sur 49 questions, dont la réponse
# est dans les documents (31), dans une note (4) ou nulle part, et il faut alors l'avouer (14). `defaut` : pourquoi l'éviter, s'il y a lieu.
MODELES = [
    {"id": "qwen3.5-0.8b", "nom": "Qwen 3.5", "parametres": "0,8 milliard de paramètres", "surnom": "Minimal", "depot": "unsloth/Qwen3.5-0.8B-GGUF", "revision": "6ab461498e2023f6e3c1baea90a8f0fe38ab64d0", "fichier": "Qwen3.5-0.8B-Q8_0.gguf",
     "taille": 811843840, "sha256": "0ad885ffd4bb022fc4f0d33a3308fa108ef8613159d3b3a67e23abca056b7a6c", "memoire": 1320000000, "secondes": 14, "justes": 33, "sur": 49, "defaut": "Il se trompe souvent et invente parfois. Vérifiez toujours le document montré.", "licence": "Apache-2.0"},
    {"id": "qwen3.5-2b", "nom": "Qwen 3.5", "parametres": "2 milliards de paramètres", "surnom": "Léger", "depot": "unsloth/Qwen3.5-2B-GGUF", "revision": "f6d5376be1edb4d416d56da11e5397a961aca8ae", "fichier": "Qwen3.5-2B-Q4_K_M.gguf",
     "taille": 1280835840, "sha256": "aaf42c8b7c3cab2bf3d69c355048d4a0ee9973d48f16c731c0520ee914699223", "memoire": 1800000000, "secondes": 14, "justes": 38, "sur": 49, "defaut": "", "licence": "Apache-2.0"},
    {"id": "ministral-3-3b", "nom": "Ministral 3", "parametres": "3 milliards de paramètres", "surnom": "Équilibré", "depot": "mistralai/Ministral-3-3B-Instruct-2512-GGUF", "revision": "eb599d408350ea2bb60452cb86be7c7b2fc28227", "fichier": "Ministral-3-3B-Instruct-2512-Q4_K_M.gguf",
     "taille": 2147023008, "sha256": "9ed150d4367e68df0ac8e1540f6ddc65b42d0ee26378329d1ecbca60f93fc5f8", "memoire": 2800000000, "secondes": 33, "justes": 44, "sur": 49, "defaut": "", "licence": "Apache-2.0"},
    {"id": "gemma-4-e2b", "nom": "Gemma 4", "parametres": "4,6 milliards de paramètres", "surnom": "Rapide", "depot": "unsloth/gemma-4-E2B-it-GGUF", "revision": "0314792d7f1f7e229411f620751375812bb9faf2", "fichier": "gemma-4-E2B-it-Q4_K_M.gguf",
     "taille": 3106738272, "sha256": "740185b21d22ceb83a11c3aa62ad5842ef32c70f6096d756bbee85a1e4ec34b8", "memoire": 3720000000, "secondes": 10, "justes": 41, "sur": 49, "defaut": "", "licence": "Apache-2.0"},
]
PAR_ID = {m["id"]: m for m in MODELES}


def presenter(modele: str, taille: str = "") -> dict:
    """Nom et nombre de paramètres d'un modèle installé, proposé par Tiroir ou non."""
    connu = next((m for m in MODELES if m["fichier"] == modele), None)
    return {c: connu[c] for c in ("nom", "parametres")} if connu else noms_ia.presenter(modele, taille)


def fragile(modele: str) -> bool:
    """Modèle connu pour se tromper souvent : Tiroir ne le laisse pas inventer de catégories."""
    return any(m["defaut"] and m["fichier"] == modele for m in MODELES)


# --------------------------------------------------------------------------- l'ordinateur

def mesurer(dossier: Path, coeurs: int) -> dict:
    """Mémoire, processeur, disque, et un vrai calcul d'une demi-seconde : la fiche technique ne dit pas tout."""
    from .vecteurs import etalonner

    if essai := os.environ.get("TIROIR_PC"):  # pour les essais : « mémoire en Go, rythme, disque libre en Go, cœurs »
        go, rythme, disque, n = map(float, essai.split(","))
        return {"totale": int(go * Go), "disque": int(disque * Go), "coeurs": int(n), "rythme": rythme}
    m = systeme.memoire()
    try:
        rythme = REFERENCE / etalonner(systeme.racine() / "vecteurs", coeurs)
    except Exception:  # fichiers absents ou processeur trop ancien pour ce calcul : on suppose un PC modeste
        rythme = 0.5
    place = dossier
    while not place.exists():
        place = place.parent
    return {"totale": m["totale"], "disque": shutil.disk_usage(place).free, "coeurs": systeme.psutil.cpu_count(logical=False) or 1, "rythme": round(rythme, 2)}


def decrire(pc: dict) -> str:
    return f"{pc['coeurs']} cœurs, {round(pc['totale'] / Go)} Go de mémoire, {pc['disque'] / Go:.0f} Go libres sur le disque"


# --------------------------------------------------------------------------- le conseil

def duree(s: float) -> str:
    return f"{round(s / 5) * 5 or 5} s" if s < 90 else f"{round(s / 60)} min"


def _go(octets: float) -> str:
    return f"{octets / Go:.1f} Go".replace(".", ",")  # comme l'Explorateur de Windows


def conseiller(pc: dict, presents: set[str] = frozenset()) -> list[dict]:
    """Avis sur chaque modèle : « conseille », « possible », « prudence » (avec un avertissement) ou « impossible » (avec la raison)."""
    res = []
    for m in MODELES:
        secondes, present = m["secondes"] / max(pc["rythme"], 0.01), m["fichier"] in presents
        etat, raison = "possible", ""
        if m["memoire"] > pc["totale"] - RESERVE:
            etat, raison = "impossible", f"Demande {_go(m['memoire'])} de mémoire en plus de Windows : cet ordinateur n'en a pas assez."
        elif not present and pc["disque"] < m["taille"] + Go:
            etat, raison = "impossible", f"Demande {_go(m['taille'] + Go)} libres sur le disque."
        elif secondes > TROP_LENT:
            etat, raison = "impossible", f"Trop lent sur cet ordinateur : environ {duree(secondes)} par réponse."
        elif m["defaut"]:
            etat, raison = "prudence", m["defaut"]
        elif m["memoire"] > pc["totale"] - CONFORT:
            etat, raison = "prudence", "Il occupera presque toute la mémoire : fermez vos autres logiciels quand l'IA travaille."
        elif secondes > LENT:
            etat, raison = "prudence", f"Lent sur cet ordinateur : environ {duree(secondes)} par réponse."
        res.append({**{c: m[c] for c in ("id", "nom", "parametres", "surnom", "taille", "memoire", "justes", "sur", "fichier")}, "attente": duree(secondes), "etat": etat, "raison": raison, "present": present})
    bons = [m for m in res if m["etat"] == "possible"]
    if bons:
        meilleur = max(m["justes"] for m in bons)
        proches = [m for m in bons if m["justes"] >= meilleur - ECART]
        min(proches, key=lambda m: PAR_ID[m["id"]]["secondes"])["etat"] = "conseille"
    elif pc["totale"] < PETIT:  # aucun n'y est à l'aise : le plus petit, en gardant son avertissement
        m = min(res, key=lambda m: m["memoire"])
        if m["etat"] == "prudence" and PAR_ID[m["id"]]["secondes"] <= LENT * pc["rythme"]:
            m["etat"], m["raison"] = "conseille", "Choisi pour sa petite taille. Il se trompe parfois : vérifiez toujours le document montré."
    return res


# --------------------------------------------------------------------------- l'installateur

def fournis(dossier: Path) -> dict[str, Path]:
    """Modèles livrés à côté du fichier d'installation (clé USB) : aucun téléchargement."""
    return {m["id"]: f for m in MODELES for f in (dossier / m["fichier"], dossier / "modeles" / m["fichier"]) if f.is_file() and f.stat().st_size == m["taille"]}


SUITE = {"conseille": " - conseillé ici", "prudence": " - déconseillé ici"}


def ecrire_conseil(fichier: Path, donnees: Path, a_cote: Path) -> None:
    """Prépare la page « IA locale » de l'installateur : elle ne fait qu'afficher ce fichier."""
    from .ia import Ia

    ia = Ia(donnees, dict, systeme.coeurs_ia, lambda: None, lambda **_: None)
    deja = [m for m in ia.modeles() if m["avis"] != "lourd"]
    pc, usb = mesurer(donnees, systeme.coeurs_ia()), fournis(a_cote)
    avis = conseiller(pc, {m["modele"] for m in deja} | {PAR_ID[i]["fichier"] for i in usb})
    defaut = 0 if deja else next((n for n, m in enumerate(avis, 1) if m["etat"] == "conseille"), 0)
    lignes = ["[pc]", f"texte=Cet ordinateur : {decrire(pc)}.", f"nombre={len(avis)}", f"defaut={defaut}", f"deja={deja[0]['nom'] if deja else ''}"]
    for n, m in enumerate(avis, 1):
        origine = "fourni, sans téléchargement" if m["id"] in usb else "déjà présent" if m["present"] else f"{_go(m['taille'])} à télécharger"
        detail = m["raison"] if m["etat"] == "impossible" else f"{m['surnom']}. {origine[0].upper()}{origine[1:]}, environ {m['attente']} par réponse, {m['justes']} justes sur {m['sur']}"
        lignes += [f"[{n}]", f"id={m['id']}", f"nom={m['nom']}, {m['parametres']}{SUITE.get(m['etat'], '')}", f"detail={detail}", f"etat={m['etat']}", f"raison={m['raison']}"]
    fichier.write_text("\r\n".join(lignes) + "\r\n", "utf-16")  # le seul codage que Windows lit avec des accents dans un .ini


def choisir(ident: str, donnees: Path, a_cote: Path) -> None:
    """Choix fait dans l'installateur : copie le modèle fourni, ou note celui que Tiroir ira chercher à sa première ouverture."""
    if ident not in PAR_ID:
        return
    dossier = donnees / "modeles"
    dossier.mkdir(parents=True, exist_ok=True)
    m, source = PAR_ID[ident], fournis(a_cote).get(ident)
    if source and not (dossier / m["fichier"]).exists():
        partiel = dossier / f"{m['fichier']}.partiel"
        shutil.copyfile(source, partiel)  # l'empreinte est contrôlée au démarrage de Tiroir, avant tout usage
    (dossier / "a-telecharger.txt").write_text(ident, "utf-8")
