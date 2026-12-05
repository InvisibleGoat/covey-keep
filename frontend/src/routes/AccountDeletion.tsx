import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useAuth } from '../auth/useAuth'
import { useFocusRequest } from '../components/useFocusRequest'
import { ACCOUNT_DELETED_SIGNAL } from '../lib/accountDeleted'
import {
  CHECK_FAILED,
  CHECKING,
  confirmDeletion,
  DEAD_LINK,
  deletesTheAccountFor,
  NOT_DELETED,
  PLAN_NOT_CLOSED,
  previewDeletionLink,
  READY_HEADING,
  takeFragmentToken,
  WHAT_DELETING_DOES,
  type DeadLink,
} from '../lib/accountDeletion'

// `/account-deletion` — the page an account's deletion link opens (CK-109).
// Frameless and outside RequireAuth, as /email-change is: the link is often
// opened on a device with no session, or another person's.
//
// The token rides the URL fragment, read ONCE and dropped from the address;
// it is held in this page's memory alone. The page PREVIEWS on opening,
// which changes nothing, and deletes ONLY on the press of Delete my account
// — never on a GET, never on its own opening, so a mail scanner that fetches
// the link deletes nothing. A 204 goes to /account-deleted, with the
// one-shot signal (lib/accountDeleted.ts, CK-76.1) only when this device is
// signed in as the account the link deletes, so that device ends signed out
// and a device signed in as someone else, or as nobody, stays as it was.

type Shown = { kind: 'checking' } | { kind: 'failed' } | { kind: 'ready'; email: string } | { kind: DeadLink }

export function AccountDeletion() {
  const { person } = useAuth()
  const navigate = useNavigate()
  const [token, setToken] = useState<string | null>(null)
  const [tokenRead, setTokenRead] = useState(false)
  const [shown, setShown] = useState<Shown>({ kind: 'checking' })
  const [previewKey, setPreviewKey] = useState(0)
  const [pressing, setPressing] = useState(false)
  const [pressError, setPressError] = useState<string | null>(null)

  // Read once: under StrictMode the effect runs twice, and the second run
  // must not find the address already emptied and lose the token.
  const fragmentTaken = useRef(false)
  const previewedFor = useRef<number | null>(null)
  const alive = useRef(true)
  const mainRef = useRef<HTMLElement>(null)
  const headingRef = useRef<HTMLHeadingElement>(null)
  const deleteRef = useRef<HTMLButtonElement>(null)
  const tryAgainRef = useRef<HTMLButtonElement>(null)
  const requestFocus = useFocusRequest(mainRef)

  useEffect(() => {
    alive.current = true
    return () => {
      alive.current = false
    }
  }, [])

  useEffect(() => {
    if (fragmentTaken.current) return
    fragmentTaken.current = true
    setToken(takeFragmentToken())
    setTokenRead(true)
  }, [])

  useEffect(() => {
    if (!tokenRead || previewedFor.current === previewKey) return
    previewedFor.current = previewKey
    if (token === null) {
      // No token, or a reload after the fragment went: nothing to ask.
      setShown({ kind: 'invalid' })
      requestFocus(headingRef)
      return
    }
    setShown({ kind: 'checking' })
    async function check(linkToken: string) {
      const outcome = await previewDeletionLink(linkToken)
      if (!alive.current) return
      if (outcome.status === 'failed') {
        setShown({ kind: 'failed' })
        requestFocus(tryAgainRef)
        return
      }
      setShown(outcome.status === 'ready' ? { kind: 'ready', email: outcome.email } : { kind: outcome.status })
      requestFocus(headingRef)
    }
    void check(token)
  }, [tokenRead, token, previewKey, requestFocus])

  async function handleDelete() {
    if (token === null || pressing || shown.kind !== 'ready') return
    const thisAccount = person !== null && person.email === shown.email
    setPressing(true)
    setPressError(null)
    const outcome = await confirmDeletion(token)
    if (!alive.current) return
    setPressing(false)
    if (outcome.status === 'deleted') {
      // Navigate, and ONLY navigate (CK-76.1): /account-deleted ends the
      // session once it has rendered, on the signal — sent only when this
      // device is signed in as the account just deleted.
      const state = thisAccount ? ACCOUNT_DELETED_SIGNAL : null
      navigate('/account-deleted', { replace: true, state })
      return
    }
    if (outcome.status === 'plan' || outcome.status === 'failed') {
      setPressError(outcome.status === 'plan' ? PLAN_NOT_CLOSED : NOT_DELETED)
      requestFocus(deleteRef)
      return
    }
    // A dead link: the page in that state, its heading taking focus.
    setShown({ kind: outcome.status })
    requestFocus(headingRef)
  }

  if (shown.kind === 'checking') {
    return (
      <main className="auth-screen" ref={mainRef}>
        <p>{CHECKING}</p>
      </main>
    )
  }

  if (shown.kind === 'failed') {
    return (
      <main className="auth-screen" ref={mainRef}>
        <p className="form-error" role="alert">
          {CHECK_FAILED}
        </p>
        <button ref={tryAgainRef} type="button" onClick={() => setPreviewKey((key) => key + 1)}>
          Try again
        </button>
      </main>
    )
  }

  if (shown.kind === 'ready') {
    return (
      <main className="auth-screen" ref={mainRef}>
        <h1 ref={headingRef} tabIndex={-1}>
          {READY_HEADING}
        </h1>
        <p>{deletesTheAccountFor(shown.email)}</p>
        <ul className="deletion-list">
          {WHAT_DELETING_DOES.map((line) => (
            <li key={line}>{line}</li>
          ))}
        </ul>
        <button
          ref={deleteRef}
          type="button"
          className="danger-button"
          disabled={pressing}
          onClick={() => void handleDelete()}
        >
          {pressing ? 'Deleting…' : 'Delete my account'}
        </button>
        {pressError !== null && (
          <p className="form-error" role="alert">
            {pressError}
          </p>
        )}
        <Link to="/">Keep my account</Link>
      </main>
    )
  }

  const dead = DEAD_LINK[shown.kind]
  return (
    <main className="auth-screen" ref={mainRef}>
      <h1 ref={headingRef} tabIndex={-1}>
        {dead.heading}
      </h1>
      <p>{dead.line}</p>
      <Link to="/">Back to sign in</Link>
    </main>
  )
}
