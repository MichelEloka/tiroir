import { ArrowDown, FolderPlus, X } from 'lucide-react'
import { useState } from 'react'
import { envoyer } from './api'
import { Bouton } from './composants'
import { useTiroir } from './contexte'
import { couples, nomsDossiers } from './format'
import { ChoixDossier } from './reglagesCommuns'
import { useSuite } from './suite'
import type { Couple } from './types'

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
              {n === 0 && <small>Les e-mails et les fichiers déposés dans Tiroir vont aussi dans cette sortie.</small>}
              <Bouton genre="discret" icone={X} disabled={envoi} title="Rien n’est supprimé : ni les originaux, ni les copies" onClick={() => envoyerListe(liste.filter((_, i) => i !== n), `Tiroir ne regarde plus « ${noms[n]} ». Rien n’a été supprimé.`)}>Ne plus regarder ce dossier</Bouton>
            </div>
          )}
        </div>
      ))}
      {ajout ? (
        <div className="couple nouveau" role="group" aria-label="Nouveau dossier d’entrée">
          <ChoixDossier direct nom="Nouveau dossier d’entrée" valeur={ajout.entree} changer={(entree) => setAjout({ ...ajout, entree })} />
          <ArrowDown className="vers" size={18} aria-hidden />
          <ChoixDossier direct nom="Son dossier de sortie" aide="Le même que le premier, ou un autre. S’il n’existe pas, Tiroir le crée." valeur={ajout.sortie} changer={(sortie) => setAjout({ ...ajout, sortie })} />
          <div className="rangee">
            <Bouton genre="principal" disabled={envoi || !ajout.entree.trim() || !ajout.sortie.trim()} onClick={ajouter}>Ajouter</Bouton>
            <Bouton genre="discret" onClick={() => setAjout(null)}>Annuler</Bouton>
          </div>
        </div>
      ) : <Bouton icone={FolderPlus} onClick={() => setAjout({ entree: '', sortie: liste[0]!.sortie })}>Ajouter un dossier d’entrée</Bouton>}
    </section>
  )
}
