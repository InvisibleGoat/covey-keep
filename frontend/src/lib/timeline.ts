// A chat as it is drawn: its messages and the photos beside them, in one order
// of time (CK-117; decisions/2026-11-21-the-chat-who-reads-it-and-what-it-
// keeps.md §14). Pure, but for the one read of the photos.
//
// A ROW is what the thread draws: an entry — a message, a line, a held row —,
// a LINK, one for each run of a hidden place's messages with nothing between
// them, or a run of someone's PHOTOS. A new day stands between two rows, so it
// ends a run as anything else does.
//
// THE NAME of the place a row is from is drawn once for several in a row.
//
// PHOTOS ARE NOT MESSAGES. They are read by range beside what is loaded and
// taken whole in place of what was there, they move no cursor and no reading
// place, and they are new to nobody. No URL is in the answer: a picture's is
// minted as it is drawn (components/PhotoViewer.tsx::LazyThumbnail).
//
// The parts are named for a PLACE of the group: today every one is a gathering.
import {
  chatPath,
  compareEntries,
  isHiddenNow,
  isLink,
  linkCount,
  localDay,
  readAnswer,
  type ChatAnswer,
  type ChatItem,
  type ChatPlace,
  type ItemPlace,
  type Position,
} from './chat'
import type { MediaItem } from './media'

// --- the photos --------------------------------------------------------------------

export interface PhotoEntry {
  id: string
  kind: 'photos'
  at: string
  // Null in a place's own chat.
  place: ItemPlace | null
  // Whether the reader can read that place's chat: someone who only sees its
  // photos can't.
  opens_chat: boolean
  author: { display_name: string; is_self: boolean }
  count: number
  photo_ids: string[]
  photos: MediaItem[]
}

// A hidden place's photos, in the group's chat: where and when.
export interface PhotoLink {
  id: string
  kind: 'photos_link'
  at: string
  place: ItemPlace
}

export type PhotoAnswerItem = PhotoEntry | PhotoLink

export interface PhotoAnswer {
  entries: PhotoAnswerItem[]
  // The word a check's `photos` is held against.
  photos: string
}

// Both ends included; null, no end.
export interface PhotoRange {
  from: string | null
  to: string | null
}

export function readChatPhotos(place: ChatPlace, range: PhotoRange): Promise<ChatAnswer<PhotoAnswer>> {
  const ends = new URLSearchParams()
  if (range.from !== null) ends.set('from', range.from)
  if (range.to !== null) ends.set('to', range.to)
  const query = ends.toString()
  return readAnswer<PhotoAnswer>(
    `${chatPath(place)}/photos${query === '' ? '' : `?${query}`}`,
    (status) => status === 404,
  )
}

function instantOrder(a: string, b: string): number {
  return compareEntries({ created_at: a, id: '' }, { created_at: b, id: '' })
}

export function photosWithin(entries: PhotoAnswerItem[], range: PhotoRange): PhotoAnswerItem[] {
  return entries.filter(
    (entry) =>
      (range.from === null || instantOrder(entry.at, range.from) >= 0) &&
      (range.to === null || instantOrder(entry.at, range.to) <= 0),
  )
}

// --- the rows ------------------------------------------------------------------------

interface Standing {
  id: string
  created_at: string
}

export type Row =
  | (Standing & { kind: 'entry'; item: ChatItem; named: boolean })
  // `last` is the newest message the line stands for, `fresh` how many of its
  // `count` are new to the reader in that place's own chat, `hidden` whether the
  // place is hidden from anyone now.
  | (Standing & { kind: 'link'; place: ItemPlace; last: Position; count: number; fresh: number; hidden: boolean })
  | (Standing & { kind: 'photosLink'; place: ItemPlace })
  | (Standing & { kind: 'photos'; entry: PhotoEntry; named: boolean })

function placeOf(row: Row | undefined): string | null {
  if (row?.kind === 'entry') return row.item.place?.id ?? null
  return row?.kind === 'photos' ? (row.entry.place?.id ?? null) : null
}

export function rowsOf(items: ChatItem[], photos: PhotoAnswerItem[], zone: string): Row[] {
  const standing: (Standing & { of: ChatItem | PhotoAnswerItem })[] = [
    ...items.map((item) => ({ id: item.id, created_at: item.created_at, of: item })),
    ...photos.map((entry) => ({ id: entry.id, created_at: entry.at, of: entry })),
  ].sort(compareEntries)

  const rows: Row[] = []
  let day: string | null = null
  for (const { id, created_at, of } of standing) {
    const today = localDay(created_at, zone)
    const before = today === day ? rows[rows.length - 1] : undefined
    day = today
    if ('at' in of) {
      if (of.kind === 'photos') {
        const named = of.place !== null && placeOf(before) !== of.place.id
        rows.push({ kind: 'photos', id, created_at, entry: of, named })
      } else if (of.kind === 'photos_link' && !(before?.kind === 'photosLink' && before.place.id === of.place.id)) {
        rows.push({ kind: 'photosLink', id, created_at, place: of.place })
      }
      continue
    }
    if (isLink(of)) {
      const fresh = of.new === true ? 1 : 0
      if (before?.kind === 'link' && before.place.id === of.place.id) {
        rows[rows.length - 1] = { ...before, last: { id, created_at }, count: before.count + 1, fresh: before.fresh + fresh }
      } else {
        const hidden = isHiddenNow(of)
        rows.push({ kind: 'link', id, created_at, place: of.place, last: { id, created_at }, count: 1, fresh, hidden })
      }
      continue
    }
    rows.push({ kind: 'entry', id, created_at, item: of, named: of.place != null && placeOf(before) !== of.place.id })
  }
  return rows
}

// The message a row says its reader has reached, once the row has been in
// view: photos are no message.
export function reachedBy(row: Row): string | null {
  if (row.kind === 'entry') return row.item.id
  return row.kind === 'link' ? row.last.id : null
}

// A row that is a live message from someone else: what the button to the
// newest carries its dot for. A link is new in its own chat alone.
export function isNewsFromSomeoneElse(row: Row): boolean {
  return row.kind === 'entry' && row.item.kind === 'message' && row.item.removed === null && !row.item.author.is_self
}

// --- the words: CK-117's kickoff, approved by Steven on 2026-12-26 ----------------------

// After the name it follows.
export function addedWords(count: number): string {
  return count === 1 ? 'added a photo' : `added ${count} photos`
}
// Of a hidden place's: whether they were seen is not known, so never *new*.
export const PHOTOS = 'Photos'

// What a link row's line leads with, before the place's name.
export function leadOf(row: Row & { kind: 'link' | 'photosLink' }): string {
  return row.kind === 'link' ? linkCount(row.count, row.fresh) : PHOTOS
}
