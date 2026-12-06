import { useEffect, useRef, useState, type FormEvent } from 'react'
import { Link, Navigate } from 'react-router-dom'
import { useAuth } from '../auth/useAuth'
import { PRODUCT_NAME, TAGLINE } from '../brand'
import { Quail, SignInPrints } from '../components/AuthArt'
import { useFocusRequest } from '../components/useFocusRequest'
import { apiFetch, TOS_VERSION } from '../lib/api'
import { readGroupLinkToken } from '../lib/groupJoining'
import {
  browserSupportsWebAuthn,
  isCeremonyCancelled,
  signInWithPasskey,
} from '../lib/passkeys'

type SubmitState = 'idle' | 'submitting' | 'sent' | 'rateLimited' | 'failed'

// The sign-in body (CK-111; THE DESIGN B.10): the group link a person arrived
// through, parked by its page, rides along — the server reads it only for an
// address it would otherwise turn away, and a live link lets that address
// make an account. No token parked, no key at all. The token goes in this
// body alone: never rendered, kept in state or logged.
function signInBody(email: string, tosAccepted: boolean) {
  const token = readGroupLinkToken()
  return {
    email,
    tos_accepted: tosAccepted,
    tos_version: TOS_VERSION,
    ...(token ? { group_link_token: token } : {}),
  }
}

export function SignIn() {
  const { status, signIn } = useAuth()
  const [email, setEmail] = useState('')
  const [tosAccepted, setTosAccepted] = useState(false)
  const [submitState, setSubmitState] = useState<SubmitState>('idle')
  const [apiStatus, setApiStatus] = useState('checking…')
  const [passkeySupported] = useState(() => browserSupportsWebAuthn())
  const [passkeyState, setPasskeyState] = useState<'idle' | 'working'>('idle')
  const [passkeyError, setPasskeyError] = useState<string | null>(null)
  // Focus after an answer (CK-96; the components doc's Focus after an
  // answer): the press disables or replaces its control, so each answer
  // names where focus goes, and only from the body or inside the column.
  const sideRef = useRef<HTMLDivElement>(null)
  const sentRef = useRef<HTMLHeadingElement>(null)
  const emailRef = useRef<HTMLInputElement>(null)
  const submitRef = useRef<HTMLButtonElement>(null)
  const passkeyRef = useRef<HTMLButtonElement>(null)
  const requestFocus = useFocusRequest(sideRef)

  // The CK-4 deploy end-to-end check: frontend reaching the API it was built for.
  useEffect(() => {
    let cancelled = false
    apiFetch('/health')
      .then((res) => (res.ok ? res.json() : Promise.reject(new Error(`HTTP ${res.status}`))))
      .then((body: { status?: string }) => {
        if (!cancelled) setApiStatus(body.status === 'ok' ? 'ok' : 'unexpected response')
      })
      .catch(() => {
        if (!cancelled) setApiStatus('unreachable')
      })
    return () => {
      cancelled = true
    }
  }, [])

  if (status === 'signedIn' || status === 'loading') return <Navigate to="/groups" replace />

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    if (!tosAccepted) return
    setSubmitState('submitting')
    try {
      const response = await apiFetch('/auth/request-link', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(signInBody(email, tosAccepted)),
      })
      if (response.status === 202) {
        setSubmitState('sent')
        requestFocus(sentRef)
        return
      }
      // A 422 keeps the generic line: the request's one field is the
      // address, and naming it would be a new word.
      setSubmitState(response.status === 429 ? 'rateLimited' : 'failed')
    } catch {
      setSubmitState('failed')
    }
    requestFocus(submitRef)
  }

  async function handlePasskey() {
    setPasskeyError(null)
    setPasskeyState('working')
    try {
      // No ToS gate here, deliberately: a passkey can only sign in an account
      // that already exists, and consent was recorded when it was created.
      const token = await signInWithPasskey()
      signIn(token)
      // status flips to 'loading' → the redirect above navigates to /groups.
      setPasskeyState('idle')
      return
    } catch (err) {
      if (!isCeremonyCancelled(err)) {
        setPasskeyError("Passkey sign-in didn't work. Emailing yourself a link still does.")
      }
    }
    setPasskeyState('idle')
    // Cancelled or failed alike: back on the button, to try again.
    requestFocus(passkeyRef)
  }

  // The mockup's sign-in (CK-81; screens 17 and 18): the three prints, then
  // the lockup — the quail in front of the name on one line, the tagline
  // beneath (Steven, 2026-10-14) — and the card; two columns from 900px.
  // Every word is the screen's own, and the heading is still the product
  // name alone: the quail is decorative.
  return (
    <main className="auth-screen auth-split">
      <SignInPrints />
      <div className="auth-side" ref={sideRef}>
        <div className="auth-brand">
          <h1 className="lockup">
            <Quail />
            {PRODUCT_NAME}
          </h1>
          <p className="tagline">{TAGLINE}</p>
        </div>

        {submitState === 'sent' ? (
          <section className="auth-card">
            <h2 ref={sentRef} tabIndex={-1}>
              Check your email
            </h2>
            {/* Never reveal whether the address was known, or which email went
                out: since CK-100 an address with neither an account nor an
                invitation is sent a note, not a link, so the first line says a
                message is on its way. The same card for every address. */}
            <p>If that address can receive email, a message from {PRODUCT_NAME} is on its way.</p>
            <p>The link works once and expires in 15 minutes.</p>
            <p>Not there in a few minutes? Check your spam folder.</p>
            <button
              type="button"
              className="link-button"
              onClick={() => {
                setSubmitState('idle')
                requestFocus(emailRef)
              }}
            >
              Use a different address
            </button>
          </section>
        ) : (
          <form className="auth-card" onSubmit={(event) => void handleSubmit(event)}>
            <div className="field">
              <label htmlFor="email">Email address</label>
              <input
                ref={emailRef}
                id="email"
                type="email"
                required
                autoComplete="email"
                value={email}
                onChange={(event) => setEmail(event.target.value)}
              />
            </div>
            <label className="tos-row">
              <input
                type="checkbox"
                checked={tosAccepted}
                onChange={(event) => setTosAccepted(event.target.checked)}
              />
              <span>
                I've read the <Link to="/tos">private test notice</Link> and agree to take part
              </span>
            </label>
            <button ref={submitRef} type="submit" disabled={!tosAccepted || submitState === 'submitting'}>
              {submitState === 'submitting' ? 'Sending…' : 'Email me a sign-in link'}
            </button>
            {submitState === 'rateLimited' && (
              <p className="form-error" role="alert">Too many link requests just now — wait a few minutes and try again.</p>
            )}
            {submitState === 'failed' && (
              <p className="form-error" role="alert">Something went wrong sending the link. Try again.</p>
            )}
            {/* Secondary, never primary or default (sign-in-ergonomics §4):
                passkeys are the security path for people who already know what
                they are — the emailed link stays the way in. Hidden entirely
                where WebAuthn is unavailable. No address is collected on this
                path, in any form. */}
            {passkeySupported && (
              <button
                ref={passkeyRef}
                type="button"
                className="link-button"
                disabled={passkeyState === 'working'}
                onClick={() => void handlePasskey()}
              >
                {passkeyState === 'working' ? 'Waiting for your passkey…' : 'Use a passkey'}
              </button>
            )}
            {passkeyError && (
              <p className="form-error" role="alert">
                {passkeyError}
              </p>
            )}
          </form>
        )}

        <p className="api-status">API: {apiStatus}</p>
      </div>
    </main>
  )
}
