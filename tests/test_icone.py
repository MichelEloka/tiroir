"""La vraie icône près de l'heure, son menu et une vraie alerte. Tout cela apparaît à l'écran : réservé aux ordinateurs d'essai."""

import ctypes
import os
import time
from ctypes import wintypes
from pathlib import Path

import pytest

from tiroir import notification

pytestmark = pytest.mark.skipif(not os.environ.get("TIROIR_INSTALLEUR"), reason="TIROIR_INSTALLEUR n'est pas défini")


def attendre(f, delai=10):
    fin = time.time() + delai
    while not (v := f()) and time.time() < fin:
        time.sleep(0.1)
    return v


class Repere(ctypes.Structure):  # NOTIFYICONIDENTIFIER
    _fields_ = [("taille", wintypes.DWORD), ("fenetre", wintypes.HWND), ("ident", wintypes.UINT), ("guid", ctypes.c_byte * 16)]


def deranger(u) -> bool:
    """Coupe « Ne pas déranger » par le centre de notifications (Windows + N). Seulement sur la machine jetable de GitHub, en anglais."""
    import comtypes.client

    def touches(*codes):
        for c, etat in [*((c, 0) for c in codes), *((c, 2) for c in reversed(codes))]:
            u.keybd_event(c, 0, etat, 0)

    comtypes.client.GetModule("UIAutomationCore.dll")
    from comtypes.gen import UIAutomationClient as A

    ecran = comtypes.client.CreateObject(A.CUIAutomation, interface=A.IUIAutomation)
    touches(0x5B, 0x4E)
    bouton = attendre(lambda: ecran.GetRootElement().FindFirst(A.TreeScope_Descendants, ecran.CreatePropertyCondition(30005, "Do Not Disturb")), 8)
    if bouton and (motif := bouton.GetCurrentPattern(10015)):
        bascule = motif.QueryInterface(A.IUIAutomationTogglePattern)
        if bascule.CurrentToggleState:
            bascule.Toggle()
    time.sleep(1)
    touches(0x1B)
    time.sleep(1)
    return bool(bouton)


def test_icone_menu_et_alerte(monkeypatch):
    monkeypatch.setattr(notification, "ESSAIS", None)
    faits = []
    lignes = [("Ouvrir Tiroir", lambda: faits.append("ouvrir")), None, ("Une information", None), ("Arrêter Tiroir", lambda: faits.append("arrêter"))]
    x = notification.Notifieur(lambda: faits.append("clic"), lambda: lignes)
    x.etat("Tiroir surveille vos documents\nOutlook est connecté", True)
    x.demarrer()
    assert attendre(lambda: x.fenetre)
    u, s, z = ctypes.WinDLL("user32"), ctypes.WinDLL("shell32"), wintypes.RECT()
    u.FindWindowW.restype, u.PostMessageW.argtypes = wintypes.HWND, [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    posee = lambda: s.Shell_NotifyIconGetRect(ctypes.byref(Repere(taille=ctypes.sizeof(Repere), fenetre=x.ident, ident=1)), ctypes.byref(z)) == 0
    dire = lambda message, w, l: u.PostMessageW(x.ident, message, w, l)
    try:
        assert attendre(posee)
        # clic gauche sur l'icône, puis dernière ligne du menu au clavier
        dire(notification.RAPPEL, 0, notification.CHOISIE | 1 << 16)
        assert attendre(lambda: faits == ["clic"])
        dire(notification.RAPPEL, 300 | 300 << 16, notification.MENU | 1 << 16)
        assert attendre(lambda: u.FindWindowW("#32768", None))
        for touche in (0x26, 0x0D):  # flèche vers le haut, Entrée
            time.sleep(0.3)
            dire(0x100, touche, 0)
        assert attendre(lambda: faits == ["clic", "arrêter"])

        # une alerte : Windows décide de la montrer ou non, Tiroir doit seulement savoir ce qu'il en est
        print("« Ne pas déranger » coupé :", os.environ.get("GITHUB_ACTIONS") == "true" and deranger(u))
        vue = x.essayer("Nouvelle facture : Papeterie Fictive", "1 487,38 € à payer avant le 20 janvier 2027.\nRangée dans Factures › 2026.", lambda: faits.append("alerte"))
        print("alerte montrée par Windows :", vue, "; notifications permises :", notification.permises())
        if images := os.environ.get("TIROIR_IMAGES"):
            from PIL import ImageGrab

            time.sleep(1)
            ImageGrab.grab().save(Path(images) / "maj-alerte.png")
        if vue:
            dire(notification.RAPPEL, 0, notification.CLIQUEE | 1 << 16)
            assert attendre(lambda: faits[-1] == "alerte")
    finally:
        x.arreter()
    assert not posee() and not x.fil.is_alive()
