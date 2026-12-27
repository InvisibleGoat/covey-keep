// A chat, read and kept current (CK-103; the chat record §2, §11). One hook,
// one session per place: `openChat` holds everything a chat needs while its
// page is open and publishes a snapshot of it, and the hook shows a snapshot
// only for the place on screen, so moving from one chat to another draws
// nothing of the last one and a late answer for it changes nothing.
//
// THE FIRST READ opens at the first message its person hasn't reached, with
// the line above it and up to twenty before it, or at the newest where there
// is none (CK-105, `?open=true`); what stands below a page that stops short of
// the newest is read on, one page at a time (`showLater`), and a check never
// fills that gap.
//
// THE CHECK. Two seconds after the last answer, five after one that failed,
// never two at once; `since` is the server's own instant, in X-Chat-Since
// (CK-105), with X-Chat-Typing while the box's words changed in the last four
// seconds. It stops with the page and while the tab is hidden, and runs at
// once on the tab's return. A check an act asks for (`checkNow`) runs at once,
// or straight after the one in flight.
//
// A FRESH FIRST READ takes a check's turn, at once, where a check was
// truncated or the caller came to run the chat or stopped running it; one
// that fails stays owed and is tried again at the retry's pace.
//
// AN EARLIER OR A LATER PAGE'S `as_of` never becomes the next check's
// `since`: a page carries none of what changed between.
//
// PAST MESSAGES (CK-116): the group's admin opened or closed them while the
// page is open, and a check brings the line that says so. Closed: what stood
// before the line goes with it, at once, and the chat is read afresh — what
// the reader may still read comes back — with nothing marked read until then.
// Opened: where there was no page before what is loaded there may be one now,
// so the pages are walked back to the first that holds something older. Either
// way the group is read again, and the notice follows.
//
// THE READING PLACE (CK-105): the newest thing its person has had in view — a
// message or, since CK-118, a photo, by the newest of its row's — sent at most
// once a second and never two at once, never for what is in view while the tab
// is hidden, a failed one dropped, and one still owed sent with keepalive as
// the tab is hidden or the page goes. Nothing on opening: what stands above the
// line is reached already.
//
// THE PLACES A GROUP'S CHAT SHOWS (CK-117): every answer carries `view`, one
// opaque word for which of the group's places the caller can read here and
// which of them are hidden. When it moves, what is loaded is read again whole —
// from the newest back past where it began — and swapped in one render with
// the photos beside it, so nothing they may no longer read stays, and what is
// still theirs stays where it was on the screen.
//
// THE PHOTOS (CK-117) are read by range beside the messages loaded, and taken
// whole in place of what was there: when a check's `photos` word moves, when
// the range does, and when a message lands between two photos of one row, which
// the server then gives as two. Only those inside the range are ever shown. A
// read that fails is asked again after the next check. What other people added
// since the last read is said to a screen reader with the messages of the check
// that told of it (CK-118).
import { useCallback, useEffect, useRef, useState } from 'react'
import {
  canDraw,
  CHAT_POLL_MS,
  CHAT_RETRY_MS,
  checkChat,
  compareEntries,
  EMPTY_CHAT,
  entriesOf,
  firstUnreadOf,
  HISTORY_CLOSED,
  HISTORY_OPENED,
  isHistoryLine,
  isLink,
  isSettingLine,
  MARK_GAP_MS,
  markRead,
  mergeChat,
  newerOf,
  oldestOf,
  placeKey,
  readAfter,
  readAt,
  readChatGathering,
  readEarlier,
  readNewest,
  readOpen,
  removeMessage,
  sendMessage,
  setReaction,
  steadyTyping,
  TYPING_FRESH_MS,
  typingOf,
  type ChatAnswer,
  type ChatChange,
  type ChatItem,
  type ChatList,
  type ChatPage,
  type ChatPlace,
  type ChatSaid,
  type Position,
  type ReactionKind,
  type SendRefusal,
} from '../lib/chat'
import { clearOpenChat } from '../lib/chatsNew'
import { viewOf, type GatheringWithOccurrences } from '../lib/gatherings'
import { readGroup, type Group } from '../lib/groups'
import {
  isSomeoneElsesMessage,
  newestPhoto,
  photosBrought,
  photosWithin,
  readChatPhotos,
  standsInside,
  type PhotoAnswer,
  type PhotoAnswerItem,
  type PhotoRange,
  type PhotosArrived,
} from '../lib/timeline'

export type ChatSubject =
  | { kind: 'group'; group: Group }
  | { kind: 'gathering'; gathering: GatheringWithOccurrences }

// A page of a reading again: the most one answer holds.
const AGAIN_PAGE = 100

export interface ChatSnapshot {
  key: string
  status: 'loading' | 'loaded' | 'failed' | 'notFound'
  subject: ChatSubject | null
  entries: ChatItem[]
  // The photos beside them, inside what is loaded (CK-117).
  photos: PhotoAnswerItem[]
  // The message the chat was opened at, where it was asked for one and has it.
  landed: string | null
  // How the group's chat shows this place, for the group's members alone.
  mainChat: 'full' | 'link' | null
  // Whether there is a page before what is loaded, and how asking for it goes.
  older: boolean
  earlier: 'idle' | 'loading' | 'failed'
  // Whether what is loaded stops short of the newest, and how reading on goes.
  newer: boolean
  later: 'idle' | 'loading' | 'failed'
  // Where the New messages line stands: above the row that holds this. It stays
  // for the page's life; a fresh first read draws it, or none, as it answers.
  line: Position | null
  // Whether nothing below the line but photos is new (CK-118).
  photosAlone: boolean
  // What the person had reached when the last first read landed: the entry
  // above the line, or with no line the newest it brought. Nothing at or
  // above it is new to them, so the button's dot never counts it.
  reached: Position | null
  // How many first reads have landed: the thread places itself on each.
  opened: number
  mayModerate: boolean
  checksFailing: boolean
  // Who else is typing, steadied, as the last check said.
  typing: string[]
  // What the last check that brought something from other people brought.
  arrived: { batch: number; items: ChatItem[]; photos?: PhotosArrived[] } | null
  // Moves when the thread must go to its newest: the caller's own send.
  newest: number
  // The caller's last message sent, so its top can be brought into view.
  sent: string | null
  // Moves when the button to the newest has done its part.
  toNewest: number
  // A send whose answer was lost, found written by a later check.
  settled: { words: string } | null
  // The device's clock at the last answer: what the day lines are read from.
  now: number
}

export type SendResult = { status: 'sent' } | { status: 'refused'; reason: SendRefusal } | { status: 'over' }
// `gone`: the message has left, or a check has been asked to bring its held
// row. `over`: the page moved on first.
export type RemoveResult = 'gone' | 'refused' | 'unreachable' | 'over'
// `notFound`: the message has gone, and a check has been asked for.
export type ReactResult = 'ok' | 'notFound' | 'refused' | 'unreachable' | 'over'
export type NewestResult = 'ok' | 'failed' | 'over'

export interface ChatSession {
  close: () => void
  retry: () => void
  showEarlier: () => void
  showLater: () => void
  send: (words: string) => Promise<SendResult>
  forgetLost: () => void
  remove: (id: string) => Promise<RemoveResult>
  react: (id: string, kind: ReactionKind, on: boolean) => Promise<ReactResult>
  goToNewest: () => Promise<NewestResult>
  typed: (words: string) => void
  markSeen: (through: Position) => void
}

function blank(place: ChatPlace): ChatSnapshot {
  return {
    key: placeKey(place),
    status: 'loading',
    subject: null,
    entries: [],
    photos: [],
    landed: null,
    mainChat: null,
    older: false,
    earlier: 'idle',
    newer: false,
    later: 'idle',
    line: null,
    photosAlone: false,
    reached: null,
    opened: 0,
    mayModerate: false,
    checksFailing: false,
    typing: [],
    arrived: null,
    newest: 0,
    sent: null,
    toNewest: 0,
    settled: null,
    now: Date.now(),
  }
}

type First =
  | { status: 'ok'; subject: ChatSubject; page: ChatPage }
  | { status: 'notFound' }
  | { status: 'failed' }

// The first read. A group's: the group and its chat, together. A gathering's:
// the gathering first, and the chat only where the view is the full one — in
// the photos-only view nothing is asked, and there is no chat at this address.
async function readFirst(place: ChatPlace, at: string | null): Promise<First> {
  if (place.kind === 'group') {
    const [group, chat] = await Promise.all([readGroup(place.id), readOpenedAt(place, at)])
    if (group.status === 'notFound' || chat.status === 'notFound') return { status: 'notFound' }
    if (group.status !== 'loaded' || chat.status !== 'ok') return { status: 'failed' }
    return { status: 'ok', subject: { kind: 'group', group: group.value }, page: chat.value }
  }
  const gathering = await readChatGathering(place.id)
  if (gathering.status !== 'ok') return gathering
  if (!viewOf(gathering.value.caller_view).full) return { status: 'notFound' }
  const chat = await readOpenedAt(place, at)
  if (chat.status !== 'ok') return chat
  return { status: 'ok', subject: { kind: 'gathering', gathering: gathering.value }, page: chat.value }
}

// At one message where the address names one (CK-117), and as ever where it
// doesn't, or names nothing that can be asked for.
async function readOpenedAt(place: ChatPlace, at: string | null): Promise<ChatAnswer<ChatPage>> {
  if (at !== null) {
    const answer = await readAt(place, at)
    if (answer.status !== 'failed') return answer
  }
  return readOpen(place)
}

function viewIn(body: ChatSaid): string | null {
  return typeof body.view === 'string' ? body.view : null
}
function wordIn(body: ChatSaid): string | null {
  return typeof body.photos === 'string' ? body.photos : null
}
function mainChatIn(body: ChatSaid): ChatSnapshot['mainChat'] {
  return body.main_chat === 'full' || body.main_chat === 'link' ? body.main_chat : null
}
function landedIn(page: ChatPage): string | null {
  return typeof page.at === 'string' && page.items.some((item) => item.id === page.at) ? page.at : null
}

// What is loaded, from its beginning to its end; no end at the side where
// there is nothing more.
function rangeOf(list: ChatList): PhotoRange {
  const entries = list.newer === null ? [] : entriesOf(list)
  return {
    from: list.older === null ? null : (list.from?.created_at ?? null),
    to: entries[entries.length - 1]?.created_at ?? null,
  }
}

// Whether only photos are new past the line: no message counted, by an API that
// counts photos at all.
function photosAloneIn(page: ChatPage): boolean {
  return page.new_photos === true && page.new_messages !== true
}

// The entry before the line, which the person has reached already.
function beforeLine(list: ChatList, line: Position | null): Position | null {
  if (line === null) return null
  const above = entriesOf(list).filter((item) => compareEntries(item, line) < 0)
  const last = above[above.length - 1]
  return last === undefined ? null : { created_at: last.created_at, id: last.id }
}

// The newest thing loaded, a message or a photo; null where there is none.
function newestOf(list: ChatList, photos: PhotoAnswerItem[]): Position | null {
  const entries = entriesOf(list)
  const last = entries[entries.length - 1]
  return later(last === undefined ? null : { created_at: last.created_at, id: last.id }, newestPhoto(photos))
}

// What a first read leaves reached: above its line, or all of it with none.
function reachedAt(list: ChatList, photos: PhotoAnswerItem[], line: Position | null): Position | null {
  return line === null ? newestOf(list, photosWithin(photos, rangeOf(list))) : beforeLine(list, line)
}

function later(a: Position | null, b: Position | null): Position | null {
  if (a === null) return b
  if (b === null) return a
  return compareEntries(a, b) >= 0 ? a : b
}

function sameNames(a: string[], b: string[]): boolean {
  return a.length === b.length && a.every((name, at) => name === b[at])
}

export function openChat(
  place: ChatPlace,
  publish: (snapshot: ChatSnapshot) => void,
  at: string | null = null,
): ChatSession {
  let closed = false
  let snapshot = blank(place)
  let list = EMPTY_CHAT
  let asOf = ''
  // Moves when the list is replaced, so a page asked for before is never
  // joined to it.
  let generation = 0
  let timer: ReturnType<typeof setTimeout> | null = null
  let inFlight = false
  let owed = false
  let waiting: (() => void)[] = []
  let freshOwed = false
  let forgetLeft = false
  // Past messages (CK-116): the lines acted on; how many changes there have
  // been, so a page asked for before one is never taken after it; whether a
  // close's fresh read is still to land; whether the pages are still to be
  // walked back after an opening; and whether the group is to be read again
  // with the next fresh read.
  const historySeen = new Set<string>()
  let historyMoves = 0
  let closing = false
  let olderOwed = false
  let groupOwed = false
  let groupReads = 0
  // The places shown here, as the last answer taken said (`view`), and whether
  // what is loaded is still to be read again since they changed.
  let view: string | null = null
  let againOwed = false
  // The photos: the newest word for them, null from an API that has none;
  // those held, and the range and word they were read for; whether a read of
  // them is out.
  let word: string | null = null
  let held: PhotoAnswerItem[] = []
  let heldFor = ''
  let photosOut = false
  // The server's instant when they were last read, after which one is an
  // arrival; and the number of the check whose messages were last said.
  let heardAt = ''
  let saidBy = 0
  // What the caller sent while a fresh first read was on its way.
  let sentSince: ChatItem[] | null = null
  let lost: { words: string; before: ReadonlySet<string>; found: boolean; settling: boolean } | null = null
  // Each check is numbered as it starts; a reaction's answer remembers the
  // number of the last check begun before it landed.
  let checksBegun = 0
  const reactedAt = new Map<string, number>()
  // When the box's words last changed, while it holds any.
  let typingAt: number | null = null
  // The reading place: the newest entry in view, the newest sent, whether one
  // is out, and whether a second has passed since the last went.
  let inView: Position | null = null
  let marked: Position | null = null
  let markOut = false
  let gapOpen = true
  let gapTimer: ReturnType<typeof setTimeout> | null = null

  function emit(patch: Partial<ChatSnapshot>) {
    if (closed) return
    snapshot = { ...snapshot, ...patch }
    publish(snapshot)
  }

  // The page has gone, or there is no chat here any more: a late answer
  // changes nothing.
  function moved(): boolean {
    return closed || snapshot.status !== 'loaded'
  }

  function change(next: ChatChange, patch: Partial<ChatSnapshot> = {}) {
    list = mergeChat(list, next)
    show(patch)
  }

  // What is loaded, drawn.
  function show(patch: Partial<ChatSnapshot> = {}) {
    emit({
      entries: entriesOf(list).filter(canDraw),
      photos: photosWithin(held, rangeOf(list)),
      older: list.older !== null,
      newer: list.newer !== null,
      ...patch,
    })
    settleLost()
    void followPhotos()
  }

  function askedFor(range: PhotoRange, of: string | null): string {
    return `${view} ${of} ${range.from} ${range.to}`
  }

  // The photos of what is loaded, read where they are not those held. One read
  // at a time; one asked for before the list was replaced is let go.
  async function followPhotos(): Promise<void> {
    if (word === null || photosOut || moved()) return
    const range = rangeOf(list)
    if (heldFor === askedFor(range, word)) return
    const asked = generation
    photosOut = true
    const answer = await readChatPhotos(place, range)
    photosOut = false
    if (moved()) return
    if (asked !== generation) return followPhotos()
    if (answer.status !== 'ok') return
    const brought = photosBrought(held, photosWithin(answer.value.entries, rangeOf(list)), heardAt)
    hold(answer.value, range)
    heardAt = asOf
    show()
    announcePhotos(brought)
  }

  function hold(photos: PhotoAnswer, range: PhotoRange) {
    word = photos.photos
    held = photos.entries
    heldFor = askedFor(range, word)
  }

  // Said with the messages of the check that told of them, where it had any:
  // those stay as they were said.
  function announcePhotos(photos: PhotosArrived[]) {
    if (photos.length === 0) return
    const { arrived } = snapshot
    const together = arrived !== null && saidBy === checksBegun && arrived.photos === undefined
    if (together) return emit({ arrived: { ...arrived, photos } })
    emit({ arrived: { batch: (arrived?.batch ?? 0) + 1, items: [], photos } })
  }

  // The photos beside a page about to be shown, so both are drawn at once;
  // null where there is no word for them, or they couldn't be read.
  async function photosFor(next: ChatList, of: string | null): Promise<PhotoAnswer | null> {
    if (of === null) return null
    const answer = await readChatPhotos(place, rangeOf(next))
    return answer.status === 'ok' ? answer.value : null
  }

  function setTyping(names: string[]) {
    const next = steadyTyping(snapshot.typing, names)
    if (!sameNames(next, snapshot.typing)) emit({ typing: next })
  }

  // A lost send is found where a message of the caller's, with its words, is
  // here that wasn't when it began.
  function settleLost() {
    if (lost === null) return
    const { words, before, settling } = lost
    for (const item of list.byId.values()) {
      if (!item.author.is_self || item.body !== words || item.removed !== null || before.has(item.id)) continue
      // Said in another place, and only shown here.
      if (item.place) continue
      lost.found = true
      lost = null
      // While the send itself waits, it ends as any send does; after, the box
      // is told, and the thread stays where it is.
      emit(settling ? { newest: snapshot.newest + 1, sent: item.id } : { settled: { words } })
      return
    }
  }

  // There is no chat here for this person any more: everything read is let go.
  function over() {
    clearTimer()
    list = EMPTY_CHAT
    held = []
    lost = null
    inView = null
    emit({ ...blank(place), status: 'notFound' })
  }

  async function first() {
    const answer = await readFirst(place, at)
    if (closed) return
    if (answer.status === 'notFound') return over()
    if (answer.status === 'failed') return emit({ status: 'failed' })
    const { page } = answer
    asOf = page.as_of
    heardAt = asOf
    generation += 1
    const line = firstUnreadOf(page)
    const opening = mergeChat(EMPTY_CHAT, { type: 'first', items: page.items, older: page.older, newer: newerOf(page) })
    const photos = await photosFor(opening, wordIn(page))
    if (closed) return
    view = viewIn(page)
    word = wordIn(page)
    list = opening
    if (photos !== null) hold(photos, rangeOf(opening))
    marked = later(marked, beforeLine(list, line))
    show({
      status: 'loaded',
      subject: answer.subject,
      mayModerate: page.may_moderate,
      line,
      photosAlone: photosAloneIn(page),
      reached: reachedAt(list, held, line),
      landed: landedIn(page),
      mainChat: mainChatIn(page),
      opened: snapshot.opened + 1,
      typing: steadyTyping([], typingOf(page)),
      now: Date.now(),
    })
    // The group and the chat are read together, so a change between the two
    // is in the chat's lines alone.
    const said = newHistoryLine(page.items)
    if (said !== null && list.newer === null && said.kind !== historyKind()) {
      show({ subject: withHistory(said) })
      readGroupAgain()
    }
    schedule(CHAT_POLL_MS)
  }

  function clearTimer() {
    if (timer !== null) clearTimeout(timer)
    timer = null
  }

  function schedule(wait: number) {
    clearTimer()
    if (moved() || document.hidden) return
    timer = setTimeout(() => void run(), wait)
  }

  // One turn: a check, or the fresh first read owed, then the one it owes.
  async function run() {
    if (moved() || inFlight) return
    clearTimer()
    inFlight = true
    owed = false
    const served = waiting
    waiting = []
    let outcome = freshOwed ? await fresh() : againOwed ? await again() : await check()
    while (outcome === 'ok' && (freshOwed || againOwed) && !moved()) outcome = freshOwed ? await fresh() : await again()
    if (outcome === 'ok' && olderOwed && !moved()) outcome = await findOlder()
    inFlight = false
    for (const serve of served) serve()
    if (moved()) return
    if (outcome === 'notFound') return over()
    if (snapshot.checksFailing !== (outcome === 'failed')) emit({ checksFailing: outcome === 'failed' })
    if (owed) void run()
    else schedule(outcome === 'failed' ? CHAT_RETRY_MS : CHAT_POLL_MS)
  }

  // Resolves once a check that STARTED after this call has landed.
  function checkNow(): Promise<void> {
    return new Promise((resolve) => {
      if (moved()) return resolve()
      waiting.push(resolve)
      if (inFlight) owed = true
      else void run()
    })
  }

  type Landed = 'ok' | 'failed' | 'notFound'

  function isTyping(): boolean {
    return typingAt !== null && Date.now() - typingAt < TYPING_FRESH_MS
  }

  async function check(): Promise<Landed> {
    checksBegun += 1
    const begun = checksBegun
    const answer = await checkChat(place, asOf, isTyping())
    if (moved()) return 'ok'
    if (answer.status !== 'ok') {
      setTyping([])
      return answer.status
    }
    const { value } = answer
    setTyping(typingOf(value))
    if (value.may_moderate !== snapshot.mayModerate) {
      runsChanged(value.may_moderate)
      return 'ok'
    }
    if (value.truncated) {
      freshOwed = true
      groupOwed = true
      return 'ok'
    }
    if (viewIn(value) !== view) {
      againOwed = true
      return 'ok'
    }
    word = wordIn(value)
    if (mainChatIn(value) !== snapshot.mainChat) emit({ mainChat: mainChatIn(value) })
    const known = list.byId
    asOf = value.as_of
    const keep = new Set([...reactedAt].filter(([, at]) => at >= begun).map(([id]) => id))
    const next = mergeChat(list, {
      type: 'check',
      items: value.items,
      removed: value.removed,
      keep,
      asOf: value.as_of,
    })
    if (value.items.length === 0 && value.removed.length === 0 && next.byId.size === list.byId.size) {
      emit({ now: Date.now() })
      void followPhotos()
      return 'ok'
    }
    const brought = value.items.filter((item) => !known.has(item.id) && next.byId.get(item.id) === item)
    // From the answer and not from what is drawn: across a gap below, a line
    // is not added to it.
    const line = newHistoryLine(value.items)
    const closes = line !== null && line.kind !== HISTORY_OPENED
    list = closes ? mergeChat(next, { type: 'closed', line }) : next
    if (closes) held = photosWithin(held, { from: line.created_at, to: null })
    if (line !== null) followHistory(line)
    if (brought.some((item) => standsInside(held, item))) heldFor = ''
    show({
      now: Date.now(),
      ...(brought.some((item) => isSomeoneElsesMessage(item) && isBelowLine(item)) && { photosAlone: false }),
      ...(line !== null && { subject: withHistory(line) }),
      ...(closes && { earlier: 'idle', later: 'idle' }),
    })
    announce(brought)
    followSetting(brought)
    return 'ok'
  }

  function isBelowLine(item: ChatItem): boolean {
    return snapshot.line !== null && compareEntries(item, snapshot.line) > 0
  }

  // The latest line about past messages not yet acted on, all of them now
  // acted on: the server's lookback brings a line again.
  function newHistoryLine(items: ChatItem[]): ChatItem | null {
    const lines = items.filter((item) => isHistoryLine(item) && !historySeen.has(item.id))
    for (const item of lines) historySeen.add(item.id)
    return lines.reduce<ChatItem | null>(
      (latest, item) => (latest === null || compareEntries(item, latest) > 0 ? item : latest),
      null,
    )
  }

  function historyKind(): string | null {
    const { subject } = snapshot
    if (subject?.kind !== 'group') return null
    return subject.group.chat_history_open === true ? HISTORY_OPENED : HISTORY_CLOSED
  }

  // The group with the setting as a line says it, drawn with the line; the
  // group's own answer follows.
  function withHistory(line: ChatItem): ChatSubject | null {
    const { subject } = snapshot
    if (subject?.kind !== 'group') return subject
    return { kind: 'group', group: { ...subject.group, chat_history_open: line.kind === HISTORY_OPENED } }
  }

  // What a change asks for: closed, the chat read afresh and no page asked for
  // before it; opened, the pages walked back where there was no way back.
  function followHistory(line: ChatItem) {
    const open = line.kind === HISTORY_OPENED
    historyMoves += 1
    closing = !open
    olderOwed = open && list.older === null
    if (!open) {
      generation += 1
      freshOwed = true
    }
    readGroupAgain()
  }

  function readGroupAgain() {
    if (place.kind !== 'group') return
    groupOwed = false
    groupReads += 1
    const asked = groupReads
    void readGroup(place.id).then((answer) => {
      if (moved() || asked !== groupReads || answer.status !== 'loaded') return
      emit({ subject: { kind: 'group', group: answer.value } })
    })
  }

  // The pages from the newest back, past everything loaded, to the first that
  // holds something older: that much is added above, with the way to the rest.
  // One that fails is tried again after the next check.
  async function findOlder(): Promise<Landed> {
    const asked = generation
    const oldest = entriesOf(list)[0]
    let answer = await readNewest(place)
    for (;;) {
      if (moved() || asked !== generation) return 'ok'
      if (answer.status !== 'ok') return answer.status
      if (placesMoved(answer.value)) return 'ok'
      const { items, older } = answer.value
      const before = items.filter((item) => oldest === undefined || compareEntries(item, oldest) < 0)
      if (before.length > 0 || older === null) {
        olderOwed = false
        change({ type: 'earlier', items: before, older }, { now: Date.now() })
        return 'ok'
      }
      answer = await readEarlier(place, older)
    }
  }

  // The places shown here have changed since what is loaded was read: it is
  // read again, and the answer that said so is not taken.
  function placesMoved(value: ChatSaid): boolean {
    if (viewIn(value) === view) return false
    againOwed = true
    return true
  }

  // Everything loaded, read again: the pages from the newest back past where
  // it began, a gap below filled on the way. A change in the middle of it
  // begins it again.
  async function again(): Promise<Landed> {
    const asked = generation
    const until = list.from
    sentSince = []
    const stop = <T>(outcome: T): T => {
      sentSince = null
      return outcome
    }
    let answer = await readNewest(place, AGAIN_PAGE)
    let newest: ChatPage | null = null
    let items: ChatItem[] = []
    let older: string | null = null
    for (;;) {
      if (moved() || asked !== generation) return stop('ok')
      if (answer.status !== 'ok') return stop(answer.status)
      const page: ChatPage = answer.value
      if (page.may_moderate !== snapshot.mayModerate) {
        runsChanged(page.may_moderate)
        return stop('ok')
      }
      if (newest !== null && viewIn(page) !== viewIn(newest)) {
        newest = null
        items = []
        answer = await readNewest(place, AGAIN_PAGE)
        continue
      }
      newest ??= page
      items = [...items, ...page.items]
      older = page.older
      const oldest = oldestOf(page.items)
      if (older === null || (until !== null && oldest !== null && compareEntries(oldest, until) <= 0)) break
      answer = await readEarlier(place, older, AGAIN_PAGE)
    }
    const next = mergeChat(list, { type: 'first', items, older, newer: null })
    const photos = await photosFor(next, wordIn(newest))
    if (moved() || asked !== generation) return stop('ok')
    againOwed = false
    generation += 1
    view = viewIn(newest)
    word = wordIn(newest)
    asOf = newest.as_of
    heardAt = asOf
    list = mergeChat(list, { type: 'first', items, older, newer: null })
    held = []
    if (photos !== null) hold(photos, rangeOf(list))
    for (const item of sentSince ?? []) list = mergeChat(list, { type: 'sent', item })
    sentSince = null
    show({ earlier: 'idle', later: 'idle', opened: snapshot.opened + 1, mainChat: mainChatIn(newest), now: Date.now() })
    if (newHistoryLine(items) !== null) readGroupAgain()
    return 'ok'
  }

  async function fresh(): Promise<Landed> {
    sentSince = []
    const answer = await readOpen(place)
    const meanwhile = sentSince
    sentSince = null
    if (moved()) return 'ok'
    if (answer.status !== 'ok') return answer.status
    const { value } = answer
    if (value.may_moderate !== snapshot.mayModerate) runsChanged(value.may_moderate)
    freshOwed = false
    closing = false
    olderOwed = false
    againOwed = false
    generation += 1
    view = viewIn(value)
    word = wordIn(value)
    asOf = value.as_of
    heardAt = asOf
    const known = list.byId
    const line = firstUnreadOf(value)
    list = mergeChat(list, { type: 'first', items: value.items, older: value.older, newer: newerOf(value), forgetLeft })
    show({
      earlier: 'idle',
      later: 'idle',
      line,
      photosAlone: photosAloneIn(value),
      reached: reachedAt(list, held, line),
      opened: snapshot.opened + 1,
      mainChat: mainChatIn(value),
      now: Date.now(),
    })
    marked = later(marked, beforeLine(list, line))
    forgetLeft = false
    for (const item of meanwhile) {
      if (list.newer === null) change({ type: 'sent', item })
    }
    followSetting(value.items.filter((item) => !known.has(item.id)))
    if (newHistoryLine(value.items) !== null || groupOwed) readGroupAgain()
    return 'ok'
  }

  // The caller came to run the chat, or stopped: what they may see of it has
  // changed, so what they may no longer see goes now and the rest is read
  // again.
  function runsChanged(runs: boolean) {
    generation += 1
    freshOwed = true
    forgetLeft = runs
    if (runs) emit({ mayModerate: true, earlier: 'idle', later: 'idle' })
    else change({ type: 'heldGone' }, { mayModerate: false, earlier: 'idle', later: 'idle' })
  }

  function announce(brought: ChatItem[]) {
    const items = brought.filter(
      (item) => item.removed === null && canDraw(item) && (isLink(item) ? item.new === true : !item.author.is_self),
    )
    if (items.length === 0) return
    saidBy = checksBegun
    emit({ arrived: { batch: (snapshot.arrived?.batch ?? 0) + 1, items: [...items] } })
  }

  // A setting line that arrived while the chat is open: the gathering is read
  // again once, so the notice at the top follows the setting.
  function followSetting(brought: ChatItem[]) {
    if (place.kind !== 'gathering' || !brought.some(isSettingLine)) return
    void readChatGathering(place.id).then((answer) => {
      if (moved() || answer.status !== 'ok') return
      if (!viewOf(answer.value.caller_view).full) return
      emit({ subject: { kind: 'gathering', gathering: answer.value } })
    })
  }

  async function showEarlier(): Promise<void> {
    const { older } = list
    if (older === null || snapshot.status !== 'loaded' || snapshot.earlier === 'loading') return
    const asked = generation
    const moves = historyMoves
    emit({ earlier: 'loading' })
    const answer = await readEarlier(place, older)
    if (moved() || asked !== generation) return
    // Past messages opened meanwhile: that page may say there is nothing
    // before it, and now there may be.
    if (moves !== historyMoves) {
      snapshot = { ...snapshot, earlier: 'idle' }
      return showEarlier()
    }
    if (answer.status === 'notFound') return over()
    if (answer.status === 'failed') return emit({ earlier: 'failed' })
    if (answer.value.may_moderate !== snapshot.mayModerate) {
      runsChanged(answer.value.may_moderate)
      void checkNow()
      return
    }
    if (placesMoved(answer.value)) {
      emit({ earlier: 'idle' })
      void checkNow()
      return
    }
    change(
      { type: 'earlier', items: answer.value.items, older: answer.value.older },
      { earlier: 'idle', now: Date.now() },
    )
  }

  // The page below what is loaded, toward the newest: one at a time.
  async function showLater() {
    const { newer } = list
    if (newer === null || snapshot.status !== 'loaded' || snapshot.later === 'loading') return
    const asked = generation
    emit({ later: 'loading' })
    const answer = await readAfter(place, newer)
    if (moved() || asked !== generation) return
    if (answer.status === 'notFound') return over()
    if (answer.status === 'failed') return emit({ later: 'failed' })
    if (answer.value.may_moderate !== snapshot.mayModerate) {
      runsChanged(answer.value.may_moderate)
      void checkNow()
      return
    }
    if (placesMoved(answer.value)) {
      emit({ later: 'idle' })
      void checkNow()
      return
    }
    change(
      { type: 'after', items: answer.value.items, newer: newerOf(answer.value) },
      { later: 'idle', now: Date.now() },
    )
  }

  // The newest page, in place of what is loaded and with no line: the button
  // to the newest across a gap, and a send across one.
  async function readToNewest(): Promise<NewestResult> {
    const asked = historyMoves
    const answer = await readNewest(place)
    if (moved()) return 'over'
    // Past messages opened or closed meanwhile: that page is not theirs now.
    if (asked !== historyMoves) return readToNewest()
    if (answer.status === 'notFound') {
      over()
      return 'over'
    }
    if (answer.status === 'failed') return 'failed'
    const { value } = answer
    if (value.may_moderate !== snapshot.mayModerate) runsChanged(value.may_moderate)
    generation += 1
    closing = false
    olderOwed = false
    againOwed = false
    view = viewIn(value)
    word = wordIn(value)
    change(
      { type: 'first', items: value.items, older: value.older, newer: null },
      { earlier: 'idle', later: 'idle', line: null, now: Date.now() },
    )
    return 'ok'
  }

  async function goToNewest(): Promise<NewestResult> {
    if (moved()) return 'over'
    if (list.newer !== null) {
      const outcome = await readToNewest()
      if (outcome !== 'ok') return outcome
    }
    emit({ toNewest: snapshot.toNewest + 1 })
    return 'ok'
  }

  async function send(words: string): Promise<SendResult> {
    lost = null
    const before = new Set(list.byId.keys())
    const outcome = await sendMessage(place, words)
    if (moved()) return { status: 'over' }
    if (outcome.status === 'sent') {
      typingAt = null
      sentSince?.push(outcome.item)
      if (list.newer === null) {
        change({ type: 'sent', item: outcome.item }, { newest: snapshot.newest + 1, sent: outcome.item.id })
      } else {
        // A gap stands below: the newest page first, then the message in it.
        const { item } = outcome
        void readToNewest().then((read) => {
          if (read !== 'ok' || moved()) return
          change({ type: 'sent', item }, { newest: snapshot.newest + 1, sent: item.id })
        })
      }
      return { status: 'sent' }
    }
    if (outcome.status === 'notFound') {
      over()
      return { status: 'over' }
    }
    if (outcome.status === 'refused') return { status: 'refused', reason: outcome.reason }
    const mine = { words, before, found: false, settling: true }
    lost = mine
    settleLost()
    if (!mine.found) await checkNow()
    mine.settling = false
    if (moved()) return { status: 'over' }
    return mine.found ? { status: 'sent' } : { status: 'refused', reason: 'unreachable' }
  }

  async function remove(id: string): Promise<RemoveResult> {
    const outcome = await removeMessage(id)
    if (moved()) return 'over'
    if (outcome === 'refused' || outcome === 'unreachable') return outcome
    if (outcome === 'removed' && snapshot.mayModerate) void checkNow()
    else change({ type: 'left', id })
    return 'gone'
  }

  async function react(id: string, kind: ReactionKind, on: boolean): Promise<ReactResult> {
    const outcome = await setReaction(id, kind, on)
    if (moved()) return 'over'
    if (outcome.status === 'ok') {
      reactedAt.set(id, checksBegun)
      change({ type: 'reacted', id, reactions: outcome.reactions })
      return 'ok'
    }
    if (outcome.status === 'notFound') {
      void checkNow()
      return 'notFound'
    }
    return outcome.status
  }

  // The box's words: whether the caller is typing, for the next check.
  function typed(words: string) {
    typingAt = words.trim() === '' ? null : Date.now()
  }

  // How far the person has had in view, a message or a photo. A second's gap is
  // kept by a timer, so nothing but time opens it. Not while past messages have
  // closed and the chat is still to be read again: the line stands alone in the
  // view then, above nothing the person has reached.
  function markSeen(through: Position) {
    if (moved() || document.hidden || closing) return
    inView = later(inView, through)
    sendMark()
  }

  function markOwed(): Position | null {
    if (inView === null) return null
    return marked === null || compareEntries(inView, marked) > 0 ? inView : null
  }

  // While the tab is hidden the page may be frozen or gone before the second
  // has passed — a phone's app closed from the switcher never unmounts — so
  // one still owed goes at once, with keepalive, as soon as none is out.
  function sendMark() {
    const hiding = document.hidden
    if (closed || markOut || (!gapOpen && !hiding)) return
    const through = markOwed()
    if (through === null) return
    marked = through
    markOut = true
    gapOpen = false
    if (gapTimer !== null) clearTimeout(gapTimer)
    gapTimer = setTimeout(() => {
      gapTimer = null
      gapOpen = true
      sendMark()
    }, MARK_GAP_MS)
    void markRead(place, through.id, hiding).then((landed) => {
      markOut = false
      if (closed) return
      if (landed) clearIfNewest(through)
      sendMark()
    })
  }

  // The newest thing loaded, a message or a photo, is reached and nothing newer
  // is left: the dot for this chat goes now.
  function clearIfNewest(through: Position) {
    if (list.newer !== null) return
    const newest = newestOf(list, held)
    if (newest === null || compareEntries(through, newest) >= 0) clearOpenChat(place)
  }

  // On the tab's return, at once; straight after one left in flight. As it is
  // hidden, a mark still owed.
  function onVisibility() {
    if (document.hidden) {
      clearTimer()
      setTyping([])
      if (!moved()) sendMark()
      return
    }
    void checkNow()
  }

  document.addEventListener('visibilitychange', onVisibility)
  void first()

  return {
    close() {
      if (closed) return
      const stillOwed = snapshot.status === 'loaded' ? markOwed() : null
      closed = true
      clearTimer()
      if (gapTimer !== null) clearTimeout(gapTimer)
      document.removeEventListener('visibilitychange', onVisibility)
      for (const serve of waiting) serve()
      waiting = []
      if (stillOwed !== null) void markRead(place, stillOwed.id, true)
    },
    retry() {
      if (closed || snapshot.status !== 'failed') return
      emit({ status: 'loading' })
      void first()
    },
    showEarlier: () => void showEarlier(),
    showLater: () => void showLater(),
    send,
    // Not while the send is still being asked after: it would end as one that
    // never arrived though it was written, and be sent twice.
    forgetLost() {
      if (lost !== null && !lost.settling) lost = null
    },
    remove,
    react,
    goToNewest,
    typed,
    markSeen,
  }
}

export interface Chat extends ChatSnapshot {
  retry: () => void
  showEarlier: () => void
  showLater: () => void
  send: (words: string) => Promise<SendResult>
  forgetLost: () => void
  remove: (id: string) => Promise<RemoveResult>
  react: (id: string, kind: ReactionKind, on: boolean) => Promise<ReactResult>
  goToNewest: () => Promise<NewestResult>
  typed: (words: string) => void
  markSeen: (through: Position) => void
}

const OVER: SendResult = { status: 'over' }

// `at`: the message the address asks it to open at.
export function useChat(place: ChatPlace, at: string | null = null): Chat {
  const { kind, id } = place
  const key = placeKey(place)
  const [held, setHeld] = useState<ChatSnapshot | null>(null)
  const session = useRef<ChatSession | null>(null)

  useEffect(() => {
    const opened = openChat({ kind, id }, setHeld, at)
    session.current = opened
    return () => {
      opened.close()
      if (session.current === opened) session.current = null
    }
  }, [kind, id, at])

  const retry = useCallback(() => session.current?.retry(), [])
  const showEarlier = useCallback(() => session.current?.showEarlier(), [])
  const showLater = useCallback(() => session.current?.showLater(), [])
  const send = useCallback(async (words: string) => session.current?.send(words) ?? OVER, [])
  const forgetLost = useCallback(() => session.current?.forgetLost(), [])
  const remove = useCallback(async (item: string): Promise<RemoveResult> => session.current?.remove(item) ?? 'over', [])
  const react = useCallback(
    async (item: string, reaction: ReactionKind, on: boolean): Promise<ReactResult> =>
      session.current?.react(item, reaction, on) ?? 'over',
    [],
  )
  const goToNewest = useCallback(async (): Promise<NewestResult> => session.current?.goToNewest() ?? 'over', [])
  const typed = useCallback((words: string) => session.current?.typed(words), [])
  const markSeen = useCallback((through: Position) => session.current?.markSeen(through), [])

  // A snapshot for another place counts as loading.
  const shown = held !== null && held.key === key ? held : blank(place)
  return { ...shown, retry, showEarlier, showLater, send, forgetLost, remove, react, goToNewest, typed, markSeen }
}
