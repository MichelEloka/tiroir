"""Point d'entrée. Un seul programme, plusieurs rôles : fenêtre, service, lecture, dialogue, arrêt."""

from __future__ import annotations

import http.client
import json
import os
import re
import secrets
import subprocess
import sys
import time
import traceback
from pathlib import Path

from . import __version__


def dossier_donnees() -> Path:
    if v := os.environ.get("TIROIR_DONNEES"):
        return Path(v)
    return Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local/share") / "Tiroir"


def appeler(infos: dict, methode: str, chemin: str, corps: dict | None = None, delai: float = 3) -> dict | None:
    try:
        c = http.client.HTTPConnection("127.0.0.1", infos["port"], timeout=delai)
        c.request(methode, chemin, json.dumps(corps) if corps is not None else None, headers={"X-Tiroir-Cle": infos["cle"], "X-Tiroir": "1"})
        r = c.getresponse()
        return json.load(r) if r.status == 200 else None
    except (OSError, ValueError, http.client.HTTPException):
        return None


def service_actif(d: Path) -> dict | None:
    try:
        infos = json.loads((d / "service.json").read_text("utf-8"))
    except (OSError, ValueError):
        return None
    etat = appeler(infos, "GET", "/api/etat")
    return {**infos, "version": etat["version"]} if etat else None


def service(d: Path) -> None:
    d.mkdir(parents=True, exist_ok=True)
    verrou = open(d / "verrou", "a+b")
    try:  # une seule instance par utilisateur
        if sys.platform == "win32":
            import msvcrt

            verrou.seek(0)
            msvcrt.locking(verrou.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(verrou, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return
    try:
        from .serveur import Serveur
        from .traitement import Tiroir

        liberer_dll()
        t = Tiroir(d)
        s = Serveur(t, secrets.token_urlsafe(32), int(os.environ.get("TIROIR_PORT", 0)))
    except Exception as e:
        from .base import DonneesTropRecentes

        message = str(e) if isinstance(e, DonneesTropRecentes) else f"Tiroir n'a pas pu démarrer. Le détail est dans {d / 'erreur.txt'}"
        (d / "erreur.txt").write_text(f"{message}\n\n{traceback.format_exc()}", "utf-8")
        raise SystemExit(1) from None
    (d / "erreur.txt").unlink(missing_ok=True)
    (d / "service.json").write_text(json.dumps({"port": s.server_address[1], "cle": s.cle, "pid": os.getpid()}), "utf-8")
    t.demarrer()
    try:
        s.serve_forever(poll_interval=1)
    except KeyboardInterrupt:
        pass
    finally:
        (d / "service.json").unlink(missing_ok=True)
        t.arreter()


def liberer_dll() -> None:
    """Version installée : les programmes ouverts par Tiroir ne doivent pas charger ses bibliothèques."""
    if sys.platform == "win32" and getattr(sys, "frozen", False):
        import ctypes

        ctypes.windll.kernel32.SetDllDirectoryW(None)


def arreter_service(infos: dict) -> None:
    import psutil

    appeler(infos, "POST", "/api/quitter")
    try:
        psutil.Process(infos["pid"]).wait(15)
    except (psutil.NoSuchProcess, psutil.TimeoutExpired):
        pass


def quitter(d: Path, desinstaller: bool) -> None:
    """Appelé par l'installateur : ferme Tiroir proprement avant de remplacer ou de retirer ses fichiers."""
    import psutil

    from . import systeme

    if infos := service_actif(d):
        arreter_service(infos)
    if getattr(sys, "frozen", False):
        moi = os.path.normcase(sys.executable)
        restants = [p for p in psutil.process_iter(["exe"]) if p.pid != os.getpid() and os.path.normcase(p.info["exe"] or "") == moi]
        for p in restants:
            try:
                p.kill()
            except psutil.NoSuchProcess:
                pass
        psutil.wait_procs(restants, timeout=5)
    if desinstaller:
        systeme.oublier_demarrage()


class DemarrageImpossible(Exception):
    pass


def demarrer_service(d: Path) -> dict:
    from .systeme import commande_python

    if infos := service_actif(d):
        if infos["version"] == __version__:
            return infos
        arreter_service(infos)  # resté ouvert pendant une mise à jour
    options = {}
    if sys.platform == "win32":
        options["creationflags"] = subprocess.CREATE_NO_WINDOW
    p = subprocess.Popen(commande_python("service"), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **options)
    limite = time.time() + 20
    while time.time() < limite:
        if infos := service_actif(d):
            return infos
        if p.poll():  # arrêt sur une erreur ; 0 veut dire qu'un autre service démarre déjà
            break
        time.sleep(0.15)
    try:
        message = (d / "erreur.txt").read_text("utf-8").split("\n")[0]
    except OSError:
        message = "Tiroir n'a pas pu démarrer. Redémarrez l'ordinateur, puis réessayez."
    raise DemarrageImpossible(message)


def afficher_erreur(message: str) -> None:
    if sys.platform == "win32":
        import ctypes

        ctypes.windll.user32.MessageBoxW(None, message, "Tiroir", 0x10)
    else:
        print(message, file=sys.stderr)


class Page:
    """Ce que la page peut demander à sa fenêtre."""

    _fenetre = None

    def theme(self, sombre: bool) -> None:
        from .systeme import WINDOWS, assombrir_titre

        if WINDOWS and self._fenetre and self._fenetre.native:
            assombrir_titre(self._fenetre.native.Handle.ToInt64(), bool(sombre))

    def preparer(self, sombre: bool) -> None:
        """Juste avant de paraître. La barre de titre suit Tiroir, même si Windows est réglé autrement."""
        from .systeme import WINDOWS, tenir_dans_l_ecran

        self.theme(sombre)
        if WINDOWS and self._fenetre and self._fenetre.native:
            tenir_dans_l_ecran(self._fenetre.native.Handle.ToInt64())

    def devant(self) -> None:
        """Après un clic sur une alerte de Windows."""
        from .systeme import WINDOWS, passer_devant

        if WINDOWS and self._fenetre and self._fenetre.native:
            passer_devant(self._fenetre.native.Handle.ToInt64())


def fenetre(d: Path, vers: str = "") -> None:
    """`vers` : la page à montrer, quand la fenêtre s'ouvre depuis une alerte."""
    try:
        infos = demarrer_service(d)
    except DemarrageImpossible as e:
        afficher_erreur(str(e))
        return
    adresse = f"http://127.0.0.1:{infos['port']}/?cle={infos['cle']}" + (f"#{vers}" if re.fullmatch(r"/[a-z_/\d]*", vers) else "")
    from .systeme import webview2_present, windows_sombre

    try:
        import webview
    except ImportError:
        webview = None
    if webview is None or not webview2_present():  # vieux Windows 10 : le navigateur habituel fait l'affaire
        import webbrowser

        webbrowser.open(adresse)
        return
    webview.settings["ALLOW_DOWNLOADS"] = True
    if sys.platform == "win32" and not getattr(sys, "frozen", False):  # icône et groupe à part dans la barre des tâches
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Tiroir")
    theme, page = ((appeler(infos, "GET", "/api/etat") or {}).get("reglages") or {}).get("theme"), Page()
    sombre = theme == "sombre" or theme != "clair" and windows_sombre()
    page._fenetre = webview.create_window(
        "Tiroir", adresse, js_api=page, width=1280, height=840, min_size=(940, 620), background_color="#0B0F0E" if sombre else "#EFF2EF")
    page._fenetre.events.before_show += lambda: page.preparer(sombre)
    webview.start(icon=str(Path(__file__).with_name("icone.ico")))
    appeler(infos, "POST", "/api/fenetre-fermee")


def main() -> None:
    role = next((a[7:] for a in sys.argv[1:] if a.startswith("--role=")), "fenetre")
    reste = [a for a in sys.argv[1:] if not a.startswith("--role=")]
    if role == "ouvrier":
        from .ouvrier import main as ouvrier

        ouvrier()
    elif role == "dialogue":
        from .systeme import dialogue

        dialogue(*(reste + ["", ""])[:2])
    elif role == "quitter":
        quitter(dossier_donnees(), "--desinstaller" in reste)
    elif role == "conseil-ia":  # l'installateur demande quel modèle convient, puis transmet le choix
        from .catalogue import ecrire_conseil

        ecrire_conseil(Path(reste[0]), dossier_donnees(), Path(reste[1]))
    elif role == "choisir-ia":
        from .catalogue import choisir

        choisir(reste[0], dossier_donnees(), Path(reste[1]))
        if infos := service_actif(dossier_donnees()):  # après une mise à jour, Tiroir tourne déjà
            appeler(infos, "POST", "/api/ia/telecharger", {"id": reste[0]}, 60)
    elif role == "service":
        service(dossier_donnees())
    else:
        fenetre(dossier_donnees(), next((a[7:] for a in reste if a.startswith("--vers=")), ""))


if __name__ == "__main__":
    main()
