"""Outils communs aux essais dans un vrai navigateur (Edge, déjà présent dans Windows)."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
# TIROIR_EXE=chemin\Tiroir.exe : les mêmes essais sur la version installée
PROGRAMME = [os.environ["TIROIR_EXE"]] if os.environ.get("TIROIR_EXE") else [sys.executable, "-m", "tiroir"]


@contextmanager
def service(**env):
    """Lance un vrai service dans un dossier jetable."""
    d = Path(tempfile.mkdtemp(prefix="tiroir-essai-"))
    p = subprocess.Popen(
        [*PROGRAMME, "--role=service"], cwd=RACINE,
        env={**os.environ, "TIROIR_DONNEES": str(d / "donnees"), "PYTHONUTF8": "1", "TIROIR_NOTIFICATIONS": str(d / "alertes.jsonl"), "TIROIR_DEMARRAGE": str(d / "demarrage.txt"), **env},
        creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
    )
    try:
        f = d / "donnees" / "service.json"
        for _ in range(100):
            if f.exists() and f.read_text("utf-8").endswith("}"):
                break
            time.sleep(0.1)
        yield d, json.loads(f.read_text("utf-8")), p
    finally:
        try:
            import http.client

            i = json.loads(f.read_text("utf-8"))
            c = http.client.HTTPConnection("127.0.0.1", i["port"], timeout=3)
            c.request("POST", "/api/quitter", headers={"X-Tiroir": "1", "X-Tiroir-Cle": i["cle"]})
            c.getresponse().read()
            p.wait(15)
        except Exception:
            p.kill()
        shutil.rmtree(d, ignore_errors=True)


@contextmanager
def fenetre(infos, largeur=1280, hauteur=840, sombre=False):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        nav = pw.chromium.launch(channel="msedge", headless=True)
        ctx = nav.new_context(viewport={"width": largeur, "height": hauteur}, locale="fr-FR", color_scheme="dark" if sombre else "light")
        page = ctx.new_page()
        page.set_default_timeout(20000)
        page.erreurs = []
        page.exterieur = []
        page.on("console", lambda m: page.erreurs.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: page.erreurs.append(str(e)))
        page.on("request", lambda r: page.exterieur.append(r.url) if "//127.0.0.1" not in r.url and not r.url.startswith(("blob:", "data:")) else None)
        page.goto(f"http://127.0.0.1:{infos['port']}/?cle={infos['cle']}")
        yield page
        nav.close()
