import type { Reglages } from './types'

type Theme = Reglages['theme']
interface AvecFenetre { pywebview?: { api?: { theme?: (sombre: boolean) => Promise<void> } } }

const racine = document.documentElement
const windowsSombre = matchMedia('(prefers-color-scheme: dark)')
let choisi = (racine.dataset.theme as Theme | undefined) ?? 'auto' // le service l'écrit dans la page : pas d'éclair blanc à l'ouverture

const estSombre = () => racine.dataset.theme === 'sombre'

/** Change les couleurs de la page et de la barre de titre de sa fenêtre. */
export function appliquerTheme(theme: Theme = choisi) {
  choisi = theme
  racine.dataset.theme = theme === 'auto' ? (windowsSombre.matches ? 'sombre' : 'clair') : theme
  void (window as AvecFenetre).pywebview?.api?.theme?.(estSombre())
}

/** Passe de clair à sombre, ou l'inverse. La lumière change depuis le bouton. */
export function basculerTheme(bouton: Element): Theme {
  const theme = estSombre() ? 'clair' : 'sombre'
  if (!('startViewTransition' in document) || matchMedia('(prefers-reduced-motion: reduce)').matches) appliquerTheme(theme)
  else {
    const { left, top, height } = bouton.getBoundingClientRect()
    racine.style.setProperty('--depuis', `${left + 24}px ${top + height / 2}px`)
    document.startViewTransition(() => appliquerTheme(theme))
  }
  return theme
}

export function suivreTheme() {
  appliquerTheme()
  windowsSombre.addEventListener('change', () => appliquerTheme())
  addEventListener('pywebviewready', () => appliquerTheme())
}
