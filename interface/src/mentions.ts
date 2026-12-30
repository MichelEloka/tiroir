import type { Doc } from './types'

const nom = (chemin: string) => chemin.split(/[\\/]/).pop() ?? chemin

/** Coupe un texte à chaque nom de fichier d'un de ces documents, l'ancien comme le nouveau, avec ou sans majuscules. */
export function mentions<D extends Pick<Doc, 'origine' | 'sortie'>>(texte: string, docs: D[]): (string | { doc: D; nom: string })[] {
  const noms = new Map<string, D>()
  for (const d of docs) for (const n of [d.origine, d.sortie && nom(d.sortie)]) if (n && n.length > 3 && !noms.has(n.toLowerCase())) noms.set(n.toLowerCase(), d)
  if (!noms.size) return [texte]
  const motif = [...noms.keys()].sort((a, b) => b.length - a.length).map((n) => n.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|')
  return texte.split(new RegExp(`(${motif})`, 'gi')).filter(Boolean).map((m) => {
    const doc = noms.get(m.toLowerCase())
    return doc ? { doc, nom: m } : m
  })
}
