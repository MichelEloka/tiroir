"""La chaîne complète : repérer, lire, comprendre, vérifier, ranger."""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import shutil
import threading
import time
from collections import Counter
from datetime import datetime, timedelta
from itertools import islice
from pathlib import Path

from . import catalogue, courriels, dossiers, facturx, ia as mod_ia, nommage, recit, regles, regles_nom, resumes, systeme, textes
from .alertes import Alertes
from .base import Base, maintenant
from .categories import CHIFFREES, PAR_FORMAT
from .lecture import Lecteur
from .maj import MiseAJour
from .messagerie import Messagerie
from .passages import Passages
from .telechargement import Telechargement

IMAGES = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp"}
EXTENSIONS = {".pdf", *IMAGES, *textes.FORMATS}  # e-mails compris
CHAMPS_BASE = regles.CHAMPS
REPOS_LECTEUR = 20  # secondes avant d'arrêter le processus de lecture inactif
LOT_RESUMES = 8  # d'affilée, avant d'apprendre leur sens : le lecteur et l'IA ne sont jamais en mémoire ensemble
RESUMES_FRAIS = 20  # au-delà, les résumés attendent que l'ordinateur ne serve plus
PC_LIBRE, APRES_QUESTION = 180, 45  # secondes sans clavier ni souris ; secondes laissées à l'utilisateur après une réponse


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
        self.recolte = threading.Lock()  # un seul passage à la fois : sinon un fichier serait pris deux fois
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
        self.messagerie = Messagerie(self)
        self.alertes = Alertes(self)
        self.pc: dict | None = None  # mesuré une fois, à la première ouverture de la liste des modèles
        self.passage_force = False
        self.erreur = ""  # du dernier tour, notée une seule fois
        self.dus: list = []  # ce que le prochain passage doit prendre : « dossier », ou le numéro d'une règle
        self.prochain: datetime | None = None
        self.message_dossier = ""
        self.apprentissage = False
        self.resumes_voulus: list[int] = []  # demandés depuis une fiche : faits tout de suite
        self.pause_resumes = 0.0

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
        if not self.base.reglages()["veille"] and systeme.demarrage_auto():  # déjà demandé avec une version précédente
            self.base.regler(veille="oui")
        self.maj.demarrer()
        self.telechargement.reprendre()
        threading.Thread(target=self._boucle, name="tiroir", daemon=True).start()

    def arreter(self) -> None:
        self.fin.set()
        self.telechargement.arreter()
        self.maj.arreter()
        self.alertes.arreter()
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
            try:
                if self._tour():
                    continue
                self.erreur = ""
            except Exception as e:  # Tiroir veille sans fenêtre : une erreur imprévue ne doit pas arrêter la surveillance en silence
                if (erreur := f"Erreur, nouvel essai dans un instant : {type(e).__name__}: {e}"[:300]) != self.erreur:
                    self.erreur = erreur
                    with contextlib.suppress(Exception):
                        self.base.noter(None, erreur)
            self.reveil.wait(5 if self.lecteur.p else 10 if self.alertes.pages else 30)

    def _tour(self) -> bool:
        """Vrai s'il reste peut-être un document à lire."""
        if self._passage_du():
            self.analyser_dossier(None if self.passage_force else self.dus)
        if self._courrier_du():
            self.messagerie.relever()
        self.alertes.tour()
        if self._un_document():
            return True
        if self.lecteur.p and time.time() - self.lecteur.dernier > REPOS_LECTEUR:
            self.lecteur.arreter()
            self.prevenir()
        return False

    # ---- calendrier

    def _calendrier(self, r: dict) -> list[tuple[datetime, object]]:
        """Prochains passages : celui du dossier, et celui de chaque règle qui a sa propre fréquence."""
        res = [(prochain_passage(r["frequence"], r["dernier_passage"]), "dossier")]
        res += [(prochain_passage(x["frequence"], r["passages"].get(str(x["id"]))), x["id"]) for x in r["regles"] if x["actif"] and x["frequence"]]
        return sorted(((q, quoi) for q, quoi in res if q), key=lambda x: x[0])

    def _passage_du(self) -> bool:
        r = self.base.reglages()
        if not r["pret"]:
            self.prochain = None
            return False
        prevus = self._calendrier(r)
        self.prochain = prevus[0][0] if prevus else None
        self.dus = [quoi for q, quoi in prevus if datetime.now() >= q]
        return self.passage_force or bool(self.dus)

    def _courrier_du(self) -> bool:
        r = self.base.reglages()
        c = r["messagerie"]
        if not r["pret"] or not c["actif"]:
            return False
        quand = prochain_passage(c["frequence"], self.messagerie.essai or r["passages"].get("messagerie"))
        return quand is not None and datetime.now() >= quand

    def analyser_maintenant(self) -> None:
        self.passage_force = True
        self.reveil.set()

    def tout_analyser(self) -> None:
        """Dossiers et messagerie, tout de suite."""
        if self.base.reglages()["messagerie"]["actif"]:
            self.messagerie.relever()
        self.analyser_maintenant()

    def recalculer(self) -> None:
        r = self.base.reglages()
        prevus = self._calendrier(r) if r["pret"] else []
        self.prochain = prevus[0][0] if prevus else None
        self.reveil.set()
        self.prevenir()

    # ---- entrée des documents

    @staticmethod
    def recevable(nom: str, r: dict) -> bool:
        """Un format connu, ou un fichier quelconque visé par une règle."""
        return Path(nom).suffix.lower() in EXTENSIONS or regles_nom.pour_fichier(r["regles"], nom) is not None

    def _non_vus(self, r: dict, dus: list | None = None, dossier: Path | None = None):
        """Fichiers des dossiers d'entrée, ou de `dossier`, que Tiroir n'a pas encore pris en compte. `dus` : seulement ceux de ce passage.
        Chacun vient avec le dossier d'entrée où il se trouve."""
        for racine in [dossier] if dossier else dossiers.entrees(r):
            try:
                yield from self._non_vus_dans(racine, r, dus, partout=dossier is not None)
            except OSError:  # disque débranché, réseau coupé : les autres dossiers sont lus quand même
                continue

    def _non_vus_dans(self, racine: Path, r: dict, dus: list | None, partout: bool):
        sorties = [s.resolve() for s in dossiers.sorties(r)]
        for f in racine.rglob("*"):
            try:
                if f.name.startswith(("~$", ".")) or not self.recevable(f.name, r) or not f.is_file():
                    continue
                entree = dossiers.arrivee(f, r)
                if not partout and entree != racine:  # un dossier d'entrée dans un autre : pris une seule fois
                    continue
                if dus is not None:
                    regle = regles_nom.pour_fichier(r["regles"], f.name)
                    if (regle["id"] if regle and regle["frequence"] else "dossier") not in dus:
                        continue
                vrai = f.resolve()
                if any(vrai.is_relative_to(s) for s in sorties):
                    continue
                s = f.stat()
                vu = self.base.un("SELECT taille, modifie FROM vus WHERE chemin=?", str(f))
                if vu and (vu["taille"], vu["modifie"]) == (s.st_size, s.st_mtime) or self.base.un("SELECT 1 FROM documents WHERE sortie=? COLLATE NOCASE", str(f)):
                    continue  # déjà pris, ou copie rangée par Tiroir dans une sortie que l'utilisateur a retirée depuis
                yield f, s, entree
            except OSError:
                continue

    def nouveaux(self, maxi: int = 500, dossier: Path | None = None) -> int:
        """Nombre de fichiers qui attendent dans les dossiers d'entrée, ou dans `dossier`."""
        return sum(self.nouveaux_par_dossier(maxi, dossier).values())

    def nouveaux_par_dossier(self, maxi: int = 500, dossier: Path | None = None) -> Counter:
        r = self.base.reglages()
        return Counter(str(e) for _, _, e in islice(self._non_vus(r, dossier=dossier), maxi)) if r["pret"] else Counter()

    def analyser_dossier(self, dus: list | None = None) -> int:
        """`dus` : les passages arrivés à l'heure. Sans lui, tout est pris."""
        with self.recolte:
            return self._analyser_dossier(dus)

    def analyser_ailleurs(self, dossier: Path) -> int:
        """Un autre dossier, une seule fois et à la demande. Les fichiers y restent, comme dans un dossier d'entrée."""
        with self.recolte:
            nouveaux, _ = self._prendre(sorted(self._non_vus(self.base.reglages(), dossier=dossier), key=lambda x: x[0]))
        self.prevenir()
        return nouveaux

    def _analyser_dossier(self, dus: list | None) -> int:
        self.passage_force = False
        self.ia.adapter()
        r, quand = self.base.reglages(), maintenant()
        if dus is None or "dossier" in dus:
            self.base.regler(dernier_passage=quand)
        self.base.regler(passages={**r["passages"], **{str(x["id"]): quand for x in r["regles"] if dus is None or x["id"] in dus}})
        self.recalculer()
        fichiers = sorted(self._non_vus(r, dus), key=lambda x: x[0])
        perdus = [e for e in dossiers.entrees(r) if not e.is_dir()]
        self.message_dossier = (
            "" if not perdus else "Le dossier d'entrée est introuvable." if not r["autres"]
            else f"Le dossier d'entrée « {perdus[0].name} » est introuvable." if len(perdus) == 1
            else f"{len(perdus)} dossiers d'entrée sont introuvables : {', '.join(f'« {e.name} »' for e in perdus[:3])}{'…' if len(perdus) > 3 else '.'}")
        nouveaux, encore = self._prendre(fichiers)
        if encore:
            threading.Timer(4, self.analyser_maintenant).start()
        self.prevenir()
        return nouveaux

    def _prendre(self, fichiers: list) -> tuple[int, bool]:
        """Met ces fichiers en file d'attente. Renvoie leur nombre, et s'il en reste en cours d'écriture."""
        nouveaux, encore = 0, False
        for f, s, entree in fichiers:
            try:
                if time.time() - s.st_mtime < 3 or not s.st_size:  # le scanner est peut-être en train d'écrire
                    encore = True
                    continue
                self.recevoir(f, "dossier", dossier=entree and str(entree))
                self.base.ecrire("INSERT OR REPLACE INTO vus VALUES(?,?,?)", str(f), s.st_size, s.st_mtime)
                nouveaux += 1
            except OSError:
                continue
        return nouveaux, encore

    def recevoir(self, chemin: Path, source: str, nom: str | None = None, courriel: int | None = None, entier: bool = False, dossier: str | None = None) -> list[int]:
        """Met un fichier en file d'attente. Un e-mail est remplacé par ses pièces jointes ; `entier` : gardé tel quel. `dossier` : celui d'entrée."""
        nom = nom or chemin.name
        if chemin.suffix.lower() in courriels.EXTENSIONS and not entier:
            return self.recevoir_courriel(chemin, nom, source, dossier=dossier)
        e = empreinte(chemin)
        jumeau = self.base.un("SELECT id FROM documents WHERE empreinte=? AND statut NOT IN ('doublon','ignore') ORDER BY id LIMIT 1", e)
        ident = self.base.ajouter(
            empreinte=e, origine=nom, chemin=str(chemin), source=source, courriel=courriel,
            dossier=dossier, racine=str(dossiers.sortie_de({"dossier": dossier}, self.base.reglages())) if dossier else None,
            statut="doublon" if jumeau else "attente", doublon_de=jumeau["id"] if jumeau else None,
            date_fichier=datetime.fromtimestamp(chemin.stat().st_mtime).isoformat(timespec="seconds"),
        )
        if jumeau:
            self.base.noter(ident, "Fichier identique à un document déjà reçu : non copié")
        self.reveil.set()
        self.prevenir()
        return [ident]

    def recevoir_releve(self, fichier: Path, unique: str, texte: bool) -> list[int]:
        """E-mail copié depuis la messagerie. Il n'est gardé que s'il devient lui-même un document."""
        try:
            c = courriels.lire(fichier)
        except Exception:  # e-mail abîmé : montré dans « À vérifier », et il ne bloque pas les suivants
            c = courriels.Courriel("E-mail illisible")
            self._noter_courriel(c, unique or empreinte(fichier))
        nom = (nommage.nettoyer(c.objet, 80) or "E-mail") + fichier.suffix
        copie = self.deposer(nom, fichier.read_bytes(), c.date.timestamp() if c.date else None)
        idents = self.recevoir_courriel(copie, nom, "e-mail", texte, unique=unique)
        if not self.base.un("SELECT 1 FROM documents WHERE chemin=?", str(copie)):
            copie.unlink(missing_ok=True)
        return idents

    def recevoir_courriel(self, chemin: Path, nom: str, source: str, texte: bool = False, niveau: int = 0, unique: str = "", dossier: str | None = None) -> list[int]:
        """Chaque pièce jointe devient un document. L'e-mail lui-même aussi, s'il n'en a pas ou si `texte` est demandé."""
        try:
            c = courriels.lire(chemin)
        except Exception:  # e-mail abîmé : il apparaît dans « À vérifier » plutôt que de disparaître
            return self.recevoir(chemin, source, nom, entier=True, dossier=dossier)
        r, idents, quand = self.base.reglages(), [], c.date.timestamp() if c.date else None
        ref = self._noter_courriel(c, unique or c.cle or empreinte(chemin))
        for titre, donnees in c.pieces:
            titre = nommage.nettoyer(Path(titre.replace("\\", "/")).name, 120)
            genre = Path(titre).suffix.lower()
            if not self.recevable(titre, r) or genre in IMAGES and len(donnees) <= courriels.MINI:  # logos et icônes
                continue
            piece = self.deposer(titre, donnees, quand)
            if genre in courriels.EXTENSIONS and niveau < 3:  # e-mail transféré en pièce jointe
                idents += self.recevoir_courriel(piece, titre, "e-mail", texte, niveau + 1, dossier=dossier)
            else:
                idents += self.recevoir(piece, "e-mail", titre, ref, entier=True, dossier=dossier)
        for i in idents:
            self.base.noter(i, f"Pièce jointe de l'e-mail « {c.objet or nom} », envoyé par {c.nom or c.adresse or 'un expéditeur inconnu'}"[:300])
        if texte or not idents:
            idents += self.recevoir(chemin, source, nom, ref, entier=True, dossier=dossier)
        return idents

    def _noter_courriel(self, c: courriels.Courriel, cle: str) -> int:
        """Expéditeur, objet et date de l'e-mail : ils restent attachés à ses documents, et l'assistant les connaît."""
        deja = self.base.un("SELECT id FROM courriels WHERE cle=?", cle)
        return deja["id"] if deja else self.base.ecrire(
            "INSERT INTO courriels(cle,nom,adresse,objet,date) VALUES(?,?,?,?,?)", cle, c.nom, c.adresse, c.objet, c.date.isoformat() if c.date else None)

    def deposer(self, nom: str, donnees: bytes, modifie: float | None = None) -> Path:
        """Conserve un fichier importé à la main dans le dossier de l'application, avec sa date et son heure d'origine."""
        cible = nommage.chemin_libre(self.dossier / "imports", nommage.nettoyer(nom, 120) or "document")
        cible.write_bytes(donnees)
        if modifie and 0 < modifie <= time.time():
            os.utime(cible, (modifie, modifie))
        return cible

    # ---- file d'attente

    def _un_document(self) -> bool:
        d = self.base.un("SELECT id FROM documents WHERE replacer=1 LIMIT 1")
        if d:  # catégorie renommée ou supprimée, règle appliquée aux documents déjà rangés
            self._replacer(d["id"])
            return True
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
        return self._des_resumes()

    # ---- résumés : le travail le moins pressé

    def _a_resumer(self) -> int | None:
        """Le prochain document à résumer, s'il est temps. Les derniers arrivés d'abord ; les anciens, quand l'ordinateur ne sert pas."""
        if self.resumes_voulus:
            return self.resumes_voulus[0]
        if time.time() - self.ia.derniere_demande < APRES_QUESTION:
            return None
        d = self.base.un("SELECT id, recu FROM documents WHERE resume IS NULL AND statut IN ('classe','verifier') ORDER BY recu DESC, id DESC LIMIT 1")
        if not d:
            return None
        depuis = (datetime.now() - timedelta(hours=1)).isoformat(timespec="seconds")
        frais = self.base.un("SELECT COUNT(*) n FROM documents WHERE resume IS NULL AND statut IN ('classe','verifier') AND recu>=?", depuis)["n"]
        return d["id"] if 0 < frais <= RESUMES_FRAIS or systeme.inactivite() >= PC_LIBRE and systeme.sur_secteur() else None

    def _des_resumes(self) -> bool:
        """Quelques résumés d'affilée. S'interrompt dès qu'un document arrive ou qu'une question est posée."""
        if not self.ia.disponible() or not self.resumes_voulus and (not self.base.reglages()["ia"]["resumes"] or time.time() < self.pause_resumes):
            return False
        faits = 0
        while faits < LOT_RESUMES and not self.reveil.is_set() and not self.fin.is_set() and (ident := self._a_resumer()):
            d = self.base.document(ident)
            resume = ""
            if d and len(d["texte"].strip()) >= resumes.MINI:
                self.lecteur.arreter()
                try:
                    connu = recit.decrire(self.base, d) + "".join(f". {n} : c'est la personne qui l'a reçu" for n in self.base.reglages()["mes_noms"][:1])
                    resume = resumes.ecrire(self.ia, d["texte"], connu, d["total_ttc"] is not None)
                except mod_ia.IaCedee:
                    return True
                except mod_ia.IaIndisponible:  # plus assez de mémoire, modèle retiré : on réessaiera plus tard
                    self.resumes_voulus, self.pause_resumes = [], time.time() + 900
                    self.prevenir()
                    return faits > 0
            if d and self.base.un("SELECT 1 FROM documents WHERE id=? AND texte=?", ident, d["texte"]):  # ni supprimé ni relu entre-temps
                self.passages.resumer(ident, resume)
            if ident in self.resumes_voulus:
                self.resumes_voulus.remove(ident)
            faits += 1
            self.prevenir()
        return faits > 0

    def resumer(self, ident: int) -> None:
        """Demandé par l'utilisateur : avant tous les autres, même s'il y en a déjà un."""
        if ident not in self.resumes_voulus:
            self.resumes_voulus.append(ident)
        self.pause_resumes = 0.0
        self.reveil.set()

    def _un_lot_de_passages(self) -> bool:
        """Quand plus aucun document n'attend d'être lu : l'assistant apprend les textes."""
        self.lecteur.alleger()
        suite = self.passages.avancer()
        self.apprentissage = suite or self.apprentissage
        if self.apprentissage and not suite:
            self.apprentissage = False
            self.prevenir()
        return suite

    def _replacer(self, ident: int) -> None:
        self.base.changer(ident, replacer=0)
        try:
            self.ranger(ident, "Déplacé")
        except OSError as e:
            self.base.noter(ident, f"La copie rangée n'a pas pu être déplacée ({e.strerror or type(e).__name__})")
            self.base.indexer(ident)

    def _extraire(self, segments: list[dict]) -> dict[str, regles.Champ]:
        c = self.base.categories
        return regles.extraire(segments, self.base.connus(), self.base.reglages()["mes_noms"], c.reconnaitre(), c.apprises())

    def _lire(self, ident: int) -> None:
        self.base.changer(ident, statut="lecture")
        self.prevenir()
        d = self.base.document(ident)
        if Path(d["chemin"]).suffix.lower() not in EXTENSIONS:  # visé par une règle : renommé sans être ouvert
            self.base.changer(ident, segments="[]", texte="", methode=None, pages=0, apercus=0, duree_ms=0, avec_ia=0)
            self._conclure(ident, {c: regles.Champ() for c in CHAMPS_BASE}, ia_possible=False)
            return
        rep = self.lecteur.lire(Path(d["chemin"]), self.dossier / "apercus" / str(ident), self.coeurs())
        if not rep["ok"]:
            raison = rep["erreur"].removeprefix("Illisible: ") if rep["erreur"].startswith("Illisible: ") else ""
            self.base.changer(ident, statut="erreur", doutes=json.dumps([["fichier", f"Ce fichier ne peut pas être lu : {raison}" if raison else "Ce fichier est illisible ou abîmé"]], ensure_ascii=False), traite=maintenant())
            self.base.noter(ident, f"Lecture impossible : {rep['erreur']}")
            self.prevenir()
            return
        segments = rep["segments"]
        champs = facturx.lire(rep["facturx"]) if rep["facturx"] else None
        methode = "facturx" if champs else rep["methode"]
        champs = champs or self._extraire(segments)
        self.base.changer(
            ident, segments=json.dumps(segments, ensure_ascii=False), texte=regles.en_texte(segments), methode=methode,
            pages=rep["pages"], apercus=rep["apercus"], duree_ms=rep["ms"], avec_ia=0, resume=None,
        )
        self.passages.ranger(ident)
        self._conclure(ident, champs, ia_possible=methode != "facturx")

    def _completer(self, ident: int) -> None:
        """L'IA ne répond que sur les champs douteux, et chaque réponse est contrôlée dans le document."""
        self.base.changer(ident, statut="ia")
        self.prevenir()
        d, r = self.base.document(ident), self.base.reglages()
        segments, debut = json.loads(d["segments"]), time.perf_counter()
        champs = self._extraire(segments)
        voulus = champs_pour_ia(champs, r["ia"]["usage"], bool(regles.montants_de(d["texte"])))
        categories = [c["nom"] for c in self.base.categories.toutes().values()]
        try:
            rep = mod_ia.extraire(self.ia, d["texte"], voulus, r["mes_noms"], categories) if voulus else {}
        except mod_ia.IaIndisponible as e:
            self.base.noter(ident, str(e))
            self._conclure(ident, champs, ia_possible=False)
            return
        if rep.get("type"):
            avant = set(self.base.categories.toutes())
            rep["type"] = self.base.categories.adopter(rep["type"], inedite=not catalogue.fragile(r["ia"]["modele"]))
            if rep["type"] and rep["type"] not in avant:
                self.base.noter(ident, f"Nouvelle catégorie proposée par l'IA : {self.base.categories.toutes()[rep['type']]['pluriel']}")
        fusionner(champs, rep, segments)
        self.base.changer(ident, avec_ia=1, duree_ms=d["duree_ms"] + round((time.perf_counter() - debut) * 1000))
        self._conclure(ident, champs, ia_possible=False)

    def _regle(self, d: dict, champs: dict[str, regles.Champ], r: dict) -> dict | None:
        """Règle de l'utilisateur qui s'applique, avec la catégorie qu'elle impose."""
        regle = regles_nom.choisir(r["regles"], {**d, **{c: v.valeur for c, v in champs.items()}})
        if regle and regle["categorie"]:
            champs["type"] = regles.Champ(regle["categorie"], 1.0)
        if regle and Path(d["chemin"]).suffix.lower() not in EXTENSIONS:  # fichier que Tiroir ne lit pas : il n'y a rien à vérifier
            return {**regle, "direct": True}
        return regle

    @staticmethod
    def _par_format(d: dict, champs: dict[str, regles.Champ]) -> None:
        """Une présentation, un tableau ou un e-mail se reconnaît à son format : l'IA n'a pas à s'en mêler."""
        t, defaut = champs["type"], PAR_FORMAT.get(Path(d["origine"]).suffix.lower())
        if defaut and (t.valeur in (None, "autre") or t.confiance < regles.SEUIL or defaut == "e-mail" and t.valeur == "courrier"):
            champs["type"] = regles.Champ(defaut, 0.8, t.segments if t.valeur == defaut else [])

    def _completer_seul(self, d: dict, champs: dict[str, regles.Champ], regle: dict | None) -> None:
        """Sans IA, ou après elle : la date du fichier remplace celle que le texte ne donne pas."""
        if regle and regle["direct"] and champs["type"].valeur is None:
            champs["type"] = regles.Champ("autre", 1.0)
        nouvelle = champs["type"].valeur not in self.base.categories.toutes()
        champs["type"].valeur = self.base.categories.assurer(champs["type"].valeur)
        if nouvelle and champs["type"].valeur:
            self.base.noter(d["id"], f"Nouvelle catégorie : {self.base.categories.toutes()[champs['type'].valeur]['pluriel']}")
        regles.epurer(champs)
        mail = self.base.un("SELECT nom, adresse, date FROM courriels WHERE id=?", d["courriel"]) if Path(d["origine"]).suffix.lower() in courriels.EXTENSIONS else None
        if mail:  # exact : lu dans l'en-tête du message
            champs["emetteur"] = regles.Champ(mail["nom"] or mail["adresse"] or None, 0.95)
            champs["date_document"] = regles.Champ(mail["date"] and mail["date"][:10], 0.95)
        t = champs["type"]
        if champs["date_document"].valeur is None and d["date_fichier"] and (t.valeur not in (None, *regles.TYPES) or t.valeur == "autre" and t.confiance == 1):
            champs["date_document"] = regles.Champ(d["date_fichier"][:10], 0.75)
            self.base.noter(d["id"], "Date du fichier utilisée, faute de date sûre dans le texte")

    def _conclure(self, ident: int, champs: dict[str, regles.Champ], ia_possible: bool) -> None:
        d, r = self.base.document(ident), self.base.reglages()
        self._par_format(d, champs)
        regle = self._regle(d, champs, r)
        doutes = regles.a_verifier(champs)
        if ia_possible and self.ia.disponible() and (doutes or r["ia"]["usage"] == "toujours"):
            statut = "attente_ia"
            champs["type"].valeur = champs["type"].valeur if champs["type"].valeur in self.base.categories.toutes() else None
        else:
            self._completer_seul(d, champs, regle)
            regle = self._regle(d, champs, r)
            doutes = [] if regle and regle["direct"] else regles.a_verifier(champs)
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
        if statut != "attente_ia" and not d["traite"]:  # pas une relecture
            self.alertes.arrivee(ident)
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

    def nommer(self, d: dict, r: dict | None = None) -> tuple[str, Path, dict | None]:
        """Nom, sous-dossier et règle appliquée."""
        r = r or self.base.reglages()
        regle, categories = regles_nom.choisir(r["regles"], d), self.base.categories.toutes()
        modele = regle["modele"] if regle and regle["modele"] else r["modele"]
        genre = Path(d["chemin"]).suffix if d.get("chemin") else ""
        return nommage.nom_fichier(d, modele, genre or Path(d["origine"]).suffix, d["origine"], categories), nommage.sous_dossier(d, modele, categories), regle

    def ranger(self, ident: int, action: str) -> Path:
        with self.rangement:
            d, r = self.base.document(ident), self.base.reglages()
            racine, ancien = dossiers.sortie_de(d, r), Path(d["sortie"]) if d["sortie"] else None
            nom, sous, regle = self.nommer(d, r)
            dossier = racine / sous
            if ancien and ancien.exists() and ancien.parent == dossier and re.fullmatch(re.escape(Path(nom).stem) + r"(?: \(\d+\))?", ancien.stem) and ancien.suffix == Path(nom).suffix:
                cible = ancien  # déjà bien placé, avec ou sans « (2) »
            else:
                dossier.mkdir(parents=True, exist_ok=True)
                cible = nommage.chemin_libre(dossier, nom)
                if ancien and self._est_notre_copie(ancien, d["empreinte"]):
                    shutil.move(ancien, cible)
                    self._retirer_dossiers_vides(ancien.parent, Path(d["racine"] or racine))
                else:
                    shutil.copy2(d["chemin"], cible)
            suivi = d["suivi"] or suivi_initial(d)
            self.base.changer(ident, statut="classe", sortie=str(cible), racine=str(racine), suivi=suivi, doutes="[]", traite=maintenant(), regle=regle and regle["id"], replacer=0)
            if action != "Déplacé" or cible != ancien:
                self.base.noter(ident, f"{action} : {cible.name}" + (f" (règle « {regle['nom']} »)" if regle and regle["modele"] else ""))
        self.base.indexer(ident)
        self.prevenir()
        return cible

    def valider(self, ident: int, valeurs: dict) -> None:
        """Valeurs confirmées par l'utilisateur. Tiroir retient l'expéditeur pour la prochaine fois."""
        d = self.base.document(ident)
        autre_type = valeurs.get("type", d["type"]) != d["type"]
        self.base.changer(ident, **valeurs, **({"suivi": None} if autre_type else {}))
        try:
            self.ranger(ident, "Validé" if d["statut"] != "classe" else "Corrigé")
        except OSError:  # la base et le disque doivent dire la même chose
            self.base.changer(ident, suivi=d["suivi"], **{c: d[c] for c in valeurs})
            raise
        self.alertes.corrigee(ident)
        if autre_type or any(c == "type" for c, _ in json.loads(d["doutes"])):
            self._apprendre_titre(ident)
        self.apprendre(ident)

    def deplacer(self, idents: list[int], type_doc: str) -> dict[str, int]:
        """Change la catégorie de plusieurs documents : la copie, l'index, l'assistant et les prochains documents semblables suivent."""
        faits = attente = 0
        for i in idents:
            d = self.base.document(i)
            if not d or d["statut"] not in ("classe", "verifier"):
                continue
            hors_sujet = {"type", ""} | (set() if type_doc in regles.TYPES else {"date_document", "emetteur", "numero", "total_ht", "total_ttc", "date_echeance"})
            doutes = json.loads(d["doutes"]) if d["statut"] == "verifier" else []
            restent = [x for x in doutes if x[0] not in hors_sujet]
            incertains = {x[0]: None for x in doutes if x[0] in hors_sujet and x[0] not in ("type", "")}  # hors des factures et courriers, on ne garde que ce qui est sûr
            if restent:  # il manque encore une information
                self.base.changer(i, type=type_doc, suivi=None, doutes=json.dumps(restent, ensure_ascii=False))
                self._apprendre_titre(i)
                self.base.indexer(i)
                attente += 1
            elif d["type"] != type_doc or d["statut"] != "classe":
                self.valider(i, {**incertains, "type": type_doc})
                faits += 1
        self.prevenir()
        return {"deplaces": faits, "a_verifier": attente}

    def _apprendre_titre(self, ident: int) -> None:
        """Un document au même titre ira au même endroit. « Facture » ou « Contrat » tout court ne prouve rien."""
        d = self.base.document(ident)
        titre = regles.titre_de(regles.Page(json.loads(d["segments"])), d["emetteur"] or "")
        k = regles.cle_titre(titre[1]) if titre else ""
        connus = {regles.cle(n) for c in self.base.categories.toutes().values() for n in (c["nom"], c["pluriel"])}
        if k and k not in connus and not (" " not in k and any(m.fullmatch(k) for _, m in self.base.categories.reconnaitre())):
            self.base.categories.apprendre(k, d["type"])

    def changer_categorie(self, c: str, vers: str | None = None, nom: str = "") -> int:
        """Renomme une catégorie, ou la supprime en confiant ses documents à une autre. Renvoie le nombre de documents concernés."""
        if vers is None:
            self.base.categories.renommer(c, nom)
        else:
            self.base.categories.supprimer(c, vers)
            self.base.regler(regles=regles_nom.remplacer_categorie(self.base.reglages()["regles"], c, vers))
        ids = [d["id"] for d in self.base.lire("SELECT id FROM documents WHERE type=?", c)]
        with self.base.transaction():
            self.base.ecrire("UPDATE documents SET replacer=1 WHERE type=? AND statut='classe'", c)
            if vers is not None:
                self.base.ecrire("UPDATE documents SET type=?, suivi=NULL WHERE type=?", vers, c)
                self.base.ecrire("UPDATE conversations SET sujet=? WHERE sujet=?", vers, c)
            for i in ids:
                self.base.indexer(i)
        self.reveil.set()
        self.prevenir()
        return len(ids)

    def appliquer_regles(self, idents: list[int]) -> None:
        """Renomme aussi des documents déjà rangés."""
        with self.base.transaction():
            for i in idents:
                self.base.ecrire("UPDATE documents SET replacer=1 WHERE id=? AND statut='classe'", i)
        self.reveil.set()

    def oublier(self, ident: int) -> None:
        """Efface tout ce que Tiroir sait d'un document : copie rangée, texte, passages, aperçus. L'original reste en place."""
        d = self.base.document(ident)
        self.annuler(ident)
        with self.base.transaction():
            self.base.ecrire("DELETE FROM passages_mots WHERE rowid IN (SELECT id FROM passages WHERE document=?)", ident)
            for ou in ("passages WHERE document", "recherche WHERE rowid", "journal WHERE document", "documents WHERE id"):
                self.base.ecrire(f"DELETE FROM {ou}=?", ident)
            self.base.ecrire("UPDATE documents SET doublon_de=NULL WHERE doublon_de=?", ident)
        for f in [*(self.dossier / "apercus").glob(f"{ident}-*.jpg"), Path(d["chemin"])]:
            if f.parent != self.dossier / "imports" or not self.base.un("SELECT 1 FROM documents WHERE chemin=?", str(f)):
                if f.is_relative_to(self.dossier):  # jamais un fichier de l'utilisateur
                    f.unlink(missing_ok=True)
        self.prevenir()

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
                    self._retirer_dossiers_vides(copie.parent, Path(d["racine"]) if d["racine"] else dossiers.sortie_de(d, self.base.reglages()))
            self.base.changer(ident, statut="verifier", sortie=None, doutes=json.dumps([["", "Classement annulé"]], ensure_ascii=False))
            self.base.noter(ident, "Classement annulé")
        self.base.indexer(ident)
        self.alertes.vues(ident)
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


def champs_pour_ia(champs: dict[str, regles.Champ], usage: str, argent: bool = True) -> list[str]:
    """`argent` : le document contient des montants. Sinon, l'IA n'a pas à les chercher."""
    t = champs["type"].valeur
    chiffres = {*regles.MONTANTS, "date_echeance"}
    utiles = [c for c in CHAMPS_BASE if c not in chiffres or t in CHIFFREES or (argent and t in (None, "autre"))]
    if usage == "toujours":
        return utiles
    doutes = {c for c, _ in regles.a_verifier(champs)}
    if "type" in doutes:
        # sans type sûr, tout ce qui est incertain est à revoir
        return ["type"] + [c for c in CHAMPS_BASE[1:] if champs[c].confiance < regles.SEUIL and (argent or c not in chiffres)]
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
            champs[c] = regles.Champ(v, 0.5 if c == "date_document" and regles.date_citee(v, segments) else 0.9, ou)
        elif champs[c].valeur is None:
            champs[c] = regles.Champ(v, 0.4)  # proposée, mais à vérifier


def suivi_initial(d: dict) -> str | None:
    if d["type"] == "facture":
        texte = regles.sans_accent(d["texte"] or "").lower()
        payee = "acquitte" in texte or "facture payee" in texte or d["net_a_payer"] == 0
        return "payee" if payee else "a_payer"
    return "en_attente" if d["type"] == "devis" else None
