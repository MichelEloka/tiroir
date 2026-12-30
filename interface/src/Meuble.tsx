import { BarChart3, FolderOpen, House, MessageCircle, SearchCheck, SlidersHorizontal, type LucideIcon } from 'lucide-react'
import { envoyer } from './api'
import { Interrupteur } from './composants'
import { aller, useTiroir } from './contexte'
import { taille } from './format'

const TIROIRS: [string, string, LucideIcon][] = [
  ['', 'Accueil', House],
  ['verifier', 'À vérifier', SearchCheck],
  ['documents', 'Documents', FolderOpen],
  ['tableau', 'Tableau de bord', BarChart3],
  ['assistant', 'Assistant', MessageCircle],
  ['reglages', 'Réglages', SlidersHorizontal],
]

export function Meuble({ page }: { page: string }) {
  const { etat } = useTiroir()
  const actif = page === 'document' ? 'documents' : page
  return (
    <aside className="meuble">
      <a className="marque" href="#/"><img src="/icone.svg" alt="" width={30} height={30} />Tiroir</a>
      <nav aria-label="Navigation principale">
        {TIROIRS.map(([cle, nom, Icone]) => (
          <a key={cle} href={`#/${cle}`} className="tiroir" aria-current={actif === cle ? 'page' : undefined}>
            <span className="tiroir-papiers" aria-hidden />
            <span className="tiroir-face">
              <span className="etiquette"><Icone size={16} aria-hidden />{nom}</span>
              {cle === 'verifier' && etat.compte.verifier > 0 ? (
                <span className="compteur" aria-label={`${etat.compte.verifier} à vérifier`}>{etat.compte.verifier}</span>
              ) : (
                <span className="poignee" aria-hidden />
              )}
            </span>
          </a>
        ))}
      </nav>
      <TemoinIa />
    </aside>
  )
}

const ETATS_IA = {
  deconnectee: 'Déconnectée',
  veille: 'En veille, 0 Mo utilisé',
  chargement: 'Se réveille…',
  prete: 'Prête',
  travail: 'Travaille…',
}

function TemoinIa() {
  const { etat, tenter, relire } = useTiroir()
  const { ia } = etat
  const connectee = ia.etat !== 'deconnectee'
  const basculer = async (v: boolean) => {
    if (!v) await tenter(() => envoyer('/api/ia/deconnecter'), 'IA déconnectée. Tiroir continue avec ses règles.')
    else if (ia.modele && (await tenter(() => envoyer('/api/ia/connecter', { moteur: ia.moteur, modele: ia.modele }), 'IA connectée.'))) {
      /* reconnectée au même modèle */
    } else aller('/reglages/ia')
    await relire()
  }
  return (
    <section className={`temoin ${ia.etat}`} aria-label="IA locale">
      <span className="voyant" aria-hidden />
      <a href="#/reglages/ia">
        <strong>IA locale</strong>
        <small>{ETATS_IA[ia.etat]}{ia.etat === 'prete' && ia.memoire > 0 && `, ${taille(ia.memoire)}`}</small>
        {connectee && <small className="modele" title={ia.modele}>{ia.modele.replace(/\.gguf$/, '')}</small>}
      </a>
      <Interrupteur nom="IA locale" actif={connectee} changer={basculer} />
    </section>
  )
}
