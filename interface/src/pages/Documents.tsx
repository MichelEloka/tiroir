import { Download, Search, X } from 'lucide-react'
import { useDeferredValue, useState } from 'react'
import { envoyer, parametres, useLecture } from '../api'
import { Bouton, detailDoc, IconeType, Page, Pastille, titreDoc, Vide } from '../composants'
import { aller, useTiroir } from '../contexte'
import { dateCourte, euros, pluriel, SUIVIS, TYPES_PLURIEL } from '../format'
import type { Doc, Suivi, TypeDoc } from '../types'

const PAR_PAGE = 50
const VUES: [string, string, Record<string, string>][] = [
  ['tout', 'Tout', {}],
  ...(Object.entries(TYPES_PLURIEL) as [TypeDoc, string][]).map(([t, n]) => [t, n, { type: t }] as [string, string, Record<string, string>]),
  ['a_payer', 'À payer', { suivi: 'a_payer' }],
  ['devis_attente', 'Devis en attente', { suivi: 'en_attente' }],
  ['doublon', 'En double', { statut: 'doublon' }],
]
const SUITE: Partial<Record<Suivi, Suivi>> = { a_payer: 'payee', payee: 'a_payer' }

export function Documents({ depart }: { depart?: string }) {
  const { version, tenter } = useTiroir()
  const [q, setQ] = useState('')
  const [vue, setVue] = useState(VUES.some((v) => v[0] === depart) ? depart! : 'tout')
  const [tri, setTri] = useState('recent')
  const [n, setN] = useState(PAR_PAGE)
  const filtres = { q: useDeferredValue(q), tri, ...VUES.find((v) => v[0] === vue)![2] }
  const { valeur } = useLecture<{ total: number; somme: number; documents: Doc[] }>(`/api/documents${parametres({ ...filtres, limite: n })}`, version)
  const docs = valeur?.documents ?? []

  return (
    <Page
      titre="Documents"
      sous={valeur && <>{pluriel(valeur.total, 'document')}{valeur.somme !== 0 && `, ${euros(valeur.somme)} TTC de factures`}</>}
      actions={<a className="bouton simple" href={`/api/export.xlsx${parametres({ ...filtres, tri: 'date' })}`} download><Download size={17} aria-hidden />Exporter vers Excel</a>}
    >
      <div className="recherche">
        <Search size={19} aria-hidden />
        <input type="search" aria-label="Rechercher" placeholder="Un nom, un numéro, un mot du document…" value={q} onChange={(e) => { setQ(e.target.value); setN(PAR_PAGE) }} />
        {q && <Bouton genre="discret" icone={X} aria-label="Effacer la recherche" onClick={() => setQ('')} />}
        <select aria-label="Trier" value={tri} onChange={(e) => setTri(e.target.value)}>
          <option value="recent">Derniers reçus</option>
          <option value="date">Date du document</option>
          <option value="emetteur">Expéditeur</option>
          <option value="montant">Montant</option>
        </select>
      </div>
      <div className="onglets-papier" role="tablist" aria-label="Filtrer">
        {VUES.map(([c, nom]) => (
          <button key={c} type="button" role="tab" aria-selected={vue === c} onClick={() => { setVue(c); setN(PAR_PAGE) }}>{nom}</button>
        ))}
      </div>
      {valeur && !docs.length ? (
        <Vide titre={q ? `Rien pour « ${q} »` : 'Aucun document ici'}>
          <p>{q ? 'Essayez un autre mot, ou seulement le début du nom.' : 'Déposez des fichiers dans cette fenêtre pour commencer.'}</p>
        </Vide>
      ) : (
        <div className="table">
          {docs.map((d) => (
            <div key={d.id} className="table-ligne">
              <button type="button" className="table-lien" onClick={() => aller(`/document/${d.id}`)} aria-label={`Ouvrir ${titreDoc(d)}`} />
              <IconeType type={d.type} />
              <span className="ligne-doc-texte"><strong>{titreDoc(d)}</strong><small>{d.statut === 'classe' || d.statut === 'verifier' ? detailDoc(d) : d.origine}</small></span>
              <span className="table-date">{dateCourte(d.date_document)}</span>
              <span className="table-suivi">
                {d.statut === 'classe' && d.suivi ? (
                  <button
                    type="button" className={`pastille u-${d.suivi}`} disabled={!SUITE[d.suivi]}
                    title={d.suivi === 'a_payer' ? 'Marquer comme payée' : d.suivi === 'payee' ? 'Remettre à payer' : undefined}
                    onClick={() => tenter(() => envoyer(`/api/documents/${d.id}/suivi`, { suivi: SUITE[d.suivi!] }), d.suivi === 'a_payer' ? 'Facture marquée comme payée.' : 'Facture remise à payer.')}
                  >{SUIVIS[d.suivi]}</button>
                ) : d.statut !== 'classe' && <Pastille statut={d.statut} />}
              </span>
              <span className="montant">{d.total_ttc != null && euros(d.type === 'avoir' ? -Math.abs(d.total_ttc) : d.total_ttc)}</span>
            </div>
          ))}
        </div>
      )}
      {valeur && valeur.total > docs.length && <div className="rangee centre"><Bouton onClick={() => setN(Math.min(n + PAR_PAGE, 200))}>Afficher la suite</Bouton></div>}
    </Page>
  )
}
