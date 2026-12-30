"""Processus de lecture des documents (PDF, images, OCR) et de recherche par le sens.

Il est séparé du service pour deux raisons : la mémoire de l'OCR est rendue à
Windows dès que le lot est fini, et un fichier abîmé ne peut pas arrêter l'application.
Protocole : une ligne JSON par demande sur l'entrée, une ligne JSON par réponse sur la sortie.
"""

from __future__ import annotations

import base64
import json
import os
import re
import sqlite3
import sys
import time
from pathlib import Path

PAGES_LUES = 6  # au-delà, un scan n'est lu que sur ses premières pages et la dernière : l'OCR est lent
PAGES_TEXTE = 200  # le texte déjà présent dans un PDF ne coûte presque rien : il est lu en entier, pour l'assistant
LARGEUR_APERCU = 1100
ECHELLE_OCR = 200 / 72

_ocr = None
_vecteurs = None


def moteur_ocr(coeurs: int):
    """Chargé seulement si un document en a vraiment besoin."""
    global _ocr
    if _ocr is None:
        from rapidocr import RapidOCR

        _ocr = RapidOCR(
            params={
                "EngineConfig.onnxruntime.intra_op_num_threads": coeurs,
                "EngineConfig.onnxruntime.inter_op_num_threads": 1,
                "Global.log_level": "error",
            }
        )
    return _ocr


def _reconnaitre(img, coeurs: int):
    r = moteur_ocr(coeurs)(img)
    return [] if r.boxes is None else [(b, t, s) for b, t, s in zip(r.boxes, r.txts, r.scores) if t.strip()]


def lire_image(img, coeurs: int):
    """OCR d'une page. Renvoie l'image redressée et ses segments."""
    import cv2
    import numpy as np

    lu = _reconnaitre(img, coeurs)

    def couche(b):
        return np.linalg.norm(b[1] - b[0]) * 1.5 < np.linalg.norm(b[3] - b[0])

    longs = [b for b, t, _ in lu if len(t) > 3]
    if longs and sum(couche(b) for b in longs) > len(longs) / 2:  # page scannée sur le côté
        essais = []
        for sens in (cv2.ROTATE_90_CLOCKWISE, cv2.ROTATE_90_COUNTERCLOCKWISE):
            tournee = cv2.rotate(img, sens)
            res = _reconnaitre(tournee, coeurs)
            essais.append((sum(s * len(t) for _, t, s in res), tournee, res))
        _, img, lu = max(essais, key=lambda e: e[0])

    h, w = img.shape[:2]
    pentes = [np.degrees(np.arctan2(b[1][1] - b[0][1], b[1][0] - b[0][0])) for b, t, _ in lu if len(t) > 6]
    angle = float(np.median(pentes)) if pentes else 0.0
    m = None
    if 0.25 < abs(angle) < 20:  # page de travers : on la redresse pour aligner les lignes
        m = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1)
        img = cv2.warpAffine(img, m, (w, h), borderValue=(255, 255, 255))
    segments = []
    for b, t, s in lu:
        if m is not None:
            b = b @ m[:, :2].T + m[:, 2]
        x0, y0, x1, y1 = b[:, 0].min(), b[:, 1].min(), b[:, 0].max(), b[:, 1].max()
        segments.append(dict(x=float(x0 / w), y=float(y0 / h), w=float((x1 - x0) / w), h=float((y1 - y0) / h), t=t.strip(), s=round(float(s), 3)))
    return img, segments


def segments_pdf(page) -> list[dict]:
    """Texte déjà présent dans le PDF : ni OCR ni IA, et aucune erreur de lecture."""
    larg, haut = page.get_size()
    tp = page.get_textpage()
    bouts = []
    for i in range(tp.count_rects()):
        g, b, d, h = tp.get_rect(i)
        t = re.sub(r"\s+", " ", tp.get_text_bounded(g, b, d, h)).strip()
        if t:
            bouts.append([g, haut - h, d, haut - b, t])
    bouts.sort(key=lambda r: (round((r[1] + r[3]) / 2 / 3), r[0]))
    fusion: list[list] = []
    for r in bouts:  # réunit les morceaux d'une même phrase, coupés par un changement de style
        if fusion:
            p = fusion[-1]
            hauteur = max(p[3] - p[1], r[3] - r[1], 1)
            if abs((p[1] + p[3]) / 2 - (r[1] + r[3]) / 2) < hauteur * 0.4 and -hauteur < r[0] - p[2] < hauteur * 0.7:
                if r[4] not in p[4] or r[0] >= p[2] - 1:
                    p[4] += ("" if r[0] - p[2] < hauteur * 0.08 else " ") + r[4]
                p[1], p[2], p[3] = min(p[1], r[1]), max(p[2], r[2]), max(p[3], r[3])
                continue
        fusion.append(list(r))
    tp.close()
    return [
        dict(x=g / larg, y=a / haut, w=(d - g) / larg, h=max((b - a) / haut, 0.004), t=t, s=1.0) for g, a, d, b, t in fusion
    ]


def enregistrer_apercu(img, chemin: Path) -> None:
    import cv2

    h, w = img.shape[:2]
    if w > LARGEUR_APERCU:
        img = cv2.resize(img, (LARGEUR_APERCU, round(h * LARGEUR_APERCU / w)), interpolation=cv2.INTER_AREA)
    ok, tampon = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 80])
    if ok:
        chemin.write_bytes(tampon.tobytes())


def images_du_fichier(chemin: Path):
    import cv2
    import numpy as np
    from PIL import Image, ImageOps, ImageSequence

    Image.MAX_IMAGE_PIXELS = 120_000_000
    with Image.open(chemin) as im:
        for n, cadre in enumerate(ImageSequence.Iterator(im)):
            if n >= PAGES_LUES:
                break
            vue = ImageOps.exif_transpose(cadre)
            if vue.mode in ("RGBA", "LA", "P"):
                vue = vue.convert("RGBA")
                fond = Image.new("RGBA", vue.size, "white")
                fond.alpha_composite(vue)
                vue = fond
            img = cv2.cvtColor(np.asarray(vue.convert("RGB")), cv2.COLOR_RGB2BGR)
            if max(img.shape[:2]) > 2600:
                f = 2600 / max(img.shape[:2])
                img = cv2.resize(img, None, fx=f, fy=f, interpolation=cv2.INTER_AREA)
            yield img


def traiter(demande: dict) -> dict:
    chemin, prefixe, coeurs = Path(demande["chemin"]), Path(demande["apercu"]), demande.get("coeurs", 2)
    segments: list[dict] = []
    methode, facturx, apercus = "texte", None, 0

    def ajouter(p: int, liste: list[dict]) -> None:
        for s in liste:
            segments.append({"p": p, **{k: round(v, 4) if isinstance(v, float) else v for k, v in s.items()}})

    from . import textes

    if chemin.suffix.lower() in textes.FORMATS:
        return textes.traiter(chemin, prefixe)
    if chemin.suffix.lower() == ".pdf":
        import pypdfium2 as pdfium

        pdf = pdfium.PdfDocument(chemin)
        pages = len(pdf)
        for i in range(pdf.count_attachments()):
            piece = pdf.get_attachment(i)
            if piece.get_name().lower() in ("factur-x.xml", "zugferd-invoice.xml", "xrechnung.xml"):
                donnees = bytes(piece.get_data())
                if len(donnees) < 5_000_000:
                    facturx = donnees.decode("utf-8", "replace")
        for p in [*range(min(pages, PAGES_TEXTE)), *([pages - 1] if pages > PAGES_TEXTE else [])]:
            page, montree = pdf[p], p < PAGES_LUES or p == pages - 1
            trouves = segments_pdf(page) if page.get_rotation() == 0 else []
            if not montree:
                ajouter(p, trouves)
                page.close()
                continue
            if sum(len(s["t"]) for s in trouves) >= 25:
                img = page.render(scale=LARGEUR_APERCU / page.get_size()[0]).to_numpy()
            else:
                methode = "ocr"
                img, trouves = lire_image(page.render(scale=min(ECHELLE_OCR, 2600 / max(page.get_size()))).to_numpy()[:, :, :3].copy(), coeurs)
            enregistrer_apercu(img, Path(f"{prefixe}-{p}.jpg"))
            apercus = p + 1 if p == apercus else apercus
            ajouter(p, trouves)
            page.close()
        pdf.close()
    else:
        methode, pages = "ocr", 0
        for p, img in enumerate(images_du_fichier(chemin)):
            img, trouves = lire_image(img, coeurs)
            enregistrer_apercu(img, Path(f"{prefixe}-{p}.jpg"))
            pages = apercus = p + 1
            ajouter(p, trouves)
    return dict(pages=pages, apercus=apercus, segments=segments, methode=methode, facturx=facturx)


def vecteurs(demande: dict):
    global _vecteurs
    if _vecteurs is None:
        from .vecteurs import Vecteurs

        _vecteurs = Vecteurs(Path(demande["modele"]), demande.get("coeurs", 2))
    return _vecteurs


def vectoriser(demande: dict) -> dict:
    v = vecteurs(demande).calculer(demande["vecteurs"]).astype("float16")  # deux fois moins de place, même classement
    return {"vecteurs": [base64.b64encode(x.tobytes()).decode() for x in v]}


def etalon(demande: dict) -> dict:
    from .catalogue import mesurer

    return {"pc": mesurer(Path(demande["etalon"]), demande["coeurs"])}


def comparer(demande: dict) -> dict:
    v = vecteurs(demande).calculer([demande["comparer"], *demande["textes"]])
    return {"notes": [round(float(x), 4) for x in v[1:] @ v[0]]}


MEMOIRES = {
    "passages": "SELECT p.id, p.document, p.vecteur FROM passages p JOIN documents d ON d.id=p.document WHERE d.statut NOT IN ('ignore','doublon')",
    "souvenirs": "SELECT id, conversation, vecteur FROM souvenirs",
}


def chercher(demande: dict) -> dict:
    """Compare la question à toute une mémoire. La base est ouverte en lecture seule."""
    import numpy as np

    from .vecteurs import DIMENSION

    q = vecteurs(demande).calculer([demande["chercher"]])[0]
    c = sqlite3.connect(f"{Path(demande['base']).resolve().as_uri()}?mode=ro", uri=True)
    lignes = c.execute(MEMOIRES[demande["memoire"]]).fetchall()
    c.close()
    if demande["documents"] is not None:
        permis = set(demande["documents"])
        lignes = [x for x in lignes if x[1] in permis]
    if not lignes:
        return {"passages": []}
    notes = np.frombuffer(b"".join(x[2] or bytes(DIMENSION * 2) for x in lignes), np.float16).reshape(-1, DIMENSION).astype(np.float32) @ q
    bonus = dict(demande["bonus"])
    notes += np.array([bonus.get(x[0], 0) for x in lignes], np.float32)
    return {"passages": [[lignes[i][0], round(float(notes[i]), 4)] for i in np.argsort(-notes)[: demande["limite"]]]}


def main() -> None:
    sortie = os.fdopen(os.dup(1), "w", encoding="utf-8")
    os.dup2(2, 1)  # aucun message de bibliothèque ne doit se mêler au protocole
    for ligne in sys.stdin.buffer:
        demande = json.loads(ligne)
        debut = time.perf_counter()
        try:
            action = next((f for c, f in (("vecteurs", vectoriser), ("chercher", chercher), ("comparer", comparer), ("etalon", etalon)) if c in demande), traiter)
            reponse = {"ok": True, **action(demande)}
        except Exception as e:  # le service affiche l'erreur sur le document concerné
            reponse = {"ok": False, "erreur": f"{type(e).__name__}: {e}"[:300]}
        reponse["ms"] = round((time.perf_counter() - debut) * 1000)
        sortie.write(json.dumps(reponse, ensure_ascii=False) + "\n")
        sortie.flush()


if __name__ == "__main__":
    main()
