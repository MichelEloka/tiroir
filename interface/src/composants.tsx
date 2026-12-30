import { FileText, Mail, MessageCircle, PenLine, Receipt, StickyNote, Undo2, type LucideIcon } from 'lucide-react'
import { useEffect, useId, useRef, useState, type ButtonHTMLAttributes, type ReactNode } from 'react'
import { aller } from './contexte'
import { dateCourte, euros, moment, nomFichier, STATUTS, TYPES } from './format'
import type { Conversation, Doc, Extrait, Souvenir, Statut, TypeDoc } from './types'

export function Bouton({ genre = 'simple', icone: Icone, children, className = '', ...reste }:
  ButtonHTMLAttributes<HTMLButtonElement> & { genre?: 'principal' | 'simple' | 'discret' | 'danger'; icone?: LucideIcon }) {
  return (
    <button type="button" className={`bouton ${genre} ${children ? '' : 'seul'} ${className}`} {...reste}>
      {Icone && <Icone size={17} strokeWidth={2} aria-hidden />}
      {children}
    </button>
  )
}

export function Interrupteur({ actif, changer, nom, disabled }: { actif: boolean; changer: (v: boolean) => void; nom: string; disabled?: boolean }) {
  return (
    <button type="button" role="switch" aria-checked={actif} aria-label={nom} disabled={disabled} className="interrupteur" onClick={() => changer(!actif)}>
      <span />
    </button>
  )
}

export function Choix<T extends string>({ valeur, options, changer, nom }: { valeur: T; options: [T, string][]; changer: (v: T) => void; nom: string }) {
  return (
    <div className="choix" role="radiogroup" aria-label={nom}>
      {options.map(([v, texte]) => (
        <button key={v} type="button" role="radio" aria-checked={v === valeur} onClick={() => changer(v)}>{texte}</button>
      ))}
    </div>
  )
}

const ICONES: Record<TypeDoc, LucideIcon> = { facture: Receipt, avoir: Undo2, devis: PenLine, courrier: Mail, autre: FileText }
export function IconeType({ type, taille = 18 }: { type: TypeDoc | null; taille?: number }) {
  const I = ICONES[type ?? 'autre']
  return <span className={`icone-type t-${type ?? 'autre'}`}><I size={taille} aria-hidden /></span>
}

export function IconeSujet({ sujet }: { sujet: Conversation['sujet'] }) {
  if (sujet && sujet !== 'note') return <IconeType type={sujet} />
  const I = sujet === 'note' ? StickyNote : MessageCircle
  return <span className="icone-type t-autre"><I size={18} aria-hidden /></span>
}

/** Échange passé repris dans une réponse, avec sa date. Un clic ouvre la conversation d'origine. */
export function CarteSouvenir({ s }: { s: Souvenir }) {
  return (
    <button type="button" className="source" onClick={() => aller(`/assistant/${s.conversation}`)}>
      <IconeSujet sujet={s.genre === 'note' ? 'note' : null} />
      <span className="ligne-doc-texte">
        <strong>{s.question}</strong>
        <small>{s.genre === 'note' ? 'Noté' : 'Demandé'} le {moment(s.quand)}</small>
        {s.reponse && <q>{s.reponse.replaceAll('**', '').replaceAll('\n', ' ')}</q>}
      </span>
    </button>
  )
}

export function Pastille({ statut }: { statut: Statut }) {
  return <span className={`pastille s-${statut}`}>{STATUTS[statut]}</span>
}

export const titreDoc = (d: Doc) => d.emetteur ?? d.origine
export const detailDoc = (d: Doc) => [TYPES[d.type ?? 'autre'], d.numero, d.objet].filter(Boolean).join(' · ')

/** Ligne de document réutilisée partout : accueil, assistant, échéances. */
export function LigneDoc({ doc, droite, nom }: { doc: Doc; droite?: ReactNode; nom?: boolean }) {
  return (
    <button type="button" className="ligne-doc" onClick={() => aller(`/document/${doc.id}`)}>
      <IconeType type={doc.type} />
      <span className="ligne-doc-texte">
        {nom && doc.sortie ? (
          <>
            <strong>{nomFichier(doc.sortie)}</strong>
            <small>{doc.origine}</small>
          </>
        ) : (
          <>
            <strong>{titreDoc(doc)}</strong>
            <small>{detailDoc(doc)}{doc.date_document && `, ${dateCourte(doc.date_document)}`}</small>
          </>
        )}
      </span>
      {droite ?? (doc.total_ttc != null && <span className="montant">{euros(doc.total_ttc)}</span>)}
    </button>
  )
}

/** Source d'une réponse : le document, son fichier, sa date et son heure d'arrivée, et le passage trouvé. */
export function Source({ doc, extrait }: { doc: Doc; extrait?: Extrait }) {
  const fichier = doc.sortie ? nomFichier(doc.sortie) : doc.origine
  return (
    <button type="button" className="source" title={doc.sortie ?? doc.origine} onClick={() => aller(`/document/${doc.id}${extrait?.segments.length ? `/${extrait.segments.join('-')}` : ''}`)}>
      <IconeType type={doc.type} />
      <span className="ligne-doc-texte">
        <strong>{titreDoc(doc)}</strong>
        <small>{detailDoc(doc)}{doc.date_document && `, ${dateCourte(doc.date_document)}`}</small>
        <small className="source-fichier">{fichier}{extrait && `, page ${extrait.page + 1}`}</small>
        <small>Reçu le {moment(doc.recu)}{fichier !== doc.origine && `, sous le nom ${doc.origine}`}</small>
        {extrait && <q>{extrait.texte.replaceAll('  |  ', ' · ').replaceAll('\n', ' ')}</q>}
      </span>
      {doc.total_ttc != null && <span className="montant">{euros(doc.total_ttc)}</span>}
    </button>
  )
}

export function Vide({ titre, children }: { titre: string; children?: ReactNode }) {
  return (
    <div className="vide">
      <DessinTiroir />
      <h3>{titre}</h3>
      {children}
    </div>
  )
}

/** Fenêtre par-dessus la page. Échap fait la même chose que « fermer », s'il existe. */
export function Dialogue({ titre, fermer, actions, children }: { titre: string; fermer?: () => void; actions?: ReactNode; children: ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null)
  const nom = useId()
  useEffect(() => {
    const d = ref.current!
    if (!d.open) d.showModal()
    d.querySelector<HTMLElement>('.bouton.principal')?.focus()
  }, [])
  return (
    <dialog ref={ref} className="dialogue" aria-labelledby={nom} onCancel={(e) => {
      e.preventDefault()
      fermer?.()
    }}>
      <h2 id={nom}>{titre}</h2>
      {children}
      {actions && <div className="rangee">{actions}</div>}
    </dialog>
  )
}

export function DessinTiroir({ ouvert }: { ouvert?: boolean }) {
  return (
    <span className={`dessin ${ouvert ? 'ouvert' : ''}`} aria-hidden>
      <i /><i /><i />
      <b />
    </span>
  )
}

export function Page({ titre, sous, actions, children, large }: { titre: string; sous?: ReactNode; actions?: ReactNode; children: ReactNode; large?: boolean }) {
  useEffect(() => {
    document.title = `${titre} – Tiroir`
  }, [titre])
  return (
    <main className={`page ${large ? 'large' : ''}`}>
      <header className="page-tete">
        <div>
          <h1>{titre}</h1>
          {sous && <p>{sous}</p>}
        </div>
        {actions && <div className="actions">{actions}</div>}
      </header>
      {children}
    </main>
  )
}

/** Largeur réelle d'un élément, pour dessiner les graphiques à l'échelle. */
export function useLargeur<T extends HTMLElement>() {
  const ref = useRef<T>(null)
  const [l, setL] = useState(0)
  useEffect(() => {
    const e = ref.current
    if (!e) return
    const o = new ResizeObserver(([x]) => setL(x!.contentRect.width))
    o.observe(e)
    return () => o.disconnect()
  }, [])
  return [ref, l] as const
}
