import { ArrowLeft, ArrowRight, Check, MailOpen } from 'lucide-react'
import { useEffect, useState } from 'react'
import { api, envoyer, useLecture } from '../api'
import { Bouton, Interrupteur } from '../composants'
import { useTiroir } from '../contexte'
import { BoutonTheme } from '../Meuble'
import { ConstructeurNom } from '../NomFichier'
import { ChoixDossier, ChoixFrequence } from '../reglagesCommuns'
import { ChargerReglages } from '../Transfert'
import type { Messagerie as M, ReglagesMessagerie } from '../types'
import { EXPLIQUE, LignesFiltres, Messageries, TitreFiltres, ToutPrendre, utiles, type Choisis } from './Messagerie'

const ETAPES = ['Dossier d’entrée', 'Dossier de sortie', 'Messagerie', 'Fréquence', 'Nom des fichiers']
/** Sans choix déjà fait, les titres les plus courants : il n'y a rien à écrire pour commencer. */
const mails = (r: ReglagesMessagerie): Choisis => (r.filtres.length ? { surveiller: r.surveiller, lignes: r.filtres } : { surveiller: 'titres', lignes: [{ expediteur: '', titre: 'facture, devis' }] })

/** Premier lancement : cinq questions, une par tiroir. Chacune a déjà sa réponse, on peut donc la passer. */
export function Bienvenue() {
  const { etat, version, relire, tenter } = useTiroir()
  const r = etat.reglages
  const [etape, setEtape] = useState(0)
  const depart = { entree: r.entree || etat.proposes.entree, sortie: r.sortie || etat.proposes.sortie }
  const [entree, setEntree] = useState(depart.entree)
  const [sortie, setSortie] = useState(depart.sortie)
  const [choisis, setChoisis] = useState(() => mails(r.messagerie))
  const [frequence, setFrequence] = useState(r.frequence)
  const [modele, setModele] = useState(r.modele)
  const [veille, setVeille] = useState(true)
  const { valeur: messagerie, relire: relireMessagerie } = useLecture<M>('/api/messagerie', version)
  const [nuage, setNuage] = useState({ entree: '', sortie: '' })
  const [envoi, setEnvoi] = useState(false)
  useEffect(() => { document.title = 'Bienvenue – Tiroir' }, [])
  useEffect(() => { scrollTo(0, 0) }, [etape])

  const enregistrer = (corps: object) => api<typeof etat>('PUT', '/api/reglages', corps)
  const reglerMessagerie = async (corps: Partial<ReglagesMessagerie>, message?: string) => {
    await tenter(() => api('PUT', '/api/messagerie', corps), message)
    await Promise.all([relireMessagerie(), relire()])
  }
  const reliee = r.messagerie.actif, { lien } = etat.messagerie
  /** `passee` : ce qui était écrit à cette étape est oublié, Tiroir garde ce qu'il proposait. */
  const suivant = async (passee = false) => {
    const x = { entree, sortie, frequence, modele, veille: veille ? 'oui' : 'non' }
    if (passee && etape === 0) setEntree(x.entree = depart.entree)
    if (passee && etape === 1) setSortie(x.sortie = depart.sortie)
    if (passee && etape === 3) { setFrequence(r.frequence); setVeille(true) }
    if (passee && etape === 4) x.modele = r.modele
    setEnvoi(true)
    await tenter(async () => {
      if (etape === 1) setNuage((await enregistrer({ entree, sortie: x.sortie })).nuage)
      if (etape === 2 && reliee) {
        await api('PUT', '/api/messagerie', { surveiller: choisis.surveiller, filtres: utiles(choisis) })
        await relire()
      }
      if (etape < 4) return setEtape(etape + 1)
      await enregistrer({ ...x, pret: true })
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
        <p className="etape">Étape {etape + 1} sur 5</p>
        {etape === 0 && (
          <>
            <h1>Où arrivent vos documents ?</h1>
            <p>Tiroir y prendra vos scans, PDF et e-mails enregistrés. Tout se passe sur cet ordinateur : rien n’est envoyé en ligne.</p>
            <ChoixDossier nom="Dossier d’entrée" aide="Par exemple, le dossier où votre scanner enregistre." valeur={entree} changer={setEntree} nuage={nuage.entree} />
            <p className="discret">Ils arrivent à plusieurs endroits ? Vous ajouterez les autres dossiers ensuite, dans les réglages, chacun avec son dossier de sortie.</p>
            <div className="rangee deja-regle">
              <span className="discret">Un collègue vous a donné ses réglages ?</span>
              <ChargerReglages genre="discret" fini={(e) => { setFrequence(e.reglages.frequence); setModele(e.reglages.modele); setChoisis(mails(e.reglages.messagerie)) }} />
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
            <h1>Prendre aussi vos e-mails ?</h1>
            <p>Tiroir lit ce que votre logiciel de messagerie a déjà reçu sur cet ordinateur : aucun mot de passe, aucun serveur, et aucun e-mail n’est modifié.</p>
            {messagerie && (
              <section className="etape-messagerie">
                <Messageries clients={reliee ? messagerie.clients.filter((c) => c.id === r.messagerie.client) : messagerie.clients} r={r.messagerie} changer={reglerMessagerie} />
                {reliee && lien.etat === 'fermee' && <div className="rangee"><span>{lien.nom} est fermé : vos e-mails seront lus dès qu’il sera ouvert.</span><Bouton icone={MailOpen} onClick={() => tenter(() => envoyer('/api/messagerie/ouvrir'))}>Ouvrir {lien.nom}</Bouton></div>}
              </section>
            )}
            {reliee ? (
              <section className="etape-messagerie">
                <TitreFiltres />
                <div className="filtres"><fieldset disabled={r.messagerie.tous}><LignesFiltres choisis={choisis} changer={setChoisis} /></fieldset></div>
                <p className="discret">{r.messagerie.tous || utiles(choisis).length ? EXPLIQUE[choisis.surveiller] : 'Sans adresse ni titre, Tiroir ne prend que les e-mails que vous glissez dans un dossier « Tiroir » de votre messagerie.'}</p>
                <ToutPrendre r={r.messagerie} changer={reglerMessagerie} />
              </section>
            ) : <p className="discret">Une autre messagerie ? Enregistrez l’e-mail dans le dossier d’entrée (.eml ou .msg) : Tiroir le prendra. Vous pourrez aussi relier la vôtre plus tard, dans Réglages › Messagerie.</p>}
          </>
        )}
        {etape === 3 && (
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
        {etape === 4 && (
          <>
            <h1>Comment nommer vos fichiers ?</h1>
            <p>Ajoutez, retirez et déplacez les éléments. Vous pourrez changer d’avis plus tard.</p>
            <ConstructeurNom modele={modele} changer={setModele} />
          </>
        )}
        <div className="rangee bas">
          {etape > 0 && <Bouton icone={ArrowLeft} onClick={() => setEtape(etape - 1)}>Retour</Bouton>}
          {(etape !== 2 || reliee) && <Bouton genre="principal" disabled={envoi} onClick={() => suivant()}>{etape < 4 ? <>Continuer<ArrowRight size={17} aria-hidden /></> : 'Ouvrir Tiroir'}</Bouton>}
          {(etape !== 2 || !reliee) && <Bouton genre={etape === 2 ? 'simple' : 'discret'} disabled={envoi} title="Tiroir garde ce qu’il propose. Tout se change plus tard dans les réglages." onClick={() => suivant(true)}>Passer cette étape</Bouton>}
        </div>
      </main>
    </div>
  )
}
