// CK-115 — the 6-digit sign-in code on Check your email (THE DESIGN F and G;
// THE WORDS 2, approved by Steven 2026-12-22), through the app's REAL route
// table with the REAL AuthProvider over the real session store, under
// StrictMode (the CK-76.1 Gotcha: a sign-in is urgent and a navigation is a
// transition, so only the whole tree shows which one wins).
//
// The values under test:
// - the card's every line as a literal, its field and its three buttons, and
//   the card of an answer with no `request_id` (the old API, in the deploy
//   window) exactly as it was, with no field;
// - what is sent, and when: a pasted *123 456* as six digits, on the button
//   or Enter and never by itself, in the body and never in an address;
// - each answer's line, an alert that describes the field, and where focus
//   goes (CK-94's rule), a person who moved on keeping their place;
// - Send a new code: the same request again while the page holds the
//   address, the form after a reload;
// - the card after a reload, for 15 minutes; what is stored, exactly the id
//   and the time; and each thing that clears it;
// - an invitation's sign-in link, or the group link's: the press clears a
//   waiting sign-in, so the form is drawn and never an older request's card,
//   and opening the landing clears nothing;
// - the code in no storage, no address and no markup but its field;
// - WHERE A SIGN-IN LANDS, one rule for the link, the code and the passkey: a
//   parked page, else a parked invitation, else Groups.
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { StrictMode } from 'react'
import { MemoryRouter, useLocation } from 'react-router-dom'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import App from '../App'
import { AuthProvider } from '../auth/AuthContext'
import { PRODUCT_NAME } from '../brand'
import { storeInvitationToken } from '../lib/invitations'
import { RETURN_PATH_KEY } from '../lib/returnPath'
import { getToken, setToken } from '../lib/session'
import { dropFocusToBody, gate, pressHeld, settle, type Gate } from '../test-support/focus'

vi.mock('@simplewebauthn/browser', () => ({
  browserSupportsWebAuthn: () => true,
  startRegistration: async () => ({}),
  startAuthentication: async () => ({ id: 'credential' }),
}))

const KEY = 'covey-keep:pending-sign-in'
const FIRST = '11111111-1111-4111-8111-111111111111'
const SECOND = '22222222-2222-4222-8222-222222222222'
const CODE = '804217'
const MINUTE = 60_000

const WRONG = "That code didn't work. Check it and try again."
const LOCKED = 'That code has been tried too many times. Open the link in the email instead.'
const EXPIRED = 'That code has expired or was already used. Send a new one.'
const NOT_SIX = 'The code is 6 digits.'
const FAILED = 'Something went wrong. Try again.'

const person = {
  id: 'person-bea',
  display_name: 'Bea',
  email: 'bea@example.com',
  // A set zone, so the provider's first-sign-in capture never PATCHes.
  timezone: 'America/Chicago',
  account_id: 'acct-bea',
  terms_current: true,
}

const group = {
  id: 'g-1',
  name: 'The Lees',
  group_type: 'HOUSEHOLD',
  admin_person_id: 'person-ada',
  member_count: 2,
  caller_role: 'member',
  created_at: '2026-10-27T12:00:00+00:00',
  updated_at: null,
}

type Answer = { status: number; body?: unknown } | 'network'

const DETAIL = 'If that address can receive email, a sign-in link is on its way.'
const sent = (id: string): Answer => ({ status: 202, body: { detail: DETAIL, request_id: id } })
const refused = (code: string): Answer => ({ status: 409, body: { detail: { code, message: 'the server’s words' } } })
const signedIn: Answer = { status: 200, body: { token: 'session-code' } }

let asks: Answer[]
let checks: Answer[]
let hold: { ask?: Gate; check?: Gate }
let log: { key: string; body: unknown }[]
// What an invitation's preview answers; the two groups' are always valid here.
let invitation: { status: string; gathering_title?: string }

function reply(answer: Answer): Response {
  if (answer === 'network') throw new TypeError('Failed to fetch')
  return new Response(JSON.stringify(answer.body ?? {}), { status: answer.status })
}

function stubServer() {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string | URL | Request, init?: RequestInit) => {
      const key = `${init?.method ?? 'GET'} ${String(input).replace(/^https?:\/\/[^/]+/, '')}`
      log.push({ key, body: typeof init?.body === 'string' ? JSON.parse(init.body) : undefined })
      switch (key) {
        case 'POST /auth/request-link': {
          const answer = asks.shift() ?? sent(FIRST)
          await hold.ask?.promise
          return reply(answer)
        }
        case 'POST /auth/verify-code': {
          const answer = checks.shift() ?? refused('wrong_code')
          await hold.check?.promise
          return reply(answer)
        }
        case 'GET /health':
          return reply({ status: 200, body: { status: 'ok' } })
        case 'GET /auth/me':
          return reply({ status: 200, body: person })
        case 'POST /auth/passkey/begin':
          return reply({ status: 200, body: { challenge: 'c' } })
        case 'POST /auth/passkey/complete':
          return reply({ status: 200, body: { token: 'session-passkey' } })
        case 'GET /groups':
          return reply({ status: 200, body: { groups: [] } })
        case 'GET /gatherings':
          return reply({ status: 200, body: { gatherings: [] } })
        case 'GET /groups/g-1':
          return reply({ status: 200, body: group })
        case 'GET /groups/g-1/gatherings':
          return reply({ status: 200, body: { gatherings: [] } })
        case 'POST /group-links/preview':
        case 'POST /group-invitations/preview':
          return reply({ status: 200, body: { status: 'valid', group_name: 'The Lees' } })
        case 'POST /invitations/preview':
          return reply({ status: 200, body: invitation })
        case 'POST /me/invitations/open':
          return reply({ status: 200, body: { status: 'used', id: null, name: null } })
        default:
          return reply({ status: 404, body: { detail: 'Not Found' } })
      }
    }),
  )
}

function LocationProbe() {
  const location = useLocation()
  return <span data-testid="location">{location.pathname + location.search + location.hash}</span>
}

function open(address = '/') {
  return render(
    <StrictMode>
      <MemoryRouter initialEntries={[address]}>
        <AuthProvider>
          <App />
          <LocationProbe />
        </AuthProvider>
      </MemoryRouter>
    </StrictMode>,
  )
}

const where = () => screen.getByTestId('location').textContent
const bodies = (key: string) => log.filter((entry) => entry.key === key).map((entry) => entry.body)
const stored = () => localStorage.getItem(KEY)
const heading = () => screen.getByRole('heading', { name: 'Check your email' })
const field = () => screen.getByLabelText<HTMLInputElement>('6-digit code')
const button = (name: string) => screen.getByRole<HTMLButtonElement>('button', { name })

async function ask(address = 'bea@example.com') {
  fireEvent.change(await screen.findByLabelText('Email address'), { target: { value: address } })
  fireEvent.click(screen.getByRole('checkbox'))
  fireEvent.click(button('Email me a sign-in code'))
  return screen.findByRole('heading', { name: 'Check your email' })
}

async function card() {
  open()
  await ask()
  await settle()
}

const type = (value: string) => fireEvent.change(field(), { target: { value } })

// A reload: the tree gone and drawn again, storage kept.
async function reload(address = '/') {
  cleanup()
  open(address)
  await settle()
}

function cardLines(): string[] {
  const section = heading().closest('section') as HTMLElement
  return Array.from(section.querySelectorAll('p, label, button')).map((node) =>
    (node.textContent ?? '').replace(/\s+/g, ' ').trim(),
  )
}

// The line an answer drew: one alert, which the field is described by.
function line(): string | null {
  const alert = screen.getByRole('alert')
  expect(alert.id).not.toBe('')
  expect(field().getAttribute('aria-describedby')).toBe(alert.id)
  return alert.textContent
}

beforeEach(() => {
  localStorage.clear()
  sessionStorage.clear()
  window.location.hash = ''
  asks = []
  checks = []
  hold = {}
  log = []
  invitation = { status: 'used' }
  stubServer()
})

afterEach(() => {
  cleanup()
  vi.useRealTimers()
  vi.unstubAllGlobals()
  localStorage.clear()
  window.location.hash = ''
  document.querySelectorAll('[data-outside]').forEach((node) => node.remove())
})

// ------------------------------------------------------------- the card

test('the card, every line a literal in its order, with focus on its heading', async () => {
  await card()
  expect(cardLines()).toEqual([
    `If that address can receive email, a message from ${PRODUCT_NAME} is on its way.`,
    'Type the 6-digit code from the email, or open its link. They work for 15 minutes.',
    '6-digit code',
    'Sign in',
    'Not there in a few minutes? Check your spam folder.',
    'Send a new code',
    'Use a different address',
  ])
  expect(document.activeElement).toBe(heading())
})

test('the field takes a phone’s digits and its offered code, and a pasted space', async () => {
  await card()
  expect(field().type).toBe('text')
  expect(field().getAttribute('inputmode')).toBe('numeric')
  expect(field().getAttribute('autocomplete')).toBe('one-time-code')
  expect(field().hasAttribute('maxlength')).toBe(false)
  expect(field().value).toBe('')
})

test('an answer with no request_id, the old API’s: the card as it was, with no field and nothing stored', async () => {
  asks = [{ status: 202, body: { detail: DETAIL } }]
  await card()
  expect(cardLines()).toEqual([
    `If that address can receive email, a message from ${PRODUCT_NAME} is on its way.`,
    'The link works once and expires in 15 minutes.',
    'Not there in a few minutes? Check your spam folder.',
    'Use a different address',
  ])
  expect(screen.queryByRole('textbox')).toBeNull()
  expect(stored()).toBeNull()
})

// ------------------------------------------------------------- what is sent

test.each(['123 456', '123-456', ' 123456 ', '123\u00a0456'])(
  'a pasted %j is sent as its six digits, in the body and in no address, on the press alone',
  async (pasted) => {
    await card()
    type(pasted)
    await settle()
    expect(bodies('POST /auth/verify-code')).toEqual([])
    fireEvent.click(button('Sign in'))
    await settle()
    expect(bodies('POST /auth/verify-code')).toEqual([{ request_id: FIRST, code: '123456' }])
    expect(log.map((entry) => entry.key).join(' ')).not.toMatch(/123.?456/)
  },
)

test('Enter in the field sends it too, and a second one while it waits sends nothing', async () => {
  await card()
  type(CODE)
  hold.check = gate()
  const form = field().closest('form') as HTMLFormElement
  fireEvent.submit(form)
  await waitFor(() => expect(button('Signing in…').disabled).toBe(true))
  fireEvent.submit(form)
  // Nothing else on the card can be pressed over the answer.
  expect(button('Send a new code').disabled).toBe(true)
  expect(button('Use a different address').disabled).toBe(true)
  await act(async () => hold.check?.release())
  await settle()
  expect(bodies('POST /auth/verify-code')).toHaveLength(1)
  expect(button('Sign in').disabled).toBe(false)
})

test.each(['', '12345', '1234567', '12345a', '１２３４５６'])(
  '%j is not six digits: said on the field, and nothing sent',
  async (typed) => {
    await card()
    type(typed)
    fireEvent.click(button('Sign in'))
    await settle()
    expect(line()).toBe(NOT_SIX)
    expect(document.activeElement).toBe(field())
    expect(bodies('POST /auth/verify-code')).toEqual([])
  },
)

// ------------------------------------------------------------- the answers

async function answered(answer: Answer, movedTo?: HTMLElement) {
  await card()
  type(CODE)
  checks = [answer]
  const waiting = gate()
  hold.check = waiting
  await pressHeld(button('Sign in'), waiting, movedTo)
}

test('a wrong code: its line, and focus back on the field with its text selected', async () => {
  await answered(refused('wrong_code'))
  expect(line()).toBe(WRONG)
  expect(document.activeElement).toBe(field())
  expect(field().value).toBe(CODE)
  expect([field().selectionStart, field().selectionEnd]).toEqual([0, CODE.length])
  // The record still stands: a reload keeps the card.
  expect(stored()).not.toBeNull()
})

test.each([
  ['code_locked', LOCKED],
  ['code_expired', EXPIRED],
])('%s: its line, and focus on Send a new code', async (code, words) => {
  await answered(refused(code))
  expect(line()).toBe(words)
  expect(document.activeElement).toBe(button('Send a new code'))
})

test('a 422 at the code reads as not six digits, focus on the field', async () => {
  await answered({ status: 422, body: { detail: [{ loc: ['body', 'code'], msg: 'Value error, The code is 6 digits.', type: 'value_error' }] } })
  expect(line()).toBe(NOT_SIX)
  expect(document.activeElement).toBe(field())
})

test.each<[string, Answer]>([
  ['a 500', { status: 500 }],
  ['a lost connection', 'network'],
  ['a refusal it doesn’t know', refused('something_new')],
  ['a 200 with no token', { status: 200, body: {} }],
])('%s: the failed line, and focus back on Sign in', async (_name, answer) => {
  await answered(answer)
  expect(line()).toBe(FAILED)
  expect(document.activeElement).toBe(button('Sign in'))
  expect(getToken()).toBeNull()
})

test.each(['wrong_code', 'code_locked', 'code_expired'])(
  '%s: a person who moved on while it waited keeps their place',
  async (code) => {
    const away = document.createElement('button')
    away.dataset.outside = ''
    document.body.append(away)
    await answered(refused(code), away)
    expect(screen.getByRole('alert')).toBeTruthy()
    expect(document.activeElement).toBe(away)
  },
)

test('a line goes with the next press', async () => {
  await answered(refused('wrong_code'))
  hold.check = gate()
  fireEvent.click(button('Sign in'))
  await waitFor(() => expect(button('Signing in…')).toBeTruthy())
  expect(screen.queryByRole('alert')).toBeNull()
  expect(field().getAttribute('aria-describedby')).toBeNull()
  await act(async () => hold.check?.release())
  await settle()
})

// ------------------------------------------------------------- a new code

test('Send a new code sends the same request again, and the new email’s record is the one a code is tried against', async () => {
  asks = [sent(FIRST), sent(SECOND)]
  await card()
  type('111111')
  checks = [refused('code_locked'), signedIn]
  fireEvent.click(button('Sign in'))
  await screen.findByText(LOCKED)
  const waiting = gate()
  hold.ask = waiting
  await pressHeld(button('Send a new code'), waiting)
  const [one, two] = bodies('POST /auth/request-link')
  expect(two).toEqual(one)
  expect(two).toMatchObject({ email: 'bea@example.com', tos_accepted: true })
  expect(screen.queryByRole('alert')).toBeNull()
  expect(field().value).toBe('')
  expect(document.activeElement).toBe(heading())
  expect(JSON.parse(stored() ?? '{}').requestId).toBe(SECOND)
  type(CODE)
  fireEvent.click(button('Sign in'))
  await waitFor(() => expect(where()).toBe('/groups'))
  expect(bodies('POST /auth/verify-code').at(-1)).toEqual({ request_id: SECOND, code: CODE })
})

test.each<[string, Answer, string]>([
  ['refused for too many', { status: 429 }, 'Too many link requests just now — wait a few minutes and try again.'],
  ['failed', { status: 500 }, FAILED],
  ['lost', 'network', FAILED],
])('Send a new code %s: its line describes the button, focus stays there, and the old code can still be typed', async (_name, answer, words) => {
  asks = [sent(FIRST), answer]
  await card()
  const waiting = gate()
  hold.ask = waiting
  await pressHeld(button('Send a new code'), waiting)
  const alert = screen.getByRole('alert')
  expect(alert.textContent).toBe(words)
  expect(button('Send a new code').getAttribute('aria-describedby')).toBe(alert.id)
  expect(document.activeElement).toBe(button('Send a new code'))
  expect(JSON.parse(stored() ?? '{}').requestId).toBe(FIRST)
  type(CODE)
  checks = [signedIn]
  fireEvent.click(button('Sign in'))
  await waitFor(() => expect(where()).toBe('/groups'))
  expect(bodies('POST /auth/verify-code')).toEqual([{ request_id: FIRST, code: CODE }])
})

test('after a reload the page holds no address, so Send a new code goes back to the form', async () => {
  await card()
  await reload()
  expect(heading()).toBeTruthy()
  fireEvent.click(button('Send a new code'))
  await settle()
  expect(document.activeElement).toBe(screen.getByLabelText('Email address'))
  expect(screen.getByLabelText<HTMLInputElement>('Email address').value).toBe('')
  expect(bodies('POST /auth/request-link')).toHaveLength(1)
})

// ------------------------------------------------------------- a reload

test('the card survives a reload, and the code typed after it signs in', async () => {
  await card()
  await reload()
  expect(cardLines()).toContain('6-digit code')
  type(CODE)
  checks = [signedIn]
  fireEvent.click(button('Sign in'))
  await waitFor(() => expect(where()).toBe('/groups'))
  expect(bodies('POST /auth/verify-code')).toEqual([{ request_id: FIRST, code: CODE }])
  expect(getToken()).toBe('session-code')
})

test('what is stored is exactly the request’s id and the time, never the address', async () => {
  const before = Date.now()
  await card()
  const kept = JSON.parse(stored() ?? '{}') as { requestId: string; sentAt: number }
  expect(Object.keys(kept).sort()).toEqual(['requestId', 'sentAt'])
  expect(kept.requestId).toBe(FIRST)
  expect(kept.sentAt).toBeGreaterThanOrEqual(before)
  expect(kept.sentAt).toBeLessThanOrEqual(Date.now())
  expect(Object.keys(localStorage)).toEqual([KEY])
  expect(JSON.stringify({ ...localStorage, ...sessionStorage })).not.toContain('bea')
})

test('for 15 minutes and no longer: past them the form is drawn and nothing is left stored', async () => {
  await card()
  localStorage.setItem(KEY, JSON.stringify({ requestId: FIRST, sentAt: Date.now() - 15 * MINUTE + 5000 }))
  await reload()
  expect(heading()).toBeTruthy()
  localStorage.setItem(KEY, JSON.stringify({ requestId: FIRST, sentAt: Date.now() - 15 * MINUTE - 1 }))
  await reload()
  expect(screen.queryByRole('heading', { name: 'Check your email' })).toBeNull()
  expect(screen.getByLabelText('Email address')).toBeTruthy()
  expect(stored()).toBeNull()
})

test('Use a different address clears it, and so does an expired code', async () => {
  await card()
  fireEvent.click(button('Use a different address'))
  await settle()
  expect(stored()).toBeNull()
  expect(document.activeElement).toBe(screen.getByLabelText('Email address'))
  cleanup()
  log = []
  await answered(refused('code_expired'))
  expect(stored()).toBeNull()
  await reload()
  expect(screen.getByLabelText('Email address')).toBeTruthy()
})

test('a sign-in of any kind clears it: the code, the link and the passkey', async () => {
  // The code.
  await card()
  type(CODE)
  checks = [signedIn]
  fireEvent.click(button('Sign in'))
  await waitFor(() => expect(where()).toBe('/groups'))
  expect(stored()).toBeNull()
  cleanup()
  localStorage.clear()
  // The link, opened in this browser.
  await card()
  expect(stored()).not.toBeNull()
  cleanup()
  window.location.hash = '#token=session-link'
  open('/auth/callback')
  await waitFor(() => expect(where()).toBe('/groups'))
  expect(stored()).toBeNull()
  cleanup()
  localStorage.clear()
  // The passkey, from the form a reloaded card went back to.
  await card()
  await reload()
  fireEvent.click(button('Send a new code'))
  expect(stored()).not.toBeNull()
  fireEvent.click(button('Use a passkey'))
  await waitFor(() => expect(where()).toBe('/groups'))
  expect(stored()).toBeNull()
})

// An invitation, or the group's link, opened while an older request still
// waits (CK-115's fix-up; Steven, 2026-12-23): that request may have been sent
// the invite-only note, which has no code, and it never carried the group's
// link, so its card is the wrong place to land.
const LANDINGS = [
  { at: '/groups/join', link: 'Sign in to see the invitation', token: 'covey-keep:group-link-token' },
  { at: '/groups/invitations/accept', link: 'Sign in to see the invitation', token: 'covey-keep:group-invitation-token' },
  { at: '/invitations/accept', link: 'Sign in to see the invitation', token: 'covey-keep:invitation-token' },
]

async function landing({ at, link }: (typeof LANDINGS)[number]) {
  invitation = { status: 'valid', gathering_title: 'Lake weekend' }
  await card()
  cleanup()
  window.location.hash = '#token=landing-token'
  open(at)
  return screen.findByRole('link', { name: link })
}

test.each(LANDINGS)('$at: its sign-in link clears a waiting sign-in and draws the form, parked as before', async (place) => {
  const link = await landing(place)
  expect(stored()).not.toBeNull()
  fireEvent.click(link)
  await waitFor(() => expect(where()).toBe('/'))
  await settle()
  expect(screen.queryByRole('heading', { name: 'Check your email' })).toBeNull()
  expect(screen.getByLabelText('Email address')).toBeTruthy()
  expect(document.activeElement).toBe(document.body)
  expect(stored()).toBeNull()
  expect(localStorage.getItem(RETURN_PATH_KEY)).toContain(`"${place.at}"`)
  expect(localStorage.getItem(place.token)).toBe('landing-token')
})

test('the request made after the group link’s press carries the link', async () => {
  fireEvent.click(await landing(LANDINGS[0]))
  await ask()
  const asked = bodies('POST /auth/request-link') as Record<string, unknown>[]
  expect(asked.map((body) => body.group_link_token)).toEqual([undefined, 'landing-token'])
})

test.each(LANDINGS)('$at: opened and not pressed, a waiting sign-in stays, and / draws its card', async (place) => {
  await landing(place)
  await settle()
  expect(JSON.parse(stored() ?? '{}')).toMatchObject({ requestId: FIRST })
  await reload()
  expect(heading()).toBeTruthy()
  expect(field()).toBeTruthy()
})

test.each(['not json', '{}', '[]', 'null', JSON.stringify({ requestId: 'x', sentAt: Date.now() }), JSON.stringify({ requestId: FIRST, sentAt: 'soon' }), JSON.stringify({ requestId: FIRST, sentAt: Date.now() + MINUTE })])(
  'a stored %s draws the form',
  async (value) => {
    localStorage.setItem(KEY, value)
    open()
    await settle()
    expect(screen.getByLabelText('Email address')).toBeTruthy()
    expect(stored()).toBeNull()
  },
)

// ------------------------------------------------------------- the code itself

test('the code is in no storage, no address and no markup but its field', async () => {
  const everywhereElse = () => {
    const copy = document.documentElement.cloneNode(true) as HTMLElement
    copy.querySelectorAll('input').forEach((input) => input.remove())
    return [
      copy.outerHTML,
      JSON.stringify({ ...localStorage }),
      JSON.stringify({ ...sessionStorage }),
      where(),
      window.location.href,
      JSON.stringify(window.history.state),
      ...log.map((entry) => entry.key),
    ].join('\n')
  }
  await answered(refused('wrong_code'))
  expect(field().value).toBe(CODE)
  expect(everywhereElse()).not.toContain(CODE)
  checks = [signedIn]
  hold = {}
  fireEvent.click(button('Sign in'))
  await waitFor(() => expect(where()).toBe('/groups'))
  await settle()
  expect(everywhereElse()).not.toContain(CODE)
  expect(document.documentElement.outerHTML).not.toContain(CODE)
})

// ------------------------------------------------------------- where a sign-in lands

const WAYS = {
  async link() {
    window.location.hash = '#token=session-link'
    open('/auth/callback')
  },
  async code() {
    await card()
    type(CODE)
    checks = [signedIn]
    fireEvent.click(button('Sign in'))
  },
  async passkey() {
    open()
    fireEvent.click(await screen.findByRole('button', { name: 'Use a passkey' }))
  },
}

const park = (path: string) =>
  localStorage.setItem(RETURN_PATH_KEY, JSON.stringify({ path, parkedAt: Date.now() }))

test.each(['link', 'code', 'passkey'] as const)('the %s lands on the page that was parked, and takes it', async (way) => {
  park('/groups/g-1?x=1')
  storeInvitationToken('tok-25')
  await WAYS[way]()
  await screen.findByRole('heading', { level: 1, name: 'The Lees' })
  await settle()
  expect(where()).toBe('/groups/g-1?x=1')
  expect(localStorage.getItem(RETURN_PATH_KEY)).toBeNull()
})

test.each(['link', 'code', 'passkey'] as const)('the %s lands on a parked invitation with no page parked', async (way) => {
  storeInvitationToken('tok-25')
  await WAYS[way]()
  await screen.findByRole('heading', { level: 1, name: 'This invitation has already been used' })
  await settle()
  expect(where()).toBe('/invitations/accept')
})

test.each(['link', 'code', 'passkey'] as const)('the %s lands on Groups with neither', async (way) => {
  await WAYS[way]()
  await screen.findByRole('heading', { level: 1, name: 'No groups yet' })
  await settle()
  expect(where()).toBe('/groups')
})

test('turned away from a page, then signed in by code in the same page load: back to that page', async () => {
  open('/groups/g-1?x=1')
  await ask()
  type(CODE)
  checks = [signedIn]
  fireEvent.click(button('Sign in'))
  await screen.findByRole('heading', { level: 1, name: 'The Lees' })
  await settle()
  expect(where()).toBe('/groups/g-1?x=1')
})

test('a visit to / already signed in takes nothing that is parked', async () => {
  setToken('session-old')
  park('/groups/g-1')
  open()
  await screen.findByRole('heading', { level: 1, name: 'No groups yet' })
  await settle()
  expect(where()).toBe('/groups')
  expect(localStorage.getItem(RETURN_PATH_KEY)).not.toBeNull()
})

test('focus dropped by hand after a reload stays where the page left it: no move without an answer', async () => {
  await card()
  await reload()
  dropFocusToBody()
  await settle()
  expect(document.activeElement).toBe(document.body)
})
