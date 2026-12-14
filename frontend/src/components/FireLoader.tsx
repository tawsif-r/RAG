import aBody from '../assets/fire-a-body.webp'
import aSparks from '../assets/fire-a-sparks.webp'
import bBody from '../assets/fire-b-body.webp'
import bSparks from '../assets/fire-b-sparks.webp'

/** The box from the artwork: back face, front face and the four edges joining them. */
const BOX = [
  'M531 95H1255V711H531Z',
  'M329 268H930V837H329Z',
  'M329 269L534 96M933 265L1256 96M328 837L531 709M930 840L1256 711',
].join('')

const FRAMES = [
  { id: 'a', body: aBody, sparks: aSparks },
  { id: 'b', body: bBody, sparks: bSparks },
]

/** The loading animation: a fire burning inside a box, made from two drawn frames. */
interface Props {
  size?: number
  label?: string
  /** Used as a logo: hide it from screen readers instead of announcing a loading state. */
  decorative?: boolean
}

export default function FireLoader({ size = 80, label = 'Loading', decorative = false }: Props) {
  const a11y = decorative ? { 'aria-hidden': true } : { role: 'status', 'aria-label': label }
  return (
    <span {...a11y} className="fire" style={{ width: size }}>
      <svg viewBox="315 83 954 769" className="block w-full" aria-hidden="true">
        <path d={BOX} fill="none" stroke="#fdf3b4" strokeWidth={size > 100 ? 1.5 : 1} vectorEffect="non-scaling-stroke" />
      </svg>
      {FRAMES.map((frame) => (
        <span key={frame.id} className={`fire-frame fire-frame-${frame.id}`}>
          <img src={frame.body} alt="" className="fire-body" />
          <img src={frame.sparks} alt="" className="fire-sparks" />
        </span>
      ))}
    </span>
  )
}
