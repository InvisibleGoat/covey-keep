// CK-118 — a photo counts as new in the chat (the kickoff approved by Steven on
// 2026-12-26), through the app's real route table with the REAL AuthProvider:
// where a chat opens and the words of its line, the reading place a photo in
// view moves, the dot on the button to the newest, what is read out, the Chat
// card, and a hidden gathering's photos, which light nothing here. What is new
// is the server's to say (backend/tests/test_chat_new_photos.py); that all of
// these agree with it, and with each other, is what these pin.
//
// jsdom has no layout: a row is 100 tall in a view 400 tall, the line and the
// day's own line among them (test-support/chatWorld.ts::stubGeometry).
import { act, cleanup, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, test } from 'vitest'
import { chatsNewNow, isNew } from '../lib/chatsNew'
import { formatTime } from '../lib/datetime'
import type { MediaItem } from '../lib/media'
import type { PhotoAnswerItem, PhotoEntry, PhotoLink } from '../lib/timeline'
import {
  asked,
  chatOf,
  check,
  endWorld,
  LEO,
  live,
  marksAsked,
  ME,
  mine,
  NOW,
  observers,
  openChatAt,
  quiet,
  renderApp,
  said,
  say,
  setHidden,
  startWorld,
  stubGeometry,
  stubObservers,
  stubScreen,
  thread,
  world,
  ZONE,
} from '../test-support/chatWorld'

const GROUP = '/groups/g-1/chat'
const DINNER = { id: 'x-1', name: 'Dinner' }
const g1 = () => chatOf('group:g-1')
const x1 = () => chatOf('gathering:x-1')
const flat = (words: string | null | undefined) => (words ?? '').replace(/\s+/g, ' ').trim()
const rowOf = (id: string) => screen.getByText(`The words of ${id}`).closest('li')!
const photoRows = () => [...thread().querySelectorAll<HTMLElement>('.photorow')]
const line = () => thread().querySelector('.newline')
const linkRows = () => [...thread().querySelectorAll('.placerow')].map((row) => flat(row.textContent))
const told = () => [...(live()?.querySelectorAll('p') ?? [])].map((p) => flat(p.textContent))
const jump = () => screen.queryByRole<HTMLButtonElement>('button', { name: /^Go to the newest message/ })
const marks = () => marksAsked().map((call) => (call.body as { through: string }).through)
const pause = (ms: number) => act(async () => void (await new Promise((resolve) => setTimeout(resolve, ms))))

const instant = (minutes: number) => new Date(NOW - minutes * 60_000).toISOString()

function picture(id: string): MediaItem {
  return {
    id,
    gathering_id: 'x-1',
    occurrence_id: null,
    status: 'ready',
    publication_state: 'live',
    upload_content_type: 'image/jpeg',
    upload_size_bytes: 1000,
    uploaded_at: instant(30),
    created_at: instant(30),
    uploader_display_name: LEO,
    is_own: false,
    removed_at: null,
    filename: `${id}.jpg`,
    caption: null,
    tags: [],
    published_at: instant(30),
    failure_reason: null,
  }
}

// Someone's photos: the first so many minutes ago, the newest `until`.
function added(ids: string[], minutes: number, until: number, over: Partial<PhotoEntry> = {}): PhotoEntry {
  return {
    id: ids[0],
    kind: 'photos',
    at: instant(minutes),
    through: { id: ids[ids.length - 1], at: instant(until) },
    place: DINNER,
    opens_chat: true,
    author: { display_name: LEO, is_self: false },
    count: ids.length,
    photo_ids: ids,
    photos: ids.slice(0, 4).map(picture),
    ...over,
  }
}
const MINE = { author: { display_name: ME, is_self: true } }
const hiddenOnes = (id: string, minutes: number, fresh: boolean): PhotoLink => ({
  id,
  kind: 'photos_link',
  at: instant(minutes),
  place: DINNER,
  new: fresh,
})

let words = 0
function withPhotos(key: string, photos: PhotoAnswerItem[]) {
  words += 1
  Object.assign(chatOf(key), { photos, photosWord: `w${words}` })
}
const five = () => Array.from({ length: 5 }, (_, n) => said(`a${n}`, 60 - n))
const ten = () => Array.from({ length: 10 }, (_, n) => said(`a${n}`, 60 - n))

beforeEach(() => {
  startWorld()
  let made = 0
  Object.assign(URL, { createObjectURL: () => `blob:stub-${(made += 1)}`, revokeObjectURL: () => {} })
})

afterEach(() => {
  cleanup()
  endWorld()
})

describe('where a chat opens', () => {
  test('at the first new photo, under New photos where nothing below but photos is new', async () => {
    g1().items = ten()
    withPhotos('group:g-1', [added(['p1'], 40, 40), added(['q1'], 39, 39), added(['r1'], 38, 38), added(['s1'], 37, 37)])
    g1().photoNews = { first: { id: 'p1', at: instant(40) }, fresh: true }
    const scroll = stubGeometry()
    await openChatAt(GROUP)
    expect(line()!.textContent).toBe('New photos')
    expect(line()!.nextElementSibling).toBe(photoRows()[0])
    expect(scroll.place(line()!).top).toBe(0)
  })

  test('above the row it is in, where some of that row had been seen', async () => {
    g1().items = five()
    withPhotos('group:g-1', [added(['p1', 'p2', 'p3'], 40, 38)])
    g1().photoNews = { first: { id: 'p3', at: instant(38) }, fresh: true }
    await openChatAt(GROUP)
    expect(line()!.nextElementSibling).toBe(photoRows()[0])
  })

  test('New messages where a message is new too, whichever comes first', async () => {
    g1().items = [...five(), said('b', 20)]
    withPhotos('group:g-1', [added(['p1'], 40, 40)])
    g1().firstUnread = 'b'
    g1().photoNews = { first: { id: 'p1', at: instant(40) }, fresh: true }
    await openChatAt(GROUP)
    expect(line()!.textContent).toBe('New messages')
    expect(line()!.nextElementSibling).toBe(photoRows()[0])
  })

  test('New photos over a message read already, and New messages once one arrives beneath it', async () => {
    g1().items = [...five(), said('read-there', 20)]
    withPhotos('group:g-1', [added(['p1'], 40, 40)])
    g1().photoNews = { first: { id: 'p1', at: instant(40) }, fresh: true }
    await openChatAt(GROUP)
    expect(line()!.textContent).toBe('New photos')
    say('group:g-1', mine('m', 1))
    await check()
    expect(line()!.textContent).toBe('New photos')
    say('group:g-1', said('new', 0))
    await check()
    expect(line()!.textContent).toBe('New messages')
    expect(line()!.nextElementSibling).toBe(photoRows()[0])
  })

  test('a chat with photos and no message opens at them', async () => {
    withPhotos('group:g-1', [added(['p1'], 40, 40, MINE), added(['q1'], 30, 30)])
    g1().photoNews = { first: { id: 'q1', at: instant(30) }, fresh: true }
    await openChatAt(GROUP)
    expect(line()!.nextElementSibling).toBe(photoRows()[1])
  })
})

describe('the reading place', () => {
  test('a photo row in view moves it to the newest of its photos, never past what is below', async () => {
    g1().items = [...ten(), ...Array.from({ length: 6 }, (_, n) => said(`b${n}`, 20 - n))]
    withPhotos('group:g-1', [added(['p1', 'p2', 'p3'], 40, 38), added(['q1', 'q2'], 5, 4, MINE)])
    g1().photoNews = { first: { id: 'p1', at: instant(40) }, fresh: true }
    const scroll = stubGeometry()
    stubObservers()
    await openChatAt(GROUP)
    // The line, the photos, b0 and b1 are in view: b1 is the newest of them.
    await waitFor(() => expect(marks()).toEqual(['b1']))
    await pause(1100)
    // Its own photos at the foot.
    await scroll.at(scroll.bottom())
    await waitFor(() => expect(marks()).toEqual(['b1', 'q2']), { timeout: 3000 })
    expect(marksAsked().every((call) => call.path === '/groups/g-1/chat/read')).toBe(true)
  })

  test('and to no further than the photos, where they are the last thing in view', async () => {
    g1().items = [...ten(), ...Array.from({ length: 6 }, (_, n) => said(`b${n}`, 20 - n))]
    withPhotos('group:g-1', [added(['p1', 'p2', 'p3'], 40, 38)])
    g1().photoNews = { first: { id: 'p1', at: instant(40) }, fresh: true }
    stubGeometry((li) => (li.classList.contains('photorow') ? 300 : 100))
    stubObservers()
    await openChatAt(GROUP)
    await waitFor(() => expect(marks()).toEqual(['p3']))
    await pause(1100)
    await observers.look()
    expect(marks()).toEqual(['p3'])
  })

  test('a row that grew is new again until it is seen, and then moves it on', async () => {
    g1().items = five()
    withPhotos('group:g-1', [added(['p1'], 5, 5)])
    stubGeometry()
    stubObservers()
    await openChatAt(GROUP)
    await waitFor(() => expect(marks()).toEqual(['p1']))
    await pause(1100)
    await setHidden(true)
    withPhotos('group:g-1', [added(['p1', 'p2'], 5, 1)])
    await setHidden(false)
    await quiet()
    await observers.look()
    await waitFor(() => expect(marks()).toEqual(['p1', 'p2']), { timeout: 3000 })
    await pause(1100)
    await observers.look()
    expect(marks()).toEqual(['p1', 'p2'])
  })

  test('a hidden gathering’s photos reach nothing: the row before them is as far as it goes', async () => {
    g1().items = five()
    withPhotos('group:g-1', [hiddenOnes('l1', 5, true)])
    stubGeometry()
    stubObservers()
    await openChatAt(GROUP)
    await waitFor(() => expect(marks()).toEqual(['a4']))
    await pause(1100)
    await observers.look()
    expect(marks()).toEqual(['a4'])
  })

  test('the chat’s dot goes once its newest, a photo, is marked, and not before', async () => {
    world.chatsNew = { groups: ['g-1'], gatherings: [] }
    stubScreen({ wide: true })
    const lit = () => isNew(chatsNewNow(), { kind: 'group', id: 'g-1' })
    // The line and the last three messages fill the view; the photo is below it.
    g1().items = ten().slice(0, 8)
    withPhotos('group:g-1', [added(['p1'], 5, 5)])
    g1().firstUnread = 'a5'
    g1().photoNews = { fresh: true }
    const scroll = stubGeometry()
    stubObservers()
    await openChatAt(GROUP)
    await waitFor(() => expect(marks().at(-1)).toBe('a7'))
    await quiet()
    expect(lit()).toBe(true)
    await scroll.at(scroll.bottom())
    await waitFor(() => expect(marks().at(-1)).toBe('p1'), { timeout: 3000 })
    await waitFor(() => expect(lit()).toBe(false))
  })
})

describe('the button to the newest', () => {
  const plain = 'Go to the newest message'
  const dotted = 'Go to the newest message, something new below'

  test('its dot for someone else’s photos below the view, and none for one’s own or a hidden gathering’s', async () => {
    g1().items = ten()
    withPhotos('group:g-1', [])
    stubGeometry()
    await openChatAt(GROUP)
    withPhotos('group:g-1', [added(['m1'], 3, 3, MINE), hiddenOnes('l1', 2, true)])
    await check()
    expect(jump()!.getAttribute('aria-label')).toBe(plain)
    withPhotos('group:g-1', [added(['m1'], 3, 3, MINE), hiddenOnes('l1', 2, true), added(['p1'], 1, 1)])
    await check()
    expect(jump()!.getAttribute('aria-label')).toBe(dotted)
    expect(jump()!.querySelector('.dot')).not.toBeNull()
  })

  test('none, with no line, for photos the first read brought, though nobody has looked at them', async () => {
    g1().items = ten()
    withPhotos('group:g-1', [added(['p1'], 5, 5)])
    const scroll = stubGeometry()
    await setHidden(true)
    await openChatAt(GROUP)
    await scroll.at(0)
    await setHidden(false)
    await quiet()
    expect(jump()!.getAttribute('aria-label')).toBe(plain)
  })

  test('none for photos reached before the chat opened, and again for the one that joins them unseen', async () => {
    g1().items = ten()
    withPhotos('group:g-1', [added(['p1'], 5, 5)])
    const scroll = stubGeometry()
    await openChatAt(GROUP)
    await scroll.at(0)
    expect(jump()!.getAttribute('aria-label')).toBe(plain)
    withPhotos('group:g-1', [added(['p1', 'p2'], 5, 1)])
    await check()
    expect(jump()!.getAttribute('aria-label')).toBe(dotted)
    await scroll.at(scroll.bottom())
    await scroll.at(0)
    expect(jump()!.getAttribute('aria-label')).toBe(plain)
  })
})

describe('nothing on the screen moves', () => {
  test('as photos arrive below, at the foot as anywhere, and as the row at the foot grows', async () => {
    g1().items = ten()
    withPhotos('group:g-1', [added(['p1'], 5, 5)])
    const scroll = stubGeometry((li) => 100 * Math.max(1, li.querySelectorAll('.ph').length))
    await openChatAt(GROUP)
    const was = [scroll.top, scroll.place(rowOf('a8')).top]
    withPhotos('group:g-1', [added(['p1', 'p2', 'p3'], 5, 2)])
    await check()
    expect([scroll.top, scroll.place(rowOf('a8')).top]).toEqual(was)
    withPhotos('group:g-1', [added(['p1', 'p2', 'p3'], 5, 2), added(['q1'], 1, 1, { place: { id: 'x-4', name: 'Picnic' } })])
    await check()
    expect(photoRows()).toHaveLength(2)
    expect([scroll.top, scroll.place(rowOf('a8')).top]).toEqual(was)
  })
})

describe('what is read out', () => {
  test('someone’s photo, and how many where there are several, with the gathering they were added to', async () => {
    g1().items = five()
    withPhotos('group:g-1', [])
    g1().asOf = instant(9)
    await openChatAt(GROUP)
    withPhotos('group:g-1', [added(['p1'], 7, 7)])
    g1().asOf = instant(6)
    await check()
    expect(told()).toEqual(['Leo Brandt added a photo in Dinner'])
    withPhotos('group:g-1', [added(['p1', 'p2', 'p3', 'p4'], 7, 5)])
    g1().asOf = instant(4)
    await check()
    expect(told()).toEqual(['Leo Brandt added 3 photos in Dinner'])
  })

  test('in the gathering’s own chat, with no name of it', async () => {
    x1().items = [said('a', 60)]
    withPhotos('gathering:x-1', [])
    await openChatAt('/gatherings/x-1/chat')
    withPhotos('gathering:x-1', [added(['p1'], 0, 0, { place: null })])
    await check()
    expect(told()).toEqual(['Leo Brandt added a photo'])
  })

  test('a message brought by the same check is still said, before them', async () => {
    g1().items = five()
    withPhotos('group:g-1', [])
    await openChatAt(GROUP)
    say('group:g-1', said('new', 0))
    withPhotos('group:g-1', [added(['p1', 'p2'], 0, 0)])
    await check()
    expect(told()).toEqual(['Leo Brandt: The words of new', 'Leo Brandt added 2 photos in Dinner'])
  })

  test('a hidden gathering’s where they are new, on the line and out loud, and Photos once read there', async () => {
    g1().items = five()
    withPhotos('group:g-1', [hiddenOnes('l1', 50, false)])
    await openChatAt(GROUP)
    expect(linkRows()).toEqual(['Photos in Dinner, a hidden gatheringView'])
    withPhotos('group:g-1', [hiddenOnes('l1', 50, true)])
    await check()
    expect(linkRows()).toEqual(['New photos in Dinner, a hidden gatheringView'])
    expect(told()).toEqual(['New photos in Dinner, a hidden gathering'])
  })

  test('never one’s own, one put back where it stood, nor what an earlier page brings', async () => {
    g1().items = Array.from({ length: 60 }, (_, n) => said(`a${n}`, 200 - n))
    g1().page = 50
    withPhotos('group:g-1', [added(['old'], 195, 195)])
    await openChatAt(GROUP)
    expect(photoRows()).toHaveLength(0)
    withPhotos('group:g-1', [added(['old'], 195, 195), added(['back'], 30, 30), added(['m1'], 0, 0, MINE)])
    await check()
    expect(photoRows()).toHaveLength(2)
    expect(told()).toEqual([])
    await act(async () => screen.getByRole('button', { name: 'Show earlier messages' }).click())
    await quiet()
    expect(photoRows()).toHaveLength(3)
    expect(told()).toEqual([])
  })
})

test('a message that lands inside a row of photos has them read again, whatever their word', async () => {
  g1().items = five()
  withPhotos('group:g-1', [added(['p1', 'p2'], 10, 2)])
  await openChatAt(GROUP)
  const reads = () => asked(/^\/groups\/g-1\/chat\/photos/).length
  const before = reads()
  await check()
  expect(reads()).toBe(before)
  g1().photos = [added(['p1'], 10, 10), added(['p2'], 2, 2)]
  say('group:g-1', said('between', 5))
  await check()
  expect(reads()).toBe(before + 1)
  const order = [...thread().querySelectorAll('.msgs > li')].slice(-3)
  expect(order).toEqual([photoRows()[0], rowOf('between'), photoRows()[1]])
  // Asked once: the same message in the next check's lookback asks nothing.
  await check()
  expect(reads()).toBe(before + 1)
})

test('an older API’s photos are new to nobody: no mark, no dot, nothing read out, no line', async () => {
  const old = (entry: PhotoEntry) => ({ ...entry, through: undefined })
  g1().items = ten()
  withPhotos('group:g-1', [old(added(['p0'], 45, 45))])
  stubGeometry()
  stubObservers()
  await openChatAt(GROUP)
  expect(line()).toBeNull()
  await waitFor(() => expect(marks()).toEqual(['a9']))
  withPhotos('group:g-1', [old(added(['p0'], 45, 45)), old(added(['p1', 'p2'], 1, 0)), old(added(['q1'], 0, 0))])
  await check()
  expect(photoRows()).toHaveLength(3)
  expect(jump()?.getAttribute('aria-label') ?? 'Go to the newest message').toBe('Go to the newest message')
  expect(told()).toEqual([])
  await pause(1100)
  await observers.look()
  expect(marks()).toEqual(['a9'])
})

describe('the Chat card', () => {
  const card = () => screen.getByRole('region', { name: 'Chat' })
  const says = () => flat(card().querySelector('.chatnews p')?.textContent)
  const lit = () => card().querySelector('.chatico .dot') !== null
  async function openPage(at: string, name: string) {
    renderApp(at)
    await screen.findByRole('heading', { level: 1, name })
    await quiet()
  }
  const newest = { at: instant(5), author: { display_name: LEO, is_self: false } }
  const time = formatTime(newest.at, ZONE)

  test('New photos, strong, and whose, with the dot; the store’s word and the card’s the same', async () => {
    world.chatsNew = { groups: ['g-1'], gatherings: [] }
    g1().items = five()
    g1().photoNews = { first: { id: 'p1', at: instant(5) }, fresh: true, newest }
    await openPage('/groups/g-1', 'The Lees')
    expect(says()).toBe(`New photos · the newest from Leo Brandt, ${time}`)
    expect(card().querySelector('.chatnews strong')?.textContent).toBe('New photos')
    expect(lit()).toBe(true)
  })

  test('the number of new messages, and new photos after it', async () => {
    g1().items = five()
    g1().firstUnread = 'a3'
    g1().photoNews = { fresh: true, newest }
    await openPage('/groups/g-1', 'The Lees')
    expect(says()).toBe(`2 new messages and new photos · the newest from Leo Brandt, ${time}`)
    expect(card().querySelector('.chatnews strong')?.textContent).toBe('2 new messages and new photos')
  })

  test('on a gathering’s page too, and with nothing new the newest is still named, no dot', async () => {
    x1().items = [said('a', 60)]
    x1().photoNews = { fresh: false, newest }
    await openPage('/gatherings/x-1', 'Dinner')
    expect(says()).toBe(`No new messages · the newest from Leo Brandt, ${time}`)
    expect(lit()).toBe(false)
  })
})
