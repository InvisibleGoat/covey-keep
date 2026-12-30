// CK-119 — alerts in the app, through its real route table with the REAL
// AuthProvider over the real session store, against the fake server in
// test-support/chatWorld.ts and the stand-in browser in test-support/push.ts:
// the card on Groups and Not now, You → Alerts, a chat's mute, where a pressed
// alert lands signed in and out, and this device kept in step with the sign-in.
// The browser's own question is put on a press and never otherwise.
import { act, cleanup, fireEvent, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, test, vi } from 'vitest'
import { OPEN_AN_ALERT, OPENED, PUT_AWAY_KEY } from '../lib/alertDevice'
import { RETURN_PATH_KEY } from '../lib/returnPath'
import { clearToken } from '../lib/session'
import {
  address,
  asked,
  chatOf,
  endWorld,
  go,
  haveAlerts,
  quiet,
  renderApp,
  resetWorld,
  said,
  stage,
  startWorld,
  thread,
  world,
} from '../test-support/chatWorld'
import { dropFocusToBody, gate, pressHeld } from '../test-support/focus'
import {
  ALERTS_KEY,
  ANDROID,
  IPAD,
  IPHONE,
  IPHONE_27,
  OTHER_KEY,
  stubDevice,
  stubPush,
  unstubPush,
} from '../test-support/push'

const FAILED = '⚠ Something went wrong. Nothing was changed — try again.'
const UNREACHABLE = "⚠ Couldn't reach the server. Check your connection and try again."
const REFUSED = "Alerts are blocked for CoveyKeep in this device's settings. Allow them there, then come back."
const MUTED = 'Alerts are muted. Nobody else can see this.'

const HOME_SCREEN_STEPS = [
  "Press Share. Don't see it? Press the three short lines or the three dots beside the web address first.",
  'Press Add to Home Screen, then Add. Don\'t see it? Scroll down.',
  'Open CoveyKeep from your Home Screen and sign in with the 6-digit code from your email.',
  'Press Turn on alerts.',
]
const HOME_SCREEN_KEYS = ['Share', 'the three short lines', 'the three dots', 'Add to Home Screen', 'Add', 'Home Screen', '6-digit code', 'Turn on alerts']

const MORE = 'More detailed instructions'
const parts = () => [...document.querySelectorAll('.detail-parts > :is(h3, h4)')].map((one) => one.textContent)

const card = () => screen.queryByRole('region', { name: /^Get alerts on/ })
const button = (name: string) => screen.getByRole<HTMLButtonElement>('button', { name })
const switchOf = (name: string) => screen.getByRole<HTMLButtonElement>('switch', { name })
const on = (name: string) => switchOf(name).getAttribute('aria-checked')
const writes = () => world.log.filter((call) => call.method !== 'GET').map((call) => [call.method, call.path, call.body])

async function openAt(at: string, heading: string) {
  renderApp(at)
  await screen.findByRole('heading', { level: 1, name: heading })
  await quiet()
}

async function press(control: HTMLElement) {
  control.focus()
  await act(async () => void fireEvent.click(control))
  await quiet()
}

beforeEach(() => startWorld())

afterEach(() => {
  cleanup()
  endWorld()
  unstubPush()
  Reflect.deleteProperty(navigator, 'maxTouchPoints')
  window.location.hash = ''
})

describe('a deploy with no alerts', () => {
  test('is asked nothing about them, and nothing of them is drawn', async () => {
    const push = stubPush({ has: { address: 'https://push.example/had', key: ALERTS_KEY } })
    await openAt('/groups', 'Groups')
    expect(card()).toBeNull()
    await go('/you')
    await screen.findByRole('heading', { level: 1, name: 'You' })
    await quiet()
    expect(screen.queryByRole('heading', { name: 'Alerts' })).toBeNull()
    await go('/groups/g-1/chat')
    await screen.findByRole('region', { name: 'Messages' })
    await quiet()
    expect(screen.queryByRole('button', { name: /alerts/i })).toBeNull()
    expect(asked(/alerts/)).toEqual([])
    expect(push.ask).not.toHaveBeenCalled()
  })
})

describe('the card on Groups', () => {
  test('its words, above the groups, and the browser asked nothing until the press', async () => {
    haveAlerts()
    const push = stubPush()
    await openAt('/groups', 'Groups')
    expect(within(card()!).getByRole('heading', { level: 2 }).textContent).toBe('Get alerts on this device?')
    expect(card()!.querySelector('p')?.textContent).toBe(
      'Hear about new messages, photos and invitations. An alert says where and who, not what a message says, unless you choose that.',
    )
    expect(within(card()!).getAllByRole('button').map((one) => one.textContent)).toEqual(['Turn on alerts', 'Not now', MORE])
    // Moved about, and read again: still nothing asked.
    await go('/gatherings')
    await quiet()
    await go('/groups')
    await screen.findByRole('heading', { level: 1, name: 'Groups' })
    await quiet()
    expect(push.ask).not.toHaveBeenCalled()
    expect(writes()).toEqual([])
    expect(asked(/^\/me\/alerts$/)).toHaveLength(1)
  })

  test('Turn on alerts asks the browser, gives the server the address, and goes', async () => {
    haveAlerts()
    const push = stubPush()
    await openAt('/groups', 'Groups')
    const hold = gate()
    stage('PUT', /^\/me\/alerts\/device$/, { hold })
    await pressHeld(button('Turn on alerts'), hold)
    expect(push.ask).toHaveBeenCalledTimes(1)
    expect(writes()).toEqual([
      ['PUT', '/me/alerts/device', { address: 'https://push.example/new-1', p256dh: expect.any(String), auth: expect.any(String) }],
    ])
    expect(card()).toBeNull()
    expect(document.activeElement).toBe(screen.getByRole('heading', { level: 1, name: 'Groups' }))
    // Nothing of the address is kept on the device or on the page.
    expect(JSON.stringify({ ...localStorage, ...sessionStorage })).not.toContain('push.example')
    expect(document.documentElement.outerHTML).not.toContain('push.example')
  })

  test('Not now is for good: no card on the next visit, and nothing sent', async () => {
    haveAlerts()
    const push = stubPush()
    await openAt('/groups', 'Groups')
    await press(button('Not now'))
    expect(card()).toBeNull()
    expect(document.activeElement).toBe(screen.getByRole('heading', { level: 1, name: 'Groups' }))
    expect(localStorage.getItem(PUT_AWAY_KEY)).toBe('yes')
    cleanup()
    await openAt('/groups', 'Groups')
    expect(card()).toBeNull()
    expect(writes()).toEqual([])
    expect(push.ask).not.toHaveBeenCalled()
  })

  test('refused in the browser: the card says where to change it, with Not now alone', async () => {
    haveAlerts()
    stubPush({ answer: 'denied' })
    await openAt('/groups', 'Groups')
    await press(button('Turn on alerts'))
    expect(within(card()!).getByRole('alert').textContent).toBe(REFUSED)
    expect(within(card()!).getAllByRole('button').map((one) => one.textContent)).toEqual(['Not now', MORE])
    expect(document.activeElement).toBe(button('Not now'))
    expect(writes()).toEqual([])
  })

  test('the browser’s question closed with no answer leaves the card as it was', async () => {
    haveAlerts()
    stubPush({ answer: 'default' })
    await openAt('/groups', 'Groups')
    await press(button('Turn on alerts'))
    expect(within(card()!).queryByRole('alert')).toBeNull()
    expect(document.activeElement).toBe(button('Turn on alerts'))
    expect(writes()).toEqual([])
  })

  test.each([
    ['the server refuses it', { status: 500 }, FAILED],
    ['the server is not reached', { network: true }, UNREACHABLE],
  ])('%s: the house’s line, the address let go of, and the button ready again', async (_, how, line) => {
    haveAlerts()
    const push = stubPush()
    await openAt('/groups', 'Groups')
    stage('PUT', /^\/me\/alerts\/device$/, how)
    await press(button('Turn on alerts'))
    expect(within(card()!).getByRole('alert').textContent).toBe(line)
    expect(push.address).toBeNull()
    expect(document.activeElement).toBe(button('Turn on alerts'))
    await press(button('Turn on alerts'))
    expect(card()).toBeNull()
  })

  test('on an iPhone and an iPad in the browser it says how to add the app, and offers no button to turn on', async () => {
    haveAlerts()
    stubDevice(IPHONE, 5)
    await openAt('/groups', 'Groups')
    expect(within(card()!).getByRole('heading', { level: 2 }).textContent).toBe('Get alerts on your iPhone')
    expect(card()!.querySelector('p')?.textContent).toBe('Add CoveyKeep to your Home Screen first:')
    expect(within(card()!).getAllByRole('listitem').map((one) => one.textContent)).toEqual(HOME_SCREEN_STEPS)
    expect([...card()!.querySelectorAll('.step-key')].map((one) => one.textContent)).toEqual(HOME_SCREEN_KEYS)
    expect(within(card()!).getAllByRole('button').map((one) => one.textContent)).toEqual([MORE, 'Not now'])
    cleanup()
    stubDevice(IPAD, 5)
    await openAt('/groups', 'Groups')
    expect(within(card()!).getByRole('heading', { level: 2 }).textContent).toBe('Get alerts on your iPad')
    await press(button('Not now'))
    cleanup()
    await openAt('/groups', 'Groups')
    expect(card()).toBeNull()
  })

  test('not where they are on already, were told no before, or can’t work', async () => {
    haveAlerts({ device: { on: true, shows_words: false } })
    stubPush({ permission: 'granted', has: { address: 'https://push.example/had', key: ALERTS_KEY } })
    await openAt('/groups', 'Groups')
    expect(card()).toBeNull()
    cleanup()
    haveAlerts()
    stubPush({ permission: 'denied' })
    await openAt('/groups', 'Groups')
    expect(card()).toBeNull()
    cleanup()
    unstubPush()
    vi.stubGlobal('PushManager', undefined)
    await openAt('/groups', 'Groups')
    expect(card()).toBeNull()
  })

  test('on the empty screen too', async () => {
    haveAlerts()
    stubPush()
    world.groups = {}
    await openAt('/groups', 'No groups yet')
    expect(card()).not.toBeNull()
    await press(button('Not now'))
    expect(document.activeElement).toBe(screen.getByRole('heading', { level: 1, name: 'No groups yet' }))
  })
})

describe('More detailed instructions', () => {
  test('closed at first; a press opens the steps for this iPhone and another puts them away, the short ones as they were', async () => {
    haveAlerts()
    stubDevice(IPHONE_27, 5)
    await openAt('/groups', 'Groups')
    expect(button(MORE).getAttribute('aria-expanded')).toBe('false')
    expect(parts()).toEqual([])
    await press(button(MORE))
    expect(button(MORE).getAttribute('aria-expanded')).toBe('true')
    expect(document.activeElement).toBe(button(MORE))
    expect(parts()).toEqual([
      'Put CoveyKeep on your Home Screen',
      'Open CoveyKeep from your Home Screen',
      'Turn on alerts',
      "Pressed Don't Allow by mistake?",
    ])
    const steps = within(card()!).getAllByRole('listitem').map((one) => one.textContent)
    expect(steps.slice(0, 4)).toEqual(HOME_SCREEN_STEPS)
    expect(steps[4]).toContain('Press the three short lines on its left.')
    // The words' own marks are never shown, and a picture is never read out.
    expect(card()!.textContent).not.toContain('**')
    for (const picture of card()!.querySelectorAll('.step-pic')) expect(picture.getAttribute('aria-hidden')).toBe('true')
    await press(button(MORE))
    expect(parts()).toEqual([])
  })

  test('on an Android phone: how to turn them on, and what to do where they are blocked', async () => {
    haveAlerts()
    stubDevice(ANDROID, 5)
    const push = stubPush({ answer: 'denied' })
    await openAt('/groups', 'Groups')
    await press(button(MORE))
    expect(parts()).toEqual([
      'Turn on alerts',
      'If alerts are blocked',
      'Still no alerts?',
      'Want CoveyKeep beside your other apps?',
    ])
    expect(push.ask).not.toHaveBeenCalled()
    // Told no: closed again, and then what to do about that alone.
    await press(button('Turn on alerts'))
    expect(parts()).toEqual([])
    await press(button(MORE))
    expect(parts()).toEqual(['If alerts are blocked', 'Still no alerts?'])
  })

  test('on You: beside the switch while it is off, and where alerts are blocked', async () => {
    haveAlerts()
    stubDevice(ANDROID, 5)
    stubPush()
    await openAt('/you', 'You')
    await press(button(MORE))
    expect(screen.getByRole('region', { name: 'Alerts' }).textContent).toContain('press the switch beside On this device')
    await press(switchOf('On this device'))
    expect(screen.queryByRole('button', { name: MORE })).toBeNull()
    cleanup()
    stubPush({ permission: 'denied' })
    await openAt('/you', 'You')
    await press(button(MORE))
    expect(parts()).toEqual(['If alerts are blocked', 'Still no alerts?'])
    cleanup()
    unstubPush()
    vi.stubGlobal('PushManager', undefined)
    stubDevice(IPHONE_27, 5)
    await openAt('/you', 'You')
    await press(button(MORE))
    expect(document.querySelectorAll('.detail-parts > h4')).toHaveLength(4)
  })
})

describe('You → Alerts', () => {
  test('off here: the device’s switch, the four kinds and quiet hours, as they are at first', async () => {
    haveAlerts()
    stubPush()
    await openAt('/you', 'You')
    const section = screen.getByRole('region', { name: 'Alerts' })
    expect(within(section).getAllByRole('switch').map((one) => [document.getElementById(one.getAttribute('aria-labelledby')!)?.textContent, one.getAttribute('aria-checked')])).toEqual([
      ['On this device', 'false'],
      ['Messages', 'true'],
      ['Photos', 'true'],
      ['Invitations', 'true'],
      ['Requests to join', 'true'],
      ['Quiet hours', 'false'],
    ])
    expect(document.getElementById(switchOf('Quiet hours').getAttribute('aria-describedby')!)?.textContent).toBe(
      "No alerts between these times. You'll still see what's new in the app.",
    )
    expect(within(section).queryByLabelText('From')).toBeNull()
  })

  test('On this device: asked inside the press, then what messages say is offered, off; and off again', async () => {
    haveAlerts()
    const push = stubPush()
    await openAt('/you', 'You')
    expect(push.ask).not.toHaveBeenCalled()
    const hold = gate()
    stage('PUT', /^\/me\/alerts\/device$/, { hold })
    const pressed = switchOf('On this device')
    pressed.focus()
    fireEvent.click(pressed)
    // Nothing moves before the server has answered.
    await waitFor(() => expect(asked(/device/, 'PUT')).toHaveLength(1))
    expect([on('On this device'), pressed.disabled]).toEqual(['false', true])
    dropFocusToBody()
    await act(async () => hold.release())
    await quiet()
    expect(on('On this device')).toBe('true')
    expect(document.activeElement).toBe(switchOf('On this device'))
    expect(on('Show what messages say')).toBe('false')
    expect(
      document.getElementById(switchOf('Show what messages say').getAttribute('aria-describedby')!)?.textContent,
    ).toBe("Anyone who can see this device's screen can read them.")
    await press(switchOf('Show what messages say'))
    expect(on('Show what messages say')).toBe('true')
    await press(switchOf('On this device'))
    expect(on('On this device')).toBe('false')
    expect(screen.queryByRole('switch', { name: 'Show what messages say' })).toBeNull()
    expect(push.address).toBeNull()
    expect(writes().slice(1)).toEqual([
      ['PATCH', '/me/alerts/device', { shows_words: true }],
      ['DELETE', '/me/alerts/device', undefined],
    ])
  })

  test('each kind on its own, a refusal beneath its own switch with nothing moved', async () => {
    haveAlerts()
    stubPush()
    await openAt('/you', 'You')
    await press(switchOf('Photos'))
    await press(switchOf('Requests to join'))
    expect([on('Messages'), on('Photos'), on('Invitations'), on('Requests to join')]).toEqual([
      'true',
      'false',
      'true',
      'false',
    ])
    expect(writes()).toEqual([
      ['PATCH', '/me/alerts', { photos: false }],
      ['PATCH', '/me/alerts', { requests: false }],
    ])
    stage('PATCH', /^\/me\/alerts$/, { status: 500 })
    await press(switchOf('Messages'))
    expect(on('Messages')).toBe('true')
    const line = screen.getByRole('alert')
    expect(line.textContent).toBe(FAILED)
    expect(line.parentElement?.contains(switchOf('Messages'))).toBe(true)
    expect(document.activeElement).toBe(switchOf('Messages'))
    await press(switchOf('Messages'))
    expect(screen.queryByRole('alert')).toBeNull()
    expect(on('Messages')).toBe('false')
  })

  test('Quiet hours: on from ten to seven, the two times saved once changed, never the same, and off', async () => {
    haveAlerts()
    stubPush()
    await openAt('/you', 'You')
    await press(switchOf('Quiet hours'))
    const from = screen.getByLabelText<HTMLInputElement>('From')
    const to = screen.getByLabelText<HTMLInputElement>('To')
    expect([from.type, from.value, to.type, to.value]).toEqual(['time', '22:00', 'time', '07:00'])
    fireEvent.change(from, { target: { value: '21:30' } })
    expect(asked(/^\/me\/alerts$/, 'PATCH')).toHaveLength(1)
    await act(async () => void fireEvent.blur(from))
    await quiet()
    // Not saved again for nothing, nor where the two are the same or one is not there.
    await act(async () => void fireEvent.blur(from))
    fireEvent.change(to, { target: { value: '21:30' } })
    await act(async () => void fireEvent.blur(to))
    expect(screen.getByRole('alert').textContent).toBe('⚠ Choose two different times.')
    fireEvent.change(to, { target: { value: '' } })
    await act(async () => void fireEvent.blur(to))
    await quiet()
    expect(screen.queryByRole('alert')).toBeNull()
    fireEvent.change(to, { target: { value: '08:00' } })
    // Left alone, it is saved by itself.
    await waitFor(() => expect(asked(/^\/me\/alerts$/, 'PATCH')).toHaveLength(3))
    await quiet()
    await press(switchOf('Quiet hours'))
    expect(screen.queryByLabelText('From')).toBeNull()
    expect(writes().map(([, , body]) => body)).toEqual([
      { quiet_hours: { from: '22:00', to: '07:00' } },
      { quiet_hours: { from: '21:30', to: '07:00' } },
      { quiet_hours: { from: '21:30', to: '08:00' } },
      { quiet_hours: null },
    ])
  })

  test('told no, before or by this press: the line that says where to change it, and no switch', async () => {
    haveAlerts()
    stubPush({ permission: 'denied' })
    await openAt('/you', 'You')
    const section = () => screen.getByRole('region', { name: 'Alerts' })
    expect(within(section()).getByRole('status').textContent).toBe(REFUSED)
    expect(screen.queryByRole('switch', { name: 'On this device' })).toBeNull()
    expect(on('Messages')).toBe('true')
    cleanup()
    stubPush({ answer: 'denied' })
    await openAt('/you', 'You')
    await press(switchOf('On this device'))
    expect(within(section()).getByRole('status').textContent).toBe(REFUSED)
    expect(screen.queryByRole('switch', { name: 'On this device' })).toBeNull()
    expect(writes()).toEqual([])
  })

  test('on an iPhone in the browser the steps to add it, and in a browser that can’t neither, the choices still there', async () => {
    haveAlerts()
    stubDevice(IPHONE, 5)
    await openAt('/you', 'You')
    const steps = screen.getByRole('heading', { level: 3, name: 'Get alerts on your iPhone' }).parentElement!
    expect(within(steps).getAllByRole('listitem').map((one) => one.textContent)).toEqual(HOME_SCREEN_STEPS)
    expect(screen.queryByRole('switch', { name: 'On this device' })).toBeNull()
    expect(on('Messages')).toBe('true')
    cleanup()
    stubDevice('Mozilla/5.0 (Macintosh)', 0)
    await openAt('/you', 'You')
    expect(screen.queryByRole('heading', { level: 3 })).toBeNull()
    expect(screen.queryByRole('switch', { name: 'On this device' })).toBeNull()
    expect(on('Messages')).toBe('true')
  })

  test('a read that failed says so, and Try again', async () => {
    haveAlerts()
    stubPush()
    stage('GET', /^\/me\/alerts$/, { status: 500, always: true })
    await openAt('/you', 'You')
    expect(screen.getByRole('alert').textContent).toBe("⚠ Your alerts couldn't be loaded just now.")
    await press(button('Try again'))
    expect(document.activeElement).toBe(button('Try again'))
    world.staged = []
    await press(button('Try again'))
    expect(document.activeElement).toBe(screen.getByRole('heading', { level: 2, name: 'Alerts' }))
    expect(on('Messages')).toBe('true')
  })
})

describe('a chat’s mute', () => {
  test('mutes this chat alone and turns it back on, and says nobody else can see it', async () => {
    haveAlerts()
    stubPush()
    await openAt('/groups/g-1/chat', 'The Lees')
    expect(screen.queryByText(MUTED)).toBeNull()
    const hold = gate()
    stage('PUT', /mute$/, { hold })
    await pressHeld(button('Mute alerts'), hold)
    expect(screen.getByText(MUTED).closest('[role="status"]')).not.toBeNull()
    expect(document.activeElement).toBe(button('Turn alerts back on'))
    await go('/gatherings/x-1/chat')
    await screen.findByRole('heading', { level: 1, name: 'Dinner' })
    await quiet()
    expect(screen.queryByText(MUTED)).toBeNull()
    await press(button('Mute alerts'))
    await go('/groups/g-1/chat')
    await screen.findByRole('heading', { level: 1, name: 'The Lees' })
    await quiet()
    await press(button('Turn alerts back on'))
    expect(screen.queryByText(MUTED)).toBeNull()
    expect(writes().filter(([, path]) => String(path).endsWith('/mute'))).toEqual([
      ['PUT', '/groups/g-1/chat/mute', { on: true }],
      ['PUT', '/gatherings/x-1/chat/mute', { on: true }],
      ['PUT', '/groups/g-1/chat/mute', { on: false }],
    ])
  })

  test('is offered where this device has them off or can’t, and a change that didn’t land says so', async () => {
    haveAlerts({ muted: { groups: [], gatherings: ['x-1'] } })
    await openAt('/gatherings/x-1/chat', 'Dinner')
    expect(screen.getByText(MUTED)).toBeTruthy()
    stage('PUT', /mute$/, { network: true })
    await press(button('Turn alerts back on'))
    expect(screen.getByText(MUTED)).toBeTruthy()
    expect(screen.getByText(/Couldn't reach the server/).textContent).toBe(UNREACHABLE)
    expect(document.activeElement).toBe(button('Turn alerts back on'))
  })
})

describe('a pressed alert', () => {
  const opens = (to: unknown) => ({ type: OPEN_AN_ALERT, to })

  test('lands in the window that is open, at its message, and says so', async () => {
    haveAlerts()
    const push = stubPush()
    chatOf('group:g-1').items = [said('m-1', 9), said('m-2', 5), said('m-3', 1)]
    await openAt('/gatherings', 'Your gatherings')
    expect(await push.say(opens('/groups/g-1/chat?at=m-2'))).toEqual([OPENED])
    await screen.findByRole('region', { name: 'Messages' })
    await quiet()
    expect(address).toBe('/groups/g-1/chat?at=m-2')
    expect(thread().querySelector('.lit')?.textContent).toContain('m-2')
  })

  test('lands at another message of the chat already on the screen, lit again', async () => {
    haveAlerts()
    const push = stubPush()
    chatOf('group:g-1').items = [said('m-1', 9), said('m-2', 5)]
    await openAt('/groups/g-1/chat?at=m-1', 'The Lees')
    expect(thread().querySelector('.lit')?.textContent).toContain('m-1')
    await push.say(opens('/groups/g-1/chat?at=m-2'))
    await quiet()
    expect(address).toBe('/groups/g-1/chat?at=m-2')
    expect(thread().querySelector('.lit')?.textContent).toContain('m-2')
  })

  test.each([
    '/gatherings/x-1/chat?at=m-1',
    '/gatherings/x-1#photos',
    '/gatherings/x-1',
    '/groups/g-1/people',
    '/groups/g-1',
  ])('lands at %s', async (to) => {
    haveAlerts()
    const push = stubPush()
    await openAt('/groups', 'Groups')
    expect(await push.say(opens(to))).toEqual([OPENED])
    await quiet()
    expect(address).toBe(to)
  })

  test('anything but an address in the app is ignored, unanswered', async () => {
    haveAlerts()
    const push = stubPush()
    await openAt('/groups', 'Groups')
    for (const said of [
      opens('https://evil.example/'),
      opens('//evil.example'),
      opens('/\\evil.example'),
      opens('/groups#a#token=x y'),
      opens(7),
      { type: 'something', to: '/you' },
      null,
      'open-an-alert',
    ]) {
      expect(await push.say(said)).toEqual([])
    }
    expect(address).toBe('/groups')
  })

  test('with nobody signed in it waits for the sign-in, and lands where it was going', async () => {
    const push = stubPush()
    clearToken()
    renderApp('/')
    await screen.findByRole('heading', { level: 1 })
    expect(await push.say(opens('/groups/g-1/chat?at=m-2'))).toEqual([OPENED])
    await waitFor(() => expect(address).toBe('/'))
    expect(JSON.parse(localStorage.getItem(RETURN_PATH_KEY) ?? 'null')?.path).toBe('/groups/g-1/chat?at=m-2')
    chatOf('group:g-1').items = [said('m-2', 5)]
    // The callback reads the browser's own fragment.
    window.location.hash = '#token=session-new'
    await go('/auth/callback')
    await screen.findByRole('region', { name: 'Messages' })
    await quiet()
    expect(address).toBe('/groups/g-1/chat?at=m-2')
  })

  test('and where the sign-in ended with the app open, though the page left behind is not kept', async () => {
    haveAlerts()
    const push = stubPush()
    await openAt('/you', 'You')
    act(() => clearToken())
    await waitFor(() => expect(address).toBe('/'))
    expect(localStorage.getItem(RETURN_PATH_KEY)).toBeNull()
    await push.say(opens('/groups/g-1/chat?at=m-2'))
    await waitFor(() => expect(address).toBe('/'))
    expect(JSON.parse(localStorage.getItem(RETURN_PATH_KEY) ?? 'null')?.path).toBe('/groups/g-1/chat?at=m-2')
  })
})

describe('this device and the sign-in', () => {
  const HAD = 'https://push.example/had'

  test('on: the address is sent again once a page load, the same or a new one, and nobody is asked', async () => {
    haveAlerts({ device: { on: true, shows_words: true } })
    const same = stubPush({ permission: 'granted', has: { address: HAD, key: ALERTS_KEY } })
    await openAt('/groups', 'Groups')
    await go('/you')
    await quiet()
    const sent = (address: string) => [
      'PATCH',
      '/me/alerts/device',
      { subscription: { address, p256dh: expect.any(String), auth: expect.any(String) } },
    ]
    expect(writes()).toEqual([sent(HAD)])
    expect(same.ask).not.toHaveBeenCalled()
    cleanup()
    // The browser dropped it, or the deploy has a new pair: a new address.
    for (const has of [null, { address: HAD, key: OTHER_KEY }]) {
      endWorld()
      startWorld()
      resetWorld()
      haveAlerts({ device: { on: true, shows_words: false } })
      const push = stubPush({ permission: 'granted', has })
      await openAt('/groups', 'Groups')
      await waitFor(() => expect(writes()).toEqual([sent('https://push.example/new-1')]))
      expect(push.ask).not.toHaveBeenCalled()
      cleanup()
    }
  })

  test('on, and the permission taken away since: turned off here', async () => {
    haveAlerts({ device: { on: true, shows_words: false } })
    stubPush({ permission: 'denied' })
    await openAt('/groups', 'Groups')
    await waitFor(() => expect(writes()).toEqual([['DELETE', '/me/alerts/device', undefined]]))
    await go('/you')
    await quiet()
    expect(screen.getByText(REFUSED)).toBeTruthy()
  })

  test('off, with an address still in the browser: let go of, with nothing sent', async () => {
    haveAlerts()
    const push = stubPush({ permission: 'granted', has: { address: HAD, key: ALERTS_KEY } })
    await openAt('/groups', 'Groups')
    await waitFor(() => expect(push.unsubscribed).toEqual([HAD]))
    expect(writes()).toEqual([])
    // Offered again: the browser has said yes already and is not asked twice by itself.
    expect(card()).not.toBeNull()
  })

  test('a session that ends, by its person or by the server, lets go of it and clears the screen', async () => {
    haveAlerts({ device: { on: true, shows_words: false } })
    const push = stubPush({ permission: 'granted', has: { address: HAD, key: ALERTS_KEY } })
    await openAt('/you', 'You')
    await waitFor(() => expect(writes()).toHaveLength(1))
    await press(button('Sign out'))
    await waitFor(() => expect(push.unsubscribed).toEqual([HAD]))
    expect(push.shown).toEqual([{ closed: true }])
  })
})
