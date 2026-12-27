// The chat (CK-103 — the surface for CK-102's backend;
// decisions/2026-11-21-the-chat-who-reads-it-and-what-it-keeps.md §2, §4, §6,
// §7, §9, §10). Shapes mirror backend/app/api/chat.py's answers exactly — see
// reference/backend/api-reference.md, the Chat router. lib/outsideInvitations.ts
// is the model: calls answering an outcome, never the server's wording, and
// every line of copy here, the approved words as written.
//
// THE ANSWER DECIDES. Who runs the chat is `may_moderate`, on each answer;
// whether a removed message is drawn at all is whether the server sent one;
// nothing here compares roles or account ids.
//
// THE MERGE is one pure function over a map by id (`mergeChat`): the server's
// order, an id that left never coming back, a held message never replaced by a
// live copy of itself, and a check never adding something older than what is
// loaded.
//
// A GROUP'S CHAT IS ITS TIMELINE (CK-117): beside its own, the messages of
// every place of the group whose chat the reader can read, each saying which
// (`place`); a hidden place's as a link, with no words, no writer and no
// reaction in the answer. Whether one can be removed is said for each item.
// How they and the photos stand together is lib/timeline.ts's.
//
// NOTHING IS STORED ON THE DEVICE and nothing is logged: no words, no name and
// no chat's id leave the page's own memory.
import { authFetch } from './api'
import { formatDay, formatDayWithYear, formatTime, instantToWallClock } from './datetime'
import { networkErrors } from './formErrors'
import type { GatheringWithOccurrences } from './gatherings'
import { memberCountLabel } from './groups'
import { REVOKE_REFUSED } from './invitations'
import { binDaysLeft } from './media'
import { possessive } from './possessive'
import { safeHttpUrl } from './url'

// --- types --------------------------------------------------------------------

export type ChatPlace = { kind: 'group' | 'gathering'; id: string }

export function placeKey(place: ChatPlace): string {
  return `${place.kind}:${place.id}`
}

// A removed message, for the people who run the chat alone: when, by whom,
// whether its writer deleted it, and whether the remover is the caller.
// `by_self` is optional because an older API answers without it (CK-103's
// deploy window).
export interface HeldBody {
  at: string
  by: string
  by_writer: boolean
  by_self?: boolean
}

export interface ChatItem {
  id: string
  kind: string
  created_at: string
  author: { display_name: string; is_self: boolean }
  body: string | null
  removed: HeldBody | null
  // CK-104: a live message's reactions by kind, in the server's order; the
  // count null in a memorial's chat. Absent from a line, a held message and
  // an older API's answer — and then no chip and no React is drawn.
  reactions?: Reaction[] | null
  // CK-117, each optional because an older API answers without it. The place
  // of the group this is from, null for the chat's own; whether the caller may
  // take it out; and on a link, whether it is new to them in its own chat and
  // whether its place is hidden from anyone now, as every link's once was.
  place?: ItemPlace | null
  may_remove?: boolean
  new?: boolean
  hidden_now?: boolean
}

// A chat with a door of its own that belongs to a group: today a gathering's.
export interface ItemPlace {
  id: string
  name: string
}

// What every read says beside its items since CK-117: an opaque word for the
// places of the group the caller can read and which of them are hidden, null
// in a place's own chat; how the group's chat shows this place, for its
// members alone; and an opaque word for the photos beside the messages.
export interface ChatSaid {
  view?: string | null
  main_chat?: 'full' | 'link' | null
  photos?: string
}

// The seven kinds, Like first and then the server's own order.
export const REACTION_KINDS = ['like', 'heart', 'laugh', 'surprise', 'sad', 'thumbs_up', 'celebrate'] as const
export type ReactionKind = (typeof REACTION_KINDS)[number]

export interface Reaction {
  kind: ReactionKind
  count: number | null
  mine: boolean
}

// Who left each kind on one message, names alone.
export interface WhoReacted {
  reactions: { kind: ReactionKind; names: string[] }[]
}

// The first read, each page back and each page on, oldest first. `newer`,
// `first_unread`, `unread` and `typing` are CK-104's, and optional because an
// older API answers without them.
export interface ChatPage extends ChatSaid {
  items: ChatItem[]
  // The message asked for, where the page was opened at one (CK-117).
  at?: string | null
  older: string | null
  newer?: string | null
  // A message's or a photo's, and where it stands.
  first_unread?: string | null
  first_unread_at?: string | null
  unread?: number | string | null
  // Whether any message, and any photo, is new, with a reading place here or
  // without; and the newest photo shown, whose author is null where it is a
  // hidden place's (CK-118).
  new_messages?: boolean
  new_photos?: boolean
  newest_photo?: { at: string; author: ChatItem['author'] | null } | null
  typing?: string[]
  as_of: string
  may_moderate: boolean
}

// A check: what is new or changed since, and the ids that left.
export interface ChatChanges extends ChatSaid {
  items: ChatItem[]
  removed: string[]
  truncated: boolean
  typing?: string[]
  as_of: string
  may_moderate: boolean
}

// --- the checks' pace ----------------------------------------------------------

// Two seconds after an answer, five after one that failed; never two at once.
export const CHAT_POLL_MS = 2000
export const CHAT_RETRY_MS = 5000
// CK-105: a check says its person is typing while the box's words changed in
// the last four seconds; a reading place is sent at most once a second; a
// held message stays thirty days past its removal (REMOVED_BIN).
export const TYPING_FRESH_MS = 4000
export const MARK_GAP_MS = 1000
export const CHAT_HOLD_MS = 30 * 86_400_000

// --- the merge -----------------------------------------------------------------

export type Position = { created_at: string; id: string }

export interface ChatList {
  byId: ReadonlyMap<string, ChatItem>
  // The ids that have left: no later answer brings one back.
  left: ReadonlySet<string>
  // The cursor for the page before, while there is one.
  older: string | null
  // Where what is loaded begins, while there is an earlier page: everything
  // at or after it is here. Kept apart from the items, so it stands when the
  // oldest one loaded is removed.
  from: Position | null
  // The cursor for the page after, while what is loaded stops short of the
  // newest (CK-105): a gap below, which a check never fills.
  newer: string | null
}

export const EMPTY_CHAT: ChatList = { byId: new Map(), left: new Set(), older: null, from: null, newer: null }

export type ChatChange =
  // A first read, in place of whatever was there. `forgetLeft` where the
  // caller has come to run the chat: a message that left their view before
  // may be in this one as a held one.
  | { type: 'first'; items: ChatItem[]; older: string | null; newer?: string | null; forgetLeft?: boolean }
  // `keep`: the ids whose reactions an answer landed for after this check
  // was asked for, so its older word on them is not taken. `asOf`: the
  // check's own instant, by which a held message's thirty days are counted.
  | { type: 'check'; items: ChatItem[]; removed: string[]; keep?: ReadonlySet<string>; asOf?: string }
  | { type: 'earlier'; items: ChatItem[]; older: string | null }
  | { type: 'after'; items: ChatItem[]; newer: string | null }
  | { type: 'reacted'; id: string; reactions: Reaction[] }
  | { type: 'sent'; item: ChatItem }
  | { type: 'left'; id: string }
  // The caller no longer runs the chat: every held message goes.
  | { type: 'heldGone' }
  // The chat's past messages were closed (CK-116), `line` the one that says
  // so: what stood before it goes. Never counted as left, since what the
  // reader may still read comes back with the read that follows.
  | { type: 'closed'; line: ChatItem }

// An instant as its whole second, in milliseconds, and its fraction to the
// microsecond as text. `Date.parse` alone keeps milliseconds, and the server
// writes a whole second with no fraction at all, so neither it nor a plain
// text comparison has the server's order.
const INSTANT = /^(.*?)(?:\.(\d+))?(Z|[+-]\d{2}:?\d{2})$/
const FRACTION = 9

function splitInstant(instant: string): { second: number; fraction: string } {
  const parts = INSTANT.exec(instant)
  if (parts === null) return { second: Date.parse(instant), fraction: '0'.repeat(FRACTION) }
  return {
    second: Date.parse(`${parts[1]}${parts[3]}`),
    fraction: (parts[2] ?? '').slice(0, FRACTION).padEnd(FRACTION, '0'),
  }
}

function textOrder(a: string, b: string): number {
  return a < b ? -1 : a > b ? 1 : 0
}

// The server's order: the instant, then the id.
export function compareEntries(a: Position, b: Position): number {
  const left = splitInstant(a.created_at)
  const right = splitInstant(b.created_at)
  return (
    left.second - right.second || textOrder(left.fraction, right.fraction) || textOrder(a.id, b.id)
  )
}

export function oldestOf(items: ChatItem[]): Position | null {
  return items.reduce<ChatItem | null>(
    (oldest, item) => (oldest === null || compareEntries(item, oldest) < 0 ? item : oldest),
    null,
  )
}

// Whether `instant` is at or past `removedAt` and the thirty days after it, to
// the microsecond: the server's two instants, never the device's clock.
function holdIsOver(removedAt: string, instant: string): boolean {
  const ends = splitInstant(removedAt)
  const at = splitInstant(instant)
  const order = at.second - (ends.second + CHAT_HOLD_MS) || textOrder(at.fraction, ends.fraction)
  return order >= 0
}

// The one merge. It changes nothing it is given.
export function mergeChat(list: ChatList, change: ChatChange): ChatList {
  const byId = new Map(list.byId)
  const left = new Set(list.left)
  const put = (item: ChatItem) => {
    if (left.has(item.id)) return
    // A held message is never replaced by a live copy of itself: an answer
    // asked for before the removal can land after one asked for since.
    if (byId.get(item.id)?.removed && item.removed === null) return
    byId.set(item.id, item)
  }
  const leave = (id: string) => {
    byId.delete(id)
    left.add(id)
  }
  switch (change.type) {
    case 'first': {
      if (change.forgetLeft) left.clear()
      const fresh = new Set(change.items.map((item) => item.id))
      for (const id of [...byId.keys()]) if (!fresh.has(id)) byId.delete(id)
      change.items.forEach(put)
      return {
        byId,
        left,
        older: change.older,
        from: change.older === null ? null : oldestOf(change.items),
        newer: change.newer ?? null,
      }
    }
    case 'check':
      for (const item of change.items) {
        const here = byId.get(item.id)
        // Across a gap below, a check only updates what is loaded: added, a
        // message would stand on its own below a page nobody has asked for.
        if (list.newer !== null && here === undefined) continue
        // Something older than what is loaded, while an earlier page exists,
        // only updates what is here: added, it would stand on its own above a
        // page nobody has asked for.
        if (list.from !== null && here === undefined && compareEntries(item, list.from) < 0) continue
        // A reaction's answer landed after this check was asked for: its
        // older word on the reactions is not taken, and the rest is.
        if (here !== undefined && change.keep?.has(item.id)) put({ ...item, reactions: here.reactions })
        else put(item)
      }
      change.removed.forEach(leave)
      if (change.asOf !== undefined) {
        const asOf = change.asOf
        for (const item of [...byId.values()]) {
          if (item.removed !== null && holdIsOver(item.removed.at, asOf)) leave(item.id)
        }
      }
      return { ...list, byId, left }
    case 'earlier':
      change.items.forEach(put)
      return {
        ...list,
        byId,
        left,
        older: change.older,
        from: change.older === null ? null : (oldestOf(change.items) ?? list.from),
      }
    case 'after':
      change.items.forEach(put)
      return { ...list, byId, left, newer: change.newer }
    case 'reacted': {
      const here = byId.get(change.id)
      if (here === undefined || here.removed !== null) return list
      byId.set(change.id, { ...here, reactions: change.reactions })
      return { ...list, byId }
    }
    case 'sent':
      put(change.item)
      return { ...list, byId, left }
    case 'left':
      leave(change.id)
      return { ...list, byId, left }
    case 'heldGone':
      for (const item of list.byId.values()) if (item.removed !== null) leave(item.id)
      return { ...list, byId, left }
    case 'closed':
      for (const item of list.byId.values()) if (compareEntries(item, change.line) < 0) byId.delete(item.id)
      put(change.line)
      return { byId, left, older: null, from: null, newer: null }
  }
}

export function entriesOf(list: ChatList): ChatItem[] {
  return [...list.byId.values()].sort(compareEntries)
}

// The kinds this build can draw; anything else draws nothing.
const SETTING_KINDS: readonly string[] = ['outside_invitations_on', 'outside_invitations_off']
// A group's chat's past messages, opened and closed (CK-116).
export const HISTORY_OPENED = 'chat_history_opened'
export const HISTORY_CLOSED = 'chat_history_closed'

export function isMessage(item: ChatItem): boolean {
  return item.kind === 'message'
}
export function isSettingLine(item: ChatItem): boolean {
  return SETTING_KINDS.includes(item.kind)
}
export function isHistoryLine(item: ChatItem): boolean {
  return item.kind === HISTORY_OPENED || item.kind === HISTORY_CLOSED
}
// A hidden place's message, in the group's chat: where, when, and no more.
export function isLink(item: ChatItem): item is ChatItem & { place: ItemPlace } {
  return item.kind === 'link' && item.place != null
}
// An older API doesn't say, and every link it answers is drawn as hidden.
export function isHiddenNow(link: ChatItem): boolean {
  return link.hidden_now !== false
}
export function canDraw(item: ChatItem): boolean {
  return isMessage(item) || isLink(item) || item.kind === 'joined' || isSettingLine(item) || isHistoryLine(item)
}

// The word a message carries in the chat: Delete on the reader's own, Remove
// on anyone else's for whoever runs it, none otherwise — never on a line, and
// never on a held message. Since CK-117 the server says it for each item: a
// gathering's message in the group's chat is its host's and co-hosts' to
// remove, whoever runs the group. An older API says it once for the answer.
export type Act = 'delete' | 'remove'

export function actOn(item: ChatItem, mayModerate: boolean): Act | null {
  if (!isMessage(item) || item.removed !== null) return null
  if (item.author.is_self) return 'delete'
  return (item.may_remove ?? mayModerate) ? 'remove' : null
}

// --- the calls -----------------------------------------------------------------

export type ChatAnswer<T> = { status: 'ok'; value: T } | { status: 'notFound' } | { status: 'failed' }

export function chatPath(place: ChatPlace): string {
  return place.kind === 'group' ? `/groups/${place.id}/chat` : `/gatherings/${place.id}/chat`
}

export async function readAnswer<T>(
  path: string,
  notFound: (status: number) => boolean,
  init?: RequestInit,
): Promise<ChatAnswer<T>> {
  try {
    const response = await authFetch(path, init)
    if (notFound(response.status)) return { status: 'notFound' }
    if (!response.ok) return { status: 'failed' }
    return { status: 'ok', value: (await response.json()) as T }
  } catch {
    return { status: 'failed' }
  }
}

// The newest page. A path 422 — an id that cannot name anything — is the same
// screen as a 404 from the reader's side (the house's rule); the read carries
// no other value the server could refuse.
export function readNewest(place: ChatPlace, limit?: number): Promise<ChatAnswer<ChatPage>> {
  const query = limit === undefined ? '' : `?limit=${limit}`
  return readAnswer<ChatPage>(`${chatPath(place)}${query}`, (status) => status === 404 || status === 422)
}

export function readEarlier(place: ChatPlace, before: string, limit?: number): Promise<ChatAnswer<ChatPage>> {
  return readAnswer<ChatPage>(
    `${chatPath(place)}?before=${encodeURIComponent(before)}${limit === undefined ? '' : `&limit=${limit}`}`,
    (status) => status === 404,
  )
}

// The page a chat opens at (CK-105): the first message its person hasn't
// reached and what stands before it, or the newest page where there is none.
export function readOpen(place: ChatPlace): Promise<ChatAnswer<ChatPage>> {
  return readAnswer<ChatPage>(`${chatPath(place)}?open=true`, (status) => status === 404 || status === 422)
}

// The page around one message (CK-117), or as `readOpen` where it isn't shown
// here.
export function readAt(place: ChatPlace, id: string): Promise<ChatAnswer<ChatPage>> {
  return readAnswer<ChatPage>(`${chatPath(place)}?at=${encodeURIComponent(id)}`, (status) => status === 404)
}

// The page after a cursor, toward the newest.
export function readAfter(place: ChatPlace, after: string): Promise<ChatAnswer<ChatPage>> {
  return readAnswer<ChatPage>(`${chatPath(place)}?after=${encodeURIComponent(after)}`, (status) => status === 404)
}

// What changed since the server's own instant. Since CK-105 the instant rides
// X-Chat-Since and never the address, so the address is the same on every
// check and its preflight is asked for once; X-Chat-Typing says the caller is
// typing, on a check alone.
export function checkChat(place: ChatPlace, since: string, typing = false): Promise<ChatAnswer<ChatChanges>> {
  const headers: Record<string, string> = { 'X-Chat-Since': since }
  if (typing) headers['X-Chat-Typing'] = '1'
  return readAnswer<ChatChanges>(chatPath(place), (status) => status === 404, { headers })
}

// How far the caller has reached: the one id, forward only (the server's
// rule). Whether it landed, and nothing else; `keepalive` for the one owed
// as the page goes.
export async function markRead(place: ChatPlace, through: string, keepalive = false): Promise<boolean> {
  try {
    const response = await authFetch(`${chatPath(place)}/read`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ through }),
      keepalive,
    })
    return response.ok
  } catch {
    return false
  }
}

export type ReactOutcome =
  | { status: 'ok'; reactions: Reaction[] }
  | { status: 'notFound' }
  | { status: 'refused' }
  | { status: 'unreachable' }

// Leave or take back one of the caller's own reactions, the kind in the body
// and so in no address, and what came of it.
export async function setReaction(id: string, kind: ReactionKind, on: boolean): Promise<ReactOutcome> {
  let response: Response
  try {
    response = await authFetch(`/messages/${id}/reactions`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ kind, on }),
    })
  } catch {
    return { status: 'unreachable' }
  }
  if (response.status === 404) return { status: 'notFound' }
  if (!response.ok) return { status: 'refused' }
  try {
    const body = (await response.json()) as { reactions?: unknown }
    return { status: 'ok', reactions: cleanReactions(body.reactions) ?? [] }
  } catch {
    return { status: 'refused' }
  }
}

// Who left each kind on one message.
export async function readWhoReacted(id: string): Promise<ChatAnswer<WhoReacted>> {
  const answer = await readAnswer<{ reactions?: unknown }>(`/messages/${id}/reactions`, (status) => status === 404)
  if (answer.status !== 'ok') return answer
  const listed = Array.isArray(answer.value?.reactions) ? answer.value.reactions : []
  const reactions = listed.flatMap((entry): WhoReacted['reactions'] => {
    const { kind, names } = (entry ?? {}) as { kind?: unknown; names?: unknown }
    if (!isKind(kind) || !Array.isArray(names)) return []
    return [{ kind, names: names.filter((name): name is string => typeof name === 'string') }]
  })
  return { status: 'ok', value: { reactions } }
}

// --- the quiet forms: what this build can draw of a field, and nothing else ----

function isKind(value: unknown): value is ReactionKind {
  return (REACTION_KINDS as readonly unknown[]).includes(value)
}

function cleanReactions(value: unknown): Reaction[] | null {
  if (!Array.isArray(value)) return null
  return value.flatMap((entry): Reaction[] => {
    const { kind, count, mine } = (entry ?? {}) as { kind?: unknown; count?: unknown; mine?: unknown }
    if (!isKind(kind) || typeof mine !== 'boolean') return []
    if (count !== null && !(typeof count === 'number' && Number.isInteger(count) && count > 0)) return []
    return [{ kind, count, mine }]
  })
}

// A message's reactions, or null where the server sent none to draw.
export function reactionsOf(item: ChatItem): Reaction[] | null {
  return cleanReactions((item as { reactions?: unknown }).reactions)
}

export function typingOf(body: { typing?: unknown }): string[] {
  return Array.isArray(body.typing) ? body.typing.filter((name): name is string => typeof name === 'string') : []
}

export function newerOf(body: { newer?: unknown }): string | null {
  return typeof body.newer === 'string' ? body.newer : null
}

// Where the first thing not yet reached stands: a message or, since CK-118, a
// photo, which is no item of the page, so the API says its instant too. From an
// older one, a message where it is among the items sent.
export function firstUnreadOf(body: {
  items: ChatItem[]
  first_unread?: unknown
  first_unread_at?: unknown
}): Position | null {
  const { first_unread: id, first_unread_at: at } = body
  if (typeof id !== 'string') return null
  const created_at = typeof at === 'string' ? at : body.items.find((item) => item.id === id)?.created_at
  return created_at === undefined ? null : { created_at, id }
}

// The gathering behind a gathering's chat: its name, its cover, who is
// invited, and which view the caller holds.
export function readChatGathering(id: string): Promise<ChatAnswer<GatheringWithOccurrences>> {
  return readAnswer<GatheringWithOccurrences>(
    `/gatherings/${id}`,
    (status) => status === 404 || status === 422,
  )
}

export type SendOutcome =
  | { status: 'sent'; item: ChatItem }
  | { status: 'notFound' }
  | { status: 'refused'; reason: SendRefusal }
  // No answer came back, so it may have been written.
  | { status: 'unreachable' }

export type SendRefusal = 'too_long' | 'too_many' | 'other' | 'unreachable'

export async function sendMessage(place: ChatPlace, words: string): Promise<SendOutcome> {
  try {
    const response = await authFetch(chatPath(place), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ body: words }),
    })
    if (response.ok) return { status: 'sent', item: (await response.json()) as ChatItem }
    if (response.status === 404) return { status: 'notFound' }
    // A server's failure is no refusal (CK-108): a 5xx may come after the
    // message was written, so it is a lost answer, as a dropped connection
    // is, and the hook checks at once whether it went.
    if (response.status >= 500) return { status: 'unreachable' }
    return { status: 'refused', reason: await refusalOf(response) }
  } catch {
    return { status: 'unreachable' }
  }
}

// The stable part of a refusal — a 422's type, a 429's code — never its words.
async function refusalOf(response: Response): Promise<SendRefusal> {
  let detail: unknown
  try {
    detail = ((await response.json()) as { detail?: unknown }).detail
  } catch {
    return 'other'
  }
  if (response.status === 422 && Array.isArray(detail)) {
    const tooLong = detail.some((entry) => (entry as { type?: unknown } | null)?.type === 'string_too_long')
    return tooLong ? 'too_long' : 'other'
  }
  return response.status === 429 && codeOf(detail) === 'too_many_messages' ? 'too_many' : 'other'
}

function codeOf(detail: unknown): unknown {
  return typeof detail === 'object' && detail !== null ? (detail as { code?: unknown }).code : undefined
}

// What is in the box once `sent` has landed. The box is open while a send
// waits, so the words that went come out of it, what was typed after them
// stays, and a box the person has rewritten is left as they have it.
export function stillToSend(box: string, sent: string): string {
  const words = box.trimStart()
  return words.startsWith(sent) ? words.slice(sent.length).trimStart() : box
}

// `removed` for a 204, and for the 409 that says someone already had: the same
// landing. `notFound` for a 404, where the message isn't there to remove.
export type RemoveOutcome = 'removed' | 'notFound' | 'refused' | 'unreachable'

export async function removeMessage(id: string): Promise<RemoveOutcome> {
  let response: Response
  try {
    response = await authFetch(`/messages/${id}/remove`, { method: 'POST' })
  } catch {
    return 'unreachable'
  }
  if (response.ok) return 'removed'
  if (response.status === 404) return 'notFound'
  if (response.status !== 409) return 'refused'
  try {
    const { detail } = (await response.json()) as { detail?: unknown }
    return codeOf(detail) === 'already_removed' ? 'removed' : 'refused'
  } catch {
    return 'refused'
  }
}

// --- the words: the record's §10, as written -------------------------------------

export const CHAT = 'Chat'
export const OPEN_CHAT = 'Open chat'
export const SEND = 'Send'
export const NO_MESSAGES = 'No messages yet.'
export const GATHERING_NOTICE = 'Everyone invited to this gathering can read this chat.'
export const ONLY_MEMBERS = "Only the group's members"

export function messageLabel(name: string): string {
  return `Message ${name}`
}

// `open`: whether the chat's past messages are open to every member (CK-116).
export function groupNotice(group: string, open: boolean): string {
  const later = open
    ? 'People who join later can read all of it.'
    : "People who join later see it from the day they join, unless the group's admin opens past messages."
  return `Only ${possessive(group)} members can read this chat. ${later}`
}

// The header's line: the number, where there is one.
export function groupChatLine(count: number | null | undefined): string {
  return count ? `${memberCountLabel(count)} · ${CHAT}` : CHAT
}
export function gatheringChatLine(invited: number | null | undefined): string {
  return invited ? `${invited} invited · ${CHAT}` : CHAT
}

const SEND_LINES: Record<SendRefusal, string> = {
  too_long: 'That message is too long. Shorten it and send again.',
  too_many: "That's a lot of messages in a minute. Wait a moment, then send it again.",
  other: 'Something went wrong. Nothing was sent — try again.',
  unreachable: networkErrors().form[0],
}
export function sendLine(reason: SendRefusal): string {
  return SEND_LINES[reason]
}

// --- the words: CK-103's kickoff, approved by Steven on 2026-11-24 ----------------

export const YOU = 'You'
export const DELETE = 'Delete'
export const REMOVE = 'Remove'
export const KEEP_IT = 'Keep it'
export const SHOW_IT = 'Show it'
export const HIDE_IT = 'Hide it'
export const DELETE_YOUR_MESSAGE = 'Delete your message'
export const DELETE_SENTENCE = 'Delete this message? It will leave the chat at once.'
export const TRY_AGAIN = 'Try again'
export const NOTHING_HERE = 'Nothing here'
export const NO_CHAT_HERE = "There's no chat to show at this address."
export const CHAT_FAILED = "This chat couldn't be loaded just now."
export const PREVIEW_FAILED = "The chat couldn't be loaded just now."
export const CHECKS_FAILING = "New messages couldn't be loaded just now. Still trying."
export const SHOW_EARLIER = 'Show earlier messages'
export const EARLIER_FAILED = "Earlier messages couldn't be loaded just now."
export const MESSAGES = 'Messages'

export function backTo(name: string): string {
  return `Back to ${name}`
}
export function newMessages(count: number): string {
  return `${count} new messages`
}

// A deleted account's person, as the API names them. In the middle of a line
// the words stand as they are; at the start of one they are capitalised.
export const FORMER_MEMBER = 'a former member'

export function isFormerMember(name: string): boolean {
  return name === FORMER_MEMBER
}
export function atStart(name: string): string {
  return isFormerMember(name) ? 'A former member' : name
}

export function removeSentence(name: string): string {
  return `Remove ${possessive(name)} message? It will leave the chat at once.`
}
export function removeLabel(name: string): string {
  return `Remove ${possessive(name)} message`
}

// A delete or a remove that failed: the house line, one copy, or the house's
// network line for a request that never arrived.
export function removeLine(outcome: 'refused' | 'unreachable'): string {
  return outcome === 'refused' ? REVOKE_REFUSED : networkErrors().form[0]
}

// A line the chat wrote. Null for one this build cannot say: a setting line
// with no group to name. While past messages are `open` (CK-116) a join line
// says nothing of where the person reads from.
export function lineWords(item: ChatItem, group: string | null, open = false): string | null {
  const { display_name: name, is_self: self } = item.author
  const former = isFormerMember(name)
  const who = self ? YOU : atStart(name)
  if (item.kind === 'joined') {
    if (open || former) return `${who} joined the group.`
    if (self) return 'You joined the group. You see the chat from today on.'
    return `${name} joined the group. ${name} sees the chat from today on.`
  }
  if (item.kind === HISTORY_OPENED) return `${who} opened the chat's past messages to everyone in the group.`
  if (item.kind === HISTORY_CLOSED) {
    return `${who} closed the chat's past messages. Members see the chat from the day they joined.`
  }
  if (group === null || !isSettingLine(item)) return null
  const did = item.kind === 'outside_invitations_on' ? 'opened' : 'closed'
  return `${who} ${did} this gathering to people outside ${group}.`
}

// What happened to a held message. `by_self` is the server's; an older API
// answers without it, and then a removal of someone else's gives the name.
export function heldWords(item: ChatItem): string {
  const removed = item.removed
  if (removed === null) return ''
  const { display_name: name, is_self: own } = item.author
  if (removed.by_writer) return own ? 'You deleted a message' : `${atStart(name)} deleted a message`
  if (removed.by_self) return `You removed ${possessive(name)} message`
  return `${atStart(removed.by)} removed ${own ? 'your message' : `${possessive(name)} message`}`
}

// The days a held message has left, beside the time it was sent; null where
// there is nothing to count from.
export function daysLeftWords(removedAt: string, now: number): string | null {
  const days = binDaysLeft(removedAt, new Date(now))
  if (days === null) return null
  if (days === 0) return 'Less than a day left'
  return days === 1 ? '1 day left' : `${days} days left`
}

// What a check brought, said to a screen reader: a message's words with whose
// they are, or a line's own.
export function spoken(item: ChatItem, group: string | null, open = false): string | null {
  if (item.removed !== null) return null
  if (isLink(item)) return linkWords(item.place.name, 1, item.new === true ? 1 : 0, isHiddenNow(item))
  if (!isMessage(item)) return lineWords(item, group, open)
  const words = `${atStart(item.author.display_name)}: ${item.body ?? ''}`
  return item.place ? `In ${item.place.name}. ${words}` : words
}

// --- the words: CK-117's kickoff, approved by Steven on 2026-12-26 ----------------

export const VIEW = 'View'

// The line above a place's message, read out: the name alone is drawn.
export function placeLabel(name: string): string {
  return `In ${name}. Open its chat.`
}
export function replyIn(name: string): string {
  return `Reply in ${name}`
}

// A hidden place's messages: how many are new to the reader where any is, and
// how many there are once they are read there.
export function linkCount(count: number, fresh: number): string {
  if (fresh > 0) return fresh === 1 ? 'New message' : `${fresh} new messages`
  return count === 1 ? '1 message' : `${count} messages`
}
// After the place's name, while it is hidden from anyone: what was said then
// stays a link once it isn't, and the line no longer says it is.
export const A_HIDDEN_GATHERING = ', a hidden gathering'
export function linkWords(name: string, count: number, fresh: number, hidden = true): string {
  return `${linkCount(count, fresh)} in ${name}${hidden ? A_HIDDEN_GATHERING : ''}`
}

// At the top of a group's gathering's chat, for the group's members alone: how
// the group's chat shows it.
export function mainChatNotice(group: string, how: 'full' | 'link'): string {
  return how === 'full'
    ? `Messages here also show in ${possessive(group)} chat, to the people who can read them here.`
    : `This gathering is hidden from someone. ${possessive(group)} chat shows only a link to it.`
}

// --- the words: CK-105's kickoff, approved by Steven on 2026-11-26 ----------------

const REACTION_NAMES: Record<ReactionKind, string> = {
  like: 'Like',
  heart: 'Heart',
  laugh: 'Laughing',
  surprise: 'Surprised',
  sad: 'Sad',
  thumbs_up: 'Thumbs up',
  celebrate: 'Celebrate',
}

// Like is drawn as the mockup's own mark; the rest as these.
export const REACTION_EMOJI: Record<Exclude<ReactionKind, 'like'>, string> = {
  heart: '❤️',
  laugh: '😂',
  surprise: '😮',
  sad: '😢',
  thumbs_up: '👍',
  celebrate: '🎉',
}

export const CHOOSE_A_REACTION = 'Choose a reaction'
export const WHO_REACTED = 'Who reacted'
export const WHO_FAILED = "Who reacted couldn't be loaded just now."
export const NEW_MESSAGES = 'New messages'
// CK-118's, approved by Steven on 2026-12-26: the thread's line, the Chat
// card's and a hidden place's.
export const NEW_PHOTOS = 'New photos'
export const GO_TO_NEWEST = 'Go to the newest message'
// What only a screen reader is told of a new thing (Steven, 2026-12-26, CK-119's
// THE WORDS 11): the same words whatever it is, a message or a photo.
export const SOMETHING_NEW = 'Something new'
export const GO_TO_NEWEST_NEW = 'Go to the newest message, something new below'
export const NEWER_FAILED = "Newer messages couldn't be loaded just now."

export function reactionName(kind: ReactionKind): string {
  return REACTION_NAMES[kind]
}

// A chip's name: the kind and its count, or the kind alone where the server
// sent no count (a memorial's chat).
export function chipLabel(kind: ReactionKind, count: number | null): string {
  return count === null ? reactionName(kind) : `${reactionName(kind)}, ${count}`
}

export function reactLabel(author: ChatItem['author']): string {
  return author.is_self ? 'React to your message' : `React to ${possessive(author.display_name)} message`
}

function joinNames(names: string[]): string {
  if (names.length <= 1) return names[0] ?? ''
  return `${names.slice(0, -1).join(', ')} and ${names[names.length - 1]}`
}

// The people who left one kind: You first where the caller's is there, with
// one copy of the caller's own name taken out of the server's list.
export function whoNames(names: string[], mine: boolean, me: string | null): string {
  const rest = [...names]
  if (mine && me !== null) {
    const at = rest.indexOf(me)
    if (at >= 0) rest.splice(at, 1)
  }
  if (mine) return joinNames([YOU, ...rest])
  return joinNames(rest.map((name, at) => (at === 0 ? atStart(name) : name)))
}

// A rail tile's name where its group's chat has something new.
export function tileLabel(name: string): string {
  return `${name}, something new`
}

// A reaction that failed: the house line, or the house's network line.
export function reactionLine(outcome: 'refused' | 'unreachable'): string {
  return removeLine(outcome)
}

// The header's line while other people are typing.
export function typingLine(names: string[]): string {
  if (names.length === 0) return ''
  if (names.length === 1) return `${atStart(names[0])} is typing…`
  if (names.length === 2) return `${atStart(names[0])} and ${names[1]} are typing…`
  return 'Several people are typing…'
}

// The names as the server sent them, each kept in its place while it stays
// and a new one joining at the end, so the line doesn't shuffle as their
// signals are renewed.
export function steadyTyping(before: string[], names: string[]): string[] {
  const owed = new Map<string, number>()
  for (const name of names) owed.set(name, (owed.get(name) ?? 0) + 1)
  const kept: string[] = []
  for (const name of before) {
    const left = owed.get(name) ?? 0
    if (left > 0) {
      kept.push(name)
      owed.set(name, left - 1)
    }
  }
  for (const name of names) {
    const left = owed.get(name) ?? 0
    if (left > 0) {
      kept.push(name)
      owed.set(name, left - 1)
    }
  }
  return kept
}

// --- days, in the profile zone ------------------------------------------------------

// The day an instant falls on in `zone`, as 2026-11-24.
export function localDay(instant: string | number, zone: string): string {
  return instantToWallClock(new Date(instant).toISOString(), zone).slice(0, 10)
}

function dayNumber(day: string): number {
  return Math.round(Date.parse(`${day}T00:00:00Z`) / 86_400_000)
}

// The line before the first entry of a day: Today, Yesterday, the weekday
// within the last six days, the date this year, the date with its year.
export function dayLine(instant: string, zone: string, now: number): string {
  const day = localDay(instant, zone)
  const today = localDay(now, zone)
  const ago = dayNumber(today) - dayNumber(day)
  if (ago === 0) return 'Today'
  if (ago === 1) return 'Yesterday'
  if (ago >= 2 && ago <= 6) {
    return new Intl.DateTimeFormat('en-US', { timeZone: zone, weekday: 'long' }).format(new Date(instant))
  }
  return day.slice(0, 4) === today.slice(0, 4) ? formatDay(instant, zone) : formatDayWithYear(instant, zone)
}

// A time in a preview: alone today, the day and the time otherwise.
export function previewTime(instant: string, zone: string, now: number): string {
  const time = formatTime(instant, zone)
  return localDay(instant, zone) === localDay(now, zone) ? time : `${dayLine(instant, zone, now)}, ${time}`
}

// --- the Chat card's line (CK-106) ------------------------------------------------

// The card's one read is the open read: `unread` is the caller's own count of
// other people's live messages past their place, to UNREAD_MAX, which means
// that many or more (backend/app/api/chat.py).
export const UNREAD_MAX = 100
export const NO_NEW_MESSAGES = 'No new messages'

export function unreadWords(count: number): string {
  if (count >= UNREAD_MAX) return `${UNREAD_MAX} or more new messages`
  return count === 1 ? '1 new message' : `${count} new messages`
}

const AND_NEW_PHOTOS = ' and new photos'

export function newestWords(author: ChatItem['author'], time: string): string {
  return ` · the newest from ${author.is_self ? 'you' : author.display_name}, ${time}`
}

// What the card says: what is new (`lead`), then the newest's writer and time
// (`newest`, empty where the page doesn't reach it). `fresh` is whether it says
// something is new, and the dot is lit exactly then. In order: the count where
// the read has one; no live message at all; the store's word with no number; the
// quiet line. The newest is the newest live message in the page — never a line,
// never a held one — and is known only while nothing newer is past the page.
// A hidden place's link names nobody (CK-117): where one is the newest, so
// does the line.
//
// PHOTOS (CK-118): whether any is new, and whose the newest is, are the read's
// own words, since no photo is in the page. The number stays messages alone. In
// a chat never opened there is none, so where messages are new it says so and
// no more.
export interface CardNews {
  fresh: boolean
  lead: string
  newest: string
}

function unreadOf(page: { unread?: unknown }): number {
  const value = page.unread
  return typeof value === 'number' && Number.isFinite(value) && value > 0 ? Math.floor(value) : 0
}

// The newest thing shown and who it is from; nobody, where it is a link.
function newestIn(page: ChatPage): { at: string; author: ChatItem['author'] | null } | undefined {
  const shown = [
    ...page.items
      .filter((item) => isLink(item) || (item.removed === null && isMessage(item)))
      .map((item) => ({ at: item.created_at, author: isLink(item) ? null : item.author })),
    ...(page.newest_photo ? [page.newest_photo] : []),
  ]
  return shown.reduce<(typeof shown)[number] | undefined>(
    (newest, one) =>
      newest === undefined || compareEntries({ created_at: one.at, id: '' }, { created_at: newest.at, id: '' }) >= 0
        ? one
        : newest,
    undefined,
  )
}

export function cardNews(page: ChatPage, storeNew: boolean, zone: string, now: number): CardNews {
  const last = newestIn(page)
  const author = newerOf(page) === null ? last?.author : null
  const newest = last && author ? newestWords(author, previewTime(last.at, zone, now)) : ''
  const count = unreadOf(page)
  const photos = page.new_photos === true
  if (count > 0) return { fresh: true, lead: `${unreadWords(count)}${photos ? AND_NEW_PHOTOS : ''}`, newest }
  if (page.new_messages === true) return { fresh: true, lead: NEW_MESSAGES, newest }
  if (photos) return { fresh: true, lead: NEW_PHOTOS, newest }
  if (last === undefined) return { fresh: false, lead: NO_MESSAGES, newest: '' }
  if (storeNew) return { fresh: true, lead: NEW_MESSAGES, newest }
  return { fresh: false, lead: NO_NEW_MESSAGES, newest }
}

// --- links -----------------------------------------------------------------------

export type Piece = { text: string; href?: string }

const ADDRESS = /https?:\/\/[^\s<>"]+/gi
const TRAILING = /[.,;:!?'’”…)\]}]$/
const PAIRS: Record<string, string> = { ')': '(', ']': '[', '}': '{' }

function count(text: string, char: string): number {
  return text.split(char).length - 1
}

// An address's end: punctuation that closes the sentence around it stays
// outside, and a closing bracket belongs to the address only where it opened
// one.
function trimAddress(address: string): string {
  let kept = address
  while (TRAILING.test(kept)) {
    const last = kept.slice(-1)
    const opener = PAIRS[last]
    if (opener !== undefined && count(kept, opener) >= count(kept, last)) break
    kept = kept.slice(0, -1)
  }
  return kept
}

// The words in pieces: an explicit http or https address is a link, through
// the one URL guard; everything else is text. Nothing here sets HTML.
export function linkPieces(words: string): Piece[] {
  const pieces: Piece[] = []
  let from = 0
  for (const match of words.matchAll(ADDRESS)) {
    const address = trimAddress(match[0])
    const href = safeHttpUrl(address)
    if (href === null) continue
    const at = match.index
    if (at > from) pieces.push({ text: words.slice(from, at) })
    pieces.push({ text: address, href })
    from = at + address.length
  }
  if (from < words.length) pieces.push({ text: words.slice(from) })
  return pieces
}
