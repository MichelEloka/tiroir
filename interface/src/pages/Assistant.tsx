import { ArrowUp, Calculator, History, Paperclip, Plus, Search, Sparkles, Square, StickyNote, X } from 'lucide-react'
import { useCallback, useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react'
import { converser, lire, useLecture } from '../api'
import { useDepot } from '../App'
import { Bouton, CarteSouvenir, DessinTiroir, Page, Pastille, Source } from '../composants'
import { aller, useTiroir } from '../contexte'
import { maintenantIso, moment, periode, pluriel } from '../format'
import type { Conversation, Doc, Message } from '../types'

const IDEES = ['Combien reste-t-il à payer ?', 'Quelles factures sont en retard ?', 'Total des factures de décembre', 'Quand ai-je reçu le dernier courrier ?']
const METHODES = {
  calcul: [Calculator, 'Calculé par Tiroir, sans IA'],
  recherche: [Search, 'Trouvé par Tiroir, sans IA'],
  ia: [Sparkles, 'Rédigé par l’IA locale. Vérifiez dans le document.'],
  note: [StickyNote, 'Gardé sur cet ordinateur. Supprimez la conversation pour l’oublier.'],
  souvenir: [History, 'Retrouvé dans vos conversations, sans IA'],
} as const

/** `demande` : numéro d'une conversation, « nouvelle », ou rien pour reprendre celle du jour. */
export function Assistant({ demande }: { demande?: string }) {
  const { etat, importer, avertir } = useTiroir()
  const [messages, setMessages] = useState<Message[] | null>(null)
  const [texte, setTexte] = useState('')
  const [joints, setJoints] = useState<number[]>([])
  const [etape, setEtape] = useState('')
  const arret = useRef<AbortController | null>(null)
  const ouverte = useRef<number | null>(null)
  const fin = useRef<HTMLDivElement>(null)
  const champ = useRef<HTMLTextAreaElement>(null)
  const fichiers = useRef<HTMLInputElement>(null)

  useEffect(() => {
    if (demande && Number(demande) === ouverte.current) return
    arret.current?.abort()
    ouverte.current = null
    if (demande === 'nouvelle') return setMessages([])
    let actuel = true
    lire<Conversation & { messages: Message[] }>(`/api/conversations/${demande ?? 'du-jour'}`).then((c) => {
      if (!actuel) return
      ouverte.current = c.id
      setMessages(c.messages)
    }, (e) => {
      if (!actuel) return
      avertir((e as Error).message, 'erreur')
      aller('/assistant/nouvelle')
    })
    return () => { actuel = false }
  }, [demande, avertir])
  useEffect(() => () => arret.current?.abort(), [])
  useEffect(() => {
    fin.current?.scrollIntoView({ block: 'end' })
  }, [messages, etape])

  const joindre = useCallback(async (f: File[]) => {
    const ids = await importer(f, 'assistant')
    setJoints((j) => [...j, ...ids].slice(-5))
    champ.current?.focus()
  }, [importer])
  const survol = useDepot(joindre)

  const poser = async (question: string) => {
    if (!question.trim() || etape) return
    const id = Date.now()
    const docs = await Promise.all(joints.map((j) => lire<Doc>(`/api/documents/${j}`).catch(() => null)))
    setMessages((m) => [...(m ?? []), { id, role: 'user', quand: maintenantIso(), contenu: question, documents: docs.filter((d) => d !== null) }, { id: id + 1, role: 'assistant', quand: '', contenu: '', documents: [] }])
    setTexte('')
    setJoints([])
    setEtape('Je cherche…')
    const suite = (f: (m: Message) => Message) => setMessages((l) => l!.map((m) => (m.id === id + 1 ? f(m) : m)))
    const c = (arret.current = new AbortController())
    try {
      await converser(question, joints, ouverte.current, (e) => {
        if (e.conversation) {
          ouverte.current = e.conversation
          location.replace(`#/assistant/${e.conversation}`)
        }
        if (e.attente) setEtape('Je lis le document…')
        if (e.sources) {
          suite((m) => ({ ...m, documents: e.sources!, extraits: e.extraits, souvenirs: e.souvenirs, methode: e.methode }))
          setEtape(e.methode === 'ia' ? 'L’IA locale se réveille…' : 'Je réponds…')
        }
        if (e.texte) {
          suite((m) => ({ ...m, contenu: m.contenu + e.texte }))
          setEtape('J’écris…')
        }
      }, c.signal)
    } catch (e) {
      if (!c.signal.aborted) suite((m) => ({ ...m, contenu: m.contenu || (e as Error).message }))
    }
    setEtape('')
    champ.current?.focus()
  }
  const envoyer = (e: FormEvent) => {
    e.preventDefault()
    void poser(texte)
  }

  return (
    <Page titre="Assistant" sous={etat.ia.etat === 'deconnectee' || etat.ia.etat === 'absente' ? <>Je retrouve et j’additionne vos documents sans IA. <a href="#/reglages/ia">{etat.ia.etat === 'absente' ? 'Ajouter un modèle d’IA' : 'Connecter l’IA locale'}</a> pour les questions ouvertes.</> : 'Vos questions et vos documents restent sur cet ordinateur.'}
      actions={<>
        <Bouton genre="discret" icone={History} onClick={() => aller('/assistant/historique')}>Conversations</Bouton>
        {!!messages?.length && <Bouton icone={Plus} onClick={() => aller('/assistant/nouvelle')}>Nouvelle conversation</Bouton>}
      </>}>
      <div className="conversation">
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
          {messages?.map((m, i) => <Bulle key={m.id} m={m} etape={i === messages.length - 1 ? etape : ''} />)}
          <div ref={fin} />
        </div>
        <form className={`saisie ${survol ? 'survol' : ''}`} onSubmit={envoyer}>
          {joints.length > 0 && <div className="joints">{joints.map((j) => <Joint key={j} id={j} retirer={() => setJoints(joints.filter((x) => x !== j))} />)}</div>}
          <div className="saisie-ligne">
            <Bouton genre="discret" icone={Paperclip} aria-label="Joindre un document" title="Joindre un document" onClick={() => fichiers.current?.click()} />
            <input ref={fichiers} type="file" multiple hidden accept=".pdf,.png,.jpg,.jpeg,.tif,.tiff,.bmp,.webp,.eml" onChange={(e) => { void joindre([...(e.target.files ?? [])]); e.target.value = '' }} />
            <textarea
              ref={champ} rows={1} value={texte} aria-label="Votre question" autoFocus
              placeholder={survol ? 'Lâchez le document ici' : joints.length ? 'Que voulez-vous savoir sur ce document ?' : 'Posez une question ou déposez un document'}
              onChange={(e) => setTexte(e.target.value)}
              onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); void poser(texte) } }}
            />
            {etape ? <Bouton icone={Square} aria-label="Arrêter la réponse" onClick={() => arret.current?.abort()} />
              : <Bouton genre="principal" type="submit" icone={ArrowUp} aria-label="Envoyer" disabled={!texte.trim()} />}
          </div>
        </form>
      </div>
    </Page>
  )
}

function Bulle({ m, etape }: { m: Message; etape: string }) {
  const [Icone, note] = m.methode ? METHODES[m.methode] : [null, '']
  return (
    <article className={`message ${m.role}`}>
      {m.role === 'user' && m.documents.map((d) => <span key={d.id} className="jeton"><Paperclip size={14} aria-hidden />{d.origine}</span>)}
      {m.contenu && <div className="message-texte"><Texte t={m.contenu} /></div>}
      {m.role === 'user' && <small>{moment(m.quand)}</small>}
      {etape && <p className="etape-reponse"><i /><i /><i />{etape}</p>}
      {m.role === 'assistant' && m.documents.length > 0 && m.methode === 'ia' && <small className="consultes">Documents consultés</small>}
      {m.role === 'assistant' && m.documents.length > 0 && <div className="liste">{m.documents.map((d) => <Source key={d.id} doc={d} extrait={m.extraits?.[d.id]} />)}</div>}
      {!!m.souvenirs?.length && m.methode !== 'souvenir' && <small className="consultes">Déjà évoqué</small>}
      {!!m.souvenirs?.length && <div className="liste">{m.souvenirs.map((s) => <CarteSouvenir key={s.id} s={s} />)}</div>}
      {m.role === 'assistant' && !etape && Icone && m.contenu && <small className="note-methode"><Icone size={13} aria-hidden />{note}</small>}
    </article>
  )
}

/** Mise en forme minimale (gras, listes), sans jamais interpréter de HTML. */
function Texte({ t }: { t: string }) {
  const gras = (l: string): ReactNode[] => l.split(/\*\*(.+?)\*\*/g).map((x, i) => (i % 2 ? <strong key={i}>{x}</strong> : x))
  return <>{t.split('\n').filter((l) => l.trim()).map((l, i) => (/^\s*[-*•]\s/.test(l) ? <p key={i} className="puce">{gras(l.replace(/^\s*[-*•]\s/, ''))}</p> : <p key={i}>{gras(l.replace(/^#+\s/, ''))}</p>))}</>
}

function Joint({ id, retirer }: { id: number; retirer: () => void }) {
  const { version } = useTiroir()
  const { valeur: d } = useLecture<Doc>(`/api/documents/${id}`, version)
  return (
    <span className="jeton">
      <Paperclip size={14} aria-hidden />{d?.origine ?? 'Document'}{d && <Pastille statut={d.statut} />}
      <button type="button" aria-label="Retirer" onClick={retirer}><X size={14} /></button>
    </span>
  )
}
