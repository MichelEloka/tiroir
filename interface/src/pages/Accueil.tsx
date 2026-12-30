import { Check, FolderInput, FolderOutput, ScanSearch, TriangleAlert } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { useLecture } from '../api'
import { Bouton, DessinTiroir, LigneDoc, OuvrirDossier, Page, useSuivi } from '../composants'
import { aller, useTiroir } from '../contexte'
import { dossiersDe, echeance, euros, FORMATS, joursAvant, passage, pluriel, STATUTS } from '../format'
import type { Doc } from '../types'

const LIMITE = 8 // le service ne renvoie pas plus d'échéances : au-delà, le total serait faux

export function Accueil() {
  const { etat, version, importer, avertir, analyser, enAnalyse } = useTiroir()
  const suivre = useSuivi()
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
  const plusieurs = etat.reglages.autres.length > 0
  const nouveaux = file ? 0 : (entree?.nouveaux ?? 0)
  const titre = verifier
    ? `${pluriel(verifier, 'document attend', 'documents attendent')} votre avis`
    : file
      ? `${pluriel(file, 'document', 'documents')} en cours de lecture`
      : nouveaux
        ? `${pluriel(nouveaux, 'nouveau document', 'nouveaux documents')} dans ${plusieurs ? 'vos dossiers' : 'le dossier'} d’entrée`
        : classe
          ? 'Tout est rangé'
          : 'Prêt à ranger vos documents'
  const { echeances } = etat

  return (
    <Page
      titre={titre}
      sous={<>Prochain passage dans {plusieurs ? 'les' : 'le'} <OuvrirDossier lieu="entree">{plusieurs ? 'dossiers' : 'dossier'} d’entrée</OuvrirDossier> : {passage(etat.prochain).toLowerCase()}.</>}
      actions={<>
        {nouveaux > 0 && <Bouton icone={ScanSearch} genre={verifier ? 'simple' : 'principal'} disabled={enAnalyse} onClick={() => void analyser('entree')}>{nouveaux > 1 ? `Analyser les ${nouveaux} nouveaux` : 'Analyser le nouveau'}</Bouton>}
        {verifier > 0 && <Bouton genre="principal" onClick={() => aller('/verifier')}>Vérifier</Bouton>}
      </>}
    >
      {etat.message && (
        <p className="bandeau"><TriangleAlert size={18} aria-hidden />{etat.message} <a href="#/reglages/dossiers">Choisir un autre dossier</a></p>
      )}
      <div className="accueil">
        <section className="depot">
          <DessinTiroir />
          <h2>Déposez vos documents ici</h2>
          <p>PDF, scans, photos, Word, Excel, textes ou e-mails enregistrés. Vos originaux ne bougent pas.</p>
          <Bouton genre="principal" onClick={() => champ.current?.click()}>Choisir des fichiers</Bouton>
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
        <section className="carte">
          <header>
            <h2>À payer</h2>
            {echeances.length > 0 && <a href="#/documents/a_payer">Tout voir</a>}
          </header>
          {echeances.length ? (
            <>
              <div className="liste">
                {echeances.slice(0, 4).map((d) => (
                  <div key={d.id} className="ligne-action">
                    <LigneDoc doc={d} droite={
                      <span className="montant">{euros(d.net_a_payer ?? d.total_ttc)}<small className={joursAvant(d.date_echeance!) < 0 ? 'retard' : ''}>{echeance(d.date_echeance!)}</small></span>
                    } />
                    <Bouton genre="discret" icone={Check} aria-label={`Marquer comme payée : ${d.emetteur ?? d.origine}`} title="Marquer comme payée" onClick={() => void suivre(d, 'payee')} />
                  </div>
                ))}
              </div>
              {echeances.length < LIMITE && <p className="total"><span>À régler d’ici {pluriel(etat.reglages.alerte_jours, 'jour')}</span><strong>{euros(echeances.reduce((s, d) => s + (d.net_a_payer ?? d.total_ttc ?? 0), 0))}</strong></p>}
            </>
          ) : (
            <p className="discret">Aucune facture à payer dans les {etat.reglages.alerte_jours} prochains jours.</p>
          )}
        </section>
        <section className="carte deux-colonnes">
          <header>
            <h2>Derniers documents rangés</h2>
            <a href="#/documents">Tout voir</a>
          </header>
          {recents?.documents.length ? (
            <div className="liste">{recents.documents.map((d) => <LigneDoc key={d.id} doc={d} nom />)}</div>
          ) : (
            <p className="discret">Vos documents rangés apparaîtront ici, avec leur nouveau nom.</p>
          )}
        </section>
        <div className="raccourcis deux-colonnes">
          <OuvrirDossier lieu="entree" bouton={FolderInput}>Ouvrir {plusieurs ? 'un' : 'le'} dossier d’entrée</OuvrirDossier>
          <OuvrirDossier lieu="sortie" bouton={FolderOutput}>Ouvrir {dossiersDe(etat.reglages, 'sortie').length > 1 ? 'un' : 'le'} dossier de sortie</OuvrirDossier>
        </div>
      </div>
    </Page>
  )
}
