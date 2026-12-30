import { CalendarDays, ChevronLeft, ChevronRight, ChevronsLeft, ChevronsRight } from 'lucide-react'
import { useId, useRef, useState, type KeyboardEvent, type PointerEvent } from 'react'
import { Bouton, Choix } from './composants'
import { grilleMois, heureSelonAngle, iso, minutesSelonAngle } from './calculTemps'

const deux = (n: number) => String(n).padStart(2, '0')
const point = (tour: number, rayon: number) => [110 + rayon * Math.sin(tour * 2 * Math.PI), 110 - rayon * Math.cos(tour * 2 * Math.PI)] as const

/** Petite horloge à l'heure choisie : elle sert de bouton. */
function Cadran({ h, m }: { h: number; m: number }) {
  return (
    <svg viewBox="0 0 24 24" width={21} height={21} fill="none" stroke="currentColor" strokeWidth={1.8} strokeLinecap="round" aria-hidden>
      <circle cx={12} cy={12} r={10} />
      <path d="M12 12V7.6" transform={`rotate(${((h % 12) + m / 60) * 30} 12 12)`} strokeWidth={2.2} /><path d="M12 12V5" transform={`rotate(${m * 6} 12 12)`} />
    </svg>
  )
}

/** Une heure, à taper ou à choisir sur une pendule. « 20:00 ». */
export function Heure({ valeur, changer, nom = 'Heure' }: { valeur: string; changer: (v: string) => void; nom?: string }) {
  const [h0, m0] = valeur.split(':').map(Number) as [number, number]
  const [[h, m], setHm] = useState<[number, number]>([h0, m0])
  const [minutes, setMinutes] = useState(false)
  const bulle = useRef<HTMLDivElement>(null)
  const annule = useRef(false)
  const tire = useRef(false)
  const id = useId()
  const apresMidi = h >= 12

  const viser = (e: PointerEvent<SVGSVGElement>) => {
    const r = e.currentTarget.getBoundingClientRect()
    const tour = (Math.atan2(e.clientX - r.x - r.width / 2, r.y + r.height / 2 - e.clientY) / (2 * Math.PI) + 1) % 1
    setHm(minutes ? [h, minutesSelonAngle(tour)] : [heureSelonAngle(tour, apresMidi), m])
  }
  const clavier = (e: KeyboardEvent) => {
    const pas = { ArrowUp: 1, ArrowRight: 1, ArrowDown: -1, ArrowLeft: -1 }[e.key]
    if (pas) { e.preventDefault(); setHm(minutes ? [h, (m + pas + 60) % 60] : [(h + pas + 24) % 24, m]) }
    if (e.key === 'Enter') { e.preventDefault(); if (minutes) bulle.current?.hidePopover(); else setMinutes(true) }
  }
  const tour = minutes ? m / 60 : (h % 12) / 12
  const [x, y] = point(tour, 78)
  return (
    <div className="champ-temps">
      <input type="time" aria-label={nom} value={valeur} onChange={(e) => e.target.value && changer(e.target.value)} />
      <button type="button" popoverTarget={id} aria-label={`${nom} : choisir sur la pendule`} title="Choisir sur la pendule"><Cadran h={h0} m={m0} /></button>
      <div ref={bulle} id={id} popover="auto" className="volet-temps pendule" role="group" aria-label={nom}
        onKeyDown={(e) => { if (e.key === 'Escape') annule.current = true }}
        onToggle={(e) => {
          if (e.newState === 'open') { annule.current = false; setHm([h0, m0]); setMinutes(false) }
          else if (!annule.current && (h !== h0 || m !== m0)) changer(`${deux(h)}:${deux(m)}`)
        }}>
        <p className="pendule-heure">
          <button type="button" aria-pressed={!minutes} aria-label={`Heures : ${h}`} onClick={() => setMinutes(false)}>{deux(h)}</button><span>:</span>
          <button type="button" aria-pressed={minutes} aria-label={`Minutes : ${m}`} onClick={() => setMinutes(true)}>{deux(m)}</button>
        </p>
        <svg viewBox="0 0 220 220" className="pendule-cadran" tabIndex={0} role="slider" aria-label={minutes ? 'Minutes' : 'Heures'} aria-valuemin={0} aria-valuemax={minutes ? 59 : 23} aria-valuenow={minutes ? m : h}
          onKeyDown={clavier}
          onPointerDown={(e) => { e.currentTarget.setPointerCapture(e.pointerId); tire.current = true; viser(e) }}
          onPointerMove={(e) => { if (tire.current) viser(e) }}
          onPointerUp={() => { if (tire.current && !minutes) setMinutes(true); tire.current = false }}
          onPointerCancel={() => { tire.current = false }}>
          <circle className="fond" cx={110} cy={110} r={106} />
          {Array.from({ length: 60 }, (_, i) => { const [a, b] = point(i / 60, 103), [c, d] = point(i / 60, i % 5 ? 100 : 97); return <line key={i} className="graduation" x1={a} y1={b} x2={c} y2={d} /> })}
          <line className="aiguille" x1={110} y1={110} x2={x} y2={y} /><circle className="aiguille-bout" cx={x} cy={y} r={18} /><circle className="axe" cx={110} cy={110} r={4.5} />
          {Array.from({ length: 12 }, (_, i) => {
            const [a, b] = point(i / 12, 78), v = minutes ? i * 5 : i + (apresMidi ? 12 : 0)
            return <text key={i} x={a} y={b} className={v === (minutes ? m : h) ? 'choisi' : ''}>{minutes ? deux(v) : v}</text>
          })}
        </svg>
        <div className="pendule-bas">
          <Choix nom="Moment de la journée" valeur={apresMidi ? 'pm' : 'am'} options={[['am', 'Matin'], ['pm', 'Après-midi']]} changer={(v) => setHm([(h % 12) + (v === 'pm' ? 12 : 0), m])} />
          <Bouton genre="principal" onClick={() => bulle.current?.hidePopover()}>OK</Bouton>
        </div>
      </div>
    </div>
  )
}

const JOURS = ['Lundi', 'Mardi', 'Mercredi', 'Jeudi', 'Vendredi', 'Samedi', 'Dimanche']
/** Un jour de la semaine, d'un seul clic. 0 : lundi. */
export function JourSemaine({ valeur, changer }: { valeur: number; changer: (v: number) => void }) {
  return (
    <span className="jours" role="radiogroup" aria-label="Jour">
      {JOURS.map((j, i) => <button key={j} type="button" role="radio" aria-checked={i === valeur} aria-label={j} title={j} onClick={() => changer(i)}>{j.slice(0, 3)}</button>)}
    </span>
  )
}

/** Une date, à taper ou à choisir sur un calendrier. « 2026-12-30 », ou vide. */
export function ChampDate({ valeur, changer, nom, viser, invalide }: { valeur: string; changer: (v: string) => void; nom: string; viser?: () => void; invalide?: boolean }) {
  const id = useId()
  const bulle = useRef<HTMLDivElement>(null)
  const aujourdhui = iso(new Date())
  const depart = () => (/^\d{4}-\d\d-\d\d$/.test(valeur) ? valeur : aujourdhui)
  const [vu, setVu] = useState(() => depart().slice(0, 7))
  const [an, mo] = vu.split('-').map(Number) as [number, number]
  const aller = (mois: number) => setVu(iso(new Date(an, mo - 1 + mois, 1)).slice(0, 7))
  const choisir = (v: string) => { changer(v); bulle.current?.hidePopover() }
  const titre = new Date(an, mo - 1, 1).toLocaleDateString('fr-FR', { month: 'long', year: 'numeric' })
  const clavier = (e: KeyboardEvent<HTMLDivElement>) => {
    const pas = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -7, ArrowDown: 7 }[e.key]
    const jour = (e.target as HTMLElement).dataset.jour
    if (!pas || !jour) return
    e.preventDefault()
    const [a, m, j] = jour.split('-').map(Number) as [number, number, number]
    const cible = iso(new Date(a, m - 1, j + pas))
    setVu(cible.slice(0, 7))
    requestAnimationFrame(() => bulle.current?.querySelector<HTMLElement>(`[data-jour="${cible}"]`)?.focus())
  }
  return (
    <div className="champ-temps">
      <input type="date" aria-label={nom} max="9999-12-31" value={valeur} aria-invalid={invalide} onFocus={viser} onChange={(e) => changer(e.target.value)} />
      <button type="button" popoverTarget={id} aria-label={`${nom} : choisir sur le calendrier`} title="Choisir sur le calendrier"><CalendarDays size={18} aria-hidden /></button>
      <div ref={bulle} id={id} popover="auto" className="volet-temps calendrier" role="group" aria-label={`Calendrier, ${nom.toLowerCase()}`} onKeyDown={clavier} onToggle={(e) => { if (e.newState === 'open') { viser?.(); setVu(depart().slice(0, 7)) } }}>
        <p className="calendrier-tete">
          <Bouton genre="discret" icone={ChevronsLeft} aria-label="Année précédente" title="Année précédente" onClick={() => aller(-12)} />
          <Bouton genre="discret" icone={ChevronLeft} aria-label="Mois précédent" title="Mois précédent" onClick={() => aller(-1)} />
          <strong aria-live="polite">{titre}</strong>
          <Bouton genre="discret" icone={ChevronRight} aria-label="Mois suivant" title="Mois suivant" onClick={() => aller(1)} />
          <Bouton genre="discret" icone={ChevronsRight} aria-label="Année suivante" title="Année suivante" onClick={() => aller(12)} />
        </p>
        <div className="calendrier-jours">
          {JOURS.map((j) => <abbr key={j} title={j}>{j[0]}</abbr>)}
          {grilleMois(an, mo).map((j) => (
            <button key={j} type="button" data-jour={j} aria-pressed={j === valeur} aria-current={j === aujourdhui ? 'date' : undefined} className={j.startsWith(vu) ? '' : 'dehors'} onClick={() => choisir(j)}
              aria-label={new Date(`${j}T00:00`).toLocaleDateString('fr-FR', { dateStyle: 'full' })}>{Number(j.slice(8))}</button>
          ))}
        </div>
        <div className="calendrier-bas">
          <Bouton genre="discret" onClick={() => choisir(aujourdhui)}>Aujourd’hui</Bouton>
          {valeur && <Bouton genre="discret" onClick={() => choisir('')}>Effacer</Bouton>}
        </div>
      </div>
    </div>
  )
}
