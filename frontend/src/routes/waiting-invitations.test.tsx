// CK-119.1 and CK-119.2 — what waits on Groups, a card each, through the real route
// table and the real AuthProvider against test-support/chatWorld.ts's fake
// server: someone whose sign-in finished in another browser than the one that
// opened their invitation finds it here, and is in on one press and never
// before it; the picture, the description and who sent it are there to look at
// first. A group's shared link waits the same way, and its press asks.
import { act, cleanup, fireEvent, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, test, vi } from 'vitest'
import { address, asked, endWorld, quiet, renderApp, stage, startWorld, world } from '../test-support/chatWorld'
import { gate, pressHeld } from '../test-support/focus'

const TO_GROUP = { id: 'i-1', kind: 'group', name: 'The Lees', invited_by: 'Leo Brandt' }
const TO_GATHERING = { id: 'i-2', kind: 'gathering', name: 'Book Club', invited_by: null }
const FRESH = 'Ask the person who invited you to send a fresh one.'

const cards = () => screen.queryAllByRole('region', { name: /^You('re invited|'ve asked)/ })
const accept = (card: HTMLElement) => within(card).getByRole<HTMLButtonElement>('button', { name: 'Accept' })
const posts = () => world.log.filter((call) => call.method === 'POST').map((call) => call.path)

async function groupsWith(...invitations: unknown[]) {
  stage('GET', /^\/me\/invitations$/, { status: 200, body: { invitations }, always: true })
  renderApp('/groups')
  await screen.findByRole('heading', { level: 1 })
  await waitFor(() => expect(cards()).toHaveLength(invitations.length))
  await quiet()
}

beforeEach(() => startWorld())
afterEach(() => {
  cleanup()
  endWorld()
})

describe('an invitation waiting on Groups', () => {
  test('someone in no group sees it, its words, and joins on the press alone', async () => {
    const joined = world.groups
    world.groups = {}
    await groupsWith(TO_GROUP)
    expect(screen.getByRole('heading', { level: 1 }).textContent).toBe('No groups yet')
    const [card] = cards()
    expect(card.textContent).toBe("You're invited to join The LeesLeo Brandt invited you.Accept")
    expect(accept(card).getAttribute('aria-describedby')).toBe(card.getAttribute('aria-labelledby'))
    expect(asked(/^\/me\/invitations$/)).toHaveLength(1)
    expect(posts()).toEqual([])

    world.groups = joined
    stage('POST', /accept$/, { status: 200, body: { status: 'accepted', group_id: 'g-1' } })
    await act(async () => void fireEvent.click(accept(card)))
    await screen.findByRole('heading', { level: 1, name: 'The Lees' })
    expect(address).toBe('/groups/g-1')
    expect(posts()).toEqual(['/me/invitations/group/i-1/accept'])
    await quiet()
  })

  test('above the groups, a card each, a gathering’s going to the gathering, no inviter named where there is none', async () => {
    await groupsWith(TO_GROUP, TO_GATHERING)
    const [, second] = cards()
    expect(cards().map((card) => card.querySelector('h2')?.textContent)).toEqual([
      "You're invited to join The Lees",
      "You're invited to Book Club",
    ])
    expect(second.textContent).toBe("You're invited to Book ClubAccept")
    const featured = document.querySelector('main .cover-hero')!
    expect(second.compareDocumentPosition(featured) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    stage('POST', /accept$/, { status: 200, body: { status: 'already_accepted', gathering_id: 'x-2' } })
    await act(async () => void fireEvent.click(accept(second)))
    await screen.findByRole('heading', { level: 1, name: 'Book Club' })
    expect(address).toBe('/gatherings/x-2')
    expect(posts()).toEqual(['/me/invitations/gathering/i-2/accept'])
    await quiet()
  })

  test.each([
    ['expired', { status: 200, body: { status: 'expired', group_id: null } }, `This invitation has expired. ${FRESH}`],
    ['withdrawn', { status: 200, body: { status: 'revoked', group_id: null } }, `This invitation is no longer active. ${FRESH}`],
    ['gone', { status: 404, body: { detail: 'No such invitation.' } }, `This invitation is no longer active. ${FRESH}`],
  ])('one %s meanwhile says so, its button gone, focus on its heading', async (_, answer, line) => {
    await groupsWith(TO_GROUP)
    const hold = gate()
    stage('POST', /accept$/, { ...answer, hold })
    const [card] = cards()
    await pressHeld(accept(card), hold)
    expect(within(card).getByRole('alert').textContent).toBe(line)
    expect(within(card).queryByRole('button')).toBeNull()
    expect(document.activeElement).toBe(within(card).getByRole('heading', { level: 2 }))
    expect(address).toBe('/groups')
  })

  test.each([
    ['a failure', { status: 500 }, '⚠ Something went wrong. Nothing changed — try again.'],
    ['no answer', { network: true }, "⚠ Couldn't reach the server. Check your connection and try again."],
  ])('%s keeps the button, says so, and a second press gets in', async (_, answer, line) => {
    await groupsWith(TO_GROUP)
    const hold = gate()
    stage('POST', /accept$/, { ...answer, hold })
    const [card] = cards()
    await pressHeld(accept(card), hold)
    expect(within(card).getByRole('alert').textContent).toBe(line)
    expect(document.activeElement).toBe(accept(card))
    const second = gate()
    stage('POST', /accept$/, { status: 200, body: { status: 'accepted', group_id: 'g-1' }, hold: second })
    await pressHeld(accept(card), second)
    await waitFor(() => expect(address).toBe('/groups/g-1'))
    await quiet()
  })

  test('a person who left while it waited is not brought back', async () => {
    await groupsWith(TO_GROUP)
    const hold = gate()
    stage('POST', /accept$/, { status: 200, body: { status: 'accepted', group_id: 'g-1' }, hold })
    await act(async () => void fireEvent.click(accept(cards()[0])))
    expect(within(cards()[0]).getByRole('button', { name: 'Accepting…' })).toHaveProperty('disabled', true)
    await act(async () => void fireEvent.click(screen.getAllByRole('link', { name: 'You' })[0]))
    await screen.findByRole('heading', { level: 1, name: 'You' })
    await act(async () => hold.release())
    await quiet()
    expect(address).toBe('/you')
  })

  test.each([
    ['none waiting', { status: 200, body: { invitations: [] } }],
    ['an API from before it', { status: 404 }],
    ['an answer it cannot read', { status: 200, body: { invitations: 'yes' } }],
  ])('%s draws no card, and Groups as ever', async (_, answer) => {
    stage('GET', /^\/me\/invitations$/, { ...answer, always: true })
    renderApp('/groups')
    await screen.findByRole('heading', { level: 1, name: 'Groups' })
    await quiet()
    expect(cards()).toEqual([])
    expect(screen.queryByRole('alert')).toBeNull()
  })

  test.each([
    ['a failed read', { status: 500 }],
    ['no answer', { network: true }],
  ])('%s is said, because a link sends people here, and Try again reads once more', async (_, answer) => {
    stage('GET', /^\/me\/invitations$/, answer)
    renderApp('/groups')
    const line = await screen.findByText("Your invitations couldn't be loaded just now.")
    expect(line.getAttribute('role')).toBe('alert')
    expect(screen.getByRole('heading', { level: 1, name: 'Groups' })).toBeTruthy()
    await quiet()

    const again = gate()
    stage('GET', /^\/me\/invitations$/, { ...answer, hold: again })
    await pressHeld(screen.getByRole('button', { name: 'Try again' }), again)
    expect(document.activeElement).toBe(screen.getByRole('button', { name: 'Try again' }))

    const lands = gate()
    stage('GET', /^\/me\/invitations$/, { status: 200, body: { invitations: [TO_GROUP] }, hold: lands })
    await pressHeld(screen.getByRole('button', { name: 'Try again' }), lands)
    await waitFor(() => expect(cards()).toHaveLength(1))
    expect(document.activeElement).toBe(within(cards()[0]).getByRole('heading', { level: 2 }))
    expect(screen.queryByRole('alert')).toBeNull()
    await quiet()
  })

  test('the picture and the description are on the card, the description as it was typed and never a link', async () => {
    const asks: string[] = []
    const real = fetch
    vi.stubGlobal('fetch', (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input)
      if (url.includes('/cover/url')) {
        asks.push(url.replace(/^https?:\/\/[^/]+/, ''))
        return Promise.resolve(new Response(JSON.stringify({ url: 'https://r2.invalid/pic?sig=1', method: 'GET' })))
      }
      if (url.startsWith('https://r2.invalid/')) return Promise.resolve(new Response(new Uint8Array([1])))
      return real(input, init)
    })
    const made = vi.spyOn(URL, 'createObjectURL').mockReturnValue('blob:cover')
    const words = 'Three generations.\nhttps://example.com and the dogs'
    await groupsWith(
      { ...TO_GROUP, description: words, cover: { source: 'upload', set_at: '2026-12-30T00:00:00+00:00' } },
      { ...TO_GATHERING, description: null, cover: null },
    )
    const [first, second] = cards()
    await waitFor(() => expect(first.querySelector('img')?.getAttribute('src')).toBe('blob:cover'))
    expect(first.querySelector('img')?.getAttribute('alt')).toBe('')
    expect(asks.filter((path) => path.startsWith('/me/'))).toEqual(['/me/invitations/group/i-1/cover/url?layer=web'])
    expect(document.body.innerHTML).not.toContain('r2.invalid')
    expect(within(first).getByText((_, node) => node?.textContent === words).className).toBe('group-description')
    expect(within(first).queryByRole('link')).toBeNull()
    // With no picture the card starts with its words: no empty cover.
    expect(second.querySelector('img, .invite-photo')).toBeNull()
    made.mockRestore()
  })
})

describe("a group's shared link waiting on Groups", () => {
  const LINK = { id: 'o-1', kind: 'group_link', name: 'The Lees', description: null, cover: null, invited_by: null }
  const ask = (card: HTMLElement) => within(card).getByRole<HTMLButtonElement>('button', { name: 'Ask to join' })
  const notNow = (card: HTMLElement) => within(card).getByRole<HTMLButtonElement>('button', { name: 'Not now' })
  const WAITING = 'An admin or co-admin will decide. If they say yes, the group will be here.'

  test('nothing is asked before the press; then the card says it waits, focus on its heading', async () => {
    await groupsWith(LINK)
    const [card] = cards()
    expect(card.querySelector('h2')?.textContent).toBe("You're invited to join The Lees")
    expect(card.textContent).toContain("When you ask, the group's admin and co-admins will see your name, ")
    expect(posts()).toEqual([])
    const hold = gate()
    stage('POST', /ask$/, { status: 200, body: { status: 'requested', group_id: null }, hold })
    await pressHeld(ask(card), hold)
    expect(posts()).toEqual(['/me/invitations/group_link/o-1/ask'])
    expect(cards()[0].textContent).toBe(`You've asked to join The Lees${WAITING}`)
    expect(document.activeElement).toBe(within(cards()[0]).getByRole('heading', { level: 2 }))
    expect(address).toBe('/groups')
  })

  test('a request already made is a card with nothing to press', async () => {
    await groupsWith({ ...LINK, id: 'r-1', kind: 'join_request', description: 'Cousins' })
    expect(cards()[0].textContent).toBe(`You've asked to join The LeesCousins${WAITING}`)
    expect(within(cards()[0]).queryByRole('button')).toBeNull()
  })

  test('someone who is in by now goes to the group', async () => {
    await groupsWith(LINK)
    stage('POST', /ask$/, { status: 200, body: { status: 'already_member', group_id: 'g-1' } })
    await act(async () => void fireEvent.click(ask(cards()[0])))
    await waitFor(() => expect(address).toBe('/groups/g-1'))
    await quiet()
  })

  test.each([
    ['run out', { status: 200, body: { status: 'expired', group_id: null } }, 'This link has expired. Ask someone in the group for the current one.'],
    ['turned off', { status: 200, body: { status: 'revoked', group_id: null } }, 'This link has been turned off. Ask someone in the group for the current one.'],
    ['gone', { status: 404 }, 'This link has been turned off. Ask someone in the group for the current one.'],
  ])('one %s meanwhile says so in its card', async (_, answer, line) => {
    await groupsWith(LINK)
    const hold = gate()
    stage('POST', /ask$/, { ...answer, hold })
    await pressHeld(ask(cards()[0]), hold)
    expect(within(cards()[0]).getByRole('alert').textContent).toBe(line)
    expect(within(cards()[0]).queryByRole('button')).toBeNull()
  })

  test.each([
    ['too many asking', { status: 429 }, '⚠ Many people are asking to join this group just now — try again in a few minutes.'],
    ['a failure', { status: 500 }, '⚠ Something went wrong. Nothing changed — try again.'],
  ])('%s keeps both buttons, focus back on Ask to join', async (_, answer, line) => {
    await groupsWith(LINK)
    const hold = gate()
    stage('POST', /ask$/, { ...answer, hold })
    await pressHeld(ask(cards()[0]), hold)
    expect(within(cards()[0]).getByRole('alert').textContent).toBe(line)
    expect(document.activeElement).toBe(ask(cards()[0]))
    expect(notNow(cards()[0]).disabled).toBe(false)
  })

  test('Not now puts the card away, asks nothing, and focus goes to Groups; a failure keeps it', async () => {
    await groupsWith(TO_GROUP, LINK)
    const failing = gate()
    stage('DELETE', /group_link\/o-1$/, { status: 500, hold: failing })
    await pressHeld(notNow(cards()[1]), failing)
    expect(within(cards()[1]).getByRole('alert').textContent).toBe('⚠ Something went wrong. Nothing changed — try again.')
    expect(document.activeElement).toBe(notNow(cards()[1]))

    const hold = gate()
    stage('DELETE', /group_link\/o-1$/, { status: 204, hold })
    await pressHeld(notNow(cards()[1]), hold)
    await waitFor(() => expect(cards()).toHaveLength(1))
    expect(document.activeElement).toBe(screen.getByRole('heading', { level: 1, name: 'Groups' }))
    expect(posts()).toEqual([])
  })
})
