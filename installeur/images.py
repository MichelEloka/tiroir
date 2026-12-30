"""Dessine les images de l'installateur aux couleurs de Tiroir (à relancer seulement si le dessin change)."""

import io
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

ICI = Path(__file__).resolve().parent
ICONE = (ICI.parent / "interface/public/icone.svg").read_text("utf-8")
POLICE = next((ICI.parent / "tiroir/web/assets").glob("bricolage-grotesque-latin-wght*")).as_uri()


def tiroir(y, ouvert=False):
    x, l, fond, poignee = (12, 152, "#22625a", "#ffd84d") if ouvert else (12, 140, "#1c4f48", "#5f8b84")
    papiers = f'<rect x="26" y="{y - 7}" width="84" height="16" rx="2" fill="#fbf7ea"/><rect x="64" y="{y - 5}" width="76" height="16" rx="2" fill="#e6dfc4"/>' if ouvert else ""
    return f'{papiers}<rect x="{x}" y="{y}" width="{l}" height="42" rx="6" fill="{fond}"/><rect x="{x + l - 40}" y="{y + 18}" width="24" height="6" rx="3" fill="{poignee}"/>' + (
        f'<rect x="22" y="{y + 11}" width="66" height="20" rx="3" fill="#fbf7ea"/>' if ouvert else f'<rect x="22.5" y="{y + 11.5}" width="65" height="19" rx="3" fill="none" stroke="#3d756d"/>')


LATERALE = f"""<body style="margin:0;background:#143f3a"><style>@font-face{{font-family:B;src:url({POLICE});font-weight:200 800}}</style>
<div style="position:absolute;left:14px;top:18px;width:34px">{ICONE}</div>
<div style="position:absolute;left:55px;top:19px;font:700 25px/32px B;color:#fbf7ea">Tiroir</div>
<svg width="164" height="314" style="position:absolute;left:0;top:0">{tiroir(94, True)}{tiroir(146)}{tiroir(194)}{tiroir(242)}</svg></body>"""
ENTETE = f'<body style="margin:0;background:#fff"><div style="position:absolute;right:12px;top:8px;width:40px">{ICONE}</div></body>'

with sync_playwright() as pw:
    nav = pw.chromium.launch(channel="msedge")
    for nom, html, l, h in (("laterale", LATERALE, 164, 314), ("entete", ENTETE, 150, 57)):
        page = nav.new_page(viewport={"width": l, "height": h}, device_scale_factor=3)
        f = ICI / f"images/{nom}.html"
        f.write_text(f"<!doctype html><meta charset=utf-8>{html}", "utf-8")
        page.goto(f.as_uri())
        page.evaluate("document.fonts.ready.then(() => 0)")
        Image.open(io.BytesIO(page.screenshot())).convert("RGB").save(ICI / f"images/{nom}.bmp")
        f.unlink()
    nav.close()
