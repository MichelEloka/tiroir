"""Prévenir : un devis ou une facture vient d'arriver, une échéance approche, une source n'est plus surveillée.

Dans Windows : en une seule alerte pour tout ce qui arrive ensemble, et quand quelqu'un est devant l'ordinateur. L'icône près de l'heure
montre que Tiroir veille, même fenêtre fermée. Dans Tiroir : sur l'accueil et dans le menu, jusqu'à ce que ce soit vu ou réparé.
"""

from __future__ import annotations

import subprocess
import threading
import time
from datetime import date, datetime, timedelta
from pathlib import Path

from . import dossiers, systeme
from .base import LEGERES
from .notification import ESSAIS, Notifieur, permises
from .recit import enumerer, euros, jolie_date, pluriel

TYPES = ("facture", "devis")
RIEN, A_DIRE, DITE = 0, 1, 2  # documents.alerte. DITE : annoncée par Windows, pas encore vue dans Tiroir
NOUVEAUX = "alerte>0 AND type IN ('facture','devis') AND statut IN ('classe','verifier')"
ECART = 20  # secondes entre deux alertes
PLUS_TARD = 30 * 60  # secondes : « Ne pas déranger » fait disparaître l'alerte sans en garder trace, Tiroir la représente
DELAI = 5 * 60  # secondes : une messagerie rouverte aussitôt ne mérite pas de rappel
ENCORE = timedelta(hours=4)  # entre deux rappels, tant que la source reste déconnectée
PATIENCE = timedelta(minutes=30)  # une longue file d'attente ne retarde pas l'alerte plus longtemps
OUBLIEES = 7  # jours : une échéance passée depuis plus longtemps n'est plus annoncée, elle reste sur l'accueil


class Alertes:
    def __init__(self, tiroir):
        self.t, self.base = tiroir, tiroir.base
        self.notifieur = Notifieur(lambda: self.ouvrir("/"), self.menu)
        self.present = lambda: bool(ESSAIS) or systeme.quelqu_un()
        self.lancer, self.quitter = _lancer, lambda: None
        self.pages, self.partir = 0, False  # fenêtres de Tiroir ouvertes ; s'arrêter dès que tout est lu
        self.verrou = threading.Lock()
        self.aller, self.suivie = {"n": 0, "route": "/"}, threading.Event()
        self.apres, self.refusee = 0.0, False  # pas d'alerte avant cette heure ; la dernière n'a pas été montrée par Windows
        self.lien = ""  # état de la messagerie au tour précédent
        self.coupees: dict[str, float] = {}  # source déconnectée → depuis quand

    def tour(self) -> None:
        """À chaque tour du service. Presque toujours, il n'y a rien à dire."""
        r = self.base.reglages()
        if not r["pret"]:
            return
        lien = self.t.messagerie.lien()
        if lien["etat"] != self.lien:
            if lien["etat"] == "connectee" and self.lien == "fermee":
                self.t.messagerie.essai = None  # Outlook vient d'être ouvert : ses e-mails sont lus sans attendre
            self.lien = lien["etat"]
            self.t.prevenir()
        coupures = self.coupures(r, lien)
        self.coupees = {c: self.coupees.get(c, time.time()) for c in coupures}
        if perimes := set(r["rappels"]) - set(coupures):
            self.base.regler(rappels={c: q for c, q in r["rappels"].items() if c not in perimes})
        self.montrer_icone(lien, coupures)
        partir = self.partir and not self.pages and not self._en_file()
        if time.time() >= self.apres or partir and self.refusee:
            reste = self._documents(r) or self._sources(r, coupures)
            if partir and (not reste or self.refusee):  # une alerte refusée ne le retient pas : l'accueil la montrera
                self.quitter()

    # ---- ce qu'il y a à dire

    def arrivee(self, ident: int) -> None:
        """Un document vient d'être lu pour la première fois."""
        d, r = self.base.document(ident), self.base.reglages()
        if d["type"] not in TYPES or d["source"] == "assistant":  # joint à une question : l'utilisateur l'a sous les yeux
            return
        passee = d["date_echeance"] is not None and d["date_echeance"] < date.today().isoformat()
        self.base.changer(ident, alerte=A_DIRE if r["alertes"]["documents"] else RIEN, rappel=int(passee))

    def corrigee(self, ident: int) -> None:
        """L'utilisateur vient de vérifier ce document : il en connaît l'échéance. Repoussée, elle sera annoncée le moment venu."""
        d, proche = self.base.document(ident), date.today() + timedelta(days=self.base.reglages()["alerte_jours"])
        self.base.changer(ident, rappel=int(d["date_echeance"] is not None and d["date_echeance"] <= proche.isoformat()))
        self.vues(ident)

    def nombre(self) -> int:
        return self.base.un(f"SELECT COUNT(*) n FROM documents WHERE {NOUVEAUX}")["n"]

    def dus(self, r: dict, jour: date | None = None) -> list[dict]:
        j = jour or date.today()
        return self.base.lire(
            f"SELECT {LEGERES} FROM documents WHERE rappel=0 AND suivi='a_payer' AND +statut='classe' AND date_echeance BETWEEN ? AND ? ORDER BY date_echeance, id",
            (j - timedelta(days=OUBLIEES)).isoformat(), (j + timedelta(days=r["alerte_jours"])).isoformat(),
        ) if r["alertes"]["echeances"] else []

    def coupures(self, r: dict, lien: dict) -> dict[str, tuple[str, str, str, timedelta]]:
        """Sources que Tiroir ne peut pas surveiller : titre, texte, page à ouvrir, temps entre deux rappels."""
        res, nom = {}, lien["nom"]
        if lien["etat"] == "a_connecter":
            res["a_connecter"] = f"{nom} n'est pas connecté à Tiroir", "Connectez-le pour que les devis et les factures reçus par e-mail soient rangés tout seuls.", "/reglages/messagerie", timedelta(days=1)
        elif r["messagerie"]["frequence"]["mode"] != "manuel" and lien["etat"] == "fermee":
            res["fermee"] = f"{nom} est fermé", "Tiroir ne voit plus arriver vos e-mails. Ouvrez Outlook pour qu'il les surveille de nouveau.", "/reglages/messagerie", ENCORE
        elif r["messagerie"]["frequence"]["mode"] != "manuel" and lien["etat"] == "panne":
            res["panne"] = f"Tiroir n'arrive plus à lire {nom}", f"Fermez puis rouvrez {nom}. Vos dossiers restent surveillés.", "/reglages/messagerie", ENCORE
        if self.t.message_dossier:
            res["dossier"] = "Un dossier n'est plus surveillé", self.t.message_dossier, "/reglages/dossiers", ENCORE
        return res if r["alertes"]["sources"] else {}

    def _en_file(self) -> bool:
        return self.base.un("SELECT 1 FROM documents WHERE statut IN ('attente','lecture','attente_ia','ia') LIMIT 1") is not None

    def _documents(self, r: dict) -> bool:
        """Devis et factures arrivés, puis échéances. Renvoie vrai s'il y avait quelque chose à dire, même remis à plus tard."""
        nouveaux = self.base.lire(f"SELECT {LEGERES}, rappel FROM documents WHERE {NOUVEAUX} AND alerte={A_DIRE} ORDER BY id")
        dus = [] if nouveaux else self.dus(r)
        if not (nouveaux or dus):
            return False
        vieux = (datetime.now() - PATIENCE).isoformat(timespec="seconds")
        if not self.present() or self._en_file() and not any((d["traite"] or "") < vieux for d in nouveaux):
            return True  # personne devant l'ordinateur, ou d'autres documents arrivent : une seule alerte pour tous
        with self.base.transaction():
            for d in nouveaux:
                self.base.changer(d["id"], alerte=DITE)
            limite = (date.today() + timedelta(days=r["alerte_jours"])).isoformat()
            dites = dus or [d for d in nouveaux if len(nouveaux) == 1 and d["suivi"] == "a_payer" and d["date_echeance"] and d["date_echeance"] <= limite and not d["rappel"]]
            for d in dites:
                self.base.changer(d["id"], rappel=1)  # l'alerte donne l'échéance : inutile d'en faire une seconde
        if not self._annoncer(*(dire_arrivees(nouveaux, r) if nouveaux else dire_echeances(dus, r["alerte_jours"]))):
            with self.base.transaction():
                for d in nouveaux:  # sauf ceux vus entre-temps dans Tiroir
                    self.base.ecrire(f"UPDATE documents SET alerte={A_DIRE} WHERE id=? AND alerte={DITE}", d["id"])
                for d in dites:
                    self.base.changer(d["id"], rappel=0)
        return True

    def _sources(self, r: dict, coupures: dict) -> bool:
        maintenant = datetime.now()
        for c, (titre, texte, route, encore) in coupures.items():
            avant = r["rappels"].get(c)
            if time.time() - self.coupees[c] >= DELAI and (not avant or maintenant - datetime.fromisoformat(avant) >= encore) and self.present():
                if self._annoncer(titre, texte, route):
                    self.base.regler(rappels={**r["rappels"], c: maintenant.isoformat(timespec="seconds")})
                return True
        return False

    def _annoncer(self, titre: str, texte: str, route: str) -> bool:
        """Faux si Windows ne l'a pas montrée : à redire plus tard. Si l'utilisateur a coupé toutes les notifications, l'accueil de Tiroir suffit."""
        dite = not permises() or self.notifieur.essayer(titre, texte, lambda: self.ouvrir(route))
        self.refusee, self.apres = not dite, time.time() + (ECART if dite else PLUS_TARD)
        self.t.prevenir()
        return dite

    # ---- l'icône près de l'heure

    def montrer_icone(self, lien: dict | None = None, coupures: dict | None = None) -> None:
        r, lien, n = self.base.reglages(), lien or self.t.messagerie.lien(), self.nombre()
        coupures = self.coupures(r, lien) if coupures is None else coupures
        lignes = ["Tiroir surveille vos documents", *([pluriel(n, "nouveau devis ou facture", "nouveaux devis et factures")] if n else []), dire_lien(lien), *([self.t.message_dossier] if self.t.message_dossier else [])]
        self.notifieur.demarrer()
        self.notifieur.etat("\n".join(filter(None, lignes)), bool(n or coupures))

    def menu(self) -> list:
        n, lien = self.nombre(), self.t.messagerie.lien()
        etat = dire_lien(lien)
        return [
            ("Ouvrir Tiroir", lambda: self.ouvrir("/")),
            *([(f"Voir {pluriel(n, 'nouveau devis ou facture', 'nouveaux devis et factures')}", lambda: self.ouvrir("/"))] if n else []),
            ("Analyser maintenant", self.t.tout_analyser), None,
            *([(etat, lambda: self.ouvrir("/reglages/messagerie"))] if etat else []), ("Réglages des alertes", lambda: self.ouvrir("/reglages/alertes")), None,
            ("Arrêter Tiroir", self.quitter),
        ]

    # ---- ce que l'utilisateur en fait

    def etat(self) -> dict:
        n = self.nombre()
        return {
            "n": n, "nouveaux": self.base.lire(f"SELECT {LEGERES} FROM documents WHERE {NOUVEAUX} ORDER BY recu DESC, id DESC LIMIT 5") if n else [],
            "windows": permises(), "aller": self.aller,
        }

    def vues(self, ident: int | None = None) -> None:
        """Ce document a été vu, ou tous."""
        ou, args = ("alerte>0 AND id=?", (ident,)) if ident else ("alerte>0", ())
        if self.base.un(f"SELECT 1 FROM documents WHERE {ou}", *args):
            self.base.ecrire(f"UPDATE documents SET alerte=0 WHERE {ou}", *args)
            self.montrer_icone()
            self.t.prevenir()

    def page(self, ouverte: bool) -> None:
        """Une fenêtre de Tiroir s'ouvre ou se ferme."""
        with self.verrou:
            self.pages += 1 if ouverte else -1
        if ouverte:
            self.partir = False

    def ouvrir(self, route: str) -> None:
        """Clic sur l'alerte ou sur l'icône : la fenêtre de Tiroir passe devant. Si aucune ne répond, il s'en ouvre une."""
        self.suivie.clear()
        self.aller = {"n": self.aller["n"] + 1, "route": route}
        self.t.prevenir()
        if not (self.pages and self.suivie.wait(4)):
            self.lancer(route)

    def essayer(self) -> dict:
        """Une alerte d'essai, et ce que Windows en a fait."""
        if not permises():
            return {"affichee": False, "coupees": True}
        return {"affichee": self.notifieur.essayer("Les alertes de Tiroir fonctionnent", "Vous serez prévenu ici de l'arrivée d'un devis ou d'une facture.", lambda: self.ouvrir("/")), "coupees": False}

    def arreter(self) -> None:
        self.notifieur.arreter()


def _lancer(route: str) -> None:
    options = {"creationflags": subprocess.CREATE_NO_WINDOW} if systeme.WINDOWS else {}
    subprocess.Popen([*systeme.commande_python("fenetre"), f"--vers={route}"], cwd=systeme.racine(), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **options)


# --------------------------------------------------------------------------- les phrases


def dire_lien(lien: dict) -> str:
    return {
        "connectee": f"{lien['nom']} est connecté", "fermee": f"{lien['nom']} est fermé : e-mails non surveillés", "panne": f"{lien['nom']} ne répond plus",
        "a_connecter": f"{lien['nom']} n'est pas connecté", "impossible": "", "absente": "",
    }[lien["etat"]]


def _nom(d: dict) -> str:
    return d["emetteur"] or d["origine"]


def _montant(d: dict) -> float | None:
    return d["net_a_payer"] if d["net_a_payer"] is not None else d["total_ttc"]


def _liste(docs: list[dict], maxi: int = 3) -> str:
    """« Papeterie Fictive (1 487,38 €), Garage Modèle (92,10 €) et 4 autres »"""
    noms = [_nom(d) + (f" ({euros(_montant(d))})" if _montant(d) is not None else "") for d in docs[: maxi if len(docs) > maxi + 1 else maxi + 1]]
    reste = len(docs) - len(noms)
    return enumerer(noms + ([f"{reste} autres"] if reste else []))


def dire_arrivees(docs: list[dict], r: dict, jour: date | None = None) -> tuple[str, str, str]:
    """Titre et texte de l'alerte, et la page à ouvrir."""
    if len(docs) > 1:
        f, a_voir = sum(d["type"] == "facture" for d in docs), sum(d["statut"] == "verifier" for d in docs)
        titre = enumerer([pluriel(n, *mots) for n, *mots in ((f, "nouvelle facture", "nouvelles factures"), (len(docs) - f, "nouveau devis", "nouveaux devis")) if n])
        return titre, f"{_liste(docs)}." + (f"\n{a_voir} à vérifier." if a_voir else ""), "/"
    d = docs[0]
    e, montant = "e" if d["type"] == "facture" else "", _montant(d)
    phrase = euros(montant) if montant is not None else ""
    if d["suivi"] == "a_payer" and d["date_echeance"]:
        retard = d["date_echeance"] < (jour or date.today()).isoformat()
        phrase = f"{phrase} à payer {'depuis' if retard else 'avant'} le {jolie_date(d['date_echeance'])}".strip()
    elif d["suivi"] == "payee":
        phrase = f"{phrase}, déjà payée" if phrase else "Déjà payée"
    ou = f"Rangé{e} dans {dossiers.situer(Path(d['sortie']).parent, r)}." if d["statut"] == "classe" and d["sortie"] else "À vérifier dans Tiroir."
    titre = f"{'Nouvelle facture' if e else 'Nouveau devis'} : {_nom(d)}"
    return titre, "\n".join(filter(None, (phrase and f"{phrase[0].upper()}{phrase[1:]}.", ou))), f"/document/{d['id']}"


def dire_echeances(docs: list[dict], jours: int, jour: date | None = None) -> tuple[str, str, str]:
    j = jour or date.today()
    if len(docs) > 1:
        titre = f"{pluriel(len(docs), 'facture', 'factures')} à payer d'ici {pluriel(jours, 'jour', 'jours')}"
        return titre, f"{_liste(docs)}.\n{euros(sum(_montant(d) or 0 for d in docs))} en tout.", "/documents/a_payer"
    d = docs[0]
    n = (date.fromisoformat(d["date_echeance"]) - j).days
    quand = f"depuis le {jolie_date(d['date_echeance'])}" if n < 0 else "aujourd'hui" if n == 0 else "demain au plus tard" if n == 1 else f"avant le {jolie_date(d['date_echeance'])}, dans {n} jours"
    return f"Facture à payer : {_nom(d)}", (f"{euros(_montant(d))} à payer {quand}." if _montant(d) is not None else f"À payer {quand}."), f"/document/{d['id']}"
