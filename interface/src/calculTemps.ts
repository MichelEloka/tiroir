/** Calculs de la pendule et du calendrier. Un « tour » va de 0 (midi, en haut) à 1. */
export const heureSelonAngle = (tour: number, apresMidi: boolean) => (Math.round(tour * 12) % 12) + (apresMidi ? 12 : 0)
/** De cinq en cinq : un clic tombe toujours juste. Les autres minutes se tapent au clavier. */
export const minutesSelonAngle = (tour: number) => (Math.round(tour * 12) % 12) * 5

export const iso = (d: Date) => `${String(d.getFullYear()).padStart(4, '0')}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`

/** Les six semaines qui montrent un mois, du lundi au dimanche : la hauteur du calendrier ne change jamais. */
export function grilleMois(annee: number, mois: number): string[] {
  const decalage = (new Date(annee, mois - 1, 1).getDay() + 6) % 7
  return Array.from({ length: 42 }, (_, i) => iso(new Date(annee, mois - 1, 1 - decalage + i)))
}
