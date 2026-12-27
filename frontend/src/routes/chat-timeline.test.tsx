// CK-117 — a group's chat as its timeline (the kickoff approved by Steven on
// 2026-12-26), through the app's real route table with the REAL AuthProvider:
// a gathering's messages in the group's chat and what works on them there, a
// hidden gathering's as a link with nothing of what was said, the ways into a
// gathering's own chat at a message and to answer it, what happens when the
// gatherings shown change, and the photos beside the messages with the photo
// viewer over the chat.
//
// WHAT IS HIDDEN IS THE SERVER'S TO KEEP: a link's answer holds no words, so
// what these pin is that the page asks again and drops what it held the moment
// the server says the places have changed.
import { act, cleanup, fireEvent, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, test } from 'vitest'
import type { ChatItem, ItemPlace } from '../lib/chat'
import type { MediaItem } from '../lib/media'
import type { PhotoAnswerItem, PhotoEntry } from '../lib/timeline'
import { chatChanges } from '../test-support/chat'
import {
  address,
  asked,
  box,
  chatOf,
  check,
  CHECKED,
  endWorld,
  gatheringBody,
  go,
  LEO,
  live,
  marksAsked,
  mine,
  NOW,
  openChatAt,
  quiet,
  said,
  say,
  sendButton,
  stage,
  startWorld,
  stubGeometry,
  stubObservers,
  thread,
  type,
  world,
} from '../test-support/chatWorld'
import { gate } from '../test-support/focus'

const GROUP = '/groups/g-1/chat'
const DINNER: ItemPlace = { id: 'x-1', name: 'Dinner' }
const PICNIC: ItemPlace = { id: 'x-4', name: 'Picnic' }
const g1 = () => chatOf('group:g-1')
const x1 = () => chatOf('gathering:x-1')
const flat = (words: string | null | undefined) => (words ?? '').replace(/\s+/g, ' ').trim()
const words = (id: string) => screen.queryByText(`The words of ${id}`)
const rowOf = (id: string) => words(id)!.closest('li')!
const names = () => screen.queryAllByRole<HTMLAnchorElement>('link', { name: /^In .+\. Open its chat\.$/ })
const hrefOf = (element: Element) => element.getAttribute('href')
const linkRows = () => [...thread().querySelectorAll('.placerow')].map((row) => flat(row.textContent))
const told = () => [...(live()?.querySelectorAll('p') ?? [])].map((p) => flat(p.textContent))
const jump = () => screen.queryByRole<HTMLButtonElement>('button', { name: /^Go to the newest message/ })

const from = (id: string, minutes: number, place = DINNER, over: Partial<ChatItem> = {}) =>
  said(id, minutes, { place, may_remove: false, ...over })
const hidden = (id: string, minutes: number, fresh = true, place = DINNER): ChatItem =>
  said(id, minutes, {
    kind: 'link',
    author: { display_name: '', is_self: false },
    body: null,
    place,
    new: fresh,
    may_remove: false,
  })

const instant = (minutes: number) => new Date(NOW - minutes * 60_000).toISOString()

function picture(id: string, over: Partial<MediaItem> = {}): MediaItem {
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
    ...over,
  }
}

function added(id: string, minutes: number, count: number, over: Partial<PhotoEntry> = {}): PhotoEntry {
  const ids = Array.from({ length: count }, (_, n) => (n === 0 ? id : `${id}-${n}`))
  return {
    id,
    kind: 'photos',
    at: instant(minutes),
    place: DINNER,
    opens_chat: true,
    author: { display_name: LEO, is_self: false },
    count,
    photo_ids: ids,
    photos: ids.slice(0, 4).map((one) => picture(one)),
    ...over,
  }
}

function withPhotos(key: string, photos: PhotoAnswerItem[], word = 'w1') {
  Object.assign(chatOf(key), { photos, photosWord: word })
}
const photosAsked = (kind = 'groups/g-1') => asked(new RegExp(`^/${kind}/chat/photos`)).map((call) => call.path)
const pictures = () => screen.queryAllByRole<HTMLButtonElement>('button', { name: /^Photo \d+ of \d+ in / })

beforeEach(() => {
  startWorld()
  let made = 0
  Object.assign(URL, { createObjectURL: () => `blob:stub-${(made += 1)}`, revokeObjectURL: () => {} })
})

afterEach(() => {
  cleanup()
  endWorld()
})

// --- a gathering's messages in the group's chat ----------------------------------------

describe('a gathering’s message in the group’s chat', () => {
  test('is drawn as any other, its gathering’s name above it once for several in a row, a link to it in its own chat', async () => {
    g1().items = [said('own', 60), from('d1', 50), from('d2', 40), from('p1', 30, PICNIC), said('own2', 20), from('d3', 10)]
    await openChatAt(GROUP)
    expect(names().map((link) => [flat(link.textContent), hrefOf(link)])).toEqual([
      ['Dinner›', '/gatherings/x-1/chat?at=d1'],
      ['Picnic›', '/gatherings/x-4/chat?at=p1'],
      ['Dinner›', '/gatherings/x-1/chat?at=d3'],
    ])
    expect(names()[0].getAttribute('aria-label')).toBe('In Dinner. Open its chat.')
    expect(rowOf('d1').contains(names()[0])).toBe(true)
    expect(within(rowOf('d1')).getByText(LEO)).toBeTruthy()
    // The way to answer it there, beneath each one and no message of the chat's own.
    const replies = screen.getAllByRole('link', { name: /^Reply in / })
    expect(replies.map((link) => [flat(link.textContent), hrefOf(link)])).toEqual([
      ['Reply in Dinner', '/gatherings/x-1/chat?at=d1'],
      ['Reply in Dinner', '/gatherings/x-1/chat?at=d2'],
      ['Reply in Picnic', '/gatherings/x-4/chat?at=p1'],
      ['Reply in Dinner', '/gatherings/x-1/chat?at=d3'],
    ])
    expect(rowOf('own').querySelector('.placename, .replyin')).toBeNull()
  })

  test('in its own chat it carries neither', async () => {
    x1().items = [said('d1', 50, { place: null })]
    await openChatAt('/gatherings/x-1/chat')
    expect(words('d1')).toBeTruthy()
    expect(names()).toEqual([])
    expect(screen.queryByRole('link', { name: /^Reply in / })).toBeNull()
  })

  test('React works on it from here', async () => {
    g1().items = [from('d1', 50, DINNER, { reactions: [] })]
    await openChatAt(GROUP)
    fireEvent.click(within(rowOf('d1')).getByRole('button', { name: /^React to/ }))
    fireEvent.click(await screen.findByRole('button', { name: 'Like' }))
    await quiet()
    expect(asked(/reactions$/, 'PUT').map((call) => [call.path, call.body])).toEqual([
      ['/messages/d1/reactions', { kind: 'like', on: true }],
    ])
    expect(rowOf('d1').querySelector('.rxchip')).not.toBeNull()
  })

  test('Remove is said for each one: not the group’s admin’s for being admin, and its host’s without running the group', async () => {
    g1().moderate = true
    g1().items = [from('d1', 50), said('own', 40, { may_remove: true }), mine('m1', 30, { place: DINNER, may_remove: true })]
    await openChatAt(GROUP)
    expect(within(rowOf('d1')).queryByRole('button', { name: /Remove|Delete/ })).toBeNull()
    expect(within(rowOf('own')).getByRole('button', { name: /^Remove/ })).toBeTruthy()
    expect(within(rowOf('m1')).getByRole('button', { name: /^Delete/ })).toBeTruthy()
    cleanup()
    g1().moderate = false
    g1().items = [from('d1', 50, DINNER, { may_remove: true }), said('own', 40, { may_remove: false })]
    await openChatAt(GROUP)
    expect(within(rowOf('d1')).getByRole('button', { name: /^Remove/ })).toBeTruthy()
    expect(within(rowOf('own')).queryByRole('button', { name: /Remove|Delete/ })).toBeNull()
  })

  test('an arrival says where it was said', async () => {
    await openChatAt(GROUP)
    say('group:g-1', from('d1', 0))
    await check()
    expect(told()).toEqual(['In Dinner. Leo Brandt: The words of d1'])
  })

  test('the box writes to the group’s chat, and the message sent is its own', async () => {
    g1().items = [from('d1', 50)]
    await openChatAt(GROUP)
    type('To everyone')
    fireEvent.click(sendButton())
    await quiet()
    expect(asked(/\/chat$/, 'POST').map((call) => call.path)).toEqual(['/groups/g-1/chat'])
    expect(screen.getByText('To everyone').closest('li')!.querySelector('.placename, .replyin')).toBeNull()
  })
})

// --- the ways into a gathering's own chat -----------------------------------------------

describe('a chat opened at a message', () => {
  const thirty = () => Array.from({ length: 30 }, (_, n) => said(`a${n}`, 60 - n))

  test('from the name: that message in view, lit for a moment, with focus, and the box left alone', async () => {
    g1().items = [from('a10', 50)]
    x1().items = thirty()
    const scroll = stubGeometry()
    await openChatAt(GROUP)
    fireEvent.click(names()[0])
    await waitFor(() => expect(words('a10')?.closest('.lit')).toBeTruthy())
    await quiet()
    expect(address).toBe('/gatherings/x-1/chat?at=a10')
    expect(asked(/^\/gatherings\/x-1\/chat\?/).map((call) => call.path)).toEqual(['/gatherings/x-1/chat?at=a10'])
    expect(rowOf('a10').classList.contains('lit')).toBe(true)
    expect(thread().querySelectorAll('.lit')).toHaveLength(1)
    expect(document.activeElement).toBe(rowOf('a10'))
    // A third of the way down a view 400 tall, its row 100.
    expect(scroll.place(rowOf('a10')).top).toBe(100)
    await waitFor(() => expect(thread().querySelector('.lit')).toBeNull(), { timeout: 4000 })
    expect(document.activeElement).toBe(rowOf('a10'))
  })

  test('from Reply in: the box ready, at the message', async () => {
    g1().items = [from('a10', 50)]
    x1().items = thirty()
    await openChatAt(GROUP)
    fireEvent.click(screen.getByRole('link', { name: 'Reply in Dinner' }))
    await waitFor(() => expect(address).toBe('/gatherings/x-1/chat?at=a10'))
    await screen.findByText('The words of a10')
    await quiet()
    expect(document.activeElement).toBe(box())
    expect(rowOf('a10').classList.contains('lit')).toBe(true)
  })

  test('one that isn’t shown there opens as ever, nothing lit', async () => {
    x1().items = thirty()
    const scroll = stubGeometry()
    await openChatAt('/gatherings/x-1/chat?at=gone')
    expect(scroll.top).toBe(scroll.bottom())
    expect(thread().querySelector('.lit')).toBeNull()
  })

  test('and an address with nothing that can be asked for opens as ever too', async () => {
    stage('GET', /\?at=/, { status: 422, body: { detail: [] } })
    x1().items = thirty()
    await openChatAt('/gatherings/x-1/chat?at=%00')
    expect(asked(/\?open=true$/)).toHaveLength(1)
    expect(words('a29')).toBeTruthy()
  })
})

// --- a hidden gathering -------------------------------------------------------------------

describe('a hidden gathering in the group’s chat', () => {
  test('is one line for each run: how many are new, where, and View', async () => {
    g1().items = [said('own', 60), hidden('h1', 50), hidden('h2', 49), hidden('h3', 48), said('own2', 40), hidden('h4', 30)]
    await openChatAt(GROUP)
    expect(linkRows()).toEqual([
      '3 new messages in Dinner, a hidden gatheringView',
      'New message in Dinner, a hidden gatheringView',
    ])
    const views = screen.getAllByRole('link', { name: 'View' })
    expect(views.map(hrefOf)).toEqual(['/gatherings/x-1/chat', '/gatherings/x-1/chat'])
    expect(document.getElementById(views[0].getAttribute('aria-describedby')!)?.textContent).toBe(
      '3 new messages in Dinner, a hidden gathering',
    )
    // Nothing works on one: no writer, no reaction, no way to remove it.
    const row = thread().querySelector('.placerow')!
    expect(row.querySelectorAll('button, time, .by, .bubble, .rx')).toHaveLength(0)
  })

  test('once read there, how many there are', async () => {
    g1().items = [hidden('h1', 50, false), said('own', 40), hidden('h2', 30, false), hidden('h3', 29, false)]
    await openChatAt(GROUP)
    expect(linkRows()).toEqual(['1 message in Dinner, a hidden gatheringView', '2 messages in Dinner, a hidden gatheringView'])
  })

  test('one arriving joins the run in place, says where, and lights no dot on the button to the newest', async () => {
    g1().items = [...Array.from({ length: 9 }, (_, n) => said(`a${n}`, 60 - n)), hidden('h1', 1)]
    const scroll = stubGeometry()
    await openChatAt(GROUP)
    await scroll.at(200)
    say('group:g-1', hidden('h2', 0))
    await check()
    expect(linkRows()).toEqual(['2 new messages in Dinner, a hidden gatheringView'])
    expect(told()).toEqual(['New message in Dinner, a hidden gathering'])
    expect(scroll.top).toBe(200)
    expect(jump()!.querySelector('.dot')).toBeNull()
    // Where a message in full does light it.
    say('group:g-1', from('d1', 0))
    await check()
    expect(jump()!.querySelector('.dot')).not.toBeNull()
  })

  test('in view, it is reached as its newest message', async () => {
    g1().items = [said('a0', 60), hidden('h1', 50), hidden('h2', 49)]
    g1().firstUnread = 'h1'
    stubGeometry()
    stubObservers()
    await openChatAt(GROUP)
    await waitFor(() => expect(marksAsked().map((call) => call.body)).toEqual([{ through: 'h2' }]), { timeout: 3000 })
  })
})

// --- when the gatherings shown change --------------------------------------------------------

describe('when what is shown changes', () => {
  // The first read's answer is the state as it stands; a later one, as changed.
  function hideDinner() {
    g1().items = g1().items.map((item) =>
      item.place?.id === 'x-1' ? hidden(item.id, (NOW - Date.parse(item.created_at)) / 60_000, false) : item,
    )
    g1().view = 'v2'
  }

  test('hidden from someone while it is open: its words go in one render, and the place on the screen is kept', async () => {
    g1().view = 'v1'
    g1().items = [
      ...Array.from({ length: 6 }, (_, n) => said(`a${n}`, 60 - n)),
      from('d1', 50),
      from('d2', 49),
      ...Array.from({ length: 6 }, (_, n) => said(`b${n}`, 40 - n)),
    ]
    const scroll = stubGeometry()
    await openChatAt(GROUP)
    await scroll.at(900)
    const was = scroll.place(rowOf('b2')).top
    hideDinner()
    await check()
    expect(words('d1')).toBeNull()
    expect(words('d2')).toBeNull()
    expect(linkRows()).toEqual(['2 messages in Dinner, a hidden gatheringView'])
    expect(scroll.place(rowOf('b2')).top).toBe(was)
    // Nothing is said of it.
    expect(told()).toEqual([])
  })

  test('shown again while it is open: its old link stays, and no longer says it is hidden', async () => {
    g1().view = 'v1'
    g1().items = [said('a0', 60), { ...hidden('h1', 50, false), hidden_now: true }]
    await openChatAt(GROUP)
    expect(linkRows()).toEqual(['1 message in Dinner, a hidden gatheringView'])
    g1().items = [said('a0', 60), { ...hidden('h1', 50, false), hidden_now: false }]
    g1().view = 'v2'
    await check()
    expect(linkRows()).toEqual(['1 message in DinnerView'])
    expect(screen.getByRole('link', { name: 'View' }).getAttribute('href')).toBe('/gatherings/x-1/chat')
    expect(thread().textContent).not.toMatch(/hidden/)
    expect(told()).toEqual([])
  })

  test('someone left out of one is told nothing: it goes, and no line is where it stood', async () => {
    g1().view = 'v1'
    g1().items = [said('a0', 60), from('d1', 50), said('a1', 40)]
    await openChatAt(GROUP)
    expect(words('d1')).toBeTruthy()
    g1().items = [said('a0', 60), said('a1', 40)]
    g1().view = 'v2'
    await check()
    expect(words('d1')).toBeNull()
    expect(linkRows()).toEqual([])
    expect(thread().textContent).not.toMatch(/Dinner|hidden/)
    expect(told()).toEqual([])
  })

  test('the check that says so is not taken: its own items wait for the reading again', async () => {
    g1().view = 'v1'
    g1().items = [said('a0', 60)]
    await openChatAt(GROUP)
    const held = gate()
    g1().view = 'v2'
    g1().items = [said('a0', 60), hidden('h1', 1)]
    stage('GET', /\?limit=100$/, { hold: held })
    stage('GET', CHECKED, { status: 200, body: chatChanges([from('d9', 1)], { view: 'v2' }) })
    await act(async () => void document.dispatchEvent(new Event('visibilitychange')))
    await waitFor(() => expect(asked(/\?limit=100$/)).toHaveLength(1))
    expect(words('d9')).toBeNull()
    held.release()
    await quiet()
    expect(words('d9')).toBeNull()
    expect(linkRows()).toEqual(['New message in Dinner, a hidden gatheringView'])
  })

  test('everything loaded is read again, back past where it began', async () => {
    g1().view = 'v1'
    g1().page = 3
    g1().items = [from('d0', 90), ...Array.from({ length: 7 }, (_, n) => said(`a${n}`, 60 - n))]
    await openChatAt(GROUP)
    fireEvent.click(screen.getByRole('button', { name: 'Show earlier messages' }))
    await quiet()
    fireEvent.click(screen.getByRole('button', { name: 'Show earlier messages' }))
    await quiet()
    expect(words('d0')).toBeTruthy()
    hideDinner()
    stage('GET', /\?limit=100$/, {
      status: 200,
      body: { items: g1().items.slice(4), older: '4', as_of: instant(0), may_moderate: false, view: 'v2' },
    })
    await check()
    expect(asked(/limit=100/).map((call) => call.path)).toEqual([
      '/groups/g-1/chat?limit=100',
      '/groups/g-1/chat?before=4&limit=100',
    ])
    expect(words('d0')).toBeNull()
    expect(linkRows()).toHaveLength(1)
    for (let n = 0; n < 7; n += 1) expect(words(`a${n}`)).toBeTruthy()
  })

  test('a change in the middle of reading again begins it again', async () => {
    g1().view = 'v1'
    g1().items = [from('d0', 90), said('a0', 60), said('a1', 59)]
    await openChatAt(GROUP)
    hideDinner()
    const older = g1().items
    stage('GET', /\?limit=100$/, {
      status: 200,
      body: { items: [from('d5', 58)], older: '1', as_of: instant(0), may_moderate: false, view: 'between' },
    })
    await check()
    expect(asked(/limit=100/).map((call) => call.path)).toEqual([
      '/groups/g-1/chat?limit=100',
      '/groups/g-1/chat?before=1&limit=100',
      '/groups/g-1/chat?limit=100',
    ])
    expect(words('d5')).toBeNull()
    expect(older).toHaveLength(3)
    expect(linkRows()).toHaveLength(1)
  })

  test('a page asked for meanwhile, read as it was or as it is, is not mixed in', async () => {
    g1().view = 'v1'
    g1().page = 3
    g1().items = [from('d0', 90), ...Array.from({ length: 5 }, (_, n) => said(`a${n}`, 60 - n))]
    await openChatAt(GROUP)
    hideDinner()
    const held = gate()
    stage('GET', /\?limit=100$/, { hold: held })
    fireEvent.click(screen.getByRole('button', { name: 'Show earlier messages' }))
    await waitFor(() => expect(asked(/\?limit=100$/)).toHaveLength(1))
    // The page has answered and is not drawn; what was there still is.
    expect(asked(/before=/)).toHaveLength(1)
    expect(words('a1')).toBeNull()
    expect(linkRows()).toEqual([])
    expect(words('a4')).toBeTruthy()
    held.release()
    await quiet()
    expect(words('d0')).toBeNull()
    expect(linkRows()).toHaveLength(1)
  })

  test('a reading again that fails leaves what is there and is asked again', async () => {
    g1().view = 'v1'
    g1().items = [from('d1', 50)]
    await openChatAt(GROUP)
    hideDinner()
    stage('GET', /\?limit=100$/, { status: 500 })
    await check()
    await check()
    expect(asked(/\?limit=100$/).length).toBeGreaterThanOrEqual(2)
    expect(words('d1')).toBeNull()
    expect(linkRows()).toHaveLength(1)
  })

  test('the New messages line stays where it was drawn', async () => {
    g1().view = 'v1'
    g1().items = [from('d1', 50), said('a0', 40), said('a1', 39)]
    g1().firstUnread = 'a0'
    await openChatAt(GROUP)
    const line = () => thread().querySelector('.newline')
    expect(line()!.nextElementSibling).toBe(rowOf('a0'))
    hideDinner()
    await check()
    expect(linkRows()).toHaveLength(1)
    expect(line()!.nextElementSibling).toBe(rowOf('a0'))
  })

  test('while nothing changes, nothing is read again', async () => {
    g1().view = 'v1'
    g1().items = [from('d1', 50)]
    await openChatAt(GROUP)
    await check()
    await check()
    expect(asked(/limit=100/)).toEqual([])
  })
})

// --- how the group's chat shows a gathering's ----------------------------------------------------

describe('at the top of a gathering’s chat', () => {
  const notices = () => [...thread().querySelectorAll('.notice')].map((p) => flat(p.textContent))

  test('for the group’s members, that it shows in the group’s chat too', async () => {
    x1().mainChat = 'full'
    await openChatAt('/gatherings/x-1/chat')
    expect(notices()).toHaveLength(2)
    expect(notices()[1]).toBe("Messages here also show in The Lees' chat, to the people who can read them here.")
  })

  test('hidden from someone, that only a link does, and a change of it is followed', async () => {
    x1().mainChat = 'full'
    await openChatAt('/gatherings/x-1/chat')
    x1().mainChat = 'link'
    await check()
    expect(notices()[1]).toBe("This gathering is hidden from someone. The Lees' chat shows only a link to it.")
  })

  test('nothing for someone from outside the group, on a standalone gathering, or in the group’s chat', async () => {
    chatOf('gathering:x-4').mainChat = null
    await openChatAt('/gatherings/x-4/chat')
    expect(notices()).toHaveLength(1)
    cleanup()
    await openChatAt('/gatherings/x-2/chat')
    expect(notices()).toHaveLength(1)
    cleanup()
    await openChatAt(GROUP)
    expect(notices()).toHaveLength(1)
  })
})

// --- the photos beside the messages ----------------------------------------------------------------

describe('photos in a chat', () => {
  test('one entry a run: who, how many, up to four pictures and how many more, in its place in time', async () => {
    g1().items = [said('a0', 60), said('a1', 20)]
    withPhotos('group:g-1', [added('p1', 40, 6)])
    await openChatAt(GROUP)
    const row = thread().querySelector<HTMLElement>('.photorow')!
    expect(rowOf('a0').nextElementSibling).toBe(row)
    expect(row.nextElementSibling).toBe(rowOf('a1'))
    expect(within(row).getByText(LEO)).toBeTruthy()
    expect(within(row).getByText('added 6 photos')).toBeTruthy()
    expect(hrefOf(within(row).getByRole('link', { name: 'In Dinner. Open its chat.' }))).toBe('/gatherings/x-1/chat')
    expect(pictures().map((one) => one.getAttribute('aria-label'))).toEqual([
      'Photo 1 of 6 in Dinner',
      'Photo 2 of 6 in Dinner',
      'Photo 3 of 6 in Dinner',
      'Photo 4 of 6 in Dinner',
    ])
    expect(pictures().map((one) => flat(one.textContent))).toEqual(['', '', '', '+2'])
    // No reaction, no answer, no act on an entry.
    expect(within(row).getAllByRole('button')).toHaveLength(4)
    expect(within(row).queryByRole('link', { name: /^Reply in / })).toBeNull()
  })

  test('its pictures are the thumbnails, each address used once and in the page nowhere', async () => {
    withPhotos('group:g-1', [added('p1', 40, 2)])
    await openChatAt(GROUP)
    await waitFor(() => expect(thread().querySelectorAll('img')).toHaveLength(2))
    expect(asked(/^\/media\//).map((call) => call.path)).toEqual([
      '/media/p1/url?layer=thumbnail',
      '/media/p1-1/url?layer=thumbnail',
    ])
    for (const img of thread().querySelectorAll('img')) expect(img.getAttribute('src')).toMatch(/^blob:/)
    expect(document.documentElement.outerHTML).not.toMatch(/pictures\.invalid|signed=/)
  })

  test('one photo reads as one; the caller’s own say You; the gathering’s own chat names no gathering', async () => {
    withPhotos('gathering:x-1', [added('p1', 40, 1, { place: null, author: { display_name: 'Ann Mercer', is_self: true } })])
    await openChatAt('/gatherings/x-1/chat')
    const row = thread().querySelector<HTMLElement>('.photorow')!
    expect(within(row).getByText('You')).toBeTruthy()
    expect(within(row).getByText('added a photo')).toBeTruthy()
    expect(names()).toEqual([])
    expect(pictures()[0].getAttribute('aria-label')).toBe('Photo 1 of 1 in Dinner')
  })

  test('for someone who sees the photos and not the chat, the name is no way in', async () => {
    withPhotos('group:g-1', [added('p1', 40, 1, { place: { id: 'x-3', name: 'Surprise' }, opens_chat: false })])
    await openChatAt(GROUP)
    expect(screen.getByText('Surprise').closest('a')).toBeNull()
    expect(names()).toEqual([])
  })

  test('a hidden gathering’s are a line with nothing of them', async () => {
    withPhotos('group:g-1', [
      { id: 'x-1:1', kind: 'photos_link', at: instant(30), place: DINNER },
      { id: 'x-1:2', kind: 'photos_link', at: instant(20), place: DINNER },
    ])
    await openChatAt(GROUP)
    expect(linkRows()).toEqual(['Photos in Dinner, a hidden gatheringView'])
    expect(pictures()).toEqual([])
    expect(asked(/^\/media\//)).toEqual([])
  })

  test('they are asked for beside what is loaded, and again when more of it is', async () => {
    g1().page = 3
    g1().items = Array.from({ length: 6 }, (_, n) => said(`a${n}`, 60 - n))
    withPhotos('group:g-1', [added('p1', 58.5, 1), added('p2', 0.5, 1)])
    await openChatAt(GROUP)
    const start = (minutes: number) => `/groups/g-1/chat/photos?from=${encodeURIComponent(instant(minutes))}`
    expect(photosAsked()).toEqual([start(57)])
    // The one from before what is loaded is not drawn; the one after it is.
    expect(pictures()).toHaveLength(1)
    fireEvent.click(screen.getByRole('button', { name: 'Show earlier messages' }))
    await quiet()
    expect(photosAsked()).toEqual([start(57), '/groups/g-1/chat/photos'])
    expect(pictures()).toHaveLength(2)
    expect(rowOf('a1').nextElementSibling?.classList.contains('photorow')).toBe(true)
  })

  test('and no further than its end, while there is more below', async () => {
    g1().page = 4
    g1().items = Array.from({ length: 12 }, (_, n) => said(`a${n}`, 60 - n))
    g1().firstUnread = 'a3'
    withPhotos('group:g-1', [added('p1', 0.5, 1)])
    await openChatAt(GROUP)
    const [first] = photosAsked()
    expect(new URLSearchParams(first.split('?')[1]).get('to')).toBe(instant(57))
    expect(pictures()).toEqual([])
  })

  test('a check that says they have changed has them read whole: one added, one taken away', async () => {
    g1().items = [said('a0', 60)]
    withPhotos('group:g-1', [added('p1', 40, 1)])
    await openChatAt(GROUP)
    await check()
    expect(photosAsked()).toHaveLength(1)
    withPhotos('group:g-1', [added('p1', 40, 3)], 'w2')
    await check()
    expect(photosAsked()).toHaveLength(2)
    expect(pictures()).toHaveLength(3)
    withPhotos('group:g-1', [], 'w3')
    await check()
    expect(pictures()).toEqual([])
  })

  test('nothing on the screen moves as one arrives above, grows, or goes', async () => {
    g1().items = Array.from({ length: 12 }, (_, n) => said(`a${n}`, 60 - n))
    withPhotos('group:g-1', [])
    const scroll = stubGeometry((li) => 100 * Math.max(1, li.querySelectorAll('.ph').length))
    await openChatAt(GROUP)
    await scroll.at(530)
    const where = () => scroll.place(rowOf('a5')).top
    const was = where()
    withPhotos('group:g-1', [added('p1', 58.5, 1)], 'w2')
    await check()
    expect(pictures()).toHaveLength(1)
    expect(where()).toBe(was)
    withPhotos('group:g-1', [added('p1', 58.5, 4)], 'w3')
    await check()
    expect(where()).toBe(was)
    withPhotos('group:g-1', [], 'w4')
    await check()
    expect(where()).toBe(was)
    expect(told()).toEqual([])
  })

  test('hidden while it is open, the pictures go with the words', async () => {
    g1().view = 'v1'
    g1().items = [from('d1', 50), said('a0', 40)]
    withPhotos('group:g-1', [added('p1', 45, 2)])
    await openChatAt(GROUP)
    expect(pictures()).toHaveLength(2)
    g1().items = [hidden('d1', 50, false), said('a0', 40)]
    g1().view = 'v2'
    withPhotos('group:g-1', [{ id: 'x-1:1', kind: 'photos_link', at: instant(45), place: DINNER }], 'w2')
    await check()
    expect(words('d1')).toBeNull()
    expect(pictures()).toEqual([])
    expect(linkRows()).toEqual(['1 message in Dinner, a hidden gatheringView', 'Photos in Dinner, a hidden gatheringView'])
  })

  test('hidden while it is open and the photos can’t be read: none of the old ones stay', async () => {
    g1().view = 'v1'
    g1().items = [said('a0', 40)]
    withPhotos('group:g-1', [added('p1', 45, 2)])
    await openChatAt(GROUP)
    g1().view = 'v2'
    withPhotos('group:g-1', [], 'w2')
    stage('GET', /\/chat\/photos/, { status: 500, always: true })
    await check()
    expect(pictures()).toEqual([])
  })

  test('a chat whose photos can’t be read is shown without them, and they are asked for again', async () => {
    g1().items = [said('a0', 60)]
    withPhotos('group:g-1', [added('p1', 40, 1)])
    stage('GET', /\/chat\/photos/, { status: 500 })
    stage('GET', /\/chat\/photos/, { status: 500 })
    await openChatAt(GROUP)
    expect(words('a0')).toBeTruthy()
    await check()
    expect(pictures()).toHaveLength(1)
  })

  test('an API from before them is never asked', async () => {
    g1().items = [said('a0', 60)]
    await openChatAt(GROUP)
    await check()
    expect(photosAsked()).toEqual([])
  })
})

// --- the photo viewer over the chat -------------------------------------------------------------------

describe('a photo opened from a chat', () => {
  const viewer = () => screen.queryByRole('dialog')
  const six = () => Array.from({ length: 6 }, (_, n) => picture(n === 0 ? 'p1' : `p1-${n}`))

  test('opens the viewer over the chat, on the run, for viewing only; Back closes it and focus returns', async () => {
    g1().items = [said('a0', 60)]
    withPhotos('group:g-1', [added('p1', 40, 6)])
    // The gathering's list holds others too: the set is the run's alone.
    stage('GET', /^\/gatherings\/x-1\/media/, { status: 200, body: { media: [picture('other'), ...six()] }, always: true })
    await openChatAt(GROUP)
    const opener = pictures()[1]
    act(() => opener.focus())
    fireEvent.click(opener)
    expect(viewer()).not.toBeNull()
    expect(viewer()!.textContent).toMatch(/Dinner · 2 of 6/)
    await quiet()
    expect(viewer()!.textContent).toMatch(/Dinner · 2 of 6/)
    expect(asked(/^\/gatherings\/x-1\/media/)).toHaveLength(1)
    expect(within(viewer()!).queryByRole('button', { name: /bin|Delete|Remove|cover|caption/i })).toBeNull()
    expect(address).toBe(GROUP)
    expect(document.documentElement.outerHTML).not.toMatch(/pictures\.invalid|signed=/)
    await go(-1)
    expect(viewer()).toBeNull()
    expect(address).toBe(GROUP)
    expect(document.activeElement).toBe(pictures()[1])
  })

  test('Close closes it, back on the chat’s own address', async () => {
    withPhotos('group:g-1', [added('p1', 40, 1)])
    stage('GET', /^\/gatherings\/x-1\/media/, { status: 200, body: { media: [picture('p1')] } })
    await openChatAt(GROUP)
    fireEvent.click(pictures()[0])
    await quiet()
    fireEvent.click(within(viewer()!).getByRole('button', { name: 'Close' }))
    await quiet()
    expect(viewer()).toBeNull()
    expect(address).toBe(GROUP)
  })

  test('a photo gone from the list closes it', async () => {
    withPhotos('group:g-1', [added('p1', 40, 2)])
    stage('GET', /^\/gatherings\/x-1\/media/, { status: 200, body: { media: [picture('p1-1')] } })
    await openChatAt(GROUP)
    fireEvent.click(pictures()[0])
    await quiet()
    await waitFor(() => expect(viewer()).toBeNull())
  })

  test('checks go on behind it, and nothing of the set on screen changes', async () => {
    withPhotos('group:g-1', [added('p1', 40, 2)])
    stage('GET', /^\/gatherings\/x-1\/media/, { status: 200, body: { media: six() } })
    await openChatAt(GROUP)
    fireEvent.click(pictures()[0])
    await quiet()
    withPhotos('group:g-1', [], 'w2')
    await check()
    expect(viewer()!.textContent).toMatch(/1 of 2/)
    await go(-1)
    expect(viewer()).toBeNull()
    // The picture pressed has gone: focus is the thread's.
    expect(document.activeElement).toBe(thread())
  })

  test('someone who only sees the photos is given no date, as on that gathering’s page', async () => {
    world.gatherings['x-3'] = gatheringBody('x-3', 'Surprise', { caller_view: 'memory' })
    withPhotos('group:g-1', [added('p1', 40, 1, { place: { id: 'x-3', name: 'Surprise' }, opens_chat: false })])
    await openChatAt(GROUP)
    fireEvent.click(pictures()[0])
    expect(viewer()!.textContent).toContain(`Added by ${LEO}`)
    expect(viewer()!.textContent).not.toMatch(/2026/)
    await quiet()
  })
})
