import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useAuth } from '../auth/useAuth'
import { BrandMark, Quail, SignInPrints } from '../components/AuthArt'
import { takeSignInLanding } from '../lib/signInLanding'

export function AuthCallback() {
  const { signIn } = useAuth()
  const navigate = useNavigate()
  // The fragment is consumed exactly once — StrictMode re-runs the effect with
  // the hash already stripped, which must not flip a good sign-in to an error.
  const handled = useRef(false)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    if (handled.current) return
    handled.current = true
    const fragment = new URLSearchParams(window.location.hash.replace(/^#/, ''))
    const token = fragment.get('token')
    // Strip the fragment immediately: the token must not sit in the address
    // bar, browser history, or a copy-pasted bug report.
    history.replaceState(null, '', window.location.pathname)
    if (token) {
      // Where the person was going: the one rule every way in shares
      // (lib/signInLanding.ts), taken before the session starts.
      const landing = takeSignInLanding()
      signIn(token)
      navigate(landing, { replace: true })
    } else {
      setFailed(true)
    }
  }, [signIn, navigate])

  // The mockup's waiting style (CK-81): the quail breathing above the line
  // (stilled under reduced motion), and the failure in its expired-link
  // design — the prints, the small mark, the screen's own words, and the
  // way back as the primary button.
  if (!failed) {
    return (
      <main className="auth-screen">
        <div className="auth-wait">
          <Quail />
          <p>Signing you in…</p>
        </div>
      </main>
    )
  }

  return (
    <main className="auth-screen auth-split">
      <SignInPrints />
      <div className="auth-side">
        <BrandMark />
        <div className="auth-head">
          <h1>That link didn't work</h1>
          <p>Sign-in links work once and expire after 15 minutes. This one has expired or was already used.</p>
        </div>
        <Link to="/" className="btn btn-primary">
          Request a new sign-in link
        </Link>
      </div>
    </main>
  )
}
