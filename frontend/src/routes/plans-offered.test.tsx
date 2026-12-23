// CK-111 — the plans hidden by a setting (THE DESIGN A, items 4 and 5;
// Steven's ruling of 2026-12-03). `GET /auth/me` says `plans_offered`, true
// exactly when the API runs BILLING_MODE=stripe, and the frontend reads it in
// ONE place, lib/billing.ts::plansOffered, true only for exactly `true` — a
// body without the field (an old API in the deploy window), `false`, or any
// other value hides the plans (fail closed, as roleFlags does). Four things
// appear only when plans are offered: You's Your plan row, Settings' Your
// plan section, the upload form's Get more space, and /plan itself, which by
// address renders the catch-all's screen and reads nothing. A surface that
// isn't shown asks nothing of GET /billing. No word changes anywhere.
//
// And the sign-in form (THE DESIGN B, item 10): the request's body carries
// `group_link_token` when a group's link is parked, and no such key without.
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, expect, test, vi } from 'vitest'
import App from '../App'
import { AuthContext, type AuthState, type Person } from '../auth/context'
import { GatheringMedia } from '../components/GatheringMedia'
import * as billingLib from '../lib/billing'
import { clearGroupLinkToken, storeGroupLinkToken } from '../lib/groupJoining'
import { withEmptyChat } from '../test-support/chat'
import { Settings } from './Settings'
import { SignIn } from './SignIn'
import { You } from './You'

vi.mock('virtual:pwa-register/react', () => ({
  useRegisterSW: () => ({
    needRefresh: [false, () => {}],
    offlineReady: [false, () => {}],
    updateServiceWorker: async () => {},
  }),
}))

const { plansOffered } = billingLib

const base = {
  id: 'person-1',
  display_name: 'Sam Marlowe',
  email: 'sam@example.com',
  timezone: 'America/Chicago',
  account_id: 'acct-1',
}

// The three bodies: plans offered, plans not offered, and a body from an API
// that does not know the field.
const OFFERED = { ...base, plans_offered: true } as Person
const NOT_OFFERED = { ...base, plans_offered: false } as Person
const UNKNOWN = { ...base } as Person

function authWith(person: Person | null): AuthState {
  return {
    status: person ? 'signedIn' : 'signedOut',
    person,
    signIn: () => {},
    signOut: async () => {},
    updatePerson: () => {},
  }
}

const BILLING = {
  plan: null,
  status: null,
  current_period_end: null,
  ends_at: null,
  allowance: 10_000,
  used: 3,
  scheduled_change: null,
  plans: [
    { plan: null, allowance: 10_000, monthly_price_cents: null },
    { plan: 'photos_100k', allowance: 100_000, monthly_price_cents: 499 },
    { plan: 'photos_300k', allowance: 300_000, monthly_price_cents: 999 },
  ],
  next: 'checkout',
}

function json(status: number, payload: unknown): Response {
  return new Response(JSON.stringify(payload), { status })
}

// Every request answered locally: /billing with a plan, the health check ok,
// the rest an empty list or a 404, so a page under test never throws.
function stubAll() {
  const mock = vi.fn((url: string, init?: RequestInit) => {
    const path = String(url)
    const method = init?.method ?? 'GET'
    if (method === 'GET' && path.endsWith('/billing')) return Promise.resolve(json(200, BILLING))
    if (path.endsWith('/health')) return Promise.resolve(json(200, { status: 'ok' }))
    if (path.endsWith('/groups')) return Promise.resolve(json(200, { groups: [] }))
    if (path.endsWith('/gatherings')) return Promise.resolve(json(200, { gatherings: [] }))
    if (path.endsWith('/chats/new')) return Promise.resolve(json(200, { groups: [], gatherings: [] }))
    if (path.endsWith('/me/passkeys')) return Promise.resolve(json(200, { passkeys: [] }))
    return Promise.resolve(json(404, { detail: 'Not Found' }))
  })
  vi.stubGlobal('fetch', mock)
  return mock
}

function billingReads(mock: ReturnType<typeof vi.fn>) {
  return mock.mock.calls.filter(([url]) => String(url).endsWith('/billing'))
}

// Nothing more is coming: a sleep may stand before "nothing happened" (the
// code root's first Gotcha, rule 3), never before something that must have.
const settle = () => new Promise((resolve) => setTimeout(resolve, 50))

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  clearGroupLinkToken()
})

// --- the one reader -----------------------------------------------------------------

test('plansOffered is true only for exactly true, failing closed on anything else', () => {
  expect(plansOffered).toBeTypeOf('function')
  expect(plansOffered(OFFERED)).toBe(true)
  for (const value of [false, undefined, null, 'true', 1, {}]) {
    // A value the type forbids, as an API this build does not know might send.
    expect(plansOffered({ ...base, plans_offered: value as boolean })).toBe(false)
  }
  expect(plansOffered(UNKNOWN)).toBe(false)
  expect(plansOffered(null)).toBe(false)
})

// --- You ------------------------------------------------------------------------------

function renderYou(person: Person) {
  return render(
    <MemoryRouter initialEntries={['/you']}>
      <AuthContext.Provider value={authWith(person)}>
        <You />
      </AuthContext.Provider>
    </MemoryRouter>,
  )
}

test("You's Your plan row is drawn, and GET /billing read, only when plans are offered", async () => {
  let mock = stubAll()
  renderYou(OFFERED)
  await screen.findByText('Your plan')
  expect(screen.getByRole('link', { name: /Your plan/ }).getAttribute('href')).toBe('/plan')
  await screen.findByText('10,000 photos · Free')
  expect(billingReads(mock)).toHaveLength(1)

  for (const person of [NOT_OFFERED, UNKNOWN]) {
    cleanup()
    vi.unstubAllGlobals()
    mock = stubAll()
    renderYou(person)
    await screen.findByRole('heading', { name: 'You' })
    await settle()
    expect(screen.queryByText('Your plan')).toBeNull()
    expect(screen.queryByRole('link', { name: /Your plan/ })).toBeNull()
    expect(billingReads(mock)).toHaveLength(0)
    // Everything else on You is as it was.
    expect(screen.getByRole('link', { name: /Settings/ })).toBeTruthy()
    expect(screen.getByRole('button', { name: /Sign out/ })).toBeTruthy()
  }
})

// --- Settings -------------------------------------------------------------------------

function renderSettings(person: Person) {
  return render(
    <MemoryRouter initialEntries={['/settings']}>
      <AuthContext.Provider value={authWith(person)}>
        <Settings />
      </AuthContext.Provider>
    </MemoryRouter>,
  )
}

test("Settings' Your plan section is drawn, and GET /billing read, only when plans are offered", async () => {
  let mock = stubAll()
  renderSettings(OFFERED)
  expect(await screen.findByRole('heading', { name: 'Your plan' })).toBeTruthy()
  await screen.findByRole('link', { name: 'See your plan' })
  await vi.waitFor(() => expect(billingReads(mock)).toHaveLength(1))

  for (const person of [NOT_OFFERED, UNKNOWN]) {
    cleanup()
    vi.unstubAllGlobals()
    mock = stubAll()
    renderSettings(person)
    await screen.findByRole('heading', { name: 'Settings' })
    await settle()
    expect(screen.queryByRole('heading', { name: 'Your plan' })).toBeNull()
    expect(screen.queryByRole('link', { name: 'See your plan' })).toBeNull()
    expect(billingReads(mock)).toHaveLength(0)
    expect(screen.getByRole('heading', { name: 'Sign-in email' })).toBeTruthy()
  }
})

// --- the upload form's Get more space -------------------------------------------------

function stubUpload() {
  const mock = vi.fn((url: string, init?: RequestInit) => {
    const path = String(url)
    const method = init?.method ?? 'GET'
    if (method === 'GET' && path.endsWith('/gatherings/g-1/media')) return Promise.resolve(json(200, { media: [] }))
    if (method === 'POST' && path.endsWith('/gatherings/g-1/media/intents'))
      return Promise.resolve(
        json(422, {
          detail: [
            {
              loc: ['body', 'items'],
              msg: "this space holds 10,000 photos and has no room left, and you're adding 1",
              type: 'keeper_space_full',
            },
          ],
        }),
      )
    return Promise.resolve(json(404, { detail: 'Not Found' }))
  })
  vi.stubGlobal('fetch', withEmptyChat(mock))
  return mock
}

async function refuseAnUpload(person: Person) {
  render(
    <MemoryRouter initialEntries={['/gatherings/g-1']}>
      <AuthContext.Provider value={authWith(person)}>
        <GatheringMedia
          gatheringId="g-1"
          isHost={true}
          requiresApproval={false}
          occurrences={[]}
          zone="America/Chicago"
          pollIntervalMs={20}
        />
      </AuthContext.Provider>
    </MemoryRouter>,
  )
  await screen.findByText('No photos yet.')
  const still = new File([new Uint8Array([1])], 'IMG_0569.HEIC', { type: '' })
  fireEvent.change(screen.getByLabelText(/add photos/i), { target: { files: [still] } })
  fireEvent.click(screen.getByRole('button', { name: 'Upload' }))
  return screen.findByText(/^This space holds 10,000 photos and has no room left, and you're adding 1/)
}

test("the keeper's room refusal offers Get more space only when plans are offered, its message unchanged", async () => {
  stubUpload()
  await refuseAnUpload(OFFERED)
  expect(screen.getByRole('link', { name: 'Get more space' }).getAttribute('href')).toBe('/plan')

  for (const person of [NOT_OFFERED, UNKNOWN]) {
    cleanup()
    vi.unstubAllGlobals()
    const mock = stubUpload()
    const message = await refuseAnUpload(person)
    expect(message.getAttribute('id')).toBe('error-items')
    expect(screen.getByText('Nothing was uploaded.')).toBeTruthy()
    expect(screen.queryByRole('link', { name: 'Get more space' })).toBeNull()
    expect(document.body.textContent).not.toContain('Get more space')
    expect(billingReads(mock)).toHaveLength(0)
  }
})

// --- /plan by address -----------------------------------------------------------------

function renderAppAt(address: string, person: Person) {
  const mock = stubAll()
  render(
    <MemoryRouter initialEntries={[address]}>
      <AuthContext.Provider value={authWith(person)}>
        <App />
      </AuthContext.Provider>
    </MemoryRouter>,
  )
  return mock
}

test("/plan opened by address renders the catch-all's screen and reads nothing when plans aren't offered", async () => {
  for (const person of [NOT_OFFERED, UNKNOWN]) {
    const mock = renderAppAt('/plan', person)
    expect(await screen.findByRole('heading', { name: "This page isn't available" })).toBeTruthy()
    await settle()
    expect(billingReads(mock)).toHaveLength(0)
    expect(screen.queryByRole('heading', { name: 'Your plan' })).toBeNull()
    cleanup()
    vi.unstubAllGlobals()
  }
})

test('/plan is the plan screen when plans are offered', async () => {
  const mock = renderAppAt('/plan', OFFERED)
  expect(await screen.findByRole('heading', { level: 1, name: 'Your plan' })).toBeTruthy()
  await vi.waitFor(() => expect(billingReads(mock).length).toBeGreaterThan(0))
  expect(screen.queryByRole('heading', { name: "This page isn't available" })).toBeNull()
})

// --- the sign-in body -----------------------------------------------------------------

function stubSignIn() {
  const bodies: Record<string, unknown>[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn((url: string, init?: RequestInit) => {
      if (String(url).endsWith('/health')) return Promise.resolve(json(200, { status: 'ok' }))
      if (String(url).endsWith('/auth/request-link')) bodies.push(JSON.parse(String(init?.body)))
      return Promise.resolve(
        json(202, { detail: 'If that address can receive email, a sign-in link is on its way.' }),
      )
    }),
  )
  return bodies
}

async function ask(address: string) {
  render(
    <MemoryRouter>
      <AuthContext.Provider value={authWith(null)}>
        <SignIn />
      </AuthContext.Provider>
    </MemoryRouter>,
  )
  fireEvent.change(screen.getByLabelText('Email address'), { target: { value: address } })
  fireEvent.click(screen.getByRole('checkbox'))
  fireEvent.click(screen.getByRole('button', { name: 'Email me a sign-in code' }))
  await screen.findByRole('heading', { name: 'Check your email' })
  await screen.findByText('API: ok')
}

const PARKED = '3f1c2b4a-0000-4000-8000-000000000001.AbCdEfGhIjKlMnOpQrStUvWxYz0123456789_-abcde'

test('the sign-in body carries the parked group link token', async () => {
  const bodies = stubSignIn()
  storeGroupLinkToken(PARKED)
  await ask('nan@kinmail.net')
  expect(bodies).toHaveLength(1)
  expect(bodies[0]).toEqual({
    email: 'nan@kinmail.net',
    tos_accepted: true,
    tos_version: 9, // the current bundle's version: 9 since CK-115, 8 since CK-114, 7 since CK-112, 6 until then
    group_link_token: PARKED,
  })
  // Nothing on screen names it.
  expect(document.body.textContent).not.toContain(PARKED)
  expect(document.body.innerHTML).not.toContain(PARKED)
})

test('with no token parked the body has no such key', async () => {
  const bodies = stubSignIn()
  await ask('nan@kinmail.net')
  expect(bodies).toHaveLength(1)
  expect(Object.keys(bodies[0]).sort()).toEqual(['email', 'tos_accepted', 'tos_version'])
})
