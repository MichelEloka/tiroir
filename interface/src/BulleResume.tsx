import { useEffect, useId, useLayoutEffect, useRef, useState, type FocusEvent, type PointerEvent, type ReactNode } from 'react'
import { createPortal } from 'react-dom'

const ECART = 6
const BORD = 10

/** Le résumé d'un document, dans une bulle, quand la souris ou le clavier s'arrête sur lui. Sans résumé, rien ne change.
 *  La bulle laisse passer la souris : dans une liste, elle ne cache pas le document suivant au pointeur. */
export function useBulleResume(titre: string, resume: string | null | undefined): [object, ReactNode] {
  const [cible, setCible] = useState<HTMLElement | null>(null)
  const attente = useRef(0)
  const id = useId()
  const fermer = () => { clearTimeout(attente.current); setCible(null) }
  const ouvrir = (c: HTMLElement, delai: number) => {
    clearTimeout(attente.current)
    attente.current = window.setTimeout(() => setCible(c), delai)
  }
  useEffect(() => () => clearTimeout(attente.current), [])
  if (!resume) return [{}, null]
  return [{
    'aria-describedby': cible ? id : undefined,
    onPointerEnter: (e: PointerEvent<HTMLElement>) => { if (e.pointerType !== 'touch') ouvrir(e.currentTarget, 250) },
    onPointerLeave: fermer,
    onPointerDown: fermer,
    onFocus: (e: FocusEvent<HTMLElement>) => { if (e.currentTarget.matches(':focus-visible')) ouvrir(e.currentTarget, 0) },
    onBlur: fermer,
  }, cible && <BulleResume id={id} cible={cible} titre={titre} resume={resume} fermer={fermer} />]
}

function BulleResume({ id, cible, titre, resume, fermer }: { id: string; cible: HTMLElement; titre: string; resume: string; fermer: () => void }) {
  const ref = useRef<HTMLDivElement>(null)
  const [place, setPlace] = useState<{ left: number; top: number } | null>(null)
  useLayoutEffect(() => {
    const r = cible.getBoundingClientRect(), { offsetWidth: l, offsetHeight: h } = ref.current!
    const dessous = r.bottom + ECART + h <= innerHeight - BORD
    setPlace({ left: Math.max(BORD, Math.min(r.left + BORD, innerWidth - l - BORD)), top: dessous ? r.bottom + ECART : Math.max(BORD, r.top - h - ECART) })
  }, [cible])
  useEffect(() => {
    const echap = (e: KeyboardEvent) => { if (e.key === 'Escape') fermer() }
    addEventListener('keydown', echap)
    addEventListener('scroll', fermer, true)
    addEventListener('resize', fermer)
    addEventListener('hashchange', fermer)
    return () => {
      removeEventListener('keydown', echap)
      removeEventListener('scroll', fermer, true)
      removeEventListener('resize', fermer)
      removeEventListener('hashchange', fermer)
    }
  }, []) // eslint-disable-line react-hooks/exhaustive-deps
  return createPortal(
    <div ref={ref} id={id} role="tooltip" className="bulle-resume" style={place ?? { visibility: 'hidden' }}>
      <strong>{titre}</strong>
      <p>{resume}</p>
      <small>Résumé écrit par l’IA locale</small>
    </div>, document.body)
}
