import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react'
import { Navigate } from 'react-router-dom'
import { useAuth } from '../auth/useAuth'
import { PRODUCT_NAME, TAGLINE } from '../brand'
import { Quail, SignInPrints } from '../components/AuthArt'
import { TermsLabel } from '../components/TermsLabel'
import { useFocusRequest } from '../components/useFocusRequest'
import { apiFetch, TOS_VERSION } from '../lib/api'
import { readGroupLinkToken } from '../lib/groupJoining'
import {
  browserSupportsWebAuthn,
  isCeremonyCancelled,
  signInWithPasskey,
} from '../lib/passkeys'
import {
  clearPendingSignIn,
  dropStalePendingSignIn,
  isRequestId,
  readPendingSignIn,
  storePendingSignIn,
} from '../lib/pendingSignIn'
import { takeSignInLanding } from '../lib/signInLanding'

type SubmitState = 'idle' | 'submitting' | 'sent' | 'rateLimited' | 'failed'

const RATE_LIMITED = 'Too many link requests just now — wait a few minutes and try again.'

// The sent card's lines after an answer (CK-115; Steven, 2026-12-22). None
// says anything about whether the address has an account, because the server's
// answers don't either.
const CODE_NOT_SIX = 'The code is 6 digits.'
const CODE_WRONG = "That code didn't work. Check it and try again."
const CODE_LOCKED = 'That code has been tried too many times. Open the link in the email instead.'
const CODE_EXPIRED = 'That code has expired or was already used. Send a new one.'
const FAILED = 'Something went wrong. Try again.'

// What a person typed or pasted, without its spaces and hyphens, when that is
// six digits; otherwise null, and nothing is sent.
function sixDigits(typed: string): string | null {
  const code = typed.replace(/[\s-]/g, '')
  return /^[0-9]{6}$/.test(code) ? code : null
}

async function refusalCode(response: Response): Promise<string | null> {
  try {
    const body = (await response.json()) as { detail?: { code?: unknown } }
    return typeof body.detail?.code === 'string' ? body.detail.code : null
  } catch {
    return null
  }
}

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
  // The request a code is tried against (CK-115): from the answer, or — after
  // a reload — from the device, which draws the card again. Null with the card
  // drawn means the answer carried none (the API before CK-115), and the card
  // then has no field.
  const [requestId, setRequestId] = useState<string | null>(() => readPendingSignIn())
  const [submitState, setSubmitState] = useState<SubmitState>(() => (requestId ? 'sent' : 'idle'))
  const [code, setCode] = useState('')
  const [codeError, setCodeError] = useState<string | null>(null)
  const [resendError, setResendError] = useState<string | null>(null)
  const [busy, setBusy] = useState<'code' | 'resend' | null>(null)
  // The guard against a second Enter: read and set in one step, where the
  // state above is only what the last render saw.
  const inFlight = useRef(false)
  // Where this sign-in goes, taken in the handler that ends it (never during a
  // render) and before the session starts, so the redirect below — urgent, where
  // a navigation is a transition — carries it.
  const [landing, setLanding] = useState<string | null>(null)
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
  const codeRef = useRef<HTMLInputElement>(null)
  const codeSubmitRef = useRef<HTMLButtonElement>(null)
  const resendRef = useRef<HTMLButtonElement>(null)
  // The field with its text selected, so the next digits replace it.
  const codeSelected = useCallback(() => {
    codeRef.current?.select()
    return codeRef.current
  }, [])
  const requestFocus = useFocusRequest(sideRef)

  // Reading is pure, so what the read above refused is removed here.
  useEffect(() => dropStalePendingSignIn(), [])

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

  if (status === 'signedIn' || status === 'loading') {
    return <Navigate to={landing ?? '/groups'} replace />
  }

  function finishSignIn(token: string) {
    setLanding(takeSignInLanding())
    signIn(token)
  }

  // Asks for the email: the one request the form and *Send a new code* make.
  // The answer's id is kept here and on the device; an answer without one (the
  // API before CK-115) keeps nothing.
  async function askForEmail(): Promise<'sent' | 'rateLimited' | 'failed'> {
    try {
      const response = await apiFetch('/auth/request-link', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(signInBody(email, tosAccepted)),
      })
      if (response.status !== 202) return response.status === 429 ? 'rateLimited' : 'failed'
      const body = (await response.json().catch(() => null)) as { request_id?: unknown } | null
      const id = isRequestId(body?.request_id) ? body.request_id : null
      if (id) storePendingSignIn(id)
      else clearPendingSignIn()
      setRequestId(id)
      setCode('')
      setCodeError(null)
      setResendError(null)
      return 'sent'
    } catch {
      return 'failed'
    }
  }

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    if (!tosAccepted) return
    setSubmitState('submitting')
    // A 422 keeps the generic line: the request's one field is the address,
    // and naming it would be a new word.
    const answer = await askForEmail()
    setSubmitState(answer)
    requestFocus(answer === 'sent' ? sentRef : submitRef)
  }

  function backToForm() {
    setSubmitState('idle')
    setCode('')
    setCodeError(null)
    setResendError(null)
    requestFocus(emailRef)
  }

  async function handleResend() {
    // After a reload the page holds no address to send to: back to the form.
    if (!email || !tosAccepted) {
      backToForm()
      return
    }
    if (inFlight.current) return
    inFlight.current = true
    setBusy('resend')
    setCodeError(null)
    setResendError(null)
    const answer = await askForEmail()
    inFlight.current = false
    setBusy(null)
    if (answer === 'sent') {
      requestFocus(sentRef)
      return
    }
    // The email before still stands, so its code can still be typed.
    setResendError(answer === 'rateLimited' ? RATE_LIMITED : FAILED)
    requestFocus(resendRef)
  }

  // The code goes in the body, and nowhere else: never stored, logged or put
  // in an address.
  async function handleCode(event: FormEvent) {
    event.preventDefault()
    if (inFlight.current || !requestId) return
    setResendError(null)
    const digits = sixDigits(code)
    if (!digits) {
      setCodeError(CODE_NOT_SIX)
      requestFocus(codeSelected)
      return
    }
    inFlight.current = true
    setBusy('code')
    setCodeError(null)
    let line = FAILED
    let target: Parameters<typeof requestFocus>[0] = codeSubmitRef
    try {
      const response = await apiFetch('/auth/verify-code', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ request_id: requestId, code: digits }),
      })
      if (response.ok) {
        const { token } = (await response.json()) as { token?: unknown }
        if (typeof token === 'string' && token) {
          finishSignIn(token)
          return
        }
      } else if (response.status === 422) {
        line = CODE_NOT_SIX
        target = codeSelected
      } else if (response.status === 409) {
        const refused = await refusalCode(response)
        if (refused === 'wrong_code') {
          line = CODE_WRONG
          target = codeSelected
        } else if (refused === 'code_locked') {
          line = CODE_LOCKED
          target = resendRef
        } else if (refused === 'code_expired') {
          line = CODE_EXPIRED
          target = resendRef
          clearPendingSignIn()
        }
      }
    } catch {
      // The connection, or an answer that can't be read: the failed line.
    }
    inFlight.current = false
    setBusy(null)
    setCodeError(line)
    requestFocus(target)
  }

  async function handlePasskey() {
    setPasskeyError(null)
    setPasskeyState('working')
    try {
      // No ToS gate here, deliberately: a passkey can only sign in an account
      // that already exists, and consent was recorded when it was created.
      const token = await signInWithPasskey()
      // status flips to 'loading' → the redirect above navigates to the
      // landing every way in shares (CK-115; Groups alone until then).
      finishSignIn(token)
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
            {requestId ? (
              <>
                <p>Type the 6-digit code from the email, or open its link. They work for 15 minutes.</p>
                {/* The code (CK-115): sent on the button or Enter, never by
                    itself. No maxLength, so a pasted "123 456" fits. */}
                <form noValidate onSubmit={(event) => void handleCode(event)}>
                  <div className="field">
                    <label htmlFor="sign-in-code">6-digit code</label>
                    <input
                      ref={codeRef}
                      id="sign-in-code"
                      type="text"
                      inputMode="numeric"
                      autoComplete="one-time-code"
                      aria-describedby={codeError ? 'sign-in-code-error' : undefined}
                      value={code}
                      onChange={(event) => setCode(event.target.value)}
                    />
                    {codeError && (
                      <p id="sign-in-code-error" className="form-error" role="alert">
                        {codeError}
                      </p>
                    )}
                  </div>
                  <button ref={codeSubmitRef} type="submit" disabled={busy !== null}>
                    {busy === 'code' ? 'Signing in…' : 'Sign in'}
                  </button>
                </form>
              </>
            ) : (
              <p>The link works once and expires in 15 minutes.</p>
            )}
            <p>Not there in a few minutes? Check your spam folder.</p>
            {requestId && (
              <button
                ref={resendRef}
                type="button"
                className="link-button"
                disabled={busy !== null}
                aria-describedby={resendError ? 'sign-in-resend-error' : undefined}
                onClick={() => void handleResend()}
              >
                {busy === 'resend' ? 'Sending…' : 'Send a new code'}
              </button>
            )}
            {resendError && (
              <p id="sign-in-resend-error" className="form-error" role="alert">
                {resendError}
              </p>
            )}
            <button
              type="button"
              className="link-button"
              disabled={busy !== null}
              onClick={() => {
                clearPendingSignIn()
                backToForm()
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
              <TermsLabel />
            </label>
            <button ref={submitRef} type="submit" disabled={!tosAccepted || submitState === 'submitting'}>
              {submitState === 'submitting' ? 'Sending…' : 'Email me a sign-in code'}
            </button>
            {submitState === 'rateLimited' && (
              <p className="form-error" role="alert">{RATE_LIMITED}</p>
            )}
            {submitState === 'failed' && (
              <p className="form-error" role="alert">Something went wrong sending the link. Try again.</p>
            )}
            {/* Secondary, never primary or default (sign-in-ergonomics §4):
                passkeys are the security path for people who already know what
                they are — the email stays the way in. Hidden entirely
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
