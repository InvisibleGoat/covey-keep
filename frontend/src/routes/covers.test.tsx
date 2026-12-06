// CK-84 — covers on the surface, through the pages. The value under test:
// every card of the two lists carries its cover — the featured card at the
// web layer and a grid card at the thumbnail layer since CK-85 — and every
// card of a group page's strip of gatherings draws its cover at the
// thumbnail layer (a row with a thumbnail until CK-86),
// and both pages open on a cover card at the web layer with the page's <h1>
// inside it — the photos-only view too; Change cover is offered exactly to
// the people who may set a cover (a gathering's host and co-host, a group's
// admin and co-admin) and to nobody else, over an inline panel whose
// `aria-expanded` follows it, with Remove cover only while a cover is set;
// the upload runs intent → PUT → confirm under *Uploading your picture…*,
// then reads the cover image every POLL_INTERVAL_MS under *Getting it
// ready…*, keeps the old cover on the card until `ready`, then re-reads the
// subject and tells the menu — and every way it can end says its approved
// line; the polling stops on unmount while the confirm still goes out;
// Remove cover takes a second step whose sentence follows the source and
// the page, Keep it does nothing, and a 204 re-reads the subject and tells
// the menu; and in the opened photo Use as cover is the organisers' one
// click on a published photograph that is not already the cover, Use as the
// group's cover is the group's admin's and co-admins' — the group read once,
// only on a group's gathering — behind a step naming both, and neither is
// offered on a photograph that is not published. Refusals read the house
// line and re-read nothing.
import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { AuthContext, type AuthState, type Person } from '../auth/context'
import { PageCover } from '../components/PageCover'
import { clearCoverPictures, onCoverChange, type CoverBody } from '../lib/covers'
import { PICKER_ACCEPT, POLL_INTERVAL_MS } from '../lib/media'
import { withEmptyChat } from '../test-support/chat'
import { GatheringDetail } from './GatheringDetail'
import { Gatherings } from './Gatherings'
import { GroupDetail } from './GroupDetail'
import { GroupPeople } from './GroupPeople'
import { Groups } from './Groups'

// CK-95 (the components doc's Focus after an answer): a step is named by its
// sentence — a group labelled by the sentence it says, which takes focus as it
// opens — where until then an aria-label named it after the act. So the pins
// below that found Remove cover's step and the group cover's step by the act
// find them by their sentence; what each pin asserts is unchanged.
const REMOVE_UPLOADED_STEP = 'The picture will be deleted. The empty cover shows until someone chooses another.'
const GROUP_COVER_STEP =
  "Everyone in The Lees will see this photo as the group's cover, including people who can't see The Party."

const person: Person = {
  id: 'person-ada',
  display_name: 'Ada Test',
  email: 'ada@example.com',
  timezone: 'America/Chicago',
  account_id: 'acct-ada',
  plans_offered: true,
}

const auth: AuthState = { status: 'signedIn', person, signIn: () => {}, signOut: async () => {}, updatePerson: () => {} }

function json(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), { status })
}

const T1 = '2026-11-01T10:00:00+00:00'
const T2 = '2026-11-01T12:00:00+00:00'

const PUT_URL =
  'https://r2.invalid/coveykeep-dev-quarantine/covers/ci-1?X-Amz-Credential=UPLOADKEYID%2F20261101&X-Amz-Signature=putsig77'
const signed = (n: number) =>
  `https://r2.invalid/coveykeep-dev/covers/ci-${n}/web?X-Amz-Credential=SERVEKEYID%2F20261101&X-Amz-Signature=getsig${n}`

const GROUP_REF = { id: 'grp-1', name: 'The Lees' }
const DAY = 24 * 60 * 60 * 1000
const AHEAD = new Date(Date.now() + 10 * DAY).toISOString()

function gathering(over: Record<string, unknown> = {}) {
  return {
    id: 'g-1',
    gathering_type: 'potluck',
    title: 'The Party',
    memorial_decedent_name: null,
    requires_approval: false,
    requires_approval_override: null,
    rsvp_list_visibility: 'INVITEES',
    publication_state: 'live',
    created_by_account_id: 'acct-ada',
    host_account_id: 'acct-ada',
    caller_role: 'host',
    caller_view: 'full',
    group: null,
    cover: null,
    created_at: '2026-10-27T12:00:00+00:00',
    updated_at: null,
    occurrences: [
      { id: 'occ-1', gathering_id: 'g-1', starts_at: AHEAD, ends_at: null, location: null, map_url: null },
    ],
    ...over,
  }
}

function memoryGathering(over: Record<string, unknown> = {}) {
  return gathering({
    caller_role: null,
    caller_view: 'memory',
    rsvp_list_visibility: null,
    occurrences: null,
    group: GROUP_REF,
    ...over,
  })
}

function listItem(over: Record<string, unknown> = {}) {
  const { occurrences: _dates, ...body } = gathering(over)
  return {
    ...body,
    next_occurrence: body.caller_view === 'full' ? { id: 'occ-1', starts_at: AHEAD } : null,
    occurrence_count: body.caller_view === 'full' ? 1 : null,
  }
}

function group(over: Record<string, unknown> = {}) {
  return {
    id: 'grp-1',
    name: 'The Lees',
    group_type: 'HOUSEHOLD',
    admin_person_id: 'person-ada',
    member_count: 3,
    caller_role: 'admin',
    cover: null,
    created_at: '2026-10-27T12:00:00+00:00',
    updated_at: null,
    ...over,
  }
}

const MEMBERS = [
  { membership_id: 'mem-ada', display_name: 'Ada Test', role: 'admin', is_self: true },
  { membership_id: 'mem-bea', display_name: 'Bea Test', role: 'co_admin', is_self: false },
  { membership_id: 'mem-cal', display_name: 'Cal Test', role: 'member', is_self: false },
]

function photo(over: Record<string, unknown> = {}) {
  return {
    id: 'm-1',
    gathering_id: 'g-1',
    occurrence_id: null,
    status: 'ready',
    publication_state: 'live',
    upload_content_type: 'image/jpeg',
    upload_size_bytes: 1000,
    uploaded_at: '2026-10-28T12:00:00+00:00',
    created_at: '2026-10-28T12:00:00+00:00',
    uploader_display_name: 'Bea Test',
    is_own: false,
    removed_at: null,
    filename: 'party.jpg',
    caption: null,
    tags: [],
    published_at: '2026-10-28T12:00:05+00:00',
    failure_reason: null,
    ...over,
  }
}

type Responder = (init: RequestInit | undefined, path: string) => Response | Promise<Response>

// One fake for every page here: routes by "METHOD /path"; the cover URL
// routes mint a fresh presigned GET each time unless a route says otherwise;
// a photograph's own layer is never ready (the viewer's picture is not what
// is under test); the bucket answers bytes; anything else is refused loudly.
function stubServer(routes: Record<string, Responder>) {
  let mints = 0
  const mock = vi.fn(async (url: string, init?: RequestInit) => {
    const method = init?.method ?? 'GET'
    const full = String(url)
    if (full.startsWith('https://r2.invalid/')) {
      const bucket = routes[`${method} bucket`]
      return bucket ? bucket(init, full) : new Response(new Uint8Array([1, 2, 3]), { status: 200 })
    }
    const path = full.replace(/^https?:\/\/[^/]+/, '')
    const route = routes[`${method} ${path}`]
    if (route) return route(init, path)
    if (method === 'GET' && path.includes('/cover/url?layer=')) {
      mints += 1
      return json(200, { layer: 'web', content_type: 'image/webp', size_bytes: 3, url: signed(mints), method: 'GET', expires_in: 300 })
    }
    if (method === 'GET' && /^\/media\/[^/]+\/url/.test(path)) {
      return json(409, { detail: { code: 'not_ready', status: 'processing', message: '' } })
    }
    throw new Error(`no stub for ${method} ${path}`)
  })
  vi.stubGlobal('fetch', withEmptyChat(mock))
  return mock
}

function requests(mock: ReturnType<typeof vi.fn>, method: string, match: RegExp | string) {
  return mock.mock.calls.filter(([url, init]) => {
    const m = (init as RequestInit | undefined)?.method ?? 'GET'
    const p = String(url).replace(/^https?:\/\/[^/]+/, '')
    return m === method && (typeof match === 'string' ? p === match : match.test(p))
  }) as unknown as [string, RequestInit | undefined][]
}

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <AuthContext.Provider value={auth}>
        <Routes>
          <Route path="/groups" element={<Groups />} />
          <Route path="/groups/:id" element={<GroupDetail />} />
          <Route path="/groups/:id/people" element={<GroupPeople />} />
          <Route path="/gatherings" element={<Gatherings />} />
          <Route path="/gatherings/:id" element={<GatheringDetail />} />
        </Routes>
      </AuthContext.Provider>
    </MemoryRouter>,
  )
}

// The routes a group's page reads beside the group: its gatherings, answered
// with none. MOVED AT CK-86, with its reason: until CK-86 the page also read
// its members, the link and — for organisers — the requests and the
// invitations; those moved with their sections to the People page, so the
// fake answers them only there (`peoplePageRoutes`) and refuses them loudly
// on the group's page. MOVED AT CK-88.1b, with its reason: the page reads its
// photos too, answered with none; a refusal here would be caught as the
// section's failed read, and every test below would pass on a failed page.
function groupPageRoutes(body: () => unknown, over: Record<string, Responder> = {}): Record<string, Responder> {
  return {
    'GET /groups/grp-1': () => json(200, body()),
    'GET /groups/grp-1/gatherings': () => json(200, { gatherings: [] }),
    'GET /groups/grp-1/media': () => json(200, { sections: [] }),
    ...over,
  }
}

// The People page's reads (CK-86): the group, its members, the link and — for
// organisers — the requests and the invitations; each answered with nothing.
function peoplePageRoutes(body: () => unknown): Record<string, Responder> {
  return {
    'GET /groups/grp-1': () => json(200, body()),
    'GET /groups/grp-1/members': () => json(200, { members: MEMBERS }),
    'GET /groups/grp-1/link': () => json(200, { url: null, expires_at: null }),
    'GET /groups/grp-1/join-requests': () => json(200, { join_requests: [] }),
    'GET /groups/grp-1/invitations': () => json(200, { pending: [] }),
  }
}

const created: string[] = []
const revoked: string[] = []
let heard = 0
let stopListening: () => void = () => {}

beforeEach(() => {
  created.length = 0
  revoked.length = 0
  heard = 0
  Object.assign(URL, {
    createObjectURL: () => {
      const objectUrl = `blob:cover-${created.length + 1}`
      created.push(objectUrl)
      return objectUrl
    },
    revokeObjectURL: (objectUrl: string) => {
      revoked.push(objectUrl)
    },
  })
  // The menu's side of the change signal: every announcement counted.
  stopListening = onCoverChange(() => {
    heard += 1
  })
})

afterEach(() => {
  stopListening()
  cleanup()
  clearCoverPictures()
  vi.unstubAllGlobals()
  vi.useRealTimers()
})

async function flush(times = 6) {
  for (let i = 0; i < times; i++) {
    await act(async () => {
      await vi.advanceTimersByTimeAsync(0)
    })
  }
}

function coverCard(): HTMLElement {
  const card = document.querySelector('.cover-card')
  if (!(card instanceof HTMLElement)) throw new Error('no cover card')
  return card
}

function cardImageSrc(): string | null {
  return coverCard().querySelector('.cover-photo > img')?.getAttribute('src') ?? null
}

// ---------------------------------------------------------------------------
// Where covers show.
// ---------------------------------------------------------------------------

// MOVED AT CK-85, with its reason: until CK-85 every row of the two lists
// started with its 42px thumbnail. The lists take the mockup's layout: the
// first group, and the soonest gathering coming up, are each a featured card
// at the WEB layer; every other card is a grid card at the THUMBNAIL layer —
// the layer still following the variant alone, never archival. An empty grid
// card draws the quail and its line (the mockup's `.photo.empty`), not the
// thumbnail's ring. What the two tests always held still holds: the cover,
// or the empty cover, on every card, a `blob:` URL and `alt=""`, and the
// photos-only items' covers read too.
test('the Groups list: the featured card draws its cover at the web layer, a grid card at the thumbnail layer — the empty cover where none is set', async () => {
  const mock = stubServer({
    'GET /groups': () =>
      json(200, {
        groups: [
          group({ cover: { source: 'photo', set_at: T1 } }),
          group({ id: 'grp-2', name: 'Cousins', caller_role: 'member' }),
          group({ id: 'grp-3', name: 'Hawkins Family', caller_role: 'member', cover: { source: 'upload', set_at: T1 } }),
        ],
      }),
  })
  renderAt('/groups')
  await screen.findByRole('heading', { level: 1, name: 'Groups' })
  const featured = document.querySelector('article.cover-hero') as HTMLElement
  await waitFor(() => expect(featured.querySelector('.cover-frame > img')?.getAttribute('src')).toMatch(/^blob:/))
  expect(featured.querySelector('.cover-frame > img')?.getAttribute('alt')).toBe('')
  expect(within(featured).getByRole('heading', { level: 2 }).textContent).toBe('The Lees')
  expect(featured.querySelector('.cover-hero-meta')?.textContent).toBe('3 people · Admin')
  const more = screen.getByRole('list', { name: 'More groups' })
  const [cousins, hawkins] = more.querySelectorAll<HTMLElement>(':scope > li > article.cover-tile')
  expect(cousins.querySelector('.cover-frame .cover-empty')?.textContent).toBe('No cover photo yet')
  expect(cousins.querySelector('.cover-frame > img')).toBeNull()
  await waitFor(() => expect(hawkins.querySelector('.cover-frame > img')?.getAttribute('src')).toMatch(/^blob:/))
  expect(
    requests(mock, 'GET', /\/cover\/url/)
      .map(([url]) => url.replace(/^https?:\/\/[^/]+/, ''))
      .sort(),
  ).toEqual(['/groups/grp-1/cover/url?layer=web', '/groups/grp-3/cover/url?layer=thumbnail'])
  // No presigned URL past its one fetch: nowhere in the markup.
  expect(document.body.innerHTML).not.toMatch(/X-Amz|r2\.invalid/)
})

test('the Gatherings list: the featured card at the web layer, every grid card at the thumbnail layer — a photos-only card too, since the memory tier reads a gathering’s cover', async () => {
  const mock = stubServer({
    'GET /gatherings': () =>
      json(200, {
        gatherings: [
          listItem({ cover: { source: 'upload', set_at: T1 } }),
          listItem({ id: 'g-2', title: 'Kept for photos', caller_view: 'memory', caller_role: null, group: GROUP_REF, cover: { source: 'photo', media_id: 'm-9', set_at: T1 } }),
          listItem({ id: 'g-3', title: 'No cover yet' }),
        ],
      }),
  })
  renderAt('/gatherings')
  await screen.findByRole('heading', { level: 1, name: 'Your gatherings' })
  const featured = document.querySelector('article.cover-hero') as HTMLElement
  expect(within(featured).getByRole('heading', { level: 2 }).textContent).toBe('The Party')
  await waitFor(() => expect(featured.querySelector('.cover-frame > img')?.getAttribute('src')).toMatch(/^blob:/))
  const photosOnly = screen.getByRole('list', { name: 'Photos you can see' })
  const kept = photosOnly.querySelector<HTMLElement>(':scope > li > article.cover-tile') as HTMLElement
  await waitFor(() => expect(kept.querySelector('.cover-frame > img')?.getAttribute('src')).toMatch(/^blob:/))
  expect([...kept.querySelectorAll('p')].map((line) => line.textContent)).toEqual([
    'The Lees · Potluck',
    'You can see its photos',
  ])
  expect(kept.querySelector('.cover-date')).toBeNull()
  const comingUp = screen.getByRole('list', { name: 'Coming up' })
  expect(comingUp.querySelector('.cover-frame .cover-empty')?.textContent).toBe('No cover photo yet')
  expect(
    requests(mock, 'GET', /\/cover\/url/)
      .map(([url]) => url.replace(/^https?:\/\/[^/]+/, ''))
      .sort(),
  ).toEqual(['/gatherings/g-1/cover/url?layer=web', '/gatherings/g-2/cover/url?layer=thumbnail'])
  expect(document.body.innerHTML).not.toMatch(/X-Amz|r2\.invalid/)
})

// MOVED AT CK-86, with its reason: the group's page takes the mockup's shape.
// Its cover card is the `wide` card (the mockup's measure), the count — *3
// people* — sits INSIDE it now, under the name over the scrim (it was the
// line beneath), and the group's gatherings are the strip's grid cards, each
// drawing its cover in its frame at the thumbnail layer (they were rows with
// a 42px thumbnail). What it always held still holds: the card at the web
// layer with the page's <h1> inside it, and every gathering's cover at the
// thumbnail layer from a `blob:` URL.
test('a group’s page: the wide cover card at the web layer with the page’s <h1> and the count inside it, still the heading by role and name; the strip’s cards draw their covers at the thumbnail layer', async () => {
  const mock = stubServer(
    groupPageRoutes(() => group({ caller_role: 'member', cover: { source: 'upload', set_at: T1 } }), {
      'GET /groups/grp-1/gatherings': () =>
        json(200, { gatherings: [listItem({ group: GROUP_REF, cover: { source: 'photo', media_id: 'm-1', set_at: T1 } })] }),
    }),
  )
  renderAt('/groups/grp-1')
  const heading = await screen.findByRole('heading', { level: 1, name: 'The Lees' })
  expect(heading.closest('.cover-over')).toBeTruthy()
  expect(heading.closest('.cover-card')).toBe(coverCard())
  expect(coverCard().classList.contains('cover-card-wide')).toBe(true)
  await waitFor(() => expect(cardImageSrc()).toMatch(/^blob:/))
  expect(coverCard().querySelector('.cover-photo > img')?.getAttribute('alt')).toBe('')
  expect(screen.getByText('3 people').closest('.cover-card')).toBe(coverCard())
  const list = await screen.findByRole('list', { name: "The group's gatherings" })
  await waitFor(() => expect(within(list).getByRole('article').querySelector('.cover-frame > img')?.getAttribute('src')).toMatch(/^blob:/))
  expect(within(list).getByRole('article').querySelector('.cover-frame > img')?.getAttribute('alt')).toBe('')
  const mints = requests(mock, 'GET', /\/cover\/url/).map(([url]) => url.replace(/^https?:\/\/[^/]+/, ''))
  expect(mints.sort()).toEqual(['/gatherings/g-1/cover/url?layer=thumbnail', '/groups/grp-1/cover/url?layer=web'])
})

// MOVED AT CK-87, with its reason: a gathering's page is in the mockup's
// layout — its cover card is the `wide` card at the mockup's measure (the
// `card` variant retired), the type is the meta line INSIDE the card, over
// the scrim, and the group line beneath it (*In {group}*, CK-80) gave way to
// the crumb back to the group. What the pin always held still holds: the
// card asks for the web layer alone, through a blob: URL, the <h1> inside it.
test('a gathering’s page: the wide cover card at the web layer, the <h1> and the type inside it; the crumb to the group and no group line', async () => {
  const mock = stubServer({
    'GET /gatherings/g-1': () => json(200, gathering({ caller_role: null, group: GROUP_REF, cover: { source: 'upload', set_at: T1 } })),
  })
  renderAt('/gatherings/g-1')
  const heading = await screen.findByRole('heading', { level: 1, name: 'The Party' })
  expect(heading.closest('.cover-card')).toBe(coverCard())
  expect(coverCard().classList.contains('cover-card-wide')).toBe(true)
  await waitFor(() => expect(cardImageSrc()).toMatch(/^blob:/))
  expect(screen.getByText('Potluck').closest('.cover-card')).toBe(coverCard())
  expect(screen.getByRole('link', { name: 'The Lees' }).closest('.crumb')).toBeTruthy()
  expect(screen.queryByText('In The Lees')).toBeNull()
  expect(requests(mock, 'GET', /\/cover\/url/).map(([url]) => url.replace(/^https?:\/\/[^/]+/, ''))).toEqual([
    '/gatherings/g-1/cover/url?layer=web',
  ])
})

test('the photos-only view shows the card too — the empty cover and its line where none is set, the cover where one is — and no Change cover', async () => {
  stubServer({ 'GET /gatherings/g-1': () => json(200, memoryGathering()) })
  const first = renderAt('/gatherings/g-1')
  const heading = await screen.findByRole('heading', { level: 1, name: 'The Party' })
  expect(within(coverCard()).getByText('No cover photo yet')).toBeTruthy()
  expect(heading.closest('.cover-card')).toBe(coverCard())
  expect(screen.queryByRole('button', { name: 'Change cover' })).toBeNull()
  first.unmount()

  const mock = stubServer({
    'GET /gatherings/g-1': () => json(200, memoryGathering({ cover: { source: 'photo', media_id: 'm-1', set_at: T1 } })),
  })
  renderAt('/gatherings/g-1')
  await screen.findByRole('heading', { level: 1, name: 'The Party' })
  await waitFor(() => expect(cardImageSrc()).toMatch(/^blob:/))
  expect(requests(mock, 'GET', '/gatherings/g-1/cover/url?layer=web')).toHaveLength(1)
  expect(screen.queryByRole('button', { name: 'Change cover' })).toBeNull()
})

// ---------------------------------------------------------------------------
// Change cover, by seat.
// ---------------------------------------------------------------------------

test('Change cover: a gathering’s host and co-host; never an invitee, an unknown role, or the photos-only view whatever role it carries', async () => {
  for (const [body, offered] of [
    [gathering({ caller_role: 'host' }), true],
    [gathering({ caller_role: 'co_host' }), true],
    [gathering({ caller_role: null }), false],
    [gathering({ caller_role: 'owner' }), false],
    [gathering({ caller_role: 'host', caller_view: 'everything' }), false],
    [memoryGathering({ caller_role: 'co_host' }), false],
  ] as const) {
    stubServer({ 'GET /gatherings/g-1': () => json(200, body) })
    const view = renderAt('/gatherings/g-1')
    await screen.findByRole('heading', { level: 1, name: 'The Party' })
    expect(screen.queryByRole('button', { name: 'Change cover' }) !== null).toBe(offered)
    view.unmount()
    vi.unstubAllGlobals()
  }
})

test('Change cover: a group’s admin and co-admin; never a member or an unknown role', async () => {
  for (const [role, offered] of [
    ['admin', true],
    ['co_admin', true],
    ['member', false],
    ['owner', false],
  ] as const) {
    stubServer(groupPageRoutes(() => group({ caller_role: role })))
    const view = renderAt('/groups/grp-1')
    await screen.findByRole('heading', { level: 1, name: 'The Lees' })
    expect(screen.queryByRole('button', { name: 'Change cover' }) !== null).toBe(offered)
    view.unmount()
    vi.unstubAllGlobals()
  }
})

test('the panel: Change cover’s aria-expanded follows it over an inline panel beneath the card — Upload a picture, the hint, and Remove cover only while a cover is set', async () => {
  stubServer({ 'GET /gatherings/g-1': () => json(200, gathering()) })
  const view = renderAt('/gatherings/g-1')
  const change = await screen.findByRole('button', { name: 'Change cover' })
  expect(change.closest('.cover-card')).toBe(coverCard())
  expect(change.getAttribute('aria-expanded')).toBe('false')
  const panel = document.getElementById(change.getAttribute('aria-controls') ?? '')
  expect(panel?.hidden).toBe(true)
  expect(panel?.closest('.cover-card')).toBeNull()
  fireEvent.click(change)
  expect(change.getAttribute('aria-expanded')).toBe('true')
  expect(panel?.hidden).toBe(false)
  expect(within(panel as HTMLElement).getByRole('button', { name: 'Upload a picture' })).toBeTruthy()
  expect(within(panel as HTMLElement).getByText('Or open one of the photos and choose Use as cover.')).toBeTruthy()
  expect(within(panel as HTMLElement).queryByRole('button', { name: 'Remove cover' })).toBeNull()
  const input = panel?.querySelector('input[type="file"]') as HTMLInputElement
  expect(input.accept).toBe(PICKER_ACCEPT)
  expect(input.multiple).toBe(false)
  fireEvent.click(change)
  expect(change.getAttribute('aria-expanded')).toBe('false')
  expect(panel?.hidden).toBe(true)
  view.unmount()

  stubServer(groupPageRoutes(() => group({ cover: { source: 'photo', set_at: T1 } })))
  renderAt('/groups/grp-1')
  fireEvent.click(await screen.findByRole('button', { name: 'Change cover' }))
  expect(screen.getByRole('button', { name: 'Remove cover' })).toBeTruthy()
  expect(
    screen.getByText("Or open a photo in one of the group's gatherings and choose Use as the group's cover."),
  ).toBeTruthy()
})

// ---------------------------------------------------------------------------
// Uploading a picture (fake timers, the CK-74 idiom).
// ---------------------------------------------------------------------------

test('THE UPLOAD: the intent body exactly {content_type, size_bytes} (a HEIC by its extension, the size from the File), the PUT with the signed type and no Authorization, the confirm, then a read every POLL_INTERVAL_MS — the old cover on the card until ready, then the gathering re-read and the menu told', async () => {
  vi.useFakeTimers()
  let detailCover: CoverBody = { source: 'photo', media_id: 'm-old', set_at: T1 }
  const statuses = ['processing', 'ready']
  const mock = stubServer({
    'GET /gatherings/g-1': () => json(200, gathering({ cover: detailCover })),
    'POST /gatherings/g-1/cover/upload': () =>
      json(201, {
        cover_image: { id: 'ci-1', status: 'pending_upload' },
        upload: { url: PUT_URL, method: 'PUT', headers: { 'Content-Length': '4', 'Content-Type': 'image/heic' }, expires_in: 900 },
      }),
    [`PUT bucket`]: () => new Response(null, { status: 200 }),
    'POST /cover-images/ci-1/confirm': () => json(200, { id: 'ci-1', status: 'uploaded', failure_reason: null }),
    'GET /cover-images/ci-1': () => {
      const status = statuses.shift() ?? 'ready'
      if (status === 'ready') detailCover = { source: 'upload', set_at: T2 }
      return json(200, { id: 'ci-1', status, failure_reason: null })
    },
  })
  const view = renderAt('/gatherings/g-1')
  await flush()
  expect(cardImageSrc()).toBe('blob:cover-1')

  fireEvent.click(screen.getByRole('button', { name: 'Change cover' }))
  const input = view.container.querySelector('.cover-panel input[type="file"]') as HTMLInputElement
  const file = new File(['heic'], 'IMG_2001.HEIC', { type: '' })
  fireEvent.change(input, { target: { files: [file] } })
  const status = within(view.container.querySelector('.cover-panel') as HTMLElement).getByRole('status')
  expect(status.textContent).toBe('Uploading your picture…')
  expect(screen.getByRole('button', { name: 'Upload a picture' })).toHaveProperty('disabled', true)

  await flush()
  const [intent] = requests(mock, 'POST', '/gatherings/g-1/cover/upload')
  expect(JSON.parse(String(intent[1]?.body))).toEqual({ content_type: 'image/heic', size_bytes: 4 })
  const puts = mock.mock.calls.filter(([url]) => String(url) === PUT_URL)
  expect(puts).toHaveLength(1)
  const putInit = puts[0][1] as RequestInit
  expect(putInit.method).toBe('PUT')
  expect(putInit.body).toBe(file)
  expect(new Headers(putInit.headers).get('Content-Type')).toBe('image/heic')
  expect(new Headers(putInit.headers).has('Authorization')).toBe(false)
  expect(requests(mock, 'POST', '/cover-images/ci-1/confirm')).toHaveLength(1)
  expect(status.textContent).toBe('Getting it ready…')
  expect(requests(mock, 'GET', '/cover-images/ci-1')).toHaveLength(0)

  // The poll, at POLL_INTERVAL_MS — and the old cover still on the card.
  await act(async () => {
    await vi.advanceTimersByTimeAsync(POLL_INTERVAL_MS - 1)
  })
  expect(requests(mock, 'GET', '/cover-images/ci-1')).toHaveLength(0)
  await act(async () => {
    await vi.advanceTimersByTimeAsync(1)
  })
  await flush()
  expect(requests(mock, 'GET', '/cover-images/ci-1')).toHaveLength(1)
  expect(status.textContent).toBe('Getting it ready…')
  expect(cardImageSrc()).toBe('blob:cover-1')
  expect(requests(mock, 'GET', '/gatherings/g-1')).toHaveLength(1)
  expect(heard).toBe(0)

  await act(async () => {
    await vi.advanceTimersByTimeAsync(POLL_INTERVAL_MS)
  })
  await flush()
  expect(requests(mock, 'GET', '/cover-images/ci-1')).toHaveLength(2)
  expect(requests(mock, 'GET', '/gatherings/g-1')).toHaveLength(2)
  expect(heard).toBe(1)
  expect(cardImageSrc()).toBe('blob:cover-2')
  expect(revoked).toEqual(['blob:cover-1'])
  expect(status.textContent).toBe('')
  // Nothing more is read once it is ready.
  await act(async () => {
    await vi.advanceTimersByTimeAsync(POLL_INTERVAL_MS * 3)
  })
  expect(requests(mock, 'GET', '/cover-images/ci-1')).toHaveLength(2)
  // No presigned URL in the markup, ever.
  expect(view.container.innerHTML).not.toMatch(/X-Amz|r2\.invalid/)
})

// The panel alone, for the matrix of endings: a page around it is not what
// these pins are about.
function renderPanel(over: { cover?: CoverBody | null } = {}) {
  const onChanged = vi.fn()
  const view = render(
    <main className="auth-screen">
      <PageCover
        subject="group"
        id="grp-1"
        cover={over.cover === undefined ? null : over.cover}
        organises
        hint="hint"
        photoRemovalSentence="The photo stays in its gathering. It just won't be the cover."
        onChanged={onChanged}
      >
        <h1>The Lees</h1>
      </PageCover>
    </main>,
  )
  fireEvent.click(screen.getByRole('button', { name: 'Change cover' }))
  return { view, onChanged }
}

function choose(view: ReturnType<typeof render>, file = new File(['jpeg'], 'cover.jpg', { type: 'image/jpeg' })) {
  fireEvent.change(view.container.querySelector('.cover-panel input[type="file"]') as HTMLInputElement, {
    target: { files: [file] },
  })
}

function uploadRoutes(over: Record<string, Responder> = {}): Record<string, Responder> {
  return {
    'POST /groups/grp-1/cover/upload': () =>
      json(201, {
        cover_image: { id: 'ci-1', status: 'pending_upload' },
        upload: { url: PUT_URL, method: 'PUT', headers: { 'Content-Length': '4', 'Content-Type': 'image/jpeg' }, expires_in: 900 },
      }),
    'PUT bucket': () => new Response(null, { status: 200 }),
    'POST /cover-images/ci-1/confirm': () => json(200, { id: 'ci-1', status: 'uploaded', failure_reason: null }),
    ...over,
  }
}

const SUPERSEDED = "A newer cover was chosen while this one was uploading, so it won't be used."
const UNREADABLE = "That picture couldn't be opened. Try a different one."
const TOO_LARGE = 'That picture is too large. Try a smaller one.'
const DIDNT_FINISH = "The upload didn't finish. Try again."

test.each([
  ['the worker’s unreadable', { status: 'failed', failure_reason: 'unreadable' }, UNREADABLE],
  ['the worker’s too_large', { status: 'failed', failure_reason: 'too_large' }, TOO_LARGE],
  ['any other failure', { status: 'failed', failure_reason: 'interrupted' }, DIDNT_FINISH],
  ['destroying — a later act superseded it', { status: 'destroying', failure_reason: null }, SUPERSEDED],
  ['destroyed', { status: 'destroyed', failure_reason: null }, SUPERSEDED],
  ['a status this build does not know', { status: 'pending_upload', failure_reason: null }, DIDNT_FINISH],
])('an upload that ends %s reads its line, and the cover is untouched', async (_label, read, line) => {
  vi.useFakeTimers()
  const mock = stubServer(uploadRoutes({ 'GET /cover-images/ci-1': () => json(200, { id: 'ci-1', ...read }) }))
  const { view, onChanged } = renderPanel()
  choose(view)
  await flush()
  await act(async () => {
    await vi.advanceTimersByTimeAsync(POLL_INTERVAL_MS)
  })
  await flush()
  expect(screen.getByRole('alert').textContent).toBe(line)
  expect(within(view.container.querySelector('.cover-panel') as HTMLElement).getByRole('status').textContent).toBe('')
  expect(onChanged).not.toHaveBeenCalled()
  expect(heard).toBe(0)
  await act(async () => {
    await vi.advanceTimersByTimeAsync(POLL_INTERVAL_MS * 3)
  })
  expect(requests(mock, 'GET', '/cover-images/ci-1')).toHaveLength(1)
  // The button is live again: another picture can be chosen.
  expect(screen.getByRole('button', { name: 'Upload a picture' })).toHaveProperty('disabled', false)
})

test.each([
  ['the confirm’s 409 superseded', { 'POST /cover-images/ci-1/confirm': () => json(409, { detail: { code: 'superseded', message: "a newer cover was chosen after this upload started, so it won't be used" } }) }, SUPERSEDED],
  ['the intent’s 422 on size_bytes', { 'POST /groups/grp-1/cover/upload': () => json(422, { detail: [{ loc: ['body', 'size_bytes'], msg: 'each photo is limited to 25 MB', type: 'value_error' }] }) }, TOO_LARGE],
  ['the intent’s 422 on content_type', { 'POST /groups/grp-1/cover/upload': () => json(422, { detail: [{ loc: ['body', 'content_type'], msg: 'only photos can be uploaded', type: 'value_error' }] }) }, UNREADABLE],
  ['a refused PUT', { 'PUT bucket': () => new Response(null, { status: 403 }) }, DIDNT_FINISH],
  ['the confirm’s not_uploaded', { 'POST /cover-images/ci-1/confirm': () => json(409, { detail: { code: 'not_uploaded', message: "the upload hasn't arrived — send the picture to the upload URL first" } }) }, DIDNT_FINISH],
] as [string, Record<string, Responder>, string][])('an upload refused at %s reads its line — never the server’s words — and nothing is polled', async (_label, over, line) => {
  vi.useFakeTimers()
  const mock = stubServer(uploadRoutes(over))
  const { view } = renderPanel()
  choose(view)
  await flush()
  expect(screen.getByRole('alert').textContent).toBe(line)
  expect(view.container.textContent).not.toMatch(/limited to 25 MB|only photos can be uploaded|after this upload started|hasn't arrived/)
  await act(async () => {
    await vi.advanceTimersByTimeAsync(POLL_INTERVAL_MS * 2)
  })
  expect(requests(mock, 'GET', '/cover-images/ci-1')).toHaveLength(0)
})

test('THE UPLOAD OUTLIVES ITS PAGE: unmounted mid-upload, the PUT and the confirm still go out — and nothing is polled', async () => {
  vi.useFakeTimers()
  const gate: { release?: () => void } = {}
  const mock = stubServer(
    uploadRoutes({
      'PUT bucket': async () => {
        await new Promise<void>((resolve) => (gate.release = resolve))
        return new Response(null, { status: 200 })
      },
      'GET /cover-images/ci-1': () => json(200, { id: 'ci-1', status: 'processing', failure_reason: null }),
    }),
  )
  const { view } = renderPanel()
  choose(view)
  await flush()
  expect(mock.mock.calls.filter(([url]) => String(url) === PUT_URL)).toHaveLength(1)
  view.unmount()
  await act(async () => {
    gate.release?.()
    await vi.advanceTimersByTimeAsync(0)
  })
  await flush()
  expect(requests(mock, 'POST', '/cover-images/ci-1/confirm')).toHaveLength(1)
  await act(async () => {
    await vi.advanceTimersByTimeAsync(POLL_INTERVAL_MS * 4)
  })
  expect(requests(mock, 'GET', '/cover-images/ci-1')).toHaveLength(0)
})

test('the polling stops on unmount', async () => {
  vi.useFakeTimers()
  const mock = stubServer(
    uploadRoutes({ 'GET /cover-images/ci-1': () => json(200, { id: 'ci-1', status: 'processing', failure_reason: null }) }),
  )
  const { view } = renderPanel()
  choose(view)
  await flush()
  await act(async () => {
    await vi.advanceTimersByTimeAsync(POLL_INTERVAL_MS)
  })
  await flush()
  expect(requests(mock, 'GET', '/cover-images/ci-1')).toHaveLength(1)
  view.unmount()
  await act(async () => {
    await vi.advanceTimersByTimeAsync(POLL_INTERVAL_MS * 5)
  })
  expect(requests(mock, 'GET', '/cover-images/ci-1')).toHaveLength(1)
})

// ---------------------------------------------------------------------------
// Remove cover.
// ---------------------------------------------------------------------------

test('Remove cover on a gathering’s page: the first click posts nothing, the uploaded picture’s sentence, Keep it does nothing; the confirm’s 204 re-reads the gathering, tells the menu and brings back the empty cover', async () => {
  let detailCover: CoverBody | null = { source: 'upload', set_at: T1 }
  const mock = stubServer({
    'GET /gatherings/g-1': () => json(200, gathering({ cover: detailCover })),
    'DELETE /gatherings/g-1/cover': () => {
      detailCover = null
      return new Response(null, { status: 204 })
    },
  })
  renderAt('/gatherings/g-1')
  fireEvent.click(await screen.findByRole('button', { name: 'Change cover' }))
  await waitFor(() => expect(cardImageSrc()).toBe('blob:cover-1'))
  fireEvent.click(screen.getByRole('button', { name: 'Remove cover' }))
  expect(requests(mock, 'DELETE', /cover/)).toHaveLength(0)
  const step = screen.getByRole('group', { name: REMOVE_UPLOADED_STEP })
  expect(within(step).getByText('The picture will be deleted. The empty cover shows until someone chooses another.')).toBeTruthy()
  fireEvent.click(within(step).getByRole('button', { name: 'Keep it' }))
  expect(screen.queryByRole('group', { name: REMOVE_UPLOADED_STEP })).toBeNull()
  expect(requests(mock, 'DELETE', /cover/)).toHaveLength(0)
  expect(cardImageSrc()).toBe('blob:cover-1')

  fireEvent.click(screen.getByRole('button', { name: 'Remove cover' }))
  fireEvent.click(within(screen.getByRole('group', { name: REMOVE_UPLOADED_STEP })).getByRole('button', { name: 'Remove cover' }))
  await waitFor(() => expect(requests(mock, 'GET', '/gatherings/g-1')).toHaveLength(2))
  expect(requests(mock, 'DELETE', '/gatherings/g-1/cover')).toHaveLength(1)
  expect(await within(coverCard()).findByText('No cover photo yet')).toBeTruthy()
  expect(heard).toBe(1)
  expect(revoked).toEqual(['blob:cover-1'])
  // No cover now: no Remove cover.
  expect(screen.queryByRole('button', { name: 'Remove cover' })).toBeNull()
})

test('Remove cover’s sentence for a photograph: the gathering’s title on its page, “its gathering” on a group’s — whose page names no photograph', async () => {
  stubServer({ 'GET /gatherings/g-1': () => json(200, gathering({ cover: { source: 'photo', media_id: 'm-1', set_at: T1 } })) })
  const first = renderAt('/gatherings/g-1')
  fireEvent.click(await screen.findByRole('button', { name: 'Change cover' }))
  fireEvent.click(screen.getByRole('button', { name: 'Remove cover' }))
  expect(screen.getByText("The photo stays in The Party. It just won't be the cover.")).toBeTruthy()
  first.unmount()

  stubServer(groupPageRoutes(() => group({ cover: { source: 'photo', set_at: T1 } })))
  const second = renderAt('/groups/grp-1')
  fireEvent.click(await screen.findByRole('button', { name: 'Change cover' }))
  fireEvent.click(screen.getByRole('button', { name: 'Remove cover' }))
  expect(screen.getByText("The photo stays in its gathering. It just won't be the cover.")).toBeTruthy()
  expect(second.container.innerHTML).not.toMatch(/m-1|media/)
})

// MOVED AT CK-86, with its reason: until CK-86 a group's page held Remove
// cover's step as one of its own, beside its members' steps, so opening one
// closed the other. The members' steps moved to the People page, which
// offers no Change cover; on the group's page Remove cover's step is the
// card's own, the only step there — opened by Remove cover, closed by Keep
// it, posting nothing until its confirm. What it always held still holds: a
// second step whose first click posts nothing, and never two steps open.
test('on a group’s page Remove cover’s step is the card’s own, the page’s only step — Keep it closes it and nothing posts; the People page, where the members’ steps went, offers no Change cover', async () => {
  const mock = stubServer(groupPageRoutes(() => group({ cover: { source: 'upload', set_at: T1 } })))
  const view = renderAt('/groups/grp-1')
  fireEvent.click(await screen.findByRole('button', { name: 'Change cover' }))
  // No member, and no step of a member's, on this page.
  expect(document.querySelector('.member-name')).toBeNull()
  expect(screen.queryByRole('button', { name: /Remove from group|Make admin|Leave this group/ })).toBeNull()
  fireEvent.click(screen.getByRole('button', { name: 'Remove cover' }))
  const step = screen.getByRole('group', { name: REMOVE_UPLOADED_STEP })
  expect(screen.getAllByRole('group')).toEqual([step])
  fireEvent.click(within(step).getByRole('button', { name: 'Keep it' }))
  expect(screen.queryByRole('group', { name: REMOVE_UPLOADED_STEP })).toBeNull()
  expect(screen.getByRole('button', { name: 'Remove cover' })).toBeTruthy()
  expect(requests(mock, 'DELETE', /./)).toHaveLength(0)
  view.unmount()
  vi.unstubAllGlobals()

  for (const role of ['admin', 'co_admin'] as const) {
    stubServer(peoplePageRoutes(() => group({ caller_role: role, cover: { source: 'upload', set_at: T1 } })))
    const people = renderAt('/groups/grp-1/people')
    await screen.findByRole('heading', { level: 1, name: 'People' })
    await screen.findByRole('list', { name: 'Members' })
    expect(screen.queryByRole('button', { name: 'Change cover' })).toBeNull()
    expect(screen.queryByRole('button', { name: 'Remove cover' })).toBeNull()
    expect(document.querySelector('.cover-card')).toBeNull()
    people.unmount()
    vi.unstubAllGlobals()
  }
})

test('a refused Remove cover reads the house line, and nothing is re-read', async () => {
  const mock = stubServer(
    groupPageRoutes(() => group({ cover: { source: 'upload', set_at: T1 } }), {
      'DELETE /groups/grp-1/cover': () => json(404, { detail: 'Not found.' }),
    }),
  )
  renderAt('/groups/grp-1')
  fireEvent.click(await screen.findByRole('button', { name: 'Change cover' }))
  fireEvent.click(screen.getByRole('button', { name: 'Remove cover' }))
  fireEvent.click(within(screen.getByRole('group', { name: REMOVE_UPLOADED_STEP })).getByRole('button', { name: 'Remove cover' }))
  expect(await screen.findByText('Something went wrong. Nothing changed — try again.')).toBeTruthy()
  expect(requests(mock, 'GET', '/groups/grp-1')).toHaveLength(1)
  expect(heard).toBe(0)
})

// ---------------------------------------------------------------------------
// The opened photo — since CK-88 the photo viewer: a published photo is a
// tile in the grid, opened in the viewer, which carries the cover buttons; a
// row's thumbnail opens its photo alone, with no act.
// ---------------------------------------------------------------------------

// CK-88: no toggle — the section reads its list on load; wait for it.
async function openPhotos() {
  await waitFor(() =>
    expect(screen.queryAllByRole('button', { name: /^Photo \d+ of \d+ in |^Open photo added by / }).length).toBeGreaterThan(0),
  )
}

// A row's photo, by who added it: the viewer on that photo alone.
function openPhoto(name: RegExp | string) {
  const buttons = screen.getAllByRole('button', { name: typeof name === 'string' ? `Open photo added by ${name}` : name })
  fireEvent.click(buttons[0])
  return screen.getByRole('dialog')
}

// A published photo, by its place in the grid: the viewer on the grid.
async function openTile(position: number) {
  fireEvent.click(await screen.findByRole('button', { name: new RegExp(`^Photo ${position} of \\d+ in The Party$`) }))
  return screen.getByRole('dialog')
}

test('Use as cover: the organisers’ ONE click on a published photo — the PUT names the photo alone, the card draws the answer, the menu is told, and the button goes on the photo that is now the cover', async () => {
  const mock = stubServer({
    'GET /gatherings/g-1': () => json(200, gathering({ caller_role: 'co_host' })),
    'GET /gatherings/g-1/media': () => json(200, { media: [photo()] }),
    'PUT /gatherings/g-1/cover': () => json(200, { cover: { source: 'photo', media_id: 'm-1', set_at: T2 } }),
  })
  renderAt('/gatherings/g-1')
  await screen.findByRole('heading', { level: 1, name: 'The Party' })
  expect(within(coverCard()).getByText('No cover photo yet')).toBeTruthy()
  await openPhotos()
  // CK-88: the published photo is a tile; the viewer carries the button.
  const viewer = await openTile(1)
  fireEvent.click(within(viewer).getByRole('button', { name: 'Use as cover' }))
  await waitFor(() => expect(requests(mock, 'PUT', '/gatherings/g-1/cover')).toHaveLength(1))
  expect(JSON.parse(String(requests(mock, 'PUT', '/gatherings/g-1/cover')[0][1]?.body))).toEqual({ media_id: 'm-1' })
  await waitFor(() => expect(cardImageSrc()).toMatch(/^blob:/))
  expect(requests(mock, 'GET', '/gatherings/g-1/cover/url?layer=web')).toHaveLength(1)
  expect(heard).toBe(1)
  expect(within(screen.getByRole('dialog')).queryByRole('button', { name: 'Use as cover' })).toBeNull()
  // From the PUT's answer, not a re-read; and no group on a standalone gathering.
  expect(requests(mock, 'GET', '/gatherings/g-1')).toHaveLength(1)
  expect(requests(mock, 'GET', /^\/groups\//)).toHaveLength(0)
})

test('Use as cover is hidden on the photo that already is the cover, and offered on another; never to a gathering’s invitee', async () => {
  stubServer({
    'GET /gatherings/g-1': () => json(200, gathering({ cover: { source: 'photo', media_id: 'm-1', set_at: T1 } })),
    'GET /gatherings/g-1/media': () =>
      json(200, { media: [photo(), photo({ id: 'm-5', uploader_display_name: 'Cal Test', filename: 'cake.jpg' })] }),
  })
  const view = renderAt('/gatherings/g-1')
  await openPhotos()
  // CK-88: each published photo by its tile.
  expect(within(await openTile(1)).queryByRole('button', { name: 'Use as cover' })).toBeNull()
  fireEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Close' }))
  expect(within(await openTile(2)).getByRole('button', { name: 'Use as cover' })).toBeTruthy()
  view.unmount()

  stubServer({
    'GET /gatherings/g-1': () => json(200, gathering({ caller_role: null })),
    'GET /gatherings/g-1/media': () => json(200, { media: [photo()] }),
  })
  renderAt('/gatherings/g-1')
  await openPhotos()
  expect(within(await openTile(1)).queryByRole('button', { name: 'Use as cover' })).toBeNull()
})

test('neither button on a photo that is not published — waiting, in a bin — and none on a failed one, which never opens', async () => {
  const mock = stubServer({
    'GET /gatherings/g-1': () => json(200, gathering({ group: GROUP_REF })),
    'GET /gatherings/g-1/places': () => json(500, {}),
    'GET /groups/grp-1': () => json(200, group({ caller_role: 'admin' })),
    'GET /gatherings/g-1/media': () =>
      json(200, {
        media: [
          photo({ id: 'm-p', publication_state: 'pending', uploader_display_name: 'Pat Test', published_at: null }),
          photo({ id: 'm-r', publication_state: 'removed', is_own: true, removed_at: new Date().toISOString() }),
          photo({ id: 'm-f', status: 'failed', publication_state: 'pending', is_own: true, failure_reason: 'unreadable', uploader_display_name: 'Ada Test' }),
          // CK-88: a published photo too, whose viewer reads the group's seat
          // and shows both buttons — so their absence below is the photos'
          // state, never a seat not yet read.
          photo({ id: 'm-l', uploader_display_name: 'Lou Test' }),
        ],
      }),
  })
  renderAt('/gatherings/g-1')
  await openPhotos()
  const published = await openTile(1)
  await waitFor(() => expect(requests(mock, 'GET', '/groups/grp-1')).toHaveLength(1))
  expect(within(published).getByRole('button', { name: 'Use as cover' })).toBeTruthy()
  expect(await within(published).findByRole('button', { name: "Use as the group's cover" })).toBeTruthy()
  fireEvent.click(within(published).getByRole('button', { name: 'Close' }))
  // A waiting row's and a binned row's thumbnails open the photo alone.
  for (const who of ['Pat Test', 'You']) {
    const viewer = openPhoto(who)
    expect(within(viewer).queryByRole('button', { name: 'Use as cover' })).toBeNull()
    expect(within(viewer).queryByRole('button', { name: "Use as the group's cover" })).toBeNull()
    fireEvent.click(within(viewer).getByRole('button', { name: 'Close' }))
  }
  // The failed row offers no way to open it at all.
  expect(screen.getAllByRole('button', { name: /^Open photo added by/ })).toHaveLength(2)
})

test('Use as the group’s cover: the group read ONCE, when the viewer first opens from the grid, on a group’s gathering; for its admin — the step naming the group and the gathering, its first click posting nothing, Not now inert, the confirm’s PUT, “{group}’s cover is set.” and the menu told', async () => {
  const mock = stubServer({
    'GET /gatherings/g-1': () => json(200, gathering({ caller_role: null, group: GROUP_REF })),
    'GET /groups/grp-1': () => json(200, group({ caller_role: 'admin' })),
    'GET /gatherings/g-1/media': () => json(200, { media: [photo(), photo({ id: 'm-5', uploader_display_name: 'Cal Test' })] }),
    'PUT /groups/grp-1/cover': () => json(200, { cover: { source: 'photo', set_at: T2 } }),
  })
  renderAt('/gatherings/g-1')
  await screen.findByRole('heading', { level: 1, name: 'The Party' })
  await new Promise((resolve) => setTimeout(resolve, 20))
  expect(requests(mock, 'GET', '/groups/grp-1')).toHaveLength(0)
  await openPhotos()
  // CK-88 (Steven's answer of 2026-11-02): the section is open on load, and
  // the group's seat waits for the viewer — still unread with the photos
  // listed, read the first time the grid's viewer opens.
  await new Promise((resolve) => setTimeout(resolve, 20))
  expect(requests(mock, 'GET', '/groups/grp-1')).toHaveLength(0)
  const viewer = await openTile(1)
  // An invitee of the gathering: no Use as cover — the group's button alone.
  expect(within(viewer).queryByRole('button', { name: 'Use as cover' })).toBeNull()
  const ask = await within(viewer).findByRole('button', { name: "Use as the group's cover" })
  fireEvent.click(ask)
  const step = within(viewer).getByRole('group', { name: GROUP_COVER_STEP })
  expect(
    within(step).getByText(
      "Everyone in The Lees will see this photo as the group's cover, including people who can't see The Party.",
    ),
  ).toBeTruthy()
  expect(requests(mock, 'PUT', /cover/)).toHaveLength(0)
  fireEvent.click(within(step).getByRole('button', { name: 'Not now' }))
  expect(within(viewer).queryByRole('group', { name: GROUP_COVER_STEP })).toBeNull()
  expect(requests(mock, 'PUT', /cover/)).toHaveLength(0)

  fireEvent.click(within(viewer).getByRole('button', { name: "Use as the group's cover" }))
  fireEvent.click(
    within(within(viewer).getByRole('group', { name: GROUP_COVER_STEP })).getByRole('button', {
      name: "Use as the group's cover",
    }),
  )
  // CK-99 rider 3: the settled line takes the possessive's apostrophe alone
  // after a final s (until CK-99 this pinned "The Lees's cover is set.").
  expect(await within(viewer).findByText("The Lees' cover is set.")).toBeTruthy()
  expect(within(viewer).getByRole('status').textContent).toBe("The Lees' cover is set.")
  expect(JSON.parse(String(requests(mock, 'PUT', '/groups/grp-1/cover')[0][1]?.body))).toEqual({ media_id: 'm-1' })
  expect(within(viewer).queryByRole('group', { name: GROUP_COVER_STEP })).toBeNull()
  expect(heard).toBe(1)
  // The gathering's own cover did not move, and nothing was re-read.
  expect(within(coverCard()).getByText('No cover photo yet')).toBeTruthy()
  expect(requests(mock, 'GET', '/gatherings/g-1')).toHaveLength(1)
  // Another photo opened: the group is not read again.
  fireEvent.click(within(viewer).getByRole('button', { name: 'Close' }))
  await openTile(2)
  expect(requests(mock, 'GET', '/groups/grp-1')).toHaveLength(1)
})

test('Use as the group’s cover is the group’s admin’s and co-admins’ alone — a member, an unknown role and a failed read get none — and a photos-only member who runs the group gets it', async () => {
  for (const [groupAnswer, detail, offered] of [
    [() => json(200, group({ caller_role: 'co_admin' })), gathering({ group: GROUP_REF }), true],
    [() => json(200, group({ caller_role: 'member' })), gathering({ group: GROUP_REF }), false],
    [() => json(200, group({ caller_role: 'owner' })), gathering({ group: GROUP_REF }), false],
    [() => json(404, { detail: 'Not found.' }), gathering({ group: GROUP_REF }), false],
    [() => json(200, group({ caller_role: 'admin' })), memoryGathering(), true],
  ] as [() => Response, ReturnType<typeof gathering>, boolean][]) {
    const mock = stubServer({
      'GET /gatherings/g-1': () => json(200, detail),
      'GET /gatherings/g-1/places': () => json(500, {}),
      'GET /groups/grp-1': groupAnswer,
      'GET /gatherings/g-1/media': () => json(200, { media: [photo()] }),
    })
    const view = renderAt('/gatherings/g-1')
    await openPhotos()
    // CK-88: the group is read when the grid's viewer opens.
    const viewer = await openTile(1)
    await waitFor(() => expect(requests(mock, 'GET', '/groups/grp-1')).toHaveLength(1))
    if (offered) {
      await within(viewer).findByRole('button', { name: "Use as the group's cover" })
    } else {
      await new Promise((resolve) => setTimeout(resolve, 10))
      expect(within(viewer).queryByRole('button', { name: "Use as the group's cover" })).toBeNull()
    }
    view.unmount()
    vi.unstubAllGlobals()
  }
})

test('a refused Use as cover, or Use as the group’s cover, reads the house line in the viewer, and nothing is re-read', async () => {
  const mock = stubServer({
    'GET /gatherings/g-1': () => json(200, gathering({ group: GROUP_REF })),
    'GET /gatherings/g-1/places': () => json(500, {}),
    'GET /groups/grp-1': () => json(200, group({ caller_role: 'admin' })),
    'GET /gatherings/g-1/media': () => json(200, { media: [photo()] }),
    'PUT /gatherings/g-1/cover': () =>
      json(409, { detail: { code: 'not_published', status: 'ready', publication_state: 'removed', message: 'this photo is not published' } }),
    'PUT /groups/grp-1/cover': () => json(422, { detail: [{ loc: ['body', 'media_id'], msg: 'not in this group', type: 'value_error', code: 'not_in_group' }] }),
  })
  renderAt('/gatherings/g-1')
  await openPhotos()
  // CK-88: the published photo by its tile; the group read as its viewer opens.
  const viewer = await openTile(1)
  await waitFor(() => expect(requests(mock, 'GET', '/groups/grp-1')).toHaveLength(1))
  const listReads = requests(mock, 'GET', /^\/gatherings\/g-1\/media/).length
  fireEvent.click(within(viewer).getByRole('button', { name: 'Use as cover' }))
  expect(await within(viewer).findByRole('alert')).toHaveProperty('textContent', 'Something went wrong. Nothing changed — try again.')
  expect(viewer.textContent).not.toMatch(/not published|not in this group/)

  fireEvent.click(await within(viewer).findByRole('button', { name: "Use as the group's cover" }))
  expect(within(viewer).queryByRole('alert')).toBeNull()
  fireEvent.click(
    within(within(viewer).getByRole('group', { name: GROUP_COVER_STEP })).getByRole('button', {
      name: "Use as the group's cover",
    }),
  )
  await waitFor(() => expect(requests(mock, 'PUT', '/groups/grp-1/cover')).toHaveLength(1))
  expect(await within(viewer).findByRole('alert')).toHaveProperty('textContent', 'Something went wrong. Nothing changed — try again.')
  expect(within(viewer).getByRole('status').textContent).toBe('')
  expect(requests(mock, 'GET', '/gatherings/g-1')).toHaveLength(1)
  expect(requests(mock, 'GET', /^\/gatherings\/g-1\/media/)).toHaveLength(listReads)
  expect(heard).toBe(0)
})
