"""L'icône de Tiroir près de l'heure et ses notifications, avec le seul nécessaire de Windows : rien à installer, rien dans le registre.

Elle montre que Tiroir veille quand sa fenêtre est fermée, dit s'il manque quelque chose, et permet de l'arrêter.
Son fil d'exécution dort tant que Windows n'a rien à lui dire : au repos, il n'occupe pas le processeur.
"""

from __future__ import annotations

import ctypes
import json
import os
import threading
import time
from collections import deque
from collections.abc import Callable
from ctypes import wintypes
from pathlib import Path

from .systeme import WINDOWS

RAPPEL, REVEIL, FERMER = 0x8001, 0x8002, 0x8003  # messages : Windows à propos de l'icône, du nouveau à montrer, fin
AFFICHEE, CACHEE, EXPIREE, CLIQUEE, CHOISIE, CHOISIE_CLAVIER, MENU = 0x402, 0x403, 0x404, 0x405, 0x400, 0x401, 0x7B
BULLE, TITRE, TEXTE = 127, 63, 255  # longueurs admises par Windows
AUSSITOT = 1.0  # retirée en moins d'une seconde : Windows l'a acceptée sans l'afficher (notifications coupées, « Ne pas déranger »)
ESSAIS = os.environ.get("TIROIR_NOTIFICATIONS")  # pour les essais : les alertes sont écrites dans ce fichier au lieu d'être affichées


def abreger(t: str, n: int) -> str:
    """Windows compte en unités UTF-16 et refuse ce qui dépasse."""
    b = t.encode("utf-16-le")
    return t if len(b) <= 2 * n else b[: 2 * (n - 1)].decode("utf-16-le", "ignore").rstrip() + "…"


def permises() -> bool:
    """Faux si l'utilisateur a coupé toutes les notifications dans les paramètres de Windows."""
    if not WINDOWS or ESSAIS:
        return True
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\PushNotifications") as k:
            return winreg.QueryValueEx(k, "ToastEnabled")[0] != 0
    except OSError:  # jamais réglé
        return True


if WINDOWS:
    LRESULT = ctypes.c_ssize_t
    PROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)

    class Classe(ctypes.Structure):
        _fields_ = [("style", wintypes.UINT), ("proc", PROC), ("a", ctypes.c_int), ("b", ctypes.c_int), ("instance", wintypes.HINSTANCE), ("icone", wintypes.HICON),
                    ("curseur", wintypes.HANDLE), ("fond", wintypes.HBRUSH), ("menu", wintypes.LPCWSTR), ("nom", wintypes.LPCWSTR)]

    class Icone(ctypes.Structure):  # NOTIFYICONDATAW
        _fields_ = [("taille", wintypes.DWORD), ("fenetre", wintypes.HWND), ("ident", wintypes.UINT), ("drapeaux", wintypes.UINT), ("message", wintypes.UINT), ("icone", wintypes.HICON),
                    ("bulle", wintypes.WCHAR * 128), ("etat", wintypes.DWORD), ("masque", wintypes.DWORD), ("texte", wintypes.WCHAR * 256), ("version", wintypes.UINT),
                    ("titre", wintypes.WCHAR * 64), ("genre", wintypes.DWORD), ("guid", ctypes.c_byte * 16), ("grande", wintypes.HICON)]

    def _bibliotheques():
        """À part : les types déclarés ici ne changent rien aux autres usages de ces bibliothèques."""
        u, s = ctypes.WinDLL("user32", use_last_error=True), ctypes.WinDLL("shell32", use_last_error=True)
        u.CreateWindowExW.restype = wintypes.HWND
        u.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD, *[ctypes.c_int] * 4, wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, ctypes.c_void_p]
        u.DefWindowProcW.restype, u.DefWindowProcW.argtypes = LRESULT, [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        u.LoadImageW.restype, u.LoadImageW.argtypes = wintypes.HANDLE, [wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT, ctypes.c_int, ctypes.c_int, wintypes.UINT]
        u.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        u.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
        u.CreatePopupMenu.restype, u.DestroyMenu.argtypes = wintypes.HMENU, [wintypes.HMENU]
        u.AppendMenuW.argtypes = [wintypes.HMENU, wintypes.UINT, ctypes.c_size_t, wintypes.LPCWSTR]
        u.SetMenuDefaultItem.argtypes = [wintypes.HMENU, wintypes.UINT, wintypes.UINT]
        u.TrackPopupMenu.argtypes = [wintypes.HMENU, wintypes.UINT, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.HWND, ctypes.c_void_p]
        u.DestroyWindow.argtypes = u.SetForegroundWindow.argtypes = [wintypes.HWND]
        u.DestroyIcon.argtypes = [wintypes.HICON]
        s.Shell_NotifyIconW.argtypes = [wintypes.DWORD, ctypes.POINTER(Icone)]
        return u, s


Ligne = tuple[str, Callable[[], object] | None] | None  # du menu : texte et action ; sans action, elle informe ; None : un trait


class Notifieur:
    def __init__(self, ouvrir: Callable[[], None], menu: Callable[[], list[Ligne]]):
        self.ouvrir, self.menu = ouvrir, menu
        self.clic = ouvrir
        self.verrou, self.une_seule = threading.Lock(), threading.Lock()
        self.attente: deque = deque()
        self.vue = ("Tiroir", False)  # texte au survol, et point « il y a quelque chose à voir »
        self.fil: threading.Thread | None = None
        self.fenetre = None
        self.affichee, self.partie = threading.Event(), threading.Event()

    def demarrer(self) -> None:
        if WINDOWS and not ESSAIS and not self.fil:
            self.fil = threading.Thread(target=self._vivre, name="icone", daemon=True)
            self.fil.start()

    def etat(self, bulle: str, point: bool) -> None:
        if (vue := (abreger(bulle, BULLE), point)) != self.vue:
            self.vue = vue
            self._reveiller()

    def montrer(self, titre: str, texte: str, clic: Callable[[], None]) -> None:
        if ESSAIS:
            with open(ESSAIS, "a", encoding="utf-8") as f:
                f.write(json.dumps([titre, texte], ensure_ascii=False) + "\n")
            self.affichee.set()
            return
        self.attente.append((abreger(titre, TITRE), abreger(texte, TEXTE), clic))
        self.demarrer()
        self._reveiller()

    def essayer(self, titre: str, texte: str, clic: Callable[[], None], delai: float = 6) -> bool:
        """Vrai si l'alerte est restée à l'écran. Notifications coupées ou « Ne pas déranger » : faux."""
        with self.une_seule:
            self.affichee.clear()
            self.partie.clear()
            self.montrer(titre, texte, clic)
            return self.affichee.wait(delai) and (bool(ESSAIS) or not self.partie.wait(AUSSITOT))

    def _reveiller(self, message: int = REVEIL) -> None:
        with self.verrou:
            if self.fenetre:
                self.u.PostMessageW(self.fenetre, message, 0, 0)

    def arreter(self) -> None:
        self._reveiller(FERMER)
        if (f := self.fil) and f is not threading.current_thread():
            f.join(2)

    # ---- dans son propre fil : une fenêtre invisible reçoit les messages de l'icône

    def _vivre(self) -> None:
        self._ouvrir()
        m = wintypes.MSG()
        while self.u.GetMessageW(ctypes.byref(m), None, 0, 0) > 0:
            self.u.DispatchMessageW(ctypes.byref(m))

    def _ouvrir(self) -> None:
        self.u, self.s = _bibliotheques()
        try:
            self.u.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))  # le menu et l'icône restent nets et à leur place sur un écran agrandi
        except AttributeError:  # Windows 10 d'avant 2016
            pass
        self.proc = PROC(self._recevoir)  # gardé : Windows l'appelle tant que la fenêtre existe
        classe = Classe(proc=self.proc, nom=f"Tiroir-{id(self)}-{time.monotonic_ns()}")
        self.u.RegisterClassW(ctypes.byref(classe))
        self.relance = self.u.RegisterWindowMessageW("TaskbarCreated")  # l'Explorateur démarre, ou redémarre
        self.ident = self.u.CreateWindowExW(0, classe.nom, "Tiroir", 0, 0, 0, 0, 0, None, None, None, None)
        petite, moyenne = self.u.GetSystemMetrics(49), self.u.GetSystemMetrics(11)
        self.icones = [self.u.LoadImageW(None, str(Path(__file__).with_name(f)), 1, n, n, 0x10) for f, n in (("icone.ico", petite), ("icone-point.ico", petite), ("icone.ico", moyenne))]
        self.posee, self.montree = False, None
        with self.verrou:
            self.fenetre = self.ident
        self.u.PostMessageW(self.ident, REVEIL, 0, 0)

    def _dire(self, ordre: int, **v) -> bool:
        return bool(self.s.Shell_NotifyIconW(ordre, ctypes.byref(Icone(taille=ctypes.sizeof(Icone), fenetre=self.ident, ident=1, **v))))

    def _dessiner(self) -> None:
        bulle, point = self.montree = self.vue
        vue = dict(drapeaux=0x87, message=RAPPEL, icone=self.icones[point], bulle=bulle)
        if not self.posee or not self._dire(1, **vue):
            self.posee = self._dire(0, **vue)  # refusée tant que la barre des tâches n'existe pas : « TaskbarCreated » la reposera
            self._dire(4, version=4)

    def _recevoir(self, f, message, w, l):
        if message == REVEIL:
            if not self.posee or self.montree != self.vue:
                self._dessiner()
            if self.attente:
                titre, texte, self.clic = self.attente.popleft()
                self._dire(1, drapeaux=0x10, titre=titre, texte=texte, genre=0x24, grande=self.icones[2])
        elif message == RAPPEL:
            quoi = l & 0xFFFF
            if quoi == AFFICHEE:
                self.affichee.set()
            elif quoi in (CACHEE, EXPIREE):
                self.partie.set()
            elif quoi in (CLIQUEE, CHOISIE, CHOISIE_CLAVIER):
                self.u.AllowSetForegroundWindow(-1)  # la fenêtre de Tiroir, un autre programme, a le droit de passer devant
                self._faire(self.clic if quoi == CLIQUEE else self.ouvrir)
            elif quoi == MENU:
                self._derouler(ctypes.c_short(w & 0xFFFF).value, ctypes.c_short(w >> 16 & 0xFFFF).value)
        elif message == FERMER:
            self._dire(2)
            with self.verrou:
                self.fenetre = None
            self.u.DestroyWindow(self.ident)
            for i in self.icones:
                self.u.DestroyIcon(i)
            self.u.PostQuitMessage(0)
        elif message == self.relance:
            self.posee = False
            self._dessiner()
        else:
            return self.u.DefWindowProcW(f, message, w, l)
        return 0

    @staticmethod
    def _faire(action: Callable[[], object]) -> None:
        threading.Thread(target=action, daemon=True).start()

    def _derouler(self, x: int, y: int) -> None:
        m, lignes = self.u.CreatePopupMenu(), self.menu()
        for n, ligne in enumerate(lignes, 1):
            self.u.AppendMenuW(m, 0x800 if ligne is None else 0 if ligne[1] else 3, n, ligne and ligne[0].replace("&", "&&"))
        self.u.SetMenuDefaultItem(m, 1, 0)
        self.u.SetForegroundWindow(self.ident)  # sinon le menu reste ouvert quand on clique ailleurs
        n = self.u.TrackPopupMenu(m, 0x102, x, y, 0, self.ident, None)
        self.u.PostMessageW(self.ident, 0, 0, 0)
        self.u.DestroyMenu(m)
        if n and lignes[n - 1][1]:
            self.u.AllowSetForegroundWindow(-1)
            self._faire(lignes[n - 1][1])
