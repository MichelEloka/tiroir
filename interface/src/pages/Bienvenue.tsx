import { ArrowLeft, ArrowRight, Check } from 'lucide-react'
import { useEffect, useState } from 'react'
import { api } from '../api'
import { Bouton, Interrupteur } from '../composants'
import { useTiroir } from '../contexte'
import { BoutonTheme } from '../Meuble'
import { ConstructeurNom } from '../NomFichier'
import { ChoixDossier, ChoixFrequence } from '../reglagesCommuns'
import { ChargerReglages } from '../Transfert'

const ETAPES = ['Dossier d’entrée', 'Dossier de sortie', 'Fréquence', 'Nom des fichiers']

/** Premier lancement : quatre questions, une par tiroir. */
export function Bienvenue() {
  const { etat, relire, tenter } = useTiroir()
  const r = etat.reglages
  const [etape, setEtape] = useState(0)
  const [entree, setEntree] = useState(r.entree || etat.proposes.entree)
  const [sortie, setSortie] = useState(r.sortie || etat.proposes.sortie)
  const [frequence, setFrequence] = useState(r.frequence)
  const [modele, setModele] = useState(r.modele)
  const [veille, setVeille] = useState(true)
  const [nuage, setNuage] = useState({ entree: '', sortie: '' })
  const [envoi, setEnvoi] = useState(false)
  useEffect(() => { document.title = 'Bienvenue – Tiroir' }, [])

  const enregistrer = (corps: object) => api<typeof etat>('PUT', '/api/reglages', corps)
  const suivant = async () => {
    setEnvoi(true)
    await tenter(async () => {
      if (etape === 1) setNuage((await enregistrer({ entree, sortie })).nuage)
      if (etape < 3) return setEtape(etape + 1)
      await enregistrer({ entree, sortie, frequence, modele, veille: veille ? 'oui' : 'non', pret: true })
      location.hash = '/'
      await relire()
    })
    setEnvoi(false)
  }

  return (
    <div className="bienvenue">
      <aside className="meuble grand">
        <span className="marque"><img src="/icone.svg" alt="" width={34} height={34} />Tiroir</span>
        <div className="meuble-etapes" aria-hidden>
          {ETAPES.map((nom, i) => (
            <span key={nom} className={`tiroir ${i === etape ? 'actif' : ''} ${i < etape ? 'fait' : ''}`}>
              <span className="tiroir-papiers" />
              <span className="tiroir-face"><span className="etiquette">{nom}</span>{i < etape ? <Check size={18} /> : <span className="poignee" />}</span>
            </span>
          ))}
        </div>
        <BoutonTheme />
      </aside>
      <main>
        <p className="etape">Étape {etape + 1} sur 4</p>
        {etape === 0 && (
          <>
            <h1>Où arrivent vos documents ?</h1>
            <p>Tiroir y prendra vos scans, PDF et e-mails enregistrés. Tout se passe sur cet ordinateur : rien n’est envoyé en ligne.</p>
            <ChoixDossier nom="Dossier d’entrée" aide="Par exemple, le dossier où votre scanner enregistre." valeur={entree} changer={setEntree} nuage={nuage.entree} />
            <p className="discret">Ils arrivent à plusieurs endroits ? Vous ajouterez les autres dossiers ensuite, dans les réglages, chacun avec son dossier de sortie.</p>
            <div className="rangee deja-regle">
              <span className="discret">Un collègue vous a donné ses réglages ?</span>
              <ChargerReglages genre="discret" fini={(e) => { setFrequence(e.reglages.frequence); setModele(e.reglages.modele) }} />
            </div>
          </>
        )}
        {etape === 1 && (
          <>
            <h1>Où ranger les copies ?</h1>
            <p>Tiroir y dépose une copie renommée de chaque document, même de ceux que vous glissez dans sa fenêtre. Vos originaux ne sont ni déplacés, ni modifiés, ni supprimés.</p>
            <ChoixDossier nom="Dossier de sortie" aide="S’il n’existe pas, Tiroir le crée." valeur={sortie} changer={setSortie} nuage={nuage.sortie} />
          </>
        )}
        {etape === 2 && (
          <>
            <h1>À quel rythme ?</h1>
            <p>Dès l’arrivée, vous êtes prévenu tout de suite. Une fois par jour suffit si l’ordinateur est très modeste.</p>
            {(nuage.entree || nuage.sortie) && <p className="bandeau">Un de vos dossiers est synchronisé avec {nuage.entree || nuage.sortie}. Revenez en arrière pour en choisir un qui reste sur cet ordinateur.</p>}
            <ChoixFrequence valeur={frequence} changer={setFrequence} />
            <div className="ligne-reglage veille"><span><strong>Veiller en arrière-plan</strong><small>Tiroir démarre avec Windows, sans fenêtre. Il surveille vos dossiers et votre messagerie, et vous prévient quand un devis ou une facture arrive. Son icône reste près de l’heure.</small></span>
              <Interrupteur nom="Veiller en arrière-plan" actif={veille} changer={setVeille} />
            </div>
          </>
        )}
        {etape === 3 && (
          <>
            <h1>Comment nommer vos fichiers ?</h1>
            <p>Ajoutez, retirez et déplacez les éléments. Vous pourrez changer d’avis plus tard.</p>
            <ConstructeurNom modele={modele} changer={setModele} />
          </>
        )}
        <div className="rangee bas">
          {etape > 0 && <Bouton icone={ArrowLeft} onClick={() => setEtape(etape - 1)}>Retour</Bouton>}
          <Bouton genre="principal" disabled={envoi} onClick={suivant}>{etape < 3 ? <>Continuer<ArrowRight size={17} aria-hidden /></> : 'Ouvrir Tiroir'}</Bouton>
        </div>
      </main>
    </div>
  )
}
