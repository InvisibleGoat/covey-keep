// A group's chat's past messages, opened to every member or not (CK-116 — the
// surface for the group's `chat_history_open`). lib/outsideInvitations.ts is
// the model: one call answering a stable code, never the server's wording,
// and every line of copy here, the approved words (Steven, 2026-12-24) as
// written.
//
// THE BODY DECIDES. The setting is the group body's own; who may change it is
// the admin alone, through `groupRoleFlags`, and the server asks again on the
// call. `historyCard` is the one read of both: no card for anyone else, and
// none where an older API answers without the setting.
import { authFetch } from './api'
import { groupRoleFlags, type Group } from './groups'
import { CHANGE_FAILED, NOT_ALLOWED, NOT_NOW, REFRESH } from './outsideInvitations'

// The house's lines for a setting, one copy.
export { CHANGE_FAILED, NOT_ALLOWED, NOT_NOW, REFRESH }

export function historyCard(group: Group): { open: boolean } | null {
  const { chat_history_open: open, caller_role: role } = group
  return typeof open === 'boolean' && groupRoleFlags(role).isAdmin ? { open } : null
}

export type HistoryOutcome =
  | { ok: true; group: Group }
  // `not_found` for the 404 (the setting isn't the caller's to change any
  // more), `unreachable` for a network failure, `failed` for anything else.
  | { ok: false; code: 'not_found' | 'unreachable' | 'failed' }

// Open or close them: one PUT with exactly `{"on": true|false}`, the 200 the
// group's body, which replaces the one the page holds.
export async function setChatHistory(groupId: string, on: boolean): Promise<HistoryOutcome> {
  try {
    const response = await authFetch(`/groups/${groupId}/chat-history`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ on }),
    })
    if (!response.ok) return { ok: false, code: response.status === 404 ? 'not_found' : 'failed' }
    return { ok: true, group: (await response.json()) as Group }
  } catch {
    return { ok: false, code: 'unreachable' }
  }
}

export const PAST_MESSAGES = 'Past messages'
export const SWITCH_LABEL = 'Let everyone read past messages'
export const CLOSED_HINT = 'New members see the chat from the day they join.'
export function openHint(group: string): string {
  return `Everyone in ${group} can read its whole chat, from the first message.`
}

// Opening them, a second step.
export function openSentence(group: string): string {
  return `Everyone in ${group}, and anyone who joins later, will be able to read every message in its chat, including ones sent before today. The chat will say you opened it.`
}
export const OPEN_PAST_MESSAGES = 'Open past messages'
