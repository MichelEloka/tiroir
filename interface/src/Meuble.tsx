import { BarChart3, ChevronRight, Download, FolderOpen, House, MessageCircle, Moon, Search, SearchCheck, SlidersHorizontal, Sun, type LucideIcon } from 'lucide-react'
import { useEffect } from 'react'
import { BoutonAnalyse } from './Analyse'
import { api, envoyer } from './api'
import { Interrupteur } from './composants'
import { aller, useTiroir } from './contexte'
import { heureCourte, pluriel, taille } from './format'
import { basculerTheme } from './theme'
import type { Etat, Lien } from './types'

export const TIROIRS: [string, string, LucideIcon][] = [
  ['', 'Accueil', House],
  ['verifier', 'À vérifier', SearchCheck],
  ['documents', 'Documents', FolderOpen],
  ['tableau', 'Tableau de bord', BarChart3],
  ['assistant', 'Assistant', MessageCircle],
  ['reglages', 'Réglages', SlidersHorizontal],
]

export function Meuble({ page, chercher }: { page: string; chercher: () => void }) {
  const { etat } = useTiroir()
  const actif = page === 'document' ? 'documents' : page
  const { verifier } = etat.compte
  const nouveaux = etat.alertes.n
  const compteurs: Record<string, { n: number; dit: string } | false> = {
    '': nouveaux > 0 && { n: nouveaux, dit: pluriel(nouveaux, 'nouveau devis ou facture', 'nouveaux devis et factures') },
    verifier: verifier > 0 && { n: verifier, dit: `${verifier} à vérifier` },
  }
  return (
    <aside className="meuble">
      <a className="marque" href="#/"><img src="/icone.svg" alt="" width={30} height={30} />Tiroir</a>
      <BoutonAnalyse />
      <button type="button" className="chercher" onClick={chercher}><Search size={17} aria-hidden />Rechercher<kbd>Ctrl K</kbd></button>
      <nav aria-label="Navigation principale">
        {TIROIRS.map(([cle, nom, Icone]) => (
          <a key={cle} href={`#/${cle}`} className="tiroir" aria-current={actif === cle ? 'page' : undefined}>
            <span className="tiroir-papiers" aria-hidden />
            <span className="tiroir-face">
              <span className="etiquette"><Icone size={16} aria-hidden />{nom}</span>
              {compteurs[cle] ? (
                <span className="compteur" aria-label={compteurs[cle].dit}>{compteurs[cle].n}</span>
              ) : (
                <span className="poignee" aria-hidden />
              )}
            </span>
          </a>
        ))}
      </nav>
      <div className="meuble-bas">
        <TemoinMaj />
        <TemoinMessagerie />
        <TemoinIa />
        <BoutonTheme />
      </div>
    </aside>
  )
}

/** Clair ou sombre. Le CSS montre le bon libellé, d'après le thème de la page. */
export function BoutonTheme() {
  const { relire, tenter } = useTiroir()
  return (
    <button type="button" className="bouton-theme" onClick={async (e) => {
      const theme = basculerTheme(e.currentTarget)
      await tenter(() => api('PUT', '/api/reglages', { theme }))
      await relire()
    }}>
      <span className="si-clair"><Moon size={18} aria-hidden />Mode sombre</span>
      <span className="si-sombre"><Sun size={18} aria-hidden />Mode clair</span>
    </button>
  )
}

/** Rappel discret d'une mise à jour repoussée ou en cours de téléchargement. */
function TemoinMaj() {
  const { maj } = useTiroir().etat
  if (!maj.version) return null
  return (
    <a className="temoin-maj" href="#/reglages/ordinateur">
      <Download size={16} aria-hidden />
      {maj.phase === 'telechargement' ? `Mise à jour, ${Math.floor((maj.fait / maj.taille) * 100)} %` : <span>Mise à jour {maj.version}<span className="en-plus"> disponible</span></span>}
    </a>
  )
}

/** Toujours visible : Tiroir est-il relié à la messagerie ? */
function TemoinMessagerie() {
  const { lien, dernier, en_cours } = useTiroir().etat.messagerie
  const dit: Record<Lien['etat'], string> = {
    connectee: en_cours ? 'Lecture…' : dernier ? `Connecté, lu ${heureCourte(dernier)}` : 'Connecté',
    fermee: 'Fermé, à rouvrir', panne: 'Ne répond plus', a_connecter: 'Non connecté', impossible: 'Non connecté', absente: 'Non connectée',
  }
  return (
    <a className={`temoin messagerie ${lien.etat}`} href="#/reglages/messagerie" title="Ouvrir les réglages de la messagerie" aria-label={`${lien.nom} : ${dit[lien.etat]}. Ouvrir ses réglages`}>
      <span className="voyant" aria-hidden />
      <span><strong>{lien.nom}</strong><small>{dit[lien.etat]}</small></span>
      <ChevronRight size={16} aria-hidden />
    </a>
  )
}

const ETATS_IA = {
  deconnectee: 'Déconnectée',
  absente: 'Aucun modèle',
  veille: 'En veille, 0 Mo utilisé',
  chargement: 'Se réveille…',
  prete: 'Prête',
  travail: 'Travaille…',
}

function TemoinIa() {
  const { etat, avertir, tenter, relire } = useTiroir()
  const { ia, telechargement: t } = etat
  const connectee = ia.etat !== 'deconnectee' && ia.etat !== 'absente'
  // cherche un modèle à l'ouverture, au cas où il vient d'être installé
  useEffect(() => {
    if (ia.etat === 'absente' && !t) void envoyer('/api/ia/connecter', {}).then(relire, () => {})
  }, []) // eslint-disable-line react-hooks/exhaustive-deps
  const basculer = async (v: boolean) => {
    if (v) {
      // garde le modèle choisi à la main ; sinon Tiroir prend celui qui convient
      const choisi = !etat.reglages.ia.auto && ia.modele ? { moteur: ia.moteur, modele: ia.modele } : {}
      await tenter(async () => {
        if ((await envoyer<Etat>('/api/ia/connecter', choisi)).ia.etat === 'absente') aller('/reglages/ia')
        else avertir('IA connectée.')
      })
    } else await tenter(() => envoyer('/api/ia/deconnecter'), 'IA déconnectée. Tiroir continue avec ses règles.')
    await relire()
  }
  return (
    <section className={`temoin ${ia.etat}`} aria-label="IA locale">
      <span className="voyant" aria-hidden />
      <a href="#/reglages/ia">
        <strong>IA locale</strong>
        <small>{ETATS_IA[ia.etat]}{ia.etat === 'prete' && ia.memoire > 0 && `, ${taille(ia.memoire)}`}</small>
        {t && <small>{t.erreur ? 'Modèle à reprendre' : `Téléchargement, ${Math.floor((t.fait / t.total) * 100)} %`}</small>}
        {connectee && <small className="modele" title={[ia.nom, ia.parametres].filter(Boolean).join(', ')}>{ia.nom}</small>}
      </a>
      <Interrupteur nom="IA locale" actif={connectee} changer={basculer} />
    </section>
  )
}
