"""Mémoire de l'assistant : tous les textes lus, découpés en passages que l'on retrouve par leurs mots et par leur sens.
Les échanges passés (voir conversations.py) sont retrouvés de la même façon.

Chaque passage garde sa place exacte dans la page. Le découpage et les mots sont immédiats ; les vecteurs sont calculés
ensuite, sans gêner la lecture des documents, par le processus de lecture. Sans eux, la recherche par mots continue seule.
"""

from __future__ import annotations

import base64
import json
import math
import re
from pathlib import Path

from .assistant import VIDES
from .base import NOMS, Base
from .conversations import Conversations
from .regles import cle, rangees

VISE, MAXI = 350, 650  # lettres : assez pour garder le sens, assez court pour une réponse rapide
RESUME = -1  # rang du résumé, à part des vrais passages
LOT = 16  # passages calculés d'un coup : un document qui arrive n'attend jamais longtemps
# Réglés avec scripts/evaluer_recherche.py
POIDS_MOTS = 0.3
SUR, DOUTE = 0.30, 0.22  # au-dessus de SUR : montré comme trouvé ; en dessous de DOUTE : « rien trouvé »
ECART = 0.25  # un passage bien moins bon que le premier n'apporte rien
SUR_MOTS, DOUTE_MOTS = 0.34, 0.20  # les mêmes, quand la recherche se fait par mots seulement


def decouper(segments: list[dict]) -> list[dict]:
    """Passages {page, texte, segments}, avec les segments de chaque ligne. Coupe de préférence entre deux paragraphes."""
    lignes = []
    for r in rangees(segments):
        s = [segments[i] for i in r]
        lignes.append({"page": s[0]["p"], "haut": min(x["y"] for x in s), "bas": max(x["y"] + x["h"] for x in s), "ids": r, "t": "  |  ".join(x["t"] for x in s)})
    res: list[dict] = []
    lot: list[dict] = []

    def fermer(garder: int = 0) -> None:
        nonlocal lot
        if lot:
            res.append({"page": lot[0]["page"], "texte": "\n".join(x["t"] for x in lot), "segments": [x["ids"] for x in lot]})
        lot = lot[len(lot) - garder :] if garder else []

    for x in lignes:
        if lot:
            taille, avant = sum(len(y["t"]) + 1 for y in lot), lot[-1]
            blanc = x["haut"] - avant["bas"] > 0.9 * (avant["bas"] - avant["haut"])
            if x["page"] != avant["page"]:
                fermer()
            elif taille + len(x["t"]) > MAXI:
                fermer(garder=0 if blanc or len(lot) < 3 else 1)  # phrase coupée : la dernière ligne est reprise
            elif taille > VISE and blanc:
                fermer()
        lot.append(x)
    fermer()
    return [p for p in res if len(p["texte"].strip()) > 15] or res


def racines(question: str) -> list[str]:
    """Mots utiles de la question, sans leur terminaison : « assurances » retrouve « assurance »."""
    mots = [m for m in re.findall(r"[a-z0-9]+", cle(question)) if m not in VIDES and len(m) > 2]
    return list(dict.fromkeys(m if len(m) <= 5 or m.isdigit() else m[: max(5, len(m) - 3)] for m in mots))


class Passages:
    def __init__(self, base: Base, demander, coeurs, modele: Path):
        self.base, self.demander, self.coeurs, self.modele = base, demander, coeurs, modele
        self.panne, self.echecs = not (modele / "reseau.onnx").is_file(), 0
        self.conversations = Conversations(base, self)

    # ---- rangement

    def ranger(self, ident: int) -> None:
        """Remplace les passages d'un document par ceux de sa dernière lecture."""
        d = self.base.un("SELECT segments, texte, resume, origine, sortie FROM documents WHERE id=?", ident)
        lus = decouper(json.loads(d["segments"])) or [{"page": 0, "texte": d["texte"][:MAXI], "segments": []}]
        with self.base.transaction():
            self.base.ecrire("DELETE FROM passages_mots WHERE rowid IN (SELECT id FROM passages WHERE document=?)", ident)
            self.base.ecrire("DELETE FROM passages WHERE document=?", ident)
            for n, p in enumerate(lus):
                self._ajouter(ident, n, p)
            if d["resume"]:
                self._ajouter(ident, RESUME, {"page": 0, "texte": d["resume"], "segments": []})
            self.base.nommer(ident, d)

    def _ajouter(self, ident: int, rang: int, p: dict) -> None:
        i = self.base.ecrire("INSERT INTO passages(document,rang,page,texte,segments) VALUES(?,?,?,?,?)", ident, rang, p["page"], p["texte"], json.dumps(p["segments"]))
        self.base.ecrire("INSERT INTO passages_mots(rowid,texte) VALUES(?,?)", i, p["texte"])

    def resumer(self, ident: int, resume: str) -> None:
        """Garde le résumé d'un document avec ses passages : une question peut le retrouver par son sens."""
        with self.base.transaction():
            self.base.changer(ident, resume=resume)
            self.base.ecrire("DELETE FROM passages_mots WHERE rowid IN (SELECT id FROM passages WHERE document=? AND rang=-1)", ident)
            self.base.ecrire("DELETE FROM passages WHERE document=? AND rang=-1", ident)
            if resume:
                self._ajouter(ident, RESUME, {"page": 0, "texte": resume, "segments": []})
        # pas dans la table « recherche » : « 8 documents mentionnent… » doit rester vrai mot pour mot

    def avancer(self) -> bool:
        """Une petite part du travail en attente. Faux quand tout est fait."""
        d = self.base.un("SELECT id FROM documents WHERE texte<>'' AND statut<>'ignore' AND id NOT IN (SELECT document FROM passages WHERE rang>=0) LIMIT 1")
        if d:  # document lu par une version précédente
            self.ranger(d["id"])
            return True
        if self.panne:
            return False
        memoire, lot = "passages", self.base.lire("SELECT id, texte FROM passages WHERE vecteur IS NULL ORDER BY id LIMIT ?", LOT)
        if not lot:
            memoire, lot = "souvenirs", self.base.lire("SELECT id, question || char(10) || substr(reponse, 1, 600) texte FROM souvenirs WHERE vecteur IS NULL ORDER BY id LIMIT ?", LOT)
        if not lot:
            return False
        rep = self.demander({"vecteurs": [p["texte"] for p in lot], "modele": str(self.modele), "coeurs": self.coeurs()}, 120)
        self.echecs = 0 if rep["ok"] else self.echecs + 1
        if self.echecs:
            self.panne = self.echecs >= 3  # la recherche par mots suffit jusqu'au prochain démarrage
            return not self.panne
        with self.base.transaction():
            for p, v in zip(lot, rep["vecteurs"]):
                self.base.ecrire(f"UPDATE {memoire} SET vecteur=? WHERE id=?", base64.b64decode(v), p["id"])
        return True

    def en_retard(self) -> bool:
        return bool(self.base.un("SELECT 1 FROM documents WHERE statut IN ('attente','lecture')") or (not self.panne and self.base.un("SELECT 1 FROM passages WHERE vecteur IS NULL")))

    def etat(self) -> dict:
        n = self.base.un("SELECT (SELECT COUNT(*) FROM passages WHERE rang>=0) passages, (SELECT COUNT(*) FROM passages WHERE vecteur IS NULL) attente, (SELECT COUNT(*) FROM souvenirs) souvenirs, (SELECT COUNT(*) FROM passages WHERE rang=-1) resumes, "
                         "(SELECT COUNT(*) FROM documents WHERE resume IS NULL AND statut IN ('classe','verifier')) a_resumer")
        return {**n, "sens": not self.panne}

    # ---- recherche

    def _mots_communs(self, question: str, memoire: str) -> dict[int, float]:
        """Part des mots de la question présents dans chaque passage. Un mot rare compte davantage."""
        total = self.base.un(f"SELECT COUNT(*) n FROM {memoire}")["n"]
        poids, somme = {}, 0.0
        for m in racines(question):
            ids = self.base.lire("SELECT rowid i FROM souvenirs_mots WHERE souvenirs_mots MATCH ?", f'"{m}"*') if memoire == "souvenirs" else self.base.lire(  # dans le passage, ou dans ce que l'on sait du document : nom du fichier, expéditeur, numéro, objet
                "SELECT rowid i FROM passages_mots WHERE passages_mots MATCH ? UNION SELECT id FROM passages WHERE document IN (SELECT rowid FROM recherche WHERE recherche MATCH ?)",
                f'"{m}"*', f'{{nom emetteur numero objet}} : "{m}"*')
            p = math.log(1 + total / (len(ids) + 0.5))
            somme += p
            for x in ids:
                poids[x["i"]] = poids.get(x["i"], 0) + p
        return {i: p / somme for i, p in poids.items()}

    def noter(self, question: str, memoire: str, documents: list[int] | None, limite: int) -> tuple[dict[int, float], float, float]:
        """Note des passages les plus proches, note à partir de laquelle c'est sûr, et note en dessous de laquelle ce n'est rien."""
        mots, rep = self._mots_communs(question, memoire), {"ok": False}
        if not self.panne:
            rep = self.demander({
                "chercher": question, "memoire": memoire, "base": str(self.base.fichier), "bonus": [[i, POIDS_MOTS * p] for i, p in mots.items()], "documents": documents,
                "limite": limite, "modele": str(self.modele), "coeurs": self.coeurs()}, 20)
        if rep["ok"]:
            return dict(rep["passages"]), SUR, DOUTE
        if documents is not None:
            permis = {p["id"] for p in self.base.lire(f"SELECT id FROM passages WHERE document IN ({','.join('?' * len(documents))})", *documents)}
            mots = {i: n for i, n in mots.items() if i in permis}
        return mots, SUR_MOTS, DOUTE_MOTS

    def chercher(self, question: str, documents: list[int] | None = None, limite: int = 12, mini: float | None = None) -> list[dict]:
        """Passages les plus proches de la question, du meilleur au moins bon. `mini` remplace la note minimale."""
        notes, sur, doute = self.noter(question, "passages", documents, limite)
        ids = sorted(notes, key=notes.get, reverse=True)[: limite * 4]
        lignes = {p["id"]: p for p in self.base.lire(
            f"SELECT p.id, document, rang, page, p.texte, p.segments FROM passages p JOIN documents d ON d.id=document WHERE p.id IN ({','.join('?' * len(ids))}) AND statut NOT IN ('ignore','doublon')", *ids)}
        trouves = [{**lignes[i], "segments": json.loads(lignes[i]["segments"]), "note": round(notes[i], 3), "sur": notes[i] >= sur} for i in ids if i in lignes]
        if mini is None:
            mini = max(doute, max((p["note"] for p in trouves if p["rang"] != NOMS), default=0) - ECART)
        res: dict[int, dict] = {}
        for p in trouves:
            if p["note"] >= mini:
                nomme = next((x for x in res.values() if x["document"] == p["document"] and NOMS in (x["rang"], p["rang"])), None)
                if not nomme:
                    res[p["id"]] = p
                elif nomme["rang"] == NOMS:  # retrouvé d'abord par son nom : son texte prend la place
                    res = {k if x is not nomme else p["id"]: x if x is not nomme else {**p, "note": x["note"], "sur": x["sur"]} for k, x in res.items()}
        return list(res.values())[:limite]

    def extraits(self, question: str, passages: list[dict]) -> dict[int, dict]:
        """Pour chaque document, l'endroit précis à montrer : les deux lignes du meilleur passage les plus proches de la question, puis la suite."""
        meilleurs: dict[int, dict] = {}
        for p in sorted(passages, key=lambda p: p["rang"] == RESUME):  # le texte du document vaut mieux que son résumé
            if p["rang"] != NOMS:  # retrouvé par son nom : déjà affiché
                meilleurs.setdefault(p["document"], p)
        fenetres = []  # (document, première ligne, texte)
        for d, p in meilleurs.items():
            lignes = p["texte"].split("\n")
            fenetres += [(d, i, " ".join(lignes[i : i + 2])) for i in range(max(1, len(lignes) - 1))]
        rep = {"ok": False}
        if fenetres and not self.panne:
            rep = self.demander({"comparer": question, "textes": [f[2] for f in fenetres], "modele": str(self.modele), "coeurs": self.coeurs()}, 20)
        utiles, notes = racines(question), {}
        for n, (d, i, t) in enumerate(fenetres):
            debuts = cle(t).split()
            note = (rep["notes"][n] if rep["ok"] else 0) + POIDS_MOTS * sum(any(m.startswith(u) for m in debuts) for u in utiles) / max(1, len(utiles))
            if note > notes.get(d, (-1, 0))[0]:
                notes[d] = (note, i)
        res = {}
        for d, p in meilleurs.items():
            i = notes[d][1]
            res[d] = {"page": p["page"], "texte": ("… " if i else "") + "\n".join(p["texte"].split("\n")[i:]), "segments": [s for l in p["segments"][i : i + 2] for s in l], **({"resume": True} if p["rang"] == RESUME else {})}
        return res
