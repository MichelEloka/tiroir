import { useState, type ReactNode } from 'react'
import { useLargeur } from './composants'
import { euros, eurosRonds, mois, TYPES_PLURIEL } from './format'
import type { Tableau, TypeDoc } from './types'

/** Carte de graphique avec sa version en tableau. */
export function Carte({ titre, tableau, children, vide }: { titre: string; tableau: [string, string][]; children: ReactNode; vide?: string }) {
  const [table, setTable] = useState(false)
  return (
    <section className="carte">
      <header>
        <h2>{titre}</h2>
        {!vide && <button type="button" className="lien" onClick={() => setTable(!table)}>{table ? 'Voir le graphique' : 'Voir le tableau'}</button>}
      </header>
      {vide ? <p className="discret">{vide}</p> : table ? (
        <table><tbody>{tableau.map(([a, b]) => <tr key={a}><th scope="row">{a}</th><td>{b}</td></tr>)}</tbody></table>
      ) : children}
    </section>
  )
}

/** Graduations rondes : 0, 500, 1 000… */
export function graduations(max: number, combien = 4): number[] {
  if (max <= 0) return [0]
  const brut = max / combien
  const p = 10 ** Math.floor(Math.log10(brut))
  const pas = [1, 2, 2.5, 5, 10].find((m) => m * p >= brut)! * p
  return Array.from({ length: Math.ceil(max / pas - 1e-9) + 1 }, (_, i) => i * pas)
}

export function Colonnes({ serie }: { serie: Tableau['mois'] }) {
  const [ref, largeur] = useLargeur<HTMLDivElement>()
  const [i, setI] = useState<number | null>(null)
  const H = 210, bas = 26, haut = 22, gauche = 58
  const grads = graduations(Math.max(...serie.map((s) => s.montant), 0))
  const max = grads.at(-1) || 1
  const pas = Math.max(0, largeur - gauche) / serie.length
  const l = Math.min(24, pas * 0.62)
  const y = (v: number) => haut + (H - haut - bas) * (1 - Math.max(v, 0) / max)
  const sommet = serie.reduce((m, s, k) => (s.montant > serie[m]!.montant ? k : m), 0)
  const s = i == null ? null : serie[i]
  return (
    <div className="graphique" ref={ref} onPointerLeave={() => setI(null)}>
      {largeur > 0 && (
        <svg width={largeur} height={H} role="img" aria-label="Dépenses par mois">
          {grads.map((g) => (
            <g key={g}>
              <line x1={gauche} x2={largeur} y1={y(g)} y2={y(g)} className={g === 0 ? 'axe' : 'grille'} />
              <text x={gauche - 10} y={y(g) + 4} textAnchor="end">{eurosRonds(g)}</text>
            </g>
          ))}
          {serie.map((m, k) => {
            const x = gauche + pas * k + (pas - l) / 2, t = y(m.montant), h = y(0) - t, r = Math.min(4, h)
            return (
              <g key={m.mois} tabIndex={0} aria-label={`${mois(m.mois, true)} : ${euros(m.montant)}`} onPointerEnter={() => setI(k)} onFocus={() => setI(k)} onBlur={() => setI(null)}>
                <rect x={gauche + pas * k} y={haut} width={pas} height={H - haut - bas} fill="transparent" />
                {h > 0 && <path className={`colonne ${i === k ? 'survol' : ''}`} d={`M${x},${y(0)}V${t + r}Q${x},${t} ${x + r},${t}H${x + l - r}Q${x + l},${t} ${x + l},${t + r}V${y(0)}Z`} />}
                {k === sommet && h > 0 && i == null && <text className="valeur" x={x + l / 2} y={t - 7} textAnchor="middle">{eurosRonds(m.montant)}</text>}
                {(pas > 34 || k % 2 === 0) && <text x={x + l / 2} y={H - 8} textAnchor="middle">{mois(m.mois)}</text>}
              </g>
            )
          })}
        </svg>
      )}
      {s && i != null && (
        <div className="bulle" style={{ left: Math.min(Math.max(gauche + pas * (i + 0.5), 70), largeur - 70), top: y(s.montant) - 8 }}>
          <strong>{euros(s.montant)}</strong><span>{mois(s.mois, true)}</span>
        </div>
      )}
    </div>
  )
}

export function Barres({ lignes }: { lignes: { nom: string; montant: number; detail: string; gris?: boolean; action?: () => void }[] }) {
  const max = Math.max(...lignes.map((l) => l.montant), 1)
  return (
    <ul className="barres">
      {lignes.map((l) => (
        <li key={l.nom} title={`${l.nom} : ${euros(l.montant)}, ${l.detail}`}>
          <span className="barre-nom">{l.nom}</span>
          <span className="barre-piste">
            <span className={`barre ${l.gris ? 'gris' : ''}`} style={{ width: `calc((100% - 92px) * ${l.montant / max})` }} />
            <span className="barre-valeur">{euros(l.montant)}</span>
          </span>
        </li>
      ))}
    </ul>
  )
}

const ORDRE: TypeDoc[] = ['facture', 'devis', 'courrier', 'avoir', 'autre']
export function Repartition({ types }: { types: Tableau['types'] }) {
  const parts = ORDRE.map((t) => ({ t, n: types.find((x) => x.type === t)?.n ?? 0 })).filter((p) => p.n)
  const total = parts.reduce((s, p) => s + p.n, 0)
  return (
    <>
      <div className="segments" role="img" aria-label={parts.map((p) => `${TYPES_PLURIEL[p.t]} : ${p.n}`).join(', ')}>
        {parts.map((p) => (
          <span key={p.t} className={`part p-${p.t}`} style={{ flexGrow: p.n }} title={`${TYPES_PLURIEL[p.t]} : ${p.n} sur ${total}`}>{p.n / total > 0.07 && p.n}</span>
        ))}
      </div>
      <ul className="legende">{parts.map((p) => <li key={p.t}><i className={`p-${p.t}`} />{TYPES_PLURIEL[p.t]}</li>)}</ul>
    </>
  )
}
