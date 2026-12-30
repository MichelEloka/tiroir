"""Conversations passées : gardées, titrées, classées par sujet et datées. L'assistant les retrouve comme les documents.

Une ancienne réponse de l'IA n'est jamais une preuve : elle est transmise avec sa date, à part des documents, qui font foi.
Les totaux d'hier et les « je n'ai pas trouvé » restent consultables, mais ne sont pas transmis à l'IA : ils la tromperaient.
"""

from __future__ import annotations

import json
import re
from collections import Counter

from .base import Base, maintenant, nom_actuel
from .regles import cle

COLONNES = "id, conversation, quand, genre, question, reponse, utile"
# Deux questions se ressemblent plus facilement qu'une question et un document : on exige une note plus haute.
# Mesuré avec 12 notes et 69 questions sans rapport : 0,1 en rappelle 6 à tort, 0,04 en rappelle 14 mais retrouve plus de reformulations.
EXIGENCE, SOUPLE = 0.1, 0.04
ECHEC = re.compile(  # l'IA n'a pas su répondre : ne pas le lui répéter, le document manquant est peut-être arrivé depuis
    r" (?:rien trouve|pas d informations?|aucune? (?:document|information|mention)|ne (?:trouve|sais|dispose|permet|permettent|contient|contiennent|mentionne|mentionnent|precise|precisent|figure|figurent) pas"
    r"|n (?:ai|est|sont|indique|indiquent) pas (?:trouve|indique|mentionne|precise)?e?s?) ")


class Conversations:
    def __init__(self, base: Base, passages):
        self.base, self.passages = base, passages
        for m in base.lire("SELECT id, conversation, contenu, quand FROM messages WHERE role='user' AND conversation NOT IN (SELECT conversation FROM souvenirs)"):
            r = base.un("SELECT role, contenu, extra FROM messages WHERE id>? AND conversation=? ORDER BY id LIMIT 1", m["id"], m["conversation"])
            extra = json.loads(r["extra"]) if r and r["role"] == "assistant" else {"methode": "souvenir"}
            if extra.get("methode") != "souvenir":  # conversation tenue avec une version précédente
                self.retenir(m["id"], m["conversation"], m["contenu"], r["contenu"], extra.get("methode") or "calcul", extra.get("sources") or [], m["quand"])

    # ---- rangement

    def ouvrir(self, ident: int | None, question: str) -> int:
        if ident and self.base.un("SELECT 1 FROM conversations WHERE id=?", ident):
            return ident
        titre = " ".join(question.split())
        quand = maintenant()
        return self.base.ecrire("INSERT INTO conversations(titre,debut,fin) VALUES(?,?,?)", titre if len(titre) <= 90 else titre[:89] + "…", quand, quand)

    def retenir(self, message: int, conversation: int, question: str, reponse: str, genre: str, sources: list[int], quand: str | None = None) -> None:
        """Ajoute un échange à la mémoire, et remet à jour la date et le sujet de sa conversation."""
        quand = quand or maintenant()
        reponse = "" if genre == "note" else reponse
        docs = self.base.lire(f"SELECT type, emetteur, origine, sortie FROM documents WHERE id IN ({','.join('?' * len(sources))})", *sources)
        utile = genre == "note" or (genre == "ia" and not ECHEC.search(f" {cle(reponse)} "))
        noms = " ".join(f"{d['emetteur'] or ''} {nom_actuel(d)} {d['origine']}" for d in docs)
        with self.base.transaction():
            self.base.ecrire("INSERT OR REPLACE INTO souvenirs(id,conversation,quand,genre,question,reponse,utile) VALUES(?,?,?,?,?,?,?)", message, conversation, quand, genre, question, reponse, int(utile))
            self.base.ecrire("INSERT INTO souvenirs_mots(rowid,texte) VALUES(?,?)", message, f"{question} {reponse} {noms}")
        cites = self.base.lire("SELECT d.type t FROM messages m, json_each(m.extra, '$.sources') s JOIN documents d ON d.id=s.value WHERE m.conversation=? AND d.type IS NOT NULL", conversation)
        sujet = Counter(d["t"] for d in cites).most_common(1)
        sujet = sujet[0][0] if sujet else "note" if self.base.un("SELECT 1 FROM souvenirs WHERE conversation=? AND genre='note'", conversation) else None
        self.base.ecrire("UPDATE conversations SET fin=?, sujet=? WHERE id=?", quand, sujet, conversation)

    def supprimer(self, ident: int | None = None) -> None:
        """Une conversation, ou toutes. L'assistant l'oublie complètement."""
        ou, args = ("WHERE conversation=?", (ident,)) if ident else ("", ())
        with self.base.transaction():
            self.base.ecrire(f"DELETE FROM souvenirs_mots WHERE rowid IN (SELECT id FROM souvenirs {ou})", *args)
            self.base.ecrire(f"DELETE FROM souvenirs {ou}", *args)
            self.base.ecrire(f"DELETE FROM messages {ou}", *args)
            self.base.ecrire(f"DELETE FROM conversations {ou.replace('conversation', 'id')}", *args)

    # ---- consultation

    def lister(self, q: str = "", document: int | None = None, limite: int = 200) -> list[dict]:
        ou, args, ordre = "1", [], None
        if q.strip():
            ordre = list(dict.fromkeys(s["conversation"] for s in self._proches(q, 50)))
            ou, args = f"c.id IN ({','.join('?' * len(ordre))})", ordre
        if document:
            ou += " AND c.id IN (SELECT m.conversation FROM messages m, json_each(m.extra, '$.sources') s WHERE s.value=?)"
            args = [*args, document]
        res = self.base.lire(
            f"SELECT c.*, (SELECT COUNT(*) FROM messages m WHERE m.conversation=c.id AND role='user') questions FROM conversations c WHERE {ou} ORDER BY fin DESC, id DESC LIMIT ?", *args, limite)
        return sorted(res, key=lambda c: ordre.index(c["id"])) if ordre else res

    # ---- recherche

    def lire(self, ids: list[int]) -> list[dict]:
        lignes = {s["id"]: s for s in self.base.lire(f"SELECT {COLONNES} FROM souvenirs WHERE id IN ({','.join('?' * len(ids))})", *ids)}
        return [lignes[i] for i in ids if i in lignes]

    def _proches(self, question: str, limite: int, exigence: float = 0) -> list[dict]:
        notes, sur, doute = self.passages.noter(question, "souvenirs", None, limite)
        mini = sur + exigence if exigence else sur if max(notes.values(), default=0) >= sur else doute
        ids = [i for i in sorted(notes, key=notes.get, reverse=True) if notes[i] >= mini][:limite]
        return self.lire(ids)

    def rappeler(self, question: str, sauf: list[int], repondu: bool, limite: int = 2) -> list[dict]:
        """Échanges passés qui peuvent éclairer cette question. Les notes de l'utilisateur d'abord. `repondu` : des documents répondent déjà."""
        res = [s for s in self._proches(question, 12, EXIGENCE if repondu else SOUPLE) if s["utile"] and s["id"] not in sauf]
        return sorted(res, key=lambda s: s["genre"] != "note")[:limite]

    def retrouver(self, sujet: str, du: str = "", au: str = "", limite: int = 8) -> list[dict]:
        """« De quoi avons-nous parlé hier ? », « Qu'avons-nous dit sur le bail ? »"""
        if sujet:
            return [s for s in self._proches(sujet, 60) if (du or "") <= s["quand"] <= (au or "9")][:limite]
        return self.base.lire(f"SELECT {COLONNES} FROM souvenirs WHERE quand BETWEEN ? AND ? ORDER BY id DESC LIMIT ?", du or "", au or "9", limite)
