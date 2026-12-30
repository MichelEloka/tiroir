"""La fenêtre de Tiroir tient dans l'écran, même petit. La fenêtre d'essai reste cachée."""

import ctypes
import os
from ctypes import wintypes as w

import pytest

from tiroir.systeme import tenir_dans_l_ecran

pytestmark = pytest.mark.skipif(os.name != "nt", reason="Windows seulement")


@pytest.mark.parametrize("large, haut", [(9000, 7000), (500, 7000), (500, 300)])
def test_la_fenetre_tient_dans_l_ecran(large, haut):
    u, z, r = ctypes.WinDLL("user32"), w.RECT(), w.RECT()
    u.CreateWindowExW.restype, u.CreateWindowExW.argtypes = w.HWND, [w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD, *[ctypes.c_int] * 4, w.HWND, w.HMENU, w.HINSTANCE, w.LPVOID]
    u.SystemParametersInfoW(0x30, 0, ctypes.byref(z), 0)  # l'écran, sans la barre des tâches
    h = u.CreateWindowExW(0, "STATIC", "essai", 0x80000000, 200, 100, large, haut, None, None, None, None)
    assert h
    try:
        tenir_dans_l_ecran(h)
        assert u.GetWindowRect(w.HWND(h), ctypes.byref(r))
        assert (r.right - r.left, r.bottom - r.top) == (min(large, z.right - z.left), min(haut, z.bottom - z.top))
        assert z.left <= r.left and z.top <= r.top and r.right <= z.right and r.bottom <= z.bottom
        assert abs((r.left - z.left) - (z.right - r.right)) <= 1 and abs((r.top - z.top) - (z.bottom - r.bottom)) <= 1, "centrée"
        assert not u.IsWindowVisible(w.HWND(h)), "elle ne doit pas s'afficher d'elle-même"
    finally:
        u.DestroyWindow(w.HWND(h))
