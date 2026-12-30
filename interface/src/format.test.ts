import { expect, test } from 'vitest'
import { dateCourte, dossiersDe, echeance, heureCourte, joursAvant, lireMontant, nomsDossiers, passage, pluriel, taille, maintenantIso, periode } from './format'
import { graduations } from './graphiques'
import { champsVisibles } from './pages/Fiche'
import type { Reglages } from './types'

const J = new Date(2026, 11, 30, 12)

test('montants saisis à la française', () => {
  expect(['1 240,50', '1240.5', '1.240,50 €', '12', '-3,2', 'abc', ''].map(lireMontant)).toEqual([1240.5, 1240.5, 1240.5, 12, -3.2, null, null])
})
test('dates sans décalage de fuseau', () => {
  expect(dateCourte('2026-01-01')).toBe('1 janv. 2026')
  expect(joursAvant('2026-12-31', J)).toBe(1)
  expect(joursAvant('2027-03-29', J)).toBe(89) // passage à l'heure d'été
})
test('échéances', () => {
  expect(['2026-12-27', '2026-12-29', '2026-12-30', '2026-12-31', '2027-01-04'].map((d) => echeance(d, J))).toEqual([
    'En retard de 3 jours', 'En retard d’un jour', 'Aujourd’hui', 'Demain', 'Dans 5 jours'])
})
test('prochain passage', () => {
  expect(passage('2026-12-30T20:00', J)).toBe('Aujourd’hui à 20:00')
  expect(passage('2026-12-31T07:30', J)).toBe('Demain à 07:30')
  expect(passage(null, J)).toBe('Seulement à votre demande')
})
test('graduations rondes qui couvrent le maximum', () => {
  for (const m of [0, 0.4, 7, 99, 101, 1234, 10001, 987654]) expect(graduations(m).at(-1)!).toBeGreaterThanOrEqual(m)
  expect(graduations(1900)).toEqual([0, 500, 1000, 1500, 2000])
})
test('tailles, pluriels et champs utiles', () => {
  expect(taille(35 * 1024 ** 2)).toBe('35 Mo')
  expect(pluriel(1, 'document')).toBe('1 document')
  expect(pluriel(0, 'document')).toBe('0 document')
  expect(champsVisibles('courrier')).not.toContain('total_ttc')
})

test('conversations classées par période', () => {
  expect(['2026-12-30T08:00:00', '2026-12-29T23:59:59', '2026-11-02T10:00:00'].map((d) => periode(d, J))).toEqual(['Aujourd’hui', 'Hier', 'Novembre 2026'])
  expect(maintenantIso(J)).toBe('2026-12-30T12:00:00')
})
test('noms courts des dossiers, distincts', () => {
  expect(nomsDossiers(['C:\\Scans', 'D:\\Paul\\Reçus\\', 'D:\\Anna\\reçus', 'E:\\'])).toEqual(['Scans', 'Paul › Reçus', 'Anna › reçus', 'E:'])
  expect(nomsDossiers(['C:\\Scans'])).toEqual(['Scans'])
})
test('heure de la dernière lecture : le jour seul, dès le lendemain', () => {
  expect(heureCourte('2026-12-30T09:05:12', J)).toBe('à 09:05')
  expect(heureCourte('2026-12-29T23:59:00', J)).toBe('le 29 déc.')
})
test('le dossier principal compte parmi les dossiers de sortie, une seule fois', () => {
  const r = { principale: '', entree: 'C:\\A', sortie: 'C:\\S', autres: [{ entree: 'C:\\B', sortie: 'C:\\T' }] } as unknown as Reglages
  expect(dossiersDe(r, 'sortie')).toEqual(['C:\\S', 'C:\\T'])
  expect(dossiersDe({ ...r, principale: 'C:\\T' }, 'sortie')).toEqual(['C:\\T', 'C:\\S'])
  expect(dossiersDe({ ...r, principale: 'C:\\P' }, 'entree')).toEqual(['C:\\A', 'C:\\B'])
})
