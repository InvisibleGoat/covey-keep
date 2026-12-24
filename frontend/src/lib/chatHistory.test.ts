// CK-116 — a chat's past messages: the words as approved, the one call's exact
// body and what its answers come to, and when the page draws the card at all.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import {
  CHANGE_FAILED,
  CLOSED_HINT,
  historyCard,
  NOT_ALLOWED,
  NOT_NOW,
  OPEN_PAST_MESSAGES,
  openHint,
  openSentence,
  PAST_MESSAGES,
  setChatHistory,
  SWITCH_LABEL,
} from './chatHistory'
import type { Group } from './groups'
import { clearToken, setToken } from './session'

const group = (over: Partial<Group> = {}): Group => ({
  id: 'g-1',
  name: 'The Lees',
  group_type: 'HOUSEHOLD',
  admin_person_id: null,
  member_count: 3,
  caller_role: 'admin',
  chat_history_open: false,
  created_at: '2026-10-27T12:00:00+00:00',
  updated_at: null,
  ...over,
})

beforeEach(() => setToken('session-test'))
afterEach(() => {
  vi.unstubAllGlobals()
  clearToken()
})

describe('the words', () => {
  it('says the approved words as they are', () => {
    expect([PAST_MESSAGES, SWITCH_LABEL, CLOSED_HINT, OPEN_PAST_MESSAGES, NOT_NOW]).toEqual([
      'Past messages',
      'Let everyone read past messages',
      'New members see the chat from the day they join.',
      'Open past messages',
      'Not now',
    ])
    expect(openHint('The Lees')).toBe('Everyone in The Lees can read its whole chat, from the first message.')
    expect(openSentence('The Lees')).toBe(
      'Everyone in The Lees, and anyone who joins later, will be able to read every message in its chat, including ones sent before today. The chat will say you opened it.',
    )
    expect([NOT_ALLOWED, CHANGE_FAILED]).toEqual([
      "You can't change this setting any more.",
      'Something went wrong. Nothing was changed — try again.',
    ])
  })
})

describe('whether the card is drawn', () => {
  it('is for the admin alone, and only where the server says which way it stands', () => {
    expect(historyCard(group())).toEqual({ open: false })
    expect(historyCard(group({ chat_history_open: true }))).toEqual({ open: true })
    expect(historyCard(group({ caller_role: 'co_admin' }))).toBeNull()
    expect(historyCard(group({ caller_role: 'member' }))).toBeNull()
    // An API from before the setting answers without it.
    expect(historyCard(group({ chat_history_open: undefined }))).toBeNull()
  })
})

describe('the call', () => {
  function answer(respond: () => Response | Promise<Response>) {
    const mock = vi.fn(async (_url: string, _init?: RequestInit) => respond())
    vi.stubGlobal('fetch', mock)
    return mock
  }

  it('puts exactly the one value, and hands back the group', async () => {
    for (const on of [true, false]) {
      const body = group({ chat_history_open: on })
      const mock = answer(() => new Response(JSON.stringify(body), { status: 200 }))
      expect(await setChatHistory('g-1', on)).toEqual({ ok: true, group: body })
      const [url, init] = mock.mock.calls[0]
      expect(url).toMatch(/\/groups\/g-1\/chat-history$/)
      expect([init?.method, JSON.parse(String(init?.body))]).toEqual(['PUT', { on }])
    }
  })

  it('answers a code and never the server’s words', async () => {
    answer(() => new Response(JSON.stringify({ detail: 'Not Found' }), { status: 404 }))
    expect(await setChatHistory('g-1', true)).toEqual({ ok: false, code: 'not_found' })
    answer(() => new Response('{}', { status: 500 }))
    expect(await setChatHistory('g-1', true)).toEqual({ ok: false, code: 'failed' })
    answer(() => Promise.reject(new TypeError('Failed to fetch')))
    expect(await setChatHistory('g-1', true)).toEqual({ ok: false, code: 'unreachable' })
  })
})
