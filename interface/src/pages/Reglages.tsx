import { Bell, BellOff, BellRing, Cpu, Download, FolderOpen, FolderSync, ListFilter, Mail, MemoryStick, Monitor, Power, RefreshCw, Sparkles, Tag, X, type LucideIcon } from 'lucide-react'
import { useEffect, useState } from 'react'
import { api, envoyer, useLecture } from '../api'
import { Bouton, Choix, Interrupteur, Page } from '../composants'
import { aller, useTiroir } from '../contexte'
import { Couples, SortiePrincipale } from '../Couples'
import { moment, passage, taille, pluriel } from '../format'
import { Avancement } from '../MiseAJour'
import { ConstructeurNom } from '../NomFichier'
import { ChoixFrequence } from '../reglagesCommuns'
import { Transfert } from '../Transfert'
import type { Catalogue as CatalogueIa, Etat, ModeleIa, Reglages as R } from '../types'
import { Messagerie } from './Messagerie'
import { Regles } from './Regles'

export const ONGLETS: [string, string, LucideIcon][] = [
  ['dossiers', 'Dossiers', FolderSync], ['nom', 'Nom des fichiers', Tag], ['regles', 'Règles', ListFilter], ['messagerie', 'Messagerie', Mail], ['alertes', 'Alertes', Bell], ['ia', 'IA locale', Sparkles], ['ordinateur', 'Cet ordinateur', Monitor],
]

export function Reglages({ onglet }: { onglet: string }) {
  const { etat, relire, tenter } = useTiroir()
  const r = etat.reglages
  const changer = async (corps: Partial<{ [K in keyof R]: K extends 'ia' ? Partial<R['ia']> : R[K] }>, message?: string) => {
    const fait = await tenter(() => api('PUT', '/api/reglages', corps), message)
    await relire()
    return fait
  }
  return (
    <Page titre="Réglages">
      <div className="onglets-papier" role="tablist" aria-label="Réglages">
        {ONGLETS.map(([c, n, Icone]) => <button key={c} type="button" role="tab" aria-selected={onglet === c} onClick={() => aller(`/reglages/${c}`)}><Icone size={17} aria-hidden />{n}</button>)}
      </div>
      {onglet === 'dossiers' && (
        <div className="reglages">
          <SortiePrincipale enregistrer={(principale, message) => changer({ principale }, message)} />
          <Couples enregistrer={([premier, ...autres], message) => changer({ ...premier!, autres }, message)} />
          <section><h2>Fréquence d’analyse</h2><ChoixFrequence valeur={r.frequence} changer={(frequence) => changer({ frequence })} /></section>
          <MesNoms noms={r.mes_noms} changer={(mes_noms) => changer({ mes_noms })} />
        </div>
      )}
      {onglet === 'nom' && (
        <div className="reglages">
          <ConstructeurNom modele={r.modele} changer={(modele) => changer({ modele })} />
          <p className="discret">Le nouveau modèle sert aux prochains documents. Ceux déjà rangés gardent leur nom. Pour nommer certains fichiers autrement, créez une <a href="#/reglages/regles">règle</a>.</p>
        </div>
      )}
      {onglet === 'regles' && <Regles />}
      {onglet === 'messagerie' && <Messagerie />}
      {onglet === 'alertes' && <Alertes changer={changer} />}
      {onglet === 'ia' && <IaLocale changer={changer} />}
      {onglet === 'ordinateur' && <Ordinateur changer={changer} />}
    </Page>
  )
}

function Alertes({ changer }: { changer: (c: Partial<R>, message?: string) => Promise<boolean> }) {
  const { etat, tenter } = useTiroir()
  const r = etat.reglages
  const { choix, demarre } = etat.veille
  const [essai, setEssai] = useState<'' | 'en_cours' | 'vue' | 'cachee'>('')
  const essayer = async () => {
    setEssai('en_cours')
    const fait = await tenter(async () => setEssai((await envoyer<{ affichee: boolean }>('/api/alertes/essayer')).affichee ? 'vue' : 'cachee'))
    if (!fait) setEssai('')
  }
  const alerte = (c: keyof R['alertes'], nom: string, aide: string) => (
    <div className="ligne-reglage"><span><strong>{nom}</strong><small>{aide}</small></span>
      <Interrupteur nom={nom} actif={r.alertes[c]} changer={(v) => changer({ alertes: { ...r.alertes, [c]: v } })} />
    </div>
  )
  const parametres = <Bouton icone={BellRing} onClick={() => tenter(() => envoyer('/api/alertes/parametres'))}>Ouvrir les notifications de Windows</Bouton>
  return (
    <div className="reglages">
      <div className="ligne-reglage"><span><strong>Veiller en arrière-plan</strong><small>Tiroir démarre avec Windows, sans fenêtre, et continue quand vous fermez la sienne. Il surveille vos dossiers et votre messagerie, et vous prévient. Son icône est près de l’heure, souvent derrière la flèche « ^ » : un clic droit permet de l’arrêter.</small></span>
        <Interrupteur nom="Veiller en arrière-plan" actif={choix === 'oui' && demarre} changer={(v) => changer({ veille: v ? 'oui' : 'non' })} />
      </div>
      {choix === 'non' && <p className="bandeau">Tiroir s’arrête avec sa fenêtre : les alertes n’apparaissent que lorsqu’elle est ouverte.</p>}
      <section>
        <h2><Bell size={19} aria-hidden />Me prévenir dans Windows</h2>
        {alerte('documents', 'À l’arrivée d’un devis ou d’une facture', 'Une seule alerte pour tout ce qui arrive ensemble. Les nouveaux restent aussi sur l’accueil jusqu’à ce que vous les ayez vus.')}
        {r.frequence.mode !== 'continu' && r.alertes.documents && <p className="discret">Vos dossiers ne sont pas regardés en continu. Prochain passage : {passage(etat.prochain).toLowerCase()}. <a href="#/reglages/dossiers">Changer la fréquence</a></p>}
        {alerte('echeances', 'Avant l’échéance d’une facture à payer', 'Une fois par facture, tant qu’elle n’est pas marquée comme payée.')}
        {alerte('sources', 'Quand une source n’est plus surveillée', 'Messagerie non connectée ou fermée, dossier d’entrée introuvable. Tiroir le rappelle toutes les quatre heures, et une fois par jour si la messagerie n’a jamais été connectée.')}
      </section>
      <section>
        <h2>Combien de temps avant l’échéance ?</h2>
        <Choix nom="Alerte avant échéance" valeur={String(r.alerte_jours)} changer={(v) => changer({ alerte_jours: Number(v) })} options={[['3', '3 jours'], ['7', '7 jours'], ['15', '15 jours'], ['30', '30 jours']]} />
        <p className="discret">Les factures de cette période sont aussi sur l’accueil, dans « À payer ».</p>
      </section>
      <section>
        <h2>Essayer</h2>
        {!etat.alertes.windows ? <>
          <p className="bandeau"><BellOff size={18} aria-hidden />Les notifications sont coupées dans Windows. Les alertes de Tiroir restent sur son accueil, mais n’apparaissent pas à l’écran.</p>
          <p className="discret">Dans la fenêtre qui s’ouvre, activez « Notifications » tout en haut.</p>
          {parametres}
        </> : <>
          <Bouton icone={BellRing} disabled={essai === 'en_cours'} onClick={essayer}>{essai === 'en_cours' ? 'Regardez en bas à droite…' : 'Envoyer une alerte d’essai'}</Bouton>
          {essai === 'vue' && <p role="status">Windows a montré l’alerte.</p>}
          {essai === 'cachee' && <>
            <p role="status" className="bandeau"><BellOff size={18} aria-hidden />Windows n’a pas montré l’alerte. Vérifiez que « Ne pas déranger » est arrêté et que Tiroir a le droit d’envoyer des notifications. En attendant, il garde ses alertes et réessaie toutes les demi-heures.</p>
            {parametres}
          </>}
        </>}
      </section>
    </div>
  )
}

function MesNoms({ noms, changer }: { noms: string[]; changer: (n: string[]) => void }) {
  const [texte, setTexte] = useState('')
  return (
    <section>
      <h2>Vos noms</h2>
      <p className="discret">Votre nom ou celui de votre société, tel qu’il figure sur les documents reçus. Tiroir ne le prendra jamais pour l’expéditeur.</p>
      <form className="rangee" onSubmit={(e) => {
        e.preventDefault()
        if (texte.trim()) changer([...noms, texte.trim()])
        setTexte('')
      }}>
        {noms.map((n) => <span key={n} className="jeton">{n}<button type="button" aria-label={`Retirer ${n}`} onClick={() => changer(noms.filter((x) => x !== n))}><X size={14} /></button></span>)}
        <input aria-label="Ajouter un nom" placeholder="Ajouter un nom" value={texte} onChange={(e) => setTexte(e.target.value)} />
        <button type="submit" className="bouton simple" disabled={!texte.trim()}>Ajouter</button>
      </form>
    </section>
  )
}

const AVIS = { adapte: 'Adapté à cet ordinateur', juste: 'Possible, mais lent', lourd: 'Trop lourd pour cet ordinateur' }

function IaLocale({ changer }: { changer: (c: { ia: Partial<R['ia']> }) => Promise<unknown> }) {
  const { etat, relire, tenter } = useTiroir()
  const { ia } = etat.reglages
  const { valeur: modeles, relire: chercher } = useLecture<ModeleIa[]>('/api/ia/modeles', etat.telechargement ? 1 : 0)
  const connecter = async (m: ModeleIa) => {
    await tenter(() => envoyer('/api/ia/connecter', { moteur: m.moteur, modele: m.modele }), 'IA connectée.')
    await relire()
  }
  const automatique = async (v: boolean) => {
    await tenter(() => envoyer('/api/ia/connecter', v ? {} : { moteur: ia.moteur, modele: ia.modele }), v ? 'Tiroir choisit le modèle.' : 'Le modèle ne changera plus tout seul.')
    await relire()
  }
  const chercherModeles = async () => {
    await chercher()
    await relire()
  }
  const deconnecter = async () => {
    await tenter(() => envoyer('/api/ia/deconnecter'), 'IA déconnectée. Sa mémoire est libérée.')
    await relire()
  }
  return (
    <div className="reglages">
      <p>Tiroir lit la plupart des documents avec des règles simples, sans IA. L’IA locale aide pour les cas difficiles et pour les questions ouvertes. Elle fonctionne sur cet ordinateur, sans abonnement. Internet ne sert qu’à télécharger le modèle, une seule fois.</p>
      <section>
        <h2>Modèles sur cet ordinateur</h2>
        <div className="ligne-reglage"><span><strong>Choisir automatiquement</strong><small>Tiroir connecte le modèle le plus capable que cet ordinateur fait tourner sans peine.</small></span>
          <Interrupteur nom="Choisir automatiquement" actif={ia.connectee && ia.auto} disabled={!ia.modele} changer={automatique} />
        </div>
        <ul className="modeles">
          {modeles?.map((m) => {
            const actif = ia.connectee && ia.modele === m.modele && ia.moteur === m.moteur
            return (
              <li key={m.moteur + m.modele} className={actif ? 'actif' : ''} title={m.modele}>
                <div>
                  <strong>{m.nom} <span className="parametres">{m.parametres}</span></strong>
                  <small>{[modeles.some((x) => x !== m && x.nom === m.nom && x.parametres === m.parametres) && m.modele, taille(m.taille), m.moteur === 'ollama' ? 'via Ollama' : 'moteur intégré'].filter(Boolean).join(', ')}. <span className={`avis-${m.avis}`}>{AVIS[m.avis]}</span></small>
                </div>
                {actif ? <Bouton genre="danger" onClick={deconnecter}>Déconnecter</Bouton> : <Bouton onClick={() => connecter(m)}>Connecter</Bouton>}
              </li>
            )
          })}
          {modeles?.length === 0 && <li className="discret">Aucun modèle pour l’instant. Choisissez-en un ci-dessous, ou copiez un fichier .gguf dans le dossier des modèles.</li>}
        </ul>
        <div className="rangee">
          <Bouton icone={FolderOpen} onClick={() => tenter(() => envoyer('/api/ouvrir-dossier', { lieu: 'modeles' }))}>Dossier des modèles</Bouton>
          <Bouton genre="discret" onClick={() => void chercherModeles()}>Chercher à nouveau</Bouton>
        </div>
      </section>
      <Catalogue rafraichir={chercherModeles} />
      <section>
        <h2>Mémoire de l’assistant</h2>
        <p>{etat.passages.passages === 0 ? 'Vide pour l’instant : elle se remplit à chaque document lu.'
          : etat.passages.attente > 0 && etat.passages.sens ? `${pluriel(etat.passages.passages, 'passage')} de vos documents, dont ${etat.passages.attente.toLocaleString('fr-FR')} en cours d’apprentissage.`
            : `${pluriel(etat.passages.passages, 'passage appris', 'passages appris')} dans vos documents.`}</p>
        <p className="discret">{etat.passages.sens ? 'Tout le texte lu est gardé sur cet ordinateur et se retrouve par ses mots ou par son sens, même sans modèle d’IA.' : 'La recherche se fait seulement par mots : les fichiers de la recherche par le sens sont absents. Réinstallez Tiroir pour les retrouver.'}</p>
        {etat.passages.souvenirs > 0 && <p className="discret">{pluriel(etat.passages.souvenirs, 'échange gardé', 'échanges gardés')} avec leur date. <a href="#/assistant/historique">Voir les conversations</a></p>}
      </section>
      <section>
        <h2>Quand l’utiliser ?</h2>
        <Choix nom="Usage de l’IA" valeur={ia.usage} changer={(usage) => changer({ ia: { usage } })} options={[['econome', 'Seulement en cas de doute'], ['toujours', 'Pour chaque document']]} />
        <p className="discret">{ia.usage === 'econome' ? 'Conseillé : l’IA ne répond que sur les informations manquantes, puis libère la mémoire.' : 'Plus lent : l’IA relit tout, même les documents déjà clairs.'}</p>
      </section>
      <section>
        <h2>Réponses de l’assistant</h2>
        <Choix nom="Réponses de l’assistant" valeur={ia.reponses} changer={(reponses) => changer({ ia: { reponses } })} options={[['developpees', 'Développées'], ['courtes', 'Courtes']]} />
        <p className="discret">{etat.ia.courtes ? 'Le modèle connecté se trompe souvent : ses réponses restent courtes, quel que soit ce choix.' : ia.reponses === 'developpees' ? 'L’IA explique sa réponse et parle de chaque document trouvé. Les comptes et les totaux restent calculés par Tiroir.' : 'Plus rapide : l’essentiel en une ou deux phrases, sans commentaire sur les totaux.'}</p>
      </section>
      <label className="ligne-reglage"><span><strong>Résumer chaque document</strong><small>L’IA écrit deux ou trois phrases par document, et l’assistant s’en sert pour vos recherches. Les nouveaux sont résumés à leur arrivée, les anciens quand vous n’utilisez pas l’ordinateur.{etat.passages.resumes > 0 && ` ${pluriel(etat.passages.resumes, 'résumé écrit', 'résumés écrits')}.`}{ia.resumes && ia.connectee && etat.passages.a_resumer > 0 && ` ${pluriel(etat.passages.a_resumer, 'document attend', 'documents attendent')} le leur.`}</small></span>
        <Interrupteur nom="Résumer chaque document" actif={ia.resumes} changer={(v) => changer({ ia: { resumes: v } })} />
      </label>
      <section>
        <h2>Libérer la mémoire après</h2>
        <Choix nom="Mise en veille" valeur={String(ia.repos)} changer={(v) => changer({ ia: { repos: Number(v) } })} options={[['30', '30 secondes'], ['120', '2 minutes'], ['600', '10 minutes']]} />
      </section>
      {ia.moteur === 'ollama' && <label className="ligne-reglage"><span><strong>Utiliser la carte graphique s’il y en a une</strong><small>Ollama répond plus vite avec elle. Le moteur intégré à Tiroir, lui, utilise seulement le processeur.</small></span>
        <Interrupteur nom="Utiliser la carte graphique" actif={ia.carte_graphique} changer={(v) => changer({ ia: { carte_graphique: v } })} />
      </label>}
    </div>
  )
}

const NIVEAUX = { conseille: 'Conseillé pour cet ordinateur', possible: 'Possible', prudence: 'Déconseillé ici', impossible: 'Impossible ici' }

/** Modèles essayés avec Tiroir. L'avis vient d'une mesure de cet ordinateur ; ceux qu'il ne peut pas faire tourner sont grisés. */
function Catalogue({ rafraichir }: { rafraichir: () => Promise<unknown> }) {
  const { etat, relire, tenter } = useTiroir()
  const t = etat.telechargement
  const { valeur, erreur } = useLecture<CatalogueIa>('/api/ia/catalogue', t ? 1 : 0)
  const [averti, setAverti] = useState('')
  const [oubli, setOubli] = useState('')
  const agir = async (f: () => Promise<unknown>, reussite?: string) => {
    setAverti('')
    setOubli('')
    await tenter(f, reussite)
    await relire()
    await rafraichir()
  }
  const telecharger = (id: string) => agir(() => envoyer('/api/ia/telecharger', { id }))
  return (
    <section>
      <h2>Modèles proposés</h2>
      <p className="discret">{erreur ? erreur.message : valeur ? `Cet ordinateur : ${valeur.pc}. L’avis vient de nos essais et d’une mesure de sa vitesse.` : 'Mesure de cet ordinateur…'}</p>
      <ul className="modeles catalogue">
        {valeur?.modeles.map((m) => {
          const enCours = t?.id === m.id
          return (
            <li key={m.id} className={m.etat}>
              <div>
                <strong title={m.fichier}>{m.nom} <span className="parametres">{m.parametres}</span> <span className={`niveau n-${m.etat}`}>{NIVEAUX[m.etat]}</span></strong>
                <small>{m.surnom}, {taille(m.taille)}. {m.etat === 'impossible' ? m.raison : `Environ ${m.attente} par réponse, ${m.justes} bonnes réponses sur ${m.sur} à nos essais.`}</small>
                {(averti === m.id || (m.etat === 'conseille' && m.raison)) && <p className="bandeau">{m.raison}</p>}
                {enCours && (t.erreur ? <p className="bandeau">{t.erreur}</p> : <progress value={t.fait} max={t.total} aria-label="Téléchargement" />)}
              </div>
              {enCours ? <>
                {t.erreur && <Bouton onClick={() => telecharger(m.id)}>Réessayer</Bouton>}
                <Bouton genre="discret" onClick={() => agir(() => api('DELETE', '/api/ia/telecharger'))}>Annuler</Bouton>
              </> : m.present ? (oubli === m.id
                ? <><Bouton genre="danger" onClick={() => agir(() => api('DELETE', `/api/ia/modeles/${m.id}`), 'Modèle supprimé.')}>Supprimer</Bouton><Bouton genre="discret" onClick={() => setOubli('')}>Annuler</Bouton></>
                : <Bouton genre="discret" onClick={() => setOubli(m.id)}>Supprimer…</Bouton>)
                : averti === m.id ? <Bouton genre="danger" onClick={() => telecharger(m.id)}>Télécharger quand même</Bouton>
                  : <Bouton genre={m.etat === 'conseille' ? 'principal' : 'simple'} disabled={m.etat === 'impossible' || (!!t && !t.erreur)} onClick={() => (m.etat === 'prudence' ? setAverti(m.id) : void telecharger(m.id))}>Télécharger</Bouton>}
            </li>
          )
        })}
      </ul>
    </section>
  )
}

function MisesAJour({ changer }: { changer: (c: { maj: { auto: boolean } }) => Promise<unknown> }) {
  const { etat, relire, tenter, avertir } = useTiroir()
  const { maj } = etat
  const [cherche, setCherche] = useState(false)
  const chercher = async () => {
    setCherche(true)
    await tenter(async () => {
      if (!(await envoyer<Etat>('/api/maj/verifier')).maj.version) avertir('Tiroir est à jour.')
    })
    await relire()
    setCherche(false)
  }
  return (
    <section>
      <h2><RefreshCw size={19} aria-hidden />Mises à jour</h2>
      <p>Version {etat.version}. {maj.version ? <strong>La version {maj.version} est disponible.</strong> : maj.verifiee && `Tiroir est à jour. Dernière vérification le ${moment(maj.verifiee)}.`}</p>
      {maj.phase === 'telechargement' ? <>
        <Avancement />
        <Bouton genre="discret" onClick={async () => { await tenter(() => envoyer('/api/maj/annuler')); await relire() }}>Annuler</Bouton>
      </> : maj.version ? <Bouton genre="principal" icone={Download} disabled={cherche} onClick={chercher}>Voir la mise à jour</Bouton>
        : <Bouton icone={RefreshCw} disabled={cherche} onClick={chercher}>{cherche ? 'Recherche…' : 'Chercher une mise à jour'}</Bouton>}
      <div className="ligne-reglage"><span><strong>Vérifier à l’ouverture de Tiroir</strong><small>Tiroir regarde sur Internet s’il existe une version plus récente. Il n’envoie rien sur vous ni sur vos documents, et n’installe rien sans votre accord.</small></span>
        <Interrupteur nom="Vérifier à l’ouverture de Tiroir" actif={etat.reglages.maj.auto} changer={(auto) => changer({ maj: { auto } })} />
      </div>
    </section>
  )
}

function Ordinateur({ changer }: { changer: (c: { coeurs?: number; theme?: R['theme']; maj?: { auto: boolean } }) => Promise<unknown> }) {
  const { etat, relire, tenter } = useTiroir()
  const { memoire: m, coeurs, reglages } = etat
  useEffect(() => {
    const t = setInterval(() => void relire(), 4000)
    return () => clearInterval(t)
  }, [relire])
  const tiroir = m.service + m.lecture + m.ia
  const autres = Math.max(0, m.totale - m.libre - tiroir)
  const options = [...new Set([0, 1, 2, 4, 6, 8, 12].filter((n) => n <= coeurs.total))]
  return (
    <div className="reglages">
      <section>
        <h2><MemoryStick size={19} aria-hidden />Mémoire</h2>
        <div className="jauge" role="img" aria-label={`Tiroir utilise ${taille(tiroir)} sur ${taille(m.totale)}`}>
          <span className="jauge-tiroir" style={{ flexBasis: `${Math.max(0.6, (tiroir / m.totale) * 100)}%` }} />
          <span className="jauge-autres" style={{ flexBasis: `${(autres / m.totale) * 100}%` }} />
        </div>
        <p><strong>Tiroir utilise {taille(tiroir)}</strong> en arrière-plan : service {taille(m.service)}, lecture {taille(m.lecture)}, IA {taille(m.ia)}. Il reste {taille(m.libre)} libres sur {taille(m.totale)}.</p>
        {m.lecture + m.ia > 0 && <Bouton onClick={async () => { await tenter(() => envoyer('/api/liberer'), 'Mémoire libérée.'); await relire() }}>Libérer maintenant</Bouton>}
      </section>
      <section>
        <h2><Cpu size={19} aria-hidden />Processeur</h2>
        <Choix nom="Cœurs utilisés" valeur={String(reglages.coeurs)} changer={(v) => changer({ coeurs: Number(v) })} options={options.map((n) => [String(n), n === 0 ? `Automatique (${coeurs.conseilles})` : String(n)])} />
        <p className="discret">Nombre de cœurs utilisés pendant la lecture, sur {coeurs.total}. Moins de cœurs, c’est plus lent, mais l’ordinateur reste plus fluide.</p>
      </section>
      <Transfert />
      <MisesAJour changer={changer} />
      <section>
        <h2>Apparence</h2>
        <Choix nom="Apparence" valeur={reglages.theme} changer={(theme) => changer({ theme })} options={[['auto', 'Comme Windows'], ['clair', 'Clair'], ['sombre', 'Sombre']]} />
      </section>
      <section className="fin">
        <Bouton icone={Power} onClick={() => tenter(async () => { await envoyer('/api/quitter'); document.body.classList.add('quitte') })}>Arrêter Tiroir</Bouton>
        <p className="discret">Il ne surveille plus rien et n’alerte plus jusqu’à sa prochaine ouverture. Pour qu’il ne démarre plus avec Windows, voyez <a href="#/reglages/alertes">Alertes</a>.</p>
      </section>
    </div>
  )
}
