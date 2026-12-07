// CK-111's fix-up — a profile's answer keeps the rest of the person (Steven's
// word of 2026-12-06, "Fix it first"). `PATCH /me/profile` answers the
// profile alone — id, display_name, email, timezone, updated_at — and not what
// `/auth/me` carries beside it, `plans_offered` and `account_id`. Until the
// fix two places put that answer in the person's place whole: the provider's
// first-sign-in time zone capture, which runs on every new account's first
// load, and the profile save on Settings. Under BILLING_MODE=stripe either one
// dropped `plans_offered`, and You's Your plan row, Settings' Your plan
// section and /plan went with it until the next full load.
//
// Through the REAL route table with the REAL AuthProvider over the real
// session store (the CK-76.1 Gotcha): the person is the provider's own state,
// so a hand-built context could not see the defect.
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import App from '../App'
import { AuthProvider } from '../auth/AuthContext'
import { useAuth } from '../auth/useAuth'
import { clearToken, setToken } from '../lib/session'

vi.mock('virtual:pwa-register/react', () => ({
  useRegisterSW: () => ({
    needRefresh: [false, () => {}],
    offlineReady: [false, () => {}],
    updateServiceWorker: async () => {},
  }),
}))

// The zone the capture finds, fixed so the run does not depend on the runner.
vi.mock('../lib/timezone', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../lib/timezone')>()),
  detectTimeZone: () => 'America/Chicago',
}))

const me = {
  id: 'person-1',
  display_name: 'Sam Marlowe',
  email: 'sam@example.com',
  timezone: 'America/Chicago',
  account_id: 'acct-1',
  plans_offered: true,
}

// What PATCH /me/profile answers: backend/app/api/profile.py::_profile_body,
// key for key — no plans_offered, no account_id.
function profileBody(over: Record<string, unknown> = {}) {
  return {
    id: me.id,
    display_name: me.display_name,
    email: me.email,
    timezone: me.timezone,
    updated_at: '2026-12-06T12:00:00+00:00',
    ...over,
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

// Every request the route table makes, answered locally; `authMe` is what
// /auth/me answers and `patch` what PATCH /me/profile does.
function stubServer(authMe: Record<string, unknown>, patch: (body: Record<string, unknown>) => unknown) {
  const patches: Record<string, unknown>[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn((input: string | URL | Request, init?: RequestInit) => {
      const path = String(input).replace(/^https?:\/\/[^/]+/, '')
      const key = `${init?.method ?? 'GET'} ${path}`
      switch (key) {
        case 'GET /auth/me':
          return Promise.resolve(json(200, authMe))
        case 'PATCH /me/profile': {
          const body = JSON.parse(String(init?.body)) as Record<string, unknown>
          patches.push(body)
          return Promise.resolve(json(200, patch(body)))
        }
        case 'GET /billing':
          return Promise.resolve(json(200, BILLING))
        case 'GET /health':
          return Promise.resolve(json(200, { status: 'ok' }))
        case 'GET /groups':
          return Promise.resolve(json(200, { groups: [] }))
        case 'GET /gatherings':
          return Promise.resolve(json(200, { gatherings: [] }))
        case 'GET /chats/new':
          return Promise.resolve(json(200, { groups: [], gatherings: [] }))
        case 'GET /me/passkeys':
          return Promise.resolve(json(200, { passkeys: [] }))
        default:
          return Promise.resolve(json(404, { detail: 'Not Found' }))
      }
    }),
  )
  return patches
}

// The person the provider holds, read back from its own state.
function PersonProbe() {
  const { person } = useAuth()
  return (
    <span data-testid="person">
      {person === null ? 'none' : `${person.display_name}|${person.timezone}|${String(person.plans_offered)}|${person.account_id}`}
    </span>
  )
}

function renderAppAt(address: string) {
  return render(
    <MemoryRouter initialEntries={[address]}>
      <AuthProvider>
        <App />
        <PersonProbe />
      </AuthProvider>
    </MemoryRouter>,
  )
}

function held() {
  return screen.getByTestId('person').textContent
}

beforeEach(() => {
  localStorage.clear()
  setToken('session-1')
})

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  clearToken()
  localStorage.clear()
})

test("the first load's time zone capture keeps plans_offered: You's Your plan row and /plan stay once the capture lands", async () => {
  const patches = stubServer({ ...me, timezone: null }, (body) => profileBody({ timezone: body.timezone }))
  renderAppAt('/you')
  // The capture has landed: the zone it sent is the person's now.
  await waitFor(() => expect(held()).toMatch(/^Sam Marlowe\|America\/Chicago\|/))
  expect(patches).toEqual([{ timezone: 'America/Chicago' }])
  expect(screen.getByRole('link', { name: /Your plan/ }).getAttribute('href')).toBe('/plan')
  await screen.findByText('10,000 photos · Free')
  expect(held()).toBe('Sam Marlowe|America/Chicago|true|acct-1')
  cleanup()

  const again = stubServer({ ...me, timezone: null }, (body) => profileBody({ timezone: body.timezone }))
  renderAppAt('/plan')
  await waitFor(() => expect(held()).toMatch(/^Sam Marlowe\|America\/Chicago\|/))
  expect(again).toEqual([{ timezone: 'America/Chicago' }])
  expect(await screen.findByRole('heading', { level: 1, name: 'Your plan' })).toBeTruthy()
  expect(screen.queryByRole('heading', { name: "This page isn't available" })).toBeNull()
  expect(held()).toBe('Sam Marlowe|America/Chicago|true|acct-1')
})

test("a profile save on Settings keeps plans_offered: the Your plan section stays after Saved.", async () => {
  const patches = stubServer(me, (body) => profileBody({ display_name: body.display_name }))
  renderAppAt('/settings')
  expect(await screen.findByRole('heading', { name: 'Your plan' })).toBeTruthy()
  // A set zone: the provider captured nothing.
  expect(patches).toEqual([])

  fireEvent.change(screen.getByLabelText('Display name'), { target: { value: 'Sam M' } })
  fireEvent.click(screen.getByRole('button', { name: 'Save' }))
  await screen.findByText('Saved.')
  expect(patches).toEqual([{ display_name: 'Sam M', timezone: 'America/Chicago' }])
  // The answer's fields are the person's now, and the rest is kept.
  await waitFor(() => expect(held()).toMatch(/^Sam M\|/))
  expect(screen.getByRole('heading', { name: 'Your plan' })).toBeTruthy()
  expect(held()).toBe('Sam M|America/Chicago|true|acct-1')
})
