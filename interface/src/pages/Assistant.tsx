import { ArrowRight, ArrowUp, Calculator, History, Paperclip, Plus, Search, Sparkles, Square, StickyNote, X } from 'lucide-react'
import { useCallback, useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react'
import { converser, lire, useLecture } from '../api'
import { useDepot } from '../App'
import { Bouton, CarteSouvenir, DessinTiroir, LienDoc, Page, Pastille, Source } from '../composants'
import { aller, useTiroir, voirTous } from '../contexte'
import { FORMATS, maintenantIso, moment, nomDoc, periode, pluriel } from '../format'
import { mentions } from '../mentions'
import type { Conversation, Doc, Message } from '../types'

const IDEES = ['Combien reste-t-il à payer ?', 'Quelles factures sont en retard ?', 'Total des factures de décembre', 'Quand ai-je reçu le dernier courrier ?']
const METHODES = {
  calcul: [Calculator, 'Calculé par Tiroir, sans IA'],
  compte: [Calculator, 'Chiffres calculés par Tiroir, commentaire de l’IA locale'],
  recherche: [Search, 'Trouvé par Tiroir, sans IA'],
  ia: [Sparkles, 'Rédigé par l’IA locale. Vérifiez dans le document.'],
  note: [StickyNote, 'Gardé sur cet ordinateur. Supprimez la conversation pour l’oublier.'],
  souvenir: [History, 'Retrouvé dans vos conversations, sans IA'],
} as const

interface Onglet { cle: number; id: number | null; titre: string; question?: string; etat: '' | 'ecrit' | 'repondu' }
const OUBLI = 'conversation-oubliee'
/** Une conversation supprimée ne doit pas rester ouverte dans un onglet. Sans numéro : toutes. */
export const fermerConversation = (id?: number) => dispatchEvent(new CustomEvent(OUBLI, { detail: id }))

/** Plusieurs conversations ouvertes à la fois, une par onglet. Celles qu'on ne regarde pas finissent leur réponse.
 *  `demande` : numéro d'une conversation, « nouvelle », ou rien pour revenir à la dernière ; `question` : posée d'office dans une nouvelle. */
export function Assistant({ demande, question, visible }: { demande?: string; question?: string; visible: boolean }) {
  const { etat, avertir } = useTiroir()
  const [onglets, setOnglets] = useState<Onglet[]>([])
  const [actif, setActif] = useState(0)
  const numero = useRef(0)
  const bande = useRef<HTMLDivElement>(null)

  const changer = useCallback((cle: number, x: Partial<Onglet>) => setOnglets((l) => l.map((o) => (o.cle === cle ? { ...o, ...x } : o))), [])
  const ajouter = (x: Partial<Onglet>) => {
    const cle = ++numero.current
    setOnglets((l) => [...l, { cle, id: null, titre: '', etat: '', ...x }])
    setActif(cle)
  }
  const montrer = (o: Onglet) => {
    setActif(o.cle)
    location.replace(`#/assistant${o.id ? `/${o.id}` : ''}`)
  }
  const nouvelle = () => {
    const vierge = onglets.find((o) => !o.id && !o.etat)
    if (vierge) return montrer(vierge)
    ajouter({})
    location.replace('#/assistant')
  }
  const fermer = (cle: number) => {
    const i = onglets.findIndex((o) => o.cle === cle), reste = onglets.filter((o) => o.cle !== cle)
    setOnglets(reste)
    if (!reste.length) nouvelle()
    else if (cle === actif) montrer(reste[Math.min(i, reste.length - 1)]!)
  }

  useEffect(() => {
    if (!visible) return
    if (demande === 'nouvelle') {
      if (!question) return nouvelle()
      ajouter({ question })
      location.replace('#/assistant')
    } else if (demande) {
      const deja = onglets.find((o) => o.id === Number(demande))
      if (deja) setActif(deja.cle)
      else ajouter({ id: Number(demande) })
    }
  }, [demande, question, visible]) // eslint-disable-line react-hooks/exhaustive-deps -- pas « onglets » : un onglet ajouté serait aussitôt quitté pour l'ancien
  useEffect(() => {
    if (!visible || demande || onglets.length) return
    let actuel = true
    lire<Conversation>('/api/conversations/du-jour').then((c) => { if (actuel) ajouter({ id: c.id }) }, (e) => avertir((e as Error).message, 'erreur'))
    return () => { actuel = false }
  }, [demande, visible, !onglets.length]) // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    const f = (e: Event) => setOnglets((l) => l.filter((o) => (e as CustomEvent<number | undefined>).detail !== undefined && o.id !== (e as CustomEvent<number>).detail))
    addEventListener(OUBLI, f)
    return () => removeEventListener(OUBLI, f)
  }, [])
  useEffect(() => { // l'onglet montré a pu être fermé d'ailleurs
    if (onglets.length && !onglets.some((o) => o.cle === actif)) setActif(onglets.at(-1)!.cle)
    bande.current?.querySelector('[aria-selected=true]')?.scrollIntoView({ block: 'nearest', inline: 'nearest' })
  }, [onglets, actif])

  const sansIa = etat.ia.etat === 'deconnectee' || etat.ia.etat === 'absente'
  return (
    <div hidden={!visible}>
      <Page titre="Assistant" visible={visible} sous={sansIa ? <>Je retrouve et j’additionne vos documents sans IA. <a href="#/reglages/ia">{etat.ia.etat === 'absente' ? 'Ajouter un modèle d’IA' : 'Connecter l’IA locale'}</a> pour les questions ouvertes.</> : 'Vos questions et vos documents restent sur cet ordinateur.'}
        actions={<Bouton icone={History} onClick={() => aller('/assistant/historique')}>Toutes les conversations</Bouton>}>
        <div className="conversations-ouvertes">
          <div className="bande" role="tablist" aria-label="Conversations ouvertes" ref={bande}>
            {onglets.map((o) => {
              const titre = o.titre || 'Nouvelle conversation'
              return (
                <span key={o.cle} role="presentation" className="onglet-conversation" onAuxClick={(e) => e.button === 1 && fermer(o.cle)}>
                  <button type="button" role="tab" aria-selected={o.cle === actif} title={titre} onClick={() => montrer(o)}>
                    {o.etat && <i className={o.etat} role="img" aria-label={o.etat === 'ecrit' ? 'Réponse en cours' : 'Nouvelle réponse'} />}<span>{titre}</span>
                  </button>
                  {(onglets.length > 1 || o.id) && <button type="button" aria-label={`Fermer « ${titre} »`} title="Fermer l’onglet. La conversation est gardée." onClick={() => fermer(o.cle)}><X size={14} aria-hidden /></button>}
                </span>
              )
            })}
          </div>
          {onglets.every((o) => o.id || o.etat) && <Bouton genre="discret" icone={Plus} onClick={nouvelle}>Nouvelle conversation</Bouton>}
        </div>
        {onglets.map((o) => <Echange key={o.cle} o={o} visible={visible && o.cle === actif} changer={changer} fermer={() => fermer(o.cle)} />)}
      </Page>
    </div>
  )
}

function Echange({ o, visible, changer, fermer }: { o: Onglet; visible: boolean; changer: (cle: number, x: Partial<Onglet>) => void; fermer: () => void }) {
  const { etat, importer, avertir } = useTiroir()
  const [messages, setMessages] = useState<Message[] | null>(o.id ? null : [])
  const [texte, setTexte] = useState('')
  const [joints, setJoints] = useState<number[]>([])
  const [etape, setEtape] = useState('')
  const arret = useRef<AbortController | null>(null)
  const ouverte = useRef(o.id)
  const posee = useRef(false)
  const vue = useRef(visible)
  const fin = useRef<HTMLDivElement>(null)
  const champ = useRef<HTMLTextAreaElement>(null)
  const fichiers = useRef<HTMLInputElement>(null)

  useEffect(() => {
    if (o.question && !posee.current) {
      posee.current = true
      void poser(o.question)
    }
    if (!o.id) return
    let actuel = true
    lire<Conversation & { messages: Message[] }>(`/api/conversations/${o.id}`).then((c) => {
      if (!actuel) return
      setMessages(c.messages)
      changer(o.cle, { titre: c.titre })
    }, (e) => {
      if (!actuel) return
      avertir((e as Error).message, 'erreur')
      fermer()
    })
    return () => { actuel = false }
  }, []) // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => () => arret.current?.abort(), [])
  useEffect(() => {
    vue.current = visible
    if (!visible) return
    champ.current?.focus({ preventScroll: true })
    if (o.etat === 'repondu') changer(o.cle, { etat: '' })
  }, [visible]) // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (visible) fin.current?.scrollIntoView({ block: 'end' })
  }, [messages, etape, visible])

  const joindre = useCallback(async (f: File[]) => {
    const ids = await importer(f, 'assistant')
    setJoints((j) => [...j, ...ids].slice(-5))
    champ.current?.focus()
  }, [importer])
  const survol = useDepot(joindre, visible)

  const poser = async (question: string) => {
    if (!question.trim() || etape) return
    const id = Date.now()
    setEtape('Je cherche…')
    changer(o.cle, messages?.length ? { etat: 'ecrit' } : { etat: 'ecrit', titre: question })
    const docs = await Promise.all(joints.map((j) => lire<Doc>(`/api/documents/${j}`).catch(() => null)))
    setMessages((m) => [...(m ?? []), { id, role: 'user', quand: maintenantIso(), contenu: question, documents: docs.filter((d) => d !== null) }, { id: id + 1, role: 'assistant', quand: '', contenu: '', documents: [] }])
    setTexte('')
    setJoints([])
    const suite = (f: (m: Message) => Message) => setMessages((l) => l!.map((m) => (m.id === id + 1 ? f(m) : m)))
    const c = (arret.current = new AbortController())
    try {
      await converser(question, joints, ouverte.current, (e) => {
        if (e.conversation && e.conversation !== ouverte.current) {
          ouverte.current = e.conversation
          changer(o.cle, { id: e.conversation })
          if (vue.current) location.replace(`#/assistant/${e.conversation}`)
        }
        if (e.attente) setEtape('Je lis le document…')
        if (e.sources) {
          suite((m) => ({ ...m, documents: e.sources!, extraits: e.extraits, souvenirs: e.souvenirs, methode: e.methode, voir: e.voir }))
          setEtape(e.methode === 'ia' ? 'L’IA locale lit vos documents…' : 'Je réponds…')
        } else if (e.methode) suite((m) => ({ ...m, methode: e.methode }))
        if (e.texte) {
          suite((m) => ({ ...m, contenu: m.contenu + e.texte }))
          setEtape('J’écris…')
        }
        if (e.etape === 'commentaire') setEtape('L’IA locale regarde ces documents de plus près…')
      }, c.signal)
    } catch (e) {
      if (!c.signal.aborted) suite((m) => ({ ...m, contenu: m.contenu || (e as Error).message }))
    }
    setEtape('')
    changer(o.cle, { etat: vue.current || c.signal.aborted ? '' : 'repondu' })
    if (vue.current) champ.current?.focus()
    else if (!c.signal.aborted) avertir(`Réponse prête : « ${question.length > 60 ? `${question.slice(0, 60)}…` : question} »`, 'bien', { nom: 'Voir', faire: () => aller(`/assistant/${ouverte.current ?? ''}`) })
  }
  const envoyer = (e: FormEvent) => {
    e.preventDefault()
    void poser(texte)
  }

  return (
    <div className="conversation" hidden={!visible} role="tabpanel">
      <div className="fil" aria-live="polite">
        {messages?.length === 0 && (
          <div className="amorce">
            <DessinTiroir ouvert />
            <h2>Que cherchez-vous ?</h2>
            <p>Posez une question sur vos documents, ou joignez-en un pour en parler. Écrivez « Retiens que… » pour me confier une information.</p>
            <div className="idees">{IDEES.map((i) => <button key={i} type="button" onClick={() => void poser(i)}>{i}</button>)}</div>
          </div>
        )}
        {etat.passages.attente > 0 && etat.passages.sens && <p className="discret apprend">Tiroir apprend encore {pluriel(etat.passages.attente, 'passage')} de vos documents. Vous pouvez déjà poser vos questions.</p>}
        {messages?.[0] && periode(messages[0].quand) !== 'Aujourd’hui' && <p className="discret">Conversation commencée le {moment(messages[0].quand)}</p>}
        {messages?.map((m, i) => <Bulle key={m.id} m={m} question={messages[i - 1]?.contenu ?? ''} etape={i === messages.length - 1 ? etape : ''} />)}
        <div ref={fin} className="fin-du-fil" />
      </div>
      <form className={`saisie ${survol ? 'survol' : ''}`} onSubmit={envoyer}>
        {joints.length > 0 && <div className="joints">{joints.map((j) => <Joint key={j} id={j} retirer={() => setJoints(joints.filter((x) => x !== j))} />)}</div>}
        <div className="saisie-ligne">
          <Bouton genre="discret" icone={Paperclip} aria-label="Joindre un document" title="Joindre un document" onClick={() => fichiers.current?.click()} />
          <input ref={fichiers} type="file" multiple hidden accept={FORMATS} onChange={(e) => { void joindre([...(e.target.files ?? [])]); e.target.value = '' }} />
          <textarea
            ref={champ} rows={1} value={texte} aria-label="Votre question"
            placeholder={survol ? 'Lâchez le document ici' : joints.length ? 'Que voulez-vous savoir sur ce document ?' : 'Posez une question ou déposez un document'}
            onChange={(e) => setTexte(e.target.value)}
            onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); void poser(texte) } }}
          />
          {etape ? <Bouton icone={Square} aria-label="Arrêter la réponse" onClick={() => arret.current?.abort()} />
            : <Bouton genre="principal" type="submit" icone={ArrowUp} aria-label="Envoyer" disabled={!texte.trim()} />}
        </div>
      </form>
    </div>
  )
}

function Bulle({ m, question, etape }: { m: Message; question: string; etape: string }) {
  const [Icone, note] = m.methode ? METHODES[m.methode] : [null, '']
  return (
    <article className={`message ${m.role}`}>
      {m.role === 'user' && m.documents.map((d) => <LienDoc key={d.id} doc={d} className="jeton"><Paperclip size={14} aria-hidden />{nomDoc(d)}</LienDoc>)}
      {m.contenu && <div className="message-texte"><Texte t={m.contenu} docs={m.role === 'assistant' ? m.documents : []} /></div>}
      {m.role === 'user' && <small>{moment(m.quand)}</small>}
      {etape && <p className="etape-reponse"><i /><i /><i />{etape}</p>}
      {m.role === 'assistant' && m.documents.length > 0 && m.methode === 'ia' && <small className="consultes">Documents consultés</small>}
      {m.role === 'assistant' && m.documents.length > 0 && <div className="liste">{m.documents.map((d) => <Source key={d.id} doc={d} extrait={m.extraits?.[d.id]} />)}</div>}
      {m.voir && !etape && <Bouton icone={ArrowRight} onClick={() => voirTous(m.voir!, question)}>Voir les {m.voir.total.toLocaleString('fr-FR')} documents</Bouton>}
      {!!m.souvenirs?.length && m.methode !== 'souvenir' && <small className="consultes">Déjà évoqué</small>}
      {!!m.souvenirs?.length && <div className="liste">{m.souvenirs.map((s) => <CarteSouvenir key={s.id} s={s} />)}</div>}
      {m.role === 'assistant' && !etape && Icone && m.contenu && <small className="note-methode"><Icone size={13} aria-hidden />{note}</small>}
    </article>
  )
}

/** Mise en forme minimale (gras, listes, documents cités), sans jamais interpréter de HTML. */
function Texte({ t, docs }: { t: string; docs: Doc[] }) {
  const liens = (l: string): ReactNode[] => mentions(l, docs).map((x, i) => (typeof x === 'string' ? x : <LienDoc key={i} doc={x.doc}>{x.nom}</LienDoc>))
  const gras = (l: string): ReactNode[] => l.split(/\*\*(.+?)\*\*/g).map((x, i) => (i % 2 ? <strong key={i}>{liens(x)}</strong> : <span key={i}>{liens(x)}</span>))
  return <>{t.split('\n').filter((l) => l.trim()).map((l, i) => (/^\s*[-*•]\s/.test(l) ? <p key={i} className="puce">{gras(l.replace(/^\s*[-*•]\s/, ''))}</p> : <p key={i}>{gras(l.replace(/^#+\s/, ''))}</p>))}</>
}

function Joint({ id, retirer }: { id: number; retirer: () => void }) {
  const { version } = useTiroir()
  const { valeur: d } = useLecture<Doc>(`/api/documents/${id}`, version)
  return (
    <span className="jeton">
      <Paperclip size={14} aria-hidden />{d ? nomDoc(d) : 'Document'}{d && <Pastille statut={d.statut} />}
      <button type="button" aria-label="Retirer" onClick={retirer}><X size={14} /></button>
    </span>
  )
}
