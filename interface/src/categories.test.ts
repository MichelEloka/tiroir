import { beforeAll, expect, test } from 'vitest'
import { nomsType, nomType, retenirCategories } from './format'
import { champsVisibles } from './pages/Fiche'
import { resume } from './pages/Regles'
import { parCategorie } from './pages/TableauDeBord'
import type { Categorie, Regle } from './types'

const cat = (cle: string, nom: string, pluriel: string): Categorie => ({ cle, nom, pluriel, genre: 'm', origine: 'base', creee: null })
beforeAll(() => retenirCategories([cat('facture', 'Facture', 'Factures'), cat('plan', 'Plan', 'Plans'), cat('autre', 'Autre', 'Autres')]))

test('noms des catégories, même ajoutées ou disparues', () => {
  expect([nomType('plan'), nomsType('plan'), nomType(null), nomsType('disparue')]).toEqual(['Plan', 'Plans', 'Autre', 'Autres'])
  expect(champsVisibles('plan')).toEqual(['emetteur', 'date_document', 'numero', 'objet'])
})

test('une règle en une phrase', () => {
  const r: Regle = { nom: 'Plans', actif: true, si: { nom: 'atelier', extensions: ['.dwg'], type: '', emetteur: '', texte: '' }, categorie: 'plan', direct: true, modele: null, frequence: { mode: 'semaine', heure: '08:00', jour: 4 } }
  expect(resume(r)).toBe('.dwg et nom « atelier » : rangé dans Plans, jamais à vérifier, chaque vendredi à 08:00')
  expect(resume({ ...r, categorie: '', direct: false, frequence: null })).toContain('aucun changement')
})

test('petites catégories regroupées', () => {
  expect(parCategorie([{ type: 'plan', n: 1 }, { type: 'facture', n: 4 }]).map((x) => x.nom)).toEqual(['Factures', 'Plans'])
  const l = parCategorie(Array.from({ length: 12 }, (_, i) => ({ type: 'plan', n: i + 1 })))
  expect([l.length, l.at(-1)!.nom, l.reduce((s, x) => s + x.montant, 0)]).toEqual([6, '7 autres catégories', 78])
})
