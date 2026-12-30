"""Lecture de la messagerie déjà installée sur cet ordinateur : Outlook classique ou Thunderbird.

Tiroir ne se connecte à aucun serveur et ne demande aucun mot de passe : il lit ce que le logiciel de messagerie a déjà reçu.
Il ne modifie rien : aucun e-mail n'est marqué comme lu, déplacé ni supprimé. Seuls les e-mails choisis sont copiés.
Les e-mails placés dans un dossier de messagerie nommé « Tiroir » sont toujours pris.
"""

from __future__ import annotations

import configparser
import email
import email.policy
import os
import re
import sys
import threading
import time
import types
from collections.abc import Callable, Iterator
from datetime import datetime, timedelta
from email.utils import parseaddr
from functools import lru_cache
from math import factorial, log10
from pathlib import Path
from re import _parser as sre

from .base import maintenant
from .regles import cle, sans_accent

DOSSIER = "tiroir"
DEPART = 64 * 1024 * 1024  # première lecture d'une boîte Thunderbird : ses 64 derniers Mo suffisent pour quelques semaines
MESSAGE = 60 * 1024 * 1024
MAXI = 3000  # e-mails regardés par dossier et par passage
CLIENTS = {"outlook": "Outlook (classique)", "thunderbird": "Thunderbird"}
COURTS = {"outlook": "Outlook", "thunderbird": "Thunderbird", "outlook-nouveau": "Nouvel Outlook"}


class Fermee(Exception):
    """La messagerie n'est pas ouverte : ce n'est pas une erreur, on repassera."""


# --------------------------------------------------------------------------- choix des e-mails


SURVEILLER = {"expediteurs": ("expediteur",), "titres": ("titre",), "deux": ("expediteur", "titre")}


def verifier_filtres(filtres: object, surveiller: object = "deux") -> list[dict]:
    """`surveiller` : les adresses, les titres ou les deux. `motif` : la ligne est une expression régulière (« regex »)."""
    if surveiller not in SURVEILLER:
        raise ValueError("Choisissez les adresses, les titres ou les deux.")
    if not isinstance(filtres, list) or len(filtres) > 50:
        raise ValueError("Cinquante lignes au plus.")
    res = [{**{c: " ".join(str(f.get(c) or "").split())[:200] if c in SURVEILLER[surveiller] else "" for c in ("expediteur", "titre")}, "motif": f.get("motif") is True} for f in filtres if isinstance(f, dict)]
    res = [f for f in res if f["expediteur"] or f["titre"]]
    for f in res:
        if f["motif"]:
            compiler(f["expediteur"]), compiler(f["titre"])
    return res


LETTRES = 150  # d'un titre ou d'une adresse, comparées à un motif
ESSAIS = 2e8  # au pire, quelques secondes de recherche


def _choix(motif) -> tuple[int, float]:
    """Nombre de répétitions longues (« .* »), et autres façons de lire un texte avec ce motif (puissance de dix)."""
    longues, autres = 0, 0.0
    for op, v in motif:
        n, a = 0, 0.0
        if op in (sre.MAX_REPEAT, sre.MIN_REPEAT, sre.POSSESSIVE_REPEAT):
            fois, (n, a) = min(v[1], LETTRES), _choix(v[2])
            if fois > 1:  # une répétition dans une autre : « (a+)+ » se lit de mille façons
                n, a = 0, (n * log10(LETTRES) + a) * fois
            if fois - v[0] > 20:
                n += 1
            else:
                a += log10(max(1, fois - v[0] + 1))
        elif op is sre.BRANCH:
            n, a = max(map(_choix, v[1]))
            a += log10(len(v[1]))
        else:
            for x in v if isinstance(v, tuple) else (v,):
                if isinstance(x, sre.SubPattern):
                    n, a = (y + z for y, z in zip((n, a), _choix(x)))
        longues, autres = longues + n, autres + a
    return longues, autres


def _trop_long(motif) -> bool:
    """La recherche repart de chaque lettre du texte : c'est une répétition longue de plus."""
    longues, autres = _choix(motif)
    return (longues + 1) * log10(LETTRES) - log10(factorial(longues + 1)) + autres > log10(ESSAIS)


@lru_cache(200)
def compiler(motif: str) -> tuple[re.Pattern, re.Pattern]:
    """Le motif tel quel, et sans ses accents : « releve » trouve aussi « Relevé »."""
    try:
        trouve = re.compile(motif, re.IGNORECASE), re.compile(sans_accent(motif), re.IGNORECASE)
        complique = _trop_long(sre.parse(motif))
    except (re.error, OverflowError, RecursionError):
        raise ValueError(f"Tiroir ne comprend pas le motif « {motif} ». Vérifiez que chaque parenthèse et chaque crochet est refermé.") from None
    if complique:
        raise ValueError(f"Le motif « {motif} » est trop compliqué. Gardez trois répétitions (+ ou *) au plus, et aucune à l'intérieur d'une autre.")
    return trouve


def _motif(motif: str, *textes: str) -> bool:
    exact, simple = compiler(motif)
    return any(exact.search(x[:LETTRES]) or simple.search(sans_accent(x[:LETTRES])) for x in textes)


def _expediteur(attendu: str, nom: str, adresse: str) -> bool:
    """Une adresse, un domaine (« @fournisseur.fr ») ou un bout du nom affiché. Plusieurs sont séparés par des virgules."""
    a = adresse.lower()
    for m in attendu.lower().split(","):
        m = m.strip()
        if m and (a == m or a.endswith(m if m.startswith("@") else f"@{m}") or ("@" not in m and cle(m) and cle(m) in cle(nom))):
            return True
    return False


def _titre(attendu: str, objet: str) -> bool:
    o = sans_accent(objet).lower()
    return any(m.strip() and m.strip() in o for m in sans_accent(attendu).lower().split(","))


def convient(f: dict, nom: str, adresse: str, objet: str) -> bool:
    """Une ligne : ce qui est vide ne compte pas, le reste doit correspondre."""
    if f.get("motif"):
        return (not f["expediteur"] or _motif(f["expediteur"], adresse, nom)) and (not f["titre"] or _motif(f["titre"], objet))
    return (not f["expediteur"] or _expediteur(f["expediteur"], nom, adresse)) and (not f["titre"] or _titre(f["titre"], objet))


def retenu(c: dict, nom: str, adresse: str, objet: str, pieces: bool) -> bool:
    if c["tous"]:
        return pieces
    return any(convient(f, nom, adresse, objet) for f in c["filtres"])


# --------------------------------------------------------------------------- Outlook classique


def lire(o, nom: str, *args):
    """Propriété ou méthode d'un objet Outlook, comme dans une macro."""
    v = o.Invoke(o.GetIDsOfNames(nom)[0], *args, _invkind=3)
    if isinstance(v, str):  # un émoji arrive en deux moitiés
        return v.encode("utf-16", "surrogatepass").decode("utf-16", "replace")
    return getattr(v, "_comobj", v)


def _essayer(defaut, f: Callable, *args):
    """Un dossier partagé hors ligne ou un e-mail chiffré ne doit pas arrêter le passage."""
    try:
        return f(*args)
    except Exception:
        return defaut


def outlook_ouvert() -> bool:
    if sys.platform != "win32":
        return False
    import ctypes

    return bool(ctypes.windll.user32.FindWindowW("rctrl_renwnd32", None))


def ouvrir_outlook():
    """L'Outlook déjà ouvert. Tiroir ne le lance jamais lui-même."""
    if not outlook_ouvert():
        raise Fermee
    for nom in ("comtypes.gen", "comtypes.client._code_cache"):  # sans eux, comtypes crée un dossier de cache qui ne servirait à rien
        if nom not in sys.modules:
            m = types.ModuleType(nom)
            m.__path__, m._find_gen_dir = [], lambda: None
            sys.modules[nom] = m
    import comtypes
    from comtypes.automation import IDispatch

    comtypes.CoInitialize()
    return comtypes.CoCreateInstance(comtypes.GUID.from_progid("Outlook.Application"), interface=IDispatch, clsctx=comtypes.CLSCTX_LOCAL_SERVER)


def _dossiers_outlook(app) -> Iterator[tuple[object, bool]]:
    """Boîte de réception de chaque compte et ses sous-dossiers, puis les dossiers « Tiroir »."""
    boites = lire(lire(app, "GetNamespace", "MAPI"), "Stores")

    def suivre(d, niveau: int, choisi: bool) -> Iterator[tuple[object, bool]]:
        choisi = choisi or cle(_essayer("", lire, d, "Name")) == DOSSIER
        yield d, choisi
        enfants = _essayer(None, lire, d, "Folders")
        for i in range(1, (_essayer(0, lire, enfants, "Count") if enfants and niveau < 4 else 0) + 1):
            if e := _essayer(None, lire, enfants, "Item", i):
                yield from suivre(e, niveau + 1, choisi)

    for n in range(1, lire(boites, "Count") + 1):
        boite = _essayer(None, lire, boites, "Item", n)
        reception = boite and _essayer(None, lire, boite, "GetDefaultFolder", 6)
        if reception:
            yield from suivre(reception, 0, False)
        racine = boite and _essayer(None, lire, boite, "GetRootFolder")
        voisins = racine and _essayer(None, lire, racine, "Folders")
        for i in range(1, (_essayer(0, lire, voisins, "Count") if voisins else 0) + 1):
            d = _essayer(None, lire, voisins, "Item", i)
            if d and cle(_essayer("", lire, d, "Name")) == DOSSIER:
                yield from suivre(d, 0, True)


MAPI = "http://schemas.microsoft.com/mapi/proptag/0x"


def _propriete(element, numero: str) -> str:
    acces = _essayer(None, lire, element, "PropertyAccessor")
    return _essayer("", lire, acces, "GetProperty", MAPI + numero) or "" if acces else ""


def relever_outlook(app, c: dict, depuis: datetime, connu: Callable[[str], bool], dossier: Path, comptes: dict[str, int]) -> Iterator[tuple[Path | None, str]]:
    """Copie chaque e-mail retenu dans `dossier`, ou donne son titre s'il refuse la copie. `comptes` retient la taille des dossiers, pour ne pas les relire sans raison."""
    n = 0
    for d, choisi in _dossiers_outlook(app):
        ident, elements = str(_essayer("", lire, d, "EntryID")), _essayer(None, lire, d, "Items")
        total = _essayer(0, lire, elements, "Count") if elements else 0
        if not total or (ident and comptes.get(ident) == total) or not (choisi or c["tous"] or c["filtres"]):
            continue
        _essayer(None, lire, elements, "Sort", "[ReceivedTime]", True)
        for i in range(1, min(total, MAXI) + 1):
            m = _essayer(None, lire, elements, "Item", i)
            if not m or _essayer(0, lire, m, "Class") != 43:  # 43 : un e-mail, et non une invitation ou un rapport
                continue
            recu = _essayer(None, lire, m, "ReceivedTime")
            if not choisi and isinstance(recu, datetime) and recu.replace(tzinfo=None) < depuis:
                break
            adresse = _essayer("", lire, m, "SenderEmailAddress") or ""
            if "@" not in adresse:  # compte d'entreprise : la vraie adresse est rangée ailleurs
                adresse = _propriete(m, "5D01001F")
            pieces = _essayer(0, lambda: lire(lire(m, "Attachments"), "Count")) > 0
            if not choisi and not retenu(c, _essayer("", lire, m, "SenderName") or "", adresse, _essayer("", lire, m, "Subject") or "", pieces):
                continue
            unique = _propriete(m, "1035001F") or f"outlook:{_essayer('', lire, m, 'EntryID')}"
            if connu(unique):
                continue
            n += 1
            cible = dossier / f"releve-{n}.msg"
            cible.unlink(missing_ok=True)
            _essayer(None, lire, m, "SaveAs", str(cible), 9)  # 9 : format .msg, tous alphabets
            if cible.exists():
                yield cible, unique
            else:  # e-mail chiffré ou protégé : il ne doit pas empêcher de prendre les suivants
                yield None, _essayer("", lire, m, "Subject") or "Sans titre"
        if ident:
            comptes[ident] = total
    lire(lire(lire(app, "GetNamespace", "MAPI"), "Stores"), "Count")  # Outlook fermé en cours de route : le passage est à refaire en entier


# --------------------------------------------------------------------------- Thunderbird


def profil_thunderbird() -> Path | None:
    racine = Path(os.environ.get("APPDATA", "")) / "Thunderbird"
    ini = configparser.ConfigParser(interpolation=None)
    try:
        ini.read(racine / "profiles.ini", "utf-8-sig")
    except (configparser.Error, UnicodeDecodeError):
        return None
    choix = [(s.startswith("Install"), ini[s].get("Default"), "1") for s in ini.sections() if s.startswith("Install")]
    choix += [(ini[s].get("Default") == "1", ini[s].get("Path"), ini[s].get("IsRelative", "1")) for s in ini.sections() if s.startswith("Profile")]
    for _, chemin, relatif in sorted(choix, key=lambda x: not x[0]):
        if chemin and (p := racine / chemin if relatif == "1" else Path(chemin)).is_dir():
            return p
    return None


def boites_thunderbird(profil: Path) -> list[tuple[Path, bool]]:
    """Fichiers des boîtes de réception, de leurs sous-dossiers, et des dossiers « Tiroir »."""
    res = []
    for genre in ("Mail", "ImapMail"):
        for f in (profil / genre).rglob("*"):
            if f.suffix or not f.is_file():
                continue
            parties = [p.lower().removesuffix(".sbd") for p in f.relative_to(profil / genre).parts[1:]]
            if DOSSIER in parties or (parties and parties[0] == "inbox"):
                res.append((f, DOSSIER in parties))
    return sorted(res)


def _messages(f: Path, debut: int) -> Iterator[tuple[int, bytes]]:
    """Messages d'une boîte à partir de `debut` : (position de la suite, contenu)."""
    with open(f, "rb") as b:
        b.seek(debut)
        lignes, taille, vide, dedans = [], 0, True, False
        while ligne := b.readline(1_000_000):
            if vide and ligne.startswith(b"From "):
                if dedans and taille < MESSAGE:
                    yield b.tell() - len(ligne), b"".join(lignes)
                lignes, taille, dedans = [], 0, True
            elif dedans:
                taille += len(ligne)
                if taille < MESSAGE:
                    lignes.append(ligne[1:] if re.match(rb">+From ", ligne) else ligne)
            vide = not ligne.strip()
        if dedans and taille < MESSAGE:
            yield b.tell(), b"".join(lignes)


def relever_thunderbird(profil: Path, c: dict, depuis: datetime, connu: Callable[[str], bool], dossier: Path, positions: dict[str, int]) -> Iterator[tuple[Path, str]]:
    n = 0
    for f, choisi in boites_thunderbird(profil):
        if not (choisi or c["tous"] or c["filtres"]):
            continue
        taille, debut = f.stat().st_size, positions.get(str(f), -1)
        if debut == taille or time.time() - f.stat().st_mtime < 5:  # rien de neuf, ou en cours d'écriture
            continue
        suite = 0 <= debut < taille and _debut_de_message(f, debut)  # ce qui suit vient d'arriver, quelle que soit la date écrite dans l'e-mail
        if not suite:  # première lecture, ou boîte compactée par Thunderbird
            debut = 0 if choisi else max(0, taille - DEPART)
        fin = debut
        for fin, brut in _messages(f, debut):
            m = email.message_from_bytes(re.split(rb"\r?\n\r?\n", brut, maxsplit=1)[0] + b"\n\n", policy=email.policy.default)  # l'en-tête suffit pour choisir
            etat = re.match(r"[0-9a-fA-F]{4}", str(m.get("x-mozilla-status", "")))
            if etat and int(etat[0], 16) & 8:  # supprimé, mais pas encore effacé du fichier
                continue
            nom, adresse = parseaddr(_essayer("", lambda: str(m["from"] or "")))
            quand = _essayer(None, lambda: m["date"].datetime.astimezone().replace(tzinfo=None))
            if not choisi and not suite and quand and quand < depuis:
                continue
            pieces = b"content-disposition: attachment" in brut.lower()
            unique = _essayer("", lambda: str(m["message-id"] or "")).strip()
            if (not choisi and not retenu(c, nom, adresse, _essayer("", lambda: str(m["subject"] or "")), pieces)) or (unique and connu(unique)):
                continue
            n += 1
            cible = dossier / f"releve-{n}.eml"
            cible.write_bytes(brut)
            yield cible, unique
        positions[str(f)] = fin


def _debut_de_message(f: Path, position: int) -> bool:
    if position == 0:
        return True
    with open(f, "rb") as b:
        b.seek(position)
        return b.read(5) == b"From "


# --------------------------------------------------------------------------- service


def clients() -> list[dict]:
    """Messageries présentes, avec ce que Tiroir peut en faire."""
    res = []
    if sys.platform == "win32":
        import winreg

        try:
            winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, r"Outlook.Application\CLSID"))
            res.append({"id": "outlook", "nom": CLIENTS["outlook"], "utilisable": True, "ouvert": outlook_ouvert()})
        except OSError:
            pass
        if (Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "Olk").is_dir():
            res.append({"id": "outlook-nouveau", "nom": "Nouvel Outlook", "utilisable": False, "ouvert": False})
    if profil_thunderbird():
        res.append({"id": "thunderbird", "nom": CLIENTS["thunderbird"], "utilisable": True, "ouvert": True})
    return res


class Messagerie:
    """Un passage à la fois, dans son propre fil : une messagerie lente ne retarde pas la lecture des documents."""

    def __init__(self, tiroir):
        self.t, self.fil = tiroir, None
        self.essai: str | None = None  # dernier passage, réussi ou non
        self.message, self.recus, self.panne = "", 0, False
        self.presentes: tuple[float, list[dict]] = (0.0, [])
        self.refus: list[str] = []  # e-mails que la messagerie n'a pas laissé copier
        self.comptes: dict[str, int] = {}
        self.complet: datetime | None = None

    def etat(self) -> dict:
        return {"en_cours": bool(self.fil and self.fil.is_alive()), "message": self.message, "recus": self.recus, "dernier": self.t.base.reglages()["passages"].get("messagerie"), "lien": self.lien()}

    def lien(self) -> dict:
        """Tiroir est-il relié à la messagerie, là, maintenant ? La même réponse partout : menu, réglages, icône près de l'heure, rappels."""
        c = self.t.base.reglages()["messagerie"]
        if c["actif"]:
            presente = outlook_ouvert() if c["client"] == "outlook" else profil_thunderbird() is not None
            return {"etat": ("panne" if self.panne else "connectee") if presente else "fermee" if c["client"] == "outlook" else "panne", "client": c["client"], "nom": COURTS.get(c["client"], "Messagerie")}
        if time.time() - self.presentes[0] > 60:
            self.presentes = time.time(), clients()
        x = next(iter(sorted(self.presentes[1], key=lambda x: not x["utilisable"])), None)
        return {"etat": "absente" if not x else "a_connecter" if x["utilisable"] else "impossible", "client": x["id"] if x else "", "nom": COURTS[x["id"]] if x else "Messagerie"}

    def reprendre(self) -> None:
        """Les choix ont changé : on regarde de nouveau les derniers jours. Un e-mail déjà pris ne l'est jamais deux fois."""
        self.essai, self.comptes, self.complet, self.message, self.panne = None, {}, None, "", False
        self.t.base.regler(passages={**self.t.base.reglages()["passages"], "messagerie": None, "boites": {}})

    def relever(self) -> None:
        if not (self.fil and self.fil.is_alive()):
            self.essai = maintenant()
            self.fil = threading.Thread(target=self._passer, name="messagerie", daemon=True)
            self.fil.start()

    def _passer(self) -> None:
        self.t.prevenir()
        try:
            self.refus = []
            self.recus = self.passer()
            self.panne = False
            self.message = f"Outlook n'a pas laissé copier : {', '.join(f'« {x} »' for x in self.refus[:3])}{'…' if len(self.refus) > 3 else ''}. Il est peut-être protégé : enregistrez-en vous-même la pièce jointe dans le dossier d'entrée." if self.refus else ""
        except Fermee:
            self.message, self.panne = "Outlook est fermé. Ses e-mails seront lus dès qu'il sera ouvert.", False
        except Exception as e:
            self.comptes, self.panne = {}, True
            self.message = "La messagerie n'a pas répondu. Tiroir réessaiera au prochain passage."
            self.t.base.noter(None, f"Messagerie : {type(e).__name__}: {e}"[:300])
        self.fil = None
        self.t.prevenir()

    def passer(self) -> int:
        """Un passage complet. Renvoie le nombre de documents reçus."""
        base, r = self.t.base, self.t.base.reglages()
        c, passages, debut = r["messagerie"], r["passages"], datetime.now()
        dernier = passages.get("messagerie")
        depuis = datetime.fromisoformat(dernier) - timedelta(days=1) if dernier else debut - timedelta(days=c["remonter"])
        if not self.complet or debut - self.complet > timedelta(hours=1):  # un e-mail arrivé et un autre supprimé : même nombre
            self.comptes, self.complet = {}, debut
        dossier = self.t.dossier / "courriels"
        dossier.mkdir(exist_ok=True)
        positions = dict(passages.get("boites") or {})

        def connu(unique: str) -> bool:
            return base.un("SELECT 1 FROM courriels WHERE cle=?", unique) is not None

        n = 0
        try:
            if c["client"] == "outlook":
                app = ouvrir_outlook()
                try:
                    n = self._recevoir(relever_outlook(app, c, depuis, connu, dossier, self.comptes), c)
                finally:
                    del app  # sinon Outlook ne pourrait plus se fermer
            elif profil := profil_thunderbird():
                n = self._recevoir(relever_thunderbird(profil, c, depuis, connu, dossier, positions), c)
        finally:
            for f in dossier.glob("releve-*"):
                f.unlink(missing_ok=True)
        base.regler(passages={**base.reglages()["passages"], "messagerie": debut.isoformat(timespec="seconds"), "boites": positions})
        return n

    def _recevoir(self, releve: Iterator[tuple[Path | None, str]], c: dict) -> int:
        n = 0
        for fichier, unique in releve:
            if self.t.fin.is_set():
                break
            if fichier is None:
                self.refus.append(unique[:80])
                continue
            n += len(self.t.recevoir_releve(fichier, unique, c["texte"]))
        return n
