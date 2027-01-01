// /groups/join — the group link's landing (CK-79, Groups 3b;
// decisions/2026-10-23-joining-a-group-and-co-admins.md §2, §12). The link a
// member shares ends here with its token in the URL FRAGMENT. Deliberately
// NOT behind RequireAuth: a signed-out holder must see which group the link
// is for and how to ask to join.
//
// THE TOKEN: the fragment is consumed exactly once and stripped from the
// address bar and history (the AuthCallback discipline); a fresh token is
// parked across the sign-in round trip (lib/groupJoining.ts, CK-25's shape)
// and picked back up on the return leg, when there is no fragment. No token
// anywhere is the didn't-work screen, and no request is sent. The parked
// token is cleared at every terminal outcome — opened, already a member, a dead
// token.
//
// SIGNED OUT, A PREVIEW (`POST /group-links/preview`, unauthenticated — CK-25's
// reason): every dead token gets its own screen before anyone is pushed
// through a sign-in, and a live one names the group. Sign in parks this
// address as the sign-in return (lib/returnPath.ts) and goes to `/`; the
// callback brings them back here.
//
// SIGNED IN, IT IS OPENED AND NOTHING IS ASKED (CK-119.2, Steven 2027-01-01;
// his rule of 2026-10-27 kept: asking is a press, never an opening): the
// server remembers that this person opened the link, and they land on Groups,
// where its card waits with the picture, the description, Ask to join and Not
// now (components/WaitingInvitations.tsx). A member lands on the group.
import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useAuth } from '../auth/useAuth'
import { TermsScreen } from '../components/TermsScreen'
import { useFocusRequest } from '../components/useFocusRequest'
import {
  clearGroupLinkToken,
  consumeFragmentToken,
  JOIN_SIGNED_OUT_LINE,
  previewLink,
  readGroupLinkToken,
  storeGroupLinkToken,
  type LinkStatus,
} from '../lib/groupJoining'
import { invitationHeading, openInvitation, SIGN_IN_TO_SEE } from '../lib/myInvitations'
import { clearPendingSignIn } from '../lib/pendingSignIn'
import { parkReturnPath } from '../lib/returnPath'
import { termsPending } from '../lib/terms'

type Screen =
  | { status: 'working' }
  | { status: 'missing' }
  | { status: 'failed' }
  | { status: Exclude<LinkStatus, 'valid'> }
  | { status: 'signInNeeded'; groupName: string | null }

export function GroupJoin() {
  const { status: authStatus, person } = useAuth()
  // The terms first (CK-112): signed in with terms not current, the terms
  // screen stands in this landing's place, the parked token kept, and the
  // link is not opened until the person accepts them.
  const termsWait = termsPending(authStatus, person)
  const navigate = useNavigate()
  const [token, setToken] = useState<string | null>(null)
  const [fragmentConsumed, setFragmentConsumed] = useState(false)
  const [screen, setScreen] = useState<Screen>({ status: 'working' })
  // One call per auth state and try (StrictMode re-runs effects): the preview
  // while signed out, the opening once signed in.
  const startedFor = useRef<string | null>(null)
  const [attempt, setAttempt] = useState(0)
  const alive = useRef(true)
  // Focus after an answer (CK-96; the components doc's Focus after an
  // answer): one screen at a time, each with its <h1> in headingRef;
  // Try again's answer names where focus goes, and only from the body or
  // inside the page.
  const mainRef = useRef<HTMLElement>(null)
  const headingRef = useRef<HTMLHeadingElement>(null)
  const tryAgainRef = useRef<HTMLButtonElement>(null)
  const requestFocus = useFocusRequest(mainRef)
  // Try again was pressed: the call it starts hands focus over.
  const retryOwed = useRef(false)

  useEffect(() => {
    alive.current = true
    return () => {
      alive.current = false
    }
  }, [])

  useEffect(() => {
    const fromFragment = consumeFragmentToken()
    if (fromFragment) storeGroupLinkToken(fromFragment)
    setToken(fromFragment ?? readGroupLinkToken())
    setFragmentConsumed(true)
  }, [])

  useEffect(() => {
    const key = `${authStatus}:${attempt}`
    if (!fragmentConsumed || authStatus === 'loading' || termsWait || startedFor.current === key) return
    startedFor.current = key
    if (token === null) {
      setScreen({ status: 'missing' })
      return
    }
    const owed = retryOwed.current
    retryOwed.current = false
    const show = (next: Screen) => {
      setScreen(next)
      if (owed) requestFocus(next.status === 'failed' ? tryAgainRef : headingRef)
    }
    async function act(resolved: string) {
      if (authStatus === 'signedIn') {
        const opened = await openInvitation('group_link', resolved)
        if (!alive.current) return
        if (opened.status === 'failed') {
          show({ status: 'failed' })
          return
        }
        clearGroupLinkToken()
        if (opened.status === 'waiting') navigate('/groups', { replace: true })
        else if (opened.status === 'in') navigate(opened.path, { replace: true })
        else show({ status: opened.status === 'expired' || opened.status === 'revoked' ? opened.status : 'invalid' })
        return
      }
      const outcome = await previewLink(resolved)
      if (!alive.current) return
      if (!outcome.ok) {
        show({ status: 'failed' })
        return
      }
      if (outcome.status === 'valid') {
        show({ status: 'signInNeeded', groupName: outcome.groupName })
        return
      }
      // A dead token is spent for good: unpark it.
      clearGroupLinkToken()
      show({ status: outcome.status })
    }
    void act(token)
  }, [fragmentConsumed, token, authStatus, attempt, navigate, requestFocus, termsWait])

  if (termsWait) return <TermsScreen />

  if (screen.status === 'working') {
    return (
      <main className="auth-screen" ref={mainRef}>
        <p>Checking the link…</p>
      </main>
    )
  }

  if (screen.status === 'signInNeeded') {
    return (
      <main className="auth-screen" ref={mainRef}>
        <h1 ref={headingRef} tabIndex={-1}>
          {invitationHeading({ kind: 'group_link', name: screen.groupName ?? 'a group' })}
        </h1>
        <p>{JOIN_SIGNED_OUT_LINE}</p>
        {/* The press clears an older request still waiting (lib/pendingSignIn.ts),
            so `/` draws the form and not that request's card. */}
        <Link
          to="/"
          onClick={() => {
            parkReturnPath('/groups/join')
            clearPendingSignIn()
          }}
        >
          {SIGN_IN_TO_SEE}
        </Link>
      </main>
    )
  }

  if (screen.status === 'expired') {
    return (
      <main className="auth-screen" ref={mainRef}>
        <h1 ref={headingRef} tabIndex={-1}>This link has expired</h1>
        <p>Group links last 7 days. Ask someone in the group for the current one.</p>
      </main>
    )
  }

  if (screen.status === 'revoked') {
    return (
      <main className="auth-screen" ref={mainRef}>
        <h1 ref={headingRef} tabIndex={-1}>This link has been turned off</h1>
        <p>Ask someone in the group for the current link.</p>
      </main>
    )
  }

  if (screen.status === 'failed') {
    return (
      <main className="auth-screen" ref={mainRef}>
        <h1 ref={headingRef} tabIndex={-1}>Something went wrong</h1>
        <p className="form-error" role="alert">
          The link couldn't be checked just now.
        </p>
        <button
          ref={tryAgainRef}
          type="button"
          onClick={() => {
            retryOwed.current = true
            setScreen({ status: 'working' })
            setAttempt((n) => n + 1)
          }}
        >
          Try again
        </button>
      </main>
    )
  }

  // missing and invalid: the link never resolved to a group at all.
  return (
    <main className="auth-screen" ref={mainRef}>
      <h1 ref={headingRef} tabIndex={-1}>That link didn't work</h1>
      <p>The link looks incomplete or isn't valid. Ask someone in the group to send it again.</p>
    </main>
  )
}
