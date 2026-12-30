"""Serveur local de l'interface. Il n'écoute que sur 127.0.0.1."""

from __future__ import annotations

import hmac
import json
import mimetypes
import os
import re
import threading
import time
from datetime import date
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlsplit

from . import __version__, assistant, catalogue, dossiers, messagerie, nommage, partage, regles, regles_nom, resumes, systeme, tableau, tableur
from .base import maintenant
from .telechargement import Refuse
from .traitement import Tiroir

WEB = Path(__file__).with_name("web")
MAX_IMPORT = 60 * 1024 * 1024
BEAUCOUP = 100  # fichiers trouvés dans un dossier choisi à la main : au-delà, Tiroir demande confirmation
DOSSIERS = {"entree", "sortie", "principale", "autres"}  # l'un peut en changer un autre : ils s'enregistrent ensemble
SUIVIS = {"facture": ("a_payer", "payee"), "devis": ("en_attente", "accepte", "refuse")}
CSP = "default-src 'self'; img-src 'self' blob: data:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("font/woff2", ".woff2")


class Refus(Exception):
    def __init__(self, code: int, message: str):
        self.code, self.message = code, message


class Fichier:
    def __init__(self, chemin: Path, nom: str | None = None):
        self.chemin, self.nom = chemin, nom


class Donnees:
    def __init__(self, contenu: bytes, genre: str, nom: str):
        self.contenu, self.genre, self.nom = contenu, genre, nom


class Flux:
    def __init__(self, evenements):
        self.evenements = evenements


# --------------------------------------------------------------------------- actions


def nuage(chemin: str) -> str:
    """Nom du service en ligne qui synchronise ce dossier, s'il y en a un."""
    if not chemin:
        return ""
    bas = str(Path(chemin)).lower()
    for v in ("OneDrive", "OneDriveCommercial", "OneDriveConsumer"):
        if os.environ.get(v) and bas.startswith(os.environ[v].lower()):
            return "OneDrive"
    for marque in ("OneDrive", "Dropbox", "Google Drive", "Mon Drive", "iCloudDrive", "kDrive"):
        if any(p.startswith(marque.lower()) for p in Path(bas).parts):
            return marque
    return ""


class Actions:
    def __init__(self, t: Tiroir, quitter):
        self.t, self.quitter_service = t, quitter
        t.alertes.quitter = quitter
        self.ecriture = threading.Lock()  # un seul changement de réglages à la fois

    # ---- état général

    def etat(self, req) -> dict:
        b, t = self.t.base, self.t
        r = b.reglages()
        n = {x["statut"]: x["n"] for x in b.lire("SELECT statut, COUNT(*) n FROM documents GROUP BY statut")}
        en_cours = b.lire("SELECT id, origine, statut, source FROM documents WHERE statut IN ('lecture','ia','attente','attente_ia') ORDER BY statut NOT IN ('lecture','ia'), id LIMIT 6")
        maison = Path.home() / "Tiroir"
        ia = t.ia.etat()
        m = systeme.memoire()
        return {
            "version": __version__, "pret": r["pret"], "reglages": r,
            "compte": {"verifier": n.get("verifier", 0) + n.get("erreur", 0), "classe": n.get("classe", 0), "doublon": n.get("doublon", 0),
                       "file": sum(n.get(s, 0) for s in ("attente", "lecture", "attente_ia", "ia"))},
            "en_cours": en_cours, "passages": t.passages.etat(), "ia": ia, "modeles_dossier": str(t.dossier / "modeles"), "telechargement": t.telechargement.etat(),
            "maj": t.maj.etat(), "nouveautes": t.maj.nouveautes(), "categories": list(b.categories.toutes().values()), "messagerie": t.messagerie.etat(),
            "prochain": t.prochain.isoformat(timespec="minutes") if t.prochain else None, "message": t.message_dossier,
            "memoire": {**m, "service": systeme.memoire_service(), "lecture": t.lecteur.memoire(), "ia": ia["memoire"]},
            "coeurs": {"utilises": t.coeurs(), "conseilles": systeme.coeurs_conseilles(), "total": systeme.psutil.cpu_count(logical=False) or 1},
            "nuage": {"entree": nuage(r["entree"]), "sortie": nuage(r["sortie"]), "principale": nuage(r["principale"]), "autres": [{x: nuage(a[x]) for x in ("entree", "sortie")} for a in r["autres"]]},
            "proposes": {"entree": str(maison / "À classer"), "sortie": str(maison / "Classés")},
            "echeances": tableau.echeances(b, r["alerte_jours"]) if r["pret"] else [],
            "alertes": t.alertes.etat(), "veille": {"choix": r["veille"], "demarre": systeme.demarrage_auto()},
        }

    def evenements(self, req) -> Flux:
        def suite():
            vu = -1
            self.t.alertes.page(ouverte=True)
            try:
                while not self.t.fin.is_set():
                    with self.t.signal:
                        change = self.t.signal.wait_for(lambda: self.t.version != vu, timeout=25)
                        vu = self.t.version
                    yield f"data: {vu}\n\n" if change else ": \n\n"
                    time.sleep(0.2)  # regroupe les rafales
            finally:
                self.t.alertes.page(ouverte=False)

        return Flux(suite())

    # ---- documents

    @staticmethod
    def _filtres(q: dict) -> dict:
        f = {c: q[c] for c in ("q", "type", "statut", "suivi", "emetteur", "source", "du", "au", "tri", "retard") if q.get(c)}
        for c in ("recu", "fichier"):  # la liste ouverte depuis une réponse de l'assistant
            if q.get(f"{c}_du") and q.get(f"{c}_au"):
                f |= {f"{c}_du": q[f"{c}_du"], f"{c}_au": q[f"{c}_au"]}
        return f

    def documents(self, req) -> dict:
        f = self._filtres(req.q)
        res = tableau.lister(self.t.base, f, min(int(req.q.get("limite", 50)), 200), int(req.q.get("debut", 0)))
        if f.get("q"):
            res["extraits"] = tableau.extraits(self.t.base, f["q"], [d["id"] for d in res["documents"]])
        return res

    def proches(self, req) -> dict:
        """Recherche par le sens, quand aucun document ne contient les mots tapés."""
        q = req.q.get("q", "")[:300]
        sources, passages, _ = assistant.par_le_sens(self.t.base, self.t.passages.chercher(q))
        return {"documents": sources, "extraits": self.t.passages.extraits(q, passages)}

    def classement(self, req) -> dict:
        return tableau.classement(self.t.base, self._filtres(req.q))

    def _doc(self, ident: str) -> dict:
        d = self.t.base.document(int(ident))
        if not d:
            raise Refus(404, "Ce document n'existe plus.")
        return d

    def document(self, req, ident) -> dict:
        d = self._doc(ident)
        d["segments"], d["sources"], d["doutes"] = (json.loads(d[c]) for c in ("segments", "sources", "doutes"))
        d["journal"] = self.t.base.lire("SELECT quand, action FROM journal WHERE document=? ORDER BY id DESC LIMIT 12", d["id"])
        d["original_present"] = Path(d["chemin"]).exists()
        d["conversations"] = self.t.passages.conversations.lister(document=d["id"], limite=6)
        d["mail"] = self.t.base.un("SELECT nom, adresse, objet, date FROM courriels WHERE id=?", d["courriel"])
        d["regle_nom"] = next((x["nom"] for x in self.t.base.reglages()["regles"] if x["id"] == d["regle"]), None)
        d["resume_demande"] = d["id"] in self.t.resumes_voulus
        d.pop("empreinte")
        return d

    def resumer(self, req, ident) -> dict:
        d = self._doc(ident)
        if d["statut"] not in ("classe", "verifier"):
            raise Refus(409, "Ce document n'est pas encore lu.")
        if len(d["texte"].strip()) < resumes.MINI:
            raise Refus(409, "Ce document contient trop peu de texte pour être résumé.")
        if not self.t.ia.disponible():
            raise Refus(409, "Le résumé est écrit par l'IA locale. Connectez-la dans les réglages.")
        self.t.resumer(d["id"])
        return {}

    def _champs(self, corps: dict) -> dict:
        res = {}
        for c, v in corps.items():
            if c not in regles.CHAMPS:
                raise Refus(400, f"Champ inconnu : {c}")
            if v in (None, ""):
                res[c] = None
            elif c == "type":
                if v not in self.t.base.categories.toutes():
                    raise Refus(400, "Cette catégorie n'existe plus.")
                res[c] = v
            elif c.startswith("date_"):
                try:
                    res[c] = date.fromisoformat(str(v)).isoformat()
                except ValueError:
                    raise Refus(400, "Cette date n'est pas valide.") from None
            elif c in regles.MONTANTS:
                res[c] = regles.lire_montant(v)
                if res[c] is None:
                    raise Refus(400, "Ce montant n'est pas valide.")
            else:
                res[c] = str(v).strip()[:200]
        if "type" in res and not res["type"]:
            raise Refus(400, "Choisissez une catégorie.")
        return res

    def valider(self, req, ident) -> dict:
        d = self._doc(ident)
        if d["statut"] in ("lecture", "ia", "attente"):
            raise Refus(409, "Ce document est en cours de lecture.")
        valeurs = self._champs(req.json())
        try:
            self.t.valider(d["id"], valeurs)
        except FileNotFoundError:
            raise Refus(409, "Le fichier d'origine a été déplacé : la copie n'a pas pu être faite.") from None
        except OSError as e:
            raise Refus(409, f"Le dossier de sortie est inaccessible ({e.strerror}).") from None
        return self.document(req, ident)

    def suivi(self, req, ident) -> dict:
        d, v = self._doc(ident), req.json().get("suivi")
        if v not in SUIVIS.get(d["type"], ()):
            raise Refus(400, "Ce suivi ne convient pas à ce document.")
        self.t.base.changer(d["id"], suivi=v)
        self.t.base.noter(d["id"], f"Suivi : {tableur.SUIVIS[v].lower()}")
        self.t.alertes.vues(d["id"])
        self.t.prevenir()
        return self.document(req, ident)

    def annuler(self, req, ident) -> dict:
        self.t.annuler(self._doc(ident)["id"])
        return self.document(req, ident)

    def ignorer(self, req, ident) -> dict:
        self.t.ignorer(self._doc(ident)["id"])
        return {}

    def relancer(self, req, ident) -> dict:
        d = self._doc(ident)
        if d["statut"] in ("classe", "lecture", "ia"):
            raise Refus(409, "Ce document est déjà classé ou en cours.")
        self.t.relancer(d["id"])
        return {}

    def _fichier(self, ident: str) -> Path:
        d = self._doc(ident)
        for c in (d["sortie"], d["chemin"]):
            if c and Path(c).is_file():
                return Path(c)
        raise Refus(404, "Le fichier a été déplacé ou supprimé.")

    def ouvrir(self, req, ident) -> dict:
        systeme.ouvrir(self._fichier(ident))
        self.t.alertes.vues(int(ident))
        return {}

    def montrer(self, req, ident) -> dict:
        """Ouvre le dossier du document : celui où Tiroir l'a rangé, ou celui de l'original."""
        if req.json().get("original") is True:
            f = Path(self._doc(ident)["chemin"])
            if not f.is_file():
                raise Refus(404, "Le fichier d'origine a été déplacé ou supprimé.")
            systeme.montrer(f)
        else:
            systeme.montrer(self._fichier(ident))
        return {}

    def fichier(self, req, ident) -> Fichier:
        f = self._fichier(ident)
        return Fichier(f, f.name)

    def apercu(self, req, ident, page) -> Fichier:
        return Fichier(self.t.dossier / "apercus" / f"{int(ident)}-{int(page)}.jpg")

    def exporter(self, req) -> Donnees:
        docs = tableau.lister(self.t.base, {"tri": "date", **self._filtres(req.q)}, 100_000)["documents"]
        return Donnees(
            tableur.exporter(docs, {c: x["nom"] for c, x in self.t.base.categories.toutes().items()}), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", f"Tiroir_{date.today().isoformat()}.xlsx"
        )

    def importer(self, req) -> dict:
        nom = Path(req.q.get("nom", "").replace("\\", "/")).name
        if not self.t.recevable(nom, self.t.base.reglages()):
            raise Refus(415, f"« {nom} » : Tiroir ne sait pas lire ce format. Une règle (Réglages > Règles) peut quand même le renommer et le ranger.")
        donnees = req.corps(MAX_IMPORT)
        if not donnees:
            raise Refus(400, f"« {nom} » est vide.")
        source = "assistant" if req.q.get("source") == "assistant" else "depot"
        modifie = req.q.get("modifie", "")
        chemin = self.t.deposer(nom, donnees, int(modifie) / 1000 if modifie.isdecimal() else None)
        return {"documents": self.t.recevoir(chemin, source, nom)}

    # ---- catégories

    def _choisis(self, corps: dict) -> list[int]:
        idents = [int(i) for i in corps.get("documents") or []][:1000]
        if not idents:
            raise Refus(400, "Choisissez au moins un document.")
        occupes = self.t.base.un(f"SELECT COUNT(*) n FROM documents WHERE statut IN ('lecture','ia') AND id IN ({','.join('?' * len(idents))})", *idents)
        if occupes["n"]:
            raise Refus(409, "Un de ces documents est en cours de lecture. Réessayez dans un instant.")
        return idents

    def deplacer(self, req) -> dict:
        """Vers une catégorie existante, ou une nouvelle créée au passage."""
        c = req.json()
        idents, categories = self._choisis(c), self.t.base.categories
        try:
            vers = categories.creer(c["nouvelle"]) if c.get("nouvelle") else c.get("type")
        except ValueError as e:
            raise Refus(400, str(e)) from None
        if vers not in categories.toutes():
            raise Refus(400, "Cette catégorie n'existe plus.")
        try:
            return {**self.t.deplacer(idents, vers), "type": vers}
        except FileNotFoundError:
            raise Refus(409, "Un fichier d'origine a été déplacé : sa copie n'a pas pu être faite.") from None
        except OSError as e:
            raise Refus(409, f"Le dossier de sortie est inaccessible ({e.strerror}).") from None

    def oublier(self, req) -> dict:
        idents = self._choisis(req.json())
        for i in idents:
            if self.t.base.document(i):
                self.t.oublier(i)
        return {"oublies": len(idents)}

    def creer_categorie(self, req) -> dict:
        try:
            cle = self.t.base.categories.creer(str(req.json().get("nom") or ""))
        except ValueError as e:
            raise Refus(400, str(e)) from None
        self.t.prevenir()
        return {"cle": cle}

    def changer_categorie(self, req, cle) -> dict:
        """Avec POST : un nouveau nom. Avec DELETE : ses documents vont dans la catégorie « vers »."""
        try:
            n = self.t.changer_categorie(cle, req.q.get("vers", "autre")) if req.command == "DELETE" else self.t.changer_categorie(cle, None, str(req.json().get("nom") or ""))
        except ValueError as e:
            raise Refus(400, str(e)) from None
        return {"documents": n}

    # ---- règles de nom

    def _regles(self, regles_: object) -> list[dict]:
        try:
            return regles_nom.verifier(regles_, self.t.base.categories.toutes())
        except (ValueError, TypeError, AttributeError) as e:
            raise Refus(400, str(e) if isinstance(e, ValueError) else "Règle illisible.") from None

    def regles(self, req) -> dict:
        corps = req.json()
        with self.ecriture:
            return {"regles": self._poser_regles(self._regles(corps.get("regles")))}

    def _poser_regles(self, nouvelles: list[dict]) -> list[dict]:
        r = self.t.base.reglages()
        avant, passages = {x["id"]: x["frequence"] for x in r["regles"]}, dict(r["passages"])
        for x in nouvelles:
            if x["frequence"] and x["frequence"] != avant.get(x["id"]):  # « chaque lundi » commence lundi, pas tout de suite
                passages[str(x["id"])] = maintenant()
        self.t.base.regler(regles=nouvelles, passages=passages)
        self.t.recalculer()
        return nouvelles

    def essayer_regle(self, req) -> dict:
        """Ce que la règle ferait, sans rien toucher : fichiers qui attendent et documents déjà rangés."""
        regle, r = {**self._regles([req.json().get("regle")])[0], "actif": True}, self.t.base.reglages()
        seule = {**r, "regles": [regle]}
        attente = [f for f, *_ in self.t._non_vus(seule) if regles_nom.sur_fichier(regle) and regles_nom.pour_fichier([regle], f.name)] if r["pret"] else []
        ranges = [d for d in self.t.base.lire("SELECT * FROM documents WHERE statut='classe' ORDER BY id DESC LIMIT 5000") if regles_nom.convient(regle, d)]
        exemples = []
        for d in ranges[:3]:
            nom, dossier, _ = self.t.nommer({**d, "type": regle["categorie"] or d["type"]}, {**seule, "regles": [regle]})
            exemples.append({"avant": d["origine"], "nom": nom, "dossier": str(dossier)})
        return {"attente": len(attente), "fichiers": [f.name for f in attente[:3]], "ranges": len(ranges), "exemples": exemples}

    def appliquer_regle(self, req, ident) -> dict:
        regle = next((x for x in self.t.base.reglages()["regles"] if x["id"] == int(ident)), None)
        if not regle:
            raise Refus(404, "Cette règle n'existe plus.")
        ids = [d["id"] for d in self.t.base.lire("SELECT id, origine, type, emetteur, texte FROM documents WHERE statut='classe'") if regles_nom.convient(regle, d)]
        if regle["categorie"]:
            self.t.deplacer(ids, regle["categorie"])
        self.t.appliquer_regles(ids)
        return {"documents": len(ids)}

    # ---- messagerie

    def messagerie(self, req) -> dict:
        if req.command == "PUT":
            corps = req.json()
            with self.ecriture:
                c = self.t.base.reglages()["messagerie"]
                if set(corps) - set(c):
                    raise Refus(400, "Réglage de messagerie inconnu.")
                nouveau = self._messagerie_sure({**c, **corps})
                if nouveau["actif"] and nouveau["client"] not in [x["id"] for x in messagerie.clients() if x["utilisable"]]:
                    raise Refus(400, "Cette messagerie n'est pas sur cet ordinateur.")
                self._poser_messagerie(nouveau, c)
        return {"clients": messagerie.clients(), "reglages": self.t.base.reglages()["messagerie"], "etat": self.t.messagerie.etat()}

    @staticmethod
    def _messagerie_sure(m: dict) -> dict:
        try:
            m = {**m, "filtres": messagerie.verifier_filtres(m["filtres"], m["surveiller"]), "frequence": regles_nom.verifier_frequence(m["frequence"])}
        except ValueError as e:
            raise Refus(400, str(e)) from None
        return {**m, **{x: m[x] is True for x in ("actif", "tous", "texte")}, "remonter": max(1, min(int(m["remonter"]), 366))}

    def _poser_messagerie(self, m: dict, avant: dict) -> None:
        self.t.base.regler(messagerie=m)
        if any(m[x] != avant[x] for x in ("actif", "client", "surveiller", "filtres", "tous", "texte", "remonter")):
            self.t.messagerie.reprendre()
        self.t.recalculer()

    def essayer_filtre(self, req) -> dict:
        """Une ligne essayée sur une adresse ou un titre écrits à la main, depuis l'aide."""
        c = req.json()
        titre, texte = c.get("champ") == "titre", str(c.get("texte") or "")[:500]
        try:
            f = messagerie.verifier_filtres([{"titre" if titre else "expediteur": c.get("cherche"), "motif": c.get("motif") is True}])
        except ValueError as e:
            return {"pris": False, "erreur": str(e)}
        return {"pris": bool(f and texte.strip()) and messagerie.convient(f[0], texte, texte, texte), "erreur": ""}

    def relever(self, req) -> dict:
        if not self.t.base.reglages()["messagerie"]["actif"]:
            raise Refus(409, "La messagerie n'est pas reliée.")
        self.t.messagerie.relever()
        return self.etat(req)

    def ouvrir_messagerie(self, req) -> dict:
        try:
            systeme.ouvrir_outlook()
        except OSError:
            raise Refus(404, "Windows n'a pas trouvé Outlook. Ouvrez-le vous-même.") from None
        return {}

    # ---- pilotage

    def tableau(self, req) -> dict:
        return tableau.tableau(self.t.base, req.q.get("periode", "douze"), self.t.base.reglages()["alerte_jours"])

    def entree(self, req) -> dict:
        n = self.t.nouveaux_par_dossier()
        return {"nouveaux": n.total(), "dossiers": n}

    def analyser(self, req) -> dict:
        """Passage demandé à la main : tout, ou une seule source. La messagerie suit son cours, « etat » donne son résultat."""
        c, r = req.json(), self.t.base.reglages()
        source, relie = c.get("source") or "tout", r["messagerie"]["actif"]
        if not r["pret"]:
            raise Refus(409, "Choisissez d'abord vos dossiers.")
        if source == "dossier":
            return self._analyser_ailleurs(str(c.get("chemin") or ""), c.get("confirme") is True)
        if source not in ("tout", "entree", "messagerie"):
            raise Refus(400, "Source inconnue.")
        if source == "entree" and c.get("dossier"):  # un seul des dossiers d'entrée
            return {"documents": self.t.analyser_ailleurs(self._un_des(dossiers.entrees(r), c["dossier"])), "messagerie": False}
        if source == "messagerie" and not relie:
            raise Refus(409, "La messagerie n'est pas reliée.")
        if source != "entree" and relie:
            self.t.messagerie.relever()
        return {"documents": self.t.analyser_dossier() if source != "messagerie" else 0, "messagerie": source != "entree" and relie}

    @staticmethod
    def _un_des(connus: list[Path], choisi: object) -> Path:
        d = next((x for x in connus if str(x) == choisi), None)
        if not d or not d.is_dir():
            raise Refus(404, "Ce dossier est introuvable.")
        return d

    def _analyser_ailleurs(self, chemin: str, confirme: bool) -> dict:
        d = Path(chemin)
        if not chemin or not d.is_absolute() or not d.is_dir():
            raise Refus(404, "Ce dossier est introuvable.")
        if any(os.environ.get(v) and Path(os.environ[v]).resolve().is_relative_to(d.resolve()) for v in ("SystemRoot", "LOCALAPPDATA")):
            raise Refus(400, "Ce dossier contient aussi les fichiers de Windows. Choisissez-en un plus précis, comme Documents ou Bureau.")
        if not confirme and (n := self.t.nouveaux(2000, d)) > BEAUCOUP:
            return {"documents": n, "messagerie": False, "a_confirmer": True}
        return {"documents": self.t.analyser_ailleurs(d), "messagerie": False}

    def reglages(self, req) -> dict:
        corps = req.json()
        with self.ecriture:  # deux changements au même instant : le second part du premier
            nouveau = self._reglages_surs(corps, self.t.base.reglages())
            self.t.base.regler(**{c: nouveau[c] for c in {*corps, *(DOSSIERS if DOSSIERS & set(corps) else ())}})
        if not nouveau["alertes"]["documents"]:
            self.t.alertes.vues()
        if corps.get("veille"):
            systeme.demarrage_auto(corps["veille"] == "oui")
        self.t.recalculer()
        return self.etat(req)

    def _reglages_surs(self, corps: dict, r: dict) -> dict:
        permis = {*DOSSIERS, "frequence", "modele", "mes_noms", "coeurs", "alertes", "alerte_jours", "veille", "theme", "affichage", "noms", "pret", "ia", "maj"}
        if inconnus := set(corps) - permis:
            raise Refus(400, f"Réglage inconnu : {', '.join(inconnus)}")
        nouveau = {**r, **corps}
        if "ia" in corps:
            nouveau["ia"] = {**r["ia"], **{c: v for c, v in corps["ia"].items() if c in ("usage", "repos", "carte_graphique", "resumes", "reponses")}}
            if nouveau["ia"]["reponses"] not in ("developpees", "courtes"):
                raise Refus(400, "Réglage inconnu.")
            nouveau["ia"]["resumes"] = nouveau["ia"]["resumes"] is True
            nouveau["ia"]["repos"] = max(15, min(int(nouveau["ia"]["repos"]), 1800))
        if "alertes" in corps:
            nouveau["alertes"] = {**r["alertes"], **{c: corps["alertes"][c] is True for c in ("documents", "echeances", "sources") if c in corps["alertes"]}}
        if "maj" in corps:
            nouveau["maj"] = {**r["maj"], "auto": corps["maj"].get("auto") is True}
        if DOSSIERS & set(corps):
            nouveau["principale"] = str(nouveau["principale"] or "").strip()
            if set(corps) & DOSSIERS == {"principale"} and r["pret"]:  # les dossiers d'entrée qui partageaient l'ancienne la suivent
                suivre = lambda s: nouveau["principale"] if s and Path(s) == dossiers.principale(r) else s  # noqa: E731
                nouveau["sortie"], nouveau["autres"] = suivre(r["sortie"]), [{**x, "sortie": suivre(x["sortie"])} for x in r["autres"]]
            elif not r["pret"] or not nouveau["principale"]:  # premier lancement : une seule sortie pour tout
                nouveau["principale"] = nouveau["sortie"]
            self._verifier_dossiers(nouveau, dossiers.couples(r), dossiers.principale(r))
        try:
            nouveau["frequence"], nouveau["modele"] = regles_nom.verifier_frequence(nouveau["frequence"]), regles_nom.verifier_modele(nouveau["modele"])
        except ValueError as e:
            raise Refus(400, str(e)) from None
        for c, choix in (("veille", ("", "oui", "non")), ("theme", ("auto", "clair", "sombre")), ("affichage", ("liste", "serree", "dossiers")), ("noms", ("tiroir", "origine"))):
            if nouveau[c] not in choix:
                raise Refus(400, "Réglage inconnu.")
        nouveau["coeurs"] = max(0, min(int(nouveau["coeurs"]), systeme.psutil.cpu_count() or 1))
        nouveau["alerte_jours"] = max(1, min(int(nouveau["alerte_jours"]), 60))
        nouveau["mes_noms"] = [str(n).strip()[:80] for n in nouveau["mes_noms"] if str(n).strip()][:10]
        return nouveau

    def exporter_reglages(self, req) -> Donnees:
        return Donnees(partage.exporter(self.t.base, __version__, maintenant()), "application/json", f"Reglages-Tiroir_{date.today().isoformat()}.json")

    def importer_reglages(self, req) -> dict:
        """Sans « groupes » : dit ce que contient le fichier, sans rien changer. Tout est contrôlé avant la première écriture."""
        with self.ecriture:
            contenu = self._importer(req.json())
        if contenu:
            return contenu
        self.t.recalculer()
        return self.etat(req)

    def _importer(self, c: dict) -> dict | None:
        try:
            f = partage.ouvrir(c.get("contenu"))
            voulus = c.get("groupes")
            g = f["groupes"] if voulus is None else {x: v for x, v in f["groupes"].items() if x in voulus}
            r, noms = self.t.base.reglages(), partage.categories(f["groupes"])
            corps = partage.reglages(g, r)
            prets = self._reglages_surs(corps, r)
            regles_ = regles_nom.verifier(partage.regles(g, r, {x: x for x in noms}), {**self.t.base.categories.toutes(), **noms})
            if "messagerie" in g:
                prets["messagerie"] = self._messagerie_sure(partage.messagerie(g, r))
        except ValueError as e:
            raise Refus(400, str(e)) from None
        except (TypeError, AttributeError, KeyError):
            raise Refus(400, "Ce fichier est abîmé : il n'a pas été chargé.") from None
        if voulus is None:
            return {"date": f["date"], "groupes": partage.decrire(g, prets, regles_[len(r["regles"]):] or r["regles"])}
        utiles = {x for y in g.get("regles", []) for x in (y.get("categorie"), y["si"].get("type"))}
        vers = {x: self.t.base.categories.trouver(n) or self.t.base.categories.creer(n) for x, n in noms.items() if "categories" in g or x in utiles}
        self.t.base.regler(**{x: prets[x] for x in corps})
        if "regles" in g:
            self._poser_regles(self._regles(partage.regles(g, r, vers)))
        if "messagerie" in g:
            self._poser_messagerie(prets["messagerie"], r["messagerie"])
        return None

    @staticmethod
    def _verifier_dossiers(r: dict, connus: list[tuple[Path, Path]], principale: Path) -> None:
        """Chaque dossier d'entrée a sa sortie, et aucun ne se trouve dans une sortie : Tiroir reprendrait ses propres copies."""
        if not isinstance(r["autres"], list) or not all(isinstance(x, dict) for x in r["autres"]):
            raise Refus(400, "Choisissez les deux dossiers.")
        if len(r["autres"]) >= dossiers.MAXIMUM:
            raise Refus(400, f"Tiroir regarde {dossiers.MAXIMUM} dossiers d'entrée au plus.")
        r["autres"] = [{c: str(x.get(c) or "").strip() for c in ("entree", "sortie")} for x in r["autres"]]
        vrais, p = [], Path(r["principale"])
        if not p.is_absolute():
            raise Refus(400, "Indiquez le chemin complet du dossier de sortie principal.")
        for x in (r, *r["autres"]):
            if not x["entree"] or not x["sortie"]:
                raise Refus(400, "Choisissez les deux dossiers.")
            e, s = Path(x["entree"]), Path(x["sortie"])
            if not e.is_absolute() or not s.is_absolute():
                raise Refus(400, "Indiquez le chemin complet du dossier.")
            try:
                if (e, s) not in connus:
                    e.mkdir(parents=True, exist_ok=True)
                    s.mkdir(parents=True, exist_ok=True)
                vrais.append((e.resolve(), s.resolve()))
            except OSError as y:
                if (e, s) not in connus:
                    raise Refus(400, f"Ce dossier est inaccessible ({y.strerror}).") from None
                vrais.append((e, s))  # un disque débranché n'empêche pas de changer le reste
        try:
            if p != principale:
                p.mkdir(parents=True, exist_ok=True)
            p = p.resolve()
        except OSError as y:
            if p != principale:
                raise Refus(400, f"Ce dossier est inaccessible ({y.strerror}).") from None
        for n, (e, _) in enumerate(vrais):
            if any(e == x for x, _ in vrais[:n]):
                raise Refus(400, f"« {e} » est déjà un de vos dossiers d'entrée.")
            if s := next((s for s in (*(s for _, s in vrais), p) if e.is_relative_to(s)), None):
                raise Refus(400, "Le dossier d'entrée doit être en dehors du dossier de sortie." if len(vrais) == 1 and s == vrais[0][1] else f"Le dossier d'entrée « {e} » doit être en dehors du dossier de sortie « {s} ».")

    def apercu_nom(self, req) -> dict:
        c, exemple = req.json(), partage.EXEMPLE
        if c.get("document"):  # fiche en cours de correction : les règles de l'utilisateur comptent aussi
            d = {**self._doc(c["document"]), **self._champs(c.get("champs") or {})}
            nom, dossier, regle = self.t.nommer(d)
            return {"nom": nom, "dossier": str(dossier), "racine": str(dossiers.sortie_de(d, self.t.base.reglages())), "regle": regle["nom"] if regle and regle["modele"] else None}
        m, categories = {**self.t.base.reglages()["modele"], **(c.get("modele") or {})}, self.t.base.categories.toutes()
        origine = str(c.get("origine") or "scan_0042.pdf")
        if c.get("type") in categories and c["type"] != "facture":
            exemple = {"type": c["type"], "date_document": "2026-12-15", "emetteur": "Société Exemple", "numero": None, "objet": "Réunion du comité", "total_ttc": None, "date_echeance": None}
        return {"nom": nommage.nom_fichier(exemple, m, Path(origine).suffix, origine, categories), "dossier": str(nommage.sous_dossier(exemple, m, categories))}

    def parcourir(self, req) -> dict:
        c = req.json()
        depart = str(c.get("depart") or Path.home())
        while depart and not Path(depart).is_dir() and Path(depart).parent != Path(depart):
            depart = str(Path(depart).parent)
        return {"chemin": systeme.choisir_dossier(str(c.get("titre") or "Choisir un dossier"), depart)}

    def ouvrir_dossier(self, req) -> dict:
        c, r = req.json(), self.t.base.reglages()
        lieu, racines = c.get("lieu"), dossiers.sorties(r)
        chemin = {"entree": r["entree"], "sortie": str(dossiers.principale(r)), "modeles": str(self.t.dossier / "modeles")}.get(lieu)
        if c.get("dossier") and lieu in ("entree", "sortie"):
            chemin = self._un_des(dossiers.entrees(r) if lieu == "entree" else racines, c["dossier"])
        if lieu == "documents":  # le dossier le plus précis qui contient tous ceux de la liste affichée
            rangees = {str(Path(d["sortie"]).parent) for d in tableau.lister(self.t.base, self._filtres(req.q), 100_000)["documents"] if d["sortie"]}
            if not rangees:
                raise Refus(404, "Aucun de ces documents n'est encore rangé dans un dossier.")
            try:
                chemin = os.path.commonpath(rangees)
            except ValueError:  # sur deux disques
                chemin = ""
            if len(rangees) > 1 and not any(Path(chemin).is_relative_to(s) for s in racines):  # rangés à plusieurs endroits
                if len(racines) > 1:
                    raise Refus(409, "Ces documents sont rangés dans plusieurs dossiers de sortie. Choisissez moins de documents, ou ouvrez leur dossier depuis leur fiche.")
                chemin = str(racines[0])
        if not chemin or not Path(chemin).is_dir():
            raise Refus(404, "Ce dossier est introuvable.")
        systeme.ouvrir(Path(chemin))
        return {}

    # ---- IA

    def modeles(self, req) -> list:
        res = self.t.ia.modeles()
        self.t.ia.adapter(res)
        return res

    def catalogue(self, req) -> dict:
        try:
            return self.t.modeles_conseilles()
        except RuntimeError as e:
            raise Refus(503, "Cet ordinateur n'a pas pu être mesuré. Réessayez dans un moment.") from e

    def telecharger(self, req) -> dict:
        """Seulement un modèle de la liste, et seulement si cet ordinateur peut le faire tourner."""
        ident = req.json().get("id")
        m = next((m for m in self.catalogue(req)["modeles"] if m["id"] == ident), None)
        if not m:
            raise Refus(404, "Ce modèle n'est pas dans la liste.")
        if m["etat"] == "impossible":
            raise Refus(409, m["raison"])
        self.t.telechargement.demander(ident)
        return self.etat(req)

    def annuler_telechargement(self, req) -> dict:
        self.t.telechargement.annuler()
        return self.etat(req)

    def supprimer_modele(self, req, ident) -> dict:
        m = catalogue.PAR_ID.get(ident)
        f = m and self.t.dossier / "modeles" / m["fichier"]
        if not f or not f.is_file():
            raise Refus(404, "Ce modèle n'est pas sur cet ordinateur.")
        self.t.ia.eteindre()
        f.unlink()
        self.t.ia.regler(auto=True)
        self.t.ia.adapter()
        self.t.prevenir()
        return self.etat(req)

    def connecter(self, req) -> dict:
        """Avec un modèle : le choix de l'utilisateur. Sans modèle : Tiroir choisit."""
        c, modeles = req.json(), self.t.ia.modeles()
        voulu = {x: c.get(x) for x in ("moteur", "modele")} if c.get("modele") else {}
        if voulu and not any(m["moteur"] == voulu["moteur"] and m["modele"] == voulu["modele"] for m in modeles):
            raise Refus(404, "Ce modèle n'est pas disponible sur cet ordinateur.")
        if voulu:
            self.t.ia.eteindre()
        self.t.ia.regler(connectee=True, auto=not voulu, **voulu)
        self.t.ia.adapter(modeles)
        self.t.prevenir()
        return self.etat(req)

    def deconnecter(self, req) -> dict:
        self.t.ia.regler(connectee=False)
        threading.Thread(target=self.t.ia.eteindre, daemon=True).start()  # attend la fin d'une réponse en cours
        self.t.base.ecrire("UPDATE documents SET statut='attente' WHERE statut='attente_ia'")
        self.t.reveil.set()
        return self.etat(req)

    def liberer(self, req) -> dict:
        self.t.lecteur.arreter()
        self.t.ia.eteindre()
        return self.etat(req)

    # ---- conversation

    def conversations(self, req) -> list:
        return self.t.passages.conversations.lister(req.q.get("q", "")[:300])

    def conversation(self, req, ident) -> dict:
        c = self.t.base.un("SELECT * FROM conversations WHERE id=?", int(ident))
        if not c:
            raise Refus(404, "Cette conversation n'existe plus.")
        return {**c, "messages": self._messages(c["id"])}

    def conversation_du_jour(self, req) -> dict:
        """Celle d'aujourd'hui, pour la reprendre là où elle en était."""
        c = self.t.base.un("SELECT * FROM conversations WHERE fin>=? ORDER BY fin DESC, id DESC LIMIT 1", date.today().isoformat())
        return {**c, "messages": self._messages(c["id"])} if c else {"id": None, "messages": []}

    def oublier_conversation(self, req, ident) -> dict:
        self.t.passages.conversations.supprimer(int(ident))
        self.t.prevenir()
        return {}

    def _messages(self, conversation: int) -> list:
        res = self.t.base.lire("SELECT * FROM (SELECT * FROM messages WHERE conversation=? ORDER BY id DESC LIMIT 200) ORDER BY id", conversation)
        for m in res:
            extra = json.loads(m.pop("extra"))
            idents = extra.get("sources") or extra.get("joints") or []
            docs = self.t.base.lire(f"SELECT {tableau.LEGERES} FROM documents WHERE id IN ({','.join('?' * len(idents))})", *idents)
            m["documents"], m["methode"] = sorted(docs, key=lambda d: idents.index(d["id"])), extra.get("methode")
            m["voir"] = extra.get("voir")
            m["extraits"], m["souvenirs"] = extra.get("extraits", {}), self.t.passages.conversations.lire(extra.get("souvenirs", []))
        return res

    def oublier_tout(self, req) -> dict:
        self.t.passages.conversations.supprimer()
        self.t.prevenir()
        return {}

    def converser(self, req) -> Flux:
        c = req.json()
        question, joints = str(c.get("question", "")).strip()[:2000], [int(i) for i in c.get("joints", [])][:5]
        conversation = int(c["conversation"]) if c.get("conversation") else None
        if not question:
            raise Refus(400, "Écrivez une question.")

        def suite():
            limite = time.time() + 240
            for ident in joints:  # laisse le document joint finir d'être lu
                while time.time() < limite and not self.t.fin.is_set():
                    d = self.t.base.un("SELECT statut FROM documents WHERE id=?", ident)
                    if not d or d["statut"] not in ("attente", "lecture"):
                        break
                    yield json.dumps({"attente": True}) + "\n"
                    with self.t.signal:
                        self.t.signal.wait(1)
            for e in assistant.repondre(self.t.base, self.t.ia, self.t.passages, question, joints, conversation):
                yield json.dumps(e, ensure_ascii=False) + "\n"
            self.t.reveil.set()  # l'échange rejoint la mémoire
            self.t.prevenir()

        return Flux(suite())

    # ---- mises à jour de Tiroir

    def maj_verifier(self, req) -> dict:
        try:
            self.t.maj.verifier(auto=req.json().get("auto") is True)
        except Refuse as e:
            raise Refus(503, str(e)) from None
        return self.etat(req)

    def maj_agir(self, req, action) -> dict:
        m = self.t.maj
        {"telecharger": m.telecharger, "annuler": m.annuler, "installer": m.installer, "plus-tard": m.plus_tard, "lues": m.lues}[action]()
        return self.etat(req)

    def quitter(self, req) -> dict:
        threading.Timer(0.3, self.quitter_service).start()
        return {}

    # ---- alertes

    def alertes(self, req, action) -> dict:
        a = self.t.alertes
        if action == "essayer":
            return a.essayer()
        if action == "parametres":
            systeme.parametres_notifications()
        elif action == "suivie":  # une fenêtre de Tiroir est passée devant après un clic sur l'alerte : inutile d'en ouvrir une autre
            a.suivie.set()
        else:  # vues : ce document, ou tous
            a.vues(int(req.json().get("document") or 0) or None)
        return {}

    @staticmethod
    def _programme(r: dict) -> bool:
        """Tiroir a quelque chose à faire tout seul."""
        return any(f["mode"] != "manuel" for f in (
            r["frequence"], *(x["frequence"] for x in r["regles"] if x["actif"] and x["frequence"]), *([r["messagerie"]["frequence"]] if r["messagerie"]["actif"] else [])))

    def fenetre_fermee(self, req) -> dict:
        """Tiroir reste s'il veille. Sinon, il finit ce qu'il a commencé, puis libère la mémoire."""
        file = self.t.base.un("SELECT COUNT(*) n FROM documents WHERE statut IN ('attente','lecture','attente_ia','ia')")["n"]
        r = self.t.base.reglages()
        veille = r["pret"] and (self._programme(r) if not r["veille"] else r["veille"] == "oui")
        reste = veille or r["pret"] and file > 0
        self.t.alertes.partir = not veille
        if not reste:
            self.quitter(req)
        return {"reste": reste}


ROUTES = [
    ("GET", r"/api/etat", "etat"), ("GET", r"/api/evenements", "evenements"),
    ("GET", r"/api/documents", "documents"), ("GET", r"/api/documents/(\d+)", "document"),
    ("GET", r"/api/classement", "classement"), ("GET", r"/api/proches", "proches"),
    ("POST", r"/api/documents/(\d+)/valider", "valider"), ("POST", r"/api/documents/(\d+)/suivi", "suivi"),
    ("POST", r"/api/documents/(\d+)/annuler", "annuler"), ("POST", r"/api/documents/(\d+)/ignorer", "ignorer"),
    ("POST", r"/api/documents/(\d+)/relancer", "relancer"), ("POST", r"/api/documents/(\d+)/ouvrir", "ouvrir"),
    ("POST", r"/api/documents/(\d+)/montrer", "montrer"), ("POST", r"/api/documents/(\d+)/resumer", "resumer"), ("GET", r"/api/documents/(\d+)/fichier", "fichier"),
    ("GET", r"/api/documents/(\d+)/apercu/(\d+)", "apercu"), ("GET", r"/api/export\.xlsx", "exporter"),
    ("POST", r"/api/documents/deplacer", "deplacer"), ("POST", r"/api/documents/oublier", "oublier"),
    ("POST", r"/api/categories", "creer_categorie"), ("POST", r"/api/categories/([\w-]+)", "changer_categorie"), ("DELETE", r"/api/categories/([\w-]+)", "changer_categorie"),
    ("PUT", r"/api/regles", "regles"), ("POST", r"/api/regles/essai", "essayer_regle"), ("POST", r"/api/regles/(\d+)/appliquer", "appliquer_regle"),
    ("GET", r"/api/messagerie", "messagerie"), ("PUT", r"/api/messagerie", "messagerie"), ("POST", r"/api/messagerie/relever", "relever"), ("POST", r"/api/messagerie/ouvrir", "ouvrir_messagerie"), ("POST", r"/api/messagerie/essayer", "essayer_filtre"),
    ("POST", r"/api/import", "importer"), ("GET", r"/api/tableau", "tableau"), ("POST", r"/api/analyser", "analyser"),
    ("PUT", r"/api/reglages", "reglages"), ("GET", r"/api/reglages\.json", "exporter_reglages"), ("POST", r"/api/reglages/importer", "importer_reglages"), ("POST", r"/api/apercu-nom", "apercu_nom"), ("POST", r"/api/parcourir", "parcourir"),
    ("POST", r"/api/ouvrir-dossier", "ouvrir_dossier"), 
    ("GET", r"/api/ia/modeles", "modeles"), ("POST", r"/api/ia/connecter", "connecter"), ("POST", r"/api/ia/deconnecter", "deconnecter"),
    ("GET", r"/api/ia/catalogue", "catalogue"), ("POST", r"/api/ia/telecharger", "telecharger"), ("DELETE", r"/api/ia/telecharger", "annuler_telechargement"), ("DELETE", r"/api/ia/modeles/([\w.-]+)", "supprimer_modele"),
    ("POST", r"/api/liberer", "liberer"), ("GET", r"/api/conversations", "conversations"), ("DELETE", r"/api/conversations", "oublier_tout"),
    ("GET", r"/api/conversations/du-jour", "conversation_du_jour"), ("GET", r"/api/conversations/(\d+)", "conversation"), ("DELETE", r"/api/conversations/(\d+)", "oublier_conversation"),
    ("POST", r"/api/maj/verifier", "maj_verifier"), ("POST", r"/api/maj/(telecharger|annuler|installer|plus-tard|lues)", "maj_agir"),
    ("POST", r"/api/alertes/(vues|essayer|parametres|suivie)", "alertes"),
    ("GET", r"/api/entree", "entree"), ("POST", r"/api/converser", "converser"), ("POST", r"/api/quitter", "quitter"), ("POST", r"/api/fenetre-fermee", "fenetre_fermee"),
]
ROUTES = [(m, re.compile(p + r"\Z"), a) for m, p, a in ROUTES]


# --------------------------------------------------------------------------- HTTP


class Requete(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version, sys_version = "Tiroir", ""
    server: "Serveur"

    def log_message(self, *args) -> None:
        pass

    def corps(self, maxi: int = 1_000_000) -> bytes:
        n = int(self.headers.get("Content-Length") or 0)
        if n > maxi:
            self.close_connection = True
            raise Refus(413, "Ce fichier est trop lourd (60 Mo au plus).")
        self.lu = True
        return self.rfile.read(n)

    def json(self) -> dict:
        try:
            v = json.loads(self.corps() or b"{}")
        except ValueError:
            raise Refus(400, "Demande illisible.") from None
        if not isinstance(v, dict):
            raise Refus(400, "Demande illisible.")
        return v

    def _controler(self) -> None:
        """Seule la fenêtre de Tiroir peut parler au service, pas un site ouvert dans le navigateur."""
        if self.headers.get("Host") not in self.server.hotes:
            raise Refus(403, "Adresse refusée.")
        origine = self.headers.get("Origin")
        if origine and urlsplit(origine).netloc not in self.server.hotes:
            raise Refus(403, "Origine refusée.")
        cookie = SimpleCookie(self.headers.get("Cookie", "")).get("tiroir")
        cle = self.headers.get("X-Tiroir-Cle") or (cookie.value if cookie else "")
        if not hmac.compare_digest(cle.encode(), self.server.cle.encode()):
            raise Refus(401, "Ouvrez Tiroir depuis son icône.")
        if self.command != "GET" and self.headers.get("X-Tiroir") != "1":
            raise Refus(403, "Demande refusée.")

    def _traiter(self) -> None:
        self.lu = False
        u = urlsplit(self.path)
        self.q = {k: v[0] for k, v in parse_qs(u.query).items()}
        chemin = unquote(u.path)
        try:
            if self.command == "GET" and "cle" in self.q and not chemin.startswith("/api/"):
                return self._entrer()
            if not chemin.startswith("/api/"):
                return self._statique(chemin)
            self._controler()
            for methode, motif, action in ROUTES:
                if methode == self.command and (m := motif.match(chemin)):
                    return self._repondre(getattr(self.server.actions, action)(self, *m.groups()))
            raise Refus(404, "Introuvable.")
        except Refus as r:
            self._json({"erreur": r.message}, r.code)
        except (ConnectionError, TimeoutError):
            self.close_connection = True
        except Exception as e:  # une erreur imprévue ne doit pas fermer l'application
            self.server.t.base.noter(None, f"Erreur interne : {type(e).__name__}: {e}"[:300])
            self._json({"erreur": "Une erreur est survenue. Réessayez."}, 500)

    do_GET = do_POST = do_PUT = do_DELETE = _traiter

    def _entetes(self, code: int, genre: str, taille: int | None, **plus) -> None:
        if not self.lu and int(self.headers.get("Content-Length") or 0):
            self.close_connection = True  # corps non lu : la connexion n'est pas réutilisable
        self.send_response(code)
        self.send_header("Content-Type", genre)
        if taille is not None:
            self.send_header("Content-Length", str(taille))
        if taille is None or self.close_connection:
            self.send_header("Connection", "close")
            self.close_connection = True
        for c, v in {
            "Content-Security-Policy": CSP, "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer",
            "Cross-Origin-Resource-Policy": "same-origin", "Cache-Control": "no-store", **plus,
        }.items():
            self.send_header(c, v)
        self.end_headers()

    def _json(self, v: object, code: int = 200) -> None:
        b = json.dumps(v, ensure_ascii=False).encode()
        self._entetes(code, "application/json; charset=utf-8", len(b))
        self.wfile.write(b)

    def _repondre(self, r: object) -> None:
        if isinstance(r, Flux):
            self._entetes(200, "text/event-stream; charset=utf-8", None)
            try:
                for e in r.evenements:
                    self.wfile.write(e.encode())
                    self.wfile.flush()
            except ConnectionError:
                r.evenements.close()
        elif isinstance(r, Fichier):
            self._fichier(r.chemin, r.nom)
        elif isinstance(r, Donnees):
            self._entetes(200, r.genre, len(r.contenu), **{"Content-Disposition": f"attachment; filename*=UTF-8''{quote(r.nom)}"})
            self.wfile.write(r.contenu)
        else:
            self._json(r)

    def _fichier(self, chemin: Path, nom: str | None = None, cache: str = "no-store") -> None:
        if not chemin.is_file():
            raise Refus(404, "Introuvable.")
        plus = {"Cache-Control": cache}
        if nom:
            plus["Content-Disposition"] = f"attachment; filename*=UTF-8''{quote(nom)}"
        b = chemin.read_bytes()
        self._entetes(200, mimetypes.guess_type(chemin.name)[0] or "application/octet-stream", len(b), **plus)
        self.wfile.write(b)

    def _entrer(self) -> None:
        if self.headers.get("Host") not in self.server.hotes or not hmac.compare_digest(self.q["cle"].encode(), self.server.cle.encode()):
            raise Refus(401, "Ouvrez Tiroir depuis son icône.")
        self._entetes(303, "text/plain", 0, Location="/", **{"Set-Cookie": f"tiroir={self.server.cle}; HttpOnly; SameSite=Strict; Path=/"})

    def _statique(self, chemin: str) -> None:
        if self.headers.get("Host") not in self.server.hotes:
            raise Refus(403, "Adresse refusée.")
        f = (WEB / chemin.lstrip("/")).resolve()
        if not f.is_relative_to(WEB.resolve()) or not f.is_file():
            f = WEB / "index.html"
        if f.name == "index.html":  # le thème est dans la page dès le départ : pas d'éclair blanc avant un écran sombre
            theme, b = self.server.t.base.reglages()["theme"], f.read_bytes()
            if theme in ("clair", "sombre"):
                b = b.replace(b'<html lang="fr"', f'<html lang="fr" data-theme="{theme}"'.encode(), 1)
            self._entetes(200, "text/html; charset=utf-8", len(b))
            self.wfile.write(b)
            return
        self._fichier(f, cache="max-age=31536000, immutable" if "assets" in f.parts else "no-store")


class Serveur(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False

    def __init__(self, t: Tiroir, cle: str, port: int = 0):
        super().__init__(("127.0.0.1", port), Requete)
        self.t, self.cle = t, cle
        p = self.server_address[1]
        self.hotes = {f"127.0.0.1:{p}", f"localhost:{p}"}
        self.actions = Actions(t, self.shutdown)

    def handle_error(self, request, client_address) -> None:
        pass
