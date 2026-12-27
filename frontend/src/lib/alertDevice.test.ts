// CK-119 — what this device's browser can do about alerts, the address it
// gives, and Not now kept: lib/alertDevice.ts alone, against the stand-in
// browser in test-support/push.ts.
import { afterEach, beforeEach, describe, expect, test, vi } from 'vitest'
import {
  ALERTS_KEY,
  IPAD,
  IPHONE,
  OTHER_KEY,
  stubDevice,
  stubPush,
  unstubPush,
} from '../test-support/push'
import {
  deviceCan,
  forgetHere,
  givenAddress,
  homeScreenDevice,
  isPutAway,
  PUT_AWAY_KEY,
  putAway,
  subscribeHere,
} from './alertDevice'

beforeEach(() => localStorage.clear())

afterEach(() => {
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
  unstubPush()
  Reflect.deleteProperty(navigator, 'maxTouchPoints')
  localStorage.clear()
})

describe('what this device can do', () => {
  test('a browser that takes alerts, asked or not, and one told not to', () => {
    stubPush()
    expect(deviceCan()).toBe('can')
    stubPush({ permission: 'granted' })
    expect(deviceCan()).toBe('can')
    stubPush({ permission: 'denied' })
    expect(deviceCan()).toBe('refused')
  })

  test('an iPhone and an iPad say how to add the app, only in the browser and never from the Home Screen', () => {
    stubDevice(IPHONE, 5)
    expect([deviceCan(), homeScreenDevice()]).toEqual(['homeScreen', 'iPhone'])
    stubDevice(IPAD, 5)
    expect([deviceCan(), homeScreenDevice()]).toEqual(['homeScreen', 'iPad'])
    // A Mac says the same of itself and has no touch screen.
    stubDevice(IPAD, 0)
    expect(deviceCan()).toBe('cannot')
    // Opened from the Home Screen, on a version with no alerts: nothing to add.
    stubDevice(IPHONE, 5)
    vi.stubGlobal('matchMedia', (query: string) => ({ matches: query === '(display-mode: standalone)' }))
    expect(deviceCan()).toBe('cannot')
    // And where it can, it is as any browser is.
    stubPush()
    expect(deviceCan()).toBe('can')
  })

  test('any other browser without them has nothing to offer', () => {
    expect(deviceCan()).toBe('cannot')
  })
})

describe('Not now', () => {
  test('is kept under one key, and for the page load where storage refuses it', () => {
    expect(isPutAway()).toBe(false)
    putAway()
    expect(isPutAway()).toBe(true)
    expect({ ...localStorage }).toEqual({ [PUT_AWAY_KEY]: 'yes' })
    localStorage.setItem(PUT_AWAY_KEY, 'something else')
    expect(isPutAway()).toBe(false)
    vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
      throw new DOMException('full')
    })
    putAway()
    expect(isPutAway()).toBe(true)
  })
})

describe('the address', () => {
  test('is asked for with the deploy’s key and never a silent alert', async () => {
    const push = stubPush({ permission: 'granted' })
    const subscription = await subscribeHere(ALERTS_KEY)
    expect(push.subscribe.mock.calls).toEqual([[{ userVisibleOnly: true, applicationServerKey: ALERTS_KEY }]])
    expect(givenAddress(subscription!)).toEqual({
      address: 'https://push.example/new-1',
      // 65 and 16 bytes, spelled as the API takes them: no padding.
      p256dh: expect.stringMatching(/^[A-Za-z0-9_-]{87}$/),
      auth: expect.stringMatching(/^[A-Za-z0-9_-]{22}$/),
    })
  })

  test('is the one the browser has where it was made for this key, and replaced where it was made for another', async () => {
    const kept = stubPush({ has: { address: 'https://push.example/had', key: ALERTS_KEY } })
    expect((await subscribeHere(ALERTS_KEY))?.endpoint).toBe('https://push.example/had')
    expect(kept.subscribe).not.toHaveBeenCalled()
    const replaced = stubPush({ has: { address: 'https://push.example/had', key: OTHER_KEY } })
    expect((await subscribeHere(ALERTS_KEY))?.endpoint).toBe('https://push.example/new-1')
    expect(replaced.unsubscribed).toEqual(['https://push.example/had'])
  })

  test('is null where the browser gives none, has no worker, or has no such thing', async () => {
    stubPush({ gives: false })
    expect(await subscribeHere(ALERTS_KEY)).toBeNull()
    stubPush({ registered: false })
    expect(await subscribeHere(ALERTS_KEY)).toBeNull()
    unstubPush()
    expect(await subscribeHere(ALERTS_KEY)).toBeNull()
  })

  test('is let go of with what is still on the screen, and never fails', async () => {
    const push = stubPush({ has: { address: 'https://push.example/had', key: ALERTS_KEY } })
    await forgetHere()
    expect(push.unsubscribed).toEqual(['https://push.example/had'])
    expect(push.shown).toEqual([{ closed: true }])
    stubPush({ registered: false })
    await forgetHere()
    unstubPush()
    await forgetHere()
  })
})
