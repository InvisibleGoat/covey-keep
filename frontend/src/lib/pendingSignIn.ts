// The sign-in a person has asked for and not finished (CK-115). A phone often
// reloads a page after a trip to the mail app, and *Check your email* lived in
// the page's own state, so the reload lost the one place a code can be typed.
// This keeps what the card needs to come back: the request's id, which a code
// is tried against, and when it was asked for.
//
// WHAT IS STORED: exactly `{ requestId, sentAt }` under one key — never the
// address, and never a code, which lives in its field alone.
//
// FRESH MEANS SENT WITHIN PENDING_SIGN_IN_TTL — 15 minutes, as long as the
// code and its link work. A time from the future (a clock moved back) reads as
// stale, the safe direction: the form is drawn.
//
// WHO CLEARS IT is the callers' rule: a sign-in of any kind
// (`AuthProvider.signIn`), *Use a different address*, an answer that says the
// code has expired or was used (`routes/SignIn.tsx`), and the press on an
// invitation's or the group link's sign-in link (`routes/GroupJoin.tsx`,
// `routes/GroupInvitationAccept.tsx`, `routes/InvitationAccept.tsx`) — the
// press, never the landing's opening: an older request may have been sent the
// invite-only note, which has no code, and carried no group link, while one
// asked for from the landing keeps its card until then. Reading is pure, so a
// render may do it; `dropStalePendingSignIn` removes what a read refuses.
//
// Storage unavailable (private mode) means nothing is kept, and a reload draws
// the form, as it did before CK-115.

export const PENDING_SIGN_IN_KEY = 'covey-keep:pending-sign-in'

// 15 minutes, in milliseconds.
export const PENDING_SIGN_IN_TTL = 15 * 60 * 1000

const REQUEST_ID = /^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i

// The shape of the server's `request_id`; anything else is no id.
export function isRequestId(value: unknown): value is string {
  return typeof value === 'string' && REQUEST_ID.test(value)
}

export function storePendingSignIn(requestId: string, now: number = Date.now()): void {
  try {
    localStorage.setItem(PENDING_SIGN_IN_KEY, JSON.stringify({ requestId, sentAt: now }))
  } catch {
    // Storage unavailable: a reload draws the form.
  }
}

// The request's id, only while it is well formed and fresh; otherwise null.
export function readPendingSignIn(now: number = Date.now()): string | null {
  let stored: unknown
  try {
    stored = JSON.parse(localStorage.getItem(PENDING_SIGN_IN_KEY) ?? 'null')
  } catch {
    return null
  }
  if (stored === null || typeof stored !== 'object') return null
  const { requestId, sentAt } = stored as { requestId?: unknown; sentAt?: unknown }
  if (typeof sentAt !== 'number' || !Number.isFinite(sentAt)) return null
  const age = now - sentAt
  if (age < 0 || age > PENDING_SIGN_IN_TTL) return null
  return isRequestId(requestId) ? requestId : null
}

export function clearPendingSignIn(): void {
  try {
    localStorage.removeItem(PENDING_SIGN_IN_KEY)
  } catch {
    // Nothing stored to clear.
  }
}

// Removes a stored value no read would honour, so nothing stale is left behind.
export function dropStalePendingSignIn(now: number = Date.now()): void {
  if (readPendingSignIn(now) === null) clearPendingSignIn()
}
