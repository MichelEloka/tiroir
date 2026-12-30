import { MailPlus, Plus, RefreshCw, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { api, envoyer, useLecture } from '../api'
import { Bouton, Choix, Interrupteur } from '../composants'
import { useTiroir } from '../contexte'
import { moment, pluriel } from '../format'
import { ChoixFrequence } from '../reglagesCommuns'
import type { Messagerie as M, ReglagesMessagerie } from '../types'

const VIDE = { expediteur: '', titre: '' }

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
        <ul className="modeles">
          {clients.map((c) => {
            const actif = r.actif && r.client === c.id
            return (
              <li key={c.id} className={actif ? 'actif' : c.utilisable ? '' : 'impossible'}>
                <div>
                  <strong>{c.nom}</strong>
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
        {nouveau && <div className="rangee"><Bouton onClick={() => tenter(() => envoyer('/api/ouvrir-dossier', { lieu: 'entree' }))}>Ouvrir le dossier d’entrée</Bouton></div>}
      </section>
      {r.actif && <>
        <section>
          <h2>Dernière lecture</h2>
          {suivi.message ? <p className="bandeau">{suivi.message}</p>
            : <p>{suivi.en_cours ? 'Lecture en cours…' : suivi.dernier ? `${moment(suivi.dernier)}. ${suivi.recus ? `${pluriel(suivi.recus, 'document reçu', 'documents reçus')}.` : 'Rien de nouveau.'}` : 'Pas encore faite.'}</p>}
          <Bouton icone={RefreshCw} disabled={suivi.en_cours} onClick={() => tenter(() => envoyer('/api/messagerie/relever'))}>Lire maintenant</Bouton>
        </section>
        <Filtres key={JSON.stringify(r.filtres)} r={r} changer={changer} />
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

function Filtres({ r, changer }: { r: ReglagesMessagerie; changer: (c: Partial<ReglagesMessagerie>, message?: string) => Promise<void> }) {
  const [lignes, setLignes] = useState(r.filtres.length ? r.filtres : [VIDE])
  const pleines = lignes.filter((l) => l.expediteur.trim() || l.titre.trim())
  const change = JSON.stringify(pleines) !== JSON.stringify(r.filtres)
  const [aide, setAide] = useState(false)
  useEffect(() => { setAide(!r.tous && !r.filtres.length) }, [r.tous, r.filtres.length])
  const modifier = (i: number, x: Partial<typeof VIDE>) => setLignes(lignes.map((l, k) => (k === i ? { ...l, ...x } : l)))
  return (
    <section>
      <h2>Quels e-mails prendre ?</h2>
      {aide && <p className="bandeau"><MailPlus size={18} aria-hidden />Pour l’instant, Tiroir ne prend que le dossier « Tiroir » de votre messagerie. Indiquez un expéditeur ou un titre pour en prendre d’autres.</p>}
      <form className="filtres" onSubmit={(e) => { e.preventDefault(); void changer({ filtres: pleines }, 'Choix enregistré. Les derniers e-mails vont être relus.') }}>
        {lignes.map((l, i) => (
          <div key={i} className="filtre">
            <label><span>Expéditeur</span><input value={l.expediteur} placeholder="compta@fournisseur.fr, @assureur.fr" disabled={r.tous} onChange={(e) => modifier(i, { expediteur: e.target.value })} /></label>
            <label><span>Titre contenant</span><input value={l.titre} placeholder="facture, devis" disabled={r.tous} onChange={(e) => modifier(i, { titre: e.target.value })} /></label>
            <Bouton genre="discret" icone={X} aria-label="Retirer cette ligne" disabled={r.tous || (lignes.length === 1 && !pleines.length)} onClick={() => setLignes(lignes.length > 1 ? lignes.filter((_, k) => k !== i) : [VIDE])} />
          </div>
        ))}
        <div className="rangee">
          <Bouton icone={Plus} disabled={r.tous} onClick={() => setLignes([...lignes, VIDE])}>Ajouter une ligne</Bouton>
          {change && <Bouton genre="principal" type="submit">Enregistrer</Bouton>}
        </div>
      </form>
      <p className="discret">Un e-mail est pris s’il correspond à une ligne. Avec un expéditeur et un titre, il doit respecter les deux. Laissez vide ce qui ne compte pas.</p>
      <div className="ligne-reglage"><span><strong>Tous les e-mails avec une pièce jointe</strong><small>Quel que soit l’expéditeur. Déconseillé si vous recevez beaucoup de publicité.</small></span>
        <Interrupteur nom="Tous les e-mails avec une pièce jointe" actif={r.tous} changer={(tous) => changer({ tous })} />
      </div>
      <div className="ligne-reglage"><span><strong>Garder aussi le texte de l’e-mail</strong><small>Sinon, seules les pièces jointes deviennent des documents. Un e-mail sans pièce jointe est toujours gardé.</small></span>
        <Interrupteur nom="Garder aussi le texte de l’e-mail" actif={r.texte} changer={(texte) => changer({ texte })} />
      </div>
      <p className="discret">Astuce : créez dans votre messagerie un dossier nommé « Tiroir ». Tout e-mail que vous y glissez est pris, sans autre réglage.</p>
    </section>
  )
}
