// Alerts (CK-119; decisions/2026-12-26-alerts.md — the surface for
// backend/app/api/alerts.py): what the caller chose, whether this device has
// them on, and which chats they muted. One answer, in the page's memory alone,
// read as the frame opens and again as You does; every change's own answer
// takes its place. What this device can do is lib/alertDevice.ts's.
//
// WHERE THE DEPLOY HAS THEM OFF (`alerts_offered` anything but exactly true, an
// older API that sends none included) nothing here is asked and nothing of
// alerts is drawn.
//
// THE DEVICE AND THE SIGN-IN. Once a page load, after the first answer, the two
// are brought back in step (`settle`): an address the browser has changed is
// sent again; alerts the server ended here, or another person's, are let go of
// in the browser too; and a device whose permission was taken away is turned
// off. A session that ends — a sign-out, or one the server ended — lets go of
// the address and takes away what is still on the screen.
//
// Every line of copy is here, the approved words (Steven, 2026-12-26, and
// Share's hint 2026-12-30) as written, but for the detailed steps', which are
// lib/alertSteps.ts's. Nothing is logged, and no address is kept, shown or said.
import { useSyncExternalStore } from 'react'
import type { Person } from '../auth/context'
import { PRODUCT_NAME } from '../brand'
import { deviceCan, forgetHere, givenAddress, subscribeHere, type Subscription } from './alertDevice'
import { authFetch } from './api'
import type { ChatPlace } from './chat'
import { CHANGE_FAILED } from './outsideInvitations'
import { getToken, subscribe as subscribeSession } from './session'
import { ACCEPT_UNREACHABLE } from './terms'

export interface QuietHours {
  from: string
  to: string
}

export const KINDS = ['messages', 'photos', 'invitations', 'requests'] as const
export type AlertKind = (typeof KINDS)[number]

export type Choices = Record<AlertKind, boolean> & { quiet_hours: QuietHours | null }

export interface Alerts extends Choices {
  public_key: string
  device: { on: boolean; shows_words: boolean }
  muted: { groups: string[]; gatherings: string[] }
}

// Exactly true, as plansOffered is: an API that doesn't say offers none.
export function alertsOffered(person: Person | null): boolean {
  return person?.alerts_offered === true
}

// --- the answer, held ----------------------------------------------------------------

export type Held = { status: 'loading' } | { status: 'failed' } | { status: 'loaded'; alerts: Alerts }

const LOADING: Held = { status: 'loading' }

let held: Held = LOADING
let session = 0
let asking = false
let settled = false
const listeners = new Set<() => void>()

function publish(next: Held): void {
  held = next
  for (const listener of [...listeners]) listener()
}

function change(next: Partial<Alerts>): void {
  if (held.status === 'loaded') publish({ status: 'loaded', alerts: { ...held.alerts, ...next } })
}

subscribeSession(() => {
  session += 1
  asking = false
  settled = false
  publish(LOADING)
  if (getToken() === null) void forgetHere()
})

export function alertsNow(): Held {
  return held
}

export function useAlerts(): Held {
  return useSyncExternalStore((listener) => {
    listeners.add(listener)
    return () => {
      listeners.delete(listener)
    }
  }, alertsNow)
}

// Reads it again; what is held stands until the answer lands. True where it did.
export async function askAlerts(): Promise<boolean> {
  if (asking) return false
  asking = true
  const asked = session
  let alerts: Alerts | null = null
  try {
    const response = await authFetch('/me/alerts')
    if (response.ok) alerts = (await response.json()) as Alerts
  } catch {
    // Unreachable: said by whoever draws it.
  }
  if (asked !== session) return false
  asking = false
  if (alerts === null) {
    if (held.status !== 'loaded') publish({ status: 'failed' })
    return false
  }
  publish({ status: 'loaded', alerts })
  if (!settled) {
    settled = true
    await settle(alerts, asked)
  }
  return true
}

async function settle(alerts: Alerts, asked: number): Promise<void> {
  if (!alerts.device.on) return forgetHere()
  if (deviceCan() !== 'can' || Notification.permission !== 'granted') {
    await turnOffHere()
    return
  }
  const subscription = await subscribeHere(alerts.public_key)
  // A browser that gives none just now may give one next time.
  if (subscription === null || asked !== session) return
  await send('PATCH', '/me/alerts/device', { subscription: givenAddress(subscription) })
}

// --- the calls -------------------------------------------------------------------------

export type Outcome = 'ok' | 'gone' | 'failed' | 'unreachable'

type Sent = { outcome: 'ok'; body: unknown } | { outcome: Exclude<Outcome, 'ok'> }

async function send(method: string, path: string, body?: unknown): Promise<Sent> {
  try {
    const response = await authFetch(path, {
      method,
      ...(body === undefined
        ? {}
        : { headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }),
    })
    if (response.ok) return { outcome: 'ok', body: response.status === 204 ? null : await response.json() }
    // This sign-in has no device on any more, or there is no such chat to it.
    return { outcome: response.status === 409 || response.status === 404 ? 'gone' : 'failed' }
  } catch {
    return { outcome: 'unreachable' }
  }
}

export type TurnedOn = 'on' | 'refused' | 'leftOpen' | 'failed' | 'unreachable'

// Called inside the press: the browser asks its own question then and never
// otherwise. `leftOpen` is that question closed with no answer.
export async function turnOnHere(publicKey: string): Promise<TurnedOn> {
  let permission: NotificationPermission
  try {
    permission = await Notification.requestPermission()
  } catch {
    return 'failed'
  }
  if (permission === 'denied') return 'refused'
  if (permission !== 'granted') return 'leftOpen'
  const asked = session
  const subscription: Subscription | null = await subscribeHere(publicKey)
  if (subscription === null) return 'failed'
  const sent = await send('PUT', '/me/alerts/device', givenAddress(subscription))
  if (sent.outcome !== 'ok') {
    // An address nobody will send to is not kept in the browser.
    await forgetHere()
    return sent.outcome === 'unreachable' ? 'unreachable' : 'failed'
  }
  if (asked === session) change({ device: sent.body as Alerts['device'] })
  return 'on'
}

export async function turnOffHere(): Promise<Outcome> {
  const { outcome } = await send('DELETE', '/me/alerts/device')
  if (outcome !== 'ok') return outcome
  change({ device: { on: false, shows_words: false } })
  await forgetHere()
  return 'ok'
}

export async function showWords(shows_words: boolean): Promise<Outcome> {
  const sent = await send('PATCH', '/me/alerts/device', { shows_words })
  if (sent.outcome === 'ok') change({ device: sent.body as Alerts['device'] })
  if (sent.outcome === 'gone') change({ device: { on: false, shows_words: false } })
  return sent.outcome
}

export async function choose(choice: Partial<Choices>): Promise<Outcome> {
  const sent = await send('PATCH', '/me/alerts', choice)
  if (sent.outcome === 'ok') change(sent.body as Choices)
  return sent.outcome
}

export function isMuted(alerts: Alerts, place: ChatPlace): boolean {
  return (place.kind === 'group' ? alerts.muted.groups : alerts.muted.gatherings).includes(place.id)
}

export async function mute(place: ChatPlace, on: boolean): Promise<Outcome> {
  const which = place.kind === 'group' ? 'groups' : 'gatherings'
  const { outcome } = await send('PUT', `/${which}/${place.id}/chat/mute`, { on })
  if (outcome === 'ok' && held.status === 'loaded') {
    const { muted } = held.alerts
    const others = muted[which].filter((id) => id !== place.id)
    change({ muted: { ...muted, [which]: on ? [...others, place.id] : others } })
  }
  return outcome
}

// --- the words ---------------------------------------------------------------------------

export const ALERTS = 'Alerts'
export const ASK_HEADING = 'Get alerts on this device?'
export const ASK_LINE =
  'Hear about new messages, photos and invitations. An alert says where and who, not what a message says, unless you choose that.'
export const TURN_ON = 'Turn on alerts'
export const NOT_NOW = 'Not now'

export function homeScreenHeading(device: 'iPhone' | 'iPad'): string {
  return `Get alerts on your ${device}`
}
// The steps beneath it, components/HomeScreenSteps.tsx's: what to press stands
// out, and a hint says what to do where it can't be seen.
export const HOME_SCREEN_LINE = `Add ${PRODUCT_NAME} to your Home Screen first:`
export const SHARE = 'Share'
// Safari hides Share behind three short lines in 27 and three dots in 26. Both
// are drawn, and said to who can't see them.
export const SHARE_HINT = ["Don't see it? Press", 'the three short lines', 'or', 'the three dots', 'beside the web address first.'] as const
export const ADD_TO_HOME_SCREEN = 'Add to Home Screen'
export const ADD = 'Add'
export const ADD_HINT = "Don't see it? Scroll down."
export const HOME_SCREEN = 'Home Screen'
export const CODE = '6-digit code'

export const REFUSED_LINE = `Alerts are blocked for ${PRODUCT_NAME} in this device's settings. Allow them there, then come back.`

export const ON_THIS_DEVICE = 'On this device'
export const SHOW_WORDS = 'Show what messages say'
export const SHOW_WORDS_HINT = "Anyone who can see this device's screen can read them."
export const KIND_LABELS: Record<AlertKind, string> = {
  messages: 'Messages',
  photos: 'Photos',
  invitations: 'Invitations',
  requests: 'Requests to join',
}
export const QUIET_HOURS = 'Quiet hours'
export const QUIET_HOURS_HINT = "No alerts between these times. You'll still see what's new in the app."
export const FROM = 'From'
export const TO = 'To'
export const SAME_TIMES = 'Choose two different times.'
// What the times are as they are turned on, until the person changes them.
export const FIRST_QUIET_HOURS: QuietHours = { from: '22:00', to: '07:00' }

export const MUTE = 'Mute alerts'
export const UNMUTE = 'Turn alerts back on'
export const MUTED_LINE = 'Alerts are muted. Nobody else can see this.'

export const ALERTS_FAILED = "Your alerts couldn't be loaded just now."
export const TRY_AGAIN = 'Try again'

// The house's lines for a change that didn't land.
export function changeLine(outcome: 'failed' | 'gone' | 'unreachable'): string {
  return outcome === 'unreachable' ? ACCEPT_UNREACHABLE : CHANGE_FAILED
}
