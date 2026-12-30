import { useCallback, useEffect, useRef, useState } from 'react'
import { envoyer, useLecture, useVersion } from './api'
import { Bouton, DessinTiroir } from './composants'
import { aller, Fournisseur, useRoute, useTiroir } from './contexte'
import { nomFichier, pluriel, principale } from './format'
import { Meuble } from './Meuble'
import { RechercheRapide } from './Recherche'
import { Secours } from './Secours'
import { appliquerTheme } from './theme'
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
  const theme = etat?.reglages.theme
  useEffect(() => {
    if (theme) appliquerTheme(theme)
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

/** Un clic sur une alerte de Windows : la fenêtre déjà ouverte passe devant et montre la page. */
function useAppel() {
  const { n, route } = useTiroir().etat.alertes.aller
  const vu = useRef(n)
  useEffect(() => {
    const fenetre = (window as { pywebview?: { api?: { devant?: () => Promise<void> } } }).pywebview?.api
    if (n === vu.current) return
    vu.current = n
    if (!fenetre?.devant) return // un simple onglet du navigateur ne peut pas passer devant : Tiroir en ouvrira un autre
    aller(route)
    void envoyer('/api/alertes/suivie').then(() => fenetre.devant!(), () => {})
  }, [n, route])
}

function Cadre() {
  useAppel()
  const [route] = useRoute()
  const page = route[0] ?? ''
  const [cherche, setCherche] = useState(false)
  const [assistant, setAssistant] = useState(page === 'assistant') // ouvert une fois, il garde ses conversations et finit ses réponses
  if (page === 'assistant' && !assistant) setAssistant(true)
  useEffect(() => {
    const clavier = (e: KeyboardEvent) => {
      if (!(e.ctrlKey || e.metaKey) || e.altKey || e.shiftKey || e.key.toLowerCase() !== 'k') return
      e.preventDefault()
      if (!document.querySelector('dialog[open]')) setCherche(true)
    }
    addEventListener('keydown', clavier)
    return () => removeEventListener('keydown', clavier)
  }, [])
  useEffect(() => {
    if (page !== 'assistant' && !history.state?.y) scrollTo(0, 0) // une nouvelle page commence en haut ; un retour reprend sa place
  }, [page, route[1]])
  return (
    <div className="cadre">
      <Meuble page={page} chercher={() => setCherche(true)} />
      <Secours lieu={route.join('/')}>
        {page === '' && <Accueil />}
        {page === 'verifier' && <Verifier />}
        {page === 'documents' && <Documents key={route[1]} depart={route[1]} />}
        {page === 'document' && <PageDocument key={route[1]} id={Number(route[1])} passage={route[2]?.split('-').map(Number)} />}
        {page === 'tableau' && <TableauDeBord />}
        {page === 'assistant' && route[1] === 'historique' && <Conversations />}
        {page === 'reglages' && <Reglages onglet={route[1] ?? 'dossiers'} />}
      </Secours>
      {assistant && <Secours><Assistant demande={route[1]} question={route[2]} visible={page === 'assistant' && route[1] !== 'historique'} /></Secours>}
      {page !== 'assistant' && <DepotPartout />}
      <MiseAJour />
      {cherche && <RechercheRapide fermer={() => setCherche(false)} />}
    </div>
  )
}

/** On peut lâcher un fichier n'importe où dans la fenêtre. */
function DepotPartout() {
  const { etat, importer, avertir } = useTiroir()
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
      <p>Les copies iront dans « {nomFichier(principale(etat.reglages))} »</p>
    </div>
  ) : null
}

export function useDepot(deposer: (fichiers: File[]) => void, actif = true) {
  const [survol, setSurvol] = useState(false)
  const profondeur = useRef(0)
  useEffect(() => {
    if (!actif) return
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
  }, [deposer, actif])
  return survol
}
