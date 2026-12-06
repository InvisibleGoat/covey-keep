// CK-17 gathering-surface pins: the form offers no memorial since CK-108, the
// backend's 422s land inline on the right field (and unmappable ones still
// render), the empty list is a real screen, and the detail 404 is one
// undistinguishing not-found screen.
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, expect, test, vi } from 'vitest'
import { AuthContext, type AuthState, type Person } from '../auth/context'
import { wallClockToInstant } from '../lib/datetime'
import { gatheringTypeLabel } from '../lib/gatherings'
import { withEmptyChat } from '../test-support/chat'
import { GatheringDetail } from './GatheringDetail'
import { GatheringNew } from './GatheringNew'
import { Gatherings } from './Gatherings'

// A profile zone guaranteed to differ from the test runner's — the point of
// the CK-17 timezone rule is that the profile zone wins over the device zone,
// which only a mismatch can prove.
const runnerZone = Intl.DateTimeFormat().resolvedOptions().timeZone
const profileZone =
  runnerZone === 'Pacific/Kiritimati' ? 'Pacific/Honolulu' : 'Pacific/Kiritimati'

const person: Person = {
  id: 'person-1',
  display_name: 'Steven',
  email: 'steven@example.com',
  timezone: profileZone,
  account_id: 'acct-1',
  plans_offered: true,
}

const auth: AuthState = {
  status: 'signedIn',
  person,
  signIn: () => {},
  signOut: async () => {},
  updatePerson: () => {},
}

function renderWithAuth(ui: React.ReactElement, initialEntries?: string[]) {
  return render(
    <MemoryRouter initialEntries={initialEntries}>
      <AuthContext.Provider value={auth}>{ui}</AuthContext.Provider>
    </MemoryRouter>,
  )
}

afterEach(() => {
  // Vitest runs without injected globals, so testing-library's automatic
  // cleanup never registers — without this, renders accumulate across tests.
  cleanup()
  vi.unstubAllGlobals()
})

// The memorial is shelved (CK-108): nobody can make one, so the form offers
// it nowhere and draws no decedent's field; a memorial made before keeps its
// label (gathering-page.test.tsx pins it on the page).
test('the form offers no Memorial and no decedent field, and a memorial still reads Memorial', () => {
  renderWithAuth(<GatheringNew />)
  const select = screen.getByLabelText<HTMLSelectElement>(/type of gathering/i)
  // The placeholder first, while nothing is chosen, then the types.
  const options = [...select.options]
  expect(options.map((o) => o.value)).toEqual([
    '',
    'potluck',
    'hosted',
    'hosted_with_help',
    'simple',
    'wedding',
    'season',
    'church_gathering',
  ])
  expect(options.some((o) => /memorial/i.test(o.textContent ?? ''))).toBe(false)
  expect(screen.queryByLabelText(/decedent/i)).toBeNull()
  expect(gatheringTypeLabel('memorial')).toBe('Memorial')
})

test('the form states the profile zone next to the time fields', () => {
  renderWithAuth(<GatheringNew />)
  expect(
    screen.getByText(`Times in ${profileZone} — your profile time zone.`),
  ).toBeTruthy()
})

test('a 422 lands on the field it names, and times post in the profile zone', async () => {
  const fetchMock = vi.fn(() =>
    Promise.resolve(
      new Response(
        JSON.stringify({
          detail: [
            {
              loc: ['body', 'gathering_type'],
              msg: "Value error, A memorial can't be created.",
              type: 'value_error',
            },
          ],
        }),
        { status: 422 },
      ),
    ),
  )
  vi.stubGlobal('fetch', fetchMock)

  renderWithAuth(<GatheringNew />)
  fireEvent.change(screen.getByLabelText(/type of gathering/i), {
    target: { value: 'potluck' },
  })
  fireEvent.change(screen.getByLabelText(/^title$/i), { target: { value: 'Summer potluck' } })
  fireEvent.change(screen.getByLabelText(/^starts$/i), {
    target: { value: '2026-09-01T18:00' },
  })
  // The server's refusal of a memorial (CK-108) is the authority, from a tab
  // on an older bundle or anything else; it lands on the type's field.
  fireEvent.click(screen.getByRole('button', { name: /create gathering/i }))

  const error = await screen.findByText("A memorial can't be created.")
  expect(error.id).toBe('error-gathering_type')
  expect(screen.getByLabelText(/type of gathering/i).getAttribute('aria-describedby')).toBe(
    'error-gathering_type',
  )

  // The posted wall clock was interpreted in the PROFILE zone, not the
  // runner's — the zones differ, so a browser-zone conversion would not match.
  const [, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit]
  const body = JSON.parse(init.body as string) as {
    gathering_type: string
    occurrences: { starts_at: string }[]
  }
  expect(body.gathering_type).toBe('potluck')
  expect('memorial_decedent_name' in body).toBe(false)
  expect(body.occurrences[0].starts_at).toBe(wallClockToInstant('2026-09-01T18:00', profileZone))
})

test('a 422 that maps to no visible field still renders, form-level', async () => {
  vi.stubGlobal(
    'fetch',
    vi.fn(() =>
      Promise.resolve(
        new Response(
          JSON.stringify({
            detail: [{ loc: ['body', 'surprise'], msg: 'mystery failure', type: 'value_error' }],
          }),
          { status: 422 },
        ),
      ),
    ),
  )

  renderWithAuth(<GatheringNew />)
  fireEvent.change(screen.getByLabelText(/type of gathering/i), {
    target: { value: 'potluck' },
  })
  fireEvent.change(screen.getByLabelText(/^title$/i), { target: { value: 'Sunday lunch' } })
  fireEvent.change(screen.getByLabelText(/^starts$/i), {
    target: { value: '2026-09-01T12:00' },
  })
  fireEvent.click(screen.getByRole('button', { name: /create gathering/i }))

  expect(await screen.findByText('Mystery failure (surprise)')).toBeTruthy()
})

test('the empty list is a real screen with the call to action', async () => {
  vi.stubGlobal(
    'fetch',
    vi.fn(() =>
      Promise.resolve(new Response(JSON.stringify({ gatherings: [] }), { status: 200 })),
    ),
  )

  renderWithAuth(<Gatherings />)
  expect(await screen.findByText('No gatherings yet')).toBeTruthy()
  const cta = screen.getByRole('link', { name: /create your first gathering/i })
  expect(cta.getAttribute('href')).toBe('/gatherings/new')
})

test('the list renders each date from the list response alone — one request, no per-row fetches', async () => {
  // CK-20: next_occurrence rides the list item, so the CK-17 per-gathering
  // detail fetches (and their per-row degrade) are gone. The request count is
  // the pin: one gathering, one request — a second request IS the regression.
  const startsAt = wallClockToInstant('2035-01-01T18:00', profileZone)
  const fetchMock = vi.fn(() =>
    Promise.resolve(
      new Response(
        JSON.stringify({
          gatherings: [
            {
              id: 'g-1',
              gathering_type: 'potluck',
              title: 'Test Potluck',
              memorial_decedent_name: null,
              requires_approval: true,
              rsvp_list_visibility: 'INVITEES',
              publication_state: 'live',
              created_by_account_id: 'acct-1',
              host_account_id: 'acct-1',
              // The caller's role (CK-68's body field; a shape change).
              caller_role: 'host',
              // What the caller gets and the group (CK-77/CK-76's body fields; read by
              // the page since CK-80 — a shape change): the full view of a standalone
              // gathering. Without `caller_view` the page shows the photos-only view,
              // which is CK-80's gate-closed rule for a body it does not understand.
              caller_view: 'full',
              group: null,
              created_at: '2026-08-25T12:00:00+00:00',
              updated_at: null,
              next_occurrence: { id: 'occ-1', starts_at: startsAt },
              occurrence_count: 1,
            },
          ],
        }),
        { status: 200 },
      ),
    ),
  )
  vi.stubGlobal('fetch', fetchMock)

  renderWithAuth(<Gatherings />)
  await screen.findByText('Test Potluck')
  // MOVED AT CK-85, with its reason: the date is drawn in the mockup's words
  // since CK-85 — the featured card's one line, the day and the time in the
  // profile zone — where it was `formatInstant`'s medium date and time. What
  // the pin holds is unchanged: the date comes from the list item alone, in
  // one request.
  // MOVED AT CK-87, with its reason: the line keeps its day and its time
  // whole on the card, each in an element that does not wrap (Steven's
  // rider), so the line's text spans three nodes and a plain text matcher,
  // which reads one element's own text, no longer finds it. The line is read
  // whole — the paragraph's text — and is the same line, character for
  // character.
  expect(
    screen.getByText(
      (_, element) =>
        element?.tagName === 'P' && element.textContent === 'Not in a group · Potluck · Mon, Jan 1 · 6:00 PM',
    ),
  ).toBeTruthy()
  expect(fetchMock).toHaveBeenCalledTimes(1)
})

// ---- CK-80: the list knows groups and the photos-only view ----

function listItem(over: Record<string, unknown> = {}) {
  return {
    id: 'g-1',
    gathering_type: 'potluck',
    title: 'Test Potluck',
    memorial_decedent_name: null,
    requires_approval: false,
    requires_approval_override: null,
    rsvp_list_visibility: 'INVITEES',
    publication_state: 'live',
    created_by_account_id: 'acct-1',
    host_account_id: 'acct-1',
    caller_role: 'host',
    caller_view: 'full',
    group: null,
    created_at: '2026-08-25T12:00:00+00:00',
    updated_at: null,
    next_occurrence: { id: 'occ-1', starts_at: wallClockToInstant('2035-01-01T18:00', profileZone) },
    occurrence_count: 1,
    ...over,
  }
}

test('a group’s gathering carries its group’s name, and a photos-only item reads "You can see its photos" in place of the date', async () => {
  vi.stubGlobal(
    'fetch',
    vi.fn(() =>
      Promise.resolve(
        new Response(
          JSON.stringify({
            gatherings: [
              listItem({ id: 'g-1', title: 'Sunday Dinner', group: { id: 'grp-1', name: 'The Lees' } }),
              listItem({
                id: 'g-2',
                title: 'The Party',
                group: { id: 'grp-1', name: 'The Lees' },
                caller_role: null,
                caller_view: 'memory',
                rsvp_list_visibility: null,
                next_occurrence: null,
                occurrence_count: null,
              }),
              listItem({ id: 'g-3', title: 'Book Club' }),
            ],
          }),
          { status: 200 },
        ),
      ),
    ),
  )
  renderWithAuth(<Gatherings />)
  await screen.findByText('Sunday Dinner')
  // MOVED AT CK-85, with its reason: until CK-85 each row had one line — the
  // type, the date and the group's name. The cards take the mockup's words:
  // the group — or *Not in a group* — and the type, then the date, or *You
  // can see its photos* in its place; the featured card has the one line.
  // What it always held still holds: a group's gathering names its group,
  // and a photos-only item names no date.
  const linesOf = (title: string) =>
    [...(screen.getByRole('link', { name: title }).closest('article')?.querySelectorAll('p') ?? [])].map(
      (line) => line.textContent,
    )
  expect(linesOf('Sunday Dinner')).toEqual(['The Lees · Potluck · Mon, Jan 1 · 6:00 PM'])
  expect(linesOf('The Party')).toEqual(['The Lees · Potluck', 'You can see its photos'])
  expect(linesOf('Book Club')).toEqual(['Not in a group · Potluck', 'Mon, Jan 1 · 6:00 PM'])
})

test('the empty state says what the list holds — gatherings you start or are invited to — and never "keep"', async () => {
  vi.stubGlobal(
    'fetch',
    vi.fn(() => Promise.resolve(new Response(JSON.stringify({ gatherings: [] }), { status: 200 }))),
  )
  renderWithAuth(<Gatherings />)
  expect(await screen.findByText('Gatherings you start or are invited to will be listed here.')).toBeTruthy()
  // MOVED AT CK-80, with its reason: the CK-17 sentence "The gatherings you
  // keep will live here — every one you create or choose to hold on to." was
  // false from CK-77 — keeping lets no one in — and is pinned ABSENT now.
  expect(document.body.textContent).not.toMatch(/keep|hold on to/i)
})

test('a failed read says so and Try again re-reads once per press, through the loading state, until the list renders', async () => {
  let fail = true
  const fetchMock = vi.fn(() =>
    Promise.resolve(
      fail
        ? new Response('{}', { status: 500 })
        : new Response(JSON.stringify({ gatherings: [listItem()] }), { status: 200 }),
    ),
  )
  vi.stubGlobal('fetch', fetchMock)
  renderWithAuth(<Gatherings />)
  const line = await screen.findByText('Something went wrong loading your gatherings.')
  expect(line.getAttribute('role')).toBe('alert')
  // MOVED AT CK-80, with its reason: the sentence lost its "Try again." —
  // there was nothing to press — and the button carries it (CK-74.1's idiom).
  expect(document.body.textContent).not.toContain('Try again.')
  fireEvent.click(screen.getByRole('button', { name: 'Try again' }))
  await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(2))
  await screen.findByText('Something went wrong loading your gatherings.')
  fail = false
  fireEvent.click(screen.getByRole('button', { name: 'Try again' }))
  await screen.findByText('Test Potluck')
  expect(fetchMock).toHaveBeenCalledTimes(3)
})

// ---- CK-18: the editing surface on /gatherings/:id ----

function json(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), { status })
}

const startsInstant = wallClockToInstant('2026-09-01T18:00', profileZone)

function detailBody(over: Record<string, unknown> = {}) {
  // The caller's role (CK-68's body field; the page reads it since CK-69 —
  // added to this fixture then, a shape change): 'host' where the host's
  // account is the signed-in one (acct-1), null where it is not. An
  // override may still set it explicitly (the co-host case).
  const hostAccountId = 'host_account_id' in over ? over.host_account_id : 'acct-1'
  return {
    id: 'g-1',
    gathering_type: 'potluck',
    title: 'Test Potluck',
    memorial_decedent_name: null,
    requires_approval: true,
    // The host's own setting (CK-41's body field; the switch reads it since
    // CK-44 — added to this fixture then, a shape change only).
    requires_approval_override: null,
    rsvp_list_visibility: 'INVITEES',
    publication_state: 'live',
    created_by_account_id: 'acct-1',
    host_account_id: 'acct-1',
    caller_role: hostAccountId === 'acct-1' ? 'host' : null,
    // What the caller gets and the group (CK-77/CK-76's body fields; read by
    // the page since CK-80 — a shape change): the full view of a standalone
    // gathering. Without `caller_view` the page shows the photos-only view,
    // which is CK-80's gate-closed rule for a body it does not understand.
    caller_view: 'full',
    group: null,
    created_at: '2026-08-25T12:00:00+00:00',
    updated_at: null,
    occurrences: [
      {
        id: 'occ-1',
        gathering_id: 'g-1',
        starts_at: startsInstant,
        ends_at: null,
        location: null,
        map_url: null,
      },
    ],
    ...over,
  }
}

interface StubRoute {
  method: string
  path: string
  response: () => Response
}

function stubFetchRoutes(routes: StubRoute[]) {
  const mock = vi.fn((url: string, init?: RequestInit) => {
    const method = init?.method ?? 'GET'
    const route = routes.find((r) => r.method === method && String(url).endsWith(r.path))
    if (!route) throw new Error(`no stub for ${method} ${String(url)}`)
    return Promise.resolve(route.response())
  })
  vi.stubGlobal('fetch', withEmptyChat(mock))
  return mock
}

function renderDetail() {
  return renderWithAuth(
    <Routes>
      <Route path="/gatherings/:id" element={<GatheringDetail />} />
    </Routes>,
    ['/gatherings/g-1'],
  )
}

const seasonCap422 = () =>
  json(422, {
    detail: [
      {
        loc: ['body', 'starts_at'],
        msg: "Value error, a season's occurrences must all fall within one year of its earliest date — this would make the span 413 days",
        type: 'value_error',
      },
    ],
  })

test('a non-admin viewer sees the read-only page with no edit controls at all', async () => {
  // host_account_id null is the claimable state — nobody is host, and the
  // body's `caller_role` is null, so no edit affordance renders. (Until
  // CK-69 the gate was the caller's account_id against the host fact,
  // CK-20; since CK-69 the body's role decides — the fixture derives the
  // same null from the same claimable state.)
  stubFetchRoutes([
    { method: 'GET', path: '/gatherings/g-1', response: () => json(200, detailBody({ host_account_id: null })) },
  ])
  renderDetail()
  await screen.findByText('Test Potluck')
  expect(screen.queryByRole('button', { name: /edit gathering/i })).toBeNull()
  expect(screen.queryByRole('button', { name: /edit this date/i })).toBeNull()
  expect(screen.queryByRole('button', { name: /remove this date/i })).toBeNull()
  expect(screen.queryByRole('button', { name: /add another date/i })).toBeNull()
})

test("a gathering hosted by someone ELSE, where the caller holds no role, renders no edit controls — caller_role null gates closed", async () => {
  // (Retitled at CK-69, its reason: this was "the caller's account is
  // compared, not just non-null" — the case CK-18's interim not-null gate
  // could not express. Since CK-69 nothing on the page compares account
  // ids: the body's `caller_role` — null here, an invitee's — is what gates
  // closed, and routes/co-hosts.test.tsx's role matrix proves it decides,
  // with the account ids deliberately disagreeing. The assertions are
  // byte-identical.)
  stubFetchRoutes([
    { method: 'GET', path: '/gatherings/g-1', response: () => json(200, detailBody({ host_account_id: 'acct-2' })) },
  ])
  renderDetail()
  await screen.findByText('Test Potluck')
  expect(screen.queryByRole('button', { name: /edit gathering/i })).toBeNull()
  expect(screen.queryByRole('button', { name: /edit this date/i })).toBeNull()
  expect(screen.queryByRole('button', { name: /remove this date/i })).toBeNull()
  expect(screen.queryByRole('button', { name: /add another date/i })).toBeNull()
})

test('the edit form carries the decedent field for a memorial only, with the constraint stated', async () => {
  stubFetchRoutes([
    {
      method: 'GET',
      path: '/gatherings/g-1',
      response: () =>
        json(200, detailBody({ gathering_type: 'memorial', memorial_decedent_name: 'Granddad' })),
    },
  ])
  const memorial = renderDetail()
  fireEvent.click(await screen.findByRole('button', { name: /edit gathering/i }))
  expect(screen.getByLabelText(/decedent/i)).toBeTruthy()
  // The null-is-not-provided constraint is labeled, never faked as clearable.
  expect(screen.getByText('The name can be corrected, not removed.')).toBeTruthy()
  memorial.unmount()
  vi.unstubAllGlobals()

  stubFetchRoutes([
    { method: 'GET', path: '/gatherings/g-1', response: () => json(200, detailBody()) },
  ])
  renderDetail()
  fireEvent.click(await screen.findByRole('button', { name: /edit gathering/i }))
  expect(screen.queryByLabelText(/decedent/i)).toBeNull()
})

test('save stays disabled until something changes, and a no-op edit sends no PATCH', async () => {
  const mock = stubFetchRoutes([
    { method: 'GET', path: '/gatherings/g-1', response: () => json(200, detailBody()) },
  ])
  renderDetail()
  fireEvent.click(await screen.findByRole('button', { name: /edit gathering/i }))
  const save = screen.getByRole('button', { name: /^save$/i }) as HTMLButtonElement
  expect(save.disabled).toBe(true)
  fireEvent.change(screen.getByLabelText(/^title$/i), { target: { value: 'Renamed Potluck' } })
  expect(save.disabled).toBe(false)
  fireEvent.change(screen.getByLabelText(/^title$/i), { target: { value: 'Test Potluck' } })
  expect(save.disabled).toBe(true)
  const patches = mock.mock.calls.filter(
    ([, init]) => (init as RequestInit | undefined)?.method === 'PATCH',
  )
  expect(patches).toHaveLength(0)
})

test('the nothing-to-update 422 still renders if it ever arrives', async () => {
  stubFetchRoutes([
    { method: 'GET', path: '/gatherings/g-1', response: () => json(200, detailBody()) },
    {
      method: 'PATCH',
      path: '/gatherings/g-1',
      response: () =>
        json(422, {
          detail: [
            {
              loc: ['body'],
              msg: 'Value error, nothing to update — provide title and/or memorial_decedent_name',
              type: 'value_error',
            },
          ],
        }),
    },
  ])
  renderDetail()
  fireEvent.click(await screen.findByRole('button', { name: /edit gathering/i }))
  fireEvent.change(screen.getByLabelText(/^title$/i), { target: { value: 'Renamed Potluck' } })
  fireEvent.click(screen.getByRole('button', { name: /^save$/i }))
  const message = await screen.findByText(
    'Nothing to update — provide title and/or memorial_decedent_name',
  )
  // The no-op guard is client-side UX, but the server's answer still renders
  // (with the CK-18 error affordance) rather than leaving a dead button.
  expect(message.getAttribute('role')).toBe('alert')
})

test("the season cap at occurrence-add lands on the add form's starts field", async () => {
  stubFetchRoutes([
    { method: 'GET', path: '/gatherings/g-1', response: () => json(200, detailBody({ gathering_type: 'season' })) },
    { method: 'POST', path: '/gatherings/g-1/occurrences', response: seasonCap422 },
  ])
  renderDetail()
  fireEvent.click(await screen.findByRole('button', { name: /add another date/i }))
  fireEvent.change(screen.getByLabelText(/^starts$/i), { target: { value: '2027-10-18T10:00' } })
  fireEvent.click(screen.getByRole('button', { name: /add this date/i }))
  const error = await screen.findByText(/would make the span 413 days/)
  expect(error.id).toBe('error-starts_at')
  expect(screen.getByLabelText(/^starts$/i).getAttribute('aria-describedby')).toBe(
    'error-starts_at',
  )
})

test("the season cap at a date move lands on that date's starts field", async () => {
  stubFetchRoutes([
    { method: 'GET', path: '/gatherings/g-1', response: () => json(200, detailBody({ gathering_type: 'season' })) },
    { method: 'PATCH', path: '/occurrences/occ-1', response: seasonCap422 },
  ])
  renderDetail()
  fireEvent.click(await screen.findByRole('button', { name: /edit this date/i }))
  const starts = screen.getByLabelText(/^starts$/i)
  fireEvent.change(starts, { target: { value: '2027-10-18T10:00' } })
  fireEvent.click(screen.getByRole('button', { name: /^save$/i }))
  const error = await screen.findByText(/would make the span 413 days/)
  expect(error.id).toBe('error-occ-1-starts_at')
  expect(starts.getAttribute('aria-describedby')).toBe('error-occ-1-starts_at')
})

test('the last-occurrence refusal renders beside the remove control, with the error affordance', async () => {
  stubFetchRoutes([
    { method: 'GET', path: '/gatherings/g-1', response: () => json(200, detailBody()) },
    {
      method: 'DELETE',
      path: '/occurrences/occ-1',
      response: () =>
        json(422, {
          detail: [
            {
              loc: ['path', 'occurrence_id'],
              msg: 'a gathering keeps at least one occurrence',
              type: 'value_error',
            },
          ],
        }),
    },
  ])
  renderDetail()
  const remove = await screen.findByRole('button', { name: /remove this date/i })
  fireEvent.click(remove)
  const error = await screen.findByText('A gathering keeps at least one occurrence')
  expect(error.id).toBe('error-occ-1-occurrence_id')
  expect(remove.getAttribute('aria-describedby')).toBe('error-occ-1-occurrence_id')
  expect(error.getAttribute('role')).toBe('alert')
  expect(error.className).toContain('form-error')
  // The OTHER refusal's affordance never appears here: a last-occurrence 422
  // is not confirmable, and no flag can make it so (CK-30).
  expect(screen.queryByRole('button', { name: /remove it anyway/i })).toBeNull()
})

test('a date with answers refuses once with the count, and "Remove it anyway" carries the confirmation', async () => {
  // The two refusals are machine-distinguished (CK-30): this one is a 409
  // with the confirmation_required marker and the count, and the retry —
  // a second, deliberate click — carries ?confirm=true.
  const mock = stubFetchRoutes([
    { method: 'GET', path: '/gatherings/g-1', response: () => json(200, detailBody()) },
    {
      method: 'DELETE',
      path: '/occurrences/occ-1?confirm=true',
      response: () => new Response(null, { status: 204 }),
    },
    {
      method: 'DELETE',
      path: '/occurrences/occ-1',
      response: () =>
        json(409, {
          detail: {
            code: 'confirmation_required',
            rsvp_count: 3,
            message:
              '3 people have answered for this date; removing it discards their answers — repeat the request with confirm=true to proceed',
          },
        }),
    },
  ])
  renderDetail()
  fireEvent.click(await screen.findByRole('button', { name: /remove this date/i }))

  // The warning states the human consequence — people, not rows.
  const warning = await screen.findByText(
    '3 people have answered for this date. Removing it discards their answers.',
  )
  // Moved at CK-96: the sentence labels the step, which takes focus, so it
  // is read once there and is no alert (it was read twice).
  expect(warning.getAttribute('role')).toBeNull()
  expect(screen.getByRole('group', { name: /^⚠? ?3 people have answered for this date\. Removing it discards their answers\.$/ })).toBeTruthy()

  // Backing out clears the warning and sends nothing.
  fireEvent.click(screen.getByRole('button', { name: /don't remove it/i }))
  expect(screen.queryByText(/answered for this date/)).toBeNull()
  expect(
    mock.mock.calls.filter(
      ([, init]) => (init as RequestInit | undefined)?.method === 'DELETE',
    ),
  ).toHaveLength(1)

  // Asking again re-arms the warning; confirming carries ?confirm=true and
  // the page re-fetches from the server.
  fireEvent.click(screen.getByRole('button', { name: /remove this date/i }))
  await screen.findByText(/3 people have answered for this date/)
  fireEvent.click(screen.getByRole('button', { name: /remove it anyway/i }))
  await waitFor(() => {
    const deletes = mock.mock.calls.filter(
      ([, init]) => (init as RequestInit | undefined)?.method === 'DELETE',
    )
    expect(deletes).toHaveLength(3)
    expect(String(deletes[2]![0])).toContain('/occurrences/occ-1?confirm=true')
  })
  await waitFor(() => expect(screen.queryByText(/answered for this date/)).toBeNull())
})

test('a date with no answers is removed without a confirmation step', async () => {
  // The warning appears only when there is something to warn about — the
  // server deletes an unanswered date outright, and the control stays the
  // single click it has been since CK-18.
  const mock = stubFetchRoutes([
    { method: 'GET', path: '/gatherings/g-1', response: () => json(200, detailBody()) },
    {
      method: 'DELETE',
      path: '/occurrences/occ-1',
      response: () => new Response(null, { status: 204 }),
    },
  ])
  renderDetail()
  fireEvent.click(await screen.findByRole('button', { name: /remove this date/i }))
  // One unconfirmed DELETE, a re-fetch, and never a warning.
  await waitFor(() => {
    const gets = mock.mock.calls.filter(
      ([, init]) => ((init as RequestInit | undefined)?.method ?? 'GET') === 'GET',
    )
    expect(gets).toHaveLength(2)
  })
  const deletes = mock.mock.calls.filter(
    ([, init]) => (init as RequestInit | undefined)?.method === 'DELETE',
  )
  expect(deletes).toHaveLength(1)
  expect(String(deletes[0]![0])).not.toContain('confirm')
  expect(screen.queryByText(/answered for this date/)).toBeNull()
})

test('a successful save re-renders from the server, not from local form state', async () => {
  let title = 'Test Potluck'
  const mock = vi.fn((url: string, init?: RequestInit) => {
    const method = init?.method ?? 'GET'
    if (method === 'GET') return Promise.resolve(json(200, detailBody({ title })))
    if (method === 'PATCH') {
      title = 'Sunday Potluck (server-normalized)'
      const { occurrences: _occurrences, ...body } = detailBody({ title })
      return Promise.resolve(json(200, body))
    }
    throw new Error(`no stub for ${method} ${String(url)}`)
  })
  vi.stubGlobal('fetch', withEmptyChat(mock))
  renderDetail()
  fireEvent.click(await screen.findByRole('button', { name: /edit gathering/i }))
  fireEvent.change(screen.getByLabelText(/^title$/i), { target: { value: 'Sunday Potluck' } })
  fireEvent.click(screen.getByRole('button', { name: /^save$/i }))
  // The heading shows what the SERVER holds — proof of a fresh GET rather
  // than trust in the submitted form value (optimistic-free, CK-18).
  await screen.findByRole('heading', { name: 'Sunday Potluck (server-normalized)' })
  // CK-88: the Photos section reads its list on load now, so the pin counts
  // the gathering's own GETs — the first read and the fresh one after the save.
  const gets = mock.mock.calls.filter(
    ([url, init]) =>
      ((init as RequestInit | undefined)?.method ?? 'GET') === 'GET' && String(url).endsWith('/gatherings/g-1'),
  )
  expect(gets).toHaveLength(2)
})

test('the season cap at create lands on the occurrences control, with the error affordance', async () => {
  vi.stubGlobal(
    'fetch',
    vi.fn(() =>
      Promise.resolve(
        json(422, {
          detail: [
            {
              loc: ['body', 'occurrences'],
              msg: "Value error, a season's occurrences must all fall within one year of its earliest date — this would make the span 413 days",
              type: 'value_error',
            },
          ],
        }),
      ),
    ),
  )
  renderWithAuth(<GatheringNew />)
  fireEvent.change(screen.getByLabelText(/type of gathering/i), { target: { value: 'season' } })
  fireEvent.change(screen.getByLabelText(/^title$/i), { target: { value: 'Fall ball' } })
  fireEvent.change(screen.getByLabelText(/^starts$/i), { target: { value: '2026-08-31T10:00' } })
  fireEvent.click(screen.getByRole('button', { name: /create gathering/i }))
  const error = await screen.findByText(/would make the span 413 days/)
  expect(error.id).toBe('error-occurrences')
  expect(error.getAttribute('role')).toBe('alert')
  expect(error.className).toContain('form-error')
})

// ---- CK-21: the map-link render guard ----

function detailWithMapUrl(mapUrl: string) {
  return detailBody({
    occurrences: [
      {
        id: 'occ-1',
        gathering_id: 'g-1',
        starts_at: startsInstant,
        ends_at: null,
        location: null,
        map_url: mapUrl,
      },
    ],
  })
}

test('a stored javascript: map link renders as text with NO anchor element', async () => {
  stubFetchRoutes([
    {
      method: 'GET',
      path: '/gatherings/g-1',
      response: () => json(200, detailWithMapUrl('javascript:alert(1)')),
    },
  ])
  const { container } = renderDetail()
  await screen.findByText('Test Potluck')
  // The stored value is visible — a silently vanished field is its own bug —
  // but it is text, never a link: assert the ABSENCE of the anchor, not just
  // the presence of the text. MOVED AT CK-103: the crumb was the only anchor
  // on the page; the chat's three — its pill, Open chat and the box — are
  // router links beside it. MOVED AT CK-106: two, the slim card having no box.
  expect(screen.getByText('javascript:alert(1)')).toBeTruthy()
  expect(screen.queryByRole('link', { name: 'Map' })).toBeNull()
  const anchors = Array.from(container.querySelectorAll('a'))
  expect(anchors.map((a) => a.getAttribute('href'))).toEqual([
    '/gatherings',
    '/gatherings/g-1/chat',
    '/gatherings/g-1/chat',
  ])
})

test('a valid https map link still renders as a new-tab link', async () => {
  stubFetchRoutes([
    {
      method: 'GET',
      path: '/gatherings/g-1',
      response: () => json(200, detailWithMapUrl('https://maps.example.com/park')),
    },
  ])
  renderDetail()
  const link = await screen.findByRole('link', { name: 'Map' })
  expect(link.getAttribute('href')).toBe('https://maps.example.com/park')
  expect(link.getAttribute('target')).toBe('_blank')
  expect(link.getAttribute('rel')).toBe('noreferrer')
})

// ---- CK-22: blanking an optional occurrence field clears it ----

const endsInstant = wallClockToInstant('2026-09-01T21:00', profileZone)

function fullOccurrence(over: Record<string, unknown> = {}) {
  return {
    id: 'occ-1',
    gathering_id: 'g-1',
    starts_at: startsInstant,
    ends_at: endsInstant,
    location: 'the park',
    map_url: 'https://maps.example.com/park',
    ...over,
  }
}

test('blanking a saved location sends an explicit null — and the untouched fields stay out of the patch', async () => {
  // The absent-means-leave-alone half is the one a merge-patch bug breaks
  // silently: the body must be EXACTLY { location: null }, with the map link
  // and end time never sent at all.
  let cleared = false
  const mock = vi.fn((url: string, init?: RequestInit) => {
    const method = init?.method ?? 'GET'
    if (method === 'GET') {
      return Promise.resolve(
        json(200, detailBody({ occurrences: [fullOccurrence(cleared ? { location: null } : {})] })),
      )
    }
    if (method === 'PATCH') {
      cleared = true
      return Promise.resolve(json(200, fullOccurrence({ location: null })))
    }
    throw new Error(`no stub for ${method} ${String(url)}`)
  })
  vi.stubGlobal('fetch', withEmptyChat(mock))
  renderDetail()
  fireEvent.click(await screen.findByRole('button', { name: /edit this date/i }))
  const save = screen.getByRole('button', { name: /^save$/i }) as HTMLButtonElement
  expect(save.disabled).toBe(true)
  // "Had a saved value, now blank" is a real change: Save enables.
  fireEvent.change(screen.getByLabelText(/^location/i), { target: { value: '' } })
  expect(save.disabled).toBe(false)
  fireEvent.click(save)
  // The re-fetched detail shows the location gone and the map link untouched.
  await waitFor(() => expect(screen.queryByText('the park')).toBeNull())
  expect(screen.getByRole('link', { name: 'Map' })).toBeTruthy()
  const patchCall = mock.mock.calls.find(
    ([, init]) => (init as RequestInit | undefined)?.method === 'PATCH',
  )
  const body = JSON.parse((patchCall![1] as RequestInit).body as string)
  expect(body).toEqual({ location: null })
})

test('clearing the end time and the map link sends explicit nulls for both', async () => {
  const mock = stubFetchRoutes([
    {
      method: 'GET',
      path: '/gatherings/g-1',
      response: () => json(200, detailBody({ occurrences: [fullOccurrence()] })),
    },
    {
      method: 'PATCH',
      path: '/occurrences/occ-1',
      response: () => json(200, fullOccurrence({ ends_at: null, map_url: null })),
    },
  ])
  renderDetail()
  fireEvent.click(await screen.findByRole('button', { name: /edit this date/i }))
  fireEvent.change(screen.getByLabelText(/^ends/i), { target: { value: '' } })
  fireEvent.change(screen.getByLabelText(/^map link/i), { target: { value: '' } })
  fireEvent.click(screen.getByRole('button', { name: /^save$/i }))
  // The editor closes on success and the detail re-fetches.
  await screen.findByRole('button', { name: /edit this date/i })
  const patchCall = mock.mock.calls.find(
    ([, init]) => (init as RequestInit | undefined)?.method === 'PATCH',
  )
  const body = JSON.parse((patchCall![1] as RequestInit).body as string)
  expect(body).toEqual({ ends_at: null, map_url: null })
})

test('a field that was already empty and is still empty is omitted — no null, no PATCH', async () => {
  // Sending null for an already-null field would be a no-op write that
  // muddies what null means; empty → empty is simply not a change.
  const mock = stubFetchRoutes([
    { method: 'GET', path: '/gatherings/g-1', response: () => json(200, detailBody()) },
  ])
  renderDetail()
  fireEvent.click(await screen.findByRole('button', { name: /edit this date/i }))
  const save = screen.getByRole('button', { name: /^save$/i }) as HTMLButtonElement
  const location = screen.getByLabelText(/^location/i)
  fireEvent.change(location, { target: { value: 'somewhere' } })
  expect(save.disabled).toBe(false)
  fireEvent.change(location, { target: { value: '' } })
  expect(save.disabled).toBe(true)
  const patches = mock.mock.calls.filter(
    ([, init]) => (init as RequestInit | undefined)?.method === 'PATCH',
  )
  expect(patches).toHaveLength(0)
})

test('a whitespace-only entry goes out as typed and the blank-rejection 422 renders — blank is never a clear', async () => {
  const mock = stubFetchRoutes([
    { method: 'GET', path: '/gatherings/g-1', response: () => json(200, detailBody()) },
    {
      method: 'PATCH',
      path: '/occurrences/occ-1',
      response: () =>
        json(422, {
          detail: [
            {
              loc: ['body', 'location'],
              msg: 'Value error, location cannot be empty — leave it out instead',
              type: 'value_error',
            },
          ],
        }),
    },
  ])
  renderDetail()
  fireEvent.click(await screen.findByRole('button', { name: /edit this date/i }))
  fireEvent.change(screen.getByLabelText(/^location/i), { target: { value: '   ' } })
  fireEvent.click(screen.getByRole('button', { name: /^save$/i }))
  const error = await screen.findByText(/location cannot be empty/i)
  expect(error.id).toBe('error-occ-1-location')
  const patchCall = mock.mock.calls.find(
    ([, init]) => (init as RequestInit | undefined)?.method === 'PATCH',
  )
  const body = JSON.parse((patchCall![1] as RequestInit).body as string)
  expect(body).toEqual({ location: '   ' })
})

test('a detail 404 renders the one not-found screen', async () => {
  vi.stubGlobal(
    'fetch',
    vi.fn(() =>
      Promise.resolve(
        new Response(JSON.stringify({ detail: 'No such gathering.' }), { status: 404 }),
      ),
    ),
  )

  renderWithAuth(
    <Routes>
      <Route path="/gatherings/:id" element={<GatheringDetail />} />
    </Routes>,
    ['/gatherings/00000000-0000-0000-0000-000000000000'],
  )
  expect(await screen.findByText('Nothing here')).toBeTruthy()
  expect(screen.getByText("There's no gathering to show at this address.")).toBeTruthy()
})

// ---- CK-44: the host's switch on the edit surface ----

// §5's accuracy statement, verbatim (consent-gate-defaults 2.3.0; the
// strand rule's clause in its second sentence).
const REVIEW_OFF_STATEMENT =
  "Turning this off means photos are published as soon as they're ready — everyone in this gathering can see them, and nobody looks at them first. Photos already waiting still need your decision, and “Awaiting your review” stays until they get it."

// A detail stub whose PATCH records what was sent and answers with the
// server's view after the write (the switch's two states).
function switchStub(saved: Record<string, unknown>, after: Record<string, unknown>) {
  const sent: { body: unknown } = { body: null }
  const mock = vi.fn((url: string, init?: RequestInit) => {
    const method = init?.method ?? 'GET'
    if (method === 'GET') return Promise.resolve(json(200, detailBody(saved)))
    if (method === 'PATCH') {
      sent.body = JSON.parse(init!.body as string)
      const { occurrences: _occurrences, ...body } = detailBody(after)
      return Promise.resolve(json(200, body))
    }
    throw new Error(`no stub for ${method} ${String(url)}`)
  })
  vi.stubGlobal('fetch', withEmptyChat(mock))
  return sent
}

const switchBox = () =>
  screen.getByLabelText(/review photos before they're published/i) as HTMLInputElement

test("the host's switch is in the edit form, off when nobody has decided, and turning it on sends exactly the override — with no statement on that path", async () => {
  const sent = switchStub(
    { requires_approval: false, requires_approval_override: null },
    { requires_approval: true, requires_approval_override: true },
  )
  renderDetail()
  fireEvent.click(await screen.findByRole('button', { name: /edit gathering/i }))
  const box = switchBox()
  expect(box.checked).toBe(false)
  expect(box.disabled).toBe(false)
  const save = screen.getByRole('button', { name: /^save$/i }) as HTMLButtonElement
  expect(save.disabled).toBe(true)
  expect(screen.queryByText(REVIEW_OFF_STATEMENT)).toBeNull()

  fireEvent.click(box)
  expect(box.checked).toBe(true)
  expect(save.disabled).toBe(false)
  // Turning it on needs no justification and gets none — no statement, no
  // lecture, nothing about what "off" would mean.
  expect(screen.queryByText(REVIEW_OFF_STATEMENT)).toBeNull()
  expect(screen.queryByText(/nobody looks at them/i)).toBeNull()

  fireEvent.click(save)
  await waitFor(() => {
    expect(sent.body).not.toBeNull()
  })
  // `true`, and nothing else in the body: the other fields are untouched.
  expect(sent.body).toEqual({ requires_approval_override: true })
})

test('turning review off shows the accuracy statement verbatim — plain, no warning styling, no block — and sends an explicit null, never false', async () => {
  const sent = switchStub(
    { requires_approval: true, requires_approval_override: true },
    { requires_approval: false, requires_approval_override: null },
  )
  renderDetail()
  fireEvent.click(await screen.findByRole('button', { name: /edit gathering/i }))
  const box = switchBox()
  expect(box.checked).toBe(true)
  // Review is on and untouched: no statement.
  expect(screen.queryByText(REVIEW_OFF_STATEMENT)).toBeNull()

  fireEvent.click(box)
  expect(box.checked).toBe(false)
  const statement = screen.getByText(REVIEW_OFF_STATEMENT)
  // A plain statement: a hint, not an alert, not a warning, no confirmation
  // control, and the save is not blocked by it.
  expect(statement.className).toBe('field-hint')
  expect(statement.getAttribute('role')).toBeNull()
  expect(screen.queryByRole('alert')).toBeNull()
  expect(screen.queryByRole('button', { name: /anyway|confirm|sure|keep review/i })).toBeNull()
  expect((screen.getByRole('button', { name: /^save$/i }) as HTMLButtonElement).disabled).toBe(false)
  // It belongs to the turning-off path: re-checking withdraws it.
  fireEvent.click(box)
  expect(screen.queryByText(REVIEW_OFF_STATEMENT)).toBeNull()
  fireEvent.click(box)
  expect(screen.getByText(REVIEW_OFF_STATEMENT)).toBeTruthy()
  // Nothing on the form — either path — claims the gathering becomes safe,
  // reviewed, screened or verified; a gathering that resolves open is
  // unreviewed, and the statement says so in plain words.
  const form = screen.getByRole('form', { name: /edit gathering/i })
  expect(form.textContent).not.toMatch(/\bsafe\b|screen|verif|reviewed|approv/i)
  expect(form.textContent).toContain('nobody looks at them first')

  fireEvent.click(screen.getByRole('button', { name: /^save$/i }))
  await waitFor(() => {
    expect(sent.body).not.toBeNull()
  })
  // Off is inherit: an EXPLICIT null (the CK-22 clearing rule), never false.
  expect(sent.body).toEqual({ requires_approval_override: null })
  expect(JSON.stringify(sent.body)).toBe('{"requires_approval_override":null}')
})

test('the switch renders for nobody but the host: a member of a gathering under review sees no switch, no statement and no review vocabulary', async () => {
  stubFetchRoutes([
    {
      method: 'GET',
      path: '/gatherings/g-1',
      response: () =>
        json(200, detailBody({ host_account_id: 'acct-2', requires_approval: true, requires_approval_override: true })),
    },
  ])
  renderDetail()
  await screen.findByText('Test Potluck')
  expect(screen.queryByRole('button', { name: /edit gathering/i })).toBeNull()
  expect(screen.queryByLabelText(/review photos/i)).toBeNull()
  expect(screen.queryByText(REVIEW_OFF_STATEMENT)).toBeNull()
  expect(document.body.textContent).not.toMatch(/nobody looks|publish|declin|waiting for/i)
})
