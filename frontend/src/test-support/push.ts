// A browser that takes alerts, for the tests (CK-119): its service worker's
// registration, the address it gives, and its one question to the person,
// answered as a test says. jsdom has none of the three, which is a browser that
// can't take them.
import { act } from '@testing-library/react'
import { vi } from 'vitest'

// Two public keys, each 65 bytes spelled as the API spells them.
const keyOf = (fill: number) => {
  const bytes = new Uint8Array(65).fill(fill)
  bytes[0] = 4
  return btoa(String.fromCharCode(...bytes))
    .replaceAll('+', '-')
    .replaceAll('/', '_')
    .replaceAll('=', '')
}
export const ALERTS_KEY = keyOf(7)
export const OTHER_KEY = keyOf(9)

function bytesOf(spelled: string): ArrayBuffer {
  const text = atob(spelled.replaceAll('-', '+').replaceAll('_', '/'))
  return Uint8Array.from(text, (one) => one.charCodeAt(0)).buffer
}

export interface FakePush {
  // The browser's question, and how often it was put.
  ask: ReturnType<typeof vi.fn>
  subscribe: ReturnType<typeof vi.fn>
  unsubscribed: string[]
  // The address it holds now, or null.
  readonly address: string | null
  shown: { closed: boolean }[]
  // The worker says something to the window, as public/alerts-sw.js does.
  say: (data: unknown) => Promise<unknown[]>
}

export function stubPush({
  permission = 'default',
  answer = 'granted',
  has = null,
  gives = true,
  registered = true,
}: {
  permission?: NotificationPermission
  // What the person answers the browser's question.
  answer?: NotificationPermission
  // An address it already holds, and the key it was made for.
  has?: { address: string; key: string } | null
  gives?: boolean
  registered?: boolean
} = {}): FakePush {
  let count = 0
  const unsubscribed: string[] = []
  type Subscribed = PushSubscription
  let held: Subscribed | null = null

  function made(address: string, key: string): Subscribed {
    return {
      endpoint: address,
      options: { userVisibleOnly: true, applicationServerKey: bytesOf(key) },
      getKey: (name: string) => new Uint8Array(name === 'auth' ? 16 : 65).fill(1).buffer,
      unsubscribe: async () => {
        unsubscribed.push(address)
        held = null
        return true
      },
    } as unknown as Subscribed
  }
  if (has !== null) held = made(has.address, has.key)

  const subscribe = vi.fn(async (options: PushSubscriptionOptionsInit) => {
    if (!gives) throw new DOMException('no', 'AbortError')
    count += 1
    held = made(`https://push.example/new-${count}`, String(options.applicationServerKey))
    return held
  })
  const shown = [{ closed: false }]
  const registration = {
    pushManager: { getSubscription: async () => held, subscribe },
    getNotifications: async () =>
      shown.map((one) => ({
        close: () => {
          one.closed = true
        },
      })),
  }
  const listeners = new Set<(event: MessageEvent) => void>()
  vi.stubGlobal('PushManager', class {})
  const ask = vi.fn(async () => {
    state.permission = answer
    return answer
  })
  const state = { permission, requestPermission: ask }
  vi.stubGlobal('Notification', state)
  Object.defineProperty(navigator, 'serviceWorker', {
    configurable: true,
    value: {
      ready: registered ? Promise.resolve(registration) : new Promise(() => {}),
      getRegistration: async () => (registered ? registration : undefined),
      addEventListener: (_: string, listener: (event: MessageEvent) => void) => listeners.add(listener),
      removeEventListener: (_: string, listener: (event: MessageEvent) => void) => listeners.delete(listener),
    },
  })
  return {
    ask,
    subscribe,
    unsubscribed,
    get address() {
      return held?.endpoint ?? null
    },
    shown,
    say: async (data) => {
      const answered: unknown[] = []
      const event = { data, ports: [{ postMessage: (said: unknown) => answered.push(said) }] }
      await act(async () => {
        for (const listener of [...listeners]) listener(event as unknown as MessageEvent)
      })
      return answered
    },
  }
}

export function unstubPush() {
  Reflect.deleteProperty(navigator, 'serviceWorker')
}

// The device a browser says it is.
export function stubDevice(userAgent: string, maxTouchPoints = 0) {
  vi.spyOn(navigator, 'userAgent', 'get').mockReturnValue(userAgent)
  Object.defineProperty(navigator, 'maxTouchPoints', { configurable: true, value: maxTouchPoints })
}

export const IPHONE =
  'Mozilla/5.0 (iPhone; CPU iPhone OS 26_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/26.1 Mobile/15E148 Safari/604.1'
export const IPAD =
  'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/26.1 Safari/605.1.15'
export const IPHONE_27 =
  'Mozilla/5.0 (iPhone; CPU iPhone OS 18_7 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/27.2 Mobile/15E148 Safari/604.1'
export const ANDROID =
  'Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0.0.0 Mobile Safari/537.36'
