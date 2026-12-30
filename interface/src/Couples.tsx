import { ArrowDown, FolderPlus, X } from 'lucide-react'
import { useState } from 'react'
import { envoyer } from './api'
import { Bouton } from './composants'
import { useTiroir } from './contexte'
import { couples, nomsDossiers, principale } from './format'
import { ChoixDossier } from './reglagesCommuns'
import { useSuite } from './suite'
import type { Couple } from './types'

/** Où vont les fichiers qui n'arrivent d'aucun dossier d'entrée. */
export function SortiePrincipale({ enregistrer }: { enregistrer: (principale: string, message: string) => Promise<boolean> }) {
  const { etat } = useTiroir()
  const actuelle = principale(etat.reglages)
  const suivent = couples(etat.reglages).filter((c) => c.sortie === actuelle).length
  return (
    <section className="couples">
      <h2>Dossier de sortie principal</h2>
      <p className="discret">Tous les fichiers que vous glissez dans Tiroir y sont rangés, comme ceux reçus par e-mail.{suivent > 0 && ' Si vous le changez, les dossiers d’entrée ci-dessous qui s’en servent suivront.'}</p>
      <div className="couple">
        <ChoixDossier nom="Dossier de sortie principal" valeur={actuelle} nuage={etat.nuage.principale} changer={(d) => void enregistrer(d, 'Les prochains fichiers glissés dans Tiroir iront dans ce dossier.')} ouvrir={() => envoyer('/api/ouvrir-dossier', { lieu: 'sortie' })} />
      </div>
    </section>
  )
}

/** Autant de dossiers d'entrée que voulu, chacun avec son dossier de sortie. */
export function Couples({ enregistrer }: { enregistrer: (liste: Couple[], message: string) => Promise<boolean> }) {
  const { etat } = useTiroir()
  const [{ liste }, changer] = useSuite({ liste: couples(etat.reglages) }, (x) => enregistrer(x.liste, 'Dossiers enregistrés.'))
  const [ajout, setAjout] = useState<Couple | null>(null)
  const [envoi, setEnvoi] = useState(false)
  const nuages = [etat.nuage, ...etat.nuage.autres]
  const noms = nomsDossiers(liste.map((c) => c.entree))
  const plusieurs = liste.length > 1
  const poser = (n: number, c: Partial<Couple>) => changer({ liste: liste.map((x, i) => (i === n ? { ...x, ...c } : x)) })
  const envoyerListe = async (l: Couple[], message: string) => {
    setEnvoi(true)
    const fait = await enregistrer(l, message)
    setEnvoi(false)
    return fait
  }
  const ajouter = async () => {
    if (await envoyerListe([...liste, ajout!], `Tiroir regarde maintenant ${liste.length + 1} dossiers d’entrée.`)) setAjout(null)
  }
  return (
    <section className="couples">
      <h2>{plusieurs ? 'Vos dossiers' : 'Dossiers d’entrée et de sortie'}</h2>
      <p className="discret">Tiroir prend les nouveaux documents {plusieurs ? 'de chaque' : 'du'} dossier d’entrée, sous-dossiers compris, et dépose leurs copies renommées dans {plusieurs ? 'son' : 'le'} dossier de sortie. Les documents déjà rangés restent où ils sont.</p>
      {liste.map((c, n) => (
        <div key={n} className="couple" role="group" aria-label={`Dossier ${noms[n]}`}>
          <ChoixDossier nom="Dossier d’entrée" valeur={c.entree} nuage={nuages[n]?.entree} changer={(entree) => poser(n, { entree })} ouvrir={() => envoyer('/api/ouvrir-dossier', { lieu: 'entree', dossier: c.entree })} />
          <ArrowDown className="vers" size={18} aria-hidden />
          <ChoixDossier nom="Dossier de sortie" valeur={c.sortie} nuage={nuages[n]?.sortie} changer={(sortie) => poser(n, { sortie })} ouvrir={() => envoyer('/api/ouvrir-dossier', { lieu: 'sortie', dossier: c.sortie })} />
          {plusieurs && (
            <div className="couple-bas">
              <Bouton genre="discret" icone={X} disabled={envoi} title="Rien n’est supprimé : ni les originaux, ni les copies" onClick={() => envoyerListe(liste.filter((_, i) => i !== n), `Tiroir ne regarde plus « ${noms[n]} ». Rien n’a été supprimé.`)}>Ne plus regarder ce dossier</Bouton>
            </div>
          )}
        </div>
      ))}
      {ajout ? (
        <div className="couple nouveau" role="group" aria-label="Nouveau dossier d’entrée">
          <ChoixDossier direct nom="Nouveau dossier d’entrée" valeur={ajout.entree} changer={(entree) => setAjout({ ...ajout, entree })} />
          <ArrowDown className="vers" size={18} aria-hidden />
          <ChoixDossier direct nom="Son dossier de sortie" aide="Le principal, ou un autre. S’il n’existe pas, Tiroir le crée." valeur={ajout.sortie} changer={(sortie) => setAjout({ ...ajout, sortie })} />
          <div className="rangee">
            <Bouton genre="principal" disabled={envoi || !ajout.entree.trim() || !ajout.sortie.trim()} onClick={ajouter}>Ajouter</Bouton>
            <Bouton genre="discret" onClick={() => setAjout(null)}>Annuler</Bouton>
          </div>
        </div>
      ) : <Bouton icone={FolderPlus} onClick={() => setAjout({ entree: '', sortie: principale(etat.reglages) })}>Ajouter un dossier d’entrée</Bouton>}
    </section>
  )
}
