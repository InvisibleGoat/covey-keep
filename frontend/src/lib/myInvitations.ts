// The invitations waiting for the signed-in person (CK-119.1; CK-119.2): look
// first, then join. Every link into a group or a gathering ends on Groups with
// a card for what it was, and nothing is accepted or asked without a press.
// Found by the account's own address, or by the group's link they opened,
// because a link's token stays in the browser that opened it and a sign-in
// often finishes in another. Nothing is stored on the device.
import { authFetch } from './api'
import { CHANGE_FAILED_LINE, JOIN_RATE_LIMITED } from './groupJoining'
import { networkErrors } from './formErrors'
import type { CoverBody, CoverSubject } from './covers'

// An emailed invitation to a group or a gathering; a group's shared link they
// opened and haven't asked through; and one they have, waiting for a yes.
const KINDS = ['group', 'gathering', 'group_link', 'join_request'] as const
export type WaitingKind = (typeof KINDS)[number]

export interface WaitingInvitation {
  id: string
  kind: WaitingKind
  // The group's name, or the gathering's title.
  name: string
  // The group's description, or null. An API from before CK-119.2 sends
  // neither this nor the picture.
  description?: string | null
  cover?: CoverBody | null
  // Null once the inviter's account is gone, and for a link.
  invited_by: string | null
}

export const ACCEPT = 'Accept'
export const ACCEPTING = 'Accepting…'
export const ASK = 'Ask to join'
export const ASKING = 'Asking…'
export const NOT_NOW = 'Not now'
export const TRY_AGAIN = 'Try again'
export const READ_FAILED = "Your invitations couldn't be loaded just now."
export const SIGN_IN_TO_SEE = 'Sign in to see the invitation'
export const SIGN_IN_LINE =
  'Sign in, or create your account, to see the invitation. You only join if you accept it.'
export const EXPIRED_LINE =
  'This invitation has expired. Ask the person who invited you to send a fresh one.'
export const INACTIVE_LINE =
  'This invitation is no longer active. Ask the person who invited you to send a fresh one.'
export const LINK_EXPIRED_LINE = 'This link has expired. Ask someone in the group for the current one.'
export const LINK_INACTIVE_LINE =
  'This link has been turned off. Ask someone in the group for the current one.'

export function invitationHeading({ kind, name }: Pick<WaitingInvitation, 'kind' | 'name'>): string {
  if (kind === 'join_request') return `You've asked to join ${name}`
  return kind === 'gathering' ? `You're invited to ${name}` : `You're invited to join ${name}`
}

export function invitedByLine({ invited_by: by }: WaitingInvitation): string | null {
  return by === null ? null : `${by} invited you.`
}

export function pictureOf({ kind }: WaitingInvitation): CoverSubject {
  return `invitation/${kind}`
}

// None waiting, from an API that has no such route yet too; null where the
// read failed, which is said, because a link's landing sends people here.
export async function readMyInvitations(): Promise<WaitingInvitation[] | null> {
  try {
    const response = await authFetch('/me/invitations')
    if (response.status === 404) return []
    if (!response.ok) return null
    const body = (await response.json()) as { invitations?: unknown }
    if (!Array.isArray(body.invitations)) return []
    return (body.invitations as WaitingInvitation[]).filter((one) => KINDS.includes(one.kind))
  } catch {
    return null
  }
}

// --- a link opened ------------------------------------------------------------------

// `waiting`: its card is on Groups. `in`: they are there already, and where.
// `other_address`: sent to another address than this account's (CK-101), and
// to what. Otherwise a dead link, or no answer.
export type Opened =
  | { status: 'waiting' }
  | { status: 'in'; path: string }
  | { status: 'other_address'; name: string }
  | { status: 'expired' | 'used' | 'revoked' | 'invalid' | 'failed' }

// Opening accepts nothing and asks nothing.
export async function openInvitation(
  kind: Exclude<WaitingKind, 'join_request'>,
  token: string,
): Promise<Opened> {
  try {
    const response = await authFetch('/me/invitations/open', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ kind, token }),
    })
    if (!response.ok) return { status: 'failed' }
    const { status, id, name } = (await response.json()) as {
      status: string
      id: string | null
      name: string | null
    }
    if (status === 'waiting') return { status }
    if (status === 'already_accepted' && id) {
      return { status: 'in', path: `/${kind === 'gathering' ? 'gatherings' : 'groups'}/${id}` }
    }
    if (status === 'other_address' && name) return { status, name }
    return {
      status: status === 'expired' || status === 'used' || status === 'revoked' ? status : 'invalid',
    }
  } catch {
    return { status: 'failed' }
  }
}

// --- the presses on a card ------------------------------------------------------------

// Where a press came to: in, and where; asked, and waiting; over, and why; or
// nothing changed, and why.
export type PressOutcome =
  | { status: 'in'; path: string }
  | { status: 'asked' }
  | { status: 'over'; line: string }
  | { status: 'failed'; line: string }

// Accept an emailed invitation, or ask to join through a group's link.
export async function pressInvitation({ kind, id }: WaitingInvitation): Promise<PressOutcome> {
  const link = kind === 'group_link'
  const over = (expired: boolean): PressOutcome => ({
    status: 'over',
    line: link
      ? expired
        ? LINK_EXPIRED_LINE
        : LINK_INACTIVE_LINE
      : expired
        ? EXPIRED_LINE
        : INACTIVE_LINE,
  })
  try {
    const response = await authFetch(`/me/invitations/${kind}/${id}/${link ? 'ask' : 'accept'}`, {
      method: 'POST',
    })
    if (response.status === 404) return over(false)
    if (response.status === 429) return { status: 'failed', line: JOIN_RATE_LIMITED }
    if (!response.ok) return { status: 'failed', line: CHANGE_FAILED_LINE }
    const body = (await response.json()) as {
      status: string
      group_id?: string | null
      gathering_id?: string | null
    }
    if (body.status === 'requested' || body.status === 'pending') return { status: 'asked' }
    const target = kind === 'gathering' ? body.gathering_id : body.group_id
    if (target) {
      return { status: 'in', path: `/${kind === 'gathering' ? 'gatherings' : 'groups'}/${target}` }
    }
    return over(body.status === 'expired')
  } catch {
    return { status: 'failed', line: networkErrors().form[0] }
  }
}

// Not now, on a link's card: it goes, and nobody is told. Null is done.
export async function putLinkAway(id: string): Promise<string | null> {
  try {
    const response = await authFetch(`/me/invitations/group_link/${id}`, { method: 'DELETE' })
    return response.ok || response.status === 404 ? null : CHANGE_FAILED_LINE
  } catch {
    return networkErrors().form[0]
  }
}
