import type { Categorie, Couple, Doc, Reglages, Statut, Suivi, TypeDoc } from './types'

const EUROS = new Intl.NumberFormat('fr-FR', { style: 'currency', currency: 'EUR' })
const EUROS_RONDS = new Intl.NumberFormat('fr-FR', { style: 'currency', currency: 'EUR', maximumFractionDigits: 0 })

export const euros = (v: number | null | undefined) => (v == null ? '–' : EUROS.format(v))
export const eurosRonds = (v: number) => EUROS_RONDS.format(v)

/** « 2026-12-04 » → Date locale, sans décalage de fuseau. */
export const enDate = (iso: string) => new Date(iso.length === 10 ? `${iso}T00:00:00` : iso)

export function dateCourte(iso: string | null | undefined): string {
  return iso ? enDate(iso).toLocaleDateString('fr-FR', { day: 'numeric', month: 'short', year: 'numeric' }) : 'Sans date'
}

/** « 2026-12-30T14:05:12 » → « 30 déc. 2026 à 14:05 ». */
export function moment(iso: string | null | undefined): string {
  if (!iso) return ''
  return iso.length > 10 ? `${dateCourte(iso)} à ${enDate(iso).toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' })}` : dateCourte(iso)
}

/** Aujourd'hui, l'heure suffit : « à 14:05 ». Sinon, le jour : « le 30 déc. ». */
export function heureCourte(iso: string, maintenant = new Date()): string {
  const d = enDate(iso)
  return joursAvant(iso.slice(0, 10), maintenant) === 0 ? `à ${d.toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' })}`
    : `le ${d.toLocaleDateString('fr-FR', { day: 'numeric', month: 'short' })}`
}

export function mois(iso: string, long = false): string {
  return enDate(`${iso.slice(0, 7)}-01`).toLocaleDateString('fr-FR', long ? { month: 'long', year: 'numeric' } : { month: 'short' }).replace('.', '')
}

/** Titre de groupe dans une liste classée par date : « Aujourd’hui », « Hier », « Décembre 2026 ». */
export function periode(iso: string, maintenant = new Date()): string {
  const n = joursAvant(iso.slice(0, 10), maintenant)
  if (n >= 0) return 'Aujourd’hui'
  if (n === -1) return 'Hier'
  const m = mois(iso, true)
  return m[0]!.toUpperCase() + m.slice(1)
}

/** Heure de cet ordinateur, au format gardé par le service. */
export const maintenantIso = (d = new Date()) => new Date(d.getTime() - d.getTimezoneOffset() * 60_000).toISOString().slice(0, 19)

export function joursAvant(iso: string, maintenant = new Date()): number {
  const j = new Date(maintenant.getFullYear(), maintenant.getMonth(), maintenant.getDate())
  return Math.round((enDate(iso).getTime() - j.getTime()) / 86_400_000)
}

export function echeance(iso: string, maintenant = new Date()): string {
  const n = joursAvant(iso, maintenant)
  if (n <= -365) return n > -730 ? 'En retard d’un an' : `En retard de ${Math.floor(-n / 365)} ans`
  if (n < -60) return `En retard de ${Math.floor(-n / 30.4)} mois`
  if (n < -1) return `En retard de ${-n} jours`
  if (n === -1) return 'En retard d’un jour'
  if (n === 0) return 'Aujourd’hui'
  if (n === 1) return 'Demain'
  return `Dans ${n} jours`
}

export function passage(iso: string | null, maintenant = new Date()): string {
  if (!iso) return 'Seulement à votre demande'
  const d = new Date(iso)
  if (d <= maintenant) return 'Dans un instant'
  const heure = d.toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' })
  const n = joursAvant(iso.slice(0, 10), maintenant)
  if (n === 0) return `Aujourd’hui à ${heure}`
  if (n === 1) return `Demain à ${heure}`
  return `${d.toLocaleDateString('fr-FR', { weekday: 'long', day: 'numeric', month: 'long' })} à ${heure}`
}

export function taille(octets: number): string {
  if (octets >= 1024 ** 3) return `${(octets / 1024 ** 3).toLocaleString('fr-FR', { maximumFractionDigits: 1 })} Go`
  return `${Math.round(octets / 1024 ** 2)} Mo`
}

/** Accepte « 1 240,50 », « 1240.5 », « 1.240,50 € ». */
export function lireMontant(t: string): number | null {
  const c = t.replace(/[^\d.,-]/g, '')
  const m = /^(-?)([\d.,]*?)(?:[.,](\d{1,2}))?$/.exec(c)
  if (!m || !(m[2] || m[3])) return null
  return Number(`${m[1]}${m[2]!.replace(/\D/g, '') || '0'}.${m[3] ?? '0'}`)
}

export const pluriel = (n: number, un: string, plusieurs = `${un}s`) => `${n.toLocaleString('fr-FR')} ${n > 1 ? plusieurs : un}`

export const nomFichier = (chemin: string) => chemin.split(/[\\/]/).pop() ?? chemin

export const couples = (r: Reglages): Couple[] => [{ entree: r.entree, sortie: r.sortie }, ...r.autres]
/** Dossiers d'entrée, ou de sortie : plusieurs entrées peuvent partager la même sortie. */
export const dossiersDe = (r: Reglages, lieu: keyof Couple) => [...new Set([...(lieu === 'sortie' ? [principale(r)] : []), ...couples(r).map((c) => c[lieu])])]
export const principale = (r: Reglages) => r.principale || r.sortie
/** Nom court de chaque dossier. Deux noms pareils sont précédés de ce qui les distingue : « Paul › Scans ». */
export function nomsDossiers(chemins: string[]): string[] {
  const morceaux = chemins.map((c) => c.split(/[\\/]/).filter(Boolean))
  const court = (m: string[], n: number) => m.slice(-n).join(' › ')
  return morceaux.map((m) => {
    let n = 1
    while (n < m.length && morceaux.some((x) => x !== m && court(x, n).toLowerCase() === court(m, n).toLowerCase())) n++
    return court(m, n)
  })
}

/** Nom de fichier à montrer, selon le choix de l'utilisateur. Un document pas encore rangé n'a que son nom d'origine. */
let noms: Reglages['noms'] = 'tiroir'
export const retenirNoms = (n: Reglages['noms']) => void (noms = n)
type Nomme = Pick<Doc, 'origine' | 'sortie'>
export const nomDoc = (d: Nomme) => (noms === 'origine' || !d.sortie ? d.origine : nomFichier(d.sortie))
/** L'autre nom, s'il est différent. */
export function autreNom(d: Nomme): string {
  const autre = d.sortie ? (noms === 'origine' ? nomFichier(d.sortie) : d.origine) : ''
  return autre === nomDoc(d) ? '' : autre
}
/** « sous le nom scan_0042.pdf » ou « renommé 2026-12-14_Facture… ». */
export const autreNomDit = (d: Nomme) => autreNom(d) && `${noms === 'origine' ? 'renommé' : 'sous le nom'} ${autreNom(d)}`

/** Catégories du moment, dans l'ordre des onglets. Mises à jour à chaque lecture de l'état du service. */
let categories: Categorie[] = []
export const retenirCategories = (c: Categorie[]) => void (categories = c)
export const nomType = (t: TypeDoc | null) => categories.find((c) => c.cle === (t ?? 'autre'))?.nom ?? 'Autre'
export const nomsType = (t: TypeDoc | null) => categories.find((c) => c.cle === (t ?? 'autre'))?.pluriel ?? 'Autres'

/** Formats proposés dans la fenêtre « Choisir des fichiers ». */
export const FORMATS = '.pdf,.png,.jpg,.jpeg,.tif,.tiff,.bmp,.webp,.docx,.docm,.dotx,.doc,.odt,.ott,.rtf,.txt,.md,.log,.html,.htm,.xlsx,.xlsm,.ods,.csv,.tsv,.pptx,.ppsx,.odp,.eml,.msg'

export const SUIVIS: Record<Suivi, string> = { a_payer: 'À payer', payee: 'Payée', en_attente: 'En attente', accepte: 'Accepté', refuse: 'Refusé' }
export const STATUTS: Record<Statut, string> = {
  attente: 'En file d’attente', lecture: 'Lecture', attente_ia: 'Attend l’IA', ia: 'Lecture par l’IA',
  verifier: 'À vérifier', classe: 'Rangé', doublon: 'En double', erreur: 'Illisible', ignore: 'Mis de côté',
}

export const sansAccent = (t: string) => t.normalize('NFD').replace(/\p{M}/gu, '').toLowerCase()

/** Ce qu'une analyse a donné, en une phrase. */
export function bilan(trouves: number, ranges: number, verifier: number): string {
  if (!trouves) return 'Rien de nouveau.'
  const suite = [ranges > 0 && `${pluriel(ranges, 'rangé')}`, verifier > 0 && `${verifier} à vérifier`].filter(Boolean).join(', ')
  return `${pluriel(trouves, 'nouveau document', 'nouveaux documents')}${suite ? ` : ${suite}` : ''}.`
}
