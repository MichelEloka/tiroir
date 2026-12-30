import { ArrowDown, ArrowLeft, ArrowRight, ArrowUp, Download, Folder, FolderOpen, Folders, LayoutList, MessageCircle, PenLine, Plus, Rows4, Search, Trash2, X, type LucideIcon } from 'lucide-react'
import { useDeferredValue, useEffect, useRef, useState } from 'react'
import { api, envoyer, lire, parametres, useLecture } from '../api'
import { Bouton, Choix, ChoixCategorie, DemanderNom, Dialogue, iconeCategorie, IconeType, Page, Pastille, resumeDoc, Source, useSuivi, Vide } from '../composants'
import { aller, useTiroir } from '../contexte'
import { autreNomDit, dateCourte, euros, mois, moment, nomDoc, nomsType, pluriel, SUIVIS } from '../format'
import { numeros } from '../pagination'
import type { Categorie, Classement, Doc, Extrait, Reglages, Suivi, TypeDoc } from '../types'

const ETATS: [string, string, Record<string, string>][] = [
  ['', 'Tous les suivis', {}], ['a_payer', 'À payer', { suivi: 'a_payer' }], ['payee', 'Payées', { suivi: 'payee' }], ['devis_attente', 'Devis en attente', { suivi: 'en_attente' }],
  ['verifier', 'À vérifier', { statut: 'verifier' }], ['doublon', 'En double', { statut: 'doublon' }],
]
const SUITE: Partial<Record<Suivi, Suivi>> = { a_payer: 'payee', payee: 'a_payer' }
const AFFICHAGES: [Reglages['affichage'], string, LucideIcon][] = [['liste', 'Liste', LayoutList], ['serree', 'Liste serrée', Rows4], ['dossiers', 'Dossiers', Folders]]
const PAR_PAGE = { liste: 50, serree: 100, dossiers: 50 }
const MAX_CHOISIS = 1000 // autant que le service en accepte d'un coup
const ONGLETS_VUS = 12
const SANS = '-'
const majuscule = (t: string) => t.charAt(0).toUpperCase() + t.slice(1)
const nomPeriode = (p: string) => (p.length > 4 ? majuscule(mois(p, true)) : p)

/** Ce que l'on regarde. Gardé avec l'adresse de la page : « Retour » depuis un document rend la même liste, au même endroit. */
interface Regard { q: string; suivi: string; vue: TypeDoc | 'tout'; tri: string; page: number; periode: string; emetteur: string
  /** Question posée à l'assistant, dont on regarde tous les documents. Ses filtres s'ajoutent à ceux de la page. */
  selon: { question: string; filtres: Record<string, string | number | boolean> } | null
}
const DEPART: Regard = { q: '', suivi: '', vue: 'tout', tri: 'recent', page: 0, periode: '', emetteur: '', selon: null }

export function Documents({ depart }: { depart?: string }) {
  const { etat, version, relire, tenter, avertir } = useTiroir()
  const suivre = useSuivi()
  const [r, setR] = useState<Regard>(() => history.state?.liste ?? {
    ...DEPART, ...history.state?.depuis, ...depart && { suivi: ETATS.some((e) => e[0] === depart) ? depart! : '', vue: etat.categories.some((c) => c.cle === depart) ? depart! : 'tout' },
  })
  const place = useRef<number>(history.state?.y ?? 0)
  const [choisis, setChoisis] = useState<ReadonlySet<number>>(new Set())
  const [glisses, setGlisses] = useState<number[]>([])
  const [tousOnglets, setTousOnglets] = useState(false)
  const [dialogue, setDialogue] = useState<'nouvelle' | 'renommer' | 'supprimer' | 'retirer' | null>(null)
  const { q, suivi, vue, tri, page, periode, emetteur, selon } = r
  const regler = (x: Partial<Regard>) => setR((v) => ({ ...v, page: 0, ...x }))
  useEffect(() => { history.replaceState({ liste: r }, '') }, [r])

  const { affichage, noms } = etat.reglages
  const parNom = noms === 'origine' ? 'origine' : 'nom'
  const parPage = PAR_PAGE[affichage]
  const cherche = useDeferredValue(q)
  const filtres = { ...selon?.filtres, ...cherche && { q: cherche }, emetteur, ...periode && { du: `${periode}${periode.length > 4 ? '' : '-01'}-01`, au: `${periode}${periode.length > 4 ? '' : '-12'}-31` }, tri, type: vue === 'tout' ? '' : vue, ...ETATS.find((e) => e[0] === suivi)![2] }
  const enDossiers = affichage === 'dossiers' && !cherche && !emetteur && !periode && !selon
  const { valeur: classes } = useLecture<Classement>(`/api/classement${parametres(filtres)}`, version)
  const { valeur } = useLecture<{ total: number; somme: number; documents: Doc[]; extraits?: Record<number, string> }>(`/api/documents${parametres({ ...filtres, limite: parPage, debut: page * parPage })}`, version)
  const docs = valeur?.documents ?? []
  const pages = Math.ceil((valeur?.total ?? 0) / parPage)
  const vide = !!valeur && !valeur.total
  const { valeur: proches } = useLecture<{ documents: Doc[]; extraits: Record<number, Extrait> }>(vide && cherche.trim().length > 3 ? `/api/proches${parametres({ q: cherche })}` : null, version)
  useEffect(() => { // la dernière page s'est vidée, ou la liste revient après une fiche
    if (valeur && page && page >= pages) setR((v) => ({ ...v, page: Math.max(0, pages - 1) }))
    if (valeur && place.current) scrollTo(0, place.current)
    if (valeur) place.current = 0
  }, [valeur]) // eslint-disable-line react-hooks/exhaustive-deps

  const categorie = etat.categories.find((c) => c.cle === vue)
  const ouvrir = (v: string) => { regler({ vue: v }); setChoisis(new Set()) }
  const feuilleter = (n: number) => { regler({ page: n }); scrollTo(0, 0) }
  const ouvrirDoc = (d: Doc) => { history.replaceState({ liste: r, y: scrollY }, ''); aller(`/document/${d.id}`) }
  const cocher = (idents: number[], oui: boolean) => setChoisis((s) => { const n = new Set(s); for (const i of idents) oui ? n.add(i) : n.delete(i); return n })
  const toutDansLaPage = docs.length > 0 && docs.every((d) => choisis.has(d.id))
  const toutChoisir = () => tenter(async () => {
    const idents: number[] = []
    for (let debut = 0; debut < Math.min(valeur!.total, MAX_CHOISIS); debut += 200) idents.push(...(await lire<{ documents: Doc[] }>(`/api/documents${parametres({ ...filtres, limite: 200, debut })}`)).documents.map((d) => d.id))
    setChoisis(new Set(idents))
  })
  const deplacer = async (documents: number[], type: TypeDoc) => {
    setGlisses([])
    if (await tenter(async () => {
      const x = await envoyer<{ deplaces: number; a_verifier: number }>('/api/documents/deplacer', { documents, type })
      if (x.deplaces || !x.a_verifier) avertir(x.deplaces ? `${pluriel(x.deplaces, 'document déplacé', 'documents déplacés')} vers « ${nomsType(type)} ».` : 'Rien à déplacer.')
      if (x.a_verifier) avertir(`${pluriel(x.a_verifier, 'document reste', 'documents restent')} à vérifier : il manque une information.`)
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

  // trop d'onglets : les catégories les moins remplies attendent derrière « Voir les autres »
  const rang = new Map([...etat.categories].sort((a, b) => (classes?.types[b.cle] ?? 0) - (classes?.types[a.cle] ?? 0)).map((c, i) => [c.cle, i]))
  const deplies = tousOnglets || glisses.length > 0 || etat.categories.length <= ONGLETS_VUS
  const onglets = deplies ? etat.categories : etat.categories.filter((c) => c.cle === vue || rang.get(c.cle)! < ONGLETS_VUS - 2)

  const colonne = (cle: string, nom: string, montant?: boolean) => (
    <button type="button" className={montant ? 'a-droite' : ''} aria-pressed={tri === cle} title={tri === cle ? 'Revenir aux derniers reçus' : `Trier par ${nom.toLowerCase()}`} onClick={() => regler({ tri: tri === cle ? 'recent' : cle })}>
      {nom}{tri === cle && (cle !== 'date' && cle !== 'montant' ? <ArrowUp size={14} aria-hidden /> : <ArrowDown size={14} aria-hidden />)}
    </button>
  )

  return (
    <Page
      large
      titre="Documents"
      sous={valeur && <>{pluriel(valeur.total, 'document')}{valeur.somme !== 0 && `, ${euros(valeur.somme)} TTC de factures`}</>}
      actions={<>
        {!!valeur?.total && <Bouton icone={FolderOpen} title="Ouvrir sur l’ordinateur le dossier où ces documents sont rangés" onClick={() => tenter(() => envoyer(`/api/ouvrir-dossier${parametres(filtres)}`, { lieu: 'documents' }))}>Ouvrir le dossier</Bouton>}
        <a className="bouton simple" href={`/api/export.xlsx${parametres({ ...filtres, tri: 'date' })}`} download><Download size={17} aria-hidden />Exporter vers Excel</a>
      </>}
    >
      <div className="recherche">
        <Search size={19} aria-hidden />
        <input type="search" aria-label="Rechercher" placeholder="Un nom, un numéro, un mot du document…" value={q} onChange={(e) => regler({ q: e.target.value })} />
        {q && <Bouton genre="discret" icone={X} aria-label="Effacer la recherche" onClick={() => regler({ q: '' })} />}
      </div>
      <div className="intercalaires" role="tablist" aria-label="Catégories">
        <button type="button" role="tab" aria-selected={vue === 'tout'} onClick={() => ouvrir('tout')}>Tout</button>
        {onglets.map((c) => {
          const Icone = iconeCategorie(c.cle), n = classes?.types[c.cle]
          return (
            <button
              key={c.cle} type="button" role="tab" aria-selected={vue === c.cle} className={`${glisses.length && c.cle !== vue ? 'cible' : ''} ${n ? '' : 'rien'}`} onClick={() => ouvrir(c.cle)}
              onDragOver={(e) => { if (glisses.length) { e.preventDefault(); e.currentTarget.dataset.survol = '' } }}
              onDragLeave={(e) => delete e.currentTarget.dataset.survol}
              onDrop={(e) => { e.preventDefault(); delete e.currentTarget.dataset.survol; if (glisses.length) void deplacer(glisses, c.cle) }}
            ><Icone size={16} aria-hidden />{c.pluriel}{n ? <small>{n.toLocaleString('fr-FR')}</small> : null}</button>
          )
        })}
        {etat.categories.length > ONGLETS_VUS && !glisses.length && <button type="button" className="ajouter" onClick={() => setTousOnglets(!tousOnglets)}>{tousOnglets ? 'Voir moins' : `Voir ${etat.categories.length - onglets.length} autres`}</button>}
        <button type="button" className="ajouter" onClick={() => setDialogue('nouvelle')}><Plus size={15} aria-hidden />Catégorie</button>
      </div>
      {selon && (
        <p className="selon">
          <MessageCircle size={16} aria-hidden /><span>Les documents de la réponse à « {selon.question} »</span>
          <Bouton genre="discret" icone={X} onClick={() => setR(DEPART)}>Tout afficher</Bouton>
        </p>
      )}
      <div className="tiroirs">
        <select aria-label="Suivi" value={suivi} onChange={(e) => regler({ suivi: e.target.value })}>
          {ETATS.map(([c, nom]) => <option key={c} value={c}>{nom}</option>)}
        </select>
        <select aria-label="Année" value={periode} onChange={(e) => regler({ periode: e.target.value })}>
          <option value="">Toutes les dates</option>
          {periode && !classes?.annees.some((a) => a.annee === periode) && <option value={periode}>{nomPeriode(periode)}</option>}
          {classes?.annees.map((a) => <option key={a.annee} value={a.annee}>{a.annee} ({a.n})</option>)}
        </select>
        <select aria-label="Expéditeur" value={emetteur} onChange={(e) => regler({ emetteur: e.target.value })}>
          <option value="">Tous les expéditeurs</option>
          {emetteur === SANS ? <option value={SANS}>Sans expéditeur</option> : emetteur && !classes?.emetteurs.some((x) => x.nom === emetteur) && <option value={emetteur}>{emetteur} (0)</option>}
          {classes?.emetteurs.map((x) => <option key={x.nom} value={x.nom}>{x.nom} ({x.n})</option>)}
        </select>
        {(periode || emetteur || suivi) && !selon && <Bouton genre="discret" icone={X} onClick={() => regler({ periode: '', emetteur: '', suivi: '' })}>Tout afficher</Bouton>}
        <div className="vue-liste">
        <Choix nom="Nom des fichiers" valeur={noms} options={[['tiroir', 'Nouveaux noms'], ['origine', 'Noms d’origine']]} changer={async (n) => {
          if (tri === parNom) regler({ tri: n === 'origine' ? 'origine' : 'nom' })
          await tenter(() => api('PUT', '/api/reglages', { noms: n }))
          await relire()
        }} />
        <span className="affichages" role="radiogroup" aria-label="Affichage">
          {AFFICHAGES.map(([c, nom, Icone]) => (
            <button key={c} type="button" role="radio" aria-checked={affichage === c} aria-label={nom} title={nom} onClick={async () => {
              regler({})
              await tenter(() => api('PUT', '/api/reglages', { affichage: c }))
              await relire()
            }}><Icone size={18} aria-hidden /></button>
          ))}
        </span>
        </div>
      </div>
      {categorie && categorie.origine !== 'base' && (
        <div className="gerer">
          <small>{categorie.origine === 'tiroir' ? `Catégorie créée par Tiroir le ${dateCourte(categorie.creee)}` : 'Votre catégorie'}</small>
          <Bouton genre="discret" icone={PenLine} onClick={() => setDialogue('renommer')}>Renommer</Bouton>
          <Bouton genre="discret" icone={Trash2} onClick={() => setDialogue('supprimer')}>Supprimer la catégorie…</Bouton>
        </div>
      )}
      {affichage === 'dossiers' && !cherche && (emetteur || periode) && (
        <div className="fil-dossier"><Bouton genre="discret" icone={ArrowLeft} onClick={() => regler({ emetteur: '', periode: '' })}>Tous les dossiers</Bouton><h2>{[emetteur === SANS ? 'Sans expéditeur' : emetteur, periode && nomPeriode(periode)].filter(Boolean).join(', ')}</h2></div>
      )}
      {vide && cherche && proches && proches.documents.length > 0 ? (
        <section className="proches">
          <p>Aucun document ne contient exactement « {cherche} » ici. Ces passages s’en rapprochent, parmi tous vos documents :</p>
          <div className="liste carte">{proches.documents.map((d) => <Source key={d.id} doc={d} extrait={proches.extraits[d.id]} />)}</div>
        </section>
      ) : vide ? (
        <Vide titre={q ? `Rien pour « ${q} »` : 'Aucun document ici'}>
          <p>{q ? 'Essayez un autre mot, ou seulement le début du nom.' : categorie ? 'Tiroir y rangera les prochains. Vous pouvez aussi y glisser des documents depuis un autre onglet.' : 'Déposez des fichiers dans cette fenêtre pour commencer.'}</p>
        </Vide>
      ) : enDossiers ? classes && <Dossiers classes={classes} ouvrir={regler} /> : valeur && (
        <div className={`table ${affichage === 'serree' ? 'serree' : ''}`}>
          <div className="table-tete">
            <label className="cocher"><input type="checkbox" checked={toutDansLaPage} ref={(e) => { if (e) e.indeterminate = !toutDansLaPage && docs.some((d) => choisis.has(d.id)) }} onChange={() => cocher(docs.map((d) => d.id), !toutDansLaPage)} aria-label="Tout choisir dans cette page" /></label>
            <span className="table-noms">{colonne(parNom, 'Nom du fichier')}{colonne('emetteur', 'Expéditeur')}</span>
            <span className="table-date">{colonne('date', 'Date')}</span>
            <span className="table-suivi">Suivi</span>
            {colonne('montant', 'Montant', true)}
          </div>
          {docs.map((d) => (
            <div
              key={d.id} className={`table-ligne ${choisis.has(d.id) ? 'choisie' : ''}`} title={[nomDoc(d), autreNomDit(d), `reçu le ${moment(d.recu)}`].filter(Boolean).join(', ')} draggable
              onDragStart={(e) => { e.dataTransfer.effectAllowed = 'move'; e.dataTransfer.setData('text/plain', nomDoc(d)); setGlisses(choisis.has(d.id) ? [...choisis] : [d.id]) }}
              onDragEnd={() => setGlisses([])}
            >
              <button type="button" className="table-lien" onClick={() => ouvrirDoc(d)} aria-label={`Ouvrir ${nomDoc(d)}`} />
              <label className="cocher"><input type="checkbox" checked={choisis.has(d.id)} onChange={() => cocher([d.id], !choisis.has(d.id))} aria-label={`Choisir ${nomDoc(d)}`} /></label>
              <IconeType type={d.type} taille={affichage === 'serree' ? 15 : 18} />
              <span className="ligne-doc-texte"><strong>{nomDoc(d)}</strong><small>{d.statut === 'classe' || d.statut === 'verifier' ? resumeDoc(d) : `Reçu le ${moment(d.recu)}`}</small>{valeur.extraits?.[d.id] && <Trouve t={valeur.extraits[d.id]!} />}</span>
              <span className="table-date">{dateCourte(d.date_document)}</span>
              <span className="table-suivi">
                {d.statut === 'classe' && d.suivi ? (
                  <button
                    type="button" className={`pastille u-${d.suivi}`} disabled={!SUITE[d.suivi]}
                    title={d.suivi === 'a_payer' ? 'Marquer comme payée' : d.suivi === 'payee' ? 'Remettre à payer' : undefined}
                    onClick={() => void suivre(d, SUITE[d.suivi!]!)}
                  >{SUIVIS[d.suivi]}</button>
                ) : d.statut !== 'classe' && <Pastille statut={d.statut} />}
              </span>
              <span className="montant">{d.total_ttc != null && euros(d.type === 'avoir' ? -Math.abs(d.total_ttc) : d.total_ttc)}</span>
            </div>
          ))}
        </div>
      )}
      {valeur && !enDossiers && pages > 1 && (
        <nav className="pages" aria-label="Pages">
          <small>{(page * parPage + 1).toLocaleString('fr-FR')} à {(page * parPage + docs.length).toLocaleString('fr-FR')} sur {valeur.total.toLocaleString('fr-FR')}</small>
          <Bouton genre="discret" icone={ArrowLeft} disabled={!page} aria-label="Page précédente" title="Page précédente" onClick={() => feuilleter(page - 1)} />
          {numeros(page, pages).map((n, i) => (n === null ? <span key={`s${i}`}>…</span> : <button key={n} type="button" aria-current={n === page ? 'page' : undefined} aria-label={`Page ${n + 1}`} onClick={() => feuilleter(n)}>{n + 1}</button>))}
          <Bouton genre="discret" icone={ArrowRight} disabled={page >= pages - 1} aria-label="Page suivante" title="Page suivante" onClick={() => feuilleter(page + 1)} />
        </nav>
      )}
      {choisis.size > 0 && (
        <div className="selection" role="region" aria-label="Documents choisis">
          <strong>{pluriel(choisis.size, 'document choisi', 'documents choisis')}</strong>
          {valeur && toutDansLaPage && valeur.total > choisis.size && choisis.size < MAX_CHOISIS && <button type="button" className="lien" onClick={() => void toutChoisir()}>{valeur.total > MAX_CHOISIS ? 'Choisir les 1 000 premiers' : `Choisir les ${valeur.total.toLocaleString('fr-FR')} de la liste`}</button>}
          <span className="pousse" />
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

const DOSSIERS_VUS = 60
/** Beaucoup de documents : on part d'une vue d'ensemble, un dossier par expéditeur ou par mois. */
function Dossiers({ classes, ouvrir }: { classes: Classement; ouvrir: (x: Partial<Regard>) => void }) {
  const [par, setPar] = useState<'emetteur' | 'mois'>('emetteur')
  const [tous, setTous] = useState(false)
  const groupes: [string, { cle: string; nom: string; n: number; detail?: string }[]][] = par === 'emetteur'
    ? [['', [
      ...classes.emetteurs.map((x) => ({ cle: x.nom, nom: x.nom, n: x.n, detail: x.dernier ? `Dernier : ${dateCourte(x.dernier)}` : undefined })),
      ...(classes.sans_emetteur ? [{ cle: SANS, nom: 'Sans expéditeur', n: classes.sans_emetteur }] : []),
    ]]]
    : classes.annees.map((a) => [a.annee, classes.mois.filter((m) => m.mois.startsWith(a.annee)).map((m) => ({ cle: m.mois, nom: majuscule(mois(m.mois, true).split(' ')[0]!), n: m.n }))])
  const total = groupes.reduce((s, [, l]) => s + l.length, 0)
  let reste = tous ? total : DOSSIERS_VUS
  return (
    <div className="vue-dossiers">
      <Choix nom="Un dossier par" valeur={par} options={[['emetteur', 'Par expéditeur'], ['mois', 'Par mois']]} changer={(v) => { setPar(v); setTous(false) }} />
      {groupes.map(([titre, l]) => {
        const vus = l.slice(0, reste)
        reste -= vus.length
        return vus.length > 0 && (
          <section key={titre}>
            {titre && <h2>{titre}</h2>}
            <div className="dossiers">
              {vus.map((d) => (
                <button key={d.cle} type="button" className="dossier" onClick={() => ouvrir(par === 'emetteur' ? { emetteur: d.cle } : { periode: d.cle })}>
                  <Folder size={20} aria-hidden /><span className="ligne-doc-texte"><strong>{d.nom}</strong>{d.detail && <small>{d.detail}</small>}</span><b>{d.n.toLocaleString('fr-FR')}</b>
                </button>
              ))}
            </div>
          </section>
        )
      })}
      {!tous && total > DOSSIERS_VUS && <div className="rangee centre"><Bouton onClick={() => setTous(true)}>Afficher les {(total - DOSSIERS_VUS).toLocaleString('fr-FR')} autres dossiers</Bouton></div>}
    </div>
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
