/** Clé d'une catégorie : « facture », « contrat », ou celle d'une catégorie ajoutée. */
export type TypeDoc = string
export interface Categorie { cle: TypeDoc; nom: string; pluriel: string; genre: 'm' | 'f'; origine: 'base' | 'tiroir' | 'utilisateur'; creee: string | null }
export type Statut = 'attente' | 'lecture' | 'attente_ia' | 'ia' | 'verifier' | 'classe' | 'doublon' | 'erreur' | 'ignore'
export type Suivi = 'a_payer' | 'payee' | 'en_attente' | 'accepte' | 'refuse'

export interface Champs {
  type: TypeDoc | null
  date_document: string | null
  emetteur: string | null
  numero: string | null
  objet: string | null
  date_echeance: string | null
  total_ht: number | null
  tva: number | null
  total_ttc: number | null
  net_a_payer: number | null
}
export type NomChamp = keyof Champs

export interface Doc extends Champs {
  id: number
  origine: string
  source: 'dossier' | 'depot' | 'assistant' | 'e-mail'
  statut: Statut
  suivi: Suivi | null
  methode: 'texte' | 'ocr' | 'facturx' | 'fichier' | null
  sortie: string | null
  doublon_de: number | null
  pages: number
  apercus: number
  duree_ms: number
  avec_ia: number
  recu: string
  traite: string | null
  date_fichier: string | null
  /** Écrit par l'IA locale. « null » : pas encore fait ; vide : rien de sûr à en dire. */
  resume: string | null
  /** Dossier d'entrée où il est arrivé. */
  dossier: string | null
}

/** Passage retrouvé dans un document, avec sa place exacte dans la page. */
export interface Extrait { page: number; texte: string; segments: number[]; resume?: boolean }

export interface Segment { p: number; x: number; y: number; w: number; h: number; t: string }

export interface DocComplet extends Doc {
  segments: Segment[]
  sources: Partial<Record<NomChamp, number[]>>
  doutes: [NomChamp | '' | 'fichier', string][]
  journal: { quand: string; action: string }[]
  texte: string
  original_present: boolean
  chemin: string
  conversations: Conversation[]
  /** E-mail qui a apporté ce document. */
  mail: { nom: string; adresse: string; objet: string; date: string | null } | null
  regle_nom: string | null
  resume_demande: boolean
  /** Différent de zéro : devis ou facture pas encore vu. */
  alerte: number
}

export interface Modele {
  elements: string[]
  separateur: string
  espaces: string
  format_date: string
  dossiers: string[]
}
export interface Frequence { mode: 'continu' | 'heure' | 'jour' | 'semaine' | 'manuel'; heure: string; jour: number }

/** Règle de l'utilisateur : quels fichiers, puis quoi en faire et quand. */
export interface Regle {
  id?: number
  nom: string
  actif: boolean
  si: { nom: string; extensions: string[]; type: TypeDoc; emetteur: string; texte: string }
  categorie: TypeDoc
  direct: boolean
  modele: Modele | null
  frequence: Frequence | null
}
export interface EssaiRegle { attente: number; fichiers: string[]; ranges: number; exemples: { avant: string; nom: string; dossier: string }[] }

/** Une ligne : ce qui est vide ne compte pas. `motif` : ce sont des expressions régulières. */
export interface FiltreMail { expediteur: string; titre: string; motif?: boolean }
export interface ReglagesMessagerie {
  actif: boolean; client: string; surveiller: 'expediteurs' | 'titres' | 'deux'; filtres: FiltreMail[]; tous: boolean; texte: boolean; remonter: number; frequence: Frequence
}
/** Tiroir est-il relié à la messagerie, là, maintenant ? */
export interface Lien { etat: 'connectee' | 'fermee' | 'panne' | 'a_connecter' | 'impossible' | 'absente'; client: string; nom: string }
export interface EtatMessagerie { en_cours: boolean; message: string; recus: number; dernier: string | null | undefined; lien: Lien }
export interface Messagerie { clients: { id: string; nom: string; utilisable: boolean; ouvert: boolean }[]; reglages: ReglagesMessagerie; etat: EtatMessagerie }

export interface Couple { entree: string; sortie: string }
export interface Reglages {
  pret: boolean
  entree: string
  sortie: string
  /** Dossier de sortie des fichiers glissés dans Tiroir et des e-mails. */
  principale: string
  /** Autres dossiers d'entrée, chacun avec sa sortie. */
  autres: Couple[]
  frequence: Frequence
  modele: Modele
  mes_noms: string[]
  ia: { connectee: boolean; auto: boolean; moteur: string; modele: string; usage: 'econome' | 'toujours'; repos: number; carte_graphique: boolean; resumes: boolean; reponses: 'developpees' | 'courtes' }
  coeurs: number
  /** Démarrer avec Windows et rester en arrière-plan. Vide : pas encore demandé. */
  veille: '' | 'oui' | 'non'
  alertes: { documents: boolean; echeances: boolean; sources: boolean }
  alerte_jours: number
  theme: 'auto' | 'clair' | 'sombre'
  affichage: 'liste' | 'serree' | 'dossiers'
  /** Nom de fichier montré : celui donné par Tiroir, ou celui d'origine. */
  noms: 'tiroir' | 'origine'
  maj: { auto: boolean }
  regles: Regle[]
  messagerie: ReglagesMessagerie
}

export interface VersionTiroir { version: string; date: string; points: string[] }

export interface Etat {
  version: string
  pret: boolean
  reglages: Reglages
  compte: { verifier: number; classe: number; doublon: number; file: number }
  en_cours: { id: number; origine: string; statut: Statut; source: string }[]
  ia: { etat: 'deconnectee' | 'absente' | 'veille' | 'chargement' | 'prete' | 'travail'; modele: string; nom: string; parametres: string; /** Ce modèle se trompe souvent : Tiroir s'en tient à des réponses courtes. */ courtes: boolean; moteur: string; memoire: number; vitesse: number }
  modeles_dossier: string
  telechargement: { id: string; nom: string; fait: number; total: number; erreur: string } | null
  /** Mise à jour de Tiroir : « version » est vide s'il est à jour. */
  maj: {
    version: string | null; taille: number; correction: boolean; versions: VersionTiroir[]
    phase: '' | 'telechargement' | 'prete' | 'installation'; fait: number; erreur: string; verifiee: string | null; proposer: boolean
  }
  nouveautes: VersionTiroir[]
  passages: { passages: number; attente: number; souvenirs: number; sens: boolean; resumes: number; a_resumer: number }
  prochain: string | null
  message: string
  memoire: { totale: number; libre: number; service: number; lecture: number; ia: number }
  coeurs: { utilises: number; conseilles: number; total: number }
  /** Nom du service en ligne qui synchronise chaque dossier, vide s'il n'y en a pas. */
  nuage: Couple & { principale: string; autres: Couple[] }
  proposes: Couple
  echeances: Doc[]
  /** Devis et factures pas encore vus. « windows » : ses notifications sont permises. « aller » : la page demandée depuis Windows. */
  alertes: { n: number; nouveaux: Doc[]; windows: boolean; aller: { n: number; route: string } }
  veille: { choix: Reglages['veille']; demarre: boolean }
  categories: Categorie[]
  messagerie: EtatMessagerie
}

/** Modèle essayé avec Tiroir, avec l'avis calculé pour cet ordinateur. */
export interface ModeleConseille {
  id: string; nom: string; parametres: string; surnom: string; fichier: string; taille: number; attente: string; justes: number; sur: number
  etat: 'conseille' | 'possible' | 'prudence' | 'impossible'; raison: string; present: boolean
}
export interface Catalogue { pc: string; modeles: ModeleConseille[] }

export interface ModeleIa { moteur: string; modele: string; nom: string; parametres: string; taille: number; avis: 'adapte' | 'juste' | 'lourd' }

export interface Tableau {
  du: string
  au: string
  documents: number
  classes: number
  sans_ia: number
  automatiques: number
  depenses: number
  factures: number
  a_payer: { n: number; montant: number; retard_n: number; retard: number }
  mois: { mois: string; montant: number }[]
  fournisseurs: { nom: string; montant: number; n: number }[]
  autres_fournisseurs: { n: number; montant: number }
  types: { type: TypeDoc; n: number }[]
  echeances: Doc[]
  devis: Doc[]
}

export interface Classement {
  types: Partial<Record<TypeDoc, number>>
  annees: { annee: string; n: number }[]
  mois: { mois: string; n: number }[]
  emetteurs: { nom: string; n: number; dernier: string | null }[]
  sans_emetteur: number
}

export interface Message {
  id: number
  role: 'user' | 'assistant'
  contenu: string
  documents: Doc[]
  quand: string
  methode?: Methode
  extraits?: Record<number, Extrait>
  souvenirs?: Souvenir[]
  voir?: Voir | null
}
/** Tous les documents dont parle une réponse, quand elle n'en montre que quelques-uns. */
export interface Voir { total: number; filtres: Record<string, string | number | boolean> }
export type Methode = 'calcul' | 'compte' | 'recherche' | 'ia' | 'note' | 'souvenir'

/** Échange passé, ou note de l'utilisateur (« Retiens que… »). */
export interface Souvenir { id: number; conversation: number; quand: string; genre: Methode; question: string; reponse: string }

export interface Conversation { id: number; titre: string; debut: string; fin: string; sujet: TypeDoc | null; questions: number }
