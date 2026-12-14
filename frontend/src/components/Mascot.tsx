import orcLizard from '../assets/orc-lizard.webp'

/** The orc-lizard who guards an empty chat. Decorative. */
export default function Mascot() {
  return <img src={orcLizard} alt="" data-testid="mascot" className="mx-auto max-h-[40vh] w-auto max-w-72" />
}
