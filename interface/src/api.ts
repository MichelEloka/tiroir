import { useCallback, useEffect, useRef, useState } from 'react'

export class Erreur extends Error {
  constructor(message: string, readonly code: number) {
    super(message)
  }
}

export async function api<T>(methode: string, chemin: string, corps?: unknown): Promise<T> {
  let r: Response
  try {
    r = await fetch(chemin, {
      method: methode,
      headers: { 'X-Tiroir': '1' },
      body: corps === undefined ? undefined : corps instanceof Blob ? corps : JSON.stringify(corps),
    })
  } catch {
    throw new Erreur('Tiroir ne répond plus. Fermez cette fenêtre et rouvrez-le.', 0)
  }
  const v = await r.json().catch(() => ({}))
  if (!r.ok) throw new Erreur(v.erreur ?? 'Une erreur est survenue. Réessayez.', r.status)
  return v as T
}
export const lire = <T,>(chemin: string) => api<T>('GET', chemin)
export const envoyer = <T = unknown,>(chemin: string, corps: unknown = {}) => api<T>('POST', chemin, corps)

export function parametres(v: Record<string, string | number | undefined | null | false>): string {
  const p = new URLSearchParams()
  for (const [c, x] of Object.entries(v)) if (x) p.set(c, String(x))
  const t = p.toString()
  return t ? `?${t}` : ''
}

/** Numéro qui change dès que le service a du nouveau. */
export function useVersion(): number {
  const [version, setVersion] = useState(0)
  useEffect(() => {
    const s = new EventSource('/api/evenements')
    s.onmessage = () => setVersion((v) => v + 1)
    return () => s.close()
  }, [])
  return version
}

/** Lit une adresse et la relit à chaque changement, en gardant l'affichage précédent. */
export function useLecture<T>(chemin: string | null, version: number) {
  const [valeur, setValeur] = useState<T | null>(null)
  const [erreur, setErreur] = useState<Erreur | null>(null)
  const numero = useRef(0)
  const relire = useCallback(async () => {
    if (!chemin) return
    const n = ++numero.current
    try {
      const v = await lire<T>(chemin)
      if (n === numero.current) {
        setValeur(v)
        setErreur(null)
      }
    } catch (e) {
      if (n === numero.current) setErreur(e as Erreur)
    }
  }, [chemin])
  useEffect(() => void relire(), [relire, version])
  return { valeur, erreur, relire }
}

export async function converser(question: string, joints: number[], conversation: number | null, recevoir: (e: Evenement) => void, signal: AbortSignal) {
  const r = await fetch('/api/converser', {
    method: 'POST',
    headers: { 'X-Tiroir': '1' },
    body: JSON.stringify({ question, joints, conversation }),
    signal,
  })
  if (!r.ok || !r.body) throw new Erreur((await r.json().catch(() => ({}))).erreur ?? 'Une erreur est survenue.', r.status)
  const lecteur = r.body.pipeThrough(new TextDecoderStream()).getReader()
  let reste = ''
  for (;;) {
    const { done, value } = await lecteur.read()
    if (done) return
    const lignes = (reste + value).split('\n')
    reste = lignes.pop() ?? ''
    for (const l of lignes) if (l) recevoir(JSON.parse(l) as Evenement)
  }
}
export interface Evenement {
  conversation?: number
  attente?: boolean
  sources?: import('./types').Doc[]
  extraits?: Record<number, import('./types').Extrait>
  souvenirs?: import('./types').Souvenir[]
  methode?: import('./types').Methode
  voir?: import('./types').Voir | null
  etape?: 'commentaire'
  texte?: string
  fin?: boolean
}
