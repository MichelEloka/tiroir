"""La chaîne complète : repérer, lire, comprendre, vérifier, ranger."""

from __future__ import annotations

import email
import email.policy
import hashlib
import json
import os
import shutil
import threading
import time
from datetime import datetime, timedelta
from itertools import islice
from pathlib import Path

from . import catalogue, facturx, ia as mod_ia, nommage, regles, systeme
from .base import Base, maintenant
from .lecture import Lecteur
from .maj import MiseAJour
from .passages import Passages
from .telechargement import Telechargement

EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp"}
COURRIEL = ".eml"
CHAMPS_BASE = regles.CHAMPS
REPOS_LECTEUR = 20  # secondes avant d'arrêter le processus de lecture inactif


def empreinte(chemin: Path) -> str:
    with open(chemin, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


class Tiroir:
    """Le service : une base, une file d'attente et une IA qui dort presque toujours."""

    def __init__(self, dossier: Path):
        self.dossier = dossier
        for d in ("apercus", "imports", "modeles", "moteur", "mises-a-jour"):
            (dossier / d).mkdir(parents=True, exist_ok=True)
        self.base = Base(dossier / "tiroir.db")
        self.base.ecrire("UPDATE documents SET statut='attente' WHERE statut='lecture'")
        self.base.ecrire("UPDATE documents SET statut='attente_ia' WHERE statut='ia'")
        self.version, self.signal = 0, threading.Condition()
        self.reveil, self.fin = threading.Event(), threading.Event()
        self.rangement = threading.RLock()
        self.lecteur = Lecteur()
        self.ia = mod_ia.Ia(
            dossier, lambda: self.base.reglages()["ia"], lambda: self.base.reglages()["coeurs"] or systeme.coeurs_ia(), self.prevenir,
            lambda **v: self.base.regler(ia={**self.base.reglages()["ia"], **v}),
        )
        self.passages = Passages(
            self.base, lambda d, delai: self.lecteur.demander(d, delai, patience=-1 if "vecteurs" in d else 8), self.coeurs, systeme.racine() / "vecteurs",
        )
        self.telechargement = Telechargement(dossier, self.prevenir, self._modele_recu)
        self.maj = MiseAJour(dossier, self.base, self.prevenir)
        self.pc: dict | None = None  # mesuré une fois, à la première ouverture de la liste des modèles
        self.passage_force = False
        self.prochain: datetime | None = None
        self.message_dossier = ""
        self.apprentissage = False

    # ---- vie du service

    def _modele_recu(self, m: dict) -> None:
        """Le modèle choisi par l'utilisateur est arrivé : on le connecte."""
        self.ia.eteindre()
        self.ia.regler(connectee=True, auto=False, moteur="llamacpp", modele=m["fichier"])
        self.reveil.set()

    def modeles_conseilles(self) -> dict:
        if self.pc is None:
            rep = self.lecteur.demander({"etalon": str(self.dossier), "coeurs": systeme.coeurs_ia()}, 60)
            if not rep["ok"]:
                raise RuntimeError(rep["erreur"])
            self.pc = rep["pc"]
        presents = {f.name for d in self.ia.dossiers for f in (d / "modeles").glob("*.gguf")}
        return {"pc": catalogue.decrire(self.pc), "modeles": catalogue.conseiller(self.pc, presents)}

    def demarrer(self) -> None:
        self.maj.demarrer()
        self.telechargement.reprendre()
        threading.Thread(target=self._boucle, name="tiroir", daemon=True).start()

    def arreter(self) -> None:
        self.fin.set()
        self.telechargement.arreter()
        self.maj.arreter()
        self.reveil.set()
        self.prevenir()
        self.lecteur.arreter()
        self.ia.eteindre()

    def prevenir(self) -> None:
        with self.signal:
            self.version += 1
            self.signal.notify_all()

    def coeurs(self) -> int:
        return self.base.reglages()["coeurs"] or systeme.coeurs_conseilles()

    def _boucle(self) -> None:
        self.ia.adapter()
        while not self.fin.is_set():
            self.reveil.clear()
            if self._passage_du():
                self.analyser_dossier()
            if self._un_document():
                continue
            if self.lecteur.p and time.time() - self.lecteur.dernier > REPOS_LECTEUR:
                self.lecteur.arreter()
                self.prevenir()
            self.reveil.wait(5 if self.lecteur.p else 30)

    # ---- calendrier

    def _passage_du(self) -> bool:
        r = self.base.reglages()
        if not r["pret"]:
            self.prochain = None
            return False
        self.prochain = prochain_passage(r["frequence"], r["dernier_passage"])
        return self.passage_force or (self.prochain is not None and datetime.now() >= self.prochain)

    def analyser_maintenant(self) -> None:
        self.passage_force = True
        self.reveil.set()

    def recalculer(self) -> None:
        r = self.base.reglages()
        self.prochain = prochain_passage(r["frequence"], r["dernier_passage"]) if r["pret"] else None
        self.reveil.set()
        self.prevenir()

    # ---- entrée des documents

    def _non_vus(self, r: dict):
        """Fichiers du dossier d'entrée que Tiroir n'a pas encore pris en compte."""
        sortie = Path(r["sortie"]).resolve()
        for f in Path(r["entree"]).rglob("*"):
            try:
                if f.suffix.lower() not in EXTENSIONS | {COURRIEL} or f.name.startswith(("~$", ".")) or not f.is_file():
                    continue
                if f.resolve().is_relative_to(sortie):
                    continue
                s = f.stat()
                vu = self.base.un("SELECT taille, modifie FROM vus WHERE chemin=?", str(f))
                if not vu or (vu["taille"], vu["modifie"]) != (s.st_size, s.st_mtime):
                    yield f, s
            except OSError:
                continue

    def nouveaux(self, maxi: int = 500) -> int:
        """Nombre de fichiers qui attendent dans le dossier d'entrée."""
        r = self.base.reglages()
        try:
            return sum(1 for _ in islice(self._non_vus(r), maxi)) if r["pret"] else 0
        except OSError:
            return 0

    def analyser_dossier(self) -> int:
        self.passage_force = False
        self.ia.adapter()
        r = self.base.reglages()
        self.base.regler(dernier_passage=maintenant())
        self.prochain = prochain_passage(r["frequence"], maintenant())
        entree, nouveaux, encore = Path(r["entree"]), 0, False
        try:
            fichiers = sorted(self._non_vus(r), key=lambda x: x[0])
            self.message_dossier = "" if entree.is_dir() else "Le dossier d'entrée est introuvable."
        except OSError:
            fichiers, self.message_dossier = [], "Le dossier d'entrée est inaccessible."
        for f, s in fichiers:
            try:
                if time.time() - s.st_mtime < 3 or not s.st_size:  # le scanner est peut-être en train d'écrire
                    encore = True
                    continue
                self.recevoir(f, "dossier")
                self.base.ecrire("INSERT OR REPLACE INTO vus VALUES(?,?,?)", str(f), s.st_size, s.st_mtime)
                nouveaux += 1
            except OSError:
                continue
        if encore:
            threading.Timer(4, self.analyser_maintenant).start()
        self.prevenir()
        return nouveaux

    def recevoir(self, chemin: Path, source: str, nom: str | None = None) -> list[int]:
        """Met un fichier en file d'attente. Un e-mail est remplacé par ses pièces jointes."""
        nom = nom or chemin.name
        if chemin.suffix.lower() == COURRIEL:
            return self._recevoir_courriel(chemin, nom, source)
        e = empreinte(chemin)
        jumeau = self.base.un("SELECT id FROM documents WHERE empreinte=? AND statut NOT IN ('doublon','ignore') ORDER BY id LIMIT 1", e)
        ident = self.base.ajouter(
            empreinte=e, origine=nom, chemin=str(chemin), source=source,
            statut="doublon" if jumeau else "attente", doublon_de=jumeau["id"] if jumeau else None,
            date_fichier=datetime.fromtimestamp(chemin.stat().st_mtime).isoformat(timespec="seconds"),
        )
        if jumeau:
            self.base.noter(ident, "Fichier identique à un document déjà reçu : non copié")
        self.reveil.set()
        self.prevenir()
        return [ident]

    def _recevoir_courriel(self, chemin: Path, nom: str, source: str) -> list[int]:
        with open(chemin, "rb") as f:
            m = email.message_from_binary_file(f, policy=email.policy.default)
        idents, quand = [], m["date"].datetime.timestamp() if m["date"] and m["date"].datetime else None
        for piece in m.iter_attachments():
            titre = nommage.nettoyer(Path(piece.get_filename() or "").name, 120)
            donnees = piece.get_payload(decode=True)
            if Path(titre).suffix.lower() in EXTENSIONS and donnees and len(donnees) > 3000:  # ignore logos et icônes
                idents += self.recevoir(self.deposer(titre, donnees, quand), "e-mail", titre)
        for i in idents:
            self.base.noter(i, f"Pièce jointe de l'e-mail « {m['subject'] or nom} », envoyé par {m['from'] or 'un expéditeur inconnu'}"[:300])
        if not idents:
            self.base.noter(None, f"E-mail sans pièce jointe utilisable : {nom}")
        return idents

    def deposer(self, nom: str, donnees: bytes, modifie: float | None = None) -> Path:
        """Conserve un fichier importé à la main dans le dossier de l'application, avec sa date et son heure d'origine."""
        cible = nommage.chemin_libre(self.dossier / "imports", nommage.nettoyer(nom, 120) or "document")
        cible.write_bytes(donnees)
        if modifie and 0 < modifie <= time.time():
            os.utime(cible, (modifie, modifie))
        return cible

    # ---- file d'attente

    def _un_document(self) -> bool:
        d = self.base.un("SELECT id FROM documents WHERE statut='attente' ORDER BY source!='assistant', source!='depot', id LIMIT 1")
        if d:
            self._lire(d["id"])
            return True
        if self._un_lot_de_passages():  # avant l'IA, bien plus lente : l'assistant peut déjà répondre
            return True
        d = self.base.un("SELECT id FROM documents WHERE statut='attente_ia' ORDER BY source!='assistant', id LIMIT 1")
        if d:
            self.lecteur.arreter()  # l'OCR et l'IA ne sont jamais en mémoire en même temps
            self._completer(d["id"])
            return True
        return False

    def _un_lot_de_passages(self) -> bool:
        """Quand plus aucun document n'attend d'être lu : l'assistant apprend les textes."""
        self.lecteur.alleger()
        suite = self.passages.avancer()
        self.apprentissage = suite or self.apprentissage
        if self.apprentissage and not suite:
            self.apprentissage = False
            self.prevenir()
        return suite

    def _lire(self, ident: int) -> None:
        self.base.changer(ident, statut="lecture")
        self.prevenir()
        d, r = self.base.document(ident), self.base.reglages()
        rep = self.lecteur.lire(Path(d["chemin"]), self.dossier / "apercus" / str(ident), self.coeurs())
        if not rep["ok"]:
            self.base.changer(ident, statut="erreur", doutes=json.dumps([["fichier", "Ce fichier est illisible ou abîmé"]]), traite=maintenant())
            self.base.noter(ident, f"Lecture impossible : {rep['erreur']}")
            self.prevenir()
            return
        segments = rep["segments"]
        champs = facturx.lire(rep["facturx"]) if rep["facturx"] else None
        methode = "facturx" if champs else rep["methode"]
        champs = champs or regles.extraire(segments, self.base.connus(), r["mes_noms"])
        self.base.changer(
            ident, segments=json.dumps(segments, ensure_ascii=False), texte=regles.en_texte(segments), methode=methode,
            pages=rep["pages"], apercus=rep["apercus"], duree_ms=rep["ms"], avec_ia=0,
        )
        self.passages.ranger(ident)
        self._conclure(ident, champs, ia_possible=methode != "facturx")

    def _completer(self, ident: int) -> None:
        """L'IA ne répond que sur les champs douteux, et chaque réponse est contrôlée dans le document."""
        self.base.changer(ident, statut="ia")
        self.prevenir()
        d, r = self.base.document(ident), self.base.reglages()
        segments, debut = json.loads(d["segments"]), time.perf_counter()
        champs = regles.extraire(segments, self.base.connus(), r["mes_noms"])
        voulus = champs_pour_ia(champs, r["ia"]["usage"])
        try:
            rep = mod_ia.extraire(self.ia, d["texte"], voulus, r["mes_noms"]) if voulus else {}
        except mod_ia.IaIndisponible as e:
            self.base.noter(ident, str(e))
            self._conclure(ident, champs, ia_possible=False)
            return
        fusionner(champs, rep, segments)
        self.base.changer(ident, avec_ia=1, duree_ms=d["duree_ms"] + round((time.perf_counter() - debut) * 1000))
        self._conclure(ident, champs, ia_possible=False)

    def _conclure(self, ident: int, champs: dict[str, regles.Champ], ia_possible: bool) -> None:
        r = self.base.reglages()
        doutes = regles.a_verifier(champs)
        if ia_possible and self.ia.disponible() and (doutes or r["ia"]["usage"] == "toujours"):
            statut = "attente_ia"
        else:
            jumeau = self._semblable(ident, champs)
            if jumeau:
                doutes.append(("numero", f"Même expéditeur et même numéro que le document n° {jumeau}"))
            statut = "verifier" if doutes else "classe"
        self.base.changer(
            ident, statut=statut, doutes=json.dumps(doutes, ensure_ascii=False),
            sources=json.dumps({c: v.segments for c, v in champs.items() if v.segments}),
            **{c: v.valeur for c, v in champs.items()},
        )
        if statut == "classe":
            self.ranger(ident, "Classé automatiquement")
            if self.base.document(ident)["methode"] == "facturx":
                self.apprendre(ident)
        elif statut == "verifier":
            self.base.changer(ident, traite=maintenant())
        self.base.indexer(ident)
        self.prevenir()

    def _semblable(self, ident: int, champs: dict[str, regles.Champ]) -> int | None:
        if not champs["numero"].valeur or not champs["emetteur"].valeur:
            return None
        for a in self.base.lire(
            "SELECT id, emetteur FROM documents WHERE id<>? AND numero=? AND type=? AND statut IN ('classe','verifier')",
            ident, champs["numero"].valeur, champs["type"].valeur,
        ):
            if regles.cle(a["emetteur"] or "") == regles.cle(champs["emetteur"].valeur):
                return a["id"]
        return None

    # ---- rangement : toujours une copie, l'original n'est jamais touché

    def ranger(self, ident: int, action: str) -> Path:
        with self.rangement:
            d, r = self.base.document(ident), self.base.reglages()
            racine, ancien = Path(r["sortie"]), Path(d["sortie"]) if d["sortie"] else None
            nom = nommage.nom_fichier(d, r["modele"], Path(d["chemin"]).suffix or Path(d["origine"]).suffix, d["origine"])
            dossier = racine / nommage.sous_dossier(d, r["modele"])
            if ancien and ancien.exists() and ancien == dossier / nom:
                cible = ancien
            else:
                dossier.mkdir(parents=True, exist_ok=True)
                cible = nommage.chemin_libre(dossier, nom)
                if ancien and self._est_notre_copie(ancien, d["empreinte"]):
                    shutil.move(ancien, cible)
                    self._retirer_dossiers_vides(ancien.parent, racine)
                else:
                    shutil.copy2(d["chemin"], cible)
            suivi = d["suivi"] or suivi_initial(d)
            self.base.changer(ident, statut="classe", sortie=str(cible), suivi=suivi, doutes="[]", traite=maintenant())
            self.base.noter(ident, f"{action} : {cible.name}")
        self.base.indexer(ident)
        self.prevenir()
        return cible

    def valider(self, ident: int, valeurs: dict) -> None:
        """Valeurs confirmées par l'utilisateur. Tiroir retient l'expéditeur pour la prochaine fois."""
        d = self.base.document(ident)
        self.base.changer(ident, **valeurs)
        if valeurs.get("type", d["type"]) != d["type"]:
            self.base.changer(ident, suivi=None)
        self.ranger(ident, "Validé" if d["statut"] != "classe" else "Corrigé")
        self.apprendre(ident)

    def apprendre(self, ident: int) -> None:
        d, r = self.base.document(ident), self.base.reglages()
        nom, miens = (d["emetteur"] or "").strip(), [regles.cle(n) for n in r["mes_noms"]]
        if not nom or regles.cle(nom) in miens:
            return
        self.base.retenir(regles.cle(nom), nom)
        if d["type"] in ("facture", "avoir", "devis"):
            for ident_stable in regles.identifiants(d["texte"]):
                self.base.retenir(ident_stable, nom)

    def annuler(self, ident: int) -> None:
        """Retire la copie rangée et remet le document à vérifier. L'original reste en place."""
        with self.rangement:
            d = self.base.document(ident)
            if d["sortie"]:
                copie = Path(d["sortie"])
                if self._est_notre_copie(copie, d["empreinte"]):
                    copie.unlink()
                    self._retirer_dossiers_vides(copie.parent, Path(self.base.reglages()["sortie"]))
            self.base.changer(ident, statut="verifier", sortie=None, doutes=json.dumps([["", "Classement annulé"]], ensure_ascii=False))
            self.base.noter(ident, "Classement annulé")
        self.base.indexer(ident)
        self.prevenir()

    def ignorer(self, ident: int) -> None:
        self.annuler(ident)
        self.base.changer(ident, statut="ignore")
        self.base.noter(ident, "Mis de côté")
        self.prevenir()

    def relancer(self, ident: int) -> None:
        self.base.changer(ident, statut="attente", doublon_de=None)
        self.reveil.set()
        self.prevenir()

    @staticmethod
    def _est_notre_copie(chemin: Path, attendue: str) -> bool:
        """Un fichier modifié par l'utilisateur n'est jamais déplacé ni supprimé."""
        try:
            return chemin.is_file() and empreinte(chemin) == attendue
        except OSError:
            return False

    @staticmethod
    def _retirer_dossiers_vides(dossier: Path, racine: Path) -> None:
        while dossier != racine and dossier.is_relative_to(racine):
            try:
                dossier.rmdir()  # échoue si le dossier contient quelque chose
            except OSError:
                return
            dossier = dossier.parent


# --------------------------------------------------------------------------- fonctions pures


def prochain_passage(f: dict, dernier: str | None, now: datetime | None = None) -> datetime | None:
    now = now or datetime.now()
    d = datetime.fromisoformat(dernier) if dernier else None
    if f["mode"] == "manuel":
        return None
    if f["mode"] in ("continu", "heure"):
        return d + timedelta(minutes=1 if f["mode"] == "continu" else 60) if d else now
    h, m = (int(x) for x in f.get("heure", "20:00").split(":"))
    if d is None:  # première installation : on commence tout de suite
        return now
    p = d.replace(hour=h, minute=m, second=0, microsecond=0)
    if f["mode"] == "semaine":
        p += timedelta(days=(int(f.get("jour", 0)) - p.weekday()) % 7)
    while p <= d:
        p += timedelta(days=7 if f["mode"] == "semaine" else 1)
    return p


def champs_pour_ia(champs: dict[str, regles.Champ], usage: str) -> list[str]:
    t = champs["type"].valeur
    utiles = [c for c in CHAMPS_BASE if c not in regles.MONTANTS or t != "courrier"]
    if usage == "toujours":
        return utiles
    doutes = {c for c, _ in regles.a_verifier(champs)}
    if "type" in doutes:
        # sans type sûr, tout ce qui est incertain est à revoir
        return ["type"] + [c for c in CHAMPS_BASE[1:] if champs[c].confiance < regles.SEUIL]
    if "total_ht" in doutes or "total_ttc" in doutes:
        doutes |= {"total_ht", "tva", "total_ttc"}
    if t == "courrier" and champs["objet"].valeur is None and doutes:
        doutes.add("objet")
    return [c for c in CHAMPS_BASE if c in doutes]


def fusionner(champs: dict[str, regles.Champ], reponse: dict, segments: list[dict]) -> None:
    """Une valeur de l'IA n'est acceptée que si elle est réellement écrite dans le document."""
    for c, v in reponse.items():
        if v in (None, ""):
            continue
        if c == "type":
            if v == champs[c].valeur or v != "autre":
                champs[c] = regles.Champ(v, 0.85)
            continue
        if c in ("date_document", "date_echeance"):
            v = regles.lire_date(str(v))
        elif c in regles.MONTANTS:
            v = regles.lire_montant(v)
        else:
            v = str(v).strip()[:120]
        if v in (None, ""):
            continue
        ou = regles.localiser(c, v, segments)
        zero = c in regles.MONTANTS and v == 0
        if ou or zero:
            champs[c] = regles.Champ(v, 0.9, ou)
        elif champs[c].valeur is None:
            champs[c] = regles.Champ(v, 0.4)  # proposée, mais à vérifier


def suivi_initial(d: dict) -> str | None:
    if d["type"] == "facture":
        texte = regles.sans_accent(d["texte"] or "").lower()
        payee = "acquitte" in texte or "facture payee" in texte or d["net_a_payer"] == 0
        return "payee" if payee else "a_payer"
    return "en_attente" if d["type"] == "devis" else None
