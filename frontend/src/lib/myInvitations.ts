// The invitations waiting for the signed-in person (CK-119.1), found by the
// account's own address: an invitation's link keeps its token in the browser
// that opened it, so a sign-in that finishes in another browser would lose it.
// The read changes nothing; accepting is always a press. Nothing is stored.
import { authFetch } from './api'

export interface WaitingInvitation {
  id: string
  kind: 'group' | 'gathering'
  // The group's name, or the gathering's title.
  name: string
  // Null once the inviter's account is gone.
  invited_by: string | null
}

export const ACCEPT = 'Accept'
export const ACCEPTING = 'Accepting…'
export const EXPIRED_LINE =
  'This invitation has expired. Ask the person who invited you to send a fresh one.'
export const INACTIVE_LINE =
  'This invitation is no longer active. Ask the person who invited you to send a fresh one.'

export function invitationHeading({ kind, name }: WaitingInvitation): string {
  return kind === 'group' ? `You're invited to join ${name}` : `You're invited to ${name}`
}

export function invitedByLine({ invited_by: by }: WaitingInvitation): string | null {
  return by === null ? null : `${by} invited you.`
}

// Whatever goes wrong reads as none waiting: the emailed link still works, and
// an API from before this answers a 404.
export async function readMyInvitations(): Promise<WaitingInvitation[]> {
  try {
    const response = await authFetch('/me/invitations')
    if (!response.ok) return []
    const body = (await response.json()) as { invitations?: unknown }
    if (!Array.isArray(body.invitations)) return []
    return (body.invitations as WaitingInvitation[]).filter(
      (one) => one.kind === 'group' || one.kind === 'gathering',
    )
  } catch {
    return []
  }
}

export type AcceptOutcome =
  | { status: 'in'; path: string }
  | { status: 'expired' | 'inactive' | 'failed' | 'unreachable' }

export async function acceptMyInvitation({ kind, id }: WaitingInvitation): Promise<AcceptOutcome> {
  try {
    const response = await authFetch(`/me/invitations/${kind}/${id}/accept`, { method: 'POST' })
    if (response.status === 404) return { status: 'inactive' }
    if (!response.ok) return { status: 'failed' }
    const body = (await response.json()) as {
      status: string
      group_id?: string | null
      gathering_id?: string | null
    }
    const target = kind === 'group' ? body.group_id : body.gathering_id
    if (target) return { status: 'in', path: `/${kind}s/${target}` }
    return { status: body.status === 'expired' ? 'expired' : 'inactive' }
  } catch {
    return { status: 'unreachable' }
  }
}
