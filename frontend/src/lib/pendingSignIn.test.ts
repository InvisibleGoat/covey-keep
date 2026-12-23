// CK-115 — the pending sign-in's store: exactly the id and the time, fresh for
// 15 minutes, and nothing malformed honoured.
import { afterEach, expect, test, vi } from 'vitest'
import {
  clearPendingSignIn,
  dropStalePendingSignIn,
  isRequestId,
  PENDING_SIGN_IN_KEY,
  PENDING_SIGN_IN_TTL,
  readPendingSignIn,
  storePendingSignIn,
} from './pendingSignIn'

const ID = '11111111-1111-4111-8111-111111111111'

afterEach(() => {
  vi.restoreAllMocks()
  localStorage.clear()
})

test('what is stored is exactly the id and the time', () => {
  storePendingSignIn(ID, 1000)
  expect(localStorage.getItem(PENDING_SIGN_IN_KEY)).toBe(JSON.stringify({ requestId: ID, sentAt: 1000 }))
  expect(readPendingSignIn(1000)).toBe(ID)
  clearPendingSignIn()
  expect(readPendingSignIn(1000)).toBeNull()
})

test('fresh for 15 minutes to the millisecond, and never from the future', () => {
  expect(PENDING_SIGN_IN_TTL).toBe(900_000)
  storePendingSignIn(ID, 1000)
  expect(readPendingSignIn(901_000)).toBe(ID)
  expect(readPendingSignIn(901_001)).toBeNull()
  expect(readPendingSignIn(999)).toBeNull()
})

test('reading clears nothing; dropping a stale one does, and leaves a fresh one', () => {
  storePendingSignIn(ID, 1000)
  readPendingSignIn(5_000_000)
  dropStalePendingSignIn(2000)
  expect(localStorage.getItem(PENDING_SIGN_IN_KEY)).not.toBeNull()
  dropStalePendingSignIn(5_000_000)
  expect(localStorage.getItem(PENDING_SIGN_IN_KEY)).toBeNull()
})

test.each([undefined, null, 7, '', 'abc', `${ID}x`, ` ${ID}`, `${ID}\n`, '../../etc'])('%j is no request id', (value) => {
  expect(isRequestId(value)).toBe(false)
})

test('storage that throws keeps nothing and breaks nothing', () => {
  for (const method of ['getItem', 'setItem', 'removeItem'] as const) {
    vi.spyOn(Storage.prototype, method).mockImplementation(() => {
      throw new Error('blocked')
    })
  }
  storePendingSignIn(ID)
  expect(readPendingSignIn()).toBeNull()
  expect(() => dropStalePendingSignIn()).not.toThrow()
})
