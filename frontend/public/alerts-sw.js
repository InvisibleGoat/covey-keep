// Alerts in the app's one service worker (CK-119): brought into the worker the
// build generates (vite.config.ts, workbox.importScripts) and into nothing else.
// It shows what it is sent and opens what is pressed. It reads no session, asks
// the API nothing, and keeps nothing.
//
// What arrives is locked to this device by the sender (backend/app/services/
// push.py) and opened by the browser: { title, body, to, tag, of }. `to` is an
// address inside the app, ids alone; `of` is the chat or the gathering it is
// about, so opening one takes away the others of the same place.

/* global self, clients, MessageChannel */

// How long an open window has to say that it is opening it, before the window
// is sent there whole: one on an older build never answers.
const ANSWER_WITHIN = 1000

// An address inside this app, or the app itself. Never another host's.
function inTheApp(to) {
  if (typeof to === 'string' && to.startsWith('/')) {
    try {
      const address = new URL(to, self.location.origin)
      if (address.origin === self.location.origin) return address.pathname + address.search + address.hash
    } catch {
      // Not an address.
    }
  }
  return '/'
}

function read(data) {
  try {
    const said = data.json()
    if (typeof said.title === 'string' && typeof said.body === 'string') return said
  } catch {
    // Nothing that can be read: a browser still has to be shown something.
  }
  return { title: 'You have something new', body: '', to: '/' }
}

self.addEventListener('push', (event) => {
  const said = read(event.data)
  event.waitUntil(
    self.registration.showNotification(said.title, {
      body: said.body,
      icon: '/icon-192.png',
      // One alert sent twice is one on the screen.
      tag: typeof said.tag === 'string' ? said.tag : undefined,
      data: { to: inTheApp(said.to), of: said.of },
    }),
  )
})

function asked(window, to) {
  return new Promise((resolve) => {
    const { port1, port2 } = new MessageChannel()
    const late = setTimeout(() => resolve(false), ANSWER_WITHIN)
    port1.onmessage = (event) => {
      clearTimeout(late)
      resolve(event.data === 'opened')
    }
    window.postMessage({ type: 'open-an-alert', to }, [port2])
  })
}

async function open({ to, of }) {
  if (of !== undefined) {
    for (const other of await self.registration.getNotifications()) {
      if (other.data && other.data.of === of) other.close()
    }
  }
  const windows = await clients.matchAll({ type: 'window', includeUncontrolled: true })
  const here =
    windows.find((one) => one.focused) ?? windows.find((one) => one.visibilityState === 'visible') ?? windows[0]
  if (here !== undefined) {
    // First, while the press still counts as one.
    const front = await here.focus().catch(() => here)
    if (await asked(front, to)) return
    if (await front.navigate(to).catch(() => null)) return
  }
  await clients.openWindow(to)
}

self.addEventListener('notificationclick', (event) => {
  event.notification.close()
  const { to, of } = event.notification.data ?? {}
  event.waitUntil(open({ to: inTheApp(to), of }))
})
