"""Export Excel (.xlsx) sans bibliothèque : le format est un zip de fichiers XML."""

from __future__ import annotations

import io
import zipfile
from datetime import date, datetime
from xml.sax.saxutils import escape

COLONNES = [
    ("Date", "date_document", 12), ("Type", "type", 11), ("Expéditeur", "emetteur", 30), ("Numéro", "numero", 18),
    ("Objet", "objet", 34), ("Total HT", "total_ht", 13), ("TVA", "tva", 12), ("Total TTC", "total_ttc", 13),
    ("Net à payer", "net_a_payer", 13), ("Échéance", "date_echeance", 12), ("Suivi", "suivi", 13), ("Fichier", "sortie", 60),
    ("Nom d'origine", "origine", 30), ("Reçu le", "recu", 17), ("Fichier créé le", "date_fichier", 17),
]
SUIVIS = {"a_payer": "À payer", "payee": "Payée", "en_attente": "En attente", "accepte": "Accepté", "refuse": "Refusé"}
P = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
NS = "http://schemas.openxmlformats.org/"


def _cellule(ref: str, v: object, cle: str) -> str:
    if v in (None, ""):
        return ""
    if cle in ("date_document", "date_echeance"):
        return f'<c r="{ref}" s="2"><v>{(date.fromisoformat(v) - date(1899, 12, 30)).days}</v></c>'
    if cle in ("recu", "date_fichier"):
        return f'<c r="{ref}" s="4"><v>{(datetime.fromisoformat(v) - datetime(1899, 12, 30)).total_seconds() / 86400:.6f}</v></c>'
    if isinstance(v, (int, float)):
        return f'<c r="{ref}" s="3"><v>{v}</v></c>'
    # texte « en ligne » : jamais interprété comme une formule
    return f'<c r="{ref}" t="inlineStr"><is><t xml:space="preserve">{escape(str(v))}</t></is></c>'


def exporter(documents: list[dict], categories: dict[str, str] | None = None) -> bytes:
    lettres = [chr(65 + i) for i in range(len(COLONNES))]
    lignes = ['<row r="1">' + "".join(f'<c r="{a}1" t="inlineStr" s="1"><is><t>{t}</t></is></c>' for a, (t, _, _) in zip(lettres, COLONNES)) + "</row>"]
    for n, d in enumerate(documents, 2):
        d = {**d, "type": (categories or {}).get(d["type"]) or (d["type"] or "").capitalize(), "suivi": SUIVIS.get(d["suivi"], "")}
        lignes.append(f'<row r="{n}">' + "".join(_cellule(f"{a}{n}", d[c], c) for a, (_, c, _) in zip(lettres, COLONNES)) + "</row>")
    cols = "".join(f'<col min="{i}" max="{i}" width="{l}" customWidth="1"/>' for i, (_, _, l) in enumerate(COLONNES, 1))
    feuille = (
        f'{P}<worksheet xmlns="{NS}spreadsheetml/2006/main"><sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" '
        f'activePane="bottomLeft" state="frozen"/></sheetView></sheetViews><cols>{cols}</cols><sheetData>{"".join(lignes)}</sheetData>'
        f'<autoFilter ref="A1:{lettres[-1]}{len(documents) + 1}"/></worksheet>'
    )
    styles = (
        f'{P}<styleSheet xmlns="{NS}spreadsheetml/2006/main"><numFmts count="3"><numFmt numFmtId="164" formatCode="dd/mm/yyyy"/><numFmt numFmtId="166" formatCode="dd/mm/yyyy\\ hh:mm"/>'
        '<numFmt numFmtId="165" formatCode="#,##0.00\\ &quot;€&quot;"/></numFmts><fonts count="2"><font><sz val="11"/><name val="Calibri"/></font>'
        '<font><b/><sz val="11"/><name val="Calibri"/></font></fonts><fills count="2"><fill><patternFill patternType="none"/></fill>'
        '<fill><patternFill patternType="gray125"/></fill></fills><borders count="1"><border/></borders><cellStyleXfs count="1"><xf/></cellStyleXfs>'
        '<cellXfs count="5"><xf/><xf fontId="1" applyFont="1"/><xf numFmtId="164" applyNumberFormat="1"/><xf numFmtId="165" applyNumberFormat="1"/><xf numFmtId="166" applyNumberFormat="1"/>'
        "</cellXfs></styleSheet>"
    )
    t = "application/vnd.openxmlformats-officedocument.spreadsheetml."
    fichiers = {
        "[Content_Types].xml": f'{P}<Types xmlns="{NS}package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        f'<Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="{t}sheet.main+xml"/>'
        f'<Override PartName="/xl/worksheets/sheet1.xml" ContentType="{t}worksheet+xml"/><Override PartName="/xl/styles.xml" ContentType="{t}styles+xml"/></Types>',
        "_rels/.rels": f'{P}<Relationships xmlns="{NS}package/2006/relationships"><Relationship Id="rId1" Type="{NS}officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>',
        "xl/workbook.xml": f'{P}<workbook xmlns="{NS}spreadsheetml/2006/main" xmlns:r="{NS}officeDocument/2006/relationships"><sheets><sheet name="Documents" sheetId="1" r:id="rId1"/></sheets></workbook>',
        "xl/_rels/workbook.xml.rels": f'{P}<Relationships xmlns="{NS}package/2006/relationships"><Relationship Id="rId1" Type="{NS}officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
        f'<Relationship Id="rId2" Type="{NS}officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>',
        "xl/worksheets/sheet1.xml": feuille,
        "xl/styles.xml": styles,
    }
    tampon = io.BytesIO()
    with zipfile.ZipFile(tampon, "w", zipfile.ZIP_DEFLATED) as z:
        for nom, contenu in fichiers.items():
            z.writestr(nom, contenu)
    return tampon.getvalue()
