import { CloudAlert, FolderSearch } from 'lucide-react'
import { useEffect, useState } from 'react'
import { envoyer } from './api'
import { Bouton, Choix } from './composants'
import { useTiroir } from './contexte'
import type { Frequence } from './types'

export function ChoixDossier({ nom, aide, valeur, changer, nuage }: { nom: string; aide: string; valeur: string; changer: (v: string) => void; nuage?: string }) {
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
      <label>
        <strong>{nom}</strong>
        <small>{aide}</small>
        <input value={texte} spellCheck={false} onChange={(e) => setTexte(e.target.value)} onBlur={() => texte.trim() && texte !== valeur && changer(texte.trim())} onKeyDown={(e) => e.key === 'Enter' && e.currentTarget.blur()} />
      </label>
      <Bouton icone={FolderSearch} disabled={ouvert} onClick={parcourir}>{ouvert ? 'Fenêtre ouverte…' : 'Parcourir'}</Bouton>
      {nuage && <p className="bandeau"><CloudAlert size={18} aria-hidden />Ce dossier est synchronisé avec {nuage} : vos documents partiraient en ligne. Choisissez plutôt un dossier hors de {nuage}.</p>}
    </div>
  )
}

const JOURS = ['Lundi', 'Mardi', 'Mercredi', 'Jeudi', 'Vendredi', 'Samedi', 'Dimanche']
const AIDES = {
  dossier: ['Tiroir regarde le dossier chaque minute.', 'Tiroir n’analyse le dossier que si vous cliquez sur « Analyser maintenant », et se ferme avec sa fenêtre.'],
  regle: ['Ces fichiers sont pris dès leur arrivée, à la minute près.', 'Ces fichiers attendent que vous cliquiez sur « Analyser maintenant ».'],
  messagerie: ['Tiroir regarde la messagerie chaque minute.', 'Tiroir ne lit la messagerie que si vous cliquez sur « Lire maintenant ».'],
}
export function ChoixFrequence({ valeur, changer, quoi = 'dossier' }: { valeur: Frequence; changer: (f: Frequence) => void; quoi?: keyof typeof AIDES }) {
  return (
    <div className="frequence">
      <Choix nom="Fréquence" valeur={valeur.mode} changer={(mode) => changer({ ...valeur, mode })} options={[
        ['continu', 'Dès l’arrivée'], ['heure', 'Toutes les heures'], ['jour', 'Chaque jour'], ['semaine', 'Chaque semaine'], ['manuel', 'À la demande'],
      ]} />
      {(valeur.mode === 'jour' || valeur.mode === 'semaine') && (
        <div className="rangee">
          {valeur.mode === 'semaine' && (
            <label>Le <select value={valeur.jour} onChange={(e) => changer({ ...valeur, jour: Number(e.target.value) })}>{JOURS.map((j, i) => <option key={j} value={i}>{j.toLowerCase()}</option>)}</select></label>
          )}
          <label>À <input type="time" value={valeur.heure} onChange={(e) => e.target.value && changer({ ...valeur, heure: e.target.value })} /></label>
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
