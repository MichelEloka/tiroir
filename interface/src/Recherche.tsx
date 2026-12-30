import { MessageCircle, Search, type LucideIcon } from 'lucide-react'
import { useDeferredValue, useEffect, useRef, useState, type KeyboardEvent, type ReactNode } from 'react'
import { parametres, useLecture } from './api'
import { detailDoc, IconeType, titreDoc } from './composants'
import { aller, useTiroir } from './contexte'
import { dateCourte, sansAccent } from './format'
import { TIROIRS } from './Meuble'
import { ONGLETS } from './pages/Reglages'
import type { Doc } from './types'

interface Ligne { cle: string; icone: ReactNode; nom: string; detail: string; vers: string }
const icone = (I: LucideIcon) => <span className="icone-type"><I size={18} aria-hidden /></span>

/** Ctrl + K : un document, une page ou un réglage, depuis n'importe où. */
export function RechercheRapide({ fermer }: { fermer: () => void }) {
  const { etat, version } = useTiroir()
  const [q, setQ] = useState('')
  const [choix, setChoix] = useState(0)
  const boite = useRef<HTMLDialogElement>(null)
  const cherche = useDeferredValue(q.trim())
  const { valeur } = useLecture<{ documents: Doc[] }>(cherche ? `/api/documents${parametres({ q: cherche, limite: 6 })}` : null, version)
  useEffect(() => { boite.current!.showModal() }, [])

  const lieux: Ligne[] = [
    ...TIROIRS.map(([cle, nom, I]) => ({ cle: `p-${cle}`, icone: icone(I), nom, detail: 'Page', vers: `/${cle}` })),
    ...etat.categories.map((c) => ({ cle: `c-${c.cle}`, icone: <IconeType type={c.cle} />, nom: c.pluriel, detail: 'Catégorie de documents', vers: `/documents/${c.cle}` })),
    ...ONGLETS.map(([cle, nom, I]) => ({ cle: `r-${cle}`, icone: icone(I), nom, detail: 'Réglages', vers: `/reglages/${cle}` })),
  ]
  const mots = sansAccent(q.trim())
  const lignes: Ligne[] = !mots ? lieux.slice(0, TIROIRS.length) : [
    ...(cherche ? valeur?.documents ?? [] : []).map((d) => ({
      cle: `d-${d.id}`, icone: <IconeType type={d.type} />, nom: titreDoc(d), detail: [detailDoc(d), d.date_document && dateCourte(d.date_document)].filter(Boolean).join(', '), vers: `/document/${d.id}`,
    })),
    ...lieux.filter((l) => sansAccent(l.nom).includes(mots)).slice(0, 4),
    { cle: 'question', icone: icone(MessageCircle), nom: `Demander « ${q.trim()} » à l’assistant`, detail: 'Nouvelle conversation', vers: `/assistant/nouvelle/${encodeURIComponent(q.trim())}` },
  ]
  const place = Math.min(choix, lignes.length - 1)
  const ouvrir = (l: Ligne) => { fermer(); aller(l.vers) }
  const clavier = (e: KeyboardEvent) => {
    const pas = { ArrowDown: 1, ArrowUp: -1 }[e.key]
    if (pas) setChoix((place + pas + lignes.length) % lignes.length)
    else if (e.key === 'Enter') ouvrir(lignes[place]!)
    else return
    e.preventDefault()
  }
  // les accolades comptent : un Edge récent renvoie ici une promesse, que React prendrait pour une fonction de nettoyage
  useEffect(() => { boite.current?.querySelector('[aria-selected=true]')?.scrollIntoView({ block: 'nearest' }) }, [place])

  return (
    <dialog ref={boite} className="rapide" aria-label="Recherche rapide" onCancel={(e) => { e.preventDefault(); fermer() }} onClick={(e) => e.target === boite.current && fermer()}>
      <div className="rapide-champ">
        <Search size={20} aria-hidden />
        <input
          role="combobox" aria-expanded aria-controls="rapide-liste" aria-activedescendant={`rapide-${place}`} aria-label="Rechercher partout" placeholder="Un document, une page, une question…" autoFocus
          value={q} onChange={(e) => { setQ(e.target.value); setChoix(0) }} onKeyDown={clavier}
        />
        <kbd>Échap</kbd>
      </div>
      <ul id="rapide-liste" role="listbox" aria-label="Résultats">
        {lignes.map((l, i) => (
          <li key={l.cle} id={`rapide-${i}`} role="option" aria-selected={i === place} onPointerMove={() => i !== place && setChoix(i)} onClick={() => ouvrir(l)}>
            {l.icone}<span className="ligne-doc-texte"><strong>{l.nom}</strong><small>{l.detail}</small></span>
          </li>
        ))}
      </ul>
    </dialog>
  )
}
