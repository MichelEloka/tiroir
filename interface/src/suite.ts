import { useLayoutEffect, useRef, useState } from 'react'

/** Un réglage en plusieurs parties, changées parfois très vite. Chaque changement part du précédent et ils sont enregistrés dans l'ordre :
 *  sans cela, sur un ordinateur lent, choisir le jour puis l'heure ferait perdre le jour. */
export function useSuite<T extends object>(valeur: T, changer: (v: T) => unknown): [T, (x: Partial<T>) => void] {
  const [vue, setVue] = useState(valeur)
  const enregistree = useRef(valeur)
  const voulue = useRef(valeur)
  const enregistrer = useRef(changer)
  const file = useRef<Promise<unknown>>(Promise.resolve())
  const attente = useRef(0)
  const suivre = () => { voulue.current = enregistree.current; setVue(enregistree.current) }
  useLayoutEffect(() => {
    enregistree.current = valeur
    enregistrer.current = changer
  })
  useLayoutEffect(() => { if (!attente.current) suivre() }, [JSON.stringify(valeur)])
  return [vue, (x) => {
    const v = (voulue.current = { ...voulue.current, ...x })
    setVue(v)
    const envoi = attente.current++ ? file.current.then(() => enregistrer.current(v)) : Promise.resolve(enregistrer.current(v))
    file.current = envoi.catch(() => {}).then(() => { if (!--attente.current) suivre() }) // refusé par Tiroir : on revient à ce qui est enregistré
  }]
}
