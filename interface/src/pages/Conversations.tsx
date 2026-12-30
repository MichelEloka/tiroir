import { ArrowLeft, Search, Trash2, X } from 'lucide-react'
import { useDeferredValue, useState } from 'react'
import { api, parametres, useLecture } from '../api'
import { Bouton, Choix, IconeSujet, Page, Vide } from '../composants'
import { aller, useTiroir } from '../contexte'
import { moment, periode, nomsType, pluriel } from '../format'
import type { Conversation } from '../types'
import { fermerConversation } from './Assistant'

const nomSujet = (s: string) => (s === 'note' ? 'Notes' : s === 'general' ? 'Général' : nomsType(s))
const sujetDe = (c: Conversation) => c.sujet ?? 'general'

/** Toutes les conversations gardées, classées par date et par sujet. */
export function Conversations() {
  const { etat, version, tenter } = useTiroir()
  const [q, setQ] = useState('')
  const [sujet, setSujet] = useState('')
  const [oubli, setOubli] = useState<number | 'tout' | null>(null)
  const cherche = useDeferredValue(q.trim())
  const { valeur, relire } = useLecture<Conversation[]>(`/api/conversations${parametres({ q: cherche })}`, version)

  const presents = [...etat.categories.map((c) => c.cle), 'note', 'general'].filter((s) => valeur?.some((c) => sujetDe(c) === s))
  const choisi = presents.includes(sujet) ? sujet : ''
  const groupes = new Map<string, Conversation[]>()
  for (const c of valeur ?? []) {
    if (choisi && sujetDe(c) !== choisi) continue
    const g = cherche ? 'De la plus proche à la moins proche' : periode(c.fin)
    groupes.set(g, [...(groupes.get(g) ?? []), c])
  }
  const oublier = async () => {
    if (await tenter(() => api('DELETE', `/api/conversations${oubli === 'tout' ? '' : `/${oubli}`}`), oubli === 'tout' ? 'Toutes les conversations sont supprimées.' : 'Conversation supprimée.')) fermerConversation(oubli === 'tout' ? undefined : oubli ?? undefined)
    setOubli(null)
    await relire()
  }

  return (
    <Page titre="Conversations" sous="L’assistant s’en sert pour mieux vous répondre. Une conversation supprimée est oubliée."
      actions={<>
        {!!valeur?.length && !cherche && (oubli === 'tout'
          ? <><Bouton genre="danger" onClick={() => void oublier()}>Tout supprimer</Bouton><Bouton genre="discret" onClick={() => setOubli(null)}>Annuler</Bouton></>
          : <Bouton genre="discret" icone={Trash2} onClick={() => setOubli('tout')}>Tout supprimer…</Bouton>)}
        <Bouton icone={ArrowLeft} onClick={() => aller('/assistant')}>Assistant</Bouton>
      </>}>
      <div className="historique">
        <div className="recherche">
          <Search size={19} aria-hidden />
          <input type="search" aria-label="Rechercher une conversation" placeholder="Un mot, un sujet, une question…" value={q} onChange={(e) => setQ(e.target.value)} />
          {q && <Bouton genre="discret" icone={X} aria-label="Effacer la recherche" onClick={() => setQ('')} />}
        </div>
        {presents.length > 1 && <Choix nom="Sujet" valeur={choisi} changer={setSujet} options={[['', 'Toutes'], ...presents.map((s): [string, string] => [s, nomSujet(s)])]} />}
        {valeur?.length === 0 && (
          <Vide titre={cherche ? 'Aucune conversation à ce sujet' : 'Aucune conversation'}>
            <p>{cherche ? 'Essayez avec d’autres mots.' : 'Vos questions et les réponses seront gardées ici, avec leur date.'}</p>
          </Vide>
        )}
        {[...groupes].map(([titre, liste]) => (
          <section key={titre}>
            <h2>{titre}</h2>
            <div className="liste">
              {liste.map((c) => (
                <div key={c.id} className="ligne-conversation">
                  <button type="button" className="ligne-doc" onClick={() => aller(`/assistant/${c.id}`)}>
                    <IconeSujet sujet={c.sujet} />
                    <span className="ligne-doc-texte">
                      <strong>{c.titre}</strong>
                      <small>{moment(c.fin)} · {nomSujet(sujetDe(c))} · {pluriel(c.questions, 'question')}</small>
                    </span>
                  </button>
                  {oubli === c.id
                    ? <><Bouton genre="danger" onClick={() => void oublier()}>Supprimer</Bouton><Bouton genre="discret" onClick={() => setOubli(null)}>Annuler</Bouton></>
                    : <Bouton genre="discret" icone={Trash2} aria-label={`Supprimer « ${c.titre} »`} title="Supprimer" onClick={() => setOubli(c.id)} />}
                </div>
              ))}
            </div>
          </section>
        ))}
      </div>
    </Page>
  )
}
