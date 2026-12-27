// CK-117 — a chat's rows (lib/timeline.ts): the messages and the photos beside
// them in one order, a hidden place's runs as one line each, a place's name
// once for several in a row; what each row says a reader has reached; the
// range of photos asked for; and the approved words as literals.
import { describe, expect, test } from 'vitest'
import { chatItem } from '../test-support/chat'
import type { ChatItem, ItemPlace } from './chat'
import {
  addedWords,
  endOf,
  isNewsFromSomeoneElse,
  leadOf,
  photosBrought,
  photosWithin,
  reachedBy,
  rowsOf,
  spokenPhotos,
  type PhotoAnswerItem,
  type PhotoEntry,
  type PhotoLink,
  type Row,
} from './timeline'

const DINNER: ItemPlace = { id: 'x-1', name: 'Dinner' }
const PICNIC: ItemPlace = { id: 'x-4', name: 'Picnic' }
const at = (minute: number, day = 24) => `2026-11-${day}T12:${String(minute).padStart(2, '0')}:00.000000+00:00`

const own = (id: string, minute: number) => chatItem(id, { created_at: at(minute) })
const from = (id: string, minute: number, place = DINNER) => chatItem(id, { created_at: at(minute), place })
const link = (id: string, minute: number, fresh = true, place = DINNER, day = 24): ChatItem =>
  chatItem(id, {
    kind: 'link',
    created_at: at(minute, day),
    author: { display_name: '', is_self: false },
    body: null,
    place,
    new: fresh,
    may_remove: false,
  })
const photos = (id: string, minute: number, place: ItemPlace | null = DINNER): PhotoEntry => ({
  id,
  kind: 'photos',
  at: at(minute),
  place,
  opens_chat: true,
  author: { display_name: 'Leo Brandt', is_self: false },
  count: 1,
  photo_ids: [id],
  photos: [],
})
// As the API says it since CK-118: the newest of the run, up to which it is read.
const run = (id: string, minute: number, until: number, over: Partial<PhotoEntry> = {}): PhotoEntry => ({
  ...photos(id, minute),
  count: 2,
  photo_ids: [id, `${id}-last`],
  through: { id: `${id}-last`, at: at(until) },
  ...over,
})
const photosLink = (id: string, minute: number, place = DINNER, fresh?: boolean): PhotoLink => ({
  id,
  kind: 'photos_link',
  at: at(minute),
  place,
  ...(fresh !== undefined && { new: fresh }),
})

const drawn = (items: ChatItem[], beside: PhotoAnswerItem[] = []) => rowsOf(items, beside, 'UTC')
const shape = (rows: Row[]) =>
  rows.map((row) =>
    row.kind === 'link'
      ? `link ${row.place.name} ${row.fresh}/${row.count}`
      : row.kind === 'photosLink'
        ? `photosLink ${row.place.name}`
        : `${row.kind} ${row.id}${row.named ? ' named' : ''}`,
  )

describe('the rows', () => {
  test('messages and photos stand in one order of time, whichever list they came in', () => {
    const rows = drawn([own('a', 1), own('c', 5), from('b', 3)], [photos('p', 4), photos('q', 0)])
    expect(rows.map((row) => row.id)).toEqual(['q', 'a', 'b', 'p', 'c'])
  })

  test('a place’s name is drawn once for several in a row, its photos among them, and again after anything else', () => {
    const rows = drawn(
      [from('a', 1), from('b', 2), own('c', 4), from('d', 5), from('e', 6, PICNIC), from('f', 7)],
      [photos('p', 3)],
    )
    expect(shape(rows)).toEqual([
      'entry a named',
      'entry b',
      'photos p',
      'entry c',
      'entry d named',
      'entry e named',
      'entry f named',
    ])
  })

  test('a chat’s own messages, and its own photos, carry no name', () => {
    expect(shape(drawn([own('a', 1)], [photos('p', 2, null)]))).toEqual(['entry a', 'photos p'])
  })

  test('a hidden place’s messages with nothing between them are one line, which says how many are new where any is', () => {
    const [row, ...rest] = drawn([link('a', 1, false), link('b', 2), link('c', 3)])
    expect(rest).toEqual([])
    expect(row).toMatchObject({ kind: 'link', id: 'a', created_at: at(1), last: { id: 'c', created_at: at(3) }, count: 3, fresh: 2 })
  })

  test('a line says whether its place is hidden now, and an older API’s says it is', () => {
    const says = (hidden_now?: boolean) => drawn([{ ...link('a', 1), hidden_now }, { ...link('b', 2), hidden_now }])
    expect(says(true)).toMatchObject([{ kind: 'link', count: 2, hidden: true }])
    expect(says(false)).toMatchObject([{ kind: 'link', count: 2, hidden: false }])
    expect(says()).toMatchObject([{ kind: 'link', count: 2, hidden: true }])
  })

  test('anything between them breaks the run: a message, another hidden place, a photo', () => {
    expect(shape(drawn([link('a', 1), own('b', 2), link('c', 3)]))).toEqual(['link Dinner 1/1', 'entry b', 'link Dinner 1/1'])
    expect(shape(drawn([link('a', 1), link('b', 2, true, PICNIC), link('c', 3)]))).toEqual([
      'link Dinner 1/1',
      'link Picnic 1/1',
      'link Dinner 1/1',
    ])
    expect(shape(drawn([link('a', 1), link('c', 3)], [photosLink('p', 2)]))).toEqual([
      'link Dinner 1/1',
      'photosLink Dinner',
      'link Dinner 1/1',
    ])
  })

  test('so does a new day, which is drawn between them', () => {
    const rows = drawn([link('a', 59), link('b', 1, true, DINNER, 25)])
    expect(rows).toHaveLength(2)
    // And the day is the zone's: midnight in the profile's zone, not in UTC.
    const late = [
      { ...link('a', 0), created_at: '2026-11-24T09:59:00+00:00' },
      { ...link('b', 0), created_at: '2026-11-24T10:01:00+00:00' },
    ]
    expect(rowsOf(late, [], 'Pacific/Honolulu')).toHaveLength(2)
    expect(rowsOf(late, [], 'UTC')).toHaveLength(1)
  })

  test('a hidden place’s photos in a row are one line', () => {
    expect(shape(drawn([], [photosLink('p', 1), photosLink('q', 2)]))).toEqual(['photosLink Dinner'])
  })

  test('one line for a hidden place’s photos says they are new where any of it is', () => {
    const says = (...fresh: (boolean | undefined)[]) =>
      drawn([], fresh.map((one, n) => photosLink(`p${n}`, n, DINNER, one)))
    expect(says(false, true)).toMatchObject([{ kind: 'photosLink', id: 'p0', fresh: true }])
    expect(says(true, false)).toMatchObject([{ kind: 'photosLink', id: 'p0', fresh: true }])
    expect(says(false, false)).toMatchObject([{ kind: 'photosLink', fresh: false }])
    // An older API's says nothing of it, and nothing is claimed.
    expect(says(undefined)).toMatchObject([{ kind: 'photosLink', fresh: false }])
  })

  test('an entry this build doesn’t know is not drawn as anything', () => {
    const odd = { ...photosLink('p', 1), kind: 'albums' } as unknown as PhotoAnswerItem
    expect(drawn([own('a', 0)], [odd]).map((row) => row.id)).toEqual(['a'])
  })
})

describe('what a row says its reader has reached', () => {
  test('a message itself, a link its newest message, someone’s photos the newest of them, a hidden place’s nothing', () => {
    const rows = drawn([own('a', 1), link('b', 2), link('c', 3)], [run('p', 4, 6), photosLink('q', 7, DINNER, true)])
    expect(rows.map(reachedBy)).toEqual([
      { id: 'a', created_at: at(1) },
      { id: 'c', created_at: at(3) },
      { id: 'p-last', created_at: at(6) },
      null,
    ])
    // An older API doesn't say which is the newest, and would refuse it.
    expect(drawn([], [photos('p', 4)]).map(reachedBy)).toEqual([null])
  })

  test('someone else’s live message is news below the view, and so are their photos: no link, and none of one’s own', () => {
    const me = { display_name: 'Ann Mercer', is_self: true }
    const rows = drawn(
      [chatItem('m', { created_at: at(0), author: me }), own('a', 1), link('b', 2)],
      [run('p', 4, 5), photosLink('q', 6, DINNER, true), run('r', 7, 8, { author: me }), photos('s', 9)],
    )
    expect(rows.map(isNewsFromSomeoneElse)).toEqual([false, true, false, true, false, false, false])
  })

  test('photos end at the newest of them, and everything else where it stands', () => {
    const rows = drawn([own('a', 1), link('b', 2), link('c', 3)], [run('p', 4, 6), photos('q', 7)])
    expect(rows.map((row) => endOf(row))).toEqual([
      { id: 'a', created_at: at(1) },
      { id: 'b', created_at: at(2) },
      { id: 'p-last', created_at: at(6) },
      { id: 'q', created_at: at(7) },
    ])
  })
})

test('the photos of a range are those standing inside it, both ends included', () => {
  const all = [photos('p', 1), photos('q', 3), photos('r', 5)]
  const ids = (range: { from: string | null; to: string | null }) => photosWithin(all, range).map((one) => one.id)
  expect(ids({ from: null, to: null })).toEqual(['p', 'q', 'r'])
  expect(ids({ from: at(3), to: null })).toEqual(['q', 'r'])
  expect(ids({ from: null, to: at(3) })).toEqual(['p', 'q'])
  expect(ids({ from: at(2), to: at(4) })).toEqual(['q'])
})

// What a check brought of the photos, for whoever is read to.
describe('the photos that arrived', () => {
  const since = '2026-11-24T12:30:00.000000+00:00'
  const ids = (...all: string[]) => ({ photo_ids: all, count: all.length })
  const brought = (before: PhotoAnswerItem[], after: PhotoAnswerItem[]) =>
    photosBrought(before, after, since).map(({ entry, count }) => [entry.id, count])

  test('a new run is all of it, and a run that grew is what it grew by', () => {
    expect(brought([], [run('p', 31, 32, ids('p', 'q'))])).toEqual([['p', 2]])
    const was = run('p', 20, 21, ids('p', 'q'))
    expect(brought([was], [run('p', 20, 31, ids('p', 'q', 'r', 's'))])).toEqual([['p', 2]])
    expect(brought([was], [was])).toEqual([])
  })

  test('a run cut in two, or put together again, brings nothing', () => {
    const whole = run('p', 31, 33, ids('p', 'q', 'r'))
    const cut = [run('p', 31, 32, ids('p', 'q')), run('r', 33, 33, ids('r'))]
    expect(brought([whole], cut)).toEqual([])
    expect(brought(cut, [whole])).toEqual([])
  })

  test('one’s own are not said, nor what was there before: a wider range, or one put back', () => {
    expect(brought([], [run('p', 31, 32, { author: { display_name: 'Ann Mercer', is_self: true } })])).toEqual([])
    expect(brought([], [run('p', 10, 20)])).toEqual([])
    expect(brought([run('p', 20, 21, ids('p', 'r'))], [run('p', 20, 21, ids('p', 'q', 'r'))])).toEqual([])
    // Nor an older API's, which doesn't say when the newest was added.
    expect(brought([], [photos('p', 31)])).toEqual([])
  })

  test('one put back beside one just added is not counted with it', () => {
    expect(brought([run('p', 20, 21, ids('p', 'r'))], [run('p', 20, 31, ids('p', 'q', 'r', 's'))])).toEqual([['p', 1]])
  })

  test('a hidden place’s, where they are new: just added, or new since', () => {
    expect(brought([], [photosLink('l', 31, DINNER, true)])).toEqual([['l', 1]])
    expect(brought([], [photosLink('l', 31, DINNER, false)])).toEqual([])
    expect(brought([], [photosLink('l', 10, DINNER, true)])).toEqual([])
    expect(brought([photosLink('l', 10, DINNER, false)], [photosLink('l', 10, DINNER, true)])).toEqual([['l', 1]])
    expect(brought([photosLink('l', 10, DINNER, true)], [photosLink('l', 10, DINNER, true)])).toEqual([])
  })
})

test('the words', () => {
  expect(addedWords(1)).toBe('added a photo')
  expect(addedWords(6)).toBe('added 6 photos')
  const pictures = (fresh?: boolean) => leadOf(drawn([], [photosLink('p', 1, DINNER, fresh)])[0] as Row & { kind: 'photosLink' })
  expect(pictures(true)).toBe('New photos')
  expect(pictures(false)).toBe('Photos')
  expect(pictures()).toBe('Photos')
  const said = (entry: PhotoEntry, count: number) => spokenPhotos({ entry, count })
  expect(said(photos('p', 1), 1)).toBe('Leo Brandt added a photo in Dinner')
  expect(said(photos('p', 1), 3)).toBe('Leo Brandt added 3 photos in Dinner')
  expect(said(photos('p', 1, null), 1)).toBe('Leo Brandt added a photo')
  expect(said(photos('p', 1, null), 12)).toBe('Leo Brandt added 12 photos')
  const gone = { ...photos('p', 1), author: { display_name: 'a former member', is_self: false } }
  expect(said(gone, 1)).toBe('A former member added a photo in Dinner')
  expect(spokenPhotos({ entry: photosLink('p', 1, DINNER, true), count: 1 })).toBe('New photos in Dinner, a hidden gathering')
  const lead = (items: ChatItem[]) => leadOf(drawn(items)[0] as Row & { kind: 'link' })
  expect(lead([link('a', 1)])).toBe('New message')
  expect(lead([link('a', 1), link('b', 2)])).toBe('2 new messages')
  expect(lead([link('a', 1, false)])).toBe('1 message')
  expect(lead([link('a', 1, false), link('b', 2, false)])).toBe('2 messages')
})
