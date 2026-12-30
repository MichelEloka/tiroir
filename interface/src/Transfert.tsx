import { FileUp, Save } from 'lucide-react'
import { useRef, useState } from 'react'
import { envoyer } from './api'
import { Bouton, Dialogue } from './composants'
import { useTiroir } from './contexte'
import { dateCourte } from './format'
import type { Etat } from './types'

interface Contenu { date: string; groupes: { cle: string; nom: string; detail: string }[] }

/** Un fichier de réglages : ce qu'il contient d'abord, ce que l'on prend ensuite. */
export function ChargerReglages({ genre = 'simple', fini }: { genre?: 'simple' | 'discret'; fini?: (e: Etat) => void }) {
  const { relire, tenter, avertir } = useTiroir()
  const choix = useRef<HTMLInputElement>(null)
  const [f, setF] = useState<(Contenu & { nom: string; texte: string }) | null>(null)
  const [exclus, setExclus] = useState<string[]>([])
  const [envoi, setEnvoi] = useState(false)
  const lire = async (fichier: File) => {
    if (fichier.size > 500_000) return avertir('Ce fichier n’est pas un fichier de réglages de Tiroir.', 'erreur')
    await tenter(async () => {
      const texte = await fichier.text()
      const contenu = await envoyer<Contenu>('/api/reglages/importer', { contenu: texte })
      if (!contenu.groupes.length) return avertir('Ce fichier ne contient aucun réglage.', 'erreur')
      setExclus([])
      setF({ ...contenu, nom: fichier.name, texte })
    })
  }
  const charger = async () => {
    setEnvoi(true)
    const groupes = f!.groupes.map((g) => g.cle).filter((c) => !exclus.includes(c))
    const reussi = await tenter(async () => {
      const etat = await envoyer<Etat>('/api/reglages/importer', { contenu: f!.texte, groupes })
      fini?.(etat)
    }, 'Réglages chargés.')
    await relire()
    setEnvoi(false)
    if (reussi) setF(null)
  }
  return (
    <>
      <Bouton genre={genre} icone={FileUp} onClick={() => choix.current!.click()}>Charger un fichier</Bouton>
      <input ref={choix} type="file" accept=".json,application/json" hidden aria-label="Fichier de réglages" onChange={(e) => {
        const fichier = e.target.files?.[0]
        e.target.value = ''
        if (fichier) void lire(fichier)
      }} />
      {f && (
        <Dialogue titre="Charger ces réglages ?" fermer={() => setF(null)} actions={<>
          <Bouton genre="principal" disabled={envoi || exclus.length === f.groupes.length} onClick={charger}>Charger</Bouton>
          <Bouton onClick={() => setF(null)}>Annuler</Bouton>
        </>}>
          <p className="discret">{f.nom}{f.date && `, enregistré le ${dateCourte(f.date)}`}</p>
          <div className="groupes-reglages">
            {f.groupes.map((g) => (
              <label key={g.cle}>
                <input type="checkbox" checked={!exclus.includes(g.cle)} onChange={(e) => setExclus(e.target.checked ? exclus.filter((c) => c !== g.cle) : [...exclus, g.cle])} />
                <span><strong>{g.nom}</strong><small>{g.detail}</small></span>
              </label>
            ))}
          </div>
          <p className="discret">Vos règles, vos catégories, vos noms et vos lignes d’e-mails restent : ceux du fichier s’y ajoutent. Les autres réglages cochés sont remplacés.</p>
        </Dialogue>
      )}
    </>
  )
}

export function Transfert() {
  return (
    <section>
      <h2>Transférer les réglages</h2>
      <p>Enregistrez vos réglages dans un fichier, puis donnez-le à un collègue ou chargez-le sur un autre ordinateur.</p>
      <div className="rangee">
        <a className="bouton simple" href="/api/reglages.json" download><Save size={17} aria-hidden />Enregistrer dans un fichier</a>
        <ChargerReglages />
      </div>
      <p className="discret">Le fichier contient vos règles, vos noms et les adresses surveillées. Il ne contient aucun document. Les dossiers, le modèle d’IA et la messagerie restent à choisir sur chaque ordinateur.</p>
    </section>
  )
}
