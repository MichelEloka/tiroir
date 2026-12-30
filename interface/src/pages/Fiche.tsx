import { ArrowLeft, ArrowRight, Check, Copy, Download, ExternalLink, FolderOpen, Layers, LayoutList, RotateCcw, Sparkles, Trash2, Undo2 } from 'lucide-react'
import { useEffect, useMemo, useRef, useState, type FormEvent } from 'react'
import { api, envoyer, useLecture } from '../api'
import { Bouton, Choix, ChoixCategorie, LienDossier, Page, Pastille, titreDoc, Vide } from '../composants'
import { aller, ouvrirFichier, useTiroir } from '../contexte'
import { dateCourte, dossiersDe, lireMontant, moment, nomFichier, nomsDossiers, nomType, pluriel, SUIVIS } from '../format'
import { ChampDate } from '../Temps'
import type { Doc, DocComplet, NomChamp, Reglages, Suivi, TypeDoc } from '../types'
import { Retirer } from './Documents'

const ARGENT: NomChamp[] = ['total_ht', 'tva', 'total_ttc', 'net_a_payer']
const NOMS: Record<NomChamp, string> = {
  type: 'Catégorie', date_document: 'Date du document', emetteur: 'Expéditeur', numero: 'Numéro', objet: 'Objet', date_echeance: 'Échéance',
  total_ht: 'Total HT', tva: 'TVA', total_ttc: 'Total TTC', net_a_payer: 'Net à payer',
}
const SUIVIS_DE: Partial<Record<TypeDoc, Suivi[]>> = { facture: ['a_payer', 'payee'], devis: ['en_attente', 'accepte', 'refuse'] }
type Saisie = Record<NomChamp, string>
const PROVENANCES: Record<Doc['source'], string> = { dossier: 'dans le dossier d’entrée', depot: 'déposé dans Tiroir', assistant: 'joint à une question', 'e-mail': 'par e-mail' }

/** Un dossier choisi à la main n'est pas un dossier d'entrée : on dit lequel. */
function provenance(d: DocComplet, r: Reglages): string {
  if (d.source !== 'dossier') return PROVENANCES[d.source]
  const dossier = d.chemin.slice(0, d.chemin.search(/[\\/][^\\/]*$/))
  const entrees = dossiersDe(r, 'entree')
  const dedans = (e: string) => `${dossier}\\`.toLowerCase().startsWith(`${e}\\`.toLowerCase())
  const n = d.dossier && entrees.includes(d.dossier) ? entrees.indexOf(d.dossier) : entrees.findIndex(dedans)
  return n < 0 ? `dans ${dossier}` : entrees.length > 1 ? `dans le dossier « ${nomsDossiers(entrees)[n]} »` : PROVENANCES.dossier
}
/** « Factures › 2026 », précédé du dossier de sortie quand il y en a plusieurs. */
function lieu(nom: Apercu, r: Reglages): string {
  const sorties = dossiersDe(r, 'sortie')
  const n = sorties.indexOf(nom.racine)
  return [sorties.length > 1 && (nomsDossiers(sorties)[n] ?? nomFichier(nom.racine)), ...nom.dossier.split('\\')].filter(Boolean).join(' › ') || 'Dossier de sortie'
}
interface Apercu { nom: string; dossier: string; racine: string; regle: string | null }

const enSaisie = (d: DocComplet): Saisie =>
  Object.fromEntries((Object.keys(NOMS) as NomChamp[]).map((c) => {
    const v = d[c]
    return [c, v == null ? '' : typeof v === 'number' ? v.toFixed(2).replace('.', ',') : v]
  })) as Saisie

export function champsVisibles(type: string): NomChamp[] {
  if (type === 'facture') return ['emetteur', 'date_document', 'date_echeance', 'numero', 'objet', 'total_ht', 'tva', 'total_ttc', 'net_a_payer']
  const base: NomChamp[] = ['emetteur', 'date_document', 'numero']
  if (type === 'devis' || type === 'avoir') return [...base, 'objet', 'total_ht', 'tva', 'total_ttc']
  return [...base, 'objet']
}

// ------------------------------------------------------------------ page « À vérifier »

export function Verifier() {
  const { version } = useTiroir()
  const { valeur } = useLecture<{ total: number; documents: Doc[] }>('/api/documents?statut=verifier&tri=ancien&limite=200', version)
  const { valeur: illisibles } = useLecture<{ total: number; documents: Doc[] }>('/api/documents?statut=erreur&limite=50', version)
  const [choisi, setChoisi] = useState<number | null>(null)
  const docs = useMemo(() => [...(valeur?.documents ?? []), ...(illisibles?.documents ?? [])], [valeur, illisibles])
  const place = Math.max(0, docs.findIndex((d) => d.id === choisi))
  const doc = docs[place]
  if (!valeur) return <Page titre="À vérifier">{null}</Page>
  if (!doc)
    return (
      <Page titre="À vérifier">
        <Vide titre="Rien à vérifier">
          <p>Tiroir vous demandera votre avis ici quand une information n’est pas certaine.</p>
        </Vide>
      </Page>
    )
  const vers = (n: number) => setChoisi(docs[(place + n + docs.length) % docs.length]!.id)
  const total = valeur.total + (illisibles?.total ?? 0)
  return (
    <Page
      large
      titre="À vérifier"
      sous={total > 1 ? `Document ${place + 1} sur ${total.toLocaleString('fr-FR')}` : 'Dernier document'}
      actions={docs.length > 1 && (
        <>
          <Bouton genre="discret" icone={LayoutList} onClick={() => aller('/documents/verifier')}>Voir la liste</Bouton>
          <Bouton icone={ArrowLeft} aria-label="Document précédent" onClick={() => vers(-1)} />
          <Bouton icone={ArrowRight} aria-label="Document suivant" onClick={() => vers(1)} />
        </>
      )}
    >
      <Fiche key={doc.id} id={doc.id} apres={() => setChoisi(docs[place + 1]?.id ?? docs[0]!.id)} />
    </Page>
  )
}

export function PageDocument({ id, passage }: { id: number; passage?: number[] }) {
  const { version } = useTiroir()
  const { valeur: d, erreur } = useLecture<DocComplet>(`/api/documents/${id}`, version)
  return (
    <Page
      large
      titre={d ? titreDoc(d) : 'Document'}
      sous={d && [d.type && nomType(d.type), d.numero, d.date_document && dateCourte(d.date_document)].filter(Boolean).join(' · ')}
      actions={<Bouton icone={ArrowLeft} onClick={() => (history.length > 1 ? history.back() : aller('/documents'))}>Retour</Bouton>}
    >
      {erreur ? <Vide titre={erreur.message} /> : <Fiche id={id} passage={passage} />}
    </Page>
  )
}

// ------------------------------------------------------------------ fiche : aperçu à gauche, informations à droite

function Fiche({ id, apres, passage }: { id: number; apres?: () => void; passage?: number[] }) {
  const { etat, version, tenter } = useTiroir()
  const { valeur: d, relire } = useLecture<DocComplet>(`/api/documents/${id}`, version)
  const [saisie, setSaisie] = useState<Saisie | null>(null)
  const [vise, setVise] = useState<NomChamp | null>(null)
  const [nom, setNom] = useState<Apercu | null>(null)
  const [retrait, setRetrait] = useState(false)
  const [envoi, setEnvoi] = useState(false)
  const nouveau = !!d?.alerte
  useEffect(() => { if (nouveau) void envoyer('/api/alertes/vues', { document: id }).catch(() => {}) }, [nouveau, id])
  const depart = useMemo(() => (d ? enSaisie(d) : null), [d])
  const v = saisie ?? depart
  const change = saisie !== null && JSON.stringify(saisie) !== JSON.stringify(depart)

  const corps = useMemo(() => {
    if (!v) return null
    const visibles = new Set<NomChamp>(['type', ...champsVisibles(v.type)])
    return Object.fromEntries((Object.keys(NOMS) as NomChamp[]).map((c) => {
      const t = visibles.has(c) ? v[c].trim() : ''
      return [c, !t ? null : ARGENT.includes(c) ? lireMontant(t) : t]
    }))
  }, [v])

  useEffect(() => {
    if (!d || !corps) return
    const t = setTimeout(() => {
      api<Apercu>('POST', '/api/apercu-nom', { champs: corps, document: d.id }).then(setNom, () => setNom(null))
    }, 180)
    return () => clearTimeout(t)
  }, [corps, d])

  if (!d || !v) return <div className="fiche" />
  const enCours = ['attente', 'lecture', 'attente_ia', 'ia'].includes(d.statut)
  const changer = (c: NomChamp, t: string) => setSaisie({ ...v, [c]: t })
  const ht = lireMontant(v.total_ht), tva = lireMontant(v.tva), ttc = lireMontant(v.total_ttc)
  const ecart = ht != null && tva != null && ttc != null && Math.abs(ht + tva - ttc) > 0.02
  const doutes = new Map(d.doutes.map(([c, t]) => [c, t]))
  const suivis = SUIVIS_DE[d.type ?? 'autre']

  const ranger = async (e: FormEvent) => {
    e.preventDefault()
    setEnvoi(true)
    const ok = await tenter(() => envoyer(`/api/documents/${id}/valider`, corps), d.statut === 'classe' ? 'Modifications enregistrées.' : 'Document rangé.')
    setEnvoi(false)
    if (ok) {
      setSaisie(null)
      if (apres) apres()
      else await relire()
    }
  }

  return (
    <div className="fiche">
      <Apercu doc={d} passage={passage} vise={vise} viser={setVise} remplir={(t) => vise && changer(vise, ARGENT.includes(vise) ? (/[\d\s.,]+/.exec(t.replace(/^\D+/, ''))?.[0].trim() ?? t) : t)} />
      <div className="fiche-cote">
        <Resume doc={d} />
        <form className="fiche-champs carte" onSubmit={ranger} onBlur={(e) => !e.currentTarget.contains(e.relatedTarget) && setVise(null)}>
          <div className="fiche-etat">
            <Pastille statut={d.statut} />
            <Lecture doc={d} />
          </div>
          {d.doutes.length > 0 && (
            <ul className="doutes">{d.doutes.map(([, t], i) => <li key={i}>{t.replaceAll('\'', '’')}</li>)}</ul>
          )}
          {d.doublon_de && <p className="doutes">Ce fichier est identique à un document déjà reçu. <a href={`#/document/${d.doublon_de}`}>Voir l’autre</a></p>}

          <fieldset disabled={enCours || d.statut === 'doublon'}>
            <div className="grille-champs">
              <div className={`champ entier ${doutes.has('type') ? 'doute' : ''}`}>
                <span>{NOMS.type}</span>
                <ChoixCategorie nom="Catégorie" valeur={v.type} vide={v.type ? undefined : 'À choisir'} changer={(t) => t && changer('type', t)} />
              </div>
              {champsVisibles(v.type).map((c) => c.startsWith('date_') ? (
                <div key={c} className={`champ c-${c} ${doutes.has(c) ? 'doute' : ''} ${vise === c ? 'vise' : ''}`}>
                  <span>{NOMS[c]}</span>
                  <ChampDate nom={NOMS[c]} valeur={v[c]} viser={() => setVise(c)} changer={(x) => changer(c, x)} />
                </div>
              ) : (
                <label key={c} className={`champ c-${c} ${c === 'emetteur' || (c === 'objet' && v.type !== 'facture') ? 'entier' : ''} ${doutes.has(c) ? 'doute' : ''} ${vise === c ? 'vise' : ''}`}>
                  <span>{NOMS[c]}</span>
                  <input
                    type="text"
                    inputMode={ARGENT.includes(c) ? 'decimal' : undefined}
                    value={v[c]} placeholder="Non renseigné"
                    onFocus={() => setVise(c)} onChange={(e) => changer(c, e.target.value)}
                  />
                  {ARGENT.includes(c) && <i aria-hidden>€</i>}
                </label>
              ))}
            </div>
            {ecart && <p className="erreur-champ">HT + TVA ne donne pas le total TTC. Vérifiez les trois montants.</p>}
            {nom && (
              <div className="futur-nom">
                <span>{d.statut === 'classe' && !change ? 'Rangé sous' : 'Sera rangé sous'}</span>
                {d.statut === 'classe' && !change && d.sortie
                  ? <LienDossier ouvrir={() => envoyer(`/api/documents/${id}/montrer`)}>{lieu(nom, etat.reglages)}</LienDossier>
                  : <small>{lieu(nom, etat.reglages)}</small>}
                <strong>{d.statut === 'classe' && !change && d.sortie ? nomFichier(d.sortie) : nom.nom}</strong>
                {nom.regle && <small>Selon votre règle « {nom.regle} »</small>}
              </div>
            )}
            {(d.statut !== 'classe' || change) && (
              <div className="rangee">
                <Bouton genre="principal" type="submit" icone={Check} disabled={envoi || v.type === ''}>{d.statut === 'classe' ? 'Enregistrer' : 'Ranger ce document'}</Bouton>
                {change && <Bouton genre="discret" onClick={() => setSaisie(null)}>Annuler la saisie</Bouton>}
              </div>
            )}
          </fieldset>

          {suivis && d.statut === 'classe' && (
            <div className="suivi">
              <span>Suivi</span>
              <Choix nom="Suivi" valeur={d.suivi ?? suivis[0]!} options={suivis.map((s) => [s, SUIVIS[s]])}
                changer={(s) => tenter(() => envoyer(`/api/documents/${id}/suivi`, { suivi: s }))} />
            </div>
          )}

        </form>
        <section className="fiche-fichier carte">
          <h2>Le fichier</h2>
          <div className="rangee">
            <Bouton icone={ExternalLink} onClick={() => tenter(() => ouvrirFichier(id))}>Ouvrir</Bouton>
            <Bouton icone={FolderOpen} onClick={() => tenter(() => envoyer(`/api/documents/${id}/montrer`))}>Voir dans le dossier</Bouton>
            <a className="bouton simple" href={`/api/documents/${id}/fichier`} download><Download size={17} aria-hidden />Télécharger</a>
          </div>
          <dl className="provenance">
            {d.sortie && <div><dt>Nom donné par Tiroir</dt><dd>{nomFichier(d.sortie)}</dd></div>}
            <div><dt>Nom d’origine</dt><dd>{d.origine}</dd></div>
            {d.date_fichier && <div><dt>Fichier créé le</dt><dd>{moment(d.date_fichier)}</dd></div>}
            <div><dt>Reçu le</dt><dd>{moment(d.recu)}, {d.source === 'dossier' ? <LienDossier ouvrir={() => envoyer(`/api/documents/${id}/montrer`, { original: true })}>{provenance(d, etat.reglages)}</LienDossier> : provenance(d, etat.reglages)}</dd></div>
            {d.mail && <div><dt>E-mail</dt><dd>« {d.mail.objet || 'Sans objet'} », de {d.mail.nom || d.mail.adresse || 'un expéditeur inconnu'}{d.mail.date && `, le ${moment(d.mail.date)}`}</dd></div>}
            {d.regle_nom && <div><dt>Règle appliquée</dt><dd><a href="#/reglages/regles">{d.regle_nom}</a></dd></div>}
          </dl>
          <div className="fiche-actions">
            {d.statut === 'classe' && (
              <Bouton genre="discret" icone={Undo2} onClick={() => tenter(() => envoyer(`/api/documents/${id}/annuler`), 'Classement annulé. L’original est toujours à sa place.')}>Annuler le classement</Bouton>
            )}
            {(d.statut === 'verifier' || d.statut === 'erreur' || d.statut === 'doublon') && (
              <>
                <Bouton genre="discret" icone={RotateCcw} onClick={() => tenter(() => envoyer(`/api/documents/${id}/relancer`), 'Nouvelle lecture en cours.')}>{d.statut === 'doublon' ? 'Traiter quand même' : 'Relire'}</Bouton>
                <Bouton genre="discret" icone={Layers} onClick={async () => {
                  if (await tenter(() => envoyer(`/api/documents/${id}/ignorer`), 'Document mis de côté. L’original est toujours à sa place.')) (apres ?? (() => aller('/documents')))()
                }}>Mettre de côté</Bouton>
              </>
            )}
            {!enCours && <Bouton genre="discret" icone={Trash2} onClick={() => setRetrait(true)}>Retirer de Tiroir…</Bouton>}
          </div>
          {retrait && <Retirer combien={1} fermer={() => setRetrait(false)} valider={async () => {
            setRetrait(false)
            if (await tenter(() => envoyer('/api/documents/oublier', { documents: [id] }), 'Document retiré de Tiroir.')) (apres ?? (() => aller('/documents')))()
          }} />}
          {d.conversations.length > 0 && (
            <details className="journal">
              <summary>Conversations sur ce document</summary>
              <ul>{d.conversations.map((c) => <li key={c.id}><time>{moment(c.fin)}</time><a href={`#/assistant/${c.id}`}>{c.titre}</a></li>)}</ul>
            </details>
          )}
          {d.journal.length > 0 && (
            <details className="journal">
              <summary>Historique</summary>
              <ul>{d.journal.map((j, i) => <li key={i}><time>{new Date(j.quand).toLocaleString('fr-FR', { dateStyle: 'short', timeStyle: 'short' })}</time>{j.action}</li>)}</ul>
            </details>
          )}
        </section>
      </div>
    </div>
  )
}

/** Ce que dit le document, en deux ou trois phrases. Rien à montrer sans IA locale. */
function Resume({ doc }: { doc: DocComplet }) {
  const { etat, tenter } = useTiroir()
  const possible = etat.ia.etat !== 'deconnectee' && etat.ia.etat !== 'absente' && ['classe', 'verifier'].includes(doc.statut)
  if (!doc.resume && !possible) return null
  return (
    <section className="fiche-resume carte">
      <h2>Résumé</h2>
      {doc.resume ? <p>{doc.resume}</p> : <p className="discret">{doc.resume === '' ? 'L’IA locale n’a rien trouvé de sûr à en dire.' : 'Pas encore écrit.'}</p>}
      <div className="rangee">
        <small>{doc.resume_demande ? 'L’IA locale l’écrit…' : doc.resume ? 'Écrit par l’IA locale. À vérifier dans le document.' : ''}</small>
        {possible && !doc.resume_demande && <Bouton genre="discret" icone={doc.resume ? RotateCcw : Sparkles} onClick={() => tenter(() => envoyer(`/api/documents/${doc.id}/resumer`))}>{doc.resume == null ? 'Résumer maintenant' : 'Refaire'}</Bouton>}
      </div>
    </section>
  )
}

function Lecture({ doc }: { doc: DocComplet }) {
  const secondes = (doc.duree_ms / 1000).toLocaleString('fr-FR', { maximumFractionDigits: 1 })
  const comment =
    doc.methode === 'facturx' ? 'Facture électronique, données exactes'
      : doc.methode === 'texte' ? `Texte du PDF${doc.avec_ia ? ' et IA locale' : ''}`
        : doc.methode === 'fichier' ? `Fichier lu${doc.avec_ia ? ', avec l’IA locale' : ', sans IA'}`
          : doc.methode === 'ocr' ? `Scan lu${doc.avec_ia ? ', avec l’IA locale' : ', sans IA'}` : ''
  return <small>{comment}{comment && doc.duree_ms >= 100 && `, en ${secondes} s`}</small>
}

const AFFICHAGES: ['page' | 'texte', string][] = [['page', 'Document'], ['texte', 'Texte lu']]

/** Aperçu des pages. Le surligneur montre d'où vient chaque information ; cliquer une ligne la copie dans le champ visé. */
function Apercu({ doc, passage, vise, viser, remplir }: { doc: DocComplet; passage?: number[]; vise: NomChamp | null; viser: (c: NomChamp | null) => void; remplir: (t: string) => void }) {
  const cadre = useRef<HTMLDivElement>(null)
  const { avertir } = useTiroir()
  const [texte, setTexte] = useState(false)
  const montre = useMemo(() => new Set(passage), [passage])
  const montrer = () => cadre.current?.querySelector('.segment.passage')?.scrollIntoView({ block: 'center' })
  const marques = useMemo(() => {
    const m = new Map<number, NomChamp>()
    for (const [c, l] of Object.entries(doc.sources) as [NomChamp, number[]][]) for (const i of l) if (!m.has(i)) m.set(i, c)
    return m
  }, [doc])
  useEffect(() => {
    if (vise) cadre.current?.querySelector('.surligne.vise')?.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
  }, [vise])
  if (texte)
    return (
      <div className="apercu">
        <div className="apercu-choix">
          <Choix nom="Affichage" valeur="texte" options={AFFICHAGES} changer={(v) => setTexte(v === 'texte')} />
          <Bouton genre="discret" icone={Copy} onClick={() => navigator.clipboard.writeText(doc.texte).then(() => avertir('Texte copié.'), () => avertir('Le texte n’a pas pu être copié.', 'erreur'))}>Copier</Bouton>
        </div>
        <div className="texte-lu">{doc.texte.split('\n').map((l, i) => <p key={i}>{l.replaceAll('  |  ', '   ')}</p>)}</div>
      </div>
    )
  if (!doc.apercus) return <div className="apercu sans">{doc.statut === 'erreur' ? <p>Ce fichier ne peut pas être affiché.</p> : ['attente', 'lecture'].includes(doc.statut) ? <p>Lecture en cours…</p> : <p>Pas d’aperçu pour ce format. Le fichier a été rangé sans être ouvert.</p>}</div>
  return (
    <div className="apercu" ref={cadre}>
      {doc.texte && <div className="apercu-choix"><Choix nom="Affichage" valeur="page" options={AFFICHAGES} changer={(v) => setTexte(v === 'texte')} /></div>}
      {Array.from({ length: doc.apercus }, (_, p) => (
        <div className="feuille" key={p}>
          <img src={`/api/documents/${doc.id}/apercu/${p}`} alt={`Page ${p + 1} du document`} onLoad={montrer} />
          {doc.segments.map((s, i) => {
            if (s.p !== p) return null
            const champ = marques.get(i)
            const cible = vise && doc.sources[vise]?.includes(i)
            return (
              <button
                key={i} type="button" tabIndex={-1} title={vise ? `Utiliser « ${s.t} »` : champ ? NOMS[champ] : undefined}
                className={`segment ${champ ? 'surligne' : ''} ${cible ? 'vise' : ''} ${montre.has(i) ? 'passage' : ''}`}
                style={{ left: `${s.x * 100}%`, top: `${s.y * 100}%`, width: `${s.w * 100}%`, height: `${s.h * 100}%` }}
                onMouseDown={(e) => e.preventDefault()}
                onClick={() => (vise ? remplir(s.t) : viser(champ ?? null))}
              />
            )
          })}
        </div>
      ))}
      {doc.methode === 'fichier' && <p className="discret">Aperçu simplifié : le texte est celui du fichier, pas sa mise en page.</p>}
      {doc.pages > doc.apercus && <p className="discret">{pluriel(doc.pages - doc.apercus, 'autre page', 'autres pages')} dans le fichier.</p>}
    </div>
  )
}
