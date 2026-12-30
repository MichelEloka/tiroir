"""Stockage local : un seul fichier SQLite dans le dossier de l'utilisateur."""

from __future__ import annotations

import json
import re
import sqlite3
import threading
from contextlib import contextmanager, nullcontext
from datetime import datetime
from pathlib import Path

from .categories import Categories
from .nommage import MODELE_DEFAUT

SCHEMA = """
CREATE TABLE IF NOT EXISTS documents(
  id INTEGER PRIMARY KEY,
  empreinte TEXT NOT NULL, origine TEXT NOT NULL, chemin TEXT NOT NULL, source TEXT NOT NULL,
  statut TEXT NOT NULL DEFAULT 'attente', suivi TEXT, methode TEXT, doutes TEXT NOT NULL DEFAULT '[]',
  type TEXT, date_document TEXT, emetteur TEXT, numero TEXT, objet TEXT, date_echeance TEXT,
  total_ht REAL, tva REAL, total_ttc REAL, net_a_payer REAL,
  sortie TEXT, doublon_de INTEGER, pages INTEGER DEFAULT 0, apercus INTEGER DEFAULT 0,
  segments TEXT NOT NULL DEFAULT '[]', sources TEXT NOT NULL DEFAULT '{}', texte TEXT NOT NULL DEFAULT '',
  duree_ms INTEGER DEFAULT 0, avec_ia INTEGER DEFAULT 0, recu TEXT NOT NULL, traite TEXT, date_fichier TEXT,
  courriel INTEGER, regle INTEGER, replacer INTEGER NOT NULL DEFAULT 0, resume TEXT, dossier TEXT, racine TEXT,
  alerte INTEGER NOT NULL DEFAULT 0, rappel INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS i_empreinte ON documents(empreinte);
CREATE INDEX IF NOT EXISTS i_statut ON documents(statut);
CREATE INDEX IF NOT EXISTS i_date ON documents(date_document);
CREATE INDEX IF NOT EXISTS i_sortie ON documents(sortie COLLATE NOCASE);
CREATE INDEX IF NOT EXISTS i_sans_resume ON documents(recu) WHERE resume IS NULL AND statut IN ('classe','verifier');
CREATE INDEX IF NOT EXISTS i_alerte ON documents(alerte) WHERE alerte>0;
CREATE INDEX IF NOT EXISTS i_rappel ON documents(date_echeance) WHERE rappel=0 AND suivi='a_payer';
CREATE VIRTUAL TABLE IF NOT EXISTS recherche USING fts5(nom, emetteur, numero, objet, texte, tokenize="unicode61 remove_diacritics 2");
CREATE TABLE IF NOT EXISTS passages(
  id INTEGER PRIMARY KEY, document INTEGER NOT NULL, rang INTEGER NOT NULL, page INTEGER NOT NULL, texte TEXT NOT NULL, segments TEXT NOT NULL, vecteur BLOB
);
CREATE INDEX IF NOT EXISTS i_passages ON passages(document);
CREATE INDEX IF NOT EXISTS i_sans_vecteur ON passages(id) WHERE vecteur IS NULL;
CREATE INDEX IF NOT EXISTS i_resumes ON passages(document) WHERE rang=-1;
CREATE INDEX IF NOT EXISTS i_noms ON passages(document) WHERE rang=-2;
CREATE VIRTUAL TABLE IF NOT EXISTS passages_mots USING fts5(texte, content='', contentless_delete=1, tokenize="unicode61 remove_diacritics 2");
CREATE TABLE IF NOT EXISTS categories(cle TEXT PRIMARY KEY, nom TEXT NOT NULL, origine TEXT NOT NULL, creee TEXT NOT NULL, vers TEXT);
CREATE TABLE IF NOT EXISTS titres(titre TEXT PRIMARY KEY, categorie TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS courriels(id INTEGER PRIMARY KEY, cle TEXT NOT NULL UNIQUE, nom TEXT NOT NULL, adresse TEXT NOT NULL, objet TEXT NOT NULL, date TEXT);
CREATE TABLE IF NOT EXISTS vus(chemin TEXT PRIMARY KEY, taille INTEGER, modifie REAL);
CREATE TABLE IF NOT EXISTS expediteurs(cle TEXT PRIMARY KEY, nom TEXT NOT NULL, fois INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS journal(id INTEGER PRIMARY KEY, document INTEGER, quand TEXT NOT NULL, action TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY, role TEXT NOT NULL, contenu TEXT NOT NULL, extra TEXT NOT NULL DEFAULT '{}', quand TEXT NOT NULL, conversation INTEGER);
CREATE INDEX IF NOT EXISTS i_messages ON messages(conversation);
CREATE TABLE IF NOT EXISTS conversations(id INTEGER PRIMARY KEY, titre TEXT NOT NULL, debut TEXT NOT NULL, fin TEXT NOT NULL, sujet TEXT);
CREATE TABLE IF NOT EXISTS souvenirs(
  id INTEGER PRIMARY KEY, conversation INTEGER NOT NULL, quand TEXT NOT NULL, genre TEXT NOT NULL, question TEXT NOT NULL, reponse TEXT NOT NULL, utile INTEGER NOT NULL, vecteur BLOB
);
CREATE INDEX IF NOT EXISTS i_souvenir_sans_vecteur ON souvenirs(id) WHERE vecteur IS NULL;
CREATE VIRTUAL TABLE IF NOT EXISTS souvenirs_mots USING fts5(texte, content='', contentless_delete=1, tokenize="unicode61 remove_diacritics 2");
CREATE TABLE IF NOT EXISTS reglages(cle TEXT PRIMARY KEY, valeur TEXT NOT NULL);
"""

# Mises à jour des données. Pour changer SCHEMA, ajouter ici le script qui convertit les bases existantes :
# le premier fait passer de la version 1 à la version 2, et ainsi de suite. Ne jamais modifier un script déjà livré.
EVOLUTIONS: list[str] = [
    # 0.2.0 : l'IA se connecte seule. Un modèle choisi à la main, ou une IA coupée exprès, le reste.
    """UPDATE reglages SET valeur=json_set(valeur, '$.auto', json('false')) WHERE cle='ia' AND json_extract(valeur, '$.modele')<>'';
       UPDATE reglages SET valeur=json_set(valeur, '$.connectee', json('true')) WHERE cle='ia' AND json_extract(valeur, '$.modele')=''""",
    # 0.3.0 : date et heure du fichier (celles du scan). Les passages sont créés par SCHEMA, puis remplis en arrière-plan.
    # Les messages déjà échangés deviennent une conversation par jour.
    # Si le modèle de vecteurs change un jour : UPDATE passages SET vecteur=NULL ; UPDATE souvenirs SET vecteur=NULL
    """ALTER TABLE documents ADD COLUMN date_fichier TEXT;
       UPDATE documents SET date_fichier=(SELECT strftime('%Y-%m-%dT%H:%M:%S', modifie, 'unixepoch', 'localtime') FROM vus WHERE vus.chemin=documents.chemin);
       CREATE TABLE conversations(id INTEGER PRIMARY KEY, titre TEXT NOT NULL, debut TEXT NOT NULL, fin TEXT NOT NULL, sujet TEXT);
       ALTER TABLE messages ADD COLUMN conversation INTEGER;
       INSERT INTO conversations(titre,debut,fin) SELECT substr((SELECT contenu FROM messages q WHERE q.role='user' AND substr(q.quand,1,10)=substr(m.quand,1,10) ORDER BY id LIMIT 1),1,90), MIN(quand), MAX(quand)
         FROM messages m GROUP BY substr(quand,1,10) HAVING SUM(role='user')>0 ORDER BY 2;
       UPDATE messages SET conversation=(SELECT id FROM conversations WHERE substr(debut,1,10)=substr(quand,1,10))""",
    # 0.5.0 : e-mail d'origine, règle appliquée, copie à déplacer. Les nouvelles tables sont créées par SCHEMA.
    """ALTER TABLE documents ADD COLUMN courriel INTEGER; ALTER TABLE documents ADD COLUMN regle INTEGER;
       ALTER TABLE documents ADD COLUMN replacer INTEGER NOT NULL DEFAULT 0""",
    # 0.6.0 : résumé écrit par l'IA locale. NULL : à faire ; vide : rien de sûr à en dire.
    # Dossier d'entrée où le document est arrivé, et son dossier de sortie : jusqu'ici, il n'y en avait qu'un de chaque.
    """ALTER TABLE documents ADD COLUMN resume TEXT; ALTER TABLE documents ADD COLUMN dossier TEXT; ALTER TABLE documents ADD COLUMN racine TEXT;
       UPDATE documents SET dossier=e.d, racine=s.d FROM (SELECT json_extract(valeur, '$') d FROM reglages WHERE cle='entree') e, (SELECT json_extract(valeur, '$') d FROM reglages WHERE cle='sortie') s
         WHERE source='dossier' AND e.d<>'' AND s.d<>'' AND lower(substr(chemin, 1, length(rtrim(e.d, '\\/'))))=lower(rtrim(e.d, '\\/')) AND substr(chemin, length(rtrim(e.d, '\\/'))+1, 1) IN ('\\', '/')""",
    # 0.7.0 : devis ou facture à annoncer, voir alertes.py ; échéance déjà annoncée.
    # Dossier de sortie principal : jusqu'ici, celui du premier dossier d'entrée.
    """ALTER TABLE documents ADD COLUMN alerte INTEGER NOT NULL DEFAULT 0; ALTER TABLE documents ADD COLUMN rappel INTEGER NOT NULL DEFAULT 0;
       INSERT OR REPLACE INTO reglages SELECT 'principale', valeur FROM reglages WHERE cle='sortie'""",
]


def nom_actuel(d: dict) -> str:
    """Le nom donné par Tiroir, ou le nom d'origine tant que le document n'est pas rangé."""
    return Path(d["sortie"]).name if d["sortie"] else d["origine"]


class DonneesTropRecentes(Exception):
    """La base vient d'une version plus récente : l'ouvrir pourrait l'abîmer."""


LEGERES = (
    "id, origine, source, statut, suivi, methode, doutes, type, date_document, emetteur, numero, objet, date_echeance, "
    "total_ht, tva, total_ttc, net_a_payer, sortie, doublon_de, pages, apercus, duree_ms, avec_ia, recu, traite, date_fichier, courriel, regle, resume, dossier"
)

NOMS = -2  # rang du passage qui garde les deux noms d'un document

DEFAUTS = {
    "pret": False,
    "entree": "",
    "sortie": "",
    "principale": "",  # sortie des fichiers glissés dans Tiroir et des e-mails
    "autres": [],  # autres dossiers d'entrée, chacun avec sa sortie, voir dossiers.py
    "frequence": {"mode": "continu", "heure": "20:00", "jour": 0},
    "modele": MODELE_DEFAUT,
    "mes_noms": [],
    "ia": {"connectee": True, "auto": True, "moteur": "", "modele": "", "usage": "econome", "repos": 120, "carte_graphique": True, "resumes": True, "reponses": "developpees"},
    "coeurs": 0,
    "veille": "",  # « oui » : Tiroir démarre avec Windows et reste quand sa fenêtre se ferme ; « non » ; vide : pas encore demandé
    "alertes": {"documents": True, "echeances": True, "sources": True},  # voir alertes.py
    "alerte_jours": 7,
    "rappels": {},  # source déconnectée → dernier rappel
    "theme": "auto",
    "affichage": "liste",  # des documents : « liste », « serree » ou « dossiers »
    "noms": "tiroir",  # des fichiers affichés : « tiroir » (nouveau nom) ou « origine »
    "maj": {"auto": True, "vue": "", "reportee": "", "tentee": ""},  # versions lue et en cours d'installation, jour du dernier « Plus tard »
    "dernier_passage": None,
    "regles": [],  # règles de nom de l'utilisateur, voir regles_nom.py
    "messagerie": {"actif": False, "client": "", "surveiller": "deux", "filtres": [], "tous": False, "texte": False, "remonter": 7, "frequence": {"mode": "continu", "heure": "20:00", "jour": 0}},
    "passages": {},  # dernier passage de chaque règle et de la messagerie
}


def maintenant() -> str:
    return datetime.now().isoformat(timespec="seconds")


class Base:
    def __init__(self, fichier: Path):
        fichier.parent.mkdir(parents=True, exist_ok=True)
        self.verrou, self.fichier, self.categories = threading.RLock(), fichier, Categories(self)
        self.c = sqlite3.connect(fichier, check_same_thread=False, isolation_level=None)
        self.c.row_factory = sqlite3.Row
        self.c.create_function("nom_de", 1, lambda chemin: Path(chemin).name, deterministic=True)  # pour trier par nom
        try:
            self._mettre_a_jour(fichier)
        except BaseException:
            self.c.close()
            raise

    def _mettre_a_jour(self, fichier: Path) -> None:
        actuelle = 1 + len(EVOLUTIONS)
        neuve = not self.un("SELECT 1 FROM sqlite_master WHERE name='documents'")
        version = actuelle if neuve else max(1, self.un("PRAGMA user_version")["user_version"])
        if version > actuelle:
            raise DonneesTropRecentes("Vos données viennent d'une version plus récente de Tiroir. Installez cette version ou une plus récente.")
        self.c.executescript("PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL; PRAGMA cache_size=-2000;")
        if version < actuelle:
            copie = fichier.with_name(f"{fichier.stem}-sauvegarde-v{version}.db")
            copie.unlink(missing_ok=True)
            self.c.execute("VACUUM INTO ?", (str(copie),))
            for n in range(version, actuelle):  # tout ou rien : une coupure laisse la version précédente intacte
                try:
                    self.c.executescript(f"BEGIN; {EVOLUTIONS[n - 1]}; PRAGMA user_version={n + 1}; COMMIT;")
                except sqlite3.Error:
                    if self.c.in_transaction:
                        self.c.execute("ROLLBACK")
                    raise
        self.c.executescript(f"{SCHEMA} PRAGMA user_version={actuelle};")
        if version < actuelle:
            with self.transaction():  # le contenu de l'index peut avoir changé d'une version à l'autre
                for d in self.lire("SELECT id FROM documents WHERE id IN (SELECT rowid FROM recherche)"):
                    self.indexer(d["id"])

    def fermer(self) -> None:
        with self.verrou:
            self.c.close()

    def lire(self, sql: str, *args) -> list[dict]:
        with self.verrou:
            return [dict(r) for r in self.c.execute(sql, args)]

    def un(self, sql: str, *args) -> dict | None:
        r = self.lire(sql, *args)
        return r[0] if r else None

    def ecrire(self, sql: str, *args) -> int:
        with self.verrou:
            return self.c.execute(sql, args).lastrowid

    @contextmanager
    def transaction(self):
        """Tout ou rien, et une seule écriture sur le disque."""
        with self.verrou:
            self.c.execute("BEGIN")
            try:
                yield
            except BaseException:
                self.c.execute("ROLLBACK")
                raise
            self.c.execute("COMMIT")

    # ---- réglages

    def reglages(self) -> dict:
        res = json.loads(json.dumps(DEFAUTS))
        for r in self.lire("SELECT cle, valeur FROM reglages"):
            v = json.loads(r["valeur"])
            if isinstance(res.get(r["cle"]), dict):
                res[r["cle"]].update(v)
            elif r["cle"] in res:
                res[r["cle"]] = v
        return res

    def regler(self, **valeurs) -> None:
        for c, v in valeurs.items():
            self.ecrire("INSERT OR REPLACE INTO reglages VALUES(?,?)", c, json.dumps(v, ensure_ascii=False))

    # ---- documents

    def ajouter(self, **v) -> int:
        v.setdefault("recu", maintenant())
        return self.ecrire(f"INSERT INTO documents({','.join(v)}) VALUES({','.join('?' * len(v))})", *v.values())

    def changer(self, ident: int, **v) -> None:
        if not v:
            return
        self.ecrire(f"UPDATE documents SET {','.join(f'{c}=?' for c in v)} WHERE id=?", *v.values(), ident)

    def document(self, ident: int) -> dict | None:
        return self.un("SELECT * FROM documents WHERE id=?", ident)

    def indexer(self, ident: int) -> None:
        d = self.document(ident)
        genre = self.categories.toutes().get(d["type"] if d["type"] != "autre" else "", {})
        mail = self.un("SELECT nom, adresse, objet FROM courriels WHERE id=?", d["courriel"]) or {}
        nom = " ".join(filter(None, (d["origine"], Path(d["sortie"]).name if d["sortie"] else "", genre.get("nom"), genre.get("pluriel"), *mail.values())))
        with self.verrou:
            self.c.execute("DELETE FROM recherche WHERE rowid=?", (ident,))
            self.c.execute(
                "INSERT INTO recherche(rowid,nom,emetteur,numero,objet,texte) VALUES(?,?,?,?,?,?)",
                (ident, nom, d["emetteur"] or "", d["numero"] or "", d["objet"] or "", d["texte"]),
            )
        self.nommer(ident, d)

    def nommer(self, ident: int, d: dict) -> None:
        """Garde les deux noms avec les passages : une question peut citer l'ancien comme le nouveau, même d'un document illisible."""
        noms = " / ".join(dict.fromkeys(" ".join(re.split(r"[\s_-]+", Path(n).stem)) for n in (nom_actuel(d), d["origine"])))
        with self.verrou, nullcontext() if self.c.in_transaction else self.transaction():
            if self.un("SELECT 1 FROM passages WHERE document=? AND rang=-2 AND texte=?", ident, noms):
                return
            self.ecrire("DELETE FROM passages_mots WHERE rowid IN (SELECT id FROM passages WHERE document=? AND rang=-2)", ident)
            self.ecrire("DELETE FROM passages WHERE document=? AND rang=-2", ident)
            i = self.ecrire("INSERT INTO passages(document,rang,page,texte,segments) VALUES(?,?,0,?,'[]')", ident, NOMS, noms)
            self.ecrire("INSERT INTO passages_mots(rowid,texte) VALUES(?,?)", i, noms)

    def noter(self, ident: int | None, action: str) -> None:
        self.ecrire("INSERT INTO journal(document,quand,action) VALUES(?,?,?)", ident, maintenant(), action)

    def connus(self) -> dict[str, tuple[str, int]]:
        """Expéditeurs déjà validés : identifiant ou nom normalisé -> (nom, nombre de validations)."""
        return {r["cle"]: (r["nom"], r["fois"]) for r in self.lire("SELECT * FROM expediteurs WHERE nom<>''")}

    def retenir(self, cle: str, nom: str) -> None:
        """Un identifiant vu chez deux expéditeurs est celui du destinataire : il est écarté pour de bon."""
        deja = self.un("SELECT nom FROM expediteurs WHERE cle=?", cle)
        if deja and ":" in cle and deja["nom"].casefold() != nom.casefold():
            self.ecrire("UPDATE expediteurs SET nom='', fois=0 WHERE cle=?", cle)
        else:
            self.ecrire("INSERT INTO expediteurs VALUES(?,?,1) ON CONFLICT(cle) DO UPDATE SET nom=excluded.nom, fois=fois+1", cle, nom)
