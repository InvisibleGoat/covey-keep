// Alerts on this device (CK-119): what its browser can do, the address it gives,
// and that a person put our question about them away. No page asks a browser for
// anything but through here, and the one question a browser puts to a person is
// lib/alerts.ts's `turnOnHere`, inside their press.
//
// The service worker is the app's one (components/AppUpdateProvider.tsx
// registers it); this only asks for it. Where there is none, as under the dev
// server, alerts can't be turned on.
//
// THE ADDRESS is a credential: it goes to our own API and nowhere else, never
// into storage, the page or a log.

// The one key here: `yes` once a person has pressed Not now.
export const PUT_AWAY_KEY = 'covey-keep:alerts-put-away'

let heldAway = false

export function isPutAway(): boolean {
  if (heldAway) return true
  try {
    return localStorage.getItem(PUT_AWAY_KEY) === 'yes'
  } catch {
    return false
  }
}

export function putAway(): void {
  try {
    localStorage.setItem(PUT_AWAY_KEY, 'yes')
  } catch {
    // Storage unavailable: away for this page load.
    heldAway = true
  }
}

// `can`: the browser takes alerts, asked or not. `refused`: it was told not to.
// `homeScreen`: an iPhone's or an iPad's browser, where only an app opened from
// the Home Screen can. `cannot`: nothing to offer.
export type DeviceCan = 'can' | 'refused' | 'homeScreen' | 'cannot'

function appleDevice(): 'iPhone' | 'iPad' | null {
  const { userAgent, maxTouchPoints } = navigator
  if (/iPhone|iPod/.test(userAgent)) return 'iPhone'
  // An iPad's browser calls itself a Mac, and no Mac has a touch screen.
  if (/iPad/.test(userAgent) || (/Macintosh/.test(userAgent) && maxTouchPoints > 1)) return 'iPad'
  return null
}

function fromTheHomeScreen(): boolean {
  if ((navigator as Navigator & { standalone?: boolean }).standalone === true) return true
  return typeof window.matchMedia === 'function' && window.matchMedia('(display-mode: standalone)').matches
}

export function deviceCan(): DeviceCan {
  if ('serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window) {
    return Notification.permission === 'denied' ? 'refused' : 'can'
  }
  return appleDevice() !== null && !fromTheHomeScreen() ? 'homeScreen' : 'cannot'
}

export function homeScreenDevice(): 'iPhone' | 'iPad' {
  return appleDevice() ?? 'iPhone'
}

// Which browser this is, as far as it says, for the detailed steps
// (lib/alertSteps.ts): what a person has to look for differs in each. A guess
// from what the browser calls itself, so every step also says what to do where
// the screen looks different.
//
// Safari moved Share twice: behind three dots in 26, and behind three short
// lines in 27. Its own version is read, never the system's, which it no longer
// says truly.
export type Browser =
  | 'safariLines'
  | 'safariDots'
  | 'safariShare'
  | 'safariIPad'
  | 'chromeApple'
  | 'otherApple'
  | 'homeScreenApple'
  | 'chromeAndroid'
  | 'samsung'
  | 'otherAndroid'
  | 'homeScreenAndroid'
  | 'computer'

export function browserHere(): Browser {
  const { userAgent } = navigator
  const apple = appleDevice()
  if (apple !== null) {
    if (fromTheHomeScreen()) return 'homeScreenApple'
    if (/CriOS\//.test(userAgent)) return 'chromeApple'
    // Safari alone gives a version and names nothing else; a page opened inside
    // another app gives none.
    const version = /Version\/(\d+)/.exec(userAgent)
    if (version === null || /FxiOS|EdgiOS|OPiOS|OPT\/|GSA\/|DuckDuckGo|YaBrowser|FBA[NV]|Instagram/.test(userAgent)) {
      return 'otherApple'
    }
    if (apple === 'iPad') return 'safariIPad'
    const major = Number(version[1])
    return major >= 27 ? 'safariLines' : major === 26 ? 'safariDots' : 'safariShare'
  }
  if (/Android/.test(userAgent)) {
    if (fromTheHomeScreen()) return 'homeScreenAndroid'
    if (/SamsungBrowser\//.test(userAgent)) return 'samsung'
    if (/Firefox\/|EdgA\/|OPR\//.test(userAgent)) return 'otherAndroid'
    return /Chrome\//.test(userAgent) ? 'chromeAndroid' : 'otherAndroid'
  }
  return 'computer'
}

export type Subscription = PushSubscription

// How long a first visit's worker has to be ready before a press gives up.
const READY_WITHIN_MS = 10_000

async function readyWorker(): Promise<ServiceWorkerRegistration | null> {
  if ((await registration()) === null) return null
  return Promise.race([
    navigator.serviceWorker.ready,
    new Promise<null>((resolve) => setTimeout(() => resolve(null), READY_WITHIN_MS)),
  ])
}

async function registration(): Promise<ServiceWorkerRegistration | null> {
  if (!('serviceWorker' in navigator)) return null
  try {
    return (await navigator.serviceWorker.getRegistration()) ?? null
  } catch {
    return null
  }
}

function spelled(bytes: ArrayBuffer | null): string {
  if (bytes === null) return ''
  return btoa(String.fromCharCode(...new Uint8Array(bytes)))
    .replaceAll('+', '-')
    .replaceAll('/', '_')
    .replaceAll('=', '')
}

// This browser's address for that key: the one it has, or a new one. One made
// for another key — a deploy that has a new pair — opens nothing any more and
// is replaced. Null where the browser gives none.
export async function subscribeHere(publicKey: string): Promise<Subscription | null> {
  try {
    const worker = await readyWorker()
    if (worker === null || worker.pushManager === undefined) return null
    const had = await worker.pushManager.getSubscription()
    if (had !== null) {
      if (spelled(had.options.applicationServerKey) === publicKey) return had
      await had.unsubscribe()
    }
    return await worker.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: publicKey })
  } catch {
    return null
  }
}

// What the API is given: the address and the two keys an alert is locked with.
export function givenAddress(subscription: Subscription): { address: string; p256dh: string; auth: string } {
  return {
    address: subscription.endpoint,
    p256dh: spelled(subscription.getKey('p256dh')),
    auth: spelled(subscription.getKey('auth')),
  }
}

// Lets go of the address, and takes away what is still on the screen: the next
// person to sign in here is not shown the last one's. Never fails.
export async function forgetHere(): Promise<void> {
  try {
    const worker = await registration()
    if (worker === null) return
    for (const shown of (await worker.getNotifications?.()) ?? []) shown.close()
    await (await worker.pushManager?.getSubscription())?.unsubscribe()
  } catch {
    // The server sends nothing here any more, whatever the browser keeps.
  }
}

// --- a pressed alert's landing -----------------------------------------------------------

// What public/alerts-sw.js sends an open window, and what it waits to hear.
export const OPEN_AN_ALERT = 'open-an-alert'
export const OPENED = 'opened'
