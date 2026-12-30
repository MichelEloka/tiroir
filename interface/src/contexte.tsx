import { Check, TriangleAlert, X } from 'lucide-react'
import { createContext, use, useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { useAnalyse, type Source } from './Analyse'
import { api, envoyer, Erreur, parametres } from './api'
import { retenirCategories, retenirNoms } from './format'
import type { Etat, Voir } from './types'

interface Action { nom: string; faire: () => unknown }
interface Avis { id: number; texte: string; genre: 'bien' | 'erreur'; action?: Action }
export interface Contexte {
  etat: Etat
  version: number
  relire: () => Promise<void>
  avertir: (texte: string, genre?: Avis['genre'], action?: Action) => void
  /** Exécute une action et affiche son erreur éventuelle. Renvoie false en cas d'échec. */
  tenter: (action: () => Promise<unknown>, reussite?: string) => Promise<boolean>
  importer: (fichiers: File[], source?: 'depot' | 'assistant') => Promise<number[]>
  /** Cherche des documents tout de suite, sans attendre le prochain passage. */
  analyser: (source?: Source, chemin?: string) => Promise<void>
  enAnalyse: boolean
}
const Ctx = createContext<Contexte | null>(null)
export const useTiroir = () => use(Ctx)!

export function Fournisseur({ etat, version, relire, children }: { etat: Etat; version: number; relire: () => Promise<void>; children: ReactNode }) {
  retenirCategories(etat.categories) // avant l'affichage des pages, qui s'en servent toutes
  retenirNoms(etat.reglages.noms)
  const [avis, setAvis] = useState<Avis[]>([])
  const suivant = useRef(1)
  const fermer = (id: number) => setAvis((a) => a.filter((x) => x.id !== id))
  const avertir = useCallback((texte: string, genre: Avis['genre'] = 'bien', action?: Action) => {
    const id = suivant.current++
    setAvis((a) => [...a.slice(-2), { id, texte, genre, action }])
    setTimeout(() => fermer(id), genre === 'erreur' || action ? 9000 : 4500)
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
  const { analyser, enAnalyse, dialogue } = useAnalyse(etat, relire, avertir, tenter)
  const valeur = useMemo(() => ({ etat, version, relire, avertir, tenter, importer, analyser, enAnalyse }), [etat, version, relire, avertir, tenter, importer, analyser, enAnalyse])
  return (
    <Ctx value={valeur}>
      {children}
      {dialogue}
      <div className="avis-pile" role="status" aria-live="polite">
        {avis.map((a) => (
          <div key={a.id} className={`avis ${a.genre}`}>
            {a.genre === 'erreur' ? <TriangleAlert size={18} aria-hidden /> : <Check size={18} aria-hidden />}
            <p>{a.texte}</p>
            {a.action && <button type="button" className="avis-action" onClick={() => { fermer(a.id); void a.action!.faire() }}>{a.action.nom}</button>}
            <button type="button" aria-label="Fermer ce message" onClick={() => fermer(a.id)}><X size={16} aria-hidden /></button>
          </div>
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
/** Ouvre la liste des documents dont parle une réponse de l'assistant. Voir « Regard » dans la page Documents. */
export const voirTous = ({ filtres }: Voir, question: string) => {
  const { type, emetteur, tri, ...reste } = filtres
  aller('/documents')
  history.replaceState({ depuis: { vue: type || 'tout', emetteur: emetteur || '', tri: tri || 'recent', selon: { question, filtres: reste } } }, '')
}
export const ouvrirFichier = (id: number) => envoyer(`/api/documents/${id}/ouvrir`)
