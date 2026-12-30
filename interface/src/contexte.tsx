import { createContext, use, useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { api, envoyer, Erreur, parametres } from './api'
import { retenirCategories } from './format'
import type { Etat } from './types'

interface Avis { id: number; texte: string; genre: 'bien' | 'erreur' }
interface Contexte {
  etat: Etat
  version: number
  relire: () => Promise<void>
  avertir: (texte: string, genre?: Avis['genre']) => void
  /** Exécute une action et affiche son erreur éventuelle. Renvoie false en cas d'échec. */
  tenter: (action: () => Promise<unknown>, reussite?: string) => Promise<boolean>
  importer: (fichiers: File[], source?: 'depot' | 'assistant') => Promise<number[]>
}
const Ctx = createContext<Contexte | null>(null)
export const useTiroir = () => use(Ctx)!

export function Fournisseur({ etat, version, relire, children }: { etat: Etat; version: number; relire: () => Promise<void>; children: ReactNode }) {
  retenirCategories(etat.categories) // avant l'affichage des pages, qui s'en servent toutes
  const [avis, setAvis] = useState<Avis[]>([])
  const suivant = useRef(1)
  const avertir = useCallback((texte: string, genre: Avis['genre'] = 'bien') => {
    const id = suivant.current++
    setAvis((a) => [...a.slice(-2), { id, texte, genre }])
    setTimeout(() => setAvis((a) => a.filter((x) => x.id !== id)), genre === 'erreur' ? 8000 : 4000)
  }, [])
  const tenter = useCallback(
    async (action: () => Promise<unknown>, reussite?: string) => {
      try {
        await action()
        if (reussite) avertir(reussite)
        return true
      } catch (e) {
        avertir((e as Error).message, 'erreur')
        return false
      }
    },
    [avertir],
  )
  const importer = useCallback(
    async (fichiers: File[], source: 'depot' | 'assistant' = 'depot') => {
      const ids: number[] = []
      for (const f of fichiers) {
        try {
          const r = await api<{ documents: number[] }>('POST', `/api/import${parametres({ nom: f.name, source, modifie: f.lastModified })}`, f)
          ids.push(...r.documents)
        } catch (e) {
          avertir(e instanceof Erreur ? e.message : `« ${f.name} » n’a pas pu être ajouté.`, 'erreur')
        }
      }
      return ids
    },
    [avertir],
  )
  const valeur = useMemo(() => ({ etat, version, relire, avertir, tenter, importer }), [etat, version, relire, avertir, tenter, importer])
  return (
    <Ctx value={valeur}>
      {children}
      <div className="avis-pile" role="status" aria-live="polite">
        {avis.map((a) => (
          <p key={a.id} className={`avis ${a.genre}`}>{a.texte}</p>
        ))}
      </div>
    </Ctx>
  )
}

/** Adresse de la page, gardée après le #. */
export function useRoute(): [string[], (vers: string) => void] {
  const [h, setH] = useState(location.hash)
  useEffect(() => {
    const f = () => setH(location.hash)
    addEventListener('hashchange', f)
    return () => removeEventListener('hashchange', f)
  }, [])
  return [h.replace(/^#\/?/, '').split('/').filter(Boolean).map(decodeURIComponent), aller]
}
export const aller = (vers: string) => {
  location.hash = vers
}
export const ouvrirFichier = (id: number) => envoyer(`/api/documents/${id}/ouvrir`)
