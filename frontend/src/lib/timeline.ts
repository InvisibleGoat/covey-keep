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
// taken whole in place of what was there, and they move no cursor. No URL is in
// the answer: a picture's is minted as it is drawn
// (components/PhotoViewer.tsx::LazyThumbnail).
//
// BUT THEY ARE NEW AS A MESSAGE IS (CK-118). A row of someone's photos stands
// where the first was added and ENDS at the newest (`through`, `endOf`): that is
// how far a reader who has seen the row has come, and a row that grew is new
// again until it is seen. A hidden place's photos are new in that place's own
// chat alone, so their line says so and reaches nothing here.
//
// The parts are named for a PLACE of the group: today every one is a gathering.
import {
  A_HIDDEN_GATHERING,
  atStart,
  chatPath,
  compareEntries,
  isHiddenNow,
  isLink,
  linkCount,
  localDay,
  NEW_PHOTOS,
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
  // The newest of them. An API from before CK-118 sends none, and takes no
  // photo as a reading place.
  through?: { id: string; at: string }
}

// A hidden place's photos, in the group's chat: where, when, and whether any is
// new to the reader in that place's own chat.
export interface PhotoLink {
  id: string
  kind: 'photos_link'
  at: string
  place: ItemPlace
  new?: boolean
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

// Someone's photos end at the newest of them, or null where that isn't said.
export function newestOf(entry: PhotoAnswerItem): Position | null {
  if (entry.kind !== 'photos' || entry.through === undefined) return null
  return { created_at: entry.through.at, id: entry.through.id }
}

// The place of the newest photo held here in full, which is how far whoever has
// seen all of them has come.
export function newestPhoto(entries: PhotoAnswerItem[]): Position | null {
  return entries.reduce<Position | null>((newest, entry) => {
    const end = newestOf(entry)
    return end !== null && (newest === null || compareEntries(end, newest) > 0) ? end : newest
  }, null)
}

// Whether something shown stands between one entry's photos, so that they are
// no longer one run.
export function standsInside(entries: PhotoAnswerItem[], item: Position): boolean {
  return entries.some((entry) => {
    const end = newestOf(entry)
    return end !== null && compareEntries({ created_at: entry.at, id: entry.id }, item) < 0 && compareEntries(item, end) < 0
  })
}

// --- what arrived ----------------------------------------------------------------------

export interface PhotosArrived {
  entry: PhotoAnswerItem
  count: number
}

// The server's lookback (backend/app/api/chat.py::CHAT_LOOKBACK): a photo is
// published a moment before it can be read.
const LOOKBACK_MS = 10_000

// Other people's photos among `after` that `before` hadn't, added since the
// server's instant `since`: what a check brought, and never what a wider range
// did or one put back where it stood. A run cut in two, or two made one, brings
// nothing. A hidden place's are said where they have come to be new.
export function photosBrought(before: PhotoAnswerItem[], after: PhotoAnswerItem[], since: string): PhotosArrived[] {
  const known = new Set(before.flatMap((entry) => (entry.kind === 'photos' ? entry.photo_ids : [])))
  const links = new Map(before.flatMap((entry) => (entry.kind === 'photos_link' ? [[entry.id, entry.new === true]] : [])))
  const recent = (instant: string) => Date.parse(instant) >= Date.parse(since) - LOOKBACK_MS
  return after.flatMap((entry): PhotosArrived[] => {
    if (entry.kind === 'photos_link') {
      if (entry.new !== true) return []
      const was = links.get(entry.id)
      return was === false || (was === undefined && recent(entry.at)) ? [{ entry, count: 1 }] : []
    }
    const end = newestOf(entry)
    if (entry.kind !== 'photos' || entry.author.is_self || end === null || !recent(end.created_at)) return []
    // From after the last one known: one put back stands among those.
    const count = entry.photo_ids.length - 1 - entry.photo_ids.findLastIndex((id) => known.has(id))
    return count > 0 ? [{ entry, count }] : []
  })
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
  | (Standing & { kind: 'photosLink'; place: ItemPlace; fresh: boolean })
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
      } else if (of.kind === 'photos_link') {
        const fresh = of.new === true
        if (before?.kind === 'photosLink' && before.place.id === of.place.id) {
          if (fresh) rows[rows.length - 1] = { ...before, fresh }
        } else rows.push({ kind: 'photosLink', id, created_at, place: of.place, fresh })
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

// How far a row says its reader has come, once it has been in view: a message
// itself, a link its newest message, someone's photos the newest of them. A
// hidden place's photos, and an older API's, say nothing.
export function reachedBy(row: Row): Position | null {
  if (row.kind === 'photosLink') return null
  if (row.kind === 'link') return row.last
  return row.kind === 'photos' ? newestOf(row.entry) : { id: row.id, created_at: row.created_at }
}

// Where a row ends, for what is new: someone's photos at the newest of them,
// anything else where it stands.
export function endOf(row: Row): Position {
  return (row.kind === 'photos' ? newestOf(row.entry) : null) ?? { id: row.id, created_at: row.created_at }
}

// A row that is a live message or photos from someone else: what the button to
// the newest carries its dot for. A link is new in its own chat alone.
export function isNewsFromSomeoneElse(row: Row): boolean {
  if (row.kind === 'photos') return !row.entry.author.is_self && newestOf(row.entry) !== null
  return row.kind === 'entry' && isSomeoneElsesMessage(row.item)
}

export function isSomeoneElsesMessage(item: ChatItem): boolean {
  return item.kind === 'message' && item.removed === null && !item.author.is_self
}

// --- the words: CK-117's kickoff, approved by Steven on 2026-12-26 ----------------------

// After the name it follows.
export function addedWords(count: number): string {
  return count === 1 ? 'added a photo' : `added ${count} photos`
}
// Of a hidden place's.
export const PHOTOS = 'Photos'

// What a link row's line leads with, before the place's name.
export function leadOf(row: Row & { kind: 'link' | 'photosLink' }): string {
  if (row.kind === 'link') return linkCount(row.count, row.fresh)
  return row.fresh ? NEW_PHOTOS : PHOTOS
}

// --- the words: CK-118's kickoff, approved by Steven on 2026-12-26 ----------------------

// Read out as photos arrive.
export function spokenPhotos({ entry, count }: PhotosArrived): string {
  if (entry.kind === 'photos_link') return `${NEW_PHOTOS} in ${entry.place.name}${A_HIDDEN_GATHERING}`
  const words = `${atStart(entry.author.display_name)} ${addedWords(count)}`
  return entry.place === null ? words : `${words} in ${entry.place.name}`
}
