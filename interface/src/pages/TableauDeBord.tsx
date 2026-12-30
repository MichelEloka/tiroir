import { useState } from 'react'
import { useLecture } from '../api'
import { Choix, LigneDoc, Page, Vide } from '../composants'
import { useTiroir } from '../contexte'
import { dateCourte, echeance, euros, joursAvant, mois, nomsType, pluriel } from '../format'
import { Barres, Carte, Colonnes } from '../graphiques'
import type { Tableau } from '../types'

type Periode = 'mois' | 'trimestre' | 'annee' | 'douze'
const PERIODES: [Periode, string][] = [['mois', 'Ce mois-ci'], ['trimestre', '90 jours'], ['annee', 'Cette année'], ['douze', '12 mois']]

const BARRES = 6
/** Les catégories les plus remplies ; les plus petites sont regroupées. */
export function parCategorie(types: Tableau['types']) {
  const l = types.map((x) => ({ nom: nomsType(x.type), montant: x.n })).sort((a, b) => b.montant - a.montant)
  if (l.length <= BARRES) return l
  const reste = l.slice(BARRES - 1)
  return [...l.slice(0, BARRES - 1), { nom: `${reste.length} autres catégories`, montant: reste.reduce((s, x) => s + x.montant, 0), gris: true }]
}

export function TableauDeBord() {
  const { version } = useTiroir()
  const [periode, setPeriode] = useState<Periode>('douze')
  const { valeur: t } = useLecture<Tableau>(`/api/tableau?periode=${periode}`, version)
  if (!t) return <Page titre="Tableau de bord">{null}</Page>
  const auto = t.documents ? Math.round((t.automatiques / t.documents) * 100) : 0
  const autres = t.autres_fournisseurs

  return (
    <Page titre="Tableau de bord" sous={`Du ${dateCourte(t.du)} au ${dateCourte(t.au)}, selon la date des documents`}
      actions={<Choix nom="Période" valeur={periode} options={PERIODES} changer={setPeriode} />}>
      {!t.documents && !t.a_payer.n ? (
        <Vide titre="Pas encore de chiffres pour cette période"><p>Ils apparaîtront dès que des documents seront rangés.</p></Vide>
      ) : (
        <div className="tableau">
          <div className="chiffres">
            <div className="chiffre vedette">
              <span>Dépenses TTC</span>
              <strong>{euros(t.depenses)}</strong>
              <small>{pluriel(t.factures, 'facture')}, avoirs déduits</small>
            </div>
            <div className="chiffre">
              <span>À payer aujourd’hui</span>
              <strong>{euros(t.a_payer.montant)}</strong>
              <small className={t.a_payer.retard_n ? 'retard' : ''}>{t.a_payer.retard_n ? `${euros(t.a_payer.retard)} en retard` : t.a_payer.n ? 'Aucun retard' : 'Rien à régler'}</small>
            </div>
            <div className="chiffre">
              <span>Documents reçus</span>
              <strong>{t.documents.toLocaleString('fr-FR')}</strong>
              <small>{t.documents - t.classes ? `${t.documents - t.classes} à vérifier` : 'Tous rangés'}</small>
            </div>
            <div className="chiffre">
              <span>Rangés sans vous</span>
              <strong>{auto} %</strong>
              <small>{pluriel(t.sans_ia, 'document lu', 'documents lus')} sans IA</small>
            </div>
          </div>
          {t.mois.length > 1 && (
            <Carte titre="Dépenses par mois" vide={t.depenses ? undefined : 'Aucune facture sur cette période.'} tableau={t.mois.map((m) => [mois(m.mois, true), euros(m.montant)])}>
              <Colonnes serie={t.mois} />
            </Carte>
          )}
          <Carte titre="Dépenses par fournisseur" vide={t.fournisseurs.length ? undefined : 'Aucune facture sur cette période.'} tableau={t.fournisseurs.map((f) => [f.nom, euros(f.montant)])}>
            <Barres lignes={[
              ...t.fournisseurs.map((f) => ({ nom: f.nom, montant: f.montant, detail: pluriel(f.n, 'facture') })),
              ...(autres.n ? [{ nom: `${pluriel(autres.n, 'autre')}`, montant: autres.montant, detail: 'regroupés', gris: true }] : []),
            ]} />
          </Carte>
          <Carte titre="Types de documents" vide={t.types.length ? undefined : 'Aucun document.'} tableau={t.types.map((x) => [nomsType(x.type), String(x.n)])}>
            <Barres ecrire={String} lignes={parCategorie(t.types)} />
          </Carte>
          <section className="carte">
            <header><h2>Factures à échéance</h2></header>
            {t.echeances.length ? (
              <div className="liste">{t.echeances.slice(0, 5).map((d) => (
                <LigneDoc key={d.id} doc={d} droite={<span className="montant">{euros(d.net_a_payer ?? d.total_ttc)}<small className={joursAvant(d.date_echeance!) < 0 ? 'retard' : ''}>{echeance(d.date_echeance!)}</small></span>} />
              ))}</div>
            ) : <p className="discret">Aucune échéance dans les 45 prochains jours.</p>}
          </section>
          <section className="carte">
            <header><h2>Devis en attente</h2></header>
            {t.devis.length ? <div className="liste">{t.devis.map((d) => <LigneDoc key={d.id} doc={d} />)}</div> : <p className="discret">Aucun devis en attente de réponse.</p>}
          </section>
        </div>
      )}
    </Page>
  )
}
