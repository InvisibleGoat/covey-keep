// CK-106 — the slim Chat card (THE DESIGN §3 and THE WORDS of its kickoff,
// approved by Steven on 2026-11-28, Q3 A, Q3a the number, Q3b the pill kept):
// one row — the bubble with the dot on its corner while something is new, Chat,
// one line saying what is new, and Open chat — from one open read, and read once
// more only when the dot's store turns the chat new while the page is open.
// Through the app's real route table with the REAL AuthProvider over the real
// session store, against the fake server in test-support/chatWorld.ts.
import { act, cleanup, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, test } from 'vitest'
import { askChatsNew } from '../lib/chatsNew'
import { formatTime } from '../lib/datetime'
import { heldItem } from '../test-support/chat'
import { gate } from '../test-support/focus'
import {
  asked,
  chatOf,
  endWorld,
  LEO,
  mine,
  quiet,
  renderApp,
  said,
  stage,
  startWorld,
  world,
  ZONE,
} from '../test-support/chatWorld'

const flat = (words: string | null | undefined) => (words ?? '').replace(/\s+/g, ' ').trim()
const card = () => screen.getByRole('region', { name: 'Chat' })
const news = () => card().querySelector('.chatnews p')
const lineOf = () => flat(news()?.textContent)
const dot = () => card().querySelector('.chatico .dot')
const cardReads = () => asked(/\/chat(?!s)/)
const at = (minutes: number) => formatTime(new Date(Date.now() - minutes * 60_000).toISOString(), ZONE)

beforeEach(() => startWorld())

afterEach(() => {
  cleanup()
  endWorld()
})

async function openGroup(id = 'g-1', name = 'The Lees') {
  renderApp(`/groups/${id}`)
  await screen.findByRole('heading', { level: 1, name })
  await quiet()
}

async function storeSays(groups: string[], gatherings: string[] = []) {
  world.chatsNew = { groups, gatherings }
  await act(async () => askChatsNew())
  await quiet()
}

describe('the row', () => {
  test('one open read, and one row: the bubble, Chat, the line and Open chat, the card’s one control, described by the line', async () => {
    chatOf('group:g-1').items = [said('a', 5)]
    await openGroup()
    expect(cardReads().map((call) => call.path)).toEqual(['/groups/g-1/chat?open=true'])
    expect(within(card()).getByRole('heading', { level: 2 }).textContent).toBe('Chat')
    const open = within(card()).getByRole('link', { name: 'Open chat' })
    expect(open.getAttribute('href')).toBe('/groups/g-1/chat')
    expect(open.getAttribute('aria-describedby')).toBe(news()!.id)
    // The bubble is a picture, and the row is the card's whole body.
    expect(card().querySelector('.chatico svg')?.getAttribute('aria-hidden')).toBe('true')
    expect(within(card()).getAllByRole('link')).toEqual([open])
    expect(within(card()).queryAllByRole('button')).toEqual([])
    expect(within(card()).queryAllByRole('listitem')).toEqual([])
    expect(within(card()).queryByRole('link', { name: 'Message The Lees' })).toBeNull()
  })
})

describe('what the line says', () => {
  test('the count, in strong words, and the newest’s writer and time; the dot lit', async () => {
    const chat = chatOf('group:g-1')
    chat.items = [said('read', 30), said('a', 20), mine('b', 10), said('c', 5, { author: { display_name: 'Kelly Brandt', is_self: false } })]
    chat.firstUnread = 'a'
    await openGroup()
    expect(lineOf()).toBe(`2 new messages · the newest from Kelly Brandt, ${at(5)}`)
    expect(news()!.querySelector('strong')?.textContent).toBe('2 new messages')
    expect(dot()?.getAttribute('aria-hidden')).toBe('true')
  })

  test('one, and the newest from you', async () => {
    const chat = chatOf('group:g-1')
    chat.items = [said('a', 20), mine('b', 10)]
    chat.firstUnread = 'a'
    await openGroup()
    expect(lineOf()).toBe(`1 new message · the newest from you, ${at(10)}`)
  })

  test('100 or more, and no newest while the page stops short of it', async () => {
    const chat = chatOf('group:g-1')
    chat.items = Array.from({ length: 130 }, (_, n) => said(`m${n}`, 200 - n))
    chat.firstUnread = 'm10'
    await openGroup()
    expect(lineOf()).toBe('100 or more new messages')
    expect(dot()).not.toBeNull()
  })

  test('New messages with no number where the store alone says so, as for a chat never opened', async () => {
    world.chatsNew = { groups: ['g-1'], gatherings: [] }
    chatOf('group:g-1').items = [said('a', 5)]
    await openGroup()
    expect(lineOf()).toBe(`New messages · the newest from ${LEO}, ${at(5)}`)
    expect(news()!.querySelector('strong')?.textContent).toBe('New messages')
    expect(dot()).not.toBeNull()
  })

  test('No new messages where neither says so, and no dot', async () => {
    chatOf('group:g-1').items = [said('a', 5)]
    await openGroup()
    expect(lineOf()).toBe(`No new messages · the newest from ${LEO}, ${at(5)}`)
    expect(news()!.querySelector('strong')).toBeNull()
    expect(dot()).toBeNull()
  })

  test('never a line nor a held message named as the newest', async () => {
    const chat = chatOf('group:g-1')
    chat.moderate = true
    chat.items = [
      said('a', 30),
      heldItem(said('held', 20, { author: { display_name: 'Kelly Brandt', is_self: false } })),
      said('j', 10, { kind: 'joined', body: null, author: { display_name: 'Pat Lee', is_self: false } }),
    ]
    await openGroup()
    expect(lineOf()).toBe(`No new messages · the newest from ${LEO}, ${at(30)}`)
    expect(document.body.innerHTML).not.toContain('The words of held')
  })

  test('No messages yet. with no live message, and no dot even where the store says new', async () => {
    world.chatsNew = { groups: ['g-1'], gatherings: [] }
    chatOf('group:g-1').items = [said('j', 10, { kind: 'joined', body: null })]
    await openGroup()
    expect(lineOf()).toBe('No messages yet.')
    expect(dot()).toBeNull()
  })

  test('the line wraps and is never cut', async () => {
    chatOf('group:g-1').items = [said('a', 5)]
    await openGroup()
    // jsdom has no layout: no rule cuts it — no ellipsis, no nowrap.
    expect(news()!.textContent).not.toContain('…')
  })
})

describe('the dot and the line agree', () => {
  test('the store turning the chat new while the page is open reads the card once more, and the line follows', async () => {
    const chat = chatOf('group:g-1')
    chat.items = [said('a', 30)]
    await openGroup()
    expect(dot()).toBeNull()
    expect(cardReads()).toHaveLength(1)
    // Someone writes, and the store says so.
    chat.items = [...chat.items, said('b', 1, { author: { display_name: 'Kelly Brandt', is_self: false } })]
    chat.firstUnread = 'b'
    await storeSays(['g-1'])
    expect(cardReads()).toHaveLength(2)
    expect(lineOf()).toBe(`1 new message · the newest from Kelly Brandt, ${at(1)}`)
    expect(dot()).not.toBeNull()
  })

  test('the store staying new, or turning not new, reads nothing more', async () => {
    world.chatsNew = { groups: ['g-1'], gatherings: [] }
    chatOf('group:g-1').items = [said('a', 30)]
    await openGroup()
    expect(cardReads()).toHaveLength(1)
    await storeSays(['g-1'])
    expect(cardReads()).toHaveLength(1)
    await storeSays([])
    expect(cardReads()).toHaveLength(1)
    // The read said nothing unread: with the store's word gone, the line is quiet.
    expect(lineOf()).toBe(`No new messages · the newest from ${LEO}, ${at(30)}`)
    expect(dot()).toBeNull()
  })

  test('a turn while the first read is still out reads nothing more, and the line it brings says new', async () => {
    chatOf('group:g-1').items = [said('a', 30)]
    const hold = gate()
    stage('GET', /\/chat(?!s)/, { hold })
    renderApp('/groups/g-1')
    await screen.findByRole('heading', { level: 1, name: 'The Lees' })
    await waitFor(() => expect(cardReads()).toHaveLength(1))
    // The store turns while the card's first read is out: nothing is asked again.
    world.chatsNew = { groups: ['g-1'], gatherings: [] }
    await act(async () => askChatsNew())
    expect(lineOf()).toBe('Loading…')
    expect(dot()).not.toBeNull()
    await act(async () => hold.release())
    await quiet()
    expect(cardReads()).toHaveLength(1)
    expect(lineOf()).toBe(`New messages · the newest from ${LEO}, ${at(30)}`)
  })

  test('another chat turning new reads nothing', async () => {
    chatOf('group:g-1').items = [said('a', 30)]
    await openGroup()
    await storeSays(['g-2'], ['x-1'])
    expect(cardReads()).toHaveLength(1)
    expect(dot()).toBeNull()
  })

  test('the old line stands while the second read is out, and a failed one says so with Try again', async () => {
    chatOf('group:g-1').items = [said('a', 30)]
    await openGroup()
    const hold = gate()
    stage('GET', /\/chat(?!s)/, { hold, status: 500 })
    world.chatsNew = { groups: ['g-1'], gatherings: [] }
    await act(async () => askChatsNew())
    await waitFor(() => expect(cardReads()).toHaveLength(2))
    // Out: the old line, and the dot with the store's word.
    expect(lineOf()).toBe(`New messages · the newest from ${LEO}, ${at(30)}`)
    await act(async () => hold.release())
    await quiet()
    expect(within(card()).getByRole('alert').textContent).toContain("The chat couldn't be loaded just now.")
    expect(within(card()).getByRole('button', { name: 'Try again' })).toBeTruthy()
    expect(dot()).not.toBeNull()
  })
})

describe('a gathering’s card', () => {
  test('the line about who can see it beneath the row, and the pill kept', async () => {
    chatOf('gathering:x-1').items = [said('a', 5)]
    renderApp('/gatherings/x-1')
    await screen.findByRole('heading', { level: 1, name: 'Dinner' })
    await quiet()
    expect(cardReads().map((call) => call.path)).toEqual(['/gatherings/x-1/chat?open=true'])
    const row = card().querySelector('.chathead')!
    expect(row.nextElementSibling?.className).toBe('gline')
    expect(lineOf()).toBe(`No new messages · the newest from ${LEO}, ${at(5)}`)
    expect(screen.getByRole('link', { name: 'Chat' }).getAttribute('href')).toBe('/gatherings/x-1/chat')
  })
})
