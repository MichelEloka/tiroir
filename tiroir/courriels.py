"""Lecture d'un e-mail enregistré : .eml (Thunderbird, webmails, nouvel Outlook) ou .msg (Outlook classique).

Le fichier est seulement lu. Les images de mise en page (logo de signature) ne sont pas des pièces jointes.
"""

from __future__ import annotations

import email
import email.policy
import re
import struct
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from email.utils import parseaddr
from pathlib import Path

EXTENSIONS = {".eml", ".msg"}
MINI = 3000  # octets : en dessous, une pièce jointe est un logo ou une icône


@dataclass
class Courriel:
    objet: str = ""
    nom: str = ""  # de l'expéditeur
    adresse: str = ""
    a: str = ""
    date: datetime | None = None  # heure de cet ordinateur
    texte: str = ""
    html: str = ""
    cle: str = ""  # identifiant du message, pour ne jamais le prendre deux fois
    pieces: list[tuple[str, bytes]] = field(default_factory=list)

    @property
    def expediteur(self) -> str:
        return self.nom or self.adresse or "un expéditeur inconnu"


def lire(chemin: Path) -> Courriel:
    c = _msg(chemin) if chemin.suffix.lower() == ".msg" else _eml(chemin)
    c.objet, c.nom, c.adresse = " ".join(c.objet.split())[:300], " ".join(c.nom.split()).strip("'\" ")[:120], c.adresse.strip().lower()[:200]
    if c.nom.lower() == c.adresse:
        c.nom = ""
    return c


def _locale(d: datetime | None) -> datetime | None:
    """Heure de cet ordinateur, sans fuseau. Une date absurde est ignorée."""
    try:
        return d.astimezone().replace(tzinfo=None, microsecond=0) if d and d.year > 1980 else None
    except (OSError, OverflowError, ValueError):
        return None


# --------------------------------------------------------------------------- .eml


def _eml(chemin: Path) -> Courriel:
    with open(chemin, "rb") as f:
        m = email.message_from_binary_file(f, policy=email.policy.default)

    def entete(nom: str) -> str:
        try:
            return str(m[nom] or "")
        except Exception:  # en-tête abîmé : le reste du message reste utilisable
            return ""

    nom, adresse = parseaddr(entete("from"))
    try:
        quand = _locale(m["date"].datetime) if m["date"] else None
    except Exception:
        quand = None
    c = Courriel(entete("subject"), nom, adresse, entete("to"), quand, cle=entete("message-id").strip())
    for genre in ("plain", "html"):
        partie = m.get_body((genre,))
        if partie is not None:
            setattr(c, "texte" if genre == "plain" else "html", _contenu(partie))
    corps = c.html.lower()
    for p in m.iter_attachments():
        ident = str(p.get("content-id") or "").strip("<> ").lower()
        if ident and f"cid:{ident}" in corps:
            continue
        donnees = p.get_payload(decode=True)
        if donnees is None and p.get_content_type() == "message/rfc822":  # e-mail transféré en pièce jointe
            interne = p.get_payload(0)
            donnees, titre = interne.as_bytes(), p.get_filename() or f"{interne['subject'] or 'message'}.eml"
        else:
            titre = p.get_filename() or ""
        if titre and donnees:
            c.pieces.append((titre, donnees))
    return c


def _contenu(partie) -> str:
    try:
        return partie.get_content()
    except (LookupError, ValueError):  # jeu de caractères inconnu
        return (partie.get_payload(decode=True) or b"").decode("cp1252", "replace")


# --------------------------------------------------------------------------- .msg

SUJET, CORPS, HTML, NOM, ADRESSE, SMTP, DESTINATAIRES, IDENT = "0037", "1000", "1013", "0C1A", "0C1F", "5D01", "0E04", "1035"
RECU, ENVOYE = 0x0E06, 0x0039


def _msg(chemin: Path) -> Courriel:
    import olefile

    with olefile.OleFileIO(chemin) as o:
        chemins = {"/".join(p) for p in o.listdir()}

        def brut(cle: str, dossier: str = "") -> tuple[bytes, str]:
            for genre in ("001F", "001E", "0102"):
                p = f"{dossier}__substg1.0_{cle}{genre}"
                if p in chemins:
                    return o.openstream(p).read(), genre
            return b"", ""

        def texte(cle: str, dossier: str = "") -> str:
            b, genre = brut(cle, dossier)
            return b.decode("utf-16-le" if genre == "001F" else "cp1252", "replace").rstrip("\0")

        dates = _dates(o.openstream("__properties_version1.0").read()) if "__properties_version1.0" in chemins else {}
        b, genre = brut(HTML)
        html = b.decode("utf-16-le", "replace") if genre == "001F" else decoder(b)
        adresse = texte(SMTP) or texte(ADRESSE)
        c = Courriel(
            texte(SUJET), texte(NOM), adresse if "@" in adresse and "/" not in adresse else "", texte(DESTINATAIRES), _locale(dates.get(RECU) or dates.get(ENVOYE)),
            texte(CORPS), html, texte(IDENT),
        )
        for d in sorted({p.split("/")[0] for p in chemins if p.startswith("__attach_version1.0_")}):
            donnees, _ = brut("3701", f"{d}/")
            ident = texte("3712", f"{d}/").strip("<> ").lower()
            nom = texte("3707", f"{d}/") or texte("3704", f"{d}/") or texte("3001", f"{d}/")
            if donnees and nom and not (ident and f"cid:{ident}" in html.lower()):
                c.pieces.append((nom, donnees))
    return c


def _dates(proprietes: bytes) -> dict[int, datetime]:
    """Propriétés de taille fixe : 16 octets chacune, après un en-tête de 32."""
    res = {}
    for i in range(32, len(proprietes) - 15, 16):
        genre, cle, _, valeur = struct.unpack_from("<HHIQ", proprietes, i)
        if genre == 0x40 and cle in (RECU, ENVOYE):  # dixièmes de microseconde depuis 1601
            try:
                res[cle] = datetime(1601, 1, 1, tzinfo=timezone.utc) + timedelta(microseconds=valeur // 10)
            except OverflowError:
                continue
    return res


def decoder(b: bytes, annonce: str = "") -> str:
    """Texte d'un fichier dont l'encodage n'est pas sûr."""
    if b.startswith((b"\xff\xfe", b"\xfe\xff")):
        return b.decode("utf-16", "replace")
    m = re.search(rb"charset=[\"']?([\w-]+)", b[:3000])
    for e in ("utf-8-sig", annonce, m[1].decode() if m else "", "cp1252"):
        if e:
            try:
                return b.decode(e)
            except (UnicodeDecodeError, LookupError):
                continue
    return b.decode("cp1252", "replace")
