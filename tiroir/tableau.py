"""Chiffres du tableau de bord et liste filtrée des documents."""

from __future__ import annotations

import calendar
import re
from datetime import date, timedelta

from .base import LEGERES, Base

VISIBLES = "statut NOT IN ('ignore')"
SIGNE = "(CASE type WHEN 'avoir' THEN -ABS(total_ttc) ELSE total_ttc END)"


def periode(nom: str, jour: date | None = None) -> tuple[str, str]:
    j = jour or date.today()
    if nom == "mois":
        return j.replace(day=1).isoformat(), j.replace(day=calendar.monthrange(j.year, j.month)[1]).isoformat()
    if nom == "trimestre":
        return (j - timedelta(days=89)).isoformat(), j.isoformat()
    if nom == "annee":
        return f"{j.year}-01-01", f"{j.year}-12-31"
    debut = date(j.year - 1, j.month, 1)
    debut = date(debut.year + debut.month // 12, debut.month % 12 + 1, 1)
    return debut.isoformat(), j.replace(day=calendar.monthrange(j.year, j.month)[1]).isoformat()


def requete_fts(q: str) -> str:
    """Transforme une saisie libre en recherche par préfixes, sans syntaxe spéciale."""
    mots = re.findall(r"[^\W_]+", q, re.UNICODE)
    return " ".join(f'"{m}"*' for m in mots[:8])


def conditions(f: dict) -> tuple[str, list]:
    ou, args = [VISIBLES], []
    if f.get("emetteur") == "-":  # le dossier « Sans expéditeur »
        ou.append("emetteur IS NULL")
        f = {**f, "emetteur": None}
    for c in ("type", "statut", "suivi", "emetteur", "source"):
        if f.get(c):
            ou.append(f"{c}=?")
            args.append(f[c])
    if f.get("retard"):
        ou.append("suivi='a_payer' AND date_echeance<?")
        args.append(date.today().isoformat())
    if f.get("du"):
        ou.append("date_document>=?")
        args.append(f["du"])
    if f.get("au"):
        ou.append("date_document<=?")
        args.append(f["au"])
    for c, colonne in (("recu", "recu"), ("fichier", "date_fichier")):  # jour, ou jour et heure
        if f.get(f"{c}_du"):
            ou.append(f"{colonne} BETWEEN ? AND ?")
            args += [f[f"{c}_du"], f[f"{c}_au"]]
    if f.get("q") and requete_fts(f["q"]):
        ou.append("id IN (SELECT rowid FROM recherche WHERE recherche MATCH ?)")
        args.append(requete_fts(f["q"]))
    return " AND ".join(ou), args


TRIS = {
    "recent": "recu DESC, id DESC", "date": "date_document IS NULL, date_document DESC, id DESC", "ancien": "date_document IS NULL, date_document, id",
    "montant": "total_ttc IS NULL, total_ttc DESC", "petit": "total_ttc IS NULL, total_ttc", "echeance": "date_echeance IS NULL, date_echeance, id", "nom": "nom_de(COALESCE(sortie, origine)) COLLATE NOCASE", "origine": "origine COLLATE NOCASE", "emetteur": "emetteur IS NULL, emetteur COLLATE NOCASE, date_document DESC",
}


def lister(base: Base, f: dict, limite: int = 50, debut: int = 0) -> dict:
    ou, args = conditions(f)
    total = base.un(f"SELECT COUNT(*) n, SUM(CASE WHEN type IN ('facture','avoir') THEN {SIGNE} END) ttc FROM documents WHERE {ou}", *args)
    docs = base.lire(
        f"SELECT {LEGERES} FROM documents WHERE {ou} ORDER BY {TRIS.get(f.get('tri'), TRIS['recent'])} LIMIT ? OFFSET ?", *args, limite, debut
    )
    return {"total": total["n"], "somme": round(total["ttc"] or 0, 2), "documents": docs}


def extraits(base: Base, q: str, idents: list[int]) -> dict[int, str]:
    """Le bout de texte où se trouve le mot cherché, entre \x02 et \x03."""
    if not requete_fts(q) or not idents:
        return {}
    return {r["i"]: r["s"] for r in base.lire(
        f"SELECT rowid i, snippet(recherche, 4, char(2), char(3), '…', 18) s FROM recherche WHERE recherche MATCH ? AND rowid IN ({','.join('?' * len(idents))})",
        requete_fts(q), *idents) if "\x02" in r["s"]}


def classement(base: Base, f: dict) -> dict:
    """Combien de documents par type, par année, par mois et par expéditeur. Chaque compte tient compte des autres filtres."""
    def compter(expression: str, *sauf: str) -> list[dict]:
        ou, args = conditions({c: v for c, v in f.items() if c not in sauf})
        return base.lire(f"SELECT {expression} v, COUNT(*) n, MAX(date_document) d FROM documents WHERE {ou} GROUP BY 1", *args)

    par_mois, par_emetteur = compter("substr(date_document,1,7)", "du", "au"), compter("emetteur", "emetteur")
    return {
        "types": {r["v"]: r["n"] for r in compter("type", "type", "suivi", "statut") if r["v"]},
        "annees": sorted(({"annee": r["v"], "n": r["n"]} for r in compter("substr(date_document,1,4)", "du", "au") if r["v"]), key=lambda r: r["annee"], reverse=True),
        "mois": sorted(({"mois": r["v"], "n": r["n"]} for r in par_mois if r["v"]), key=lambda r: r["mois"], reverse=True),
        "emetteurs": sorted(({"nom": r["v"], "n": r["n"], "dernier": r["d"]} for r in par_emetteur if r["v"]), key=lambda r: r["nom"].casefold()),
        "sans_emetteur": sum(r["n"] for r in par_emetteur if not r["v"]),
    }


def tableau(base: Base, nom: str, alerte: int, jour: date | None = None) -> dict:
    j = jour or date.today()
    du, au = periode(nom, j)
    dans = "statut IN ('classe','verifier') AND date_document BETWEEN ? AND ?"
    k = base.un(
        f"""SELECT COUNT(*) documents, SUM(statut='classe') classes, SUM(statut='verifier') a_verifier,
        SUM(avec_ia=0) sans_ia, SUM(CASE WHEN type IN ('facture','avoir') THEN {SIGNE} END) depenses,
        SUM(type='facture') factures FROM documents WHERE {dans}""", du, au,
    )
    auto = base.un(
        f"SELECT COUNT(DISTINCT document) n FROM journal WHERE action LIKE 'Classé automatiquement%' AND document IN (SELECT id FROM documents WHERE {dans})", du, au
    )["n"]
    reste = "COALESCE(net_a_payer,total_ttc,0)"
    payer = base.un(
        f"""SELECT COUNT(*) n, SUM({reste}) montant, SUM(date_echeance<?) retard_n, SUM(CASE WHEN date_echeance<? THEN {reste} END) retard
        FROM documents WHERE statut='classe' AND suivi='a_payer'""", j.isoformat(), j.isoformat(),
    )
    mois = {r["m"]: r["v"] for r in base.lire(
        f"SELECT substr(date_document,1,7) m, SUM({SIGNE}) v FROM documents WHERE {dans} AND type IN ('facture','avoir') GROUP BY m", du, au)}
    serie, a, m = [], int(du[:4]), int(du[5:7])
    while f"{a}-{m:02d}" <= au[:7]:
        serie.append({"mois": f"{a}-{m:02d}", "montant": round(mois.get(f"{a}-{m:02d}") or 0, 2)})
        a, m = a + m // 12, m % 12 + 1
    fournisseurs = base.lire(
        f"""SELECT emetteur nom, SUM({SIGNE}) montant, COUNT(*) n FROM documents WHERE {dans} AND type IN ('facture','avoir') AND emetteur IS NOT NULL
        AND total_ttc IS NOT NULL GROUP BY emetteur COLLATE NOCASE HAVING montant>0 ORDER BY montant DESC""", du, au)
    types = base.lire(f"SELECT COALESCE(type,'autre') type, COUNT(*) n FROM documents WHERE {dans} GROUP BY 1 ORDER BY n DESC", du, au)
    return {
        "du": du, "au": au,
        "documents": k["documents"], "classes": k["classes"] or 0, "sans_ia": k["sans_ia"] or 0, "automatiques": auto,
        "depenses": round(k["depenses"] or 0, 2), "factures": k["factures"] or 0,
        "a_payer": {"n": payer["n"], "montant": round(payer["montant"] or 0, 2), "retard_n": payer["retard_n"] or 0, "retard": round(payer["retard"] or 0, 2)},
        "mois": serie, "fournisseurs": fournisseurs[:7],
        "autres_fournisseurs": {"n": len(fournisseurs[7:]), "montant": round(sum(f["montant"] for f in fournisseurs[7:]), 2)},
        "types": types,
        "echeances": echeances(base, 45, j),
        "devis": base.lire(f"SELECT {LEGERES} FROM documents WHERE statut='classe' AND suivi='en_attente' ORDER BY date_document DESC LIMIT 6"),
    }


def echeances(base: Base, jours: int, jour: date | None = None) -> list[dict]:
    j = jour or date.today()
    return base.lire(
        f"SELECT {LEGERES} FROM documents WHERE statut='classe' AND suivi='a_payer' AND date_echeance<=? ORDER BY date_echeance LIMIT 8",
        (j + timedelta(days=jours)).isoformat(),
    )
