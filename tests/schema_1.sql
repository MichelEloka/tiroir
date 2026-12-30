-- Copie figée des données de la version 0.1.0. Ne pas modifier : elle sert à essayer les mises à jour.
CREATE TABLE IF NOT EXISTS documents(
  id INTEGER PRIMARY KEY,
  empreinte TEXT NOT NULL, origine TEXT NOT NULL, chemin TEXT NOT NULL, source TEXT NOT NULL,
  statut TEXT NOT NULL DEFAULT 'attente', suivi TEXT, methode TEXT, doutes TEXT NOT NULL DEFAULT '[]',
  type TEXT, date_document TEXT, emetteur TEXT, numero TEXT, objet TEXT, date_echeance TEXT,
  total_ht REAL, tva REAL, total_ttc REAL, net_a_payer REAL,
  sortie TEXT, doublon_de INTEGER, pages INTEGER DEFAULT 0, apercus INTEGER DEFAULT 0,
  segments TEXT NOT NULL DEFAULT '[]', sources TEXT NOT NULL DEFAULT '{}', texte TEXT NOT NULL DEFAULT '',
  duree_ms INTEGER DEFAULT 0, avec_ia INTEGER DEFAULT 0, recu TEXT NOT NULL, traite TEXT
);
CREATE INDEX IF NOT EXISTS i_empreinte ON documents(empreinte);
CREATE INDEX IF NOT EXISTS i_statut ON documents(statut);
CREATE INDEX IF NOT EXISTS i_date ON documents(date_document);
CREATE VIRTUAL TABLE IF NOT EXISTS recherche USING fts5(nom, emetteur, numero, objet, texte, tokenize="unicode61 remove_diacritics 2");
CREATE TABLE IF NOT EXISTS vus(chemin TEXT PRIMARY KEY, taille INTEGER, modifie REAL);
CREATE TABLE IF NOT EXISTS expediteurs(cle TEXT PRIMARY KEY, nom TEXT NOT NULL, fois INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS journal(id INTEGER PRIMARY KEY, document INTEGER, quand TEXT NOT NULL, action TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY, role TEXT NOT NULL, contenu TEXT NOT NULL, extra TEXT NOT NULL DEFAULT '{}', quand TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS reglages(cle TEXT PRIMARY KEY, valeur TEXT NOT NULL);
