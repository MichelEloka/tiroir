import { expect, test } from 'vitest'
import { mentions } from './mentions'

const a = { origine: 'scan_0042.pdf', sortie: 'C:\\Classement\\2026\\2026-12-04_Facture_Plomberie (2).pdf' }
const b = { origine: 'scan_0042.pdf.pdf', sortie: null }

test('l’ancien et le nouveau nom mènent au document', () => {
  expect(mentions('Le fichier SCAN_0042.pdf, page 1.', [a])).toEqual(['Le fichier ', { doc: a, nom: 'SCAN_0042.pdf' }, ', page 1.'])
  expect(mentions('Voir 2026-12-04_Facture_Plomberie (2).pdf', [a])).toEqual(['Voir ', { doc: a, nom: '2026-12-04_Facture_Plomberie (2).pdf' }])
})

test('le nom le plus long l’emporte, et un texte sans fichier reste entier', () => {
  expect(mentions('scan_0042.pdf.pdf', [a, b])).toEqual([{ doc: b, nom: 'scan_0042.pdf.pdf' }])
  expect(mentions('Rien ici : autre.pdf', [a])).toEqual(['Rien ici : autre.pdf'])
  expect(mentions('scan_0042.pdf', [])).toEqual(['scan_0042.pdf'])
})
