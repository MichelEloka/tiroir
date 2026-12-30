import { useCallback, useEffect, useRef, useState } from 'react'
import { useLecture, useVersion } from './api'
import { Bouton, DessinTiroir } from './composants'
import { aller, Fournisseur, useRoute, useTiroir } from './contexte'
import { pluriel } from './format'
import { Meuble } from './Meuble'
import { MiseAJour } from './MiseAJour'
import { Accueil } from './pages/Accueil'
import { Assistant } from './pages/Assistant'
import { Bienvenue } from './pages/Bienvenue'
import { Conversations } from './pages/Conversations'
import { Documents } from './pages/Documents'
import { PageDocument, Verifier } from './pages/Fiche'
import { Reglages } from './pages/Reglages'
import { TableauDeBord } from './pages/TableauDeBord'
import type { Etat } from './types'

export function App() {
  const version = useVersion()
  const { valeur: etat, erreur, relire } = useLecture<Etat>('/api/etat', version)
  const theme = etat?.reglages.theme ?? 'auto'
  useEffect(() => {
    const m = matchMedia('(prefers-color-scheme: dark)')
    const appliquer = () => (document.documentElement.dataset.theme = theme === 'auto' ? (m.matches ? 'sombre' : 'clair') : theme)
    appliquer()
    m.addEventListener('change', appliquer)
    return () => m.removeEventListener('change', appliquer)
  }, [theme])

  if (!etat)
    return (
      <div className="attente">
        <DessinTiroir ouvert={!erreur} />
        {erreur && <p>{erreur.message}</p>}
        {erreur && erreur.code !== 401 && <Bouton onClick={() => void relire()}>Réessayer</Bouton>}
      </div>
    )
  return (
    <Fournisseur etat={etat} version={version} relire={relire}>
      {etat.pret ? <Cadre /> : <Bienvenue />}
    </Fournisseur>
  )
}

function Cadre() {
  const [route] = useRoute()
  const page = route[0] ?? ''
  return (
    <div className="cadre">
      <Meuble page={page} />
      {page === '' && <Accueil />}
      {page === 'verifier' && <Verifier />}
      {page === 'documents' && <Documents key={route[1]} depart={route[1]} />}
      {page === 'document' && <PageDocument key={route[1]} id={Number(route[1])} passage={route[2]?.split('-').map(Number)} />}
      {page === 'tableau' && <TableauDeBord />}
      {page === 'assistant' && (route[1] === 'historique' ? <Conversations /> : <Assistant demande={route[1]} />)}
      {page === 'reglages' && <Reglages onglet={route[1] ?? 'dossiers'} />}
      {page !== 'assistant' && <DepotPartout />}
      <MiseAJour />
    </div>
  )
}

/** On peut lâcher un fichier n'importe où dans la fenêtre. */
function DepotPartout() {
  const { importer, avertir } = useTiroir()
  const deposer = useCallback(
    async (fichiers: File[]) => {
      const n = (await importer(fichiers)).length
      if (n) {
        avertir(`${pluriel(n, 'document ajouté', 'documents ajoutés')}.`)
        aller('/')
      }
    },
    [importer, avertir],
  )
  const survol = useDepot(deposer)
  return survol ? (
    <div className="voile">
      <DessinTiroir ouvert />
      <h2>Lâchez, Tiroir s’occupe du reste</h2>
    </div>
  ) : null
}

export function useDepot(deposer: (fichiers: File[]) => void) {
  const [survol, setSurvol] = useState(false)
  const profondeur = useRef(0)
  useEffect(() => {
    const fichiers = (e: DragEvent) => e.dataTransfer?.types.includes('Files')
    const entrer = (e: DragEvent) => {
      if (fichiers(e) && ++profondeur.current === 1) setSurvol(true)
    }
    const sortir = (e: DragEvent) => {
      if (fichiers(e) && --profondeur.current <= 0) {
        profondeur.current = 0
        setSurvol(false)
      }
    }
    const dessus = (e: DragEvent) => {
      if (fichiers(e)) e.preventDefault()
    }
    const lacher = (e: DragEvent) => {
      if (!fichiers(e)) return
      e.preventDefault()
      profondeur.current = 0
      setSurvol(false)
      deposer([...e.dataTransfer!.files])
    }
    addEventListener('dragenter', entrer)
    addEventListener('dragleave', sortir)
    addEventListener('dragover', dessus)
    addEventListener('drop', lacher)
    return () => {
      removeEventListener('dragenter', entrer)
      removeEventListener('dragleave', sortir)
      removeEventListener('dragover', dessus)
      removeEventListener('drop', lacher)
    }
  }, [deposer])
  return survol
}
