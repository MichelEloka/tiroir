import { expect, test } from 'vitest'
import { trier } from './MiseAJour'

test('sépare les nouveautés des corrections', () => {
  expect(trier(['Relances automatiques.', 'Correction : les avoirs étaient comptés deux fois.'])).toEqual([
    ['Nouveau', ['Relances automatiques.']],
    ['Corrigé', ['Les avoirs étaient comptés deux fois.']],
  ])
  expect(trier(['Correction : essai.'])).toEqual([['Corrigé', ['Essai.']]])
  expect(trier([])).toEqual([])
})
