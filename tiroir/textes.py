"""Lecture des documents texte : Word, LibreOffice, Excel, PowerPoint, RTF, pages web, e-mails, texte simple.

Word ou Excel ne sont pas nécessaires. Le texte est remis en page sur des feuilles simples : le reste de Tiroir (règles,
surlignage, passages cités) travaille alors exactement comme avec un PDF. La mise en page d'origine n'est pas reproduite.
"""

from __future__ import annotations

import csv
import io
import re
import struct
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass, field
from datetime import date, timedelta
from html.parser import HTMLParser
from pathlib import Path

from . import courriels

LETTRES = 600_000  # environ 200 pages : au-delà, la suite n'est pas lue
PARTIE = 80_000_000  # octets : une partie plus grosse que cela dans un fichier compressé est un piège ou une image
APERCUS = 12  # pages dessinées ; le texte des suivantes est lu quand même


@dataclass
class Bloc:
    texte: str = ""
    titre: bool = False
    suite: bool = False  # collé au bloc précédent, sans interligne
    lignes: list[list[str]] = field(default_factory=list)  # tableau
    page: bool = False  # commence une nouvelle page


@dataclass
class Contenu:
    blocs: list[Bloc]


class Illisible(Exception):
    pass


# --------------------------------------------------------------------------- fichiers compressés (docx, xlsx, pptx, odt…)


class Paquet:
    def __init__(self, chemin: Path):
        try:
            self.z = zipfile.ZipFile(chemin)
        except zipfile.BadZipFile:
            raise Illisible("fichier abîmé, ou protégé par un mot de passe") from None
        self.noms = set(self.z.namelist())

    def xml(self, nom: str) -> ET.Element | None:
        if nom not in self.noms:
            return None
        if self.z.getinfo(nom).file_size > PARTIE:
            raise Illisible("contenu trop volumineux")
        return ET.fromstring(self.z.read(nom))

    def suite(self, motif: str) -> list[str]:
        """Parties numérotées, dans l'ordre : slide1, slide2, slide10."""
        return sorted((n for n in self.noms if re.fullmatch(motif, n)), key=lambda n: [int(x) for x in re.findall(r"\d+", n)])


def _nom(e: ET.Element) -> str:
    return e.tag.rsplit("}", 1)[-1] if isinstance(e.tag, str) else ""


def _attribut(e: ET.Element, nom: str) -> str:
    return next((v for c, v in e.attrib.items() if c.rsplit("}", 1)[-1] == nom), "")


# ---- Word


def _word(chemin: Path) -> Contenu:
    p = Paquet(chemin)
    corps = p.xml("word/document.xml")
    if corps is None:
        raise Illisible("ce n'est pas un document Word")
    entetes, pieds = [], []
    for liste, genre in ((entetes, "header"), (pieds, "footer")):  # l'en-tête porte souvent le nom de la société, le pied son SIRET
        for n in p.suite(rf"word/{genre}\d+\.xml"):
            for b in _word_blocs(p.xml(n)):
                if (b.texte or b.lignes) and (b.texte, b.lignes) not in [(x.texte, x.lignes) for x in liste]:
                    liste.append(b)
    return Contenu([*entetes, *_word_blocs(corps), *pieds])


def _word_texte(e: ET.Element) -> str:
    res = []

    def suivre(x: ET.Element) -> None:
        n = _nom(x)
        if n == "t":
            res.append(x.text or "")
        elif n == "tab":
            res.append("\t")
        elif n in ("br", "cr"):
            res.append("\n")
        elif n in ("Fallback", "del", "pPr", "rPr", "txbxContent"):  # double d'un dessin, texte supprimé, zones de texte lues à part
            return
        else:
            for y in x:
                suivre(y)

    suivre(e)
    return "".join(res)


def _word_blocs(racine: ET.Element | None) -> list[Bloc]:
    res: list[Bloc] = []

    def paragraphe(e: ET.Element) -> None:
        style = next((_attribut(s, "val") for s in e.iter() if _nom(s) == "pStyle"), "")
        titre = bool(re.match(r"(?i)(heading|titre|title|berschrift)", style))
        for n, ligne in enumerate(_word_texte(e).split("\n")):
            res.append(Bloc(ligne, titre, suite=n > 0))
        for zone in (z for x in e.iter() if _nom(x) == "Choice" for z in x.iter() if _nom(z) == "txbxContent"):
            suivre(zone)

    def tableau(e: ET.Element) -> None:
        lignes = []
        for r in (x for x in e if _nom(x) == "tr"):
            cellules = []
            for c in (x for x in r if _nom(x) == "tc"):
                cellules.append("\n".join(t for t in (_word_texte(x) for x in c.iter() if _nom(x) == "p") if t.strip()))
            lignes.append(cellules)
        res.append(Bloc(lignes=lignes))

    def suivre(e: ET.Element) -> None:
        for x in e:
            n = _nom(x)
            if n == "p":
                paragraphe(x)
            elif n == "tbl":
                tableau(x)
            elif n in ("body", "sdt", "sdtContent", "customXml", "ins", "smartTag"):
                suivre(x)

    if racine is not None:
        suivre(racine)
    return res


# ---- LibreOffice


def _libre_texte(e: ET.Element) -> str:
    n = _nom(e)
    if n in ("annotation", "tracked-changes", "note-citation"):
        return ""
    debut = {"tab": "\t", "line-break": "\n", "s": " " * int(_attribut(e, "c") or 1) if n == "s" else ""}.get(n, "")
    return debut + (e.text or "") + "".join(_libre_texte(x) + (x.tail or "") for x in e)


def _libre(chemin: Path) -> Contenu:
    p = Paquet(chemin)
    racine, styles = p.xml("content.xml"), p.xml("styles.xml")
    if racine is None:
        raise Illisible("ce n'est pas un document LibreOffice")
    res: list[Bloc] = []

    def tableau(e: ET.Element) -> list[list[str]]:
        lignes = []
        for r in (x for x in e.iter() if _nom(x) == "table-row"):
            cellules: list[str] = []
            for c in r:
                if _nom(c) in ("table-cell", "covered-table-cell"):
                    texte = "\n".join(_libre_texte(x) for x in c if _nom(x) in ("p", "h"))
                    cellules += [texte] * min(int(_attribut(c, "number-columns-repeated") or 1), 40 if texte else 1)
            lignes.append(cellules)
        return lignes

    def suivre(e: ET.Element) -> None:
        for x in e:
            n = _nom(x)
            if n in ("p", "h"):
                for i, ligne in enumerate(_libre_texte(x).split("\n")):
                    res.append(Bloc(ligne, titre=n == "h", suite=i > 0))
            elif n == "table":
                if nom := _attribut(x, "name") if chemin.suffix.lower() == ".ods" else "":
                    res.append(Bloc(nom, titre=True))
                res.append(Bloc(lignes=tableau(x)))
            elif n == "page" and res:
                avant = len(res)
                suivre(x)
                if len(res) > avant:
                    res[avant].page = True
            elif n not in ("tracked-changes", "forms", "notes"):
                suivre(x)

    if styles is not None:
        for e in styles.iter():
            if _nom(e) == "header":
                suivre(e)
    suivre(racine)
    if styles is not None:
        for e in styles.iter():
            if _nom(e) == "footer":
                suivre(e)
    return Contenu(res)


# ---- Excel


def _excel(chemin: Path) -> Contenu:
    p = Paquet(chemin)
    classeur, liens = p.xml("xl/workbook.xml"), p.xml("xl/_rels/workbook.xml.rels")
    if classeur is None:
        raise Illisible("ce n'est pas un classeur Excel")
    communs = p.xml("xl/sharedStrings.xml")
    textes = ["".join(t.text or "" for t in s.iter() if _nom(t) == "t") for s in communs if _nom(s) == "si"] if communs is not None else []
    formats = _formats(p.xml("xl/styles.xml"))
    cibles = {_attribut(r, "Id"): _attribut(r, "Target") for r in liens} if liens is not None else {}
    res, lettres = [], 0
    for f in (x for x in classeur.iter() if _nom(x) == "sheet" and _attribut(x, "state") != "hidden"):
        cible = cibles.get(next((v for c, v in f.attrib.items() if c.endswith("}id")), ""), "")
        racine = p.xml(cible.lstrip("/") if cible.startswith("/") else f"xl/{cible}")
        if racine is None:
            continue
        lignes = []
        for r in (x for x in racine.iter() if _nom(x) == "row"):
            ligne: list[str] = []
            for c in (x for x in r if _nom(x) == "c"):
                rang = _colonne(_attribut(c, "r")) if _attribut(c, "r") else len(ligne)
                if rang >= 60:
                    break
                ligne += [""] * (rang - len(ligne))
                ligne.append(_cellule(c, textes, formats))
            if any(ligne):
                lignes.append(ligne)
                lettres += sum(map(len, ligne))
            if lettres > LETTRES:
                break
        if lignes:
            res += [Bloc(f.get("name") or "", titre=True, page=bool(res)), Bloc(lignes=lignes)]
    return Contenu(res)


def _colonne(ref: str) -> int:
    n = 0
    for l in re.match(r"[A-Z]*", ref)[0]:
        n = n * 26 + ord(l) - 64
    return max(0, n - 1)


def _formats(styles: ET.Element | None) -> list[str]:
    """Pour chaque style : « date », « 2 » (deux décimales), « € », « % » ou rien."""
    if styles is None:
        return []
    perso = {_attribut(e, "numFmtId"): _attribut(e, "formatCode") for e in styles.iter() if _nom(e) == "numFmt"}
    res = []
    for x in next((e for e in styles if _nom(e) == "cellXfs"), []):
        n = _attribut(x, "numFmtId") or "0"
        code = re.sub(r'\[[^\]€$]*\]|\\.|"[^"€]*"', "", perso.get(n, "")).lower()
        if n in {"14", "15", "16", "17", "22"} or re.search(r"[dj]+[^a-z]*m|m[^a-z]*[ya]|yy|aa", code):
            res.append("date")
        elif "€" in perso.get(n, "") or n in {"7", "8", "44", "42", "5", "6"}:
            res.append("€")
        else:
            res.append("%" if n in {"9", "10"} or "%" in code else "2" if n in {"2", "4", "39", "40", "43"} or "0.00" in code else "")
    return res


def _cellule(c: ET.Element, textes: list[str], formats: list[str]) -> str:
    genre, v = _attribut(c, "t"), next((x.text or "" for x in c if _nom(x) == "v"), "")
    if genre == "inlineStr":
        return "".join(t.text or "" for t in c.iter() if _nom(t) == "t").strip()
    if genre == "s":
        return textes[int(v)].strip() if v.isdecimal() and int(v) < len(textes) else ""
    if genre == "b":
        return "oui" if v == "1" else "non"
    if genre in ("str", "e", "d") or not v:
        return v.strip()
    try:
        n, s = float(v), int(_attribut(c, "s") or 0)
        f = formats[s] if s < len(formats) else ""
        if f == "date" and 0 < n < 80000:
            return (date(1899, 12, 30) + timedelta(days=int(n))).strftime("%d/%m/%Y")
    except ValueError:
        return v
    if f == "%":
        return f"{n * 100:.4g} %".replace(".", ",")
    if f in ("2", "€") or abs(n - round(n)) > 1e-9:
        return f"{n:,.2f}".replace(",", " ").replace(".", ",") + (" €" if f == "€" else "")
    return str(int(n))


def _csv(chemin: Path) -> Contenu:
    texte = courriels.decoder(chemin.read_bytes())[:LETTRES]
    try:
        d = csv.Sniffer().sniff(texte[:5000], ";,\t|")
    except csv.Error:
        return Contenu([Bloc(l, suite=n > 0) for n, l in enumerate(texte.splitlines())])
    return Contenu([Bloc(lignes=[[c.strip() for c in l][:60] for l in csv.reader(io.StringIO(texte), d) if any(l)])])


# ---- PowerPoint


def _powerpoint(chemin: Path) -> Contenu:
    p, res = Paquet(chemin), []
    vues = p.suite(r"ppt/slides/slide\d+\.xml")
    if not vues:
        raise Illisible("ce n'est pas une présentation")
    for v in vues:
        avant = len(res)
        for forme in (e for e in p.xml(v).iter() if _nom(e) in ("sp", "graphicFrame")):
            titre = any(_nom(e) == "ph" and _attribut(e, "type") in ("title", "ctrTitle") for e in forme.iter())
            if _nom(forme) == "graphicFrame":
                lignes = [["".join(t.text or "" for t in c.iter() if _nom(t) == "t") for c in r if _nom(c) == "tc"] for r in forme.iter() if _nom(r) == "tr"]
                res += [Bloc(lignes=lignes)] if lignes else []
                continue
            for n, a in enumerate(e for e in forme.iter() if _nom(e) == "p"):
                if texte := "".join(t.text or "" for t in a.iter() if _nom(t) == "t").strip():
                    res.append(Bloc(texte, titre, suite=n > 0))
        if len(res) > avant:
            res[avant].page = avant > 0
    return Contenu(res)


# --------------------------------------------------------------------------- RTF

RTF = re.compile(rb"\\([a-z]{1,32})(-?\d{1,10})? ?|\\'([0-9a-fA-F]{2})|\\([^a-z'])|([{}])|[\r\n]+|([^\\{}\r\n]+)", re.IGNORECASE)
RTF_MUETS = {b"fonttbl", b"colortbl", b"stylesheet", b"info", b"pict", b"object", b"themedata", b"colorschememapping", b"latentstyles", b"datastore", b"listtable",
             b"listoverridetable", b"rsidtbl", b"generator", b"xmlnstbl", b"fldinst", b"bkmkstart", b"bkmkend", b"pgdsctbl", b"nonshppict"}
RTF_SIGNES = {b"par": "\n", b"line": "\n", b"sect": "\n", b"page": "\n", b"row": "\n", b"tab": "\t", b"cell": "\t", b"emdash": "—", b"endash": "–", b"bullet": "• ",
              b"lquote": "‘", b"rquote": "’", b"ldblquote": "“", b"rdblquote": "”"}


def _rtf(chemin: Path) -> Contenu:
    b = chemin.read_bytes()
    if not b.lstrip().startswith(b"{\\rtf"):
        return _simple(chemin)
    return Contenu(_lignes(rtf_en_texte(b)))


def rtf_en_texte(b: bytes) -> str:
    res: list[str] = []
    page, taille = "cp1252", 0
    pile, muet, saut, a_sauter = [], False, 1, 0  # saut : signes de remplacement après chaque \uN

    def poser(t: str) -> None:
        nonlocal taille
        if not muet:
            res.append(t)
            taille += len(t)

    for m in RTF.finditer(b):
        mot, n, octet, signe, accolade, texte = m.groups()
        if taille > LETTRES:
            break
        if accolade == b"{":
            pile.append((muet, saut))
        elif accolade == b"}":
            muet, saut = pile.pop() if pile else (False, 1)
            a_sauter = 0
        elif mot:
            if mot == b"ansicpg" and n:
                page = f"cp{int(n)}"
                try:
                    "".encode(page)
                except LookupError:
                    page = "cp1252"
            elif mot == b"uc":
                saut = int(n or 1)
            elif mot == b"u" and n:
                poser(chr(int(n) % 65536))
                a_sauter = saut
            elif mot in RTF_MUETS:
                muet = True
            elif mot in RTF_SIGNES:
                poser(RTF_SIGNES[mot])
        elif octet:
            if a_sauter:
                a_sauter -= 1
            else:
                poser(bytes.fromhex(octet.decode()).decode(page, "replace"))
        elif signe:
            if signe == b"*":
                muet = True
            else:
                poser({b"~": " ", b"_": "-", b"-": "", b"\n": "\n", b"\r": "\n"}.get(signe, signe.decode("latin-1")))
        elif texte:
            t = texte.decode(page, "replace")
            poser(t[a_sauter:])
            a_sauter = max(0, a_sauter - len(t))
    return "".join(res).encode("utf-16", "surrogatepass").decode("utf-16", "replace")


# --------------------------------------------------------------------------- pages web


class _Web(HTMLParser):
    BLOCS = {"p", "div", "br", "li", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "table", "ul", "ol", "section", "article", "header", "footer", "blockquote", "pre", "hr", "dt", "dd"}
    MUETS = {"script", "style", "head", "title", "noscript", "template", "svg"}
    SEULS = {"br", "hr"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.blocs: list[Bloc] = []
        self.texte, self.muet, self.titre = "", 0, False
        self.ligne: list[str] | None = None

    def fermer(self, suite: bool = False) -> None:
        t, self.texte = " ".join(self.texte.split()), ""
        if t:
            self.blocs.append(Bloc(t, self.titre, suite=suite and not self.titre))

    def _ranger(self) -> None:
        pleines, self.ligne = [c for c in self.ligne or [] if c], None
        if len(pleines) > 1:
            self.blocs.append(Bloc(lignes=[pleines]))
        elif pleines:
            self.blocs.append(Bloc(pleines[0]))

    def handle_starttag(self, nom, attributs) -> None:
        if nom in self.MUETS:
            self.muet += 1
        elif nom == "tr":
            self._ranger()  # tableau dans un tableau : ce qui précède est gardé
            self.fermer()
            self.ligne = []
        elif nom in ("td", "th"):
            self.fermer() if self.ligne is None else None
        elif nom in self.BLOCS:
            if self.ligne is not None:
                self.texte += " "
            else:
                self.fermer(suite=nom in ("br", "li"))
                self.titre = nom in ("h1", "h2", "h3")

    def handle_endtag(self, nom) -> None:
        if nom in self.MUETS:
            self.muet = max(0, self.muet - 1)
        elif nom in ("td", "th") and self.ligne is not None:
            self.ligne.append(" ".join(self.texte.split()))
            self.texte = ""
        elif nom == "tr":
            self._ranger()
        elif nom in self.BLOCS - self.SEULS and self.ligne is None:
            self.fermer()
            self.titre = False

    def handle_data(self, t) -> None:
        if not self.muet:
            self.texte += t


def web(html: str) -> list[Bloc]:
    lecteur = _Web()
    lecteur.feed(html[: LETTRES * 5])
    lecteur.close()
    lecteur.fermer()
    return lecteur.blocs


def _web(chemin: Path) -> Contenu:
    return Contenu(web(courriels.decoder(chemin.read_bytes())))


# --------------------------------------------------------------------------- texte simple et e-mails


def _lignes(texte: str) -> list[Bloc]:
    """Une ligne vide sépare deux paragraphes. Les tabulations alignent des colonnes."""
    res, colle = [], False
    for l in texte.replace("\r\n", "\n").replace("\r", "\n").replace("\x0b", "\n").replace("\x0c", "\n").split("\n"):
        if l.strip(" \t\x07"):
            res.append(Bloc(l.rstrip(), suite=colle))
        colle = bool(l.strip())
    return res


def _simple(chemin: Path) -> Contenu:
    return Contenu(_lignes(courriels.decoder(chemin.read_bytes())[:LETTRES]))


def _markdown(chemin: Path) -> Contenu:
    blocs = _simple(chemin).blocs
    for b in blocs:
        if m := re.match(r"\s*(#{1,6})\s+(.*)", b.texte):
            b.titre, b.texte = len(m[1]) < 4, m[2]
        b.texte = re.sub(r"\*\*|__|`|!?\[([^\]]*)\]\([^)]*\)", lambda m: m[1] or "", b.texte)
    return Contenu([b for b in blocs if not re.fullmatch(r"[\s|:\-=]+", b.texte)])


def _courriel(chemin: Path) -> Contenu:
    c = courriels.lire(chemin)
    tete = [Bloc(c.objet or "E-mail sans titre", titre=True)]
    tete += [Bloc(f"{n} : {v}", suite=i > 0) for i, (n, v) in enumerate((
        ("De", f"{c.nom} <{c.adresse}>" if c.nom and c.adresse else c.expediteur), ("À", c.a), ("Envoyé le", c.date.strftime("%d/%m/%Y à %H:%M") if c.date else ""),
        ("Pièces jointes", ", ".join(n for n, _ in c.pieces)),
    )) if v]
    return Contenu(tete + (_lignes(c.texte[:LETTRES]) if c.texte.strip() else web(c.html)))


# --------------------------------------------------------------------------- ancien format de Word (.doc)


def _ancien_word(chemin: Path) -> Contenu:
    """Le texte est rangé en morceaux, décrits par une table (« piece table ») du format publié par Microsoft."""
    import olefile

    b = chemin.read_bytes()
    if b.lstrip()[:5] == b"{\\rtf":  # beaucoup de .doc sont en fait du RTF ou du HTML
        return Contenu(_lignes(rtf_en_texte(b)))
    if b[:2] == b"PK":
        return _word(chemin)
    if not olefile.isOleFile(chemin):
        texte = courriels.decoder(b)
        return Contenu(web(texte) if "<html" in texte[:3000].lower() else _lignes(texte[:LETTRES]))
    with olefile.OleFileIO(chemin) as o:
        if not o.exists("WordDocument"):
            raise Illisible("ce n'est pas un document Word")
        w = o.openstream("WordDocument").read()
        drapeaux, = struct.unpack_from("<H", w, 0x0A)
        if drapeaux & 0x0100:
            raise Illisible("document protégé par un mot de passe")
        debut, taille = struct.unpack_from("<II", w, 0x01A2)
        table = "1Table" if drapeaux & 0x0200 else "0Table"
        if not o.exists(table):
            raise Illisible("document d'une version de Word antérieure à 1997")
        t = o.openstream(table).read()[debut : debut + taille]
    i = 0
    while i < len(t) and t[i] == 1:  # mises en forme, sans intérêt ici
        i += 3 + struct.unpack_from("<H", t, i + 1)[0]
    if i >= len(t) or t[i] != 2:
        raise Illisible("document Word abîmé")
    longueur, = struct.unpack_from("<I", t, i + 1)
    plan, n, res, lus = t[i + 5 : i + 5 + longueur], (longueur - 4) // 12, [], 0
    for k in range(n):
        a, z = struct.unpack_from("<II", plan, 4 * k)
        ou, = struct.unpack_from("<I", plan, 4 * (n + 1) + 8 * k + 2)
        if ou & 0x40000000:
            place = (ou & 0x3FFFFFFF) // 2
            res.append(w[place : place + z - a].decode("cp1252", "replace"))
        else:
            res.append(w[ou : ou + 2 * (z - a)].decode("utf-16-le", "replace"))
        lus += z - a
        if lus > LETTRES:
            break
    texte = re.sub(r"\x13[^\x14\x15]*\x14?|[\x01\x02\x05\x08\x15]", "", "".join(res))  # champs calculés : on garde leur résultat
    texte = texte.replace("\x07\x07", "\n").replace("\x07", "\t").replace("\x1e", "-").replace("\x1f", "").replace("\xa0", " ")
    return Contenu(_lignes(texte))


FORMATS = {
    ".docx": _word, ".docm": _word, ".dotx": _word, ".doc": _ancien_word, ".odt": _libre, ".ott": _libre, ".rtf": _rtf,
    ".txt": _simple, ".text": _simple, ".log": _simple, ".md": _markdown, ".markdown": _markdown, ".html": _web, ".htm": _web,
    ".xlsx": _excel, ".xlsm": _excel, ".ods": _libre, ".csv": _csv, ".tsv": _csv,
    ".pptx": _powerpoint, ".ppsx": _powerpoint, ".odp": _libre, ".eml": _courriel, ".msg": _courriel,
}


# --------------------------------------------------------------------------- mise en page

LARGEUR, HAUTEUR, MARGE = 1100, 1556, 90  # feuille A4
CORPS, TITRE, LIGNE, GOUTTIERE = 20, 28, 27, 18
POLICES = ("segoeui.ttf", "segoeuib.ttf")


class Feuilles:
    """Place chaque ligne sur une feuille, et dessine les premières."""

    def __init__(self, dessiner):
        from PIL import ImageFont

        def police(nom: str, taille: int):
            try:
                return ImageFont.truetype(nom, taille)
            except OSError:
                return ImageFont.load_default(taille)

        self.normal, self.gras = police(POLICES[0], CORPS), police(POLICES[1], TITRE)
        self.largeurs: dict[tuple[bool, str], float] = {}
        self.dessiner, self.segments, self.page, self.y, self.lettres = dessiner, [], 0, MARGE, 0
        self.image = self.plume = None
        self._nouvelle()

    def _nouvelle(self) -> None:
        from PIL import Image, ImageDraw

        self.image = Image.new("L", (LARGEUR, HAUTEUR), 255) if self.page < APERCUS else None
        self.plume = ImageDraw.Draw(self.image) if self.image else None

    def tourner(self) -> None:
        self.finir()
        self.page, self.y = self.page + 1, MARGE
        self._nouvelle()

    def finir(self) -> None:
        if self.image:
            self.dessiner(self.page, self.image)
            self.image = None

    def mesurer(self, mot: str, gras: bool) -> float:
        if (gras, mot) not in self.largeurs:
            self.largeurs[gras, mot] = (self.gras if gras else self.normal).getlength(mot)
        return self.largeurs[gras, mot]

    def couper(self, texte: str, largeur: float, gras: bool = False) -> list[str]:
        """Retour à la ligne entre deux mots. Un mot plus long que la ligne est coupé."""
        res, ligne, pris, espace = [], [], 0.0, self.mesurer(" ", gras)
        for mot in re.split(r"[ \t\r\n]+", texte.replace("\u202f", "\xa0").strip()):  # « 1 240,50 € » n'est jamais coupé en deux
            l = self.mesurer(mot, gras)
            while l > largeur:
                n = max(1, int(len(mot) * largeur / l) - 1)
                if ligne:
                    res.append(" ".join(ligne))
                    ligne, pris = [], 0.0
                res.append(mot[:n])
                mot = mot[n:]
                l = self.mesurer(mot, gras)
            if ligne and pris + espace + l > largeur:
                res.append(" ".join(ligne))
                ligne, pris = [], 0.0
            pris += l + (espace if ligne else 0)
            ligne.append(mot)
        return res + ([" ".join(ligne)] if ligne else [])

    def ecrire(self, cellules: list[tuple[float, str]], gras: bool = False) -> None:
        """Une ligne : un ou plusieurs textes, chacun à sa place."""
        corps, haut = (TITRE, LIGNE + 10) if gras else (CORPS, LIGNE)
        if self.y + haut > HAUTEUR - MARGE:
            self.tourner()
        for x, t in cellules:
            t = "".join(c for c in t.replace("\xa0", " ") if c.isprintable())
            if t.strip():
                self.segments.append(dict(p=self.page, x=x / LARGEUR, y=(self.y + 2) / HAUTEUR, w=min(self.mesurer(t, gras), LARGEUR - x) / LARGEUR, h=(corps + 3) / HAUTEUR, t=t.strip(), s=1.0))
                self.lettres += len(t)
                if self.plume:
                    self.plume.text((x, self.y), t, fill=25, font=self.gras if gras else self.normal)
        self.y += haut

    def tableau(self, lignes: list[list[str]]) -> None:
        colonnes = max(map(len, lignes), default=0)
        lignes = [[*l, *[""] * (colonnes - len(l))] for l in lignes]
        pleines = [c for c in range(colonnes) if any(l[c].strip() for l in lignes)]
        utile = LARGEUR - 2 * MARGE
        if not pleines:
            return
        if len(pleines) > 9:  # trop de colonnes pour une feuille : chaque ligne devient une phrase
            for l in lignes:
                for bout in self.couper(" ; ".join(l[c].strip().replace("\n", " ") for c in pleines if l[c].strip()), utile):
                    self.ecrire([(MARGE, bout)])
            return
        besoins = [min(max(max(self.mesurer(b, False) for b in (l[c].split("\n") or [""])) for l in lignes[:200]), utile * 0.6) + GOUTTIERE for c in pleines]
        total, x, places = sum(besoins), MARGE, []
        for b in besoins:
            large = b * utile / total if total > utile else b + (utile - total) / len(besoins)
            places.append((x, large - GOUTTIERE))
            x += large
        for l in lignes:
            textes = [[b for part in l[c].split("\n") for b in self.couper(part, places[i][1])] for i, c in enumerate(pleines)]
            for n in range(max(map(len, textes), default=0)):
                self.ecrire([(places[i][0], t[n]) for i, t in enumerate(textes) if n < len(t)])

    def poser(self, blocs: list[Bloc]) -> None:
        for n, b in enumerate(blocs):
            if self.lettres > LETTRES or self.page > 400:
                break
            if b.page and self.segments:
                self.tourner()
            elif n and not b.suite and self.y > MARGE:
                self.y += LIGNE - 1  # un vrai blanc : les passages gardés en mémoire se coupent là
            if b.lignes:
                self.tableau(b.lignes)
            elif "\t" in b.texte.strip():
                self.tableau([re.split(r"\t+", b.texte.strip())])
            else:
                retrait = 24 if re.match(r"\s*[•\-–*]\s", b.texte) else 0
                for bout in self.couper(b.texte, LARGEUR - 2 * MARGE - retrait, b.titre):
                    self.ecrire([(MARGE + retrait, bout)], b.titre)


def traiter(chemin: Path, prefixe: str) -> dict:
    """Même réponse que pour un PDF : segments placés dans la page, et aperçus."""
    contenu = FORMATS[chemin.suffix.lower()](chemin)
    f = Feuilles(lambda p, image: image.save(f"{prefixe}-{p}.jpg", "JPEG", quality=70))
    f.poser([b for b in contenu.blocs if b.texte.strip() or b.lignes])
    f.finir()
    pages = f.page + 1 if f.segments else 0
    return dict(pages=pages, apercus=min(pages, APERCUS), segments=[{k: round(v, 4) if isinstance(v, float) else v for k, v in s.items()} for s in f.segments],
                methode="fichier", facturx=None)
