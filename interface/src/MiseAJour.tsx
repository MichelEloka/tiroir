import { useEffect, useState, type ReactNode } from 'react'
import { envoyer } from './api'
import { Bouton, Dialogue } from './composants'
import { useTiroir } from './contexte'
import { taille } from './format'
import type { VersionTiroir } from './types'

/** Choix de l'utilisateur à l'ouverture, avancement, puis annonce de ce qui a changé une fois Tiroir rouvert. */
export function MiseAJour() {
  const { etat, relire, tenter } = useTiroir()
  const { maj, nouveautes } = etat
  const [masquee, setMasquee] = useState(false)
  const [suivie, setSuivie] = useState(false)
  const agir = async (action: string, corps?: unknown) => {
    await tenter(() => envoyer(`/api/maj/${action}`, corps))
    await relire()
  }
  useEffect(() => {
    void envoyer('/api/maj/verifier', { auto: true }).then(relire, () => {})
  }, []) // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (maj.phase !== 'telechargement') setMasquee(false)
    // l'utilisateur a regardé le téléchargement se finir : pas besoin de redemander
    if (maj.phase === 'prete' && suivie) void agir('installer')
    if (maj.phase !== 'telechargement') setSuivie(false)
  }, [maj.phase]) // eslint-disable-line react-hooks/exhaustive-deps

  if (nouveautes.length)
    return (
      <Dialogue titre="Tiroir a été mis à jour" fermer={() => agir('lues')} actions={<Bouton genre="principal" onClick={() => agir('lues')}>J’ai compris</Bouton>}>
        <p>Vous utilisez maintenant la version {etat.version}. Vos réglages et vos documents sont conservés. Voici ce qui a changé :</p>
        <Changements versions={nouveautes} />
      </Dialogue>
    )
  if (!maj.proposer || (masquee && maj.phase === 'telechargement')) return null
  if (maj.phase === 'installation')
    return (
      <Dialogue titre="Installation de la mise à jour">
        <p>Tiroir va se fermer, puis se rouvrir tout seul. N’éteignez pas l’ordinateur.</p>
      </Dialogue>
    )
  if (maj.phase === 'telechargement') {
    const masquer = () => {
      setSuivie(false)
      setMasquee(true)
    }
    return (
      <Dialogue titre="Téléchargement de la mise à jour" fermer={masquer}
        actions={<><Bouton genre="principal" onClick={masquer}>Continuer à travailler</Bouton><Bouton genre="discret" onClick={() => agir('annuler')}>Annuler</Bouton></>}>
        <Avancement />
        <p className="discret">Si vous gardez cette fenêtre ouverte, l’installation suivra toute seule. Sinon, Tiroir vous préviendra avant de se fermer.</p>
      </Dialogue>
    )
  }
  if (maj.phase === 'prete' && !suivie)
    return (
      <Dialogue titre="La mise à jour est prête" fermer={() => agir('plus-tard')}
        actions={<><Bouton genre="principal" onClick={() => agir('installer')}>Installer maintenant</Bouton><Bouton genre="discret" onClick={() => agir('plus-tard')}>Plus tard</Bouton></>}>
        <p>Tiroir va se fermer, puis se rouvrir tout seul. Finissez d’abord ce que vous étiez en train d’écrire.</p>
      </Dialogue>
    )
  if (maj.phase === 'prete') return null
  if (!maj.version)
    return (
      <Dialogue titre="La mise à jour n’a pas abouti" fermer={() => agir('plus-tard')} actions={<Bouton genre="principal" onClick={() => agir('plus-tard')}>Fermer</Bouton>}>
        <p>{maj.erreur}</p>
      </Dialogue>
    )
  const accepter = async () => {
    setSuivie(true)
    await agir('telecharger')
  }
  return (
    <Dialogue titre={maj.correction ? 'Des corrections sont disponibles' : 'Une nouvelle version est disponible'} fermer={() => agir('plus-tard')}
      actions={<><Bouton genre="principal" onClick={accepter}>{maj.erreur ? 'Réessayer' : 'Mettre à jour maintenant'}</Bouton><Bouton genre="discret" onClick={() => agir('plus-tard')}>Plus tard</Bouton></>}>
      {maj.erreur && <p className="bandeau">{maj.erreur}</p>}
      <p>Tiroir {maj.version} remplacera votre version {etat.version}. Téléchargement de {taille(maj.taille)}, puis Tiroir se rouvrira tout seul. Vos réglages et vos documents sont conservés.</p>
      <Changements versions={maj.versions} />
      <p className="discret">Si vous choisissez « Plus tard », Tiroir vous le proposera de nouveau demain.</p>
    </Dialogue>
  )
}

export function Avancement() {
  const { maj } = useTiroir().etat
  return (
    <div className="avancement">
      <progress value={maj.fait} max={maj.taille || 1} aria-label="Téléchargement" />
      <small>{taille(maj.fait)} sur {taille(maj.taille)}</small>
    </div>
  )
}

const CORRECTION = /^Correction\s*:\s*/

/** « Correction : … » est regroupé à part : l'utilisateur voit d'un coup d'œil ce qui est nouveau et ce qui est réparé. */
export function trier(points: string[]): [string, string[]][] {
  const majuscule = (t: string) => t.charAt(0).toUpperCase() + t.slice(1)
  const corrections = points.filter((p) => CORRECTION.test(p)).map((p) => majuscule(p.replace(CORRECTION, '')))
  const nouveau = points.filter((p) => !CORRECTION.test(p))
  return ([['Nouveau', nouveau], ['Corrigé', corrections]] as [string, string[]][]).filter(([, l]) => l.length)
}

function Changements({ versions }: { versions: VersionTiroir[] }): ReactNode {
  return (
    <div className="changements" tabIndex={0} aria-label="Ce qui change">
      {versions.map((v) => (
        <section key={v.version}>
          {versions.length > 1 && <h3>Version {v.version}</h3>}
          {trier(v.points).map(([titre, points]) => (
            <div key={titre}>
              <h4>{titre}</h4>
              <ul>{points.map((p) => <li key={p}>{p}</li>)}</ul>
            </div>
          ))}
          {!v.points.length && <p className="discret">Pas de détail pour cette version.</p>}
        </section>
      ))}
    </div>
  )
}
