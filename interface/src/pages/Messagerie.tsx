import { Check, CircleQuestionMark, FolderInput, MailOpen, MailPlus, Plus, RefreshCw, X } from 'lucide-react'
import { useEffect, useState, type ReactNode } from 'react'
import { api, envoyer, useLecture } from '../api'
import { Bouton, Choix, Dialogue, Interrupteur, OuvrirDossier } from '../composants'
import { useTiroir } from '../contexte'
import { moment, pluriel } from '../format'
import { ChoixFrequence } from '../reglagesCommuns'
import type { FiltreMail, Lien, Messagerie as M, ReglagesMessagerie } from '../types'

const LIENS: Partial<Record<Lien['etat'], string>> = { connectee: 'Connecté', fermee: 'Fermé', panne: 'Ne répond plus' }
const VIDE: FiltreMail = { expediteur: '', titre: '' }

/** Lecture de la messagerie déjà installée. Rien n'est modifié dans la boîte aux lettres. */
export function Messagerie() {
  const { etat, version, relire: relireEtat, tenter } = useTiroir()
  const { valeur, relire } = useLecture<M>('/api/messagerie', version)
  const changer = async (corps: Partial<ReglagesMessagerie>, message?: string) => {
    await tenter(() => api('PUT', '/api/messagerie', corps), message)
    await Promise.all([relire(), relireEtat()])
  }
  if (!valeur) return null
  const { clients, reglages: r } = valeur
  const suivi = etat.messagerie
  const nouveau = clients.some((c) => c.id === 'outlook-nouveau')
  return (
    <div className="reglages">
      <p>Tiroir peut prendre les documents reçus par e-mail. Il lit ce que votre logiciel de messagerie a déjà reçu sur cet ordinateur : aucun mot de passe, aucun serveur, et aucun e-mail n’est modifié.</p>
      <section>
        <h2>Votre messagerie</h2>
        <Messageries clients={clients} r={r} changer={changer} />
        {nouveau && <div className="rangee"><OuvrirDossier lieu="entree" bouton={FolderInput}>Ouvrir {etat.reglages.autres.length ? 'un' : 'le'} dossier d’entrée</OuvrirDossier></div>}
      </section>
      {r.actif && <>
        <section>
          <h2>Dernière lecture</h2>
          {suivi.message ? <p className="bandeau">{suivi.message}</p>
            : <p>{suivi.en_cours ? 'Lecture en cours…' : suivi.dernier ? `${moment(suivi.dernier)}. ${suivi.recus ? `${pluriel(suivi.recus, 'document reçu', 'documents reçus')}.` : 'Rien de nouveau.'}` : 'Pas encore faite.'}</p>}
          <div className="rangee">
            {suivi.lien.etat === 'fermee' && <Bouton genre="principal" icone={MailOpen} onClick={() => tenter(() => envoyer('/api/messagerie/ouvrir'))}>Ouvrir Outlook</Bouton>}
            <Bouton icone={RefreshCw} disabled={suivi.en_cours} onClick={() => tenter(() => envoyer('/api/messagerie/relever'))}>Lire maintenant</Bouton>
          </div>
        </section>
        <Filtres key={JSON.stringify([r.surveiller, r.filtres])} r={r} changer={changer} />
        <section>
          <h2>Quand ?</h2>
          <ChoixFrequence quoi="messagerie" valeur={r.frequence} changer={(frequence) => changer({ frequence })} />
        </section>
        <section>
          <h2>E-mails plus anciens</h2>
          <Choix nom="Remonter à" valeur={String(r.remonter)} changer={(v) => changer({ remonter: Number(v) })} options={[['1', 'Un jour'], ['7', '7 jours'], ['30', '30 jours'], ['366', 'Un an']]} />
          <p className="discret">Jusqu’où Tiroir remonte à la première lecture. Un e-mail déjà pris ne l’est jamais deux fois.</p>
        </section>
      </>}
    </div>
  )
}

type Changer = (corps: Partial<ReglagesMessagerie>, message?: string) => Promise<void>
/** Les logiciels de messagerie de cet ordinateur, et ce que Tiroir peut en lire. */
export function Messageries({ clients, r, changer }: { clients: M['clients']; r: ReglagesMessagerie; changer: Changer }) {
  const { etat } = useTiroir()
  return (
    <ul className="modeles">
      {clients.map((c) => {
        const actif = r.actif && r.client === c.id
        return (
          <li key={c.id} className={actif ? 'actif' : c.utilisable ? '' : 'impossible'}>
            <div>
              <strong>{c.nom}{actif && <span className={`etat-lien ${etat.messagerie.lien.etat}`}>{LIENS[etat.messagerie.lien.etat]}</span>}</strong>
              <small>{!c.utilisable ? 'Microsoft ne laisse aucun programme de l’ordinateur le lire. Faites glisser l’e-mail jusqu’au dossier d’entrée : Tiroir le prendra.'
                : c.id === 'outlook' ? 'Lu quand Outlook est ouvert. Tiroir ne l’ouvre jamais lui-même.' : 'Lu même quand Thunderbird est fermé.'}</small>
            </div>
            {c.utilisable && (actif ? <Bouton genre="danger" onClick={() => changer({ actif: false }, 'Messagerie déconnectée.')}>Déconnecter</Bouton>
              : <Bouton genre={r.actif ? 'simple' : 'principal'} onClick={() => changer({ actif: true, client: c.id }, 'Messagerie connectée.')}>Connecter</Bouton>)}
          </li>
        )
      })}
      {!clients.length && <li className="discret">Ni Outlook ni Thunderbird sur cet ordinateur. Vous pouvez toujours déposer un e-mail enregistré (.eml ou .msg) dans Tiroir.</li>}
    </ul>
  )
}

type Surveiller = ReglagesMessagerie['surveiller']
const CHOIX: [Surveiller, string][] = [['expediteurs', 'Les adresses'], ['titres', 'Les titres'], ['deux', 'Les deux']]
export const EXPLIQUE: Record<Surveiller, string> = {
  expediteurs: 'Un e-mail est pris si son adresse correspond à une des lignes, quel que soit son titre.',
  titres: 'Un e-mail est pris si son titre correspond à une des lignes, quel que soit son expéditeur.',
  deux: 'Un e-mail est pris s’il correspond à une des lignes : l’adresse et le titre. Laissez vide ce qui ne compte pas.',
}

export interface Choisis { surveiller: Surveiller; lignes: FiltreMail[] }
/** Les lignes remplies, sans la colonne que l'on ne surveille pas. */
export const utiles = ({ surveiller, lignes }: Choisis): FiltreMail[] => lignes
  .map((l) => ({ expediteur: surveiller !== 'titres' ? l.expediteur.trim() : '', titre: surveiller !== 'expediteurs' ? l.titre.trim() : '', motif: !!l.motif }))
  .filter((l) => l.expediteur || l.titre)

export function TitreFiltres() {
  const [aide, setAide] = useState(false)
  return (
    <header className="titre-aide">
      <h2>Quels e-mails prendre ?</h2>
      <Bouton genre="discret" icone={CircleQuestionMark} onClick={() => setAide(true)}>Comment ça marche ?</Bouton>
      {aide && <AideFiltres fermer={() => setAide(false)} />}
    </header>
  )
}

/** Adresses et titres à surveiller, une ligne par cas. */
export function LignesFiltres({ choisis, changer, children }: { choisis: Choisis; changer: (c: Choisis) => void; children?: ReactNode }) {
  const { surveiller, lignes } = choisis
  const adresses = surveiller !== 'titres', titres = surveiller !== 'expediteurs'
  const poser = (l: FiltreMail[]) => changer({ surveiller, lignes: l })
  const modifier = (i: number, x: Partial<FiltreMail>) => poser(lignes.map((l, k) => (k === i ? { ...l, ...x } : l)))
  return (
    <>
      <div className="rangee"><span>Tiroir surveille</span><Choix nom="Ce que Tiroir surveille" valeur={surveiller} changer={(s) => changer({ surveiller: s, lignes })} options={CHOIX} /></div>
      {lignes.map((l, i) => (
        <div key={i} className={`filtre ${surveiller === 'deux' ? '' : 'seul'}`}>
          {adresses && <label><span>Adresse de l’expéditeur</span><input value={l.expediteur} spellCheck={false} placeholder={l.motif ? '@(fournisseur|assureur)\\.fr$' : 'compta@fournisseur.fr, @assureur.fr'} onChange={(e) => modifier(i, { expediteur: e.target.value })} /></label>}
          {titres && <label><span>Titre contenant</span><input value={l.titre} spellCheck={false} placeholder={l.motif ? '^facture|devis' : 'facture, devis'} onChange={(e) => modifier(i, { titre: e.target.value })} /></label>}
          <label className="motif" title="La ligne est un motif (regex)"><input type="checkbox" checked={!!l.motif} onChange={(e) => modifier(i, { motif: e.target.checked })} />Motif</label>
          <Bouton genre="discret" icone={X} aria-label="Retirer cette ligne" disabled={lignes.length === 1 && !utiles(choisis).length} onClick={() => poser(lignes.length > 1 ? lignes.filter((_, k) => k !== i) : [VIDE])} />
        </div>
      ))}
      <div className="rangee">
        <Bouton icone={Plus} onClick={() => poser([...lignes, VIDE])}>Ajouter une ligne</Bouton>
        {children}
      </div>
    </>
  )
}

export function ToutPrendre({ r, changer }: { r: ReglagesMessagerie; changer: Changer }) {
  return (
    <div className="ligne-reglage"><span><strong>Tous les e-mails avec une pièce jointe</strong><small>Quel que soit l’expéditeur. Déconseillé si vous recevez beaucoup de publicité.</small></span>
      <Interrupteur nom="Tous les e-mails avec une pièce jointe" actif={r.tous} changer={(tous) => changer({ tous })} />
    </div>
  )
}

function Filtres({ r, changer }: { r: ReglagesMessagerie; changer: Changer }) {
  const [choisis, setChoisis] = useState<Choisis>({ surveiller: r.surveiller, lignes: r.filtres.length ? r.filtres : [VIDE] })
  const { surveiller } = choisis, filtres = utiles(choisis)
  const change = surveiller !== r.surveiller || JSON.stringify(filtres) !== JSON.stringify(r.filtres.map((l) => ({ expediteur: l.expediteur, titre: l.titre, motif: !!l.motif })))
  return (
    <section>
      <TitreFiltres />
      {!r.tous && !r.filtres.length && <p className="bandeau"><MailPlus size={18} aria-hidden />Pour l’instant, Tiroir ne prend que le dossier « Tiroir » de votre messagerie. Indiquez une adresse ou un titre pour en prendre d’autres.</p>}
      <form className="filtres" onSubmit={(e) => { e.preventDefault(); void changer({ surveiller, filtres }, 'Choix enregistré. Les derniers e-mails vont être relus.') }}>
        <fieldset disabled={r.tous}>
          <LignesFiltres choisis={choisis} changer={setChoisis}>{change && <Bouton genre="principal" type="submit">Enregistrer</Bouton>}</LignesFiltres>
        </fieldset>
      </form>
      <p className="discret">{EXPLIQUE[surveiller]}</p>
      <ToutPrendre r={r} changer={changer} />
      <div className="ligne-reglage"><span><strong>Garder aussi le texte de l’e-mail</strong><small>Sinon, seules les pièces jointes deviennent des documents. Un e-mail sans pièce jointe est toujours gardé.</small></span>
        <Interrupteur nom="Garder aussi le texte de l’e-mail" actif={r.texte} changer={(texte) => changer({ texte })} />
      </div>
      <p className="discret">Astuce : créez dans votre messagerie un dossier nommé « Tiroir ». Tout e-mail que vous y glissez est pris, sans autre réglage.</p>
    </section>
  )
}

interface Exemple { champ: 'expediteur' | 'titre'; cherche: string; dit: string; texte: string }
const MOTS: Exemple[] = [
  { champ: 'expediteur', cherche: 'compta@fournisseur.fr', dit: 'Cette adresse, et aucune autre', texte: 'compta@fournisseur.fr' },
  { champ: 'expediteur', cherche: '@assureur.fr', dit: 'Toutes les adresses de cet assureur', texte: 'contrats@assureur.fr' },
  { champ: 'titre', cherche: 'facture, devis', dit: 'Un titre qui contient l’un ou l’autre', texte: 'Votre facture de décembre' },
]
const MOTIFS: Exemple[] = [
  { champ: 'titre', cherche: 'facture|devis', dit: 'La barre | veut dire «\u00a0ou\u00a0»', texte: 'Votre devis pour la toiture' },
  { champ: 'titre', cherche: '^facture', dit: '^ : le titre commence par «\u00a0facture\u00a0»', texte: 'Facture de décembre' },
  { champ: 'titre', cherche: '2026$', dit: '$ : le titre finit par «\u00a02026\u00a0»', texte: 'Relevé annuel 2026' },
  { champ: 'titre', cherche: 'facture \\d+', dit: '\\d+ : un nombre, quel qu’il soit', texte: 'Facture 2451' },
  { champ: 'titre', cherche: 'relevé.*banque', dit: '.* : n’importe quoi entre les deux mots', texte: 'Relevé de votre banque' },
  { champ: 'expediteur', cherche: '@(assureur|banque)\\.fr$', dit: 'Les adresses de l’assureur ou de la banque', texte: 'conseil@banque.fr' },
]

/** Explique les filtres avec des exemples que l'on peut essayer tout de suite. */
function AideFiltres({ fermer }: { fermer: () => void }) {
  const [x, setX] = useState({ ...MOTS[2]!, motif: false })
  const [res, setRes] = useState<{ pris: boolean; erreur: string } | null>(null)
  useEffect(() => {
    let utile = true
    const attente = setTimeout(() => envoyer<{ pris: boolean; erreur: string }>('/api/messagerie/essayer', x).then((v) => utile && setRes(v), () => {}), 150)
    return () => { utile = false; clearTimeout(attente) }
  }, [x])
  const table = (exemples: Exemple[], motif: boolean) => (
    <ul className="exemples-motifs">
      {exemples.map((e) => <li key={e.cherche}><button type="button" title="Essayer cet exemple" aria-pressed={x.cherche === e.cherche && x.motif === motif} onClick={() => setX({ ...e, motif })}><code>{e.cherche}</code><span>{e.dit}</span></button></li>)}
    </ul>
  )
  return (
    <Dialogue large titre="Choisir les e-mails à prendre" fermer={fermer} actions={<Bouton genre="principal" onClick={fermer}>J’ai compris</Bouton>}>
      <div className="aide-mails"><div tabIndex={0} role="group" aria-label="Explications">
      <h3>Le plus simple : écrire des mots</h3>
      <p>Écrivez une adresse ou un mot du titre. Une virgule veut dire « ou ». Les majuscules et les accents ne comptent pas.</p>
      {table(MOTS, false)}
      <h3>Pour aller plus loin : les motifs</h3>
      <p>Un motif, ou « regex », est une petite formule qui décrit un texte. Cochez « Motif » au bout de la ligne, puis combinez ces signes :</p>
      {table(MOTIFS, true)}
      </div>
      <div className="essai-motif">
        <h3>Essayez</h3>
        <p className="discret">Cliquez sur un exemple, ou écrivez le vôtre.</p>
        <Choix nom="Ce que l’on essaie" valeur={x.champ} changer={(champ) => setX({ ...x, champ })} options={[['titre', 'Un titre'], ['expediteur', 'Une adresse']]} />
        <label><span>Vous écrivez dans Tiroir</span><input value={x.cherche} spellCheck={false} onChange={(e) => setX({ ...x, cherche: e.target.value })} /></label>
        <label className="motif"><input type="checkbox" checked={x.motif} onChange={(e) => setX({ ...x, motif: e.target.checked })} />C’est un motif</label>
        <label><span>{x.champ === 'titre' ? 'Vous recevez un e-mail intitulé' : 'Vous recevez un e-mail de'}</span><input value={x.texte} spellCheck={false} onChange={(e) => setX({ ...x, texte: e.target.value })} /></label>
        {res && <p role="status" className={`verdict ${res.pris ? 'oui' : 'non'}`}>{res.pris ? <Check size={17} aria-hidden /> : <X size={17} aria-hidden />}{res.erreur || (res.pris ? 'Cet e-mail est pris.' : 'Cet e-mail n’est pas pris.')}</p>}
      </div></div>
    </Dialogue>
  )
}
