import logo from './assets/logo-dark.png'
import mark from './assets/mark.png'

/** The full Helvox logo: the alphorn player, the word and the Swiss flag. */
export function Logo({ className }) {
  return <img className={className} src={logo} alt="Helvox" />
}

/** The Helvox mark: the "o" of the logo with its Swiss flag. Decorative. */
export function Mark({ size, className }) {
  return <img className={className} src={mark} alt="" width={size} height={size} />
}
