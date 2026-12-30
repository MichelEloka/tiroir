import { ChevronDown, Files, FolderInput, FolderOpen, FolderSearch, Layers, Mail, ScanSearch, type LucideIcon } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { envoyer, useLecture } from './api'
import { Bouton, Dialogue } from './composants'
import { aller, useTiroir, type Contexte } from './contexte'
import { bilan, dossiersDe, FORMATS, nomsDossiers, pluriel } from './format'
import type { Etat } from './types'

export type Source = 'tout' | 'entree' | 'messagerie' | 'dossier'
type Reponse = { documents: number; messagerie: boolean; a_confirmer?: boolean }

/** Analyse demandée à la main : elle est suivie jusqu'au bout, puis résumée. */
export function useAnalyse(etat: Etat, relire: () => Promise<void>, avertir: Contexte['avertir'], tenter: Contexte['tenter']) {
  const [suivi, setSuivi] = useState<{ documents: number; messagerie: boolean; classe: number; verifier: number } | null>(null)
  const [demande, setDemande] = useState(false)
  const [aConfirmer, setAConfirmer] = useState<{ chemin: string; combien: number } | null>(null)
  const { compte, messagerie } = etat

  /** `chemin` : l'autre dossier à prendre, ou le seul des dossiers d'entrée à regarder. */
  const analyser = useCallback(async (source: Source = 'tout', chemin?: string, confirme?: boolean) => {
    const { classe, verifier } = compte
    await tenter(async () => {
      if (source === 'dossier' && !chemin) {
        chemin = (await envoyer<{ chemin: string | null }>('/api/parcourir', { titre: 'Dossier à analyser' })).chemin ?? undefined
        if (!chemin) return
      }
      setDemande(true)
      const r = await envoyer<Reponse>('/api/analyser', source === 'entree' ? { source, dossier: chemin } : { source, chemin, confirme })
      if (r.a_confirmer) return setAConfirmer({ chemin: chemin!, combien: r.documents })
      await relire()
      setSuivi((s) => s ? { ...s, documents: s.documents + r.documents, messagerie: s.messagerie || r.messagerie } : { documents: r.documents, messagerie: r.messagerie, classe, verifier })
    })
    setDemande(false)
  }, [compte, relire, tenter])

  useEffect(() => {
    if (!suivi || compte.file || (suivi.messagerie && messagerie.en_cours)) return
    if (suivi.messagerie && messagerie.message) avertir(messagerie.message, 'erreur')
    const n = suivi.documents + (suivi.messagerie ? messagerie.recus : 0)
    if (n || !(suivi.messagerie && messagerie.message)) {
      const verifier = compte.verifier - suivi.verifier
      avertir(bilan(n, compte.classe - suivi.classe, verifier), 'bien', verifier > 0 ? { nom: 'Vérifier', faire: () => aller('/verifier') } : undefined)
    }
    setSuivi(null)
  }, [suivi, compte, messagerie, avertir])

  const dialogue = aConfirmer && (
    <Dialogue titre={`Prendre ${aConfirmer.combien >= 2000 ? 'plus de 2 000' : aConfirmer.combien.toLocaleString('fr-FR')} documents ?`} fermer={() => setAConfirmer(null)}
      actions={<>
        <Bouton genre="principal" onClick={() => { setAConfirmer(null); void analyser('dossier', aConfirmer.chemin, true) }}>Tout prendre</Bouton>
        <Bouton genre="discret" onClick={() => setAConfirmer(null)}>Annuler</Bouton>
      </>}>
      <p>Tiroir les a trouvés dans <strong className="coupe">{aConfirmer.chemin}</strong>, sous-dossiers compris. Il les lira l’un après l’autre, en arrière-plan. Vos originaux ne bougent pas.</p>
    </Dialogue>
  )
  return { analyser, enAnalyse: demande || (!!suivi?.messagerie && messagerie.en_cours), dialogue }
}

/** Toujours à portée de main : un clic analyse tout, la flèche permet de choisir où chercher. */
export function BoutonAnalyse() {
  const { etat, analyser, enAnalyse, importer, avertir, tenter } = useTiroir()
  const [ouvert, setOuvert] = useState(false)
  const menu = useRef<HTMLDivElement>(null)
  const champ = useRef<HTMLInputElement>(null)
  const { valeur: entree } = useLecture<{ nouveaux: number; dossiers: Record<string, number> }>(ouvert ? '/api/entree' : null, ouvert ? 1 : 0)
  const reliee = etat.reglages.messagerie.actif
  const { file } = etat.compte
  const actif = enAnalyse || file > 0

  const entrees = dossiersDe(etat.reglages, 'entree')
  const plusieurs = entrees.length > 1
  const nouveaux = (n?: number) => !entree ? '…' : n ? pluriel(n, 'nouveau fichier', 'nouveaux fichiers') : 'Rien de nouveau'
  const noms = nomsDossiers(entrees)

  const lignes: [LucideIcon, string, string, () => unknown, string?][] = [
    [Layers, 'Tout', `${plusieurs ? `Vos ${entrees.length} dossiers d’entrée` : 'Dossier d’entrée'}${reliee ? ' et messagerie' : ''}`, () => analyser('tout')],
    ...entrees.map((e, n): typeof lignes[number] => [FolderInput, plusieurs ? noms[n]! : 'Dossier d’entrée', nouveaux(plusieurs ? entree?.dossiers[e] : entree?.nouveaux), () => analyser('entree', plusieurs ? e : undefined), e]),
    reliee ? [Mail, 'Messagerie', 'E-mails et pièces jointes', () => analyser('messagerie')] : [Mail, 'Messagerie', 'À connecter dans les réglages', () => aller('/reglages/messagerie')],
    [FolderSearch, 'Un autre dossier…', 'Clé USB, Bureau, anciennes archives', () => analyser('dossier')],
    [Files, 'Des fichiers…', 'Un ou plusieurs, à choisir', () => champ.current?.click()],
  ]
  return (
    <div className={`analyse ${actif ? 'en-cours' : ''}`}>
      <button type="button" className="analyse-tout" disabled={enAnalyse} onClick={() => void analyser('tout')}>
        <ScanSearch size={19} aria-hidden />
        <span aria-live="polite">{enAnalyse ? 'Analyse en cours…' : file > 0 ? `Lecture, ${pluriel(file, 'restant')}` : 'Analyser maintenant'}</span>
      </button>
      <button type="button" className="analyse-choix" popoverTarget="ou-analyser" aria-label="Choisir où analyser" title="Choisir où analyser"><ChevronDown size={18} aria-hidden /></button>
      <div ref={menu} id="ou-analyser" popover="auto" className="menu" onToggle={(e) => setOuvert(e.newState === 'open')}>
        <p>Où chercher des documents ?</p>
        {lignes.map(([Icone, nom, detail, faire, dossier]) => (
          <div key={dossier ?? nom} className="menu-ligne">
            <button type="button" disabled={enAnalyse} onClick={() => { menu.current?.hidePopover(); void faire() }}>
              <Icone size={18} aria-hidden /><span><strong>{nom}</strong><small>{detail}</small></span>
            </button>
            {dossier && <button type="button" className="ouvrir" aria-label={plusieurs ? `Ouvrir le dossier ${nom}` : 'Ouvrir le dossier d’entrée'} title="Ouvrir ce dossier sur l’ordinateur" onClick={() => { menu.current?.hidePopover(); void tenter(() => envoyer('/api/ouvrir-dossier', { lieu: 'entree', dossier })) }}><FolderOpen size={17} aria-hidden /></button>}
          </div>
        ))}
      </div>
      <input ref={champ} type="file" multiple accept={FORMATS} hidden onChange={async (e) => {
        const n = (await importer([...(e.target.files ?? [])])).length
        e.target.value = ''
        if (n) avertir(`${pluriel(n, 'document ajouté', 'documents ajoutés')}.`)
      }} />
    </div>
  )
}
