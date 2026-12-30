"""IA locale : allumée à la demande, éteinte dès qu'elle ne sert plus.

Deux moteurs possibles, tous deux sur 127.0.0.1 : llama.cpp, livré avec l'application,
ou Ollama s'il est déjà installé. Aucun service en ligne.
"""

from __future__ import annotations

import http.client
import json
import os
import re
import secrets
import socket
import subprocess
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path

from . import catalogue, regles, systeme

CONTEXTE = 4096
Go = 1024**3
CONFORT_PROCESSEUR = 4.5 * Go  # sans carte graphique, un modèle plus gros répond trop lentement


class IaIndisponible(Exception):
    """Message affichable tel quel."""


class IaCedee(IaIndisponible):
    """Un travail de fond s'est arrêté pour laisser répondre à l'utilisateur."""


def _appel(port: int, methode: str, chemin: str, corps: dict | None = None, delai: float = 5, cle: str = ""):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=delai)
    entetes = {"Content-Type": "application/json", **({"Authorization": f"Bearer {cle}"} if cle else {})}
    c.request(methode, chemin, json.dumps(corps).encode() if corps is not None else None, entetes)
    return c.getresponse()


def port_ollama() -> int:
    hote = os.environ.get("OLLAMA_HOST", "")
    fin = hote.rsplit(":", 1)[-1]
    return int(fin) if ":" in hote and fin.isdigit() else 11434


def besoin(taille: int) -> float:
    """Mémoire que prend un modèle une fois chargé."""
    return taille * 1.08 + 0.4 * Go


def avis(moteur: str, taille: int, totale: int) -> str:
    part = (taille + 0.8 * Go) / totale
    if part >= 0.6:
        return "lourd"
    return "adapte" if part < 0.35 and (moteur == "ollama" or taille <= CONFORT_PROCESSEUR) else "juste"


def classer(modeles: list[dict]) -> list[dict]:
    """Du meilleur choix au dernier recours : le plus capable parmi les modèles à l'aise, puis le moins lent des autres."""
    a_l_aise = sorted((m for m in modeles if m["avis"] == "adapte"), key=lambda m: -m["taille"])
    return a_l_aise + sorted((m for m in modeles if m["avis"] == "juste"), key=lambda m: m["taille"])


class Ia:
    def __init__(self, dossier: Path, config: Callable[[], dict], coeurs: Callable[[], int], prevenir: Callable[[], None], regler: Callable[..., None]):
        self.dossier, self.config, self.coeurs, self.prevenir, self.regler = dossier, config, coeurs, prevenir, regler
        self.dossiers = [dossier, systeme.racine()]  # ajoutés par l'utilisateur, puis livrés avec l'application
        self.verrou = threading.RLock()
        self.serveur: subprocess.Popen | None = None
        self.port, self.cle, self.charge = 0, "", ""
        self.activite = ""  # "", "chargement", "travail"
        self.minuteur: threading.Timer | None = None
        self.dernier_usage = 0.0
        self.vitesse = 0.0
        self.pressees, self.derniere_demande = 0, 0.0  # questions en attente, heure de la dernière

    # ---- inventaire

    def executable(self) -> Path | None:
        nom = "llama-server.exe" if systeme.WINDOWS else "llama-server"
        return next((f for d in self.dossiers for f in sorted((d / "moteur").glob(f"**/{nom}"))), None)

    def fichier(self, modele: str) -> Path | None:
        return next((f for d in self.dossiers if (f := d / "modeles" / Path(modele).name).is_file()), None)

    def modeles(self) -> list[dict]:
        res = []
        if self.executable():
            for f in sorted(f for d in self.dossiers for f in (d / "modeles").glob("*.gguf")):
                if "mmproj" not in f.name.lower():
                    res.append({"moteur": "llamacpp", "modele": f.name, **catalogue.presenter(f.name), "taille": f.stat().st_size})
        try:
            socket.create_connection(("127.0.0.1", port_ollama()), 0.3).close()  # réponse immédiate si Ollama n'est pas là
            for m in json.load(_appel(port_ollama(), "GET", "/api/tags", delai=1.5)).get("models", []):
                if "completion" in m.get("capabilities", ["completion"]) and m.get("size"):
                    res.append({"moteur": "ollama", "modele": m["name"], **catalogue.presenter(m["name"], (m.get("details") or {}).get("parameter_size") or ""), "taille": m["size"]})
        except (OSError, ValueError, http.client.HTTPException):
            pass
        totale = systeme.memoire()["totale"]
        for m in res:
            m["avis"] = avis(m["moteur"], m["taille"], totale)
        return res

    def disponible(self) -> bool:
        c = self.config()
        return bool(c["connectee"] and c["modele"])

    def adapter(self, modeles: list[dict] | None = None) -> None:
        """Choisit et connecte le modèle qui convient à cet ordinateur, sans rien demander à l'utilisateur.

        Rien n'est chargé en mémoire ici : le modèle ne démarre qu'à la première vraie demande.
        """
        c = self.config()
        if not (c["connectee"] and c["auto"]):
            return
        candidats = classer(self.modeles() if modeles is None else modeles)
        libre = systeme.memoire()["libre"]
        choix = next((m for m in candidats if m["moteur"] == "ollama" or besoin(m["taille"]) <= libre), candidats[0] if candidats else None)
        moteur, modele = (choix["moteur"], choix["modele"]) if choix else ("", "")
        if (moteur, modele) != (c["moteur"], c["modele"]):
            self.regler(moteur=moteur, modele=modele)
            self.prevenir()

    def etat(self) -> dict:
        c = self.config()
        if not c["connectee"]:
            etat = "deconnectee"
        elif not c["modele"]:
            etat = "absente"
        else:
            etat = self.activite or ("prete" if self._en_memoire() else "veille")
        return {"etat": etat, "moteur": c["moteur"], "modele": c["modele"], **(catalogue.presenter(c["modele"]) if c["modele"] else {"nom": "", "parametres": ""}), "courtes": catalogue.fragile(c["modele"]), "memoire": self.memoire() if c["connectee"] else 0, "vitesse": self.vitesse}

    def _en_memoire(self) -> bool:
        c = self.config()
        if c["moteur"] == "ollama":
            return time.time() - self.dernier_usage < c["repos"]
        return self.serveur is not None and self.serveur.poll() is None

    def memoire(self) -> int:
        c = self.config()
        if c["moteur"] == "ollama":
            if not self._en_memoire():
                return 0
            try:
                for m in json.load(_appel(port_ollama(), "GET", "/api/ps", delai=1)).get("models", []):
                    if m["name"] == c["modele"]:
                        return m["size"]
            except (OSError, ValueError, http.client.HTTPException):
                pass
            return 0
        return systeme.memoire_processus(self.serveur.pid) if self._en_memoire() else 0

    # ---- marche et arrêt

    def _preparer(self) -> None:
        c = self.config()
        if not self._en_memoire():
            self.adapter()  # la mémoire libre ou les modèles ont pu changer depuis la dernière fois
            c = self.config()
        if not c["connectee"] or not c["modele"]:
            raise IaIndisponible("L'IA est déconnectée.")
        if self.minuteur:
            self.minuteur.cancel()
        if c["moteur"] == "ollama" or (self._en_memoire() and self.charge == c["modele"]):
            return
        self._eteindre_serveur()
        exe, fichier = self.executable(), self.fichier(c["modele"])
        if not exe or not fichier:
            raise IaIndisponible("Le modèle d'IA n'est plus sur cet ordinateur.")
        voulu, libre = besoin(fichier.stat().st_size), systeme.memoire()["libre"]
        if voulu > libre:
            raise IaIndisponible(
                f"Mémoire insuffisante : l'IA demande {voulu / Go:.1f} Go et il en reste {libre / Go:.1f}. "
                "Fermez des logiciels puis réessayez.".replace(".", ",", 2)
            )
        self._etat("chargement")
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        self.cle = secrets.token_urlsafe(24)
        n = str(self.coeurs())
        commande = [str(exe), "-m", str(fichier), "--host", "127.0.0.1", "--port", str(self.port), "-c", str(CONTEXTE)]
        commande += ["-np", "1", "-t", n, "-tb", n, "--no-webui", "--reasoning-budget", "0", "--jinja", "--offline"]
        # « none » évite de garder deux copies du modèle (mesuré : 7,9 Go au lieu de 14) ; le cache annexe prend sinon jusqu'à 8 Go
        commande += ["--load-mode", "none", "--cache-ram", "0"]
        if not c["carte_graphique"]:
            commande += ["-ngl", "0"]
        journal = open(self.dossier / "moteur.log", "wb")
        self.serveur = systeme.lancer(
            commande, stdout=journal, stderr=journal, stdin=subprocess.DEVNULL, env={**os.environ, "LLAMA_API_KEY": self.cle}
        )
        journal.close()
        limite = time.time() + 180
        while time.time() < limite:
            if self.serveur.poll() is not None:
                break
            try:
                if _appel(self.port, "GET", "/health", delai=2).status == 200:
                    self.charge = c["modele"]
                    return
            except (OSError, http.client.HTTPException):
                pass
            time.sleep(0.25)
        self._eteindre_serveur()
        raise IaIndisponible("Le modèle d'IA n'a pas pu démarrer. Le détail est dans moteur.log.")

    def _eteindre_serveur(self) -> None:
        if self.serveur and self.serveur.poll() is None:
            self.serveur.terminate()
            try:
                self.serveur.wait(8)
            except subprocess.TimeoutExpired:
                self.serveur.kill()
        self.serveur, self.charge = None, ""

    def eteindre(self) -> None:
        """Rend la mémoire tout de suite."""
        with self.verrou:
            c = self.config()
            if self.minuteur:
                self.minuteur.cancel()
            self._eteindre_serveur()
            if c["moteur"] == "ollama" and self.dernier_usage:
                try:
                    _appel(port_ollama(), "POST", "/api/generate", {"model": c["modele"], "keep_alive": 0}, delai=10).read()
                except (OSError, http.client.HTTPException):
                    pass
            self.dernier_usage = 0.0
        self.prevenir()

    def _etat(self, activite: str) -> None:
        self.activite = activite
        self.prevenir()

    def _mettre_en_veille(self) -> None:
        if self.verrou.acquire(blocking=False):
            try:
                self._eteindre_serveur()
                self.dernier_usage = 0.0
            finally:
                self.verrou.release()
        self.prevenir()

    # ---- questions

    def flux(self, messages: list[dict], schema: dict | None = None, maxi: int = 400, patient: bool = False) -> Iterator[str]:
        """Réponse au fil de l'eau. Une seule demande à la fois. `patient` : travail de fond, qui cède la place à une question."""
        if patient:
            for bout in self._flux(messages, schema, maxi):
                if self.pressees:
                    raise IaCedee("L'IA répond d'abord à une question.")
                yield bout
            return
        self.pressees += 1
        attend = True
        try:
            for bout in self._flux(messages, schema, maxi):
                if attend:
                    self.pressees, attend = self.pressees - 1, False
                yield bout
        finally:
            self.pressees -= attend

    def _flux(self, messages: list[dict], schema: dict | None, maxi: int) -> Iterator[str]:
        with self.verrou:
            c = self.config()
            try:
                self._preparer()
                c = self.config()
                self._etat("travail")
                debut, n = 0.0, 0
                for bout in self._ollama(c, messages, schema, maxi) if c["moteur"] == "ollama" else self._llamacpp(messages, schema, maxi):
                    debut, n = debut or time.time(), n + 1
                    yield bout
                if n > 5:
                    self.vitesse = round((n - 1) / max(time.time() - debut, 0.001), 1)
            except (OSError, http.client.HTTPException, ValueError, KeyError) as e:
                raise IaIndisponible(f"Le moteur d'IA ne répond pas ({type(e).__name__}).") from e
            finally:
                self.dernier_usage = time.time()
                self.minuteur = threading.Timer(c["repos"] + 1, self._mettre_en_veille)
                self.minuteur.daemon = True
                self.minuteur.start()
                self._etat("")

    def _ollama(self, c: dict, messages, schema, maxi) -> Iterator[str]:
        options = {"temperature": 0 if schema else 0.2, "num_ctx": CONTEXTE, "num_predict": maxi, "num_thread": self.coeurs()}
        if not c["carte_graphique"]:
            options["num_gpu"] = 0
        corps = {"model": c["modele"], "messages": messages, "stream": True, "think": False, "options": options, "keep_alive": c["repos"]}
        if schema:
            corps["format"] = schema
        r = _appel(port_ollama(), "POST", "/api/chat", corps, delai=300)
        if r.status != 200:
            raise IaIndisponible(json.loads(r.read() or b"{}").get("error", "Le moteur d'IA a refusé la demande."))
        for ligne in r:
            d = json.loads(ligne)
            if d.get("error"):
                raise IaIndisponible(d["error"])
            if d.get("message", {}).get("content"):
                yield d["message"]["content"]

    def _llamacpp(self, messages, schema, maxi) -> Iterator[str]:
        corps = {
            "messages": messages, "stream": True, "max_tokens": maxi, "temperature": 0 if schema else 0.2,
            "cache_prompt": True, "chat_template_kwargs": {"enable_thinking": False},
        }
        if schema:
            corps["response_format"] = {"type": "json_schema", "json_schema": {"name": "champs", "strict": True, "schema": schema}}
        r = _appel(self.port, "POST", "/v1/chat/completions", corps, delai=300, cle=self.cle)
        if r.status != 200:
            raise IaIndisponible(f"Le moteur d'IA a refusé la demande ({r.status}).")
        for ligne in r:
            if ligne.startswith(b"data: ") and b"[DONE]" not in ligne:
                choix = json.loads(ligne[6:]).get("choices") or [{}]
                if choix[0].get("delta", {}).get("content"):
                    yield choix[0]["delta"]["content"]


# --------------------------------------------------------------------------- extraction

CONSIGNES = {
    "type": "resume : ce qu'est ce document et à quoi il sert, en dix mots au plus.\n"  # un petit modèle nomme bien mieux ce qu'il vient de décrire
    "type : le nom courant de ce genre de document, en un à trois mots au singulier, sans son sujet. Par exemple {categories}, ou tout autre nom qui convient mieux. "
    "Un courrier est une lettre avec une formule de politesse, même si elle cite un montant ou une facture.",
    "date_document": "date_document : date d'émission, recopiée exactement comme elle est écrite.",
    "emetteur": "emetteur : nom de la société ou de la personne qui a envoyé le document, jamais le destinataire ni le client.",
    "numero": "numero : numéro du document, ou du contrat ou dossier pour une lettre.",
    "objet": "objet : sujet du document en quelques mots.",
    "date_echeance": "date_echeance : date limite de paiement, recopiée exactement.",
    "total_ht": "total_ht : total hors taxes, recopié avec ses centimes.",
    "tva": "tva : montant total de la TVA, pas le taux, recopié avec ses centimes.",
    "total_ttc": "total_ttc : total toutes taxes comprises, avant déduction d'un acompte, recopié avec ses centimes.",
    "net_a_payer": "net_a_payer : somme restant à payer, recopiée avec ses centimes.",
}
NOMBRES = ("total_ht", "tva", "total_ttc", "net_a_payer")
VIDES = {"null", "none", "n/a", "aucun", "aucune", "inconnu", "inconnue", "absent", "absente", "non precise", "non indique", "non mentionne", "document", ""}


def schema(champs: list[str]) -> dict:
    props = {}
    for c in champs:
        if c == "type":
            props["resume"] = {"type": "string", "maxLength": 90}
            props[c] = {"type": "string", "maxLength": 40}  # libre : l'IA peut proposer une nouvelle catégorie
        else:
            props[c] = {"type": ["string", "null"]}  # un petit modèle recopie bien « 704,56 € », mais écrit 704 si on lui demande un nombre
    return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}


def abreger(texte: str, maxi: int = 6000) -> str:
    """Garde le début (en-tête) et la fin (totaux) : l'essentiel est là, et l'IA lit moins."""
    return texte if len(texte) <= maxi else f"{texte[: maxi * 2 // 3]}\n[…]\n{texte[-maxi // 3 :]}"


def extraire(ia: Ia, texte: str, champs: list[str], mes_noms: list[str], categories: list[str] | None = None) -> dict:
    """Ne demande que les champs manquants : moins de mots à écrire, donc plus rapide."""
    consigne = (
        "Tu lis un document français. Remplis seulement les champs demandés. "
        "Si une information est absente ou illisible, mets null, n'invente rien.\n" + "\n".join(CONSIGNES[c] for c in champs)
    ).replace("{categories}", ", ".join(regles.minuscule(n) for n in categories or [] if n != "Autre"))
    if mes_noms and "emetteur" in champs:
        consigne += f"\nLe destinataire est {', '.join(mes_noms)} : ce n'est jamais l'émetteur."
    messages = [{"role": "system", "content": consigne}, {"role": "user", "content": f"Document :\n{abreger(texte)}"}]
    brut = "".join(ia.flux(messages, schema(champs), 40 + 45 * len(champs) + 40 * ("type" in champs)))
    try:
        res = json.loads(brut)
    except ValueError as e:
        raise IaIndisponible("L'IA a donné une réponse illisible.") from e
    res = {c: None if regles.sans_accent(str(res.get(c))).lower().strip(" .") in VIDES else res[c] for c in champs}
    for c in NOMBRES:
        if c in res:
            res[c] = regles.lire_montant(res[c])
    if res.get("emetteur"):  # parfois suivi de toute l'adresse
        res["emetteur"] = str(res["emetteur"]).strip().split("\n")[0]
    if res.get("numero"):  # « Facture n° F2603 »
        res["numero"] = re.sub(r"^.{0,25}?\bn\s?(?:[°º]|o\b)\.?\s*:?\s*", "", str(res["numero"]), flags=re.IGNORECASE)
    return res
