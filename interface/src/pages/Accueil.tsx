import { FolderInput, Play, TriangleAlert } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { envoyer, useLecture } from '../api'
import { Bouton, DessinTiroir, LigneDoc, Page } from '../composants'
import { aller, useTiroir } from '../contexte'
import { echeance, euros, joursAvant, passage, pluriel, STATUTS } from '../format'
import type { Doc } from '../types'

const FORMATS = '.pdf,.png,.jpg,.jpeg,.tif,.tiff,.bmp,.webp,.eml'

export function Accueil() {
  const { etat, version, importer, avertir, tenter } = useTiroir()
  const { valeur: recents } = useLecture<{ documents: Doc[] }>('/api/documents?statut=classe&limite=6', version)
  // relu quand on revient sur la fenêtre : l'utilisateur vient peut-être de remplir le dossier
  const [retour, setRetour] = useState(0)
  const { valeur: entree } = useLecture<{ nouveaux: number }>('/api/entree', version + retour)
  useEffect(() => {
    const f = () => setRetour((n) => n + 1)
    addEventListener('focus', f)
    return () => removeEventListener('focus', f)
  }, [])
  const champ = useRef<HTMLInputElement>(null)
  const { verifier, file, classe } = etat.compte
  const nouveaux = file ? 0 : (entree?.nouveaux ?? 0)
  const titre = verifier
    ? `${pluriel(verifier, 'document attend', 'documents attendent')} votre avis`
    : file
      ? `${pluriel(file, 'document', 'documents')} en cours de lecture`
      : nouveaux
        ? `${pluriel(nouveaux, 'nouveau document', 'nouveaux documents')} dans le dossier d’entrée`
        : classe
          ? 'Tout est rangé'
          : 'Prêt à ranger vos documents'

  return (
    <Page
      titre={titre}
      sous={<>Prochain passage dans le dossier d’entrée : {passage(etat.prochain).toLowerCase()}.</>}
      actions={
        <>
          <Bouton icone={Play} genre={nouveaux && !verifier ? 'principal' : undefined} onClick={() => tenter(() => envoyer('/api/analyser'), 'Le dossier d’entrée est en cours d’analyse.')}>Analyser maintenant</Bouton>
          {verifier > 0 && <Bouton genre="principal" onClick={() => aller('/verifier')}>Vérifier</Bouton>}
        </>
      }
    >
      {etat.message && (
        <p className="bandeau"><TriangleAlert size={18} aria-hidden />{etat.message} <a href="#/reglages/dossiers">Choisir un autre dossier</a></p>
      )}
      <div className="accueil">
        <section className="depot">
          <DessinTiroir />
          <h2>Déposez vos documents ici</h2>
          <p>PDF, scans, photos ou e-mails enregistrés (.eml). Vos originaux ne bougent pas.</p>
          <div className="rangee">
            <Bouton genre="principal" onClick={() => champ.current?.click()}>Choisir des fichiers</Bouton>
            <Bouton icone={FolderInput} onClick={() => tenter(() => envoyer('/api/ouvrir-dossier', { lieu: 'entree' }))}>Dossier d’entrée</Bouton>
          </div>
          <input
            ref={champ} type="file" multiple accept={FORMATS} hidden
            onChange={async (e) => {
              const n = (await importer([...(e.target.files ?? [])])).length
              e.target.value = ''
              if (n) avertir(`${pluriel(n, 'document ajouté', 'documents ajoutés')}.`)
            }}
          />
          {etat.en_cours.length > 0 && (
            <ul className="file-attente">
              {etat.en_cours.slice(0, 4).map((d) => (
                <li key={d.id} className={d.statut === 'lecture' || d.statut === 'ia' ? 'actif' : ''}>
                  <span>{d.origine}</span><small>{STATUTS[d.statut]}</small>
                </li>
              ))}
              {file > 4 && <li><span>et {pluriel(file - 4, 'autre')}</span></li>}
            </ul>
          )}
        </section>
        <section>
          <div className="titre-liste">
            <h2>À payer</h2>
            {etat.echeances.length > 0 && <a href="#/documents/a_payer">Tout voir</a>}
          </div>
          {etat.echeances.length ? (
            <div className="liste">
              {etat.echeances.slice(0, 5).map((d) => (
                <LigneDoc key={d.id} doc={d} droite={
                  <span className="montant">{euros(d.net_a_payer ?? d.total_ttc)}<small className={joursAvant(d.date_echeance!) < 0 ? 'retard' : ''}>{echeance(d.date_echeance!)}</small></span>
                } />
              ))}
            </div>
          ) : (
            <p className="discret">Aucune facture à payer dans les {etat.reglages.alerte_jours} prochains jours.</p>
          )}
        </section>
        <section className="deux-colonnes">
          <div className="titre-liste">
            <h2>Derniers documents rangés</h2>
            <a href="#/documents">Tout voir</a>
          </div>
          {recents?.documents.length ? (
            <div className="liste">{recents.documents.map((d) => <LigneDoc key={d.id} doc={d} nom />)}</div>
          ) : (
            <p className="discret">Vos documents rangés apparaîtront ici, avec leur nouveau nom.</p>
          )}
        </section>
      </div>
    </Page>
  )
}
