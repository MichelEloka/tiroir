"""Déroule l'installateur comme un utilisateur jusqu'à la page « IA locale », sans souris ni clavier."""

import ctypes
import os
import subprocess
import time
from ctypes import wintypes as w

P = ctypes.c_void_p
u, g = (ctypes.WinDLL("user32"), ctypes.WinDLL("gdi32")) if os.name == "nt" else (None, None)
SUIVANT, WM_GETTEXT, WM_COMMAND, BM_GETCHECK, BM_CLICK = 1, 0x0D, 0x111, 0xF0, 0xF5
if u:
    for f in (u.GetWindowDC, u.GetDlgItem, g.CreateCompatibleDC, g.CreateCompatibleBitmap):
        f.restype = P


def _texte(h) -> str:
    b = ctypes.create_unicode_buffer(400)
    u.SendMessageW(P(h), WM_GETTEXT, 400, b)
    return b.value


def _classe(h) -> str:
    b = ctypes.create_unicode_buffer(60)
    u.GetClassNameW(P(h), b, 60)
    return b.value


def _visibles(enumerer) -> list[int]:
    res = []

    @ctypes.WINFUNCTYPE(w.BOOL, P, w.LPARAM)
    def voir(h, _):
        if u.IsWindowVisible(P(h)):
            res.append(h)
        return True

    enumerer(voir)
    return res


def _enfants(h) -> list[int]:
    return _visibles(lambda f: u.EnumChildWindows(P(h), f, 0))


def _fenetre(pid: int) -> int | None:
    def a_lui(h):
        n = w.DWORD()
        u.GetWindowThreadProcessId(P(h), ctypes.byref(n))
        # NSIS montre d'abord une petite fenêtre de vérification, sans bouton
        return n.value == pid and _classe(h) == "#32770" and u.GetDlgItem(P(h), SUIVANT)

    return next((h for h in _visibles(lambda f: u.EnumWindows(f, 0)) if a_lui(h)), None)


def _photo(h, fichier) -> None:
    from PIL import Image

    r = w.RECT()
    u.GetWindowRect(P(h), ctypes.byref(r))
    large, haut = r.right - r.left, r.bottom - r.top
    dc = P(u.GetWindowDC(P(h)))
    m, bm = P(g.CreateCompatibleDC(dc)), P(g.CreateCompatibleBitmap(dc, large, haut))
    g.SelectObject(m, bm)
    u.PrintWindow(P(h), m, 2)

    class Entete(ctypes.Structure):
        _fields_ = [("s", w.DWORD), ("w", w.LONG), ("h", w.LONG), ("p", w.WORD), ("b", w.WORD), ("c", w.DWORD), ("r", w.DWORD * 6)]

    octets = ctypes.create_string_buffer(large * haut * 4)
    g.GetDIBits(m, bm, 0, haut, octets, ctypes.byref(Entete(40, large, -haut, 1, 32, 0)), 0)
    Image.frombuffer("RGB", (large, haut), octets, "raw", "BGRX", 0, 1).save(fichier)


def _attendre(condition, delai: float, quoi: str):
    fin = time.time() + delai
    while not (res := condition()):
        assert time.time() < fin, quoi
        time.sleep(0.1)
    return res


def refuser_message(pid: int, texte: str, photo=None) -> None:
    """Attend un message de l'installateur, puis répond « Annuler »."""
    def message():
        for h in _visibles(lambda f: u.EnumWindows(f, 0)):
            n = w.DWORD()
            u.GetWindowThreadProcessId(P(h), ctypes.byref(n))
            if n.value == pid and any(texte in _texte(x) for x in _enfants(h)):
                return h

    h = _attendre(message, 90, f"le message « {texte} » n'est jamais apparu")
    if photo:
        _photo(h, photo)
    u.PostMessageW(P(h), WM_COMMAND, 2, 0)


def fermer_dialogue(pid: int, titre: str) -> None:
    """Attend une boîte de dialogue de Windows, puis la ferme sans rien choisir."""
    h = _attendre(lambda: (h := _fenetre(pid)) and _texte(h) == titre and h, 20, f"la fenêtre « {titre} » ne s'ouvre pas")
    u.PostMessageW(P(h), 0x10, 0, 0)


def photo_fenetre(pid: int, fichier) -> bool:
    if h := _fenetre(pid):
        _photo(h, fichier)
    return bool(h)


def derouler(exe, dossier, env: dict, choix: int | None = None, valider: bool = False, photo=None) -> tuple[list[dict], str]:
    """Renvoie les lignes de la page (texte, cochée, grisée) et l'avertissement affiché. `choix` : numéro de la ligne à cocher."""
    u.SetProcessDpiAwarenessContext(P(-4))
    p = subprocess.Popen([str(exe), f"/D={dossier}"], env=env)
    try:
        h = _attendre(lambda: _fenetre(p.pid), 25, "l'installateur ne s'ouvre pas")
        fait = [""]

        def arrive():
            vus = " ".join(map(_texte, _enfants(h)))
            if "IA locale (facultative)" in vus:
                return True
            bouton = u.GetDlgItem(P(h), SUIVANT)
            if u.IsWindowEnabled(P(bouton)) and vus != fait[0]:
                fait[0] = vus
                u.PostMessageW(P(h), WM_COMMAND, SUIVANT, P(bouton))
            return False

        _attendre(arrive, 90, "la page « IA locale » n'est jamais apparue")
        time.sleep(0.4)
        lignes = [x for x in _enfants(h) if _classe(x) == "Button" and u.GetWindowLongW(P(x), -16) & 0xF in (4, 9)]  # boutons ronds
        if choix is not None:
            u.SendMessageW(P(lignes[choix]), BM_CLICK, 0, 0)
            time.sleep(0.3)
        res = [{"texte": _texte(x), "cochee": bool(u.SendMessageW(P(x), BM_GETCHECK, 0, 0)), "grisee": not u.IsWindowEnabled(P(x))} for x in lignes]
        message = _texte([x for x in _enfants(h) if _classe(x) == "Static"][-1])
        if photo:
            _photo(h, photo)
        if valider:
            u.PostMessageW(P(h), WM_COMMAND, SUIVANT, P(u.GetDlgItem(P(h), SUIVANT)))
            _attendre(lambda: any("Tiroir est prêt" in _texte(x) for x in _enfants(h)), 60, "l'installation ne se termine pas")
        return res, message
    finally:
        p.kill()
        p.wait()
