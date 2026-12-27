import { createContext } from 'react'

export interface Person {
  id: string
  display_name: string
  email: string
  // IANA zone name (e.g. America/Chicago); null until captured on first
  // sign-in or set in /settings. Every gathering time renders through this.
  timezone: string | null
  // The caller's own account id, from /auth/me (CK-20). No gate reads it
  // since CK-69: a role comes from the body's `caller_role` (roleFlags,
  // groupRoleFlags), and no surface compares account ids.
  account_id: string
  // Whether this deploy offers plans (CK-111): true exactly when the API's
  // BILLING_MODE is stripe. About the deploy, not the person. Read only
  // through lib/billing.ts::plansOffered, which fails closed: anything but
  // exactly `true` — an old API that sends none included — hides every plan
  // screen.
  plans_offered?: boolean
  // Whether the person has accepted the current terms (CK-112). Exactly
  // `false` shows the terms screen in place of every signed-in page
  // (lib/terms.ts::termsPending); a body without it — an old API, during the
  // deploy window — shows none, because the server is the gate.
  terms_current?: boolean
  // Whether this deploy sends alerts (CK-119): about the deploy, not the
  // person. Read only through lib/alerts.ts::alertsOffered, which fails closed.
  alerts_offered?: boolean
}

export type AuthStatus = 'loading' | 'signedOut' | 'signedIn'

export interface AuthState {
  status: AuthStatus
  person: Person | null
  // The sign-in return's one fact (CK-79): true while THIS PAGE LOAD has
  // been signed out since its auth state first settled and has never been
  // signed in — the only time `RequireAuth` parks the page it turns away. A
  // visitor who arrives without a session, or whose stored session fails
  // its first check, is a signed-out visit; a sign-out, or a 401 that ends a
  // session this page load held, is not, so the next person to sign in on a
  // shared device never lands on the last one's page. Optional so a
  // hand-built context (a test's) parks nothing; `AuthProvider` always sets
  // it.
  signedOutSinceLoad?: boolean
  signIn: (token: string) => void
  signOut: () => Promise<void>
  // A whole person from /auth/me puts it in place (You's Try again, an email
  // change's outcome); a function is given the person held now and returns
  // the next, as a profile save's answer does through auth/profile.ts's
  // mergeProfile (CK-111's fix-up), so an edit shows everywhere at once with
  // nothing /auth/me carried dropped.
  updatePerson: (next: Person | ((held: Person | null) => Person | null)) => void
}

export const AuthContext = createContext<AuthState | null>(null)
