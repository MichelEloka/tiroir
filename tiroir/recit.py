"""Ce que Tiroir sait dire seul, sans IA : des phrases exactes, tirées de la base."""

from __future__ import annotations

import calendar
from datetime import date

from . import tableau
from .base import Base, nom_actuel

NOMS_MOIS = "janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split()
DOCUMENT = {"nom": "document", "pluriel": "documents", "genre": "m"}
RESTE = "COALESCE(net_a_payer,total_ttc,0)"


# --------------------------------------------------------------------------- mots


def euros(v: float) -> str:
    return f"{v:,.2f}".replace(",", " ").replace(".", ",") + " €"


def jolie_date(iso: str | None) -> str:
    if not iso:
        return "sans date"
    a, m, j = iso.split("-")
    return f"{int(j)}{'er' if j == '01' else ''} {NOMS_MOIS[int(m) - 1]} {a}"


def moment(iso: str | None) -> str:
    """Date et heure exactes : « 30 décembre 2026 à 14 h 05 »."""
    return f"{jolie_date(iso[:10])}" + (f" à {int(iso[11:13])} h {iso[14:16]}" if len(iso) > 10 else "") if iso else ""


def joli_mois(am: str) -> str:
    return f"{NOMS_MOIS[int(am[5:7]) - 1]} {am[:4]}"


def fin_mois(a: int, m: int) -> str:
    return date(a, m, calendar.monthrange(a, m)[1]).isoformat()


def minuscule(nom: str) -> str:
    """« Relevé de compte » dans une phrase : « relevé de compte ». Un sigle garde ses majuscules."""
    return nom if nom[:2].isupper() else nom[:1].lower() + nom[1:]


def enumerer(l: list[str]) -> str:
    return " et ".join([", ".join(l[:-1]), l[-1]] if len(l) > 1 else l)


def de(nom: str) -> str:
    return f"d'{nom}" if nom[:1].lower() in "aeiouyéèêàâîïôûh" else f"de {nom}"


def pluriel(n: int, un: str, plusieurs: str) -> str:
    return f"{n:,} {un if n == 1 else plusieurs}".replace(",", " ")


def genre_de(base: Base, type_doc: str | None) -> dict:
    return base.categories.toutes().get(type_doc if type_doc != "autre" else "", DOCUMENT)


# --------------------------------------------------------------------------- documents


def decrire(base: Base, d: dict, jour: date | None = None) -> str:
    """« facture F-12 de Plomberie Exemple, datée du 4 décembre 2026, 1 480,31 € TTC, à payer avant le 3 janvier 2027 »"""
    nom = genre_de(base, d["type"])
    e = "e" if nom["genre"] == "f" else ""
    res = " ".join(filter(None, (minuscule(nom["nom"]), d["numero"], d["emetteur"] and de(d["emetteur"]))))
    if d["objet"]:
        res += f", au sujet de « {d['objet']} »"
    if d["date_document"]:
        res += f", daté{e} du {jolie_date(d['date_document'])}"
    if d["total_ttc"] is not None:
        res += f", {euros(d['total_ttc'])} TTC"
    if d["suivi"] == "a_payer":
        reste = d["net_a_payer"] if d["net_a_payer"] is not None else d["total_ttc"]
        res += f", {euros(reste)} à payer" if reste is not None and reste != d["total_ttc"] else ", à payer"
        if d["date_echeance"]:
            res += f" {'depuis' if d['date_echeance'] < (jour or date.today()).isoformat() else 'avant'} le {jolie_date(d['date_echeance'])}"
    elif d["suivi"]:
        res += {"payee": f", payé{e}", "en_attente": ", en attente de réponse", "accepte": ", accepté", "refuse": ", refusé"}.get(d["suivi"], "")
    return res


def ligne(base: Base, d: dict) -> str:
    """Un document en une ligne de liste, avec ce que l'on sait de son contenu."""
    texte = decrire(base, d)
    return f"- {texte[0].upper()}{texte[1:]}." + (f" {d['resume']}" if d["resume"] else "")


def compter(base: Base, f: dict, expression: str, somme: bool = False) -> list[dict]:
    """Groupes de documents, du plus fourni au moins fourni, ou du plus cher au moins cher."""
    ou, args = tableau.conditions(f)
    return base.lire(
        f"SELECT {expression} v, COUNT(*) n, SUM(CASE WHEN type IN ('facture','avoir') THEN {tableau.SIGNE} END) ttc FROM documents WHERE {ou} GROUP BY {expression} COLLATE NOCASE ORDER BY {'ttc IS NULL, ttc DESC' if somme else 'n DESC'}, v", *args)


def _des(base: Base, groupes: list[dict], maxi: int = 4) -> str:
    """« 331 factures, 87 courriers et 14 autres documents »"""
    noms = []
    for g in groupes[:maxi] if len(groupes) > maxi + 1 else groupes:
        x = genre_de(base, g["v"])
        noms.append(pluriel(g["n"], "document à part" if x is DOCUMENT else minuscule(x["nom"]), "documents à part" if x is DOCUMENT else minuscule(x["pluriel"])))
    reste = sum(g["n"] for g in groupes) - sum(g["n"] for g in (groupes[:maxi] if len(groupes) > maxi + 1 else groupes))
    return enumerer(noms + ([pluriel(reste, "autre document", "autres documents")] if reste else []))


def payer(base: Base, f: dict, jour: date | None = None) -> dict:
    """Ce qui reste à payer parmi ces documents."""
    ou, args = tableau.conditions({**f, "suivi": "a_payer"})
    j = (jour or date.today()).isoformat()
    r = base.un(f"SELECT COUNT(*) n, SUM({RESTE}) v, SUM(date_echeance<?) retards, SUM(CASE WHEN date_echeance<? THEN {RESTE} END) retard FROM documents WHERE {ou}", j, j, *args)
    return {c: v or 0 for c, v in r.items()}


def details(base: Base, f: dict, n: int, jour: date | None = None) -> list[str]:
    """Deux ou trois phrases sur un groupe de documents : ce que c'est, de qui, ce qu'il reste à faire."""
    ou, args = tableau.conditions(f)
    if n == 1:
        d = base.un(f"SELECT * FROM documents WHERE {ou}", *args)
        return [f"C'est {decrire_avec_article(base, d)}."] + ([d["resume"]] if d["resume"] else [])
    x, res = genre_de(base, f.get("type")), []
    elles, toutes, la = ("Elles", "toutes", "La") if x["genre"] == "f" else ("Ils", "tous", "Le")
    if not f.get("type") and len(types := compter(base, f, "COALESCE(type,'autre')")) > 1:
        res.append(f"On y trouve {_des(base, types)}.")
    if not f.get("emetteur"):
        par = [g for g in compter(base, f, "emetteur") if g["v"]]
        if len(par) == 1 and par[0]["n"] == n:
            res.append(f"{elles} viennent {toutes} {de(par[0]['v'])}.")
        elif 1 < len(par) <= 3:
            res.append(f"{elles} viennent {enumerer([de(g['v']) + f' ({g['n']})' for g in par])}.")
        elif len(par) > 3:
            res.append(f"{elles} viennent de {len(par)} expéditeurs, surtout {enumerer([f'{g['v']} ({g['n']})' for g in par[:3]])}.")
    if f.get("type") == "facture":
        if not f.get("suivi") and not f.get("retard"):
            p = payer(base, f, jour)
            retard = f", dont {p['retards']} en retard" if p["retards"] else ""
            res.append(f"{pluriel(p['n'], 'reste', 'restent')} à payer, pour {euros(p['v'])}{retard}." if p["n"] else "Aucune ne reste à payer.")
        elif f.get("suivi") == "a_payer" and not f.get("retard") and (p := payer(base, f, jour))["retards"]:
            res.append(f"{pluriel(p['retards'], 'est', 'sont')} en retard, pour {euros(p['retard'])}.")
        plus = base.un(f"SELECT * FROM documents WHERE {ou} AND total_ttc IS NOT NULL ORDER BY total_ttc DESC LIMIT 1", *args)
        if plus:
            res.append(f"La plus élevée : {plus['emetteur'] or nom_actuel(plus)}, {euros(plus['total_ttc'])}" + (f", le {jolie_date(plus['date_document'])}." if plus["date_document"] else "."))
        if f.get("suivi") == "a_payer" or f.get("retard"):
            d = base.un(f"SELECT * FROM documents WHERE {ou} AND date_echeance IS NOT NULL ORDER BY date_echeance LIMIT 1", *args)
            if d:
                passe = d["date_echeance"] < (jour or date.today()).isoformat()
                res.append(f"{'La plus ancienne échéance était' if passe else 'La prochaine échéance est'} le {jolie_date(d['date_echeance'])} : {d['emetteur'] or nom_actuel(d)}, {euros(d['net_a_payer'] if d['net_a_payer'] is not None else d['total_ttc'] or 0)}.")
    elif not any(c.endswith("du") for c in f):
        dates = base.un(f"SELECT MIN(date_document) a, MAX(date_document) b FROM documents WHERE {ou}", *args)
        if dates["a"] and dates["a"] != dates["b"]:
            res.append(f"{la} plus ancien{'ne' if la == 'La' else ''} date du {jolie_date(dates['a'])}, {la.lower()} plus récent{'e' if la == 'La' else ''} du {jolie_date(dates['b'])}.")
    return res


def decrire_avec_article(base: Base, d: dict) -> str:
    x = genre_de(base, d["type"])
    mot = minuscule(x["nom"])
    return ("l'" if mot[:1] in "aeiouéèêàâîïôûh" else "la " if x["genre"] == "f" else "le ") + decrire(base, d)


def repartition(base: Base, f: dict, par: str, maxi: int = 12) -> str:
    """« Mes dépenses par mois », « Combien de documents par expéditeur »."""
    argent = f.get("type") in ("facture", "avoir")
    if par == "mois":
        groupes = sorted((g for g in compter(base, f, "substr(date_document,1,7)") if g["v"]), key=lambda g: g["v"], reverse=True)
        nommer = joli_mois
    elif par == "type":
        groupes, nommer = compter(base, f, "COALESCE(type,'autre')"), lambda v: base.categories.toutes()[v]["pluriel"] if v in base.categories.toutes() else "Autres"
    else:
        groupes, nommer = [g for g in compter(base, f, "emetteur", argent) if g["v"]], str
    lignes = [f"- {nommer(g['v'])[:1].upper()}{nommer(g['v'])[1:]} : " + (f"**{euros(g['ttc'] or 0)}**, {pluriel(g['n'], 'facture', 'factures')}" if argent else pluriel(g["n"], "document", "documents")) for g in groupes[:maxi]]
    if len(groupes) > maxi:
        reste = groupes[maxi:]
        lignes.append(f"- {pluriel(len(reste), 'autre', 'autres')} : " + (euros(sum(g["ttc"] or 0 for g in reste)) if argent else pluriel(sum(g["n"] for g in reste), "document", "documents")))
    return "\n".join(lignes)


def vue_ensemble(base: Base, jour: date | None = None) -> str:
    """Où en sont les documents, en quelques phrases."""
    f = {}
    n = tableau.lister(base, f, 0)["total"]
    if not n:
        return "Je n'ai encore aucun document. Déposez-en dans la fenêtre, ou cliquez sur « Analyser maintenant »."
    res = [f"J'ai {pluriel(n, 'document', 'documents')} : {_des(base, compter(base, f, "COALESCE(type,'autre')"), 5)}."]
    p = payer(base, {"type": "facture"}, jour)
    if p["n"]:
        res.append(f"{pluriel(p['n'], 'facture reste', 'factures restent')} à payer, pour {euros(p['v'])}" + (f", dont {p['retards']} en retard." if p["retards"] else "."))
        d = base.un("SELECT * FROM documents WHERE statut<>'ignore' AND type='facture' AND suivi='a_payer' AND date_echeance IS NOT NULL ORDER BY date_echeance, id LIMIT 1")
        if d and p["n"] > 1:
            res.append(f"La plus urgente : {d['emetteur'] or nom_actuel(d)}, {euros(d['net_a_payer'] if d['net_a_payer'] is not None else d['total_ttc'] or 0)}, à payer {'depuis' if d['date_echeance'] < (jour or date.today()).isoformat() else 'avant'} le {jolie_date(d['date_echeance'])}.")
    if attente := tableau.lister(base, {"type": "devis", "suivi": "en_attente"}, 0)["total"]:
        res.append(f"{pluriel(attente, 'devis attend', 'devis attendent')} une réponse.")
    if verifier := tableau.lister(base, {"statut": "verifier"}, 0)["total"]:
        res.append(f"{pluriel(verifier, 'document est', 'documents sont')} à vérifier.")
    d = base.un("SELECT * FROM documents WHERE statut IN ('classe','verifier') ORDER BY recu DESC, id DESC LIMIT 1")
    if d:
        res.append(f"Le dernier est arrivé le {moment(d['recu'])} : {decrire(base, d, jour)}.")
    return " ".join(res)


def autrement(base: Base, f: dict) -> str:
    """Rien pour cette demande : ce qu'il y a de plus proche, en oubliant d'abord la période, puis le suivi."""
    dates = {c for c in f if c.endswith(("du", "au"))}
    for sans, mots in ((dates, "sur d'autres périodes"), ({"suivi", "retard", "statut"}, "avec un autre suivi"), (dates | {"suivi", "retard", "statut"}, "en tout")):
        large = {c: v for c, v in f.items() if c not in sans}
        if large == f or not large:
            continue
        r = tableau.lister(base, {**large, "tri": "date"}, 1)
        if r["total"]:
            x, d = genre_de(base, large.get("type")), r["documents"][0]
            chez = f" {de(large['emetteur'])}" if large.get("emetteur") else ""
            return f"En revanche, j'ai {pluriel(r['total'], minuscule(x['nom']), minuscule(x['pluriel']))}{chez} {mots}. " + (f"{'La' if x['genre'] == 'f' else 'Le'} plus récent{'e' if x['genre'] == 'f' else ''} date du {jolie_date(d['date_document'])}." if d["date_document"] else "")
    return ""
