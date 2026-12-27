// CK-112 — asking again (THE DESIGN C; THE WORDS, Q3, approved by Steven
// 2026-12-09). The server refuses every signed-in route but seven to an account
// whose newest acceptance is older than TOS_VERSION, and `/auth/me` says
// `terms_current: false`; the terms screen then shows in place of the page,
// offering to accept, or — as the terms' §4 says — to download the photos the
// person can see, delete the account, or sign out.
//
// Through the REAL route table with the REAL AuthProvider over the real
// session store (the CK-76.1 Gotcha): the screen reads the provider's own
// person, and acceptance changes it.
//
// The values under test:
// - the screen in place of the page for EXACTLY false — the address kept, no
//   frame, nothing read but `/auth/me` and the screen's own requests (the
//   first-load time zone capture included: it waits for the terms); absent for
//   true and for a body without the field (an old API: the server is the gate);
// - Accept and continue disabled until the box is ticked, posting
//   `{"version": 7}` once, Accepting… while it waits, and then the page the
//   address names; a failure's line an alert and focus back on the button;
// - Download your photos: `GET /gatherings` once, a button for each
//   gathering, full and photos-only alike, and a run over each one's
//   published, ready photos alone, through the grid's run;
// - Delete your account: Settings' card's words and its ask, with no
//   download-first line;
// - Sign out;
// - focus on the <h1> when the screen appears;
// - each landing waiting for the screen, its token kept, and going on as
//   today once the terms are accepted.
import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter, useLocation } from 'react-router-dom'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import App from '../App'
import { AuthProvider } from '../auth/AuthContext'
import { PRODUCT_NAME } from '../brand'
import { clearToken, setToken } from '../lib/session'
import { gate, settle, type Gate } from '../test-support/focus'
import appCss from '../App.css?raw'

vi.mock('virtual:pwa-register/react', () => ({
  useRegisterSW: () => ({
    needRefresh: [false, () => {}],
    offlineReady: [false, () => {}],
    updateServiceWorker: async () => {},
  }),
}))

vi.mock('../lib/timezone', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../lib/timezone')>()),
  detectTimeZone: () => 'America/Chicago',
}))

const HEADING = `${PRODUCT_NAME} has new terms`
const LEDE = `Please read the Terms of Service and the Privacy Policy. To keep using ${PRODUCT_NAME}, accept them below.`
const LABEL = "I'm 18 or older, I agree to the Terms of Service, and I've read the Privacy Policy."
const FAILED = 'Something went wrong. Nothing changed — try again.'
const UNREACHABLE = "Couldn't reach the server. Check your connection and try again."
const NOT_READY = 'Until you accept them, you can download the photos you can see, or delete your account.'
// Settings' delete card, word for word (lib/accountDeletion.ts, CK-109).
const CARD_EXPLAINER =
  'Your account and your name are removed. Your photos and everything else you added stay with the gatherings you gave them to. This cannot be undone.'
const WHERE_IT_GOES = "To make sure it's you, we'll email a link to sam@example.com. Your account is deleted only when you open it and confirm."
const SENT = 'We sent a link to sam@example.com. Open it to delete your account. It works for an hour.'
const DOWNLOAD_FIRST = "To keep copies of any photos, download them first: open a gathering's Photos and choose Select."

type Row = Record<string, unknown> & { id: string }

function photo(id: string, gathering: string, over: Record<string, unknown> = {}): Row {
  return {
    id,
    gathering_id: gathering,
    occurrence_id: null,
    status: 'ready',
    publication_state: 'live',
    upload_content_type: 'image/jpeg',
    upload_size_bytes: 1000,
    uploaded_at: '2026-07-04T13:00:00+00:00',
    created_at: '2026-07-04T13:00:00+00:00',
    uploader_display_name: 'Nate Okafor',
    is_own: false,
    removed_at: null,
    filename: `${id}.jpg`,
    caption: null,
    tags: [],
    published_at: '2026-07-04T13:00:00+00:00',
    failure_reason: null,
    ...over,
  }
}

function listItem(id: string, title: string, view: 'full' | 'memory') {
  return {
    id,
    title,
    gathering_type: 'family_reunion',
    caller_view: view,
    caller_role: null,
    group: null,
    cover: null,
    next_occurrence: null,
    occurrence_count: view === 'full' ? 0 : null,
  }
}

interface World {
  me: Record<string, unknown>
  gatherings: ReturnType<typeof listItem>[]
  media: Record<string, Row[]>
  accept: () => Response | Promise<Response>
  acceptHold: Gate | null
  log: string[]
  accepted: unknown[]
  downloads: { gathering: string; ids: string[] }[]
}

let world: World
const saves: string[] = []

function json(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), { status })
}

function stubServer() {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string | URL | Request, init?: RequestInit) => {
      const raw = String(input)
      if (raw.startsWith('https://r2.invalid/')) return new Response(new Uint8Array(1000), { status: 200 })
      const path = raw.replace(/^https?:\/\/[^/]+/, '')
      const method = init?.method ?? 'GET'
      const key = `${method} ${path}`
      world.log.push(key)
      if (key === 'GET /auth/me') return json(200, world.me)
      if (key === 'GET /health') return json(200, { status: 'ok' })
      if (key === 'POST /me/terms-acceptance') {
        world.accepted.push(JSON.parse(String(init?.body)))
        if (world.acceptHold) await world.acceptHold.promise
        return world.accept()
      }
      if (key === 'GET /gatherings') return json(200, { gatherings: world.gatherings })
      const list = path.match(/^\/gatherings\/([\w-]+)\/media$/)
      if (method === 'GET' && list) return json(200, { media: world.media[list[1]] ?? [] })
      const minted = path.match(/^\/gatherings\/([\w-]+)\/media\/downloads$/)
      if (method === 'POST' && minted) {
        const ids = (JSON.parse(String(init?.body)) as { media_ids: string[] }).media_ids
        world.downloads.push({ gathering: minted[1], ids })
        return json(200, {
          items: ids.map((id) => ({
            media_id: id,
            url: `https://r2.invalid/media/${id}/archival?X-Amz-Signature=dl`,
            content_type: 'image/jpeg',
            size_bytes: 1000,
            expires_in: 900,
          })),
        })
      }
      if (key === 'POST /me/account-deletion') return new Response(null, { status: 202 })
      if (key === 'POST /auth/logout') return new Response(null, { status: 204 })
      if (key === 'GET /groups') return json(200, { groups: [] })
      if (key === 'GET /chats/new') return json(200, { groups: [], gatherings: [] })
      // The profile's own fields, as backend/app/api/profile.py::_profile_body
      // answers — never /auth/me's others.
      if (key === 'PATCH /me/profile')
        return json(200, {
          id: world.me.id,
          display_name: world.me.display_name,
          email: world.me.email,
          timezone: 'America/Chicago',
          updated_at: '2026-12-09T12:00:00+00:00',
        })
      if (key === 'POST /invitations/accept')
        return json(200, { status: 'accepted', gathering_id: 'g-1', gathering_title: 'Sunday Supper' })
      if (key === 'POST /group-invitations/accept') return json(200, { status: 'accepted', group_id: 'grp-1' })
      if (key === 'POST /group-links/preview') return json(200, { status: 'valid', group_name: 'The Lees' })
      if (key === 'POST /invitations/preview') return json(200, { status: 'valid', gathering_title: 'Sunday Supper' })
      if (key === 'POST /group-invitations/preview') return json(200, { status: 'valid', group_name: 'The Lees' })
      return json(404, { detail: 'Not Found' })
    }),
  )
}

function LocationProbe() {
  const location = useLocation()
  return <span data-testid="where">{location.pathname + location.search}</span>
}

function where() {
  return screen.getByTestId('where').textContent
}

function renderAppAt(address: string) {
  return render(
    <MemoryRouter initialEntries={[address]}>
      <AuthProvider>
        <App />
        <LocationProbe />
      </AuthProvider>
    </MemoryRouter>,
  )
}

function me(over: Record<string, unknown> = {}) {
  return {
    id: 'person-1',
    display_name: 'Sam Marlowe',
    email: 'sam@example.com',
    timezone: null,
    account_id: 'acct-1',
    plans_offered: false,
    terms_current: false,
    ...over,
  }
}

async function theScreen() {
  return screen.findByRole('heading', { level: 1, name: HEADING })
}

beforeEach(() => {
  localStorage.clear()
  setToken('session-1')
  world = {
    me: me(),
    gatherings: [],
    media: {},
    accept: () => new Response(null, { status: 204 }),
    acceptHold: null,
    log: [],
    accepted: [],
    downloads: [],
  }
  saves.length = 0
  stubServer()
  Object.assign(URL, { createObjectURL: () => 'blob:stub', revokeObjectURL: () => {} })
  vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (this: HTMLAnchorElement) {
    saves.push(this.download)
  })
})

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
  clearToken()
  localStorage.clear()
})

// --- the screen in place of the page ----------------------------------------------------

test('terms_current exactly false: the screen in place of the page, the address kept, no frame, nothing read but /auth/me', async () => {
  renderAppAt('/groups')
  const heading = await theScreen()
  expect(where()).toBe('/groups')
  expect(screen.getByText(LEDE)).toBeTruthy()
  expect(screen.queryByRole('heading', { name: 'No groups yet' })).toBeNull()
  expect(screen.queryByRole('navigation')).toBeNull()
  expect(document.querySelectorAll('main')).toHaveLength(1)
  // Focus on the <h1> as the screen appears (the Focus after an answer convention).
  await waitFor(() => expect(document.activeElement).toBe(heading))
  await settle()
  // No menu, no chats, no page read, and no time zone capture while the terms wait.
  expect(world.log).toEqual(['GET /auth/me'])
})

test.each([
  ['true', { terms_current: true }],
  ['a body without the field (an old API)', { terms_current: undefined }],
])('terms_current %s: no screen, the page itself', async (_, over) => {
  world.me = me({ timezone: 'America/Chicago', ...over })
  renderAppAt('/groups')
  expect(await screen.findByRole('heading', { level: 1, name: 'No groups yet' })).toBeTruthy()
  expect(screen.queryByText(HEADING)).toBeNull()
  expect(world.log).toContain('GET /groups')
})

test("the screen's words: the heading, the lede, the label with its two links, Accept and continue, and the way out", async () => {
  renderAppAt('/groups')
  await theScreen()
  const box = screen.getByRole('checkbox', { name: LABEL }) as HTMLInputElement
  const label = box.closest('label') as HTMLLabelElement
  expect(label.textContent).toBe(LABEL)
  expect([...label.querySelectorAll('a')].map((link) => [link.textContent, link.getAttribute('href')])).toEqual([
    ['Terms of Service', '/tos'],
    ['Privacy Policy', '/privacy'],
  ])
  expect(box.checked).toBe(false)
  expect((screen.getByRole('button', { name: 'Accept and continue' }) as HTMLButtonElement).disabled).toBe(true)
  expect(screen.getByRole('heading', { level: 2, name: 'Not ready to accept?' })).toBeTruthy()
  expect(screen.getByText(NOT_READY)).toBeTruthy()
  for (const name of ['Download your photos', 'Delete your account', 'Sign out']) {
    expect(screen.getByRole('button', { name })).toBeTruthy()
  }
})

// --- accepting ---------------------------------------------------------------------------

test('Accept and continue posts {"version": 11} once, says Accepting… while it waits, then the page the address names renders', async () => {
  renderAppAt('/groups')
  await theScreen()
  world.acceptHold = gate()
  fireEvent.click(screen.getByRole('checkbox', { name: LABEL }))
  const accept = screen.getByRole('button', { name: 'Accept and continue' }) as HTMLButtonElement
  expect(accept.disabled).toBe(false)
  fireEvent.click(accept)
  const waiting = await screen.findByRole('button', { name: 'Accepting…' })
  expect((waiting as HTMLButtonElement).disabled).toBe(true)
  fireEvent.click(waiting)
  await act(async () => world.acceptHold?.release())
  expect(await screen.findByRole('heading', { level: 1, name: 'No groups yet' })).toBeTruthy()
  // The current version, 11 since CK-119 (10 at CK-116, 9 at CK-115, 8 at CK-114, 7 at CK-112): the screen accepts TOS_VERSION.
  expect(world.accepted).toEqual([{ version: 11 }])
  expect(where()).toBe('/groups')
  expect(screen.queryByText(HEADING)).toBeNull()
  // The first-load time zone capture, held while the terms waited, runs now.
  await waitFor(() => expect(world.log).toContain('PATCH /me/profile'))
})

test.each([
  ['a refusal', () => json(422, { detail: [] }), FAILED],
  ['a server error', () => json(500, {}), FAILED],
  ['no answer', () => Promise.reject(new TypeError('offline')), UNREACHABLE],
])('a failed Accept and continue (%s): its line an alert, focus back on the button, the screen kept', async (_, answer, line) => {
  world.accept = answer as () => Response
  renderAppAt('/groups')
  await theScreen()
  fireEvent.click(screen.getByRole('checkbox', { name: LABEL }))
  const accept = screen.getByRole('button', { name: 'Accept and continue' })
  accept.focus()
  fireEvent.click(accept)
  const alert = await screen.findByRole('alert')
  expect(alert.textContent).toBe(line)
  await waitFor(() => expect(document.activeElement).toBe(screen.getByRole('button', { name: 'Accept and continue' })))
  expect(screen.getByRole('heading', { level: 1, name: HEADING })).toBeTruthy()
})

// --- not ready to accept ------------------------------------------------------------------

test('Download your photos: GET /gatherings once, a button for each gathering, full and photos-only alike', async () => {
  world.gatherings = [listItem('g-1', 'Sunday Supper', 'full'), listItem('g-2', 'Beach Day', 'memory')]
  renderAppAt('/groups')
  await theScreen()
  fireEvent.click(screen.getByRole('button', { name: 'Download your photos' }))
  expect(await screen.findByRole('button', { name: 'Download photos from Sunday Supper' })).toBeTruthy()
  expect(screen.getByRole('button', { name: 'Download photos from Beach Day' })).toBeTruthy()
  expect(world.log.filter((key) => key === 'GET /gatherings')).toHaveLength(1)
})

test("a gathering's run downloads its published, ready photos alone, through the grid's run", async () => {
  world.gatherings = [listItem('g-1', 'Sunday Supper', 'full')]
  world.media['g-1'] = [
    photo('m-1', 'g-1'),
    photo('m-2', 'g-1', { publication_state: 'pending' }),
    photo('m-3', 'g-1', { publication_state: 'removed', removed_at: '2026-07-05T13:00:00+00:00' }),
    photo('m-4', 'g-1', { status: 'processing', publication_state: 'pending' }),
    photo('m-5', 'g-1'),
  ]
  renderAppAt('/groups')
  await theScreen()
  fireEvent.click(screen.getByRole('button', { name: 'Download your photos' }))
  fireEvent.click(await screen.findByRole('button', { name: 'Download photos from Sunday Supper' }))
  expect(await screen.findByText('2 photos downloaded.')).toBeTruthy()
  expect(world.downloads).toEqual([{ gathering: 'g-1', ids: ['m-1', 'm-5'] }])
  expect(saves).toEqual(['m-1.jpg', 'm-5.jpg'])
  expect(world.log).toContain('GET /gatherings/g-1/media')
})

test("a gathering with no published photo says so; with no gathering at all, the screen says there are none", async () => {
  world.gatherings = [listItem('g-1', 'Sunday Supper', 'full')]
  world.media['g-1'] = [photo('m-2', 'g-1', { publication_state: 'pending' })]
  renderAppAt('/groups')
  await theScreen()
  fireEvent.click(screen.getByRole('button', { name: 'Download your photos' }))
  fireEvent.click(await screen.findByRole('button', { name: 'Download photos from Sunday Supper' }))
  expect(await screen.findByText('Sunday Supper has no photos to download.')).toBeTruthy()
  expect(world.downloads).toEqual([])
  cleanup()

  world.gatherings = []
  renderAppAt('/groups')
  await theScreen()
  fireEvent.click(screen.getByRole('button', { name: 'Download your photos' }))
  expect(await screen.findByText('There are no photos for you to download.')).toBeTruthy()
})

test("Delete your account: Settings' card's words and its ask, with no download-first line", async () => {
  renderAppAt('/groups')
  await theScreen()
  fireEvent.click(screen.getByRole('button', { name: 'Delete your account' }))
  expect(await screen.findByText(CARD_EXPLAINER)).toBeTruthy()
  expect(screen.getByText(WHERE_IT_GOES)).toBeTruthy()
  expect(screen.queryByText(DOWNLOAD_FIRST)).toBeNull()
  expect(screen.queryByRole('link', { name: 'Go to your gatherings' })).toBeNull()
  fireEvent.click(screen.getByRole('button', { name: 'Email me the link' }))
  expect(await screen.findByText(SENT)).toBeTruthy()
  expect(world.log.filter((key) => key === 'POST /me/account-deletion')).toHaveLength(1)
  expect(screen.getByRole('button', { name: 'Send a new link' })).toBeTruthy()
})

test('Sign out ends the session: the logout posted, and the sign-in screen', async () => {
  renderAppAt('/groups')
  await theScreen()
  fireEvent.click(screen.getByRole('button', { name: 'Sign out' }))
  await waitFor(() => expect(where()).toBe('/'))
  expect(world.log).toContain('POST /auth/logout')
  expect(screen.queryByText(HEADING)).toBeNull()
})

// --- the landings -------------------------------------------------------------------------

async function acceptHere() {
  fireEvent.click(screen.getByRole('checkbox', { name: LABEL }))
  fireEvent.click(screen.getByRole('button', { name: 'Accept and continue' }))
}

test('a gathering invitation opened signed in waits for the screen, its token kept, then accepts as today', async () => {
  window.history.replaceState(null, '', '/invitations/accept#token=inv-abc')
  renderAppAt('/invitations/accept')
  await theScreen()
  await settle()
  expect(world.log.some((key) => key.startsWith('POST /invitations/'))).toBe(false)
  expect(localStorage.getItem('covey-keep:invitation-token')).toBe('inv-abc')
  await acceptHere()
  await waitFor(() => expect(where()).toBe('/gatherings/g-1'))
  expect(world.log).toContain('POST /invitations/accept')
})

test('an emailed group invitation opened signed in waits for the screen, its token kept, then accepts as today', async () => {
  window.history.replaceState(null, '', '/groups/invitations/accept#token=ginv-abc')
  renderAppAt('/groups/invitations/accept')
  await theScreen()
  await settle()
  expect(world.log.some((key) => key.startsWith('POST /group-invitations/'))).toBe(false)
  expect(localStorage.getItem('covey-keep:group-invitation-token')).toBe('ginv-abc')
  await acceptHere()
  await waitFor(() => expect(where()).toBe('/groups/grp-1'))
  expect(world.log).toContain('POST /group-invitations/accept')
})

test("a group's link opened signed in waits for the screen, its token kept, then asks to join as today", async () => {
  window.history.replaceState(null, '', '/groups/join#token=link-abc')
  renderAppAt('/groups/join')
  await theScreen()
  await settle()
  expect(world.log.some((key) => key.startsWith('POST /group-links/'))).toBe(false)
  expect(localStorage.getItem('covey-keep:group-link-token')).toBe('link-abc')
  await acceptHere()
  const main = await screen.findByRole('heading', { level: 1, name: 'Join The Lees?' })
  expect(within(main.closest('main') as HTMLElement).getByRole('button', { name: 'Ask to join' })).toBeTruthy()
  // Asking to join is still a press, never an opening.
  expect(world.log).not.toContain('POST /group-links/join')
})

// --- the screen's spacing (CK-112's fix-up) -----------------------------------------------

// Every rule in App.css whose selector list names `needle`, as [selector, body].
function rulesNaming(needle: string): [string, string][] {
  const css = appCss.replace(/\/\*[\s\S]*?\*\//g, '')
  const found: [string, string][] = []
  for (const match of css.matchAll(/([^{}]+)\{([^{}]*)\}/g)) {
    const selector = match[1].trim().replace(/\s+/g, ' ')
    if (selector.includes(needle)) found.push([selector, match[2].replace(/\s+/g, ' ').trim()])
  }
  return found
}

test("the downloads' status line, empty, takes no place in the grid and stays in the tree; no negative margin stands in", async () => {
  // As written: out of the grid's flow, so it opens no row and no gap; the area
  // holds it, so it stays inside the card.
  expect(rulesNaming(".terms-downloads > [role='status']:empty")).toEqual([
    [".terms-downloads > [role='status']:empty", 'position: absolute;'],
  ])
  expect(rulesNaming('.terms-downloads').find(([selector]) => selector === '.terms-downloads')).toEqual([
    '.terms-downloads',
    'position: relative;',
  ])
  // Never taken out of the tree, so what it later says is announced; and the
  // old negative margin is gone, since it never gave the track back.
  for (const [, body] of rulesNaming('.terms-downloads')) {
    expect(body).not.toMatch(/display:\s*none|visibility:\s*hidden|margin-top:\s*-/)
  }
  // On the screen it is there from the first render, empty, a status.
  renderAppAt('/groups')
  await theScreen()
  const area = screen.getByRole('button', { name: 'Download your photos' }).closest('.terms-downloads') as HTMLElement
  const lines = within(area).getAllByRole('status')
  expect(lines).toHaveLength(1)
  expect(lines[0].textContent).toBe('')
})

test("the delete card opened on the screen is spaced as Settings' card spaces its lines, in the area's gap and not 1.5rem beyond it", async () => {
  // Settings' card is an .auth-card: a column with a 0.75rem gap.
  expect(rulesNaming('.auth-card').find(([selector]) => selector === '.auth-card')?.[1]).toContain('gap: 0.75rem;')
  expect(rulesNaming('.terms-delete > .danger-zone')).toEqual([
    ['.terms-delete > .danger-zone', 'display: grid; gap: 0.75rem; margin-top: 0;'],
  ])
  // The shared rule is unchanged, so Settings' card does not move.
  expect(rulesNaming('.danger-zone').find(([selector]) => selector === '.danger-zone')?.[1]).toBe(
    'margin-top: 1.5rem; border-color: var(--ck-error);',
  )
  renderAppAt('/groups')
  await theScreen()
  fireEvent.click(screen.getByRole('button', { name: 'Delete your account' }))
  const explainer = await screen.findByText(CARD_EXPLAINER)
  expect(explainer.parentElement?.matches('.terms-delete > .danger-zone')).toBe(true)
})
