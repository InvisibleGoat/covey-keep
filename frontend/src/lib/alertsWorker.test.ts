// CK-119 — public/alerts-sw.js, the part of the app's service worker that shows
// an alert and opens it: run as it is served, against a stand-in worker. What a
// browser does with it — the lock on the message, the notification itself — was
// seen in a real one (the CK-119 report).
import { afterEach, describe, expect, test, vi } from 'vitest'
import viteConfig from '../../vite.config.ts?raw'
import { OPEN_AN_ALERT, OPENED } from './alertDevice'

const files = import.meta.glob('../../public/alerts-sw.js', { query: '?raw', import: 'default', eager: true })
const source = Object.values(files)[0] as string

type Said = Record<string, unknown>
interface Shown {
  title: string
  options: { body: string; icon: string; tag?: string; data: { to: string; of?: string } }
  close: ReturnType<typeof vi.fn>
}

interface FakeWindow {
  focused: boolean
  visibilityState: string
  focus: ReturnType<typeof vi.fn>
  navigate: ReturnType<typeof vi.fn>
  postMessage: ReturnType<typeof vi.fn>
}

function start(windows: FakeWindow[] = []) {
  const heard: Record<string, (event: unknown) => void> = {}
  const shown: Shown[] = []
  const openWindow = vi.fn(async () => null)
  const self = {
    location: { origin: 'https://app.example' },
    addEventListener: (name: string, listener: (event: unknown) => void) => {
      heard[name] = listener
    },
    registration: {
      showNotification: async (title: string, options: Shown['options']) => {
        shown.push({ title, options, close: vi.fn() })
      },
      getNotifications: async () => shown.map((one) => ({ data: one.options.data, close: one.close })),
    },
  }
  const clients = { matchAll: async () => windows, openWindow }
  new Function('self', 'clients', source)(self, clients)
  async function run(name: string, event: Said) {
    let waited: Promise<unknown> = Promise.resolve()
    heard[name]({ ...event, waitUntil: (work: Promise<unknown>) => (waited = work) })
    await waited
  }
  return {
    heard,
    shown,
    openWindow,
    push: (said: unknown) =>
      run('push', { data: said === undefined ? null : { json: () => JSON.parse(said as string) } }),
    press: async (data: Said | undefined) => {
      const close = vi.fn()
      await run('notificationclick', { notification: { close, data } })
      expect(close).toHaveBeenCalledTimes(1)
    },
  }
}

// An open window; `answers` is one that says it is opening it.
function openWindowed({ focused = false, visible = true, answers = true, moves = true } = {}): FakeWindow {
  const window: FakeWindow = {
    focused,
    visibilityState: visible ? 'visible' : 'hidden',
    focus: vi.fn(async () => window),
    navigate: vi.fn(async () => (moves ? window : null)),
    postMessage: vi.fn((_said: unknown, [port]: MessagePort[]) => {
      if (answers) port.postMessage(OPENED)
    }),
  }
  return window
}

const ALERT = { title: 'The Lees', body: 'New message from Leo', to: '/groups/g-1/chat?at=m-1', tag: 'a-1', of: 'c-1' }

afterEach(() => vi.useRealTimers())

describe('showing one', () => {
  test('its two lines as they were sent, the app’s own icon, and where it opens', async () => {
    const worker = start()
    await worker.push(JSON.stringify(ALERT))
    expect(worker.shown.map(({ title, options }) => ({ title, options }))).toEqual([
      {
        title: 'The Lees',
        options: {
          body: 'New message from Leo',
          icon: '/icon-192.png',
          tag: 'a-1',
          data: { to: '/groups/g-1/chat?at=m-1', of: 'c-1' },
        },
      },
    ])
  })

  test('something is always shown, and says nothing of what could not be read', async () => {
    const worker = start()
    await worker.push(undefined)
    await worker.push('{not json')
    await worker.push(JSON.stringify({ title: 4 }))
    expect(worker.shown.map(({ title, options }) => [title, options.body, options.data.to])).toEqual([
      ['You have something new', '', '/'],
      ['You have something new', '', '/'],
      ['You have something new', '', '/'],
    ])
  })

  test('it never opens an address outside the app', async () => {
    const worker = start()
    for (const to of ['https://evil.example/x', '//evil.example/x', '/\\evil.example', 'groups/g-1', 7, undefined]) {
      await worker.push(JSON.stringify({ ...ALERT, to }))
    }
    expect(worker.shown.map((one) => one.options.data.to)).toEqual(['/', '/', '/', '/', '/', '/'])
  })
})

describe('pressing one', () => {
  test('opens in the window that is there: brought forward, told where, and not loaded again', async () => {
    const other = openWindowed({ visible: false })
    const front = openWindowed({ focused: true })
    const worker = start([other, front])
    await worker.press({ to: ALERT.to, of: ALERT.of })
    expect(front.focus).toHaveBeenCalledTimes(1)
    expect(front.postMessage.mock.calls[0][0]).toEqual({ type: OPEN_AN_ALERT, to: ALERT.to })
    expect(front.navigate).not.toHaveBeenCalled()
    expect(other.focus).not.toHaveBeenCalled()
    expect(worker.openWindow).not.toHaveBeenCalled()
  })

  test('a window that never answers, on an older build, is sent there whole', async () => {
    vi.useFakeTimers()
    const old = openWindowed({ answers: false })
    const worker = start([old])
    const pressed = worker.press({ to: ALERT.to })
    await vi.advanceTimersByTimeAsync(1000)
    await pressed
    expect(old.navigate.mock.calls).toEqual([[ALERT.to]])
    expect(worker.openWindow).not.toHaveBeenCalled()
  })

  test('with no window, or one that can’t be moved, a new one opens at it', async () => {
    const none = start()
    await none.press({ to: ALERT.to })
    expect(none.openWindow.mock.calls).toEqual([[ALERT.to]])
    await none.press(undefined)
    expect(none.openWindow.mock.calls[1]).toEqual(['/'])
    vi.useFakeTimers()
    const stuck = start([openWindowed({ answers: false, moves: false })])
    const pressed = stuck.press({ to: ALERT.to })
    await vi.advanceTimersByTimeAsync(1000)
    await pressed
    expect(stuck.openWindow.mock.calls).toEqual([[ALERT.to]])
  })

  test('takes away the others of the same place and leaves the rest', async () => {
    const worker = start()
    await worker.push(JSON.stringify({ ...ALERT, tag: 'a-2' }))
    await worker.push(JSON.stringify({ ...ALERT, tag: 'a-3', of: 'c-2' }))
    await worker.push(JSON.stringify({ ...ALERT, tag: 'a-4', of: undefined }))
    await worker.press({ to: ALERT.to, of: 'c-1' })
    expect(worker.shown.map((one) => one.close.mock.calls.length)).toEqual([1, 0, 0])
  })
})

describe('its place in the worker', () => {
  test('the generated worker brings it in, and registration is still the provider’s alone', () => {
    expect(viteConfig).toContain("importScripts: ['alerts-sw.js']")
    expect(viteConfig).toContain('injectRegister: null,')
    expect(viteConfig).toContain("registerType: 'autoUpdate',")
    // `generateSW`, the plugin's own: no hand-written worker, so the precache
    // and how an update arrives are as they were.
    expect(viteConfig).not.toMatch(/strategies|injectManifest|swSrc/)
  })

  test('it listens for two things and nothing else, asks no server, and keeps nothing', () => {
    expect(Object.keys(start().heard).sort()).toEqual(['notificationclick', 'push'])
    const code = source.replace(/\/\*[\s\S]*?\*\//g, '').replace(/\/\/.*$/gm, '')
    expect(code).not.toMatch(/fetch|caches|indexedDB|console|localStorage/)
  })
})
