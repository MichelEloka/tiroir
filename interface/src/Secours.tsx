import { Component, type ReactNode } from 'react'

/** Une erreur imprévue ne laisse jamais une fenêtre vide : la page se dit en panne, le reste continue. */
export class Secours extends Component<{ lieu?: string; children: ReactNode }, { panne: boolean }> {
  override state = { panne: false }
  static getDerivedStateFromError() {
    return { panne: true }
  }
  override componentDidUpdate(avant: { lieu?: string }) {
    if (this.state.panne && avant.lieu !== this.props.lieu) this.setState({ panne: false }) // une autre page peut très bien aller
  }
  override render() {
    if (!this.state.panne) return this.props.children
    return (
      <main className="attente" role="alert">
        <h1>Cette page n’a pas pu s’afficher</h1>
        <p>Vos documents ne risquent rien. Rechargez la fenêtre pour continuer.</p>
        <button type="button" className="bouton principal" onClick={() => location.reload()}>Recharger</button>
      </main>
    )
  }
}
