"""Ce qui touche à l'ordinateur : mémoire, processus enfants, dossiers, démarrage."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import psutil

WINDOWS = sys.platform == "win32"
_travail = None  # « job » Windows : si Tiroir s'arrête, ses processus s'arrêtent aussi


def racine() -> Path:
    """Dossier de l'application, empaquetée ou non."""
    return Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent.parent


def _job():
    """Garantit qu'aucun moteur d'IA ne reste en mémoire si l'application est fermée de force."""
    global _travail
    if _travail is None and WINDOWS:
        import ctypes
        from ctypes import wintypes

        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.CreateJobObjectW.restype = wintypes.HANDLE
        k.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
        k.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
        k.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]

        class Base(ctypes.Structure):
            _fields_ = [
                ("a", ctypes.c_int64), ("b", ctypes.c_int64), ("LimitFlags", wintypes.DWORD),
                ("c", ctypes.c_size_t), ("d", ctypes.c_size_t), ("e", wintypes.DWORD),
                ("f", ctypes.c_size_t), ("g", wintypes.DWORD), ("h", wintypes.DWORD),
            ]

        class Etendu(ctypes.Structure):
            _fields_ = [("base", Base), ("io", ctypes.c_uint64 * 6), ("m", ctypes.c_size_t * 4)]

        infos = Etendu()
        infos.base.LimitFlags = 0x2000  # KILL_ON_JOB_CLOSE
        poignee = k.CreateJobObjectW(None, None)
        if poignee and k.SetInformationJobObject(poignee, 9, ctypes.byref(infos), ctypes.sizeof(infos)):
            _travail = (k, poignee)
        else:
            _travail = False
    return _travail


def lancer(commande: list[str], **options) -> subprocess.Popen:
    """Lance un processus enfant discret : sans fenêtre et en priorité basse."""
    if WINDOWS:
        options["creationflags"] = subprocess.CREATE_NO_WINDOW | subprocess.BELOW_NORMAL_PRIORITY_CLASS
    p = subprocess.Popen(commande, **options)
    if _job():
        k, poignee = _travail
        k.AssignProcessToJobObject(poignee, int(p._handle))
    return p


def passer_devant(fenetre: int) -> None:
    """Rouvre la fenêtre si elle est réduite, puis la met devant les autres."""
    import ctypes

    u, f = ctypes.windll.user32, ctypes.c_void_p(fenetre)
    if u.IsIconic(f):
        u.ShowWindow(f, 9)  # SW_RESTORE
    u.SetForegroundWindow(f)


def tenir_dans_l_ecran(fenetre: int) -> None:
    """Centre la fenêtre et la réduit s'il le faut : beaucoup d'écrans de portables sont moins hauts qu'elle, surtout quand Windows agrandit le texte."""
    import ctypes
    from ctypes import wintypes as w

    class Ecran(ctypes.Structure):  # MONITORINFO
        _fields_ = [("taille", w.DWORD), ("entier", w.RECT), ("libre", w.RECT), ("drapeaux", w.DWORD)]

    u, f, r, e = ctypes.WinDLL("user32"), w.HWND(fenetre), w.RECT(), Ecran(taille=ctypes.sizeof(Ecran))
    u.MonitorFromWindow.restype, u.MonitorFromWindow.argtypes = w.HMONITOR, [w.HWND, w.DWORD]
    u.GetMonitorInfoW.argtypes = [w.HMONITOR, ctypes.c_void_p]
    if not u.GetWindowRect(f, ctypes.byref(r)) or not u.GetMonitorInfoW(u.MonitorFromWindow(f, 2), ctypes.byref(e)):
        return
    z = e.libre  # sans la barre des tâches
    large, haut = min(r.right - r.left, z.right - z.left), min(r.bottom - r.top, z.bottom - z.top)
    u.SetWindowPos(f, None, (z.left + z.right - large) // 2, (z.top + z.bottom - haut) // 2, large, haut, 0x14)  # ni ordre ni activation


def commande_python(module: str) -> list[str]:
    """Même programme, autre rôle. Fonctionne aussi une fois l'application empaquetée."""
    if getattr(sys, "frozen", False):
        return [sys.executable, f"--role={module}"]
    return [sys.executable, "-m", "tiroir", f"--role={module}"]


def coeurs_conseilles() -> int:
    """Moitié des cœurs physiques, 4 au plus : le PC reste utilisable pendant le traitement."""
    return max(1, min(4, (psutil.cpu_count(logical=False) or 2) // 2))


def coeurs_ia() -> int:
    """Une réponse est attendue : l'IA prend tous les cœurs physiques sauf un, 6 au plus, en priorité basse."""
    return max(1, min(6, (psutil.cpu_count(logical=False) or 2) - 1))


def memoire() -> dict:
    m = psutil.virtual_memory()
    return {"totale": m.total, "libre": m.available}


def memoire_processus(pid: int | None) -> int:
    """Mémoire d'un processus et de ceux qu'il a lancés."""
    if not pid:
        return 0
    total = 0
    try:
        p = psutil.Process(pid)
        for q in (p, *p.children(recursive=True)):
            try:
                total += q.memory_info().rss
            except psutil.Error:
                pass
    except psutil.Error:
        pass
    return total


def memoire_service() -> int:
    return psutil.Process().memory_info().rss


def inactivite() -> float:
    """Secondes depuis le dernier geste au clavier ou à la souris."""
    if not WINDOWS:
        return 0
    import ctypes

    class Geste(ctypes.Structure):
        _fields_ = [("taille", ctypes.c_uint32), ("quand", ctypes.c_uint32)]

    g = Geste(ctypes.sizeof(Geste))
    if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(g)):
        return 0
    return ((ctypes.windll.kernel32.GetTickCount() - g.quand) & 0xFFFFFFFF) / 1000


def quelqu_un(delai: float = 120) -> bool:
    """Quelqu'un est devant l'ordinateur, sans présentation, jeu ni vidéo en plein écran : une alerte sera vue sans déranger."""
    if not WINDOWS:
        return True
    import ctypes

    etat = ctypes.c_int()
    occupe = ctypes.windll.shell32.SHQueryUserNotificationState(ctypes.byref(etat)) == 0 and etat.value in (1, 2, 3, 4)
    return not occupe and inactivite() < delai


def sur_secteur() -> bool:
    b = psutil.sensors_battery()
    return b is None or bool(b.power_plugged)


def ouvrir(chemin: Path) -> None:
    if WINDOWS:
        os.startfile(chemin)
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(chemin)])


def parametres_notifications() -> None:
    if WINDOWS:
        os.startfile("ms-settings:notifications")


def ouvrir_outlook() -> None:
    """Seulement quand l'utilisateur le demande. Windows sait où Outlook est installé."""
    if WINDOWS:
        os.startfile("outlook.exe")


def montrer(chemin: Path) -> None:
    if WINDOWS:
        subprocess.Popen(f'explorer /select,"{chemin}"')
    else:
        ouvrir(chemin.parent)


def choisir_dossier(titre: str, depart: str) -> str | None:
    """Fenêtre Windows de choix d'un dossier, ouverte dans un processus à part."""
    p = subprocess.run(
        [*commande_python("dialogue"), titre, depart],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=600,
        creationflags=subprocess.CREATE_NO_WINDOW if WINDOWS else 0,
        env={**os.environ, "PYTHONUTF8": "1"},
    )
    return p.stdout.strip() or None


def dialogue(titre: str, depart: str) -> None:
    import tkinter
    from tkinter import filedialog

    racine = tkinter.Tk()
    racine.withdraw()
    racine.attributes("-topmost", True)
    choix = filedialog.askdirectory(parent=racine, title=titre, initialdir=depart or None, mustexist=False)
    sys.stdout.reconfigure(encoding="utf-8")
    print(os.path.normpath(choix) if choix else "")


CLE_DEMARRAGE = r"Software\Microsoft\Windows\CurrentVersion\Run"
NOM_DEMARRAGE = Path(os.environ.get("TIROIR_DONNEES") or "Tiroir").name  # une copie d'essai a le sien


def demarrage_auto(actif: bool | None = None) -> bool:
    """Lit ou change le lancement de Tiroir à l'ouverture de la session (utilisateur seul)."""
    if f := os.environ.get("TIROIR_DEMARRAGE"):  # pour les essais : ce fichier tient lieu de registre
        if actif is not None:
            Path(f).write_text(str(actif), "utf-8")
        return Path(f).exists() and Path(f).read_text("utf-8") == "True"
    if not WINDOWS:
        return False
    import winreg

    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, CLE_DEMARRAGE) as k:
        if actif is True:
            winreg.SetValueEx(k, NOM_DEMARRAGE, 0, winreg.REG_SZ, commande_service())
        elif actif is False:
            try:
                winreg.DeleteValue(k, NOM_DEMARRAGE)
            except FileNotFoundError:
                pass
        try:
            winreg.QueryValueEx(k, NOM_DEMARRAGE)
            return True
        except FileNotFoundError:
            return False


def oublier_demarrage() -> None:
    """Désinstallation : retire le lancement automatique, seulement s'il concerne ce programme."""
    if not WINDOWS:
        return
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, CLE_DEMARRAGE, 0, winreg.KEY_READ | winreg.KEY_WRITE) as k:
            if os.path.normcase(winreg.QueryValueEx(k, NOM_DEMARRAGE)[0]) == os.path.normcase(commande_service()):
                winreg.DeleteValue(k, NOM_DEMARRAGE)
    except FileNotFoundError:
        pass


def windows_sombre() -> bool:
    if not WINDOWS:
        return False
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
            return winreg.QueryValueEx(k, "AppsUseLightTheme")[0] == 0
    except OSError:
        return False


def assombrir_titre(fenetre: int, sombre: bool) -> None:
    """Barre de titre claire ou sombre. Sans effet sur les Windows qui ne le permettent pas."""
    import ctypes

    ctypes.windll.dwmapi.DwmSetWindowAttribute(ctypes.c_void_p(fenetre), 20, ctypes.byref(ctypes.c_int(sombre)), 4)


def webview2_present() -> bool:
    """Le composant d'affichage de Microsoft. Livré avec Windows 11, parfois absent de Windows 10."""
    if not WINDOWS:
        return True
    import winreg

    client = r"Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
    for ruche, base in ((winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node"), (winreg.HKEY_LOCAL_MACHINE, "SOFTWARE"), (winreg.HKEY_CURRENT_USER, "Software")):
        try:
            with winreg.OpenKey(ruche, rf"{base}\{client}") as k:
                if winreg.QueryValueEx(k, "pv")[0] not in ("", "0.0.0.0"):
                    return True
        except OSError:
            continue
    return False


def commande_service() -> str:
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" --role=service'
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    return f'"{pythonw}" "{racine() / "lancer.py"}" --role=service'
