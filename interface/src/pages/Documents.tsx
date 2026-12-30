import { Download, PenLine, Plus, Search, Trash2, X } from 'lucide-react'
import { useDeferredValue, useState } from 'react'
import { api, envoyer, parametres, useLecture } from '../api'
import { Bouton, ChoixCategorie, DemanderNom, detailDoc, Dialogue, IconeType, Page, Pastille, Source, titreDoc, Vide } from '../composants'
import { aller, useTiroir } from '../contexte'
import { dateCourte, euros, moment, nomsType, pluriel, SUIVIS } from '../format'
import type { Categorie, Classement, Doc, Extrait, Suivi, TypeDoc } from '../types'

const PAR_PAGE = 50
const ETATS: [string, string, Record<string, string>][] = [
  ['', 'Tous les suivis', {}], ['a_payer', 'À payer', { suivi: 'a_payer' }], ['payee', 'Payées', { suivi: 'payee' }], ['devis_attente', 'Devis en attente', { suivi: 'en_attente' }], ['doublon', 'En double', { statut: 'doublon' }],
]
const SUITE: Partial<Record<Suivi, Suivi>> = { a_payer: 'payee', payee: 'a_payer' }

export function Documents({ depart }: { depart?: string }) {
  const { etat, version, relire, tenter, avertir } = useTiroir()
  const [q, setQ] = useState('')
  const [suivi, setSuivi] = useState(ETATS.some((e) => e[0] === depart) ? depart! : '')
  const [vue, setVue] = useState<TypeDoc | 'tout'>(etat.categories.some((c) => c.cle === depart) ? depart! : 'tout')
  const [choisis, setChoisis] = useState<ReadonlySet<number>>(new Set())
  const [glisses, setGlisses] = useState<number[]>([])
  const [dialogue, setDialogue] = useState<'nouvelle' | 'renommer' | 'supprimer' | 'retirer' | null>(null)
  const [tri, setTri] = useState('recent')
  const [n, setN] = useState(PAR_PAGE)
  const [annee, setAnnee] = useState('')
  const [emetteur, setEmetteur] = useState('')
  const cherche = useDeferredValue(q)
  const communs = { q: cherche, emetteur, du: annee && `${annee}-01-01`, au: annee && `${annee}-12-31` }
  const filtres = { ...communs, tri, type: vue === 'tout' ? '' : vue, ...ETATS.find((e) => e[0] === suivi)![2] }
  const { valeur: classes } = useLecture<Classement>(`/api/classement${parametres(filtres)}`, version)
  const { valeur } = useLecture<{ total: number; somme: number; documents: Doc[]; extraits?: Record<number, string> }>(`/api/documents${parametres({ ...filtres, limite: n })}`, version)
  const docs = valeur?.documents ?? []
  const vide = !!valeur && !docs.length
  const { valeur: proches } = useLecture<{ documents: Doc[]; extraits: Record<number, Extrait> }>(vide && cherche.trim().length > 3 ? `/api/proches${parametres({ q: cherche })}` : null, version)

  const categorie = etat.categories.find((c) => c.cle === vue)
  const ouvrir = (v: string) => { setVue(v); setN(PAR_PAGE); setChoisis(new Set()) }
  const cocher = (id: number) => setChoisis((s) => new Set(s.has(id) ? [...s].filter((x) => x !== id) : [...s, id]))
  const deplacer = async (documents: number[], type: TypeDoc) => {
    setGlisses([])
    if (await tenter(async () => {
      const r = await envoyer<{ deplaces: number; a_verifier: number }>('/api/documents/deplacer', { documents, type })
      if (r.deplaces || !r.a_verifier) avertir(r.deplaces ? `${pluriel(r.deplaces, 'document déplacé', 'documents déplacés')} vers « ${nomsType(type)} ».` : 'Rien à déplacer.')
      if (r.a_verifier) avertir(`${pluriel(r.a_verifier, 'document reste', 'documents restent')} à vérifier : il manque une information.`)
    })) setChoisis(new Set())
  }
  const creer = (nom: string) => tenter(async () => {
    const { cle } = await envoyer<{ cle: string }>('/api/categories', { nom })
    await relire()
    setDialogue(null)
    ouvrir(cle)
  }, `Catégorie « ${nom} » créée.`)
  const renommer = (nom: string) => tenter(async () => {
    await envoyer(`/api/categories/${vue}`, { nom })
    await relire()
    setDialogue(null)
  }, 'Catégorie renommée. Les fichiers rangés suivent.')
  const retirer = async () => {
    setDialogue(null)
    if (await tenter(() => envoyer('/api/documents/oublier', { documents: [...choisis] }), `${pluriel(choisis.size, 'document retiré', 'documents retirés')} de Tiroir.`)) setChoisis(new Set())
  }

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
        <button type="button" role="tab" aria-selected={vue === 'tout'} onClick={() => ouvrir('tout')}>Tout</button>
        {etat.categories.map((c) => (
          <button
            key={c.cle} type="button" role="tab" aria-selected={vue === c.cle} className={glisses.length && c.cle !== vue ? 'cible' : ''} onClick={() => ouvrir(c.cle)}
            onDragOver={(e) => { if (glisses.length) { e.preventDefault(); e.currentTarget.dataset.survol = '' } }}
            onDragLeave={(e) => delete e.currentTarget.dataset.survol}
            onDrop={(e) => { e.preventDefault(); delete e.currentTarget.dataset.survol; if (glisses.length) void deplacer(glisses, c.cle) }}
          >{c.pluriel}{classes?.types[c.cle] ? <small>{classes.types[c.cle]}</small> : null}</button>
        ))}
        <button type="button" className="ajouter" onClick={() => setDialogue('nouvelle')}><Plus size={15} aria-hidden />Catégorie</button>
      </div>
      {classes && (
        <div className="tiroirs">
          <select aria-label="Suivi" value={suivi} onChange={(e) => { setSuivi(e.target.value); setN(PAR_PAGE) }}>
            {ETATS.map(([c, nom]) => <option key={c} value={c}>{nom}</option>)}
          </select>
          <select aria-label="Année" value={annee} onChange={(e) => { setAnnee(e.target.value); setN(PAR_PAGE) }}>
            <option value="">Toutes les années</option>
            {annee && !classes.annees.some((a) => a.annee === annee) && <option value={annee}>{annee} (0)</option>}
            {classes.annees.map((a) => <option key={a.annee} value={a.annee}>{a.annee} ({a.n})</option>)}
          </select>
          <select aria-label="Expéditeur" value={emetteur} onChange={(e) => { setEmetteur(e.target.value); setN(PAR_PAGE) }}>
            <option value="">Tous les expéditeurs</option>
            {emetteur && !classes.emetteurs.some((x) => x.nom === emetteur) && <option value={emetteur}>{emetteur} (0)</option>}
            {classes.emetteurs.map((x) => <option key={x.nom} value={x.nom}>{x.nom} ({x.n})</option>)}
          </select>
          {(annee || emetteur || suivi) && <Bouton genre="discret" icone={X} onClick={() => { setAnnee(''); setEmetteur(''); setSuivi('') }}>Tout afficher</Bouton>}
          {categorie && categorie.origine !== 'base' && (
            <span className="gerer">
              {categorie.origine === 'tiroir' && <small>Créée par Tiroir le {dateCourte(categorie.creee)}</small>}
              <Bouton genre="discret" icone={PenLine} onClick={() => setDialogue('renommer')}>Renommer</Bouton>
              <Bouton genre="discret" icone={Trash2} onClick={() => setDialogue('supprimer')}>Supprimer la catégorie…</Bouton>
            </span>
          )}
        </div>
      )}
      {vide && cherche && proches && proches.documents.length > 0 ? (
        <section className="proches">
          <p>Aucun document ne contient exactement « {cherche} » ici. Ces passages s’en rapprochent, parmi tous vos documents :</p>
          <div className="liste">{proches.documents.map((d) => <Source key={d.id} doc={d} extrait={proches.extraits[d.id]} />)}</div>
        </section>
      ) : vide ? (
        <Vide titre={q ? `Rien pour « ${q} »` : 'Aucun document ici'}>
          <p>{q ? 'Essayez un autre mot, ou seulement le début du nom.' : categorie ? 'Tiroir y rangera les prochains. Vous pouvez aussi y glisser des documents depuis un autre onglet.' : 'Déposez des fichiers dans cette fenêtre pour commencer.'}</p>
        </Vide>
      ) : (
        <div className="table">
          {docs.map((d) => (
            <div
              key={d.id} className={`table-ligne ${choisis.has(d.id) ? 'choisie' : ''}`} title={`${d.origine}, reçu le ${moment(d.recu)}`} draggable
              onDragStart={(e) => { e.dataTransfer.effectAllowed = 'move'; e.dataTransfer.setData('text/plain', titreDoc(d)); setGlisses(choisis.has(d.id) ? [...choisis] : [d.id]) }}
              onDragEnd={() => setGlisses([])}
            >
              <button type="button" className="table-lien" onClick={() => aller(`/document/${d.id}`)} aria-label={`Ouvrir ${titreDoc(d)}`} />
              <label className="cocher"><input type="checkbox" checked={choisis.has(d.id)} onChange={() => cocher(d.id)} aria-label={`Choisir ${titreDoc(d)}`} /></label>
              <IconeType type={d.type} />
              <span className="ligne-doc-texte"><strong>{titreDoc(d)}</strong><small>{d.statut === 'classe' || d.statut === 'verifier' ? detailDoc(d) : d.origine}</small>{valeur?.extraits?.[d.id] && <Trouve t={valeur.extraits[d.id]!} />}</span>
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
      {choisis.size > 0 && (
        <div className="selection" role="region" aria-label="Documents choisis">
          <strong>{pluriel(choisis.size, 'document choisi', 'documents choisis')}</strong>
          <ChoixCategorie nom="Déplacer vers" valeur="" vide="Déplacer vers…" changer={(t) => t && void deplacer([...choisis], t)} />
          <Bouton genre="discret" icone={Trash2} onClick={() => setDialogue('retirer')}>Retirer de Tiroir…</Bouton>
          <Bouton genre="discret" icone={X} aria-label="Ne plus rien choisir" onClick={() => setChoisis(new Set())} />
        </div>
      )}
      {dialogue === 'nouvelle' && <DemanderNom titre="Nouvelle catégorie" bouton="Créer" valider={creer} fermer={() => setDialogue(null)} />}
      {dialogue === 'renommer' && categorie && <DemanderNom titre={`Renommer « ${categorie.nom} »`} valeur={categorie.nom} bouton="Renommer" valider={renommer} fermer={() => setDialogue(null)} />}
      {dialogue === 'supprimer' && categorie && <SupprimerCategorie categorie={categorie} fermer={() => setDialogue(null)} apres={ouvrir} />}
      {dialogue === 'retirer' && <Retirer combien={choisis.size} valider={retirer} fermer={() => setDialogue(null)} />}
    </Page>
  )
}

/** Les documents d'une catégorie supprimée ne se perdent pas : ils vont dans une autre. */
function SupprimerCategorie({ categorie, fermer, apres }: { categorie: Categorie; fermer: () => void; apres: (vers: string) => void }) {
  const { etat, relire, tenter } = useTiroir()
  const [vers, setVers] = useState('autre')
  const supprimer = () => tenter(async () => {
    apres(vers)
    await api('DELETE', `/api/categories/${categorie.cle}${parametres({ vers })}`)
    await relire()
    fermer()
  }, `Catégorie « ${categorie.nom} » supprimée.`)
  return (
    <Dialogue titre={`Supprimer « ${categorie.nom} » ?`} fermer={fermer}
      actions={<><Bouton genre="danger" onClick={() => void supprimer()}>Supprimer la catégorie</Bouton><Bouton genre="discret" onClick={fermer}>Annuler</Bouton></>}>
      <p>Aucun document n’est supprimé. Ils seront déplacés, et Tiroir ne recréera pas cette catégorie.</p>
      <label className="vers">Déplacer ses documents vers{' '}
        <select value={vers} onChange={(e) => setVers(e.target.value)}>{etat.categories.filter((c) => c.cle !== categorie.cle).map((c) => <option key={c.cle} value={c.cle}>{c.pluriel}</option>)}</select>
      </label>
    </Dialogue>
  )
}

export function Retirer({ combien, valider, fermer }: { combien: number; valider: () => Promise<void>; fermer: () => void }) {
  return (
    <Dialogue titre={combien > 1 ? `Retirer ${combien} documents de Tiroir ?` : 'Retirer ce document de Tiroir ?'} fermer={fermer}
      actions={<><Bouton genre="danger" onClick={() => void valider()}>Retirer</Bouton><Bouton genre="discret" onClick={fermer}>Annuler</Bouton></>}>
      <p>La copie rangée, le texte lu et ce que l’assistant en sait seront effacés. Votre fichier d’origine reste à sa place.</p>
    </Dialogue>
  )
}

/** Bout de texte où se trouve le mot cherché. */
function Trouve({ t }: { t: string }) {
  return <small className="trouve">{t.replaceAll('  |  ', ' · ').replaceAll('\n', ' ').split(/[\u0002\u0003]/).map((x, i) => (i % 2 ? <mark key={i}>{x}</mark> : x))}</small>
}
