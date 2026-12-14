import bottle from '../assets/bottle.webp'

/** Purely decorative: the UI calls a box a "bottle". */
export default function BottleIcon({ className }: { className: string }) {
  return <img src={bottle} alt="" className={`shrink-0 ${className}`} />
}
