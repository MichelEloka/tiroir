import { expect, test } from 'vitest'
import { grilleMois, heureSelonAngle, iso, minutesSelonAngle } from './calculTemps'

test('un point de la pendule donne une heure', () => {
  expect([0, 0.25, 0.5, 0.99].map((t) => heureSelonAngle(t, false))).toEqual([0, 3, 6, 0])
  expect([0, 0.25, 8 / 12].map((t) => heureSelonAngle(t, true))).toEqual([12, 15, 20])
  expect([0, 0.25, 0.51, 0.97].map(minutesSelonAngle)).toEqual([0, 15, 30, 0])
})

test('le calendrier commence un lundi et montre tout le mois', () => {
  const d = grilleMois(2026, 12)
  expect([d.length, d[0], d[1], d.at(-1)]).toEqual([42, '2026-11-30', '2026-12-01', '2027-01-10'])
  expect(grilleMois(2027, 2).filter((j) => j.startsWith('2027-02'))).toHaveLength(28)
  expect(grilleMois(2027, 3).filter((j) => j.startsWith('2027-03'))).toHaveLength(31) // passage à l'heure d'été
  expect(iso(new Date(2026, 0, 5))).toBe('2026-01-05')
})
