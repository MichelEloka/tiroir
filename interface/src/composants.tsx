import {
  AtSign, BadgeCheck, Banknote, BookOpen, CalendarDays, FileText, Folder, Landmark, ListChecks, Mail, MessageCircle, NotebookPen, PenLine, Presentation, Receipt, ShoppingCart, Signature, StickyNote,
  Table2, TextQuote, Truck, Undo2, UserRound, type LucideIcon, FolderOpen,
} from 'lucide-react'
import { useEffect, useId, useRef, useState, type ButtonHTMLAttributes, type FormEvent, type ReactNode } from 'react'
import { createPortal } from 'react-dom'
import { envoyer } from './api'
import { useBulleResume } from './BulleResume'
import { aller, useTiroir } from './contexte'
import { autreNom, autreNomDit, dateCourte, dossiersDe, euros, moment, nomDoc, nomsDossiers, nomType, STATUTS, SUIVIS } from './format'
import type { Conversation, Doc, Extrait, Souvenir, Statut, Suivi, TypeDoc } from './types'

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

const ICONES: Record<string, LucideIcon> = {
  facture: Receipt, avoir: Undo2, devis: PenLine, courrier: Mail, autre: FileText, contrat: Signature, 'bon-de-commande': ShoppingCart, 'bon-de-livraison': Truck, 'releve-de-compte': Landmark,
  rib: Landmark, 'bulletin-de-paie': Banknote, attestation: BadgeCheck, 'compte-rendu': NotebookPen, 'mode-d-emploi': BookOpen, procedure: ListChecks, planning: CalendarDays, cv: UserRound,
  presentation: Presentation, tableau: Table2, 'e-mail': AtSign,
}
/** Quatre familles de couleurs : l'argent, les engagements, les échanges, les outils de travail. L'icône et le nom disent le reste. */
const FAMILLES: Record<string, string> = {
  facture: 'argent', avoir: 'argent', 'releve-de-compte': 'argent', rib: 'argent', 'bulletin-de-paie': 'argent', devis: 'engagement', contrat: 'engagement', 'bon-de-commande': 'engagement', 'bon-de-livraison': 'engagement',
  courrier: 'echange', 'e-mail': 'echange', attestation: 'echange', 'compte-rendu': 'echange', cv: 'echange', tableau: 'outil', presentation: 'outil', planning: 'outil', procedure: 'outil', 'mode-d-emploi': 'outil',
}
export const iconeCategorie = (type: TypeDoc | null): LucideIcon => ICONES[type ?? 'autre'] ?? Folder

export function IconeType({ type, taille = 18 }: { type: TypeDoc | null; taille?: number }) {
  const I = iconeCategorie(type)
  return <span className={`icone-type ${FAMILLES[type ?? ''] ?? ''}`}><I size={taille} aria-hidden /></span>
}

export function IconeSujet({ sujet }: { sujet: Conversation['sujet'] }) {
  if (sujet && sujet !== 'note') return <IconeType type={sujet} />
  const I = sujet === 'note' ? StickyNote : MessageCircle
  return <span className="icone-type"><I size={18} aria-hidden /></span>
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

/** Change le suivi d'une facture ou d'un devis, avec un retour en arrière possible. */
export function useSuivi() {
  const { avertir, tenter } = useTiroir()
  return async (d: Doc, suivi: Suivi) => {
    const avant = d.suivi
    const poser = (s: Suivi) => tenter(() => envoyer(`/api/documents/${d.id}/suivi`, { suivi: s }))
    if (await poser(suivi)) avertir(`${titreDoc(d)} : ${SUIVIS[suivi].toLowerCase()}.`, 'bien', avant ? { nom: 'Annuler', faire: () => poser(avant) } : undefined)
  }
}

export function Pastille({ statut }: { statut: Statut }) {
  return <span className={`pastille s-${statut}`}>{STATUTS[statut]}</span>
}

export const titreDoc = (d: Doc) => d.emetteur ?? d.objet ?? d.origine
/** Sous un nom de fichier : qui, quoi, à quel sujet. */
export const resumeDoc = (d: Doc) => [d.emetteur, nomType(d.type), d.numero, d.objet].filter(Boolean).join(' · ')
export const detailDoc = (d: Doc) => [nomType(d.type), d.numero, d.emetteur && d.objet].filter(Boolean).join(' · ')

/** Le nom d'un dossier : un clic l'ouvre dans l'Explorateur de Windows. */
export function LienDossier({ ouvrir, children }: { ouvrir: () => Promise<unknown>; children: ReactNode }) {
  const { tenter } = useTiroir()
  return (
    <button type="button" className="lien-dossier" title="Ouvrir ce dossier sur l’ordinateur" onClick={() => tenter(ouvrir)}>
      {children}<FolderOpen size={15} aria-hidden />
    </button>
  )
}

/** Ouvre le dossier d'entrée ou de sortie. S'il y en a plusieurs, une petite liste permet de choisir lequel. */
export function OuvrirDossier({ lieu, bouton: Icone, children }: { lieu: 'entree' | 'sortie'; bouton?: LucideIcon; children: ReactNode }) {
  const { etat, tenter } = useTiroir()
  const id = useId()
  const liste = useRef<HTMLDivElement>(null)
  const chemins = dossiersDe(etat.reglages, lieu)
  const noms = nomsDossiers(chemins)
  const ouvrir = (dossier: string) => tenter(() => envoyer('/api/ouvrir-dossier', { lieu, dossier }))
  const geste = chemins.length > 1 ? { popoverTarget: id } : { onClick: () => ouvrir(chemins[0]!) }
  return (
    <>
      {Icone ? <Bouton icone={Icone} {...geste}>{children}</Bouton>
        : <button type="button" className="lien-dossier" title="Ouvrir ce dossier sur l’ordinateur" {...geste}>{children}<FolderOpen size={15} aria-hidden /></button>}
      {chemins.length > 1 && (
        <div ref={liste} id={id} popover="auto" className="volet-temps lieux" role="group" aria-label="Quel dossier ouvrir ?">
          {chemins.map((c, n) => (
            <button key={c} type="button" title={c} onClick={() => { liste.current?.hidePopover(); void ouvrir(c) }}><FolderOpen size={17} aria-hidden /><span>{noms[n]}</span></button>
          ))}
        </div>
      )}
    </>
  )
}

/** Ligne de document réutilisée partout : accueil, assistant, échéances. */
export function LigneDoc({ doc, droite, nom }: { doc: Doc; droite?: ReactNode; nom?: boolean }) {
  return (
    <button type="button" className="ligne-doc" onClick={() => aller(`/document/${doc.id}`)}>
      <IconeType type={doc.type} />
      <span className="ligne-doc-texte">
        {nom && doc.sortie ? (
          <>
            <strong>{nomDoc(doc)}</strong>
            <small>{autreNomDit(doc) || resumeDoc(doc)}</small>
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
  const [survol, bulle] = useBulleResume(titreDoc(doc), doc.resume)
  return (
    <button type="button" className="source" title={doc.resume ? undefined : doc.sortie ?? doc.origine} {...survol} onClick={() => aller(`/document/${doc.id}${extrait?.segments.length ? `/${extrait.segments.join('-')}` : ''}`)}>
      <IconeType type={doc.type} />
      <span className="ligne-doc-texte">
        <strong>{titreDoc(doc)}</strong>
        <small>{detailDoc(doc)}{doc.date_document && `, ${dateCourte(doc.date_document)}`}{doc.resume && <span className="a-resume"><TextQuote size={12} aria-hidden />Résumé</span>}</small>
        <small className="source-fichier">{nomDoc(doc)}{extrait && !extrait.resume && `, page ${extrait.page + 1}`} · reçu le {moment(doc.recu)}{autreNom(doc) && `, ${autreNomDit(doc)}`}</small>
        {extrait && !extrait.resume && <q>{extrait.texte.replaceAll('  |  ', ' · ').replaceAll('\n', ' ')}</q>}
      </span>
      {doc.total_ttc != null && <span className="montant">{euros(doc.total_ttc)}</span>}
      {bulle}
    </button>
  )
}

/** Le nom d'un document au milieu d'un texte : un clic l'ouvre, un survol montre son résumé. */
export function LienDoc({ doc, className = 'lien-doc', children }: { doc: Doc; className?: string; children: ReactNode }) {
  const [survol, bulle] = useBulleResume(titreDoc(doc), doc.resume)
  return <button type="button" className={className} {...survol} onClick={() => aller(`/document/${doc.id}`)}>{children}{bulle}</button>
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
export function Dialogue({ titre, fermer, actions, large, children }: { titre: string; large?: boolean; fermer?: () => void; actions?: ReactNode; children: ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null)
  const nom = useId()
  useEffect(() => {
    const d = ref.current!
    if (!d.open) d.showModal()
    ;(d.querySelector<HTMLElement>('input, select') ?? d.querySelector<HTMLElement>('.bouton.principal'))?.focus()
  }, [])
  return (
    <dialog ref={ref} className={`dialogue ${large ? 'large' : ''}`} aria-labelledby={nom} onCancel={(e) => {
      e.preventDefault()
      fermer?.()
    }}>
      <h2 id={nom}>{titre}</h2>
      {children}
      {actions && <div className="rangee">{actions}</div>}
    </dialog>
  )
}

/** Demande un nom. Affichée hors de la page : la touche Entrée ne valide pas le formulaire qui l'a ouverte. */
export function DemanderNom({ titre, valeur = '', bouton, valider, fermer }: { titre: string; valeur?: string; bouton: string; valider: (nom: string) => Promise<unknown>; fermer: () => void }) {
  const [nom, setNom] = useState(valeur)
  const soumettre = (e: FormEvent) => {
    e.preventDefault()
    e.stopPropagation()
    if (nom.trim()) void valider(nom.trim())
  }
  return createPortal(
    <Dialogue titre={titre} fermer={fermer}>
      <form className="demander-nom" onSubmit={soumettre}>
        <input aria-label="Nom" placeholder="Par exemple : Bail commercial" value={nom} maxLength={40} onChange={(e) => setNom(e.target.value)} />
        <div className="rangee">
          <Bouton genre="principal" type="submit" disabled={!nom.trim() || nom.trim() === valeur}>{bouton}</Bouton>
          <Bouton genre="discret" onClick={fermer}>Annuler</Bouton>
        </div>
      </form>
    </Dialogue>,
    document.body,
  )
}

/** Liste des catégories, avec la possibilité d'en créer une au passage. */
export function ChoixCategorie({ valeur, changer, nom, vide }: { valeur: TypeDoc | ''; changer: (t: TypeDoc) => void; nom: string; vide?: string }) {
  const { etat, relire, tenter } = useTiroir()
  const [nouvelle, setNouvelle] = useState(false)
  const creer = (n: string) => tenter(async () => {
    const { cle } = await envoyer<{ cle: string }>('/api/categories', { nom: n })
    await relire()
    setNouvelle(false)
    changer(cle)
  })
  return (
    <>
      <select aria-label={nom} value={valeur} onChange={(e) => (e.target.value === '+' ? setNouvelle(true) : changer(e.target.value))}>
        {vide !== undefined && <option value="">{vide}</option>}
        {etat.categories.map((c) => <option key={c.cle} value={c.cle}>{c.nom}</option>)}
        <option value="+">Nouvelle catégorie…</option>
      </select>
      {nouvelle && <DemanderNom titre="Nouvelle catégorie" bouton="Créer" valider={creer} fermer={() => setNouvelle(false)} />}
    </>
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

export function Page({ titre, sous, actions, children, large, visible = true }: { titre: string; sous?: ReactNode; actions?: ReactNode; children: ReactNode; large?: boolean; visible?: boolean }) {
  useEffect(() => {
    if (visible) document.title = `${titre} – Tiroir`
  }, [titre, visible])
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
