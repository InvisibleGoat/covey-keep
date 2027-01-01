// CK-79, and CK-119.2 (Steven, 2027-01-01: look first, then join) —
// /groups/join, the group link's landing. The value under test: the fragment
// is consumed once, stripped and parked, and picked back up on the return leg.
// Signed out, the preview names the group and Sign in parks this address.
// Signed in, the link is OPENED, which asks nothing, and the holder lands on
// Groups, where its card waits (routes/waiting-invitations.test.tsx); a member
// lands on the group. Every dead token has its own screen, and the parked token
// is cleared at every terminal outcome.
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import { afterEach, expect, test, vi } from 'vitest'
import { AuthContext, type AuthState, type Person } from '../auth/context'
import { readGroupLinkToken, storeGroupLinkToken } from '../lib/groupJoining'
import { RETURN_PATH_KEY } from '../lib/returnPath'
import { GroupJoin } from './GroupJoin'
import joinSource from './GroupJoin.tsx?raw'
import acceptSource from './GroupInvitationAccept.tsx?raw'
import detailSource from './GroupDetail.tsx?raw'
// Joining's sections live on the People page since CK-86.
import peopleSource from './GroupPeople.tsx?raw'
import callbackSource from './AuthCallback.tsx?raw'
import invitationSource from './InvitationAccept.tsx?raw'
import guardSource from '../components/RequireAuth.tsx?raw'
import providerSource from '../auth/AuthContext.tsx?raw'
import contextSource from '../auth/context.ts?raw'
import returnPathSource from '../lib/returnPath.ts?raw'
import joiningSource from '../lib/groupJoining.ts?raw'
import appSource from '../App.tsx?raw'

const person: Person = {
  id: 'person-bea',
  display_name: 'Bea',
  email: 'bea@example.com',
  timezone: 'America/Chicago',
  account_id: 'acct-bea',
  plans_offered: true,
}

const signedIn: AuthState = {
  status: 'signedIn',
  person,
  signIn: () => {},
  signOut: async () => {},
  updatePerson: () => {},
}

const signedOut: AuthState = { ...signedIn, status: 'signedOut', person: null }

// The screen's copy, as rendered literals.
const SIGNED_OUT_LINE =
  'Sign in, or create your account, to see more. Nothing is sent until you ask to join, and an admin or co-admin approves each request.'
const INVITED = "You're invited to join The Lees"
const FORBIDDEN = /\bsafe|secure|private|forever|backed up|\bevents?\b|notif|we'll let you know|you'll hear|we'll tell/i

function json(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), { status })
}

function LocationProbe() {
  const location = useLocation()
  return <span data-testid="location">{location.pathname}</span>
}

function renderJoin(auth: AuthState) {
  return render(
    <MemoryRouter initialEntries={['/groups/join']}>
      <AuthContext.Provider value={auth}>
        <Routes>
          <Route path="/groups/join" element={<GroupJoin />} />
          <Route path="/groups/:id" element={<p>group-page-stub</p>} />
          <Route path="/groups" element={<p>your-groups-stub</p>} />
          <Route path="/home" element={<p>home-stub</p>} />
          <Route path="/" element={<p>sign-in-stub</p>} />
        </Routes>
        <LocationProbe />
      </AuthContext.Provider>
    </MemoryRouter>,
  )
}

interface Server {
  preview?: () => Response
  open?: () => Response
}

function stubServer(server: Server) {
  const mock = vi.fn((url: string) => {
    const path = String(url).replace(/^https?:\/\/[^/]+/, '')
    if (path === '/group-links/preview') {
      return Promise.resolve((server.preview ?? (() => json(200, { status: 'valid', group_name: 'The Lees' })))())
    }
    if (path === '/me/invitations/open') {
      return Promise.resolve((server.open ?? (() => json(200, { status: 'waiting', id: null, name: null })))())
    }
    throw new Error(`no stub for ${path}`)
  })
  vi.stubGlobal('fetch', mock)
  return mock
}

function pathsOf(mock: ReturnType<typeof vi.fn>): string[] {
  return mock.mock.calls.map(([url]) => String(url).replace(/^https?:\/\/[^/]+/, ''))
}

function bodyOf(mock: ReturnType<typeof vi.fn>, index: number): unknown {
  const [, init] = mock.mock.calls[index] as unknown as [string, RequestInit]
  return JSON.parse(String(init.body))
}

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  localStorage.clear()
  window.location.hash = ''
})

// ---------------------------------------------------------------------------
// The fragment, the preview, and nothing sent on opening.
// ---------------------------------------------------------------------------

test('signed out with a valid link: the fragment is consumed and parked, the preview names the group, and Sign in parks this address and goes to /', async () => {
  const mock = stubServer({})
  window.location.hash = '#token=tok-abc'
  renderJoin(signedOut)
  expect((await screen.findByRole('heading', { level: 1 })).textContent).toBe(INVITED)
  expect(screen.getByText(SIGNED_OUT_LINE)).toBeTruthy()
  // The raw token left the address bar and parked for the round trip.
  expect(window.location.hash).toBe('')
  expect(readGroupLinkToken()).toBe('tok-abc')
  // The preview — and nothing else: no join request on opening.
  expect(pathsOf(mock)).toEqual(['/group-links/preview'])
  expect(bodyOf(mock, 0)).toEqual({ token: 'tok-abc' })
  expect(localStorage.getItem(RETURN_PATH_KEY)).toBeNull()

  const signIn = screen.getByRole('link', { name: 'Sign in to see the invitation' })
  expect(signIn.getAttribute('href')).toBe('/')
  fireEvent.click(signIn)
  expect(await screen.findByText('sign-in-stub')).toBeTruthy()
  const parked = JSON.parse(localStorage.getItem(RETURN_PATH_KEY) ?? '{}') as { path?: string }
  expect(parked.path).toBe('/groups/join')
  // The token stays parked for the return leg.
  expect(readGroupLinkToken()).toBe('tok-abc')
  expect(pathsOf(mock)).toEqual(['/group-links/preview'])
})

test('signed in with a valid link: opened once, nothing asked, and on to Groups with the parked token cleared', async () => {
  const mock = stubServer({})
  window.location.hash = '#token=tok-abc'
  renderJoin(signedIn)
  expect(await screen.findByText('your-groups-stub')).toBeTruthy()
  expect(pathsOf(mock)).toEqual(['/me/invitations/open'])
  expect(bodyOf(mock, 0)).toEqual({ kind: 'group_link', token: 'tok-abc' })
  expect(window.location.hash).toBe('')
  expect(readGroupLinkToken()).toBeNull()
})

test('the return leg: no fragment, the parked token is the one opened', async () => {
  storeGroupLinkToken('tok-parked')
  const mock = stubServer({})
  renderJoin(signedIn)
  expect(await screen.findByText('your-groups-stub')).toBeTruthy()
  expect(bodyOf(mock, 0)).toEqual({ kind: 'group_link', token: 'tok-parked' })
})

test('a member is taken to the group, and the token cleared', async () => {
  stubServer({ open: () => json(200, { status: 'already_accepted', id: 'g-7', name: null }) })
  window.location.hash = '#token=tok-abc'
  renderJoin(signedIn)
  expect(await screen.findByText('group-page-stub')).toBeTruthy()
  expect(screen.getByTestId('location').textContent).toBe('/groups/g-7')
  expect(readGroupLinkToken()).toBeNull()
})

test('no token anywhere: the did-not-work screen, and no request goes out', async () => {
  const mock = stubServer({})
  renderJoin(signedOut)
  expect((await screen.findByRole('heading', { level: 1 })).textContent).toBe("That link didn't work")
  expect(
    screen.getByText("The link looks incomplete or isn't valid. Ask someone in the group to send it again."),
  ).toBeTruthy()
  expect(mock).not.toHaveBeenCalled()
})

for (const [seat, auth] of [
  ['signed out', signedOut],
  ['signed in', signedIn],
] as const) {
  for (const [status, heading, line] of [
    ['expired', 'This link has expired', 'Group links last 7 days. Ask someone in the group for the current one.'],
    ['revoked', 'This link has been turned off', 'Ask someone in the group for the current link.'],
    ['invalid', "That link didn't work", "The link looks incomplete or isn't valid. Ask someone in the group to send it again."],
  ] as const) {
    test(`${seat}, a ${status} link: its own screen, the parked token cleared, nothing asked`, async () => {
      const mock = stubServer({
        preview: () => json(200, { status, group_name: null }),
        open: () => json(200, { status, id: null, name: null }),
      })
      window.location.hash = '#token=tok-dead'
      renderJoin(auth)
      expect((await screen.findByRole('heading', { level: 1 })).textContent).toBe(heading)
      expect(screen.getByText(line)).toBeTruthy()
      expect(readGroupLinkToken()).toBeNull()
      expect(pathsOf(mock)).toEqual([auth === signedIn ? '/me/invitations/open' : '/group-links/preview'])
    })
  }
}

test('a preview that fails: Something went wrong, the token kept, and Try again previews once more', async () => {
  let fail = true
  const mock = stubServer({
    preview: () => (fail ? json(500, {}) : json(200, { status: 'valid', group_name: 'The Lees' })),
  })
  window.location.hash = '#token=tok-abc'
  renderJoin(signedOut)
  expect((await screen.findByRole('alert')).textContent).toBe("The link couldn't be checked just now.")
  expect(readGroupLinkToken()).toBe('tok-abc')
  fail = false
  fireEvent.click(screen.getByRole('button', { name: 'Try again' }))
  expect((await screen.findByRole('heading', { level: 1 })).textContent).toBe(INVITED)
  expect(pathsOf(mock)).toEqual(['/group-links/preview', '/group-links/preview'])
})

test('an opening that fails, or an API with no such route yet: the token kept, and Try again opens it once more', async () => {
  for (const status of [500, 404]) {
    let fail = true
    const mock = stubServer({
      open: () => (fail ? json(status, {}) : json(200, { status: 'waiting', id: null, name: null })),
    })
    window.location.hash = '#token=tok-abc'
    renderJoin(signedIn)
    expect((await screen.findByRole('alert')).textContent).toBe("The link couldn't be checked just now.")
    expect(readGroupLinkToken()).toBe('tok-abc')
    fail = false
    fireEvent.click(screen.getByRole('button', { name: 'Try again' }))
    expect(await screen.findByText('your-groups-stub')).toBeTruthy()
    expect(pathsOf(mock)).toEqual(['/me/invitations/open', '/me/invitations/open'])
    cleanup()
  }
})

test('no screen of the landing names a ban word or promises a notice', async () => {
  for (const [auth, server] of [
    [signedOut, {}],
    [signedIn, { open: () => json(200, { status: 'expired', id: null, name: null }) }],
    [signedIn, { open: () => json(200, { status: 'revoked', id: null, name: null }) }],
  ] as [AuthState, Server][]) {
    stubServer(server)
    window.location.hash = '#token=tok-abc'
    renderJoin(auth)
    await screen.findByRole('heading', { level: 1 })
    expect(document.body.textContent).not.toMatch(FORBIDDEN)
    cleanup()
    vi.unstubAllGlobals()
    localStorage.clear()
  }
})

// ---------------------------------------------------------------------------
// The brand rule over every new or changed source (CK-79).
// ---------------------------------------------------------------------------

test('no new or changed source spells the product name — it flows from brand.ts', () => {
  // `/covey ?keep/i`, the CK-74 form: two of these modules carry the
  // `covey-keep:` storage-key slug, which is the filesystem convention, not
  // the product's name.
  for (const source of [
    joinSource,
    acceptSource,
    detailSource,
    peopleSource,
    callbackSource,
    invitationSource,
    guardSource,
    providerSource,
    contextSource,
    returnPathSource,
    joiningSource,
    appSource,
  ]) {
    expect(source).not.toMatch(/covey ?keep/i)
  }
})
