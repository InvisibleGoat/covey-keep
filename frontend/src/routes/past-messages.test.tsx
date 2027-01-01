// CK-116 — a chat's past messages on the surface, through the app's REAL route
// table with the REAL AuthProvider. The values under test:
// - THE CARD on a group's People page: the admin's alone, after Invite people,
//   and only where the server says which way the setting stands; the switch
//   never moving before the server has answered; the step before turning it on
//   and one press to turn it off; each refusal's line; focus after every
//   answer, a person who moved elsewhere keeping their place; one act and one
//   step at a time with the rest of the page;
// - THE STEP that approves a request, saying more while past messages are open;
// - THE CHAT: the notice by the setting, the two lines, the join line's two
//   forms, and an open page as the setting changes under it — what must leave
//   leaving with the line, what comes coming above, and the reader's place kept.
import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, test, vi } from 'vitest'
import App from '../App'
import { AuthProvider } from '../auth/AuthContext'
import { setToken } from '../lib/session'
import type { ChatItem } from '../lib/chat'
import {
  asked,
  chatOf,
  check,
  endWorld,
  LEO,
  live,
  ME,
  openChatAt,
  said,
  say,
  stage,
  startWorld,
  stubGeometry,
  stubObservers,
  thread,
  world as chats,
} from '../test-support/chatWorld'
import { dropFocusToBody, gate, pressHeld, settle, type Gate } from '../test-support/focus'

const SWITCH = 'Let everyone read past messages'
const OPEN_HINT = 'Everyone in The Lees can read its whole chat, from the first message.'
const CLOSED_HINT = 'New members see the chat from the day they join.'
const SENTENCE =
  'Everyone in The Lees, and anyone who joins later, will be able to read every message in its chat, including ones sent before today. The chat will say you opened it.'
const NOT_ALLOWED = "You can't change this setting any more."
const FAILED = 'Something went wrong. Nothing was changed — try again.'

// ---------------------------------------------------------------------------
// The People page
// ---------------------------------------------------------------------------

describe('the card on the People page', () => {
  type Role = 'admin' | 'co_admin' | 'member'

  interface World {
    role: Role
    open: boolean | undefined
    present: boolean
    // The PUT's answer where a test sets one, and a gate to hold it on.
    status?: number
    network?: boolean
    hold?: Gate
    // The group's own read, refused.
    groupFails?: boolean
    log: { method: string; path: string; body: unknown }[]
  }
  let world: World

  const groupBody = () => ({
    id: 'g-1',
    name: 'The Lees',
    group_type: 'HOUSEHOLD',
    admin_person_id: 'person-ada',
    member_count: 2,
    caller_role: world.role,
    cover: null,
    ...(world.open === undefined ? {} : { chat_history_open: world.open }),
    created_at: '2026-10-27T12:00:00+00:00',
    updated_at: null,
  })
  const json = (status: number, body: unknown) => new Response(JSON.stringify(body), { status })

  function stubServer() {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (url: string, init?: RequestInit) => {
        const method = init?.method ?? 'GET'
        const p = String(url).replace(/^https?:\/\/[^/]+/, '')
        const body = init?.body === undefined ? undefined : JSON.parse(String(init.body))
        world.log.push({ method, path: p, body })
        if (p === '/auth/me') {
          return json(200, {
            id: 'person-ada',
            display_name: 'Ada',
            email: 'ada@example.com',
            timezone: 'America/Chicago',
            account_id: 'acct-ada',
            plans_offered: true,
          })
        }
        if (p === '/groups') return json(200, { groups: [] })
        if (p === '/gatherings') return json(200, { gatherings: [] })
        if (p === '/chats/new') return json(200, { groups: [], gatherings: [] })
        if (p === '/groups/g-1/chat-history' && method === 'PUT') {
          await world.hold?.promise
          if (world.network) throw new TypeError('Failed to fetch')
          if (world.status !== undefined) return json(world.status, { detail: 'Not Found' })
          world.open = (body as { on: boolean }).on
          return json(200, groupBody())
        }
        if (!world.present) return json(404, { detail: 'Not Found' })
        if (p === '/groups/g-1' && method === 'GET') {
          return world.groupFails ? json(500, {}) : json(200, groupBody())
        }
        if (p === '/groups/g-1/members') {
          return json(200, {
            members: [
              { membership_id: 'mem-ada', display_name: 'Ada', role: world.role, is_self: true },
              { membership_id: 'mem-cal', display_name: 'Cal', role: 'member', is_self: false },
            ],
          })
        }
        if (p === '/groups/g-1/link') return json(200, { url: null, expires_at: null })
        if (p === '/groups/g-1/join-requests') {
          return json(200, {
            join_requests: [{ id: 'req-zoe', display_name: 'Zoe', created_at: '2026-10-26T15:00:00+00:00' }],
          })
        }
        if (p === '/groups/g-1/invitations') return json(200, { pending: [] })
        return json(404, { detail: 'Not Found' })
      }),
    )
  }

  beforeEach(() => {
    localStorage.clear()
    setToken('token-ada')
    world = { role: 'admin', open: false, present: true, log: [] }
    stubServer()
  })

  afterEach(() => {
    cleanup()
    vi.unstubAllGlobals()
    localStorage.clear()
  })

  async function openPage(over: Partial<World> = {}) {
    Object.assign(world, over)
    render(
      <MemoryRouter initialEntries={['/groups/g-1/people']}>
        <AuthProvider>
          <App />
        </AuthProvider>
      </MemoryRouter>,
    )
    await screen.findByRole('list', { name: 'Members' })
    await settle()
  }

  const card = () => screen.getByRole('region', { name: 'Past messages' })
  const theSwitch = () => screen.getByRole<HTMLButtonElement>('switch', { name: SWITCH })
  const button = (name: string) => screen.getByRole<HTMLButtonElement>('button', { name })
  const step = () => screen.queryByRole('group', { name: SENTENCE })
  const puts = () => world.log.filter((call) => call.method !== 'GET')
  const reads = (path: string) => world.log.filter((call) => call.method === 'GET' && call.path === path).length

  async function press(control: HTMLElement) {
    control.focus()
    fireEvent.click(control)
    await settle()
  }
  async function held(control: HTMLElement, movedTo?: HTMLElement) {
    world.hold = gate()
    await pressHeld(control, world.hold, movedTo)
  }

  test('is the admin’s alone, after Invite people and before Name and description', async () => {
    await openPage()
    const titles = screen.getAllByRole('heading', { level: 2 }).map((heading) => heading.textContent)
    expect(titles).toEqual([
      'Members',
      'Requests to join',
      'Invite people',
      'Past messages',
      'Name and description',
      'Leave this group',
    ])
    expect(within(card()).getByText(CLOSED_HINT)).toBeTruthy()
    expect(theSwitch().getAttribute('aria-checked')).toBe('false')
    for (const role of ['co_admin', 'member'] as const) {
      cleanup()
      await openPage({ role })
      expect(screen.queryByRole('region', { name: 'Past messages' })).toBeNull()
      expect(screen.queryByRole('switch')).toBeNull()
    }
  })

  test('is not drawn where the API answers without the setting', async () => {
    await openPage({ open: undefined })
    expect(screen.queryByRole('region', { name: 'Past messages' })).toBeNull()
  })

  test('open, it says so', async () => {
    await openPage({ open: true })
    expect(within(card()).getByText(OPEN_HINT)).toBeTruthy()
    expect(within(card()).queryByText(CLOSED_HINT)).toBeNull()
    expect(theSwitch().getAttribute('aria-checked')).toBe('true')
  })

  test('turning it on asks first: the press opens the step, focus on it, and sends nothing', async () => {
    await openPage()
    await press(theSwitch())
    expect(step()).not.toBeNull()
    expect(document.activeElement).toBe(step())
    expect(step()!.getAttribute('tabindex')).toBe('-1')
    expect(within(step()!).getAllByRole('button').map((one) => one.textContent)).toEqual(['Open past messages', 'Not now'])
    expect(theSwitch().getAttribute('aria-checked')).toBe('false')
    expect(puts()).toEqual([])
    // Not now leaves it as it was, and gives focus back to the switch.
    await press(button('Not now'))
    expect(step()).toBeNull()
    expect(document.activeElement).toBe(theSwitch())
    // So does a second press of the switch.
    await press(theSwitch())
    await press(theSwitch())
    expect([step(), puts()]).toEqual([null, []])
  })

  test('the switch never moves before the server has answered; then it is on, focus on it', async () => {
    await openPage()
    await press(theSwitch())
    world.hold = gate()
    fireEvent.click(button('Open past messages'))
    await settle()
    expect([theSwitch().getAttribute('aria-checked'), button('Open past messages').disabled]).toEqual(['false', true])
    dropFocusToBody()
    await act(async () => world.hold!.release())
    await settle()
    expect(puts()).toEqual([{ method: 'PUT', path: '/groups/g-1/chat-history', body: { on: true } }])
    expect([theSwitch().getAttribute('aria-checked'), step()]).toEqual(['true', null])
    expect(within(card()).getByText(OPEN_HINT)).toBeTruthy()
    expect(document.activeElement).toBe(theSwitch())
  })

  test('turning it off is one press', async () => {
    await openPage({ open: true })
    await held(theSwitch())
    expect(puts()).toEqual([{ method: 'PUT', path: '/groups/g-1/chat-history', body: { on: false } }])
    expect(theSwitch().getAttribute('aria-checked')).toBe('false')
    expect(within(card()).getByText(CLOSED_HINT)).toBeTruthy()
    expect(document.activeElement).toBe(theSwitch())
  })

  test.each([
    ['a server’s failure', { status: 500 }],
    ['no answer', { network: true }],
  ])('%s keeps the step open with its line, focus on its own button', async (_, over) => {
    await openPage(over)
    await press(theSwitch())
    await held(button('Open past messages'))
    expect(step()).not.toBeNull()
    expect(within(card()).getByRole('alert').textContent).toContain(FAILED)
    expect(document.activeElement).toBe(button('Open past messages'))
    expect(theSwitch().getAttribute('aria-checked')).toBe('false')
    // Tried again, it lands, and the line goes.
    world.status = undefined
    world.network = false
    await held(button('Open past messages'))
    expect(within(card()).queryByRole('alert')).toBeNull()
    expect(theSwitch().getAttribute('aria-checked')).toBe('true')
  })

  test('a turn-off that failed leaves it on, its line there, focus on the switch', async () => {
    await openPage({ open: true, status: 500 })
    await held(theSwitch())
    expect(theSwitch().getAttribute('aria-checked')).toBe('true')
    expect(within(card()).getByRole('alert').textContent).toContain(FAILED)
    expect(document.activeElement).toBe(theSwitch())
  })

  test('a 404 says the setting is not the caller’s any more; Refresh reads again, and the card goes', async () => {
    await openPage({ status: 404 })
    await press(theSwitch())
    await held(button('Open past messages'))
    expect(step()).toBeNull()
    expect(within(card()).getByRole('alert').textContent).toContain(NOT_ALLOWED)
    expect(document.activeElement).toBe(button('Refresh'))
    // Someone else runs the group now.
    world.role = 'member'
    const before = [reads('/groups/g-1'), reads('/groups/g-1/members')]
    await press(button('Refresh'))
    expect([reads('/groups/g-1'), reads('/groups/g-1/members')]).toEqual([before[0] + 1, before[1] + 1])
    expect(screen.queryByRole('region', { name: 'Past messages' })).toBeNull()
    // The card went with focus in it: to the page's heading.
    expect(document.activeElement).toBe(screen.getByRole('heading', { level: 1, name: 'People' }))
  })

  test('Refresh with the role still the caller’s keeps the card, focus on the switch', async () => {
    await openPage({ open: true, status: 404 })
    await held(theSwitch())
    expect(document.activeElement).toBe(button('Refresh'))
    await press(button('Refresh'))
    expect(within(card()).queryByRole('alert')).toBeNull()
    expect(document.activeElement).toBe(theSwitch())
  })

  test('Refresh in a group the caller has left is the not-found screen, focus on its heading', async () => {
    await openPage({ open: true, status: 404 })
    await held(theSwitch())
    world.present = false
    await press(button('Refresh'))
    expect(document.activeElement).toBe(screen.getByRole('heading', { level: 1, name: 'Nothing here' }))
  })

  test('Refresh that fails is the failed screen, focus on Try again', async () => {
    await openPage({ open: true, status: 404 })
    await held(theSwitch())
    world.groupFails = true
    await press(button('Refresh'))
    expect(document.activeElement).toBe(button('Try again'))
  })

  test('a person who moved elsewhere while it waited keeps their place', async () => {
    await openPage({ open: true })
    const crumb = screen.getByRole('link', { name: 'The Lees' })
    await held(theSwitch(), crumb)
    expect(theSwitch().getAttribute('aria-checked')).toBe('false')
    expect(document.activeElement).toBe(crumb)
  })

  test('one step and one act at a time on the page', async () => {
    await openPage()
    await press(theSwitch())
    // Another step opens: this one closes.
    await press(button('Approve'))
    expect(step()).toBeNull()
    await press(theSwitch())
    expect(screen.queryByRole('button', { name: 'Not yet' })).toBeNull()
    // While it is being sent no other act starts.
    world.hold = gate()
    fireEvent.click(button('Open past messages'))
    await settle()
    expect(button('Approve').disabled).toBe(true)
    fireEvent.click(button('Open past messages'))
    await act(async () => world.hold!.release())
    await settle()
    expect(puts()).toHaveLength(1)
    expect(button('Approve').disabled).toBe(false)
  })

  test('its failure’s line goes with the page’s next act', async () => {
    await openPage({ open: true, status: 500 })
    await held(theSwitch())
    await press(button('Approve'))
    expect(within(card()).queryByRole('alert')).toBeNull()
  })

  test('approving someone says they will read past messages, only while they are open', async () => {
    const plain =
      "Zoe will join The Lees and see its members. The group's upcoming gatherings will include them."
    await openPage()
    await press(button('Approve'))
    expect(document.activeElement).toBe(screen.getByRole('group', { name: plain }))
    cleanup()
    await openPage({ open: true })
    await press(button('Approve'))
    expect(document.activeElement).toBe(
      screen.getByRole('group', { name: `${plain} Zoe will be able to read the chat's past messages.` }),
    )
    // For a co-admin as well, who has no card.
    cleanup()
    await openPage({ open: true, role: 'co_admin' })
    await press(button('Approve'))
    expect(screen.getByText(`${plain} Zoe will be able to read the chat's past messages.`)).toBeTruthy()
  })
})

// ---------------------------------------------------------------------------
// The chat
// ---------------------------------------------------------------------------

describe('the group’s chat', () => {
  const GROUP = '/groups/g-1/chat'
  const KEY = 'group:g-1'
  const CLOSED_NOTICE =
    "Only The Lees' members can read this chat. People who join later see it from the day they join, unless the group's admin opens past messages."
  const OPEN_NOTICE = "Only The Lees' members can read this chat. People who join later can read all of it."
  const flat = (words: string | null | undefined) => (words ?? '').replace(/\s+/g, ' ').trim()
  const lines = () => [...thread().querySelectorAll('.sysline')].map((line) => flat(line.textContent))
  const line = (id: string, minutes: number, kind: string, by: string = LEO): ChatItem =>
    said(id, minutes, { kind, body: null, author: { display_name: by, is_self: by === ME } })
  const setOpen = (open: boolean | undefined) => (chats.groups['g-1'].chat_history_open = open)

  beforeEach(() => startWorld())
  afterEach(() => {
    cleanup()
    endWorld()
  })

  test('its notice by the setting, and the closed one where the API says nothing', async () => {
    for (const [open, words] of [
      [false, CLOSED_NOTICE],
      [true, OPEN_NOTICE],
      [undefined, CLOSED_NOTICE],
    ] as const) {
      setOpen(open)
      await openChatAt(GROUP)
      expect(screen.getByText(words)).toBeTruthy()
      cleanup()
    }
  })

  test('the two lines, theirs and yours, and the join line by the setting', async () => {
    chatOf(KEY).items = [
      line('j', 30, 'joined'),
      line('mine', 25, 'joined', ME),
      line('o', 20, 'chat_history_opened'),
      line('c', 15, 'chat_history_closed', ME),
      line('o2', 10, 'chat_history_opened', 'a former member'),
    ]
    setOpen(true)
    await openChatAt(GROUP)
    expect(lines()).toEqual([
      'Leo Brandt joined the group.',
      'You joined the group.',
      "Leo Brandt opened the chat's past messages to everyone in the group.",
      "You closed the chat's past messages. Members see the chat from the day they joined.",
      "A former member opened the chat's past messages to everyone in the group.",
    ])
    // A line takes no act and no reaction.
    expect(within(thread()).queryByRole('button')).toBeNull()
    cleanup()
    setOpen(false)
    await openChatAt(GROUP)
    expect(lines().slice(0, 2)).toEqual([
      'Leo Brandt joined the group. Leo Brandt sees the chat from today on.',
      'You joined the group. You see the chat from today on.',
    ])
  })

  test('closing under a reader: the old words leave the page with the line, before anything is read again', async () => {
    setOpen(true)
    const old = said('old', 600, { body: 'From before you came' })
    const recent = said('b', 20, { body: 'Since you came' })
    chatOf(KEY).items = [old, recent]
    await openChatAt(GROUP)
    expect(screen.getByText('From before you came')).toBeTruthy()

    const closing = line('z', 0, 'chat_history_closed')
    chatOf(KEY).items = [recent]
    say(KEY, closing)
    setOpen(false)
    const freshRead = gate()
    const groupRead = gate()
    stage('GET', /\/groups\/g-1\/chat\?open=true$/, { hold: freshRead })
    stage('GET', /\/groups\/g-1$/, { hold: groupRead })
    await act(async () => void document.dispatchEvent(new Event('visibilitychange')))
    await waitFor(() => expect(lines()).toHaveLength(1))
    // Neither read has answered, and the old words are gone.
    expect(document.body.innerHTML).not.toContain('From before you came')
    expect(screen.getByText(CLOSED_NOTICE)).toBeTruthy()
    expect(flat(live()?.textContent)).toBe(
      "Leo Brandt closed the chat's past messages. Members see the chat from the day they joined.",
    )
    await act(async () => {
      freshRead.release()
      groupRead.release()
    })
    await settle()
    expect(screen.getByText('Since you came')).toBeTruthy()
    expect(document.body.innerHTML).not.toContain('From before you came')
  })

  test('opening under a reader: the way back appears without a reload, and the notice follows', async () => {
    const chat = chatOf(KEY)
    const past = Array.from({ length: 6 }, (_, n) => said(`p${n}`, 600 - n, { body: `Past ${n}` }))
    const recent = said('b', 20, { body: 'Since you came' })
    chat.items = [recent]
    chat.page = 4
    setOpen(false)
    await openChatAt(GROUP)
    expect(screen.queryByRole('button', { name: 'Show earlier messages' })).toBeNull()

    chat.items = [...past, recent]
    say(KEY, line('z', 0, 'chat_history_opened'))
    setOpen(true)
    await check()
    await settle()
    expect(screen.getByText(OPEN_NOTICE)).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Show earlier messages' })).toBeTruthy()
    expect(screen.getByText('Past 5')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Show earlier messages' }))
    await settle()
    expect(screen.getByText('Past 0')).toBeTruthy()
    expect(screen.queryByRole('button', { name: 'Show earlier messages' })).toBeNull()
  })

  test('opening moves nothing on screen', async () => {
    stubObservers()
    const geometry = stubGeometry()
    const chat = chatOf(KEY)
    const kept = Array.from({ length: 12 }, (_, n) => said(`k${n}`, 60 - n))
    chat.items = kept
    setOpen(false)
    await openChatAt(GROUP)
    await geometry.at(300)
    const row = () => screen.getByText('The words of k4').closest('li')!
    const stood = geometry.place(row()).top
    chat.items = [...Array.from({ length: 5 }, (_, n) => said(`p${n}`, 600 - n)), ...kept]
    say(KEY, line('z', 0, 'chat_history_opened'))
    setOpen(true)
    await check()
    await settle()
    expect(screen.getByText('The words of p0')).toBeTruthy()
    expect(geometry.place(row()).top).toBe(stood)
  })

  test('closing keeps a reader’s place where the message they were at is theirs to read', async () => {
    stubObservers()
    const geometry = stubGeometry()
    const chat = chatOf(KEY)
    const kept = Array.from({ length: 12 }, (_, n) => said(`k${n}`, 60 - n))
    chat.items = kept
    setOpen(true)
    await openChatAt(GROUP)
    await geometry.at(300)
    const row = () => screen.getByText('The words of k4').closest('li')!
    const stood = geometry.place(row()).top
    say(KEY, line('z', 0, 'chat_history_closed'))
    setOpen(false)
    await check()
    await settle()
    expect(geometry.place(row()).top).toBe(stood)
  })

  test('a gathering’s chat asks nothing of the group and keeps its own notice', async () => {
    setOpen(true)
    await openChatAt('/gatherings/x-1/chat')
    expect(screen.queryByText(OPEN_NOTICE)).toBeNull()
    expect(asked(/^\/groups\/g-1$/)).toEqual([])
  })
})
