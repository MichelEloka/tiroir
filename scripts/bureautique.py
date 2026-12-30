"""Petits fichiers de bureau fictifs, écrits sans Word ni LibreOffice : pour les exemples et les essais.

Un contenu est une liste de blocs : un texte, un titre (« # Titre ») ou un tableau (liste de lignes).
"""

import io
import struct
import zipfile
from datetime import datetime, timezone
from html import escape

W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
S = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
LIENS = "http://schemas.openxmlformats.org/package/2006/relationships"
GENRE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


def _zip(**parties) -> bytes:
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
        for nom, contenu in parties.items():
            z.writestr(nom, contenu if nom == "mimetype" else '<?xml version="1.0" encoding="UTF-8"?>' + contenu)
    return b.getvalue()


def _types(*parties) -> str:
    return ('<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>' + "".join(f'<Override PartName="/{n}" ContentType="application/vnd.openxmlformats-officedocument.{t}+xml"/>' for n, t in parties) + "</Types>")


def _liens(*cibles) -> str:
    return f'<Relationships xmlns="{LIENS}">' + "".join(f'<Relationship Id="rId{i}" Type="{GENRE}/{g}" Target="{c}"/>' for i, (g, c) in enumerate(cibles, 1)) + "</Relationships>"


def docx(blocs, pied: str = "") -> bytes:
    def p(t):
        style = '<w:pPr><w:pStyle w:val="Heading1"/></w:pPr>' if t.startswith("# ") else ""
        return f'<w:p>{style}<w:r><w:t xml:space="preserve">{escape(t.removeprefix("# "))}</w:t></w:r></w:p>'

    def bloc(b):
        return p(b) if isinstance(b, str) else "<w:tbl>" + "".join("<w:tr>" + "".join(f"<w:tc>{p(c)}</w:tc>" for c in l) + "</w:tr>" for l in b) + "</w:tbl>"

    return _zip(**{
        "[Content_Types].xml": _types(("word/document.xml", "wordprocessingml.document.main"), ("word/footer1.xml", "wordprocessingml.footer")),
        "_rels/.rels": _liens(("officeDocument", "word/document.xml")), "word/_rels/document.xml.rels": _liens(("footer", "footer1.xml")),
        "word/document.xml": f"<w:document {W}><w:body>{''.join(map(bloc, blocs))}</w:body></w:document>", "word/footer1.xml": f"<w:ftr {W}>{p(pied)}</w:ftr>",
    })


def odt(blocs, genre: str = "text") -> bytes:
    def bloc(b):
        if isinstance(b, str):
            return f"<text:h>{escape(b[2:])}</text:h>" if b.startswith("# ") else f"<text:p>{escape(b)}</text:p>"
        return '<table:table table:name="Feuille1">' + "".join("<table:table-row>" + "".join(f"<table:table-cell><text:p>{escape(c)}</text:p></table:table-cell>" for c in l) + "</table:table-row>" for l in b) + "</table:table>"

    o = "urn:oasis:names:tc:opendocument:xmlns:"
    corps = "".join(map(bloc, blocs))
    return _zip(mimetype=f"application/vnd.oasis.opendocument.{genre}", **{
        "content.xml": f'<office:document-content xmlns:office="{o}office:1.0" xmlns:text="{o}text:1.0" xmlns:table="{o}table:1.0"><office:body><office:{genre}>{corps}</office:{genre}></office:body></office:document-content>',
    })


def xlsx(lignes, feuille: str = "Feuille1") -> bytes:
    """Un nombre, un texte, ou une date (écrite comme Excel : un nombre de jours et un format)."""
    def cellule(v):
        if isinstance(v, datetime):
            return f'<c s="1"><v>{(v - datetime(1899, 12, 30)).days}</v></c>'
        return f"<c><v>{v}</v></c>" if isinstance(v, (int, float)) else f'<c t="inlineStr"><is><t>{escape(v)}</t></is></c>'

    return _zip(**{
        "[Content_Types].xml": _types(("xl/workbook.xml", "spreadsheetml.sheet.main"), ("xl/worksheets/sheet1.xml", "spreadsheetml.worksheet"), ("xl/styles.xml", "spreadsheetml.styles")),
        "_rels/.rels": _liens(("officeDocument", "xl/workbook.xml")), "xl/_rels/workbook.xml.rels": _liens(("worksheet", "worksheets/sheet1.xml"), ("styles", "styles.xml")),
        "xl/workbook.xml": f'<workbook {S}><sheets><sheet name="{escape(feuille)}" sheetId="1" r:id="rId1"/></sheets></workbook>',
        "xl/styles.xml": f'<styleSheet {S}><cellXfs count="2"><xf numFmtId="0"/><xf numFmtId="14"/></cellXfs></styleSheet>',
        "xl/worksheets/sheet1.xml": f"<worksheet {S}><sheetData>{''.join('<row>' + ''.join(map(cellule, l)) + '</row>' for l in lignes)}</sheetData></worksheet>",
    })


def pptx(vues) -> bytes:
    """Chaque vue : [titre, ligne, ligne…]."""
    n = 'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"'

    def forme(t, titre):
        return f'<p:sp><p:nvSpPr><p:nvPr>{"<p:ph type=" + chr(34) + "title" + chr(34) + "/>" if titre else ""}</p:nvPr></p:nvSpPr><p:txBody>' + "".join(f"<a:p><a:r><a:t>{escape(x)}</a:t></a:r></a:p>" for x in t) + "</p:txBody></p:sp>"

    return _zip(**{"[Content_Types].xml": _types(("ppt/presentation.xml", "presentationml.presentation.main"))}, **{
        f"ppt/slides/slide{i}.xml": f"<p:sld {n}><p:cSld><p:spTree>{forme(v[:1], True)}{forme(v[1:], False)}</p:spTree></p:cSld></p:sld>" for i, v in enumerate(vues, 1)})


def rtf(lignes) -> bytes:
    def coder(t):
        return "".join(c if ord(c) < 128 and c not in "\\{}" else f"\\'{c.encode('cp1252').hex()}" if c.encode("cp1252", "ignore") else f"\\u{ord(c)}?" for c in t)

    return ("{\\rtf1\\ansi\\ansicpg1252{\\fonttbl{\\f0 Arial;}}\\f0 " + "\\par\n".join(map(coder, lignes)) + "}").encode("ascii")


# --------------------------------------------------------------------------- .msg d'Outlook

LIBRE, FIN, FAT = 0xFFFFFFFF, 0xFFFFFFFE, 0xFFFFFFFD


def ole(parties: dict[str, bytes]) -> bytes:
    """Fichier composé de Microsoft (.msg, .doc, .xls) : un petit système de fichiers, ici sans optimisation."""
    noeuds = [["Root Entry", 5, None, b""]]  # nom, genre (5 racine, 1 dossier, 2 fichier), parent, contenu
    rangs = {"": 0}
    for chemin, contenu in parties.items():
        dossier, _, nom = chemin.rpartition("/")
        if dossier not in rangs:
            rangs[dossier] = len(noeuds)
            noeuds.append([dossier, 1, 0, b""])
        noeuds.append([nom, 2, rangs[dossier], contenu])
    mini, mini_fat, debuts = b"", [], {}
    for i, (_, genre, _, contenu) in enumerate(noeuds):
        if genre == 2 and contenu and len(contenu) < 4096:
            debuts[i], n = len(mini_fat), -(-len(contenu) // 64)
            mini_fat += [*range(debuts[i] + 1, debuts[i] + n), FIN]
            mini += contenu.ljust(n * 64, b"\0")
    secteurs, fat = [], []

    def poser(b: bytes) -> int:
        if not b:
            return FIN
        debut, n = len(secteurs), -(-len(b) // 512)
        secteurs.extend(b[k * 512 : (k + 1) * 512].ljust(512, b"\0") for k in range(n))
        fat.extend([*range(debut + 1, debut + n), FIN])
        return debut

    for i, (_, genre, _, contenu) in enumerate(noeuds):
        if genre == 2 and len(contenu) >= 4096:
            debuts[i] = poser(contenu)
    debuts[0] = poser(mini)
    table = struct.pack(f"<{len(mini_fat)}I", *mini_fat)
    debut_mini_fat, n_mini_fat = poser(table.ljust(-(-len(table) // 512) * 512, b"\xff")), -(-len(table) // 512)
    repertoire = b""
    for i, (nom, genre, _, contenu) in enumerate(noeuds):
        enfants = [k for k, x in enumerate(noeuds) if x[2] == i]
        freres = [k for k, x in enumerate(noeuds) if x[2] == noeuds[i][2] and k > i] if i else []
        n = nom.encode("utf-16-le")
        repertoire += n.ljust(64, b"\0") + struct.pack("<HBB3I", len(n) + 2, genre, 1, LIBRE, freres[0] if freres else LIBRE, enfants[0] if enfants else LIBRE)
        repertoire += b"\0" * 36 + struct.pack("<IQ", debuts.get(i, FIN), len(mini) if i == 0 else len(contenu))
    debut_repertoire, n_fat = poser(repertoire), 1
    while (len(secteurs) + n_fat) > n_fat * 128:
        n_fat += 1
    premiers = list(range(len(secteurs), len(secteurs) + n_fat))
    fat = (fat + [FAT] * n_fat + [LIBRE] * (n_fat * 128))[: n_fat * 128]
    entete = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\0" * 16 + struct.pack("<5H6x", 0x3E, 3, 0xFFFE, 9, 6)
    entete += struct.pack("<9I", 0, n_fat, debut_repertoire, 0, 4096, debut_mini_fat, n_mini_fat, FIN, 0) + struct.pack("<109I", *(premiers + [LIBRE] * 109)[:109])
    return entete + b"".join(secteurs) + struct.pack(f"<{len(fat)}I", *fat)


def msg(objet: str, nom: str, adresse: str, texte: str, quand: datetime, pieces=(), ident: str = "") -> bytes:
    """E-mail tel qu'Outlook l'enregistre. `quand` : heure de cet ordinateur."""
    u = lambda t: t.encode("utf-16-le")  # noqa: E731
    depuis_1601 = quand.astimezone(timezone.utc) - datetime(1601, 1, 1, tzinfo=timezone.utc)
    parties = {
        "__properties_version1.0": b"\0" * 32 + struct.pack("<HHIQ", 0x40, 0x0E06, 6, int(depuis_1601.total_seconds()) * 10**7),
        "__substg1.0_0037001F": u(objet), "__substg1.0_0C1A001F": u(nom), "__substg1.0_0C1F001F": u("/O=ENTREPRISE/CN=INTERNE"), "__substg1.0_5D01001F": u(adresse),
        "__substg1.0_0E04001F": u("Société Modèle"), "__substg1.0_1000001F": u(texte), "__substg1.0_1035001F": u(ident or f"<{abs(hash(objet))}@exemple.example>"),
    }
    for i, (titre, donnees) in enumerate(pieces):
        parties |= {f"__attach_version1.0_#{i:08X}/__substg1.0_3707001F": u(titre), f"__attach_version1.0_#{i:08X}/__substg1.0_37010102": donnees}
    return ole(parties)
