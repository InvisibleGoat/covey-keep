// CK-109 — deleting an account takes a link from its email. Settings' card
// asks for the link and deletes nothing; the link opens /account-deletion
// with its token in the FRAGMENT, which the page reads once and drops from
// the address; the page previews on opening and deletes ONLY on the press of
// Delete my account. A 204 goes to /account-deleted, with the one-shot signal
// (CK-76.1) only when this device is signed in as the account the link
// deletes, so a device signed in as someone else, or as nobody, stays as it
// was. Every test renders the app's real route table with the real
// AuthProvider over the real session store (the CK-76.1 Gotcha).
//
// THE WORDS: Steven's, 2026-12-04 (Q3), as literals here.
import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { useEffect } from 'react'
import { MemoryRouter, useLocation } from 'react-router-dom'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import App from '../App'
import { AuthProvider } from '../auth/AuthContext'
import { useAuth } from '../auth/useAuth'
import { getToken, setToken } from '../lib/session'
import { gate, settle, type Gate } from '../test-support/focus'
import appCss from '../App.css?raw'
import pageSource from './AccountDeletion.tsx?raw'

const EXPLAINER =
  'Your account and your name are removed. Your photos and everything else you added stay with the gatherings you gave them to. This cannot be undone.'
const WHERE = (email: string) =>
  `To make sure it's you, we'll email a link to ${email}. Your account is deleted only when you open it and confirm.`
// CK-110 (Q1): the card says how to download first, with a link to Your
// gatherings, after the explainer and before the line about the link.
const DOWNLOAD_FIRST = "To keep copies of any photos, download them first: open a gathering's Photos and choose Select. Go to your gatherings"
const SENT = (email: string) => `We sent a link to ${email}. Open it to delete your account. It works for an hour.`
const TOO_MANY = "You've asked for several links just now. Try again in a few minutes."
const NOT_SENT = 'Something went wrong. Nothing was sent — try again.'

const CHECKING = 'Checking your link…'
const CHECK_FAILED = "The link couldn't be checked just now."
const READY_HEADING = 'Delete your account?'
const FOR = (email: string) => `This deletes the account for ${email}.`
const READY_LINES = [
  "Your email address and your name are removed, and you're signed out everywhere.",
  'Your photos, messages and answers stay in their groups and gatherings, under "a former member".',
  // CK-110: the fourth line, before the last, with no link (the page is
  // frameless and may be open signed out).
  'To keep copies of any photos, download them before you delete.',
  'This cannot be undone.',
]
const PLAN_STUCK = 'Your plan couldn\'t be closed just now, so nothing was deleted. Try again in a moment.'
const NOT_DELETED = 'Something went wrong. Nothing was deleted — try again.'
const DEAD = {
  used: ['This account is already deleted', 'Signing up again starts a fresh account, not a way back into this one.'],
  expired: [
    'This link has run out',
    'Nothing was deleted. To delete your account, sign in and ask for a new link in Settings.',
  ],
  invalid: [
    "This link doesn't work",
    'Nothing was deleted. Open the link in your email again, or sign in and ask for a new one in Settings.',
  ],
} as const

const SESSION = 'session-token-sam'
const LINK_TOKEN = 'tok-delete-abc'

const SAM = { id: 'p-sam', display_name: 'Sam', email: 'sam@example.com', timezone: 'America/Chicago', account_id: 'a-sam', plans_offered: true }
const ROBIN = { id: 'p-robin', display_name: 'Robin', email: 'robin@example.com', timezone: 'America/Chicago', account_id: 'a-robin', plans_offered: true }

interface Call {
  method: string
  path: string
  body: string | null
  bearer: string | null
}

interface World {
  me: typeof SAM | null
  ask: number
  preview: { status: number; body: unknown }
  confirm: number | { status: number; code: string }
  hold: { preview?: Gate; confirm?: Gate; ask?: Gate }
  deleted: boolean
  calls: Call[]
}

let world: World

function json(status: number, payload: unknown): Response {
  return new Response(JSON.stringify(payload), { status })
}

function stubServer() {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string | URL | Request, init?: RequestInit) => {
      const path = String(input).replace(/^https?:\/\/[^/]+/, '')
      const method = init?.method ?? 'GET'
      const headers = new Headers(init?.headers)
      world.calls.push({
        method,
        path,
        body: typeof init?.body === 'string' ? init.body : null,
        bearer: headers.get('Authorization'),
      })
      if (path === '/auth/account-deletion/preview' && method === 'POST') {
        await world.hold.preview?.promise
        return json(world.preview.status, world.preview.body)
      }
      if (path === '/auth/account-deletion/confirm' && method === 'POST') {
        await world.hold.confirm?.promise
        if (typeof world.confirm === 'number') {
          if (world.confirm === 204) {
            world.deleted = true
            return new Response(null, { status: 204 })
          }
          return json(world.confirm, { detail: 'refused' })
        }
        return json(world.confirm.status, { detail: { code: world.confirm.code, message: 'refused' } })
      }
      if (path === '/me/account-deletion' && method === 'POST') {
        await world.hold.ask?.promise
        return world.ask === 202 ? json(202, { detail: 'sent' }) : json(world.ask, { detail: 'refused' })
      }
      // Once the account is deleted every bearer request is a 401.
      if (world.deleted && world.me?.email === SAM.email) return json(401, { detail: 'Not authenticated' })
      if (path === '/auth/me') return world.me ? json(200, world.me) : json(401, { detail: 'Not authenticated' })
      if (path === '/billing') return json(404, {})
      if (path === '/me/passkeys') return json(200, { passkeys: [] })
      if (path === '/groups') return json(200, { groups: [] })
      if (path === '/gatherings') return json(200, { gatherings: [] })
      return json(404, { detail: 'Not Found' })
    }),
  )
}

const visits: { pathname: string; state: unknown }[] = []

function LocationProbe() {
  const location = useLocation()
  useEffect(() => {
    visits.push({ pathname: location.pathname, state: location.state })
  }, [location])
  return <span data-testid="location">{location.pathname}</span>
}

function AuthProbe() {
  const { status } = useAuth()
  return <span data-testid="auth-status">{status}</span>
}

function renderAt(address: string) {
  render(
    <MemoryRouter initialEntries={[address]}>
      <AuthProvider>
        <App />
        <LocationProbe />
        <AuthProbe />
      </AuthProvider>
    </MemoryRouter>,
  )
}

const where = () => screen.getByTestId('location').textContent
const authStatus = () => screen.getByTestId('auth-status').textContent
const posts = (path: string) => world.calls.filter((c) => c.method === 'POST' && c.path === path)

// The link opened: the token in the fragment, as the email carries it.
async function openLink(signedInAs: typeof SAM | null, fragment = `#token=${LINK_TOKEN}`) {
  world.me = signedInAs
  if (signedInAs) setToken(SESSION)
  window.location.hash = fragment
  renderAt('/account-deletion')
}

async function ready(email = SAM.email) {
  await screen.findByRole('heading', { level: 1, name: READY_HEADING })
  expect(screen.getByText(FOR(email))).toBeTruthy()
}

beforeEach(() => {
  localStorage.clear()
  sessionStorage.clear()
  window.location.hash = ''
  visits.length = 0
  world = {
    me: SAM,
    ask: 202,
    preview: { status: 200, body: { status: 'ready', email: SAM.email } },
    confirm: 204,
    hold: {},
    deleted: false,
    calls: [],
  }
  stubServer()
})

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  localStorage.clear()
  window.location.hash = ''
})

// ---------------------------------------------------------------------------
// Settings' card asks for the link and deletes nothing
// ---------------------------------------------------------------------------

async function openSettings() {
  setToken(SESSION)
  renderAt('/settings')
  await screen.findByRole('heading', { level: 1, name: 'Settings' })
  await settle()
  return screen.getByRole('region', { name: 'Delete your account' })
}

test("the card's words, as literals: the heading, the explainer, where the link goes, Email me the link — and no typed word", async () => {
  const zone = await openSettings()
  expect(within(zone).getByRole('heading', { level: 2 }).textContent).toBe('Delete your account')
  const lines = Array.from(zone.querySelectorAll('p')).map((p) => p.textContent)
  // Moved at CK-110: the download line and its link stand between the two.
  expect(lines).toEqual([EXPLAINER, DOWNLOAD_FIRST, WHERE(SAM.email)])
  expect(within(zone).getByRole('button', { name: 'Email me the link' })).toBeTruthy()
  expect(zone.querySelector('input')).toBeNull()
  expect(within(zone).queryByRole('button', { name: 'Delete my account' })).toBeNull()
})

test("CK-110: the card's Go to your gatherings is a link to /gatherings, and following it asks for no link", async () => {
  const zone = await openSettings()
  const link = within(zone).getByRole('link', { name: 'Go to your gatherings' })
  expect(link.getAttribute('href')).toBe('/gatherings')
  fireEvent.click(link)
  await waitFor(() => expect(where()).toBe('/gatherings'))
  expect(posts('/me/account-deletion')).toHaveLength(0)
})

test('CK-110, the rider: the ready list keeps its place in the centred screen and each line starts beside its bullet — a rule naming no colour and adding no token', async () => {
  await openLink(SAM)
  await ready()
  const list = screen.getByRole('main').querySelector('ul') as HTMLElement
  expect(list.classList.contains('deletion-list')).toBe(true)
  const css = appCss.replace(/\/\*[\s\S]*?\*\//g, '')
  const blocks = [...css.matchAll(/([^{}]*\.deletion-list[^{}]*)\{([^}]*)\}/g)]
  expect(blocks.length).toBeGreaterThan(0)
  const body = blocks.map((match) => match[2]).join(';')
  expect(body).toMatch(/text-align:\s*left/)
  expect(body).not.toMatch(/#[0-9a-fA-F]{3,8}\b|\brgba?\(|\bhsla?\(|var\(|--[\w-]+\s*:/)
})

test('Email me the link asks once, with the session and no body, then shows the sent line and Send a new link — and deletes nothing', async () => {
  const zone = await openSettings()
  fireEvent.click(within(zone).getByRole('button', { name: 'Email me the link' }))
  await within(zone).findByText(SENT(SAM.email))
  expect(within(zone).getByRole('button', { name: 'Send a new link' })).toBeTruthy()
  expect(within(zone).queryByRole('button', { name: 'Email me the link' })).toBeNull()
  const asks = posts('/me/account-deletion')
  expect(asks).toHaveLength(1)
  expect(asks[0].bearer).toBe(`Bearer ${SESSION}`)
  expect(asks[0].body).toBeNull()
  // Nothing deletes from Settings: no confirm, no navigation, still signed in.
  expect(posts('/auth/account-deletion/confirm')).toEqual([])
  expect(world.calls.some((c) => c.path === '/me/delete')).toBe(false)
  expect(where()).toBe('/settings')
  expect(getToken()).toBe(SESSION)
  // Send a new link asks again.
  fireEvent.click(within(zone).getByRole('button', { name: 'Send a new link' }))
  await waitFor(() => expect(posts('/me/account-deletion')).toHaveLength(2))
})

test('a 429 and a failure each read their line beneath the button, an alert, nothing sent', async () => {
  const zone = await openSettings()
  world.ask = 429
  fireEvent.click(within(zone).getByRole('button', { name: 'Email me the link' }))
  expect((await within(zone).findByRole('alert')).textContent).toBe(TOO_MANY)
  world.ask = 500
  fireEvent.click(within(zone).getByRole('button', { name: 'Email me the link' }))
  await waitFor(() => expect(within(zone).getByRole('alert').textContent).toBe(NOT_SENT))
  expect(within(zone).queryByText(SENT(SAM.email))).toBeNull()
})

// ---------------------------------------------------------------------------
// The link's page: it reads the link and deletes only on the press
// ---------------------------------------------------------------------------

test('the page previews on opening, with the token from the fragment in the body, drops the fragment from the address, and posts nothing to delete until the press', async () => {
  world.hold.preview = gate()
  await openLink(SAM)
  expect(await screen.findByText(CHECKING)).toBeTruthy()
  await act(async () => world.hold.preview!.release())
  await ready()
  // The fragment is gone from the address, read once.
  expect(window.location.hash).toBe('')
  const previews = posts('/auth/account-deletion/preview')
  expect(previews).toHaveLength(1)
  expect(JSON.parse(previews[0].body!)).toEqual({ token: LINK_TOKEN })
  // Never in an address, a header or storage.
  expect(world.calls.every((c) => !c.path.includes(LINK_TOKEN))).toBe(true)
  expect(previews[0].bearer).toBeNull()
  expect(JSON.stringify({ ...localStorage })).not.toContain(LINK_TOKEN)
  expect(JSON.stringify({ ...sessionStorage })).not.toContain(LINK_TOKEN)
  expect(document.body.innerHTML).not.toContain(LINK_TOKEN)
  // Opening deletes nothing, however long the page stays.
  await settle(100)
  expect(posts('/auth/account-deletion/confirm')).toEqual([])
  expect(where()).toBe('/account-deletion')
})

test("the ready state's words, as literals, with the heading taking focus", async () => {
  await openLink(SAM)
  await ready()
  const main = screen.getByRole('main')
  // Moved at CK-110: four lines, the download line third, no link among them.
  expect(Array.from(main.querySelectorAll('li')).map((li) => li.textContent)).toEqual(READY_LINES)
  expect(main.querySelector('ul a')).toBeNull()
  expect(within(main).getByRole('button', { name: 'Delete my account' }).className).toContain('danger-button')
  expect(within(main).getByRole('link', { name: 'Keep my account' }).getAttribute('href')).toBe('/')
  await waitFor(() => expect(document.activeElement).toBe(screen.getByRole('heading', { level: 1 })))
})

test('Keep my account deletes nothing', async () => {
  await openLink(SAM)
  await ready()
  fireEvent.click(screen.getByRole('link', { name: 'Keep my account' }))
  await settle()
  expect(posts('/auth/account-deletion/confirm')).toEqual([])
  expect(getToken()).toBe(SESSION)
})

test('the press posts the token once, reads Deleting… disabled, and lands on /account-deleted signed out — this device signed in as that account', async () => {
  await openLink(SAM)
  await ready()
  await waitFor(() => expect(authStatus()).toBe('signedIn'))
  world.hold.confirm = gate()
  fireEvent.click(screen.getByRole('button', { name: 'Delete my account' }))
  const pressed = await screen.findByRole('button', { name: 'Deleting…' })
  expect((pressed as HTMLButtonElement).disabled).toBe(true)
  const confirms = posts('/auth/account-deletion/confirm')
  expect(confirms).toHaveLength(1)
  expect(JSON.parse(confirms[0].body!)).toEqual({ token: LINK_TOKEN })
  expect(confirms[0].bearer).toBeNull()
  await act(async () => world.hold.confirm!.release())
  await waitFor(() => expect(where()).toBe('/account-deleted'))
  expect(screen.getByRole('heading', { level: 1 }).textContent).toBe('Your account is deleted')
  // The signal went with the navigation, and the screen ended the session.
  expect(visits.find((v) => v.pathname === '/account-deleted')?.state).toEqual({ accountDeleted: true })
  await waitFor(() => expect(authStatus()).toBe('signedOut'))
  expect(getToken()).toBeNull()
  await settle(50)
  expect(where()).toBe('/account-deleted')
})

test('a device signed in as someone else stays signed in: no signal', async () => {
  await openLink(ROBIN)
  await ready()
  await waitFor(() => expect(authStatus()).toBe('signedIn'))
  fireEvent.click(screen.getByRole('button', { name: 'Delete my account' }))
  await waitFor(() => expect(where()).toBe('/account-deleted'))
  const landing = visits.filter((v) => v.pathname === '/account-deleted')
  expect(landing.every((v) => v.state === null)).toBe(true)
  await settle(50)
  expect(authStatus()).toBe('signedIn')
  expect(getToken()).toBe(SESSION)
})

test('a device signed in as nobody stays signed out and lands on /account-deleted', async () => {
  await openLink(null)
  await ready()
  fireEvent.click(screen.getByRole('button', { name: 'Delete my account' }))
  await waitFor(() => expect(where()).toBe('/account-deleted'))
  expect(visits.filter((v) => v.pathname === '/account-deleted').every((v) => v.state === null)).toBe(true)
  expect(authStatus()).toBe('signedOut')
})

test.each(['used', 'expired', 'invalid'] as const)(
  'a 409 %s redraws the page in that state, with Back to sign in',
  async (code) => {
    await openLink(SAM)
    await ready()
    world.confirm = { status: 409, code }
    fireEvent.click(screen.getByRole('button', { name: 'Delete my account' }))
    await screen.findByRole('heading', { level: 1, name: DEAD[code][0] })
    expect(screen.getByText(DEAD[code][1])).toBeTruthy()
    expect(screen.getByRole('link', { name: 'Back to sign in' }).getAttribute('href')).toBe('/')
    expect(screen.queryByRole('button', { name: 'Delete my account' })).toBeNull()
    expect(where()).toBe('/account-deletion')
    expect(getToken()).toBe(SESSION)
  },
)

test('a 503 and a failure each read their line beneath the button, an alert, focus back on the button, nothing deleted', async () => {
  await openLink(SAM)
  await ready()
  world.confirm = { status: 503, code: 'billing_unavailable' }
  const button = screen.getByRole('button', { name: 'Delete my account' })
  button.focus()
  fireEvent.click(button)
  expect((await screen.findByRole('alert')).textContent).toBe(PLAN_STUCK)
  await waitFor(() => expect(document.activeElement).toBe(screen.getByRole('button', { name: 'Delete my account' })))
  world.confirm = 500
  fireEvent.click(screen.getByRole('button', { name: 'Delete my account' }))
  await waitFor(() => expect(screen.getByRole('alert').textContent).toBe(NOT_DELETED))
  expect(where()).toBe('/account-deletion')
  expect(getToken()).toBe(SESSION)
})

test.each(['used', 'expired', 'invalid'] as const)(
  'a preview answering %s shows its heading and line and no Delete my account',
  async (status) => {
    world.preview = { status: 200, body: { status } }
    await openLink(SAM)
    await screen.findByRole('heading', { level: 1, name: DEAD[status][0] })
    expect(screen.getByText(DEAD[status][1])).toBeTruthy()
    expect(screen.getByRole('link', { name: 'Back to sign in' }).getAttribute('href')).toBe('/')
    expect(screen.queryByRole('button', { name: 'Delete my account' })).toBeNull()
  },
)

test('an address with no token, or a reload after the fragment went, reads the invalid state and asks nothing', async () => {
  await openLink(SAM, '')
  await screen.findByRole('heading', { level: 1, name: DEAD.invalid[0] })
  expect(posts('/auth/account-deletion/preview')).toEqual([])
  cleanup()
  // The query is not the fragment: a token there is never read.
  window.location.hash = ''
  renderAt(`/account-deletion?token=${LINK_TOKEN}`)
  await screen.findByRole('heading', { level: 1, name: DEAD.invalid[0] })
  expect(posts('/auth/account-deletion/preview')).toEqual([])
})

test('a failed preview reads its line, an alert, and Try again previews once per press', async () => {
  world.preview = { status: 500, body: {} }
  await openLink(SAM)
  expect((await screen.findByRole('alert')).textContent).toBe(CHECK_FAILED)
  expect(posts('/auth/account-deletion/preview')).toHaveLength(1)
  world.preview = { status: 200, body: { status: 'ready', email: SAM.email } }
  fireEvent.click(screen.getByRole('button', { name: 'Try again' }))
  await ready()
  expect(posts('/auth/account-deletion/preview')).toHaveLength(2)
  expect(posts('/auth/account-deletion/preview').every((c) => JSON.parse(c.body!).token === LINK_TOKEN)).toBe(true)
})

test('the page never navigates, stores or logs on its own: its source names no storage and no console', () => {
  const code = pageSource.replace(/\/\*[\s\S]*?\*\//g, '').replace(/^\s*\/\/.*$/gm, '')
  expect(code).not.toMatch(/localStorage|sessionStorage|console\./)
  expect(code).not.toMatch(/location\.search|useSearchParams/)
  expect(code.toLowerCase()).not.toContain('covey')
})
