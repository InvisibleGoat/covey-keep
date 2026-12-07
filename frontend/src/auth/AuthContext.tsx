import { useCallback, useEffect, useState, type ReactNode } from 'react'
import { authFetch } from '../lib/api'
import { clearReturnPath } from '../lib/returnPath'
import { clearToken, getToken, setToken, subscribe } from '../lib/session'
import { detectTimeZone } from '../lib/timezone'
import { AuthContext, type AuthStatus, type Person } from './context'
import { mergeProfile, type ProfileAnswer } from './profile'

// Dedupes the first-sign-in timezone capture when React runs effects twice in
// development (StrictMode). Not a "once ever" latch: a failed attempt may
// retry on a later sign-in, and a different account signing in still gets one.
let timezoneCaptureInFlight = false

export function AuthProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<AuthStatus>(() => (getToken() ? 'loading' : 'signedOut'))
  const [person, setPerson] = useState<Person | null>(null)
  // The sign-in return (CK-79): null until the auth state first settles,
  // then true if it settled signed out, and false — for the rest of the page
  // load — the moment it is ever signed in. Derived during render (React's
  // "information from previous renders" pattern), so the guard reads the
  // fact in the same render that turns a visitor away. A sign-out or a 401
  // after a signed-in state leaves it false: nothing parks.
  const [signedOutSinceLoad, setSignedOutSinceLoad] = useState<boolean | null>(() =>
    getToken() ? null : true,
  )
  if (status === 'signedIn' && signedOutSinceLoad !== false) setSignedOutSinceLoad(false)
  else if (status === 'signedOut' && signedOutSinceLoad === null) setSignedOutSinceLoad(true)

  const captureTimeZone = useCallback(async (loaded: Person) => {
    // Silent first-sign-in capture (CK-7). Browsers know the person's own
    // zone and every calendar product records it — but it is still a write
    // the user didn't ask for, so: only when nothing is set (a chosen value
    // is NEVER overwritten — the null check is the whole rule), and the
    // settings screen shows the result plainly so it stays correctable.
    if (loaded.timezone !== null || timezoneCaptureInFlight) return
    const detected = detectTimeZone()
    if (!detected) return
    timezoneCaptureInFlight = true
    try {
      const response = await authFetch('/me/profile', {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ timezone: detected }),
      })
      // The answer is the profile alone, laid over the person held now, so
      // nothing else /auth/me carried is dropped (CK-111's fix-up).
      if (response.ok) {
        const answer = (await response.json()) as ProfileAnswer
        setPerson((held) => mergeProfile(held, answer))
      }
      // Failure (including a zone the server doesn't recognize) is silent:
      // capture is best-effort and /settings remains the explicit path.
    } catch {
      // API unreachable — same story.
    } finally {
      timezoneCaptureInFlight = false
    }
  }, [])

  const loadPerson = useCallback(async () => {
    try {
      const response = await authFetch('/auth/me')
      if (response.ok) {
        const loaded = (await response.json()) as Person
        setPerson(loaded)
        setStatus('signedIn')
        void captureTimeZone(loaded)
      } else if (response.status === 401) {
        // authFetch already cleared the token; state follows the server.
        setPerson(null)
        setStatus('signedOut')
      } else {
        // API trouble is not a revocation — stay signed in without a profile.
        setPerson(null)
        setStatus('signedIn')
      }
    } catch {
      setPerson(null)
      setStatus(getToken() ? 'signedIn' : 'signedOut')
    }
  }, [captureTimeZone])

  useEffect(() => {
    if (getToken()) void loadPerson()
    // Only the server may end a session (401 → cleared token); mirror that here.
    return subscribe(() => {
      if (!getToken()) {
        setPerson(null)
        setStatus('signedOut')
      }
    })
  }, [loadPerson])

  const signIn = useCallback(
    (token: string) => {
      setToken(token)
      setStatus('loading')
      void loadPerson()
    },
    [loadPerson],
  )

  const signOut = useCallback(async () => {
    try {
      await authFetch('/auth/logout', { method: 'POST' })
    } catch {
      // Best effort — the local session ends regardless.
    }
    // A sign-out hands nothing on (CK-79): whatever was parked for a sign-in
    // return goes with the session, so the next person to sign in on this
    // device lands on Groups (Home until CK-82), never on a page the last
    // one meant to open.
    clearReturnPath()
    clearToken()
    setPerson(null)
    setStatus('signedOut')
  }, [])

  const updatePerson = useCallback(
    (next: Person | ((held: Person | null) => Person | null)) => setPerson(next),
    [],
  )

  return (
    <AuthContext.Provider
      value={{
        status,
        person,
        signedOutSinceLoad: signedOutSinceLoad === true,
        signIn,
        signOut,
        updatePerson,
      }}
    >
      {children}
    </AuthContext.Provider>
  )
}
