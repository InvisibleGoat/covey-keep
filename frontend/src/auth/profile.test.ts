// CK-111's fix-up — mergeProfile, the one copy that lays a profile's answer
// over the person held now.
import { expect, test } from 'vitest'
import type { Person } from './context'
import { mergeProfile } from './profile'

const held: Person = {
  id: 'person-1',
  display_name: 'Sam Marlowe',
  email: 'sam@example.com',
  timezone: null,
  account_id: 'acct-1',
  plans_offered: true,
}

const answer = {
  id: 'person-1',
  display_name: 'Sam M',
  email: 'sam@example.com',
  timezone: 'America/Chicago',
}

test("the answer's fields replace the held person's and everything else /auth/me carried is kept", () => {
  expect(mergeProfile(held, answer)).toEqual({
    id: 'person-1',
    display_name: 'Sam M',
    email: 'sam@example.com',
    timezone: 'America/Chicago',
    account_id: 'acct-1',
    plans_offered: true,
  })
  // A new object; the held one is untouched.
  expect(held.display_name).toBe('Sam Marlowe')
})

test('nothing held any more — a sign-out while the request waited — writes nothing', () => {
  expect(mergeProfile(null, answer)).toBeNull()
})

test('another person held writes nothing over them', () => {
  const other: Person = { ...held, id: 'person-2', account_id: 'acct-2' }
  expect(mergeProfile(other, answer)).toBe(other)
})
