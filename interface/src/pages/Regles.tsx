import { ArrowDown, ArrowUp, PenLine, Plus, Trash2 } from 'lucide-react'
import { useEffect, useState } from 'react'
import { api, envoyer } from '../api'
import { Bouton, Choix, ChoixCategorie, Dialogue, Interrupteur } from '../composants'
import { useTiroir } from '../contexte'
import { nomsType, nomType, pluriel } from '../format'
import { ConstructeurNom } from '../NomFichier'
import { ChoixFrequence } from '../reglagesCommuns'
import type { EssaiRegle, Frequence, Regle } from '../types'

const JOURS = ['lundi', 'mardi', 'mercredi', 'jeudi', 'vendredi', 'samedi', 'dimanche']
const quand = (f: Frequence) => ({ continu: 'dès l’arrivée', heure: 'toutes les heures', jour: `chaque jour à ${f.heure}`, semaine: `chaque ${JOURS[f.jour]} à ${f.heure}`, manuel: 'à votre demande' })[f.mode]
const surFichier = (r: Regle) => !!(r.si.nom || r.si.extensions.length)

/** Une règle en une phrase. */
export function resume(r: Regle): string {
  const { si } = r
  const conditions = [
    si.extensions.length && si.extensions.join(', '), si.nom && `nom « ${si.nom} »`, si.type && `catégorie ${nomType(si.type)}`,
    si.emetteur && `expéditeur « ${si.emetteur} »`, si.texte && `texte « ${si.texte} »`,
  ].filter(Boolean)
  const actions = [r.categorie && `rangé dans ${nomsType(r.categorie)}`, r.modele && 'nom choisi par la règle', r.direct && 'jamais à vérifier', r.frequence && quand(r.frequence)].filter(Boolean)
  return `${conditions.join(' et ')} : ${actions.join(', ') || 'aucun changement'}`
}

const VIERGE: Regle = { nom: '', actif: true, si: { nom: '', extensions: [], type: '', emetteur: '', texte: '' }, categorie: '', direct: false, modele: null, frequence: null }

export function Regles() {
  const { etat, relire, tenter, avertir } = useTiroir()
  const { regles } = etat.reglages
  const [ouverte, setOuverte] = useState<Regle | null>(null)
  const [appliquer, setAppliquer] = useState<{ regle: Regle; combien: number } | null>(null)

  const enregistrer = async (l: Regle[], reussite?: string) => {
    let res: Regle[] | null = null
    await tenter(async () => {
      res = (await api<{ regles: Regle[] }>('PUT', '/api/regles', { regles: l })).regles
      await relire()
    }, reussite)
    return res as Regle[] | null
  }
  const garder = async (r: Regle, ranges: number) => {
    const place = regles.findIndex((x) => x.id === r.id)
    const res = await enregistrer(place < 0 ? [...regles, r] : regles.map((x, i) => (i === place ? r : x)), 'Règle enregistrée.')
    if (!res) return
    setOuverte(null)
    if (ranges && r.actif && (r.modele || r.categorie)) setAppliquer({ regle: res[place < 0 ? res.length - 1 : place]!, combien: ranges })
  }
  const deplacer = (i: number, vers: number) => {
    const l = [...regles]
    l.splice(vers, 0, ...l.splice(i, 1))
    void enregistrer(l)
  }

  if (ouverte) return <Editeur depart={ouverte} garder={garder} fermer={() => setOuverte(null)} />
  return (
    <div className="reglages">
      <p>Une règle choisit des fichiers d’après leur nom, leur extension ou leur contenu, puis décide de leur nom, de leur catégorie et du moment où ils sont traités. La première règle qui convient l’emporte.</p>
      {regles.length > 0 && (
        <ul className="modeles regles">
          {regles.map((r, i) => (
            <li key={r.id} className={r.actif ? '' : 'inactive'}>
              <div><strong>{r.nom}</strong><small>{resume(r)}</small></div>
              <span className="rangee">
                {regles.length > 1 && <>
                  <Bouton genre="discret" icone={ArrowUp} aria-label={`Monter « ${r.nom} »`} title="Monter" disabled={i === 0} onClick={() => deplacer(i, i - 1)} />
                  <Bouton genre="discret" icone={ArrowDown} aria-label={`Descendre « ${r.nom} »`} title="Descendre" disabled={i === regles.length - 1} onClick={() => deplacer(i, i + 1)} />
                </>}
                <Bouton genre="discret" icone={PenLine} aria-label={`Modifier « ${r.nom} »`} title="Modifier" onClick={() => setOuverte(r)} />
                <Bouton genre="discret" icone={Trash2} aria-label={`Supprimer « ${r.nom} »`} title="Supprimer" onClick={() => void enregistrer(regles.filter((x) => x !== r), 'Règle supprimée. Les documents déjà rangés gardent leur nom.')} />
                <Interrupteur nom={`Activer « ${r.nom} »`} actif={r.actif} changer={(actif) => void enregistrer(regles.map((x) => (x === r ? { ...r, actif } : x)))} />
              </span>
            </li>
          ))}
        </ul>
      )}
      <div className="rangee"><Bouton genre={regles.length ? 'simple' : 'principal'} icone={Plus} onClick={() => setOuverte(VIERGE)}>Nouvelle règle</Bouton></div>
      {appliquer && (
        <Dialogue titre="Appliquer aussi aux documents déjà rangés ?" fermer={() => setAppliquer(null)} actions={<>
          <Bouton genre="principal" onClick={async () => {
            const { regle } = appliquer
            setAppliquer(null)
            await tenter(async () => {
              const n = (await envoyer<{ documents: number }>(`/api/regles/${regle.id}/appliquer`)).documents
              avertir(`${pluriel(n, 'document suit', 'documents suivent')} la règle « ${regle.nom} ».`)
            })
          }}>Appliquer</Bouton>
          <Bouton genre="discret" onClick={() => setAppliquer(null)}>Seulement aux prochains</Bouton>
        </>}>
          <p>{pluriel(appliquer.combien, 'document déjà rangé correspond', 'documents déjà rangés correspondent')} à cette règle. {appliquer.combien > 1 ? 'Leurs copies seront renommées ou déplacées' : 'Sa copie sera renommée ou déplacée'} dans le dossier de sortie.</p>
        </Dialogue>
      )}
    </div>
  )
}

function Editeur({ depart, garder, fermer }: { depart: Regle; garder: (r: Regle, ranges: number) => Promise<void>; fermer: () => void }) {
  const { etat } = useTiroir()
  const [r, setR] = useState(depart)
  const [extensions, setExtensions] = useState(depart.si.extensions.join(', '))
  const [essai, setEssai] = useState<EssaiRegle | null>(null)
  const [erreur, setErreur] = useState('')
  const si = (x: Partial<Regle['si']>) => setR((v) => ({ ...v, si: { ...v.si, ...x } }))
  const utile = surFichier(r) || !!(r.si.type || r.si.emetteur || r.si.texte)

  useEffect(() => {
    if (!utile) {
      setEssai(null)
      setErreur('')
      return
    }
    let ici = true
    const t = setTimeout(() => {
      envoyer<EssaiRegle>('/api/regles/essai', { regle: r }).then((x) => { if (ici) { setEssai(x); setErreur('') } }, (e: Error) => { if (ici) { setEssai(null); setErreur(e.message) } })
    }, 300)
    return () => { ici = false; clearTimeout(t) }
  }, [r, utile])

  return (
    <div className="reglages">
      <section>
        <h2>{depart.id ? 'Modifier la règle' : 'Nouvelle règle'}</h2>
        <label className="champ-regle"><span>Son nom</span><input value={r.nom} maxLength={60} placeholder="Par exemple : Plans de l’atelier" onChange={(e) => setR({ ...r, nom: e.target.value })} /></label>
      </section>
      <section>
        <h2>Quels fichiers ?</h2>
        <p className="discret">Remplissez une ou plusieurs lignes : le fichier doit toutes les respecter. Dans une ligne, séparez les choix par des virgules.</p>
        <label className="champ-regle"><span>Nom du fichier</span><input value={r.si.nom} placeholder="facture, scan_*" onChange={(e) => si({ nom: e.target.value })} /></label>
        <label className="champ-regle"><span>Extension</span><input value={extensions} placeholder=".pdf, .docx, .dwg" onChange={(e) => { setExtensions(e.target.value); si({ extensions: e.target.value.split(/[\s,;]+/).filter(Boolean) }) }} /></label>
        <label className="champ-regle"><span>Catégorie reconnue</span>
          <select value={r.si.type} onChange={(e) => si({ type: e.target.value })}><option value="">Toutes</option>{etat.categories.map((c) => <option key={c.cle} value={c.cle}>{c.nom}</option>)}</select>
        </label>
        <label className="champ-regle"><span>Expéditeur</span><input value={r.si.emetteur} placeholder="EDF, Orange" onChange={(e) => si({ emetteur: e.target.value })} /></label>
        <label className="champ-regle"><span>Mots du texte</span><input value={r.si.texte} placeholder="chantier des Tilleuls" onChange={(e) => si({ texte: e.target.value })} /></label>
        <p className="discret">Avec le nom ou l’extension, la règle prend tous les formats, même ceux que Tiroir ne sait pas lire (plans, archives, vidéos). Ils sont alors renommés sans être ouverts.</p>
      </section>
      <section>
        <h2>Que faire ?</h2>
        <div className="champ-regle"><span>Ranger dans</span><ChoixCategorie nom="Ranger dans" valeur={r.categorie} vide="La catégorie trouvée par Tiroir" changer={(categorie) => setR({ ...r, categorie })} /></div>
        <div className="ligne-reglage"><span><strong>Ne jamais demander de vérifier</strong><small>Le document est rangé même s’il manque une information.</small></span>
          <Interrupteur nom="Ne jamais demander de vérifier" actif={r.direct} changer={(direct) => setR({ ...r, direct })} />
        </div>
        <Choix nom="Nom du fichier rangé" valeur={r.modele ? 'propre' : 'commun'} options={[['commun', 'Nom habituel'], ['propre', 'Nom propre à cette règle']]} changer={(v) => setR({ ...r, modele: v === 'propre' ? (depart.modele ?? etat.reglages.modele) : null })} />
        {r.modele && <ConstructeurNom modele={r.modele} type={r.categorie || r.si.type || undefined} changer={(modele) => setR({ ...r, modele })} />}
      </section>
      <section>
        <h2>Quand ?</h2>
        {surFichier(r) ? <>
          <Choix nom="Moment" valeur={r.frequence ? 'propre' : 'commun'} options={[['commun', 'Comme le dossier d’entrée'], ['propre', 'À un autre rythme']]} changer={(v) => setR({ ...r, frequence: v === 'propre' ? (depart.frequence ?? { mode: 'continu', heure: '20:00', jour: 0 }) : null })} />
          {r.frequence && <ChoixFrequence quoi="regle" valeur={r.frequence} changer={(frequence) => setR({ ...r, frequence })} />}
        </> : <p className="discret">En même temps que le dossier d’entrée. Pour un autre rythme, indiquez un nom de fichier ou une extension : Tiroir doit pouvoir reconnaître ces fichiers sans les ouvrir.</p>}
      </section>
      <div className="essai-regle" aria-live="polite">
        {erreur ? <p className="erreur-champ">{erreur}</p> : !utile ? <p className="discret">Indiquez au moins une condition.</p> : essai && <>
          <strong>{essai.attente + essai.ranges ? `Cette règle concerne ${pluriel(essai.attente, 'fichier en attente', 'fichiers en attente')} et ${pluriel(essai.ranges, 'document déjà rangé', 'documents déjà rangés')}.` : 'Aucun fichier ne correspond pour l’instant.'}</strong>
          {(r.modele || r.categorie) && essai.exemples.map((x) => <p key={x.avant + x.nom}><small>{x.avant} devient</small>{[...x.dossier.split(/[\\/]/).filter((d) => d && d !== '.'), x.nom].join(' › ')}</p>)}
        </>}
      </div>
      <div className="rangee">
        <Bouton genre="principal" disabled={!utile || !!erreur} onClick={() => void garder(r, essai?.ranges ?? 0)}>Enregistrer la règle</Bouton>
        <Bouton genre="discret" onClick={fermer}>Annuler</Bouton>
      </div>
    </div>
  )
}
