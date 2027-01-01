// CK-119.1 — an invitation still waiting, on Groups, through the real route
// table and the real AuthProvider against test-support/chatWorld.ts's fake
// server: someone whose sign-in finished in another browser than the one that
// opened their invitation finds it here, and is in on one press and never
// before it.
import { act, cleanup, fireEvent, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, test } from 'vitest'
import { address, asked, endWorld, quiet, renderApp, stage, startWorld, world } from '../test-support/chatWorld'
import { gate, pressHeld } from '../test-support/focus'

const TO_GROUP = { id: 'i-1', kind: 'group', name: 'The Lees', invited_by: 'Leo Brandt' }
const TO_GATHERING = { id: 'i-2', kind: 'gathering', name: 'Book Club', invited_by: null }
const FRESH = 'Ask the person who invited you to send a fresh one.'

const cards = () => screen.queryAllByRole('region', { name: /^You're invited/ })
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
    ['a failure', { status: 500 }, '⚠ Something went wrong. Nothing was changed — try again.'],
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
    ['a failed read', { status: 500 }],
    ['no answer', { network: true }],
    ['an answer it cannot read', { status: 200, body: { invitations: 'yes' } }],
  ])('%s draws no card, and Groups as ever', async (_, answer) => {
    stage('GET', /^\/me\/invitations$/, { ...answer, always: true })
    renderApp('/groups')
    await screen.findByRole('heading', { level: 1, name: 'Groups' })
    await quiet()
    expect(cards()).toEqual([])
    expect(screen.queryByRole('alert')).toBeNull()
  })
})
