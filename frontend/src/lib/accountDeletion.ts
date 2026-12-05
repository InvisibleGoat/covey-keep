// Deleting an account takes a link from its email (CK-109; the content-
// removal record §5.1 item 2). Settings' card asks for the link and deletes
// nothing; the link opens /account-deletion with its token in the URL
// FRAGMENT, which the page reads once and drops from the address, and the
// account is deleted only when the person presses Delete my account there.
//
// The token lives in the page's memory alone: never stored, logged or put in
// an address, and sent nowhere but the two POST bodies below — unauthenticated,
// because the link is often opened on a device with no session, and the token
// is the authorization.
//
// THE WORDS: Steven's, 2026-12-04 (Q3).
import { apiFetch, authFetch } from './api'

// --- Settings' card ------------------------------------------------------------------

export const CARD_EXPLAINER =
  'Your account and your name are removed. Your photos and everything else you added stay with the gatherings you gave them to. This cannot be undone.'

// Download first (CK-110; Q1): the card's line after the explainer, and its
// link to Your gatherings, where each gathering's Photos has Select. Nothing
// downloads across gatherings.
export const DOWNLOAD_FIRST = "To keep copies of any photos, download them first: open a gathering's Photos and choose Select."
export const GO_TO_GATHERINGS = 'Go to your gatherings'

export function whereTheLinkGoes(email: string): string {
  return `To make sure it's you, we'll email a link to ${email}. Your account is deleted only when you open it and confirm.`
}

export function linkSent(email: string): string {
  return `We sent a link to ${email}. Open it to delete your account. It works for an hour.`
}

export const TOO_MANY_LINKS = "You've asked for several links just now. Try again in a few minutes."
export const LINK_NOT_SENT = 'Something went wrong. Nothing was sent — try again.'

export type AskOutcome = 'sent' | 'too_many' | 'failed'

// The ask: a live session, no body. A 202 is the only success.
export async function askForDeletionLink(): Promise<AskOutcome> {
  try {
    const response = await authFetch('/me/account-deletion', { method: 'POST' })
    if (response.status === 202) return 'sent'
    if (response.status === 429) return 'too_many'
    return 'failed'
  } catch {
    return 'failed'
  }
}

// --- the link's page -----------------------------------------------------------------

export const CHECKING = 'Checking your link…'
export const CHECK_FAILED = "The link couldn't be checked just now."
export const READY_HEADING = 'Delete your account?'

export function deletesTheAccountFor(email: string): string {
  return `This deletes the account for ${email}.`
}

export const WHAT_DELETING_DOES = [
  "Your email address and your name are removed, and you're signed out everywhere.",
  'Your photos, messages and answers stay in their groups and gatherings, under "a former member".',
  'To keep copies of any photos, download them before you delete.',
  'This cannot be undone.',
] as const

export const PLAN_NOT_CLOSED = "Your plan couldn't be closed just now, so nothing was deleted. Try again in a moment."
export const NOT_DELETED = 'Something went wrong. Nothing was deleted — try again.'

export type DeadLink = 'used' | 'expired' | 'invalid'

export const DEAD_LINK: Record<DeadLink, { heading: string; line: string }> = {
  used: {
    heading: 'This account is already deleted',
    line: 'Signing up again starts a fresh account, not a way back into this one.',
  },
  expired: {
    heading: 'This link has run out',
    line: 'Nothing was deleted. To delete your account, sign in and ask for a new link in Settings.',
  },
  invalid: {
    heading: "This link doesn't work",
    line: 'Nothing was deleted. Open the link in your email again, or sign in and ask for a new one in Settings.',
  },
}

function isDeadLink(value: unknown): value is DeadLink {
  return value === 'used' || value === 'expired' || value === 'invalid'
}

// The fragment's token, read once, and the fragment dropped from the
// address so a reload, a copied address or the history holds none. Only
// the fragment: a token in the query is never read.
export function takeFragmentToken(): string | null {
  const fragment = new URLSearchParams(window.location.hash.replace(/^#/, ''))
  const token = fragment.get('token')
  // The router's own entry state is kept, so Back and Forward still work.
  if (window.location.hash) history.replaceState(history.state, '', window.location.pathname)
  return token || null
}

function postToken(token: string): RequestInit {
  return {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ token }),
  }
}

export type PreviewOutcome = { status: 'ready'; email: string } | { status: DeadLink } | { status: 'failed' }

// Reads the link and changes nothing.
export async function previewDeletionLink(token: string): Promise<PreviewOutcome> {
  try {
    const response = await apiFetch('/auth/account-deletion/preview', postToken(token))
    if (!response.ok) return { status: 'failed' }
    const body = (await response.json()) as { status?: unknown; email?: unknown }
    if (body.status === 'ready' && typeof body.email === 'string') return { status: 'ready', email: body.email }
    if (isDeadLink(body.status)) return { status: body.status }
    return { status: 'failed' }
  } catch {
    return { status: 'failed' }
  }
}

export type ConfirmOutcome = { status: 'deleted' } | { status: DeadLink } | { status: 'plan' } | { status: 'failed' }

// The press: the one call that deletes an account.
export async function confirmDeletion(token: string): Promise<ConfirmOutcome> {
  try {
    const response = await apiFetch('/auth/account-deletion/confirm', postToken(token))
    if (response.status === 204) return { status: 'deleted' }
    if (response.status === 409 || response.status === 503) {
      const body = (await response.json().catch(() => null)) as { detail?: { code?: unknown } } | null
      const code = body?.detail?.code
      if (response.status === 409 && isDeadLink(code)) return { status: code }
      if (response.status === 503 && code === 'billing_unavailable') return { status: 'plan' }
    }
    return { status: 'failed' }
  } catch {
    return { status: 'failed' }
  }
}
