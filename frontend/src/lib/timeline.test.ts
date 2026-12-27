// CK-117 — a chat's rows (lib/timeline.ts): the messages and the photos beside
// them in one order, a hidden place's runs as one line each, a place's name
// once for several in a row; what each row says a reader has reached; the
// range of photos asked for; and the approved words as literals.
import { describe, expect, test } from 'vitest'
import { chatItem } from '../test-support/chat'
import type { ChatItem, ItemPlace } from './chat'
import {
  addedWords,
  isNewsFromSomeoneElse,
  leadOf,
  photosWithin,
  reachedBy,
  rowsOf,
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
const photosLink = (id: string, minute: number, place = DINNER): PhotoLink => ({ id, kind: 'photos_link', at: at(minute), place })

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

  test('an entry this build doesn’t know is not drawn as anything', () => {
    const odd = { ...photosLink('p', 1), kind: 'albums' } as unknown as PhotoAnswerItem
    expect(drawn([own('a', 0)], [odd]).map((row) => row.id)).toEqual(['a'])
  })
})

describe('what a row says its reader has reached', () => {
  test('a message itself, a link its newest message, photos nothing', () => {
    const [message, hidden, pictures, hiddenPictures] = drawn(
      [own('a', 1), link('b', 2), link('c', 3)],
      [photos('p', 4), photosLink('q', 5)],
    )
    expect([message, hidden, pictures, hiddenPictures].map(reachedBy)).toEqual(['a', 'c', null, null])
  })

  test('only someone else’s live message is news below the view: no link and no photos', () => {
    const self = chatItem('m', { created_at: at(0), author: { display_name: 'Ann Mercer', is_self: true } })
    const rows = drawn([self, own('a', 1), link('b', 2)], [photos('p', 4)])
    expect(rows.map(isNewsFromSomeoneElse)).toEqual([false, true, false, false])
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

test('the words', () => {
  expect(addedWords(1)).toBe('added a photo')
  expect(addedWords(6)).toBe('added 6 photos')
  // Seen or not: nothing says which, so the line never claims they are new.
  expect(leadOf(drawn([], [photosLink('p', 1)])[0] as Row & { kind: 'photosLink' })).toBe('Photos')
  const lead = (items: ChatItem[]) => leadOf(drawn(items)[0] as Row & { kind: 'link' })
  expect(lead([link('a', 1)])).toBe('New message')
  expect(lead([link('a', 1), link('b', 2)])).toBe('2 new messages')
  expect(lead([link('a', 1, false)])).toBe('1 message')
  expect(lead([link('a', 1, false), link('b', 2, false)])).toBe('2 messages')
})
