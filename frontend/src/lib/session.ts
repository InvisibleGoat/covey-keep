// Browser session storage. localStorage is deliberate: the session must
// survive a browser restart (the trusted-device promise — 90 days, sliding,
// capped at a year since CK-9). An httpOnly cookie was not viable while the
// frontend (*.netlify.app) and API (*.onrender.com) were cross-site; on
// production the two share a site (app.coveykeep.com, api.coveykeep.com),
// and the cookie decision was re-taken at the cutover (CK-113) and answered
// "not yet" for the family launch — re-taken, the cookie by default, before
// public beta (decisions/2026-08-20-browser-session-storage.md §3 in the
// docs root). The dev deploy stays cross-site.

const STORAGE_KEY = 'covey-keep:session-token'

type Listener = () => void

const listeners = new Set<Listener>()

function notify(): void {
  for (const listener of listeners) listener()
}

export function getToken(): string | null {
  try {
    return localStorage.getItem(STORAGE_KEY)
  } catch {
    return null
  }
}

export function setToken(token: string): void {
  try {
    localStorage.setItem(STORAGE_KEY, token)
  } catch {
    // Storage unavailable (private mode): the session lasts until the tab closes.
  }
  notify()
}

export function clearToken(): void {
  try {
    localStorage.removeItem(STORAGE_KEY)
  } catch {
    // Nothing stored to clear.
  }
  notify()
}

export function subscribe(listener: Listener): () => void {
  listeners.add(listener)
  return () => {
    listeners.delete(listener)
  }
}
