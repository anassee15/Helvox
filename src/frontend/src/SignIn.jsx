import { useState } from 'react'
import { LOGIN_URL } from './api.js'
import { Logo } from './brand.jsx'
import { Icon } from './icons.jsx'

/**
 * Opening screen: Helvox signs residents in with AGOV, the Swiss authorities' login.
 * In the hackathon demo Helvox is not yet registered with AGOV, so a demo mode lets
 * people in without signing in. It is offered only when the backend does not require
 * a login (AGOV_REQUIRE_LOGIN): the server enforces the rule, not this screen.
 *
 * `health`: the /health answer (null if unreachable). `error`: e.g. a refused sign-in.
 */
export default function SignIn({ health, error, onDemo }) {
  const [notice, setNotice] = useState(false)
  const configured = Boolean(health?.auth_configured)
  const bypassAllowed = !health?.auth_required

  function signIn() {
    if (configured) window.location.assign(LOGIN_URL)
    else setNotice(true)
  }

  return (
    <main className="signin">
      <div className="signin-card">
        <h1 className="signin-logo">
          <Logo />
        </h1>
        <p className="signin-lede">Your administrative questions, answered from official sources.</p>

        {/* Our own button: AGOV's official one comes with the relying-party registration. */}
        <button type="button" className="signin-agov" onClick={signIn}>
          <span className="signin-agov-mark" aria-hidden="true">
            <Icon name="shield" size={24} strokeWidth={1.8} />
          </span>
          <span className="signin-agov-text">
            <span className="signin-agov-title">Sign in with AGOV</span>
            <span className="signin-agov-sub">Swiss authorities login · Federal, cantonal, communal</span>
          </span>
          <span className="signin-agov-arrow" aria-hidden="true">
            <Icon name="send" size={18} />
          </span>
        </button>

        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}

        {notice && (
          <p className="signin-notice" role="status">
            Helvox is not yet registered with AGOV: a public body has to sponsor the connection. Use
            the demo mode in the meantime.
          </p>
        )}


        {bypassAllowed && (
          <>
            <div className="signin-or" aria-hidden="true">
              <span>or</span>
            </div>
            <button type="button" className="signin-demo" onClick={onDemo}>
              Continue in demo mode
            </button>
          </>
        )}
      </div>
    </main>
  )
}
