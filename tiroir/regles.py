"""Extraction par règles : rapide, sans IA, et vérifiable.

Entrée : des « segments » (morceaux de texte avec leur position sur la page).
Sortie : des champs, chacun avec une confiance et les segments d'où il vient.
L'IA n'intervient ensuite que sur les champs que ces règles n'ont pas trouvés.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, timedelta

TYPES = ("facture", "avoir", "devis", "courrier", "autre")  # les autres catégories sont dans categories.py
MONTANTS = ("total_ht", "tva", "total_ttc", "net_a_payer")
CHAMPS = ("type", "date_document", "emetteur", "numero", "objet", "date_echeance", *MONTANTS)

SEUIL = 0.7  # en dessous, le champ est jugé incertain
PAGES_UTILES = 6  # au-delà, seule la dernière page compte : les annexes d'un long document ne disent rien de son type ni de sa date


@dataclass
class Champ:
    valeur: object = None
    confiance: float = 0.0
    segments: list[int] = field(default_factory=list)


# --------------------------------------------------------------------------- texte


def sans_accent(t: str) -> str:
    t = unicodedata.normalize("NFKD", t.replace("œ", "oe").replace("Œ", "OE"))
    return "".join(c for c in t if not unicodedata.combining(c))


def cle(t: str) -> str:
    """Forme comparable : minuscules, sans accents ni ponctuation."""
    return re.sub(r"[^a-z0-9]+", " ", sans_accent(t).lower()).strip()


def minuscule(nom: str) -> str:
    """« Bulletin de paie » → « bulletin de paie », mais « RIB » et « CV » restent tels quels."""
    return nom if nom[1:2].isupper() else nom[:1].lower() + nom[1:]


def rangees(segments: list[dict]) -> list[list[int]]:
    """Regroupe les segments d'une même ligne visuelle, de gauche à droite."""
    lignes: list[list[int]] = []
    ordre = sorted(range(len(segments)), key=lambda i: (segments[i]["p"], segments[i]["y"] + segments[i]["h"] / 2))
    for i in ordre:
        s = segments[i]
        if lignes:
            r = segments[lignes[-1][-1]]
            centre, centre_r = s["y"] + s["h"] / 2, r["y"] + r["h"] / 2
            if s["p"] == r["p"] and abs(centre - centre_r) < 0.5 * min(s["h"], r["h"]):
                lignes[-1].append(i)
                continue
        lignes.append([i])
    for ligne in lignes:
        ligne.sort(key=lambda i: segments[i]["x"])
    return lignes


def en_texte(segments: list[dict]) -> str:
    return "\n".join("  |  ".join(segments[i]["t"] for i in r) for r in rangees(segments))


# --------------------------------------------------------------------------- dates

MOIS = {
    m: n
    for n, noms in enumerate(
        (
            "janvier janv jan", "fevrier fevr fev", "mars", "avril avr", "mai", "juin",
            "juillet juil", "aout", "septembre sept", "octobre oct", "novembre nov", "decembre dec",
        ),
        1,
    )
    for m in noms.split()
}
RE_DATE = re.compile(
    r"(?<!\d)(?:(?P<a>20\d\d)-(?P<b>\d{2})-(?P<c>\d{2})"
    r"|(?P<j>\d{1,2})\s?[/.\-]\s?(?P<m>\d{1,2})\s?[/.\-]\s?(?P<an>20\d\d|\d{2})"
    r"|(?P<j2>\d{1,2})(?:er)?\s+(?P<mois>[a-z]{3,9})\.?\s+(?P<an2>20\d\d))(?!\d)"
)


def lire_date(texte: str | None) -> str | None:
    """Première date d'un texte français, au format AAAA-MM-JJ."""
    for iso, _ in dates_de(texte or ""):
        return iso
    return None


def dates_de(texte: str) -> list[tuple[str, int]]:
    """Dates valides du texte, avec leur position."""
    trouvees = []
    for m in RE_DATE.finditer(sans_accent(texte).lower()):
        try:
            if m["a"]:
                d = date(int(m["a"]), int(m["b"]), int(m["c"]))
            elif m["j"]:
                an = int(m["an"])
                d = date(an if an > 99 else 2000 + an, int(m["m"]), int(m["j"]))
            elif m["mois"] in MOIS:
                d = date(int(m["an2"]), MOIS[m["mois"]], int(m["j2"]))
            else:
                continue
        except ValueError:
            continue
        trouvees.append((d.isoformat(), m.start()))
    return trouvees


# --------------------------------------------------------------------------- montants

RE_MONTANT = re.compile(
    r"(?<![\d.,/\-])-?\s?(?:\d{1,3}(?:[ \u00a0\u202f.,']\d{3})+|\d+)(?:\s?[.,]\s?\d{2})(?![\d/%])(?!\s?%)"
    r"|(?<![\d.,/])-?\d{1,3}(?:[ \u00a0\u202f]\d{3})+(?=\s?(?:€|eur))"
    r"|(?<![\d.,/])-?\d+(?=\s?(?:€|eur))",
    re.I,
)


def lire_montant(t: object) -> float | None:
    if isinstance(t, (int, float)) and not isinstance(t, bool):
        return round(float(t), 2)
    if not t:
        return None
    c = re.sub(r"[^\d.,\-]", "", str(t))
    m = re.fullmatch(r"(-?)([\d.,]*?)(?:[.,](\d{1,2}))?", c)
    if not m or not (m[2] or m[3]):
        return None
    entier = re.sub(r"\D", "", m[2]) or "0"
    return round(float(f"{m[1]}{entier}.{m[3] or 0}"), 2)


def montants_de(texte: str) -> list[float]:
    # « OO » lus à la place de zéros par certains OCR
    texte = re.sub(r"(?<=[.,])[oO]{2}\b", "00", texte)
    return [v for v in (lire_montant(m.group()) for m in RE_MONTANT.finditer(texte)) if v is not None]


# --------------------------------------------------------------------------- outils de recherche


class Page:
    """Vue pratique d'un document : lignes visuelles et textes normalisés."""

    def __init__(self, segments: list[dict]):
        self.segments = segments
        fin = max((s["p"] for s in segments), default=0)
        self.lignes = [r for r in rangees(segments) if segments[r[0]]["p"] < PAGES_UTILES or segments[r[0]]["p"] == fin]
        self.textes = ["  ".join(segments[i]["t"] for i in r) for r in self.lignes]
        self.bruts = [sans_accent(t).lower() for t in self.textes]
        self.tout = "\n".join(self.bruts)
        tailles = sorted(s["h"] for s in segments if s["p"] == 0) or [0.01]
        self.taille = tailles[len(tailles) // 2]  # hauteur ordinaire d'une ligne

    def haut(self):
        """Lignes où se trouve un titre : le haut de la première page."""
        return ((i, self.segments[i]) for r in self.lignes for i in r if self.segments[i]["p"] == 0 and self.segments[i]["y"] < 0.45)


RE_TYPE = {
    "avoir": r"^\W*(?:facture d'?\s?)?avoir\b(?! ete| recu| pris)|\bavoir n[o°]",
    "devis": r"^\W*(?:devis|proposition commerciale|offre de prix|estimation)\b|\bdevis (?:n[o°]|numero)|bon pour accord|"
    r"devis (?:valable|valide)|validite (?:du devis|de l'offre)|offre valable",
    "facture": r"^\W*(?:facture|note d'?\s?honoraires)\b|\bfacture (?:n[o°]|numero)|net a payer|date d'?\s?echeance",
    "courrier": r"madame,? monsieur|^\W*(?:madame|monsieur|cher|chere)\b.{0,30},|salutations|veuillez agreer|"
    r"je vous prie|nous vous prions|^\W*objet\s?:",
}


RE_PAS_TITRE = r"@|^\W*(?:de|a|date|envoye|objet|page|tel|siret|siren|tva|www|pieces? jointes?)\b\W*[:\d]|\d{2}[ .]\d{2}[ .]\d{2}[ .]\d{2}|\b\d{5} [a-z]"


def titre_de(pg: Page, sauf: str = "") -> tuple[int, str] | None:
    """La ligne qui sert de titre : la plus grande du haut de la première page, à défaut la première."""
    meilleur = None
    for i, s in pg.haut():
        t, c = s["t"].strip(), cle(s["t"])
        if len(t) > 90 or sum(x.isalpha() for x in t) < 4 or re.search(RE_PAS_TITRE, sans_accent(t).lower()) or (cle(sauf) and cle(sauf) in c):
            continue
        note = round(s["h"] / pg.taille, 1)
        if meilleur is None or note > meilleur[0] + 0.15:
            meilleur = (note, i, t)
    return meilleur and meilleur[1:]


def cle_titre(titre: str) -> str:
    """Ce qui ne change pas d'un document à l'autre d'une même série : « Planning semaine 12 » → « planning semaine »."""
    mots = [m for m in cle(titre).split() if not any(x.isdigit() for x in m) and m not in MOIS and len(m) > 1]
    return " ".join(mots[:8]) if any(len(m) > 3 for m in mots) else ""


def genre_de(pg: Page, genres: list) -> tuple[str, int, bool] | None:
    """Catégorie annoncée par un titre : (catégorie, segment, titre bien visible)."""
    trouve, premiere = None, next((i for i, _ in pg.haut()), None)
    for i, s in pg.haut():
        t, c = s["t"].strip(), cle(s["t"])
        if len(t) > 90 or not c:
            continue
        lettres = [x for x in t if x.isalpha()]
        grand = s["h"] >= 1.2 * pg.taille or (len(lettres) > 3 and all(x.isupper() for x in lettres))
        if not grand and i != premiere and (re.search(r"n\s?[°º]|:|\bn[o°]\b|[.;,]$|\d{4}", sans_accent(t).lower()) or len(t) > 60):
            continue  # « Contrat n° 4512 » dans l'en-tête d'une lettre est une référence, pas un titre
        valeur, suite = next(((v, c[m.end():]) for v, motif in genres if (m := motif.match(c))), (None, ""))
        if not grand and i != premiere and suite.startswith(" et "):  # « Calendrier et budget » : un chapitre
            continue
        if valeur and (trouve is None or (grand and not trouve[2])):
            trouve = (valeur, i, grand)
    return trouve


def trouver_type(pg: Page, genres: list | None = None, appris: dict[str, str] | None = None) -> Champ:
    titre = titre_de(pg) if appris else None
    if titre and cle_titre(titre[1]) in appris:  # déjà rangé par l'utilisateur
        return Champ(appris[cle_titre(titre[1])], 0.95, [titre[0]])
    score, intitules = dict.fromkeys(RE_TYPE, 0.0), []
    source: dict[str, list[int]] = {t: [] for t in RE_TYPE}
    for ligne in pg.lignes:
        for i in ligne:
            s = pg.segments[i]
            brut = sans_accent(s["t"]).lower().strip()
            for t, motif in RE_TYPE.items():
                if re.search(motif, brut):
                    # un titre court en haut de la première page pèse davantage
                    titre = s["p"] == 0 and s["y"] < 0.45 and len(brut) < 45 and re.match(r"\W*" + t, brut)
                    score[t] += 4 if titre else 1.5
                    if titre and t != "courrier":
                        intitules.append(i)
                    source[t].append(i)
    if re.search(r"\bttc\b", pg.tout) and len(montants_de(pg.tout)) >= 3:
        for t in ("facture", "devis", "avoir"):
            score[t] += 1 if score[t] else 0
    # une lettre qui cite une facture reste une lettre
    politesse = len(re.findall(r"salutations|agreer|madame,? monsieur|je vous prie|nous vous prions", pg.tout))
    if politesse >= 2:
        score["courrier"] += 4
    # une facture rappelle souvent le devis accepté ; un devis ne porte ni échéance ni net à payer
    if score["facture"] and re.search(r"echeance|a regler avant|net a payer|payable", pg.tout):
        score["facture"] += 2
    if score["avoir"] >= 4:
        score["facture"] = min(score["facture"], score["avoir"] - 2)
    genre = genre_de(pg, genres or [])
    if genre and (genre[2] or politesse < 2) and pg.segments[genre[1]]["h"] > 1.05 * max((pg.segments[i]["h"] for i in intitules), default=0):
        return Champ(genre[0], 0.9, [genre[1]])
    ordre = sorted(score, key=score.get, reverse=True)
    premier, second = ordre[0], ordre[1]
    if score[premier] < 1.5:
        return Champ("autre", 0.2)
    ecart = score[premier] - score[second]
    if premier != "courrier" and not intitules and not montants_de(pg.tout):  # un compte rendu qui cite « la facture n° 12 »
        ecart = 0
    return Champ(premier, 0.95 if ecart >= 2.5 else 0.75 if ecart >= 1.5 else 0.5, source[premier][:1])


RE_ECHEANCE = (
    r"echeance|a regler (?:avant|au plus tard|le|pour)|payable (?:avant|le|au plus tard)|a payer avant|"
    r"limite de paiement|date de paiement|valable jusqu|valide jusqu|reglement (?:avant|le|au plus tard)|date limite"
)
RE_EMISSION = (
    r"date d'?\s?emission|\bemise?\b(?: le)?\s*:?\s*$|date (?:de (?:la )?)?(?:facture|devis|document|facturation|l'avoir)|"
    r"(?:facture|devis|avoir)\b.{0,40}\bdu\b|etabli[e]? le|fait (?:a .{2,30})?le|^\W*date\b|^\W*le\b|^[a-z' \-]{3,40},? le\b"
)
RE_AUTRE_DATE = (
    r"(?:devis|commande|livraison|bon|demande|courrier|lettre|appel|visite|contrat|periode|prestation|intervention)"
    r"[^.\n]{0,25}\b(?:du|le|au)\s*$|a compter du\s*$|jusqu'?au\s*$|recu le\s*$|entre le\s*$|\bau\s*$|depuis le\s*$|\bprochaine?s? .{0,30}\ble\s*$|\bclos(?:e|es)? le\s*$|acompte.*$"
)


def date_citee(iso: str, segments: list[dict]) -> bool:
    """Date qui n'est écrite que pour une échéance ou un autre document : ce n'est pas celle de ce document."""
    contextes = [b[max(0, pos - 60) : pos] for b in (sans_accent(s["t"]).lower() for s in segments) for d, pos in dates_de(b) if d == iso]
    return bool(contextes) and all(re.search(RE_ECHEANCE, c) or re.search(RE_AUTRE_DATE, c) for c in contextes)


def trouver_dates(pg: Page, type_doc: str) -> tuple[Champ, Champ]:
    emission, echeance = Champ(), Champ()
    for r, ligne in enumerate(pg.lignes):
        for rang, i in enumerate(ligne):
            s, brut = pg.segments[i], sans_accent(pg.segments[i]["t"]).lower()
            for iso, pos in dates_de(brut):
                contexte = brut[max(0, pos - 60) : pos]
                if not contexte.strip(" :|"):  # date seule : son intitulé est à gauche ou au-dessus
                    gauche = sans_accent(pg.segments[ligne[rang - 1]]["t"]).lower() if rang else ""
                    contexte = gauche if re.search(r"date|echeance|\ble\b|:", gauche) else _intitule_au_dessus(pg, r, i) or contexte
                if re.search(RE_ECHEANCE, contexte):
                    if echeance.valeur is None:
                        echeance = Champ(iso, 0.95, [i])
                    continue
                citee = re.search(RE_AUTRE_DATE, contexte)
                if citee and not re.search(rf"^\W*{type_doc}\b[^.]*\bdu\s*$", contexte):
                    conf = 0.3
                elif re.search(RE_EMISSION, contexte):
                    conf = 0.95 if s["p"] == 0 and s["y"] < 0.6 else 0.72
                else:
                    conf = 0.55 if s["p"] == 0 and s["y"] < 0.4 else 0.35
                if conf > emission.confiance:
                    emission = Champ(iso, conf, [i])
    if echeance.valeur is None and emission.valeur and type_doc == "facture":
        m = re.search(r"(?:paiement|reglement|payable)\D{0,25}(\d{2}) jours(?!.{0,20}fin de mois)", pg.tout)
        if m:
            d = date.fromisoformat(emission.valeur) + timedelta(days=int(m[1]))
            echeance = Champ(d.isoformat(), 0.8)
        elif re.search(r"(?:paiement|payable|reglement) (?:comptant|a reception)|a reception de (?:la )?facture", pg.tout):
            echeance = Champ(emission.valeur, 0.75)
    return emission, echeance


def _segment_de(pg: Page, r: int, pos: int) -> int:
    fin = 0
    for i in pg.lignes[r]:
        fin += len(sans_accent(pg.segments[i]["t"])) + 2
        if pos < fin:
            return i
    return pg.lignes[r][-1]


def _intitule_au_dessus(pg: Page, r: int, seg: int) -> str | None:
    s = pg.segments[seg]
    for i in pg.lignes[r - 1] if r else ():
        t = pg.segments[i]
        if t["p"] == s["p"] and t["x"] < s["x"] + s["w"] and s["x"] < t["x"] + t["w"]:
            return sans_accent(t["t"]).lower()
    return None


RE_REF = r"(\d{1,4}(?: \d{2,4}){2,}(?![\d.,])|[a-z]{0,6}[\-_/. ]?\d[\w\-/.]*|[a-z]{1,6}(?:[\-_/][a-z0-9]+)+)"


def trouver_numero(pg: Page, type_doc: str) -> Champ:
    mots = {"facture": "facture|honoraires", "avoir": "avoir|facture d'?avoir", "devis": "devis|offre|proposition"}.get(type_doc)
    motifs: list[tuple[str, float]] = []
    if mots:
        motifs += [
            (rf"\b(?:{mots})\b\s*(?:n\s?[o°º]\.?|numero|ref\w*\.?|:|#)+\s*:?\s*{RE_REF}", 0.95),
            (rf"(?:n\s?[o°º]\.?|numero|ref\w*\.?)\s*(?:de |du |d')?\s*(?:la )?(?:{mots})\s*:?\s*{RE_REF}", 0.95),
            (rf"^\W*(?:{mots})\s+{RE_REF}", 0.8),
            (rf"^\W*(?:n\s?[o°º]|numero)\s*:?\s*{RE_REF}", 0.8),
            (rf"^\W*ref(?:erence)?\.?\s*:?\s*{RE_REF}", 0.72),
        ]
    else:
        if type_doc not in TYPES:
            motifs += [(rf"\b(?:commande|livraison|bon|attestation|certificat|rapport|avenant)\s*(?:n\s?[o°º]\.?|numero)+\s*:?\s*{RE_REF}", 0.85)]
        motifs += [
            (rf"\b(?:contrat|dossier|sinistre|police|client|adherent|allocataire)\s*(?:n\s?[o°º]\.?|numero|:)+\s*:?\s*{RE_REF}", 0.85),
            (rf"(?:v|n|vos|nos)\s?/?\s?ref(?:erence)?s?\.?\s*:?\s*{RE_REF}", 0.8),
            (rf"^\W*ref(?:erence)?s?\.?\s*:?\s*{RE_REF}", 0.8),
        ]
    for motif, conf in motifs:
        # d'abord cellule par cellule, puis sur la ligne entière (intitulé et valeur séparés)
        cellules = [(s["t"], [i]) for i, s in enumerate(pg.segments)] + [(t, None) for t in pg.textes]
        for rang, (texte, seg) in enumerate(cellules):
            brut = sans_accent(texte).lower()
            for m in re.finditer(motif, brut):
                ref = (texte[m.start(1) : m.end(1)] if len(texte) == len(brut) else m[1].upper()).strip(" .-/_")
                if any(c.isdigit() for c in ref) and not dates_de(ref) and 2 <= len(ref) <= 30:
                    return Champ(ref, conf, seg or [_segment_de(pg, rang - len(pg.segments), m.start(1))])
    # intitulé dans une cellule, valeur dans celle du dessous
    if mots:
        for r in range(1, len(pg.lignes)):
            for i in pg.lignes[r]:
                haut = _intitule_au_dessus(pg, r, i) or ""
                t = pg.segments[i]["t"].strip()
                if re.search(rf"(?:n\s?[o°º]|numero|ref\w*).{{0,12}}(?:{mots})|(?:{mots}).{{0,6}}n\s?[o°º]", haut) and re.fullmatch(
                    RE_REF, sans_accent(t).lower()
                ):
                    return Champ(t, 0.85, [i])
    return Champ()


RE_LIB = {
    "total_ht": r"(?:total|montant|sous[ -]total|base)\s*(?:general\s*|net\s*)?(?:h\.?\s?t\b|hors t(?:axes?|\.?v\.?a)\b)|honoraires\s*h\.?t|^\W*h\.?t\.?\W*$",
    "tva": r"(?<!hors )\bt\.?v\.?a\b",
    "total_ttc": r"(?:total|montant)\s*(?:general\s*|net\s*)?(?:t\.?t\.?c|toutes taxes)|^\W*t\.?t\.?c\.?\W*$",
    "net_a_payer": r"net a payer|(?:reste|solde|montant|total|somme)\s*(?:du\b|a payer|a regler)",
}


def trouver_montants(pg: Page) -> dict[str, Champ]:
    res = {c: Champ() for c in MONTANTS}
    tvas: list[tuple[float, int]] = []
    for r, brut in enumerate(pg.bruts):
        cellules = pg.lignes[r]
        etiquettes = [
            (nom, i)
            for i in cellules
            for nom, motif in RE_LIB.items()
            if re.search(motif, sans_accent(pg.segments[i]["t"]).lower())
        ]
        if not etiquettes or re.search(r"intracom|n[o°]\s?(?:de )?tva|tva\s?(?:n[o°]|:?\s?fr)", brut):
            continue
        ici = [(v, i) for i in cellules for v in montants_de(pg.segments[i]["t"])]
        if not ici and r + 1 < len(pg.lignes):  # intitulés en colonnes, valeurs dessous
            dessous = [(v, i) for i in pg.lignes[r + 1] for v in montants_de(pg.segments[i]["t"])]
            if len({n for n, _ in etiquettes}) >= 2 and len(dessous) >= 2:
                for nom, i in etiquettes:
                    a = pg.segments[i]
                    v, j = min(dessous, key=lambda d: abs(pg.segments[d[1]]["x"] + pg.segments[d[1]]["w"] / 2 - a["x"] - a["w"] / 2))
                    if res[nom].valeur is None:
                        res[nom] = Champ(v, 0.85, [j])
            continue
        if not ici or len({n for n, _ in etiquettes}) > 1 and len(cellules) > 2:
            continue
        nom = etiquettes[-1][0]
        if {"total_ht", "tva"} <= {n for n, _ in etiquettes}:
            nom = "total_ht"
        v, i = ici[-1]
        if nom == "tva":
            tvas.append((v, i))
        elif nom == "net_a_payer" or res[nom].valeur is None or v > res[nom].valeur:
            res[nom] = Champ(v, 0.9, [i])
    ht, ttc = res["total_ht"].valeur, res["total_ttc"].valeur
    if tvas:
        somme = round(sum(v for v, _ in tvas), 2)
        attendu = round(ttc - ht, 2) if ht is not None and ttc is not None else None
        seul = next(((v, i) for v, i in tvas if attendu is not None and abs(v - attendu) < 0.02), None)
        if seul:
            res["tva"] = Champ(seul[0], 0.95, [seul[1]])
        else:
            res["tva"] = Champ(somme, 0.85, [i for _, i in tvas])
    elif re.search(r"tva non applicable|293 ?b|autoliquidation|exoneration de tva", pg.tout):
        res["tva"] = Champ(0.0, 0.9)
        if ht is not None and ttc is None:
            res["total_ttc"] = Champ(ht, 0.85, res["total_ht"].segments)
        elif ttc is None and res["net_a_payer"].valeur is not None:
            res["total_ht"] = res["total_ttc"] = res["net_a_payer"]
    if res["total_ttc"].valeur is None and res["net_a_payer"].valeur is not None and not re.search(r"acompte|avance|deja (?:regle|paye|verse)", pg.tout):
        res["total_ttc"] = Champ(res["net_a_payer"].valeur, 0.75, res["net_a_payer"].segments)
    return res


# --------------------------------------------------------------------------- expéditeur

RE_IDS = {
    "siren": r"(?:siret|siren|rcs|r\.c\.s)[^\d\n]{0,25}(\d{3}[ .]?\d{3}[ .]?\d{3})",
    "tva": r"\b(fr\s?\d{2}\s?\d{3}\s?\d{3}\s?\d{3})\b",
    "iban": r"\b(fr\d{2}(?:\s?[0-9a-z]{4}){5}\s?[0-9a-z]{3})\b",
    "mail": r"[\w.+-]+@([\w-]+(?:\.[\w-]+)+)",
    "site": r"\bwww\.([\w-]+(?:\.[\w-]+)+)",
}
MAILS_PUBLICS = ("gmail", "outlook", "hotmail", "orange", "wanadoo", "free", "sfr", "laposte", "yahoo", "icloud", "live", "bbox")
RE_SOCIETE = (
    r"\b(?:sarl|sas|sasu|eurl|sa|sci|scop|snc|selarl|ei|gie|association|mutuelle|assurances?|banque|mairie|"
    r"commune|syndicat|ministere|caisse|urssaf|etablissements|ets|cabinet|groupe|societe|entreprise|atelier|garage)\b"
)
RE_PAS_EMETTEUR = (
    r"facture|devis|avoir|\bdate\b|\bpage\b|client|destinataire|livr|total|objet|echeance|^\W*le\b|madame|monsieur|@|www|"
    r"http|tel\b|telephone|siret|tva|iban|\d{5}|^\W*\d+[ ,]|\brue\b|avenue|boulevard|chemin|place |impasse|^\W*n[o°]|"
    r"description|designation|quantite|\bref|service (?:client|contrat|commercial|compta|factur|apres)|^\W*bp\b|cedex|bon de commande|duplicata|original|copie|recommande|"
    r"^\W*(?:lundi|mardi|mercredi|jeudi|vendredi|samedi|dimanche)\b"
)
RE_BLOC_CLIENT = r"factur[ée]e? a|adresse de (?:facturation|livraison)|^\W*(?:client|destinataire|a l'attention de|livre a|adresse a)\b"


def identifiants(texte: str) -> list[str]:
    """Identifiants stables d'un expéditeur (SIREN, TVA, IBAN, domaine de messagerie)."""
    brut, res = sans_accent(texte).lower(), []
    for genre, motif in RE_IDS.items():
        for m in re.finditer(motif, brut):
            v = re.sub(r"[ .]", "", m[1]) if genre not in ("mail", "site") else m[1].strip(".")
            if genre in ("mail", "site"):
                if v.split(".")[0] in MAILS_PUBLICS:
                    continue
                genre_final = "domaine"
            else:
                genre_final = "siren" if genre == "tva" else genre
                v = v[4:] if genre == "tva" else v
            if f"{genre_final}:{v}" not in res:
                res.append(f"{genre_final}:{v}")
    return res


def trouver_emetteur(pg: Page, connus: dict[str, tuple[str, int]], mes_noms: list[str]) -> Champ:
    """`connus` associe un identifiant ou un nom normalisé à (nom validé, nombre de validations)."""
    miens = [cle(n) for n in mes_noms if cle(n)]
    for ident in identifiants("\n".join(pg.textes)):
        nom, fois = connus.get(ident, ("", 0))
        if nom and cle(nom) not in miens:
            ou = _localiser_nom(pg, nom)
            if ou or fois >= 2:  # sinon l'identifiant pourrait être celui du destinataire
                return Champ(nom, 0.95, ou)

    exclus = _bloc_client(pg)
    haut: list[tuple[float, int]] = []
    tailles = sorted(s["h"] for s in pg.segments if s["p"] == 0) or [0.01]
    mediane = tailles[len(tailles) // 2]
    for i, s in enumerate(pg.segments):
        if s["p"] != 0 or s["y"] > 0.3 or i in exclus:
            continue
        t, brut = s["t"].strip(), sans_accent(s["t"]).lower()
        c = cle(t)
        if c.startswith("entre ") and " et " in c and len(t) < 160:  # « Entre A, d'une part, et B » : l'autre partie du contrat
            autres = [x for x in re.split(r",?\s+et\s+", t, maxsplit=1) if not any(m in cle(x) for m in miens)]
            if len(autres) == 1 and len(_partie(autres[0])) > 2:
                return Champ(_partie(autres[0]), 0.85, [i])
        if not 3 <= len(t) <= 60 or sum(ch.isalpha() for ch in t) < 3 or any(m in c for m in miens):
            continue
        if c in connus:
            return Champ(connus[c][0], 0.92, [i])
        if re.search(RE_PAS_EMETTEUR, brut) or re.search(r"\ble (?:\d\d?|1er) [a-z]+\.? (?:19|20)\d\d\b", brut):  # « Paris, le 14 décembre 2026 »
            continue
        if t[0].islower() and (t[-1] in ".;:" or t.count(" ") > 2) or t.count(" ") > 5 and t[-1] in ".;":  # un morceau de phrase
            continue
        note = min(s["h"] / mediane, 2.2) + (1.2 if s["y"] < 0.12 else 0.4 if s["y"] < 0.2 else 0) + (0.5 if s["x"] < 0.5 else 0)
        if re.search(RE_SOCIETE, brut):
            note += 1.3
        haut.append((note, i))
    if not haut:
        return Champ()
    haut.sort(reverse=True)
    note, i = haut[0]
    marge = note - haut[1][0] if len(haut) > 1 else 2
    societe = re.search(RE_SOCIETE, sans_accent(pg.segments[i]["t"]).lower())
    conf = 0.45 + (0.25 if societe else 0) + (0.15 if marge > 0.8 else 0.05 if marge > 0.4 else 0) + (0.1 if note > 3.4 else 0)
    conf += 0.3 if _confirme(pg, pg.segments[i]["t"], i) else 0
    return Champ(_partie(pg.segments[i]["t"]), min(conf, 0.92), [i])


def _partie(t: str) -> str:
    """« Entre Ascenseurs Imaginaires SAS, d'une part, » → « Ascenseurs Imaginaires SAS »."""
    t = re.sub(r"^\W*(?:Entre|ENTRE)\s*:?\s+(?=[A-ZÀ-Ý])", "", t)
    return re.sub(r",?\s*(?:d['’](?:une|autre) part|ci-après.*)\W*$", "", t, flags=re.I).strip(" -|,")


def _confirme(pg: Page, nom: str, i: int) -> bool:
    """Le nom figure dans l'adresse e-mail ou dans la ligne de mentions légales : c'est bien l'expéditeur."""
    c = cle(nom)
    serre = c.replace(" ", "")
    if len(serre) < 5:
        return False
    for m in re.finditer(RE_IDS["mail"] + "|" + RE_IDS["site"], pg.tout):
        domaine = re.sub(r"[^a-z0-9]", "", (m[1] or m[2]).rsplit(".", 1)[0])
        if len(domaine) >= 5 and (domaine in serre or serre in domaine):
            return True
    return any(
        j != i and c in cle(s["t"]) and re.search(r"siret|siren|r\.?c\.?s|capital|tva", sans_accent(s["t"]).lower()) for j, s in enumerate(pg.segments)
    )


def _bloc_client(pg: Page) -> set[int]:
    """Segments situés sous un intitulé « Client », « Facturé à »… : ce n'est jamais l'expéditeur."""
    exclus: set[int] = set()
    for i, s in enumerate(pg.segments):
        if s["p"] == 0 and re.search(RE_BLOC_CLIENT, sans_accent(s["t"]).lower()):
            exclus.add(i)
            for j, t in enumerate(pg.segments):
                if t["p"] == 0 and 0 < t["y"] - s["y"] < 7 * s["h"] and abs(t["x"] - s["x"]) < 0.08:
                    exclus.add(j)
    return exclus


def _localiser_nom(pg: Page, nom: str) -> list[int]:
    c = cle(nom)
    return next(([i] for i, s in enumerate(pg.segments) if c and c in cle(s["t"])), [])


def trouver_objet(pg: Page) -> Champ:
    for r, brut in enumerate(pg.bruts):
        m = re.match(r"\W*(?:objet|concerne|sujet|chantier)\s*:?\s*(\S.{3,})", brut)
        if m and len(brut) == len(pg.textes[r]):
            objet = re.split(r"\s+[-–]\s+(?=(?:contrat|dossier|ref|n[o°]))", pg.textes[r][m.start(1) :].strip(), flags=re.I)[0]
            return Champ(objet[:90].strip(" .-"), 0.9, [pg.lignes[r][-1]])
    return Champ()


# --------------------------------------------------------------------------- synthèse


def extraire(
    segments: list[dict], connus: dict[str, tuple[str, int]] | None = None, mes_noms: list[str] | None = None,
    genres: list | None = None, appris: dict[str, str] | None = None,
) -> dict[str, Champ]:
    """`genres` et `appris` viennent de categories.py : titres connus, et titres déjà rangés par l'utilisateur."""
    pg = Page(segments)
    if not pg.tout.strip():
        return {c: Champ() for c in CHAMPS}
    champs: dict[str, Champ] = {"type": trouver_type(pg, genres, appris)}
    t = champs["type"].valeur
    champs["date_document"], champs["date_echeance"] = trouver_dates(pg, t)
    champs["emetteur"] = trouver_emetteur(pg, connus or {}, mes_noms or [])
    champs["numero"] = trouver_numero(pg, t)
    champs["objet"] = trouver_objet(pg)
    champs.update(trouver_montants(pg) if t in ("facture", "avoir", "devis") else {c: Champ() for c in MONTANTS})
    if t not in ("facture", "devis"):
        champs["date_echeance"] = Champ()
    if champs["objet"].valeur is None and t not in TYPES[:4] and (titre := titre_de(pg, str(champs["emetteur"].valeur or "") if champs["emetteur"].confiance >= SEUIL else "")):
        propre = f" {cle(titre[1])} ".replace(f" {t.replace('-', ' ')} ", " ").replace(f" {cle(str(champs['numero'].valeur or ''))} ", " ")
        if re.search(r"[a-z]{3}", propre):  # « Bon de livraison n° 12 » ne dit rien de plus que la catégorie et le numéro
            champs["objet"] = Champ(titre[1].strip(" .:-"), 0.8, [titre[0]])
        dates = {iso for iso, _ in dates_de(sans_accent(titre[1]).lower())}
        if len(dates) == 1 and not date_citee(iso := dates.pop(), [segments[titre[0]]]):  # « Compte rendu de la réunion du 12 mars 2026 »
            champs["date_document"] = Champ(iso, 0.9, [titre[0]])
    return champs


def epurer(champs: dict[str, Champ]) -> None:
    """Un compte rendu n'a souvent ni expéditeur ni numéro : on ne garde que ce qui est sûr, sans déranger l'utilisateur."""
    if champs["type"].valeur in TYPES or champs["type"].valeur is None:
        return
    for c in ("emetteur", "numero", "date_document"):
        if champs[c].confiance < SEUIL:
            champs[c] = Champ()
    for c in (*MONTANTS, "date_echeance"):
        champs[c] = Champ()


def coherents(ht: float | None, tva: float | None, ttc: float | None) -> bool | None:
    """HT + TVA = TTC ? None s'il manque un montant."""
    if None in (ht, tva, ttc):
        return None
    return abs(ht + tva - ttc) <= 0.02


def a_verifier(champs: dict[str, Champ]) -> list[tuple[str, str]]:
    """Points douteux : (champ concerné, explication lisible)."""
    t, doutes = champs["type"], []

    def douteux(nom: str, absent: str, incertain: str) -> None:
        c = champs[nom]
        if c.valeur in (None, ""):
            doutes.append((nom, absent))
        elif c.confiance < SEUIL:
            doutes.append((nom, incertain))

    if t.valeur in (None, "autre") or t.confiance < SEUIL:
        doutes.append(("type", "Le type de document n'est pas certain"))
    if t.valeur in TYPES or t.valeur is None:
        douteux("date_document", "La date est introuvable", "La date n'est pas certaine")
        douteux("emetteur", "L'expéditeur est introuvable", "L'expéditeur n'est pas certain")
    if t.valeur in ("facture", "avoir"):
        douteux("numero", "Le numéro est introuvable", "Le numéro n'est pas certain")
    if t.valeur in ("facture", "avoir", "devis"):
        douteux("total_ttc", "Le total TTC est introuvable", "Le total TTC n'est pas certain")
        juste = coherents(*(champs[c].valeur for c in ("total_ht", "tva", "total_ttc")))
        if juste is False:
            doutes.append(("total_ht", "HT + TVA ne donne pas le total TTC"))
        elif juste is None and champs["total_ttc"].valeur is not None and t.valeur != "devis":
            doutes.append(("total_ht", "Le montant HT ou la TVA est introuvable"))
    d, e = champs["date_document"].valeur, champs["date_echeance"].valeur
    if d and e and t.valeur == "facture" and e < d:
        doutes.append(("date_echeance", "L'échéance est avant la date de la facture"))
    if d and d > (date.today() + timedelta(days=60)).isoformat():
        doutes.append(("date_document", "La date est dans le futur"))
    return doutes


def localiser(champ: str, valeur: object, segments: list[dict]) -> list[int]:
    """Retrouve dans le document la valeur donnée par l'IA. Vide = introuvable, donc suspecte."""
    if valeur in (None, ""):
        return []
    if champ in MONTANTS:
        return [i for i, s in enumerate(segments) if any(abs(v - float(valeur)) < 0.005 for v in montants_de(s["t"]))][-1:]
    if champ in ("date_document", "date_echeance"):
        return [i for i, s in enumerate(segments) if any(d == valeur for d, _ in dates_de(s["t"]))][:1]
    c = cle(str(valeur))
    if not c:
        return []
    serre = c.replace(" ", "")
    for i, s in enumerate(segments):
        if c in cle(s["t"]) or (len(serre) > 4 and serre in cle(s["t"]).replace(" ", "")):
            return [i]
    mots = [m for m in c.split() if len(m) > 2]
    tout = {m for s in segments for m in cle(s["t"]).split()}
    if champ in ("emetteur", "objet") and mots and sum(m in tout for m in mots) / len(mots) >= 0.75:
        return [max(range(len(segments)), key=lambda i: len(set(mots) & set(cle(segments[i]["t"]).split())))]
    return []
