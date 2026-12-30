import { BellOff, Check, Eye, FolderInput, FolderOutput, ScanSearch, TriangleAlert } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { api, envoyer, useLecture } from '../api'
import { Bouton, DessinTiroir, LienDossier, LigneDoc, OuvrirDossier, Page, Pastille, useSuivi } from '../composants'
import { aller, useTiroir } from '../contexte'
import { dossiersDe, echeance, euros, FORMATS, joursAvant, nomFichier, passage, pluriel, principale, STATUTS } from '../format'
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
      <QuestionVeille />
      <div className="accueil">
        <Nouveaux />
        <section className="depot">
          <DessinTiroir />
          <h2>Déposez vos documents ici</h2>
          <p>PDF, scans, photos, Word, Excel, textes ou e-mails enregistrés. Vos originaux ne bougent pas, les copies vont dans <LienDossier ouvrir={() => envoyer('/api/ouvrir-dossier', { lieu: 'sortie' })}>{nomFichier(principale(etat.reglages))}</LienDossier></p>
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

/** Devis et factures arrivés depuis la dernière fois. Ils restent là jusqu'à ce qu'on les ait vus. */
function Nouveaux() {
  const { etat, relire, tenter } = useTiroir()
  const { n, nouveaux, windows } = etat.alertes
  if (!n) return null
  const reste = n - nouveaux.length
  return (
    <section className="carte deux-colonnes nouveaux">
      <header>
        <h2>{n > 1 ? 'Nouveaux devis et factures' : nouveaux[0]!.type === 'devis' ? 'Nouveau devis' : 'Nouvelle facture'}<span className="compteur" aria-hidden>{n}</span></h2>
        <Bouton genre="discret" icone={Eye} onClick={async () => { await tenter(() => envoyer('/api/alertes/vues')); await relire() }}>J’ai vu</Bouton>
      </header>
      <div className="liste">
        {nouveaux.map((d) => (
          <LigneDoc key={d.id} doc={d} droite={
            <span className="montant">{d.statut === 'verifier' ? <Pastille statut="verifier" /> : euros(d.net_a_payer ?? d.total_ttc)}
              {d.suivi === 'a_payer' && d.date_echeance && <small className={joursAvant(d.date_echeance) < 0 ? 'retard' : ''}>À payer : {echeance(d.date_echeance).toLowerCase()}</small>}</span>
          } />
        ))}
      </div>
      {reste > 0 && <p className="discret">et {pluriel(reste, 'autre')}. <a href="#/documents">Voir tous les documents</a></p>}
      {!windows && <p className="discret sans-notification"><BellOff size={16} aria-hidden />Windows ne montre pas les alertes de Tiroir : ses notifications sont coupées. <a href="#/reglages/alertes">Les remettre</a></p>}
    </section>
  )
}

/** Posée une seule fois, à ceux qui avaient Tiroir avant qu'il sache veiller. Revient si Windows ne le démarre plus. */
function QuestionVeille() {
  const { etat, relire, tenter } = useTiroir()
  const { choix, demarre } = etat.veille
  if (choix === 'non' || (choix === 'oui' && demarre)) return null
  const repondre = async (veille: 'oui' | 'non') => {
    await tenter(() => api('PUT', '/api/reglages', { veille }), veille === 'oui' ? 'Tiroir veille : son icône est près de l’heure.' : 'Tiroir ne travaillera que lorsque sa fenêtre est ouverte.')
    await relire()
  }
  return (
    <section className="question-veille">
      <Eye size={24} aria-hidden />
      <div>
        <h2>{choix ? 'Tiroir ne démarre plus avec Windows' : 'Tiroir peut veiller en arrière-plan'}</h2>
        <p>Il démarre avec Windows, sans fenêtre, surveille vos dossiers et votre messagerie, et vous prévient. Son icône reste près de l’heure.</p>
      </div>
      <div className="rangee">
        <Bouton genre="principal" onClick={() => repondre('oui')}>{choix ? 'Le démarrer avec Windows' : 'Oui, veiller'}</Bouton>
        <Bouton genre="discret" onClick={() => repondre('non')}>Non</Bouton>
      </div>
    </section>
  )
}
