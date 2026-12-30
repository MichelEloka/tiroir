import { ArrowLeft, ArrowRight, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { envoyer } from './api'
import { Bouton, Choix } from './composants'
import { useSuite } from './suite'
import type { Modele } from './types'

export const ELEMENTS: [string, string][] = [
  ['date', 'Date'], ['type', 'Type'], ['emetteur', 'Expéditeur'], ['numero', 'Numéro'], ['objet', 'Objet'],
  ['montant', 'Montant TTC'], ['echeance', 'Échéance'], ['origine', 'Nom d’origine'],
]
const DOSSIERS: [string, string][] = [['type', 'Type'], ['annee', 'Année'], ['mois', 'Mois'], ['emetteur', 'Expéditeur']]
const nomElement = (e: string) => (e.startsWith('texte:') ? `« ${e.slice(6)} »` : ([...ELEMENTS, ...DOSSIERS].find((x) => x[0] === e)?.[1] ?? e))

/** Compose le nom des fichiers et des dossiers, avec le résultat sous les yeux. */
export function ConstructeurNom({ modele: enregistre, changer: enregistrer, type }: { modele: Modele; changer: (m: Modele) => unknown; type?: string }) {
  const [modele, changer] = useSuite(enregistre, enregistrer)
  const [exemple, setExemple] = useState<{ nom: string; dossier: string } | null>(null)
  useEffect(() => {
    let utile = true
    envoyer<{ nom: string; dossier: string }>('/api/apercu-nom', { modele, type }).then((x) => utile && setExemple(x), () => {})
    return () => void (utile = false)
  }, [modele, type])

  return (
    <div className="constructeur">
      <div className="exemple" aria-live="polite">
        <small>scan_0042.pdf devient</small>
        <p className="chemin">{exemple?.dossier.split(/[\\/]/).filter(Boolean).map((d) => <span key={d}>{d}</span>)}</p>
        <strong>{exemple?.nom ?? '…'}</strong>
      </div>
      <Pieces titre="Nom du fichier" valeurs={modele.elements} choix={ELEMENTS} minimum={1} changer={(elements) => changer({ elements })} />
      <AjoutTexte nom="Texte fixe à ajouter" aide="Ajouter un texte fixe" ajouter={(x) => changer({ elements: [...new Set([...modele.elements, x])] })} />
      <Pieces titre="Rangement en dossiers" valeurs={modele.dossiers} choix={DOSSIERS} minimum={0} changer={(dossiers) => changer({ dossiers })} vide="Tous les fichiers iront dans le même dossier." />
      <AjoutTexte nom="Dossier à ajouter" aide="Ajouter un dossier" ajouter={(x) => changer({ dossiers: [...new Set([...modele.dossiers, x])] })} />
      <div className="options-nom">
        <div><span>Entre les éléments</span>
          <Choix nom="Séparateur" valeur={modele.separateur} changer={(separateur) => changer({ separateur })} options={[['_', 'Tiret bas _'], ['-', 'Tiret -'], [' - ', 'Tiret espacé'], [' ', 'Espace']]} />
        </div>
        <div><span>Format des dates</span>
          <Choix nom="Format des dates" valeur={modele.format_date} changer={(format_date) => changer({ format_date })} options={[['AAAA-MM-JJ', '2026-12-15'], ['AAAAMMJJ', '20261215'], ['JJ-MM-AAAA', '15-12-2026'], ['AAAA-MM', '2026-12']]} />
        </div>
        <div><span>Espaces dans les noms</span>
          <Choix nom="Espaces" valeur={modele.espaces} changer={(espaces) => changer({ espaces })} options={[['-', 'Remplacer par -'], ['_', 'Remplacer par _'], [' ', 'Garder']]} />
        </div>
      </div>
    </div>
  )
}

function AjoutTexte({ nom, aide, ajouter }: { nom: string; aide: string; ajouter: (element: string) => void }) {
  const [texte, setTexte] = useState('')
  const valider = () => {
    if (texte.trim()) ajouter(`texte:${texte.trim()}`)
    setTexte('')
  }
  return (
    <div className="rangee ajout-texte">
      <input aria-label={nom} placeholder={aide} value={texte} maxLength={30} onChange={(e) => setTexte(e.target.value)} onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); valider() } }} />
      <Bouton disabled={!texte.trim()} onClick={valider}>Ajouter</Bouton>
    </div>
  )
}

function Pieces({ titre, valeurs, choix, changer, minimum, vide }: {
  titre: string; valeurs: string[]; choix: [string, string][]; changer: (v: string[]) => void; minimum: number; vide?: string
}) {
  const [prise, setPrise] = useState<number | null>(null)
  const deplacer = (de: number, vers: number) => {
    if (vers < 0 || vers >= valeurs.length || de === vers) return
    const v = [...valeurs]
    v.splice(vers, 0, ...v.splice(de, 1))
    changer(v)
  }
  const restants = choix.filter(([c]) => !valeurs.includes(c))
  return (
    <fieldset className="pieces">
      <legend>{titre}</legend>
      <ol>
        {valeurs.map((e, i) => (
          <li
            key={e} draggable className={prise === i ? 'prise' : ''}
            onDragStart={(x) => { setPrise(i); x.dataTransfer.effectAllowed = 'move'; x.dataTransfer.setData('text/plain', e) }}
            onDragEnd={() => setPrise(null)}
            onDragOver={(x) => { if (prise !== null) { x.preventDefault(); if (prise !== i) { deplacer(prise, i); setPrise(i) } } }}
            onDrop={(x) => x.preventDefault()}
          >
            <button type="button" aria-label={`Avancer ${nomElement(e)}`} disabled={i === 0} onClick={() => deplacer(i, i - 1)}><ArrowLeft size={14} /></button>
            <span>{nomElement(e)}</span>
            <button type="button" aria-label={`Reculer ${nomElement(e)}`} disabled={i === valeurs.length - 1} onClick={() => deplacer(i, i + 1)}><ArrowRight size={14} /></button>
            <button type="button" aria-label={`Retirer ${nomElement(e)}`} disabled={valeurs.length <= minimum} onClick={() => changer(valeurs.filter((_, k) => k !== i))}><X size={14} /></button>
          </li>
        ))}
        {!valeurs.length && <li className="discret sans-piece">{vide}</li>}
      </ol>
      {restants.length > 0 && (
        <div className="pieces-ajout">
          {restants.map(([c, n]) => <button key={c} type="button" onClick={() => changer([...valeurs, c])}>+ {n}</button>)}
        </div>
      )}
    </fieldset>
  )
}
