import { CloudAlert, FolderSearch } from 'lucide-react'
import { useEffect, useState } from 'react'
import { envoyer } from './api'
import { Bouton, Choix, LienDossier } from './composants'
import { useTiroir } from './contexte'
import { useSuite } from './suite'
import { Heure, JourSemaine } from './Temps'
import type { Frequence } from './types'

export function ChoixDossier({ nom, aide, valeur, changer, nuage, ouvrir, direct }: { nom: string; aide?: string; valeur: string; changer: (v: string) => void; nuage?: string; /** Dossier déjà choisi : son nom l'ouvre. */ ouvrir?: () => Promise<unknown>; /** Chaque lettre compte tout de suite : rien n'est encore enregistré. */ direct?: boolean }) {
  const { tenter } = useTiroir()
  const [texte, setTexte] = useState(valeur)
  const [ouvert, setOuvert] = useState(false)
  useEffect(() => { setTexte(valeur) }, [valeur])
  const parcourir = async () => {
    setOuvert(true)
    await tenter(async () => {
      const r = await envoyer<{ chemin: string | null }>('/api/parcourir', { titre: nom, depart: valeur })
      if (r.chemin) changer(r.chemin)
    })
    setOuvert(false)
  }
  return (
    <div className="choix-dossier">
      <strong>{ouvrir ? <LienDossier ouvrir={ouvrir}>{nom}</LienDossier> : nom}</strong>
      <label>
        {aide && <small>{aide}</small>}
        <input aria-label={nom} value={texte} spellCheck={false} onChange={(e) => { setTexte(e.target.value); if (direct) changer(e.target.value) }} onBlur={() => texte.trim() && texte !== valeur && changer(texte.trim())} onKeyDown={(e) => e.key === 'Enter' && e.currentTarget.blur()} />
      </label>
      <Bouton icone={FolderSearch} disabled={ouvert} onClick={parcourir}>{ouvert ? 'Fenêtre ouverte…' : 'Parcourir'}</Bouton>
      {nuage && <p className="bandeau"><CloudAlert size={18} aria-hidden />Ce dossier est synchronisé avec {nuage} : vos documents partiraient en ligne. Choisissez plutôt un dossier hors de {nuage}.</p>}
    </div>
  )
}

const AIDES = {
  dossier: ['Tiroir regarde le dossier chaque minute.', 'Tiroir n’analyse le dossier que si vous cliquez sur « Analyser maintenant », et se ferme avec sa fenêtre.'],
  regle: ['Ces fichiers sont pris dès leur arrivée, à la minute près.', 'Ces fichiers attendent que vous cliquiez sur « Analyser maintenant ».'],
  messagerie: ['Tiroir regarde la messagerie chaque minute.', 'Tiroir ne lit la messagerie que si vous cliquez sur « Lire maintenant ».'],
}
export function ChoixFrequence({ valeur: enregistree, changer: enregistrer, quoi = 'dossier' }: { valeur: Frequence; changer: (f: Frequence) => unknown; quoi?: keyof typeof AIDES }) {
  const [valeur, changer] = useSuite(enregistree, enregistrer)
  return (
    <div className="frequence">
      <Choix nom="Fréquence" valeur={valeur.mode} changer={(mode) => changer({ mode })} options={[
        ['continu', 'Dès l’arrivée'], ['heure', 'Toutes les heures'], ['jour', 'Chaque jour'], ['semaine', 'Chaque semaine'], ['manuel', 'À la demande'],
      ]} />
      {(valeur.mode === 'jour' || valeur.mode === 'semaine') && (
        <div className="rangee">
          {valeur.mode === 'semaine' && (
            <JourSemaine valeur={valeur.jour} changer={(jour) => changer({ jour })} />
          )}
          <span>à</span><Heure nom="Heure de passage" valeur={valeur.heure} changer={(heure) => changer({ heure })} />
        </div>
      )}
      <p className="discret">
        {valeur.mode === 'continu' ? AIDES[quoi][0]
          : valeur.mode === 'manuel' ? AIDES[quoi][1]
            : 'Si l’ordinateur est éteint à ce moment-là, Tiroir rattrape le passage à son prochain démarrage.'}
      </p>
    </div>
  )
}
