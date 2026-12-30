import { expect, test } from 'vitest'
import { bilan, echeance, sansAccent } from './format'
import { numeros } from './pagination'

test('les numéros de page restent courts, avec la première et la dernière', () => {
  expect(numeros(0, 1)).toEqual([0])
  expect(numeros(0, 13)).toEqual([0, 1, null, 12])
  expect(numeros(6, 13)).toEqual([0, null, 5, 6, 7, null, 12])
  expect(numeros(12, 13)).toEqual([0, null, 11, 12])
  for (let p = 0; p < 40; p++) expect(numeros(p, 40).filter((n) => n !== null)).toContain(p)
})

test('une analyse se résume en une phrase', () => {
  expect(bilan(0, 0, 0)).toBe('Rien de nouveau.')
  expect(bilan(1, 1, 0)).toBe('1 nouveau document : 1 rangé.')
  expect(bilan(5, 3, 2)).toBe('5 nouveaux documents : 3 rangés, 2 à vérifier.')
  expect(bilan(2, 0, 0)).toBe('2 nouveaux documents.') // déjà connus : ni rangés, ni à vérifier
})

test('la recherche rapide ignore accents et majuscules', () => expect(sansAccent('Évènement À Reçu')).toBe('evenement a recu'))

test('un vieux retard se dit en mois ou en années', () => {
  const j = new Date(2026, 11, 30)
  expect(['2026-10-31', '2026-10-01', '2025-12-30', '2023-04-18'].map((d) => echeance(d, j))).toEqual(['En retard de 60 jours', 'En retard de 2 mois', 'En retard d’un an', 'En retard de 3 ans'])
})
