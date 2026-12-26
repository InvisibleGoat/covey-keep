// CK-117 — the emoji button beside Send and its panel (THE DESIGN I), through
// the app's real route table: where a press puts one, what closes it, where
// focus goes on a computer and on a phone, the one tab stop and the arrows.
//
// jsdom has no layout, so every emoji of a group reads as one row: the rows a
// browser draws are stubbed where a test needs them. A pointer's press is a
// mousedown, focus moving unless that is prevented, then a click with a detail
// of 1; the keyboard's is a click with none.
import { act, cleanup, createEvent, fireEvent, screen, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, test, vi } from 'vitest'
import { EMOJI_GROUPS } from '../lib/emoji'
import {
  asked,
  box,
  chatOf,
  check,
  CHECKED,
  endWorld,
  openChatAt,
  quiet,
  said,
  sendButton,
  stage,
  startWorld,
  stubGeometry,
  stubScreen,
  thread,
  type,
} from '../test-support/chatWorld'

const COUNT = EMOJI_GROUPS.reduce((sum, group) => sum + group.emoji.length, 0)
const button = () => screen.getByRole<HTMLButtonElement>('button', { name: 'Add an emoji' })
const panel = () => screen.queryByRole('group', { name: 'Emoji' })
const one = (name: string) => within(panel()!).getByRole<HTMLButtonElement>('button', { name })
const all = () => within(panel()!).getAllByRole<HTMLButtonElement>('button')
const focused = () => document.activeElement?.getAttribute('aria-label')

function press(element: HTMLElement) {
  const down = createEvent.mouseDown(element)
  fireEvent(element, down)
  if (!down.defaultPrevented) act(() => element.focus())
  fireEvent.click(element, { detail: 1 })
}
const byKeyboard = (element: HTMLElement) => {
  act(() => element.focus())
  fireEvent.click(element, { detail: 0 })
}
const key = (name: string) => fireEvent.keyDown(document.activeElement!, { key: name })

beforeEach(() => startWorld({ hover: true }))
afterEach(() => {
  cleanup()
  endWorld()
})

describe('the button and the panel', () => {
  test.each(['/groups/g-1/chat', '/gatherings/x-1/chat'])('beside Send on %s, closed until it is pressed', async (at) => {
    await openChatAt(at)
    expect(button().nextElementSibling).toBe(sendButton())
    expect(button().getAttribute('aria-expanded')).toBe('false')
    expect(panel()).toBeNull()
    press(button())
    expect(button().getAttribute('aria-expanded')).toBe('true')
    expect(document.getElementById(button().getAttribute('aria-controls')!)).toBe(panel())
    // The six groups, each named, and every emoji a button with a name.
    expect(within(panel()!).getAllByRole('group').map((group) => group.getAttribute('aria-label'))).toEqual(
      EMOJI_GROUPS.map((group) => group.name),
    )
    expect(all()).toHaveLength(COUNT)
    expect(one('Party popper').textContent).toBe('🎉')
  })

  test('it asks for nothing and keeps nothing on the device', async () => {
    await openChatAt('/groups/g-1/chat')
    const before = asked(/./).length
    const stored = [localStorage.length, sessionStorage.length]
    press(button())
    press(one('Pie'))
    await quiet()
    expect(asked(/./)).toHaveLength(before)
    expect([localStorage.length, sessionStorage.length]).toEqual(stored)
  })

  test('opening it moves nothing in the thread', async () => {
    chatOf('group:g-1').items = Array.from({ length: 12 }, (_, n) => said(`a${n}`, 60 - n))
    const scroll = stubGeometry()
    await openChatAt('/groups/g-1/chat')
    await scroll.at(330)
    press(button())
    expect(scroll.top).toBe(330)
    expect(thread().contains(panel())).toBe(false)
  })
})

describe('where a press puts it', () => {
  test('where the caret is, one after another, the panel left open', async () => {
    await openChatAt('/groups/g-1/chat')
    type('Happy birthday Dad')
    box().setSelectionRange(5, 5)
    press(button())
    press(one('Birthday cake'))
    expect(box().value).toBe('Happy🎂 birthday Dad')
    expect(box().selectionStart).toBe(7)
    press(one('Red heart'))
    expect(box().value).toBe('Happy🎂❤️ birthday Dad')
    expect(box().selectionStart).toBe(9)
    expect(panel()).not.toBeNull()
  })

  test('in place of what is selected', async () => {
    await openChatAt('/groups/g-1/chat')
    type('See you at noon')
    box().setSelectionRange(8, 15)
    press(button())
    press(one('Waving'))
    expect(box().value).toBe('See you 👋')
    expect([box().selectionStart, box().selectionEnd]).toEqual([10, 10])
  })

  test('it is what is sent, and counts as typing', async () => {
    await openChatAt('/groups/g-1/chat')
    press(button())
    press(one('Turkey'))
    await check()
    expect(asked(CHECKED).at(-1)!.path).toContain(' typing=1')
    fireEvent.click(sendButton())
    await quiet()
    expect(asked(/\/chat$/, 'POST').map((call) => call.body)).toEqual([{ body: '🦃' }])
  })

  test('one that takes the words past 4,000 is answered as typed words are, and nothing is lost', async () => {
    stage('POST', /\/chat$/, { status: 422, body: { detail: [{ loc: ['body', 'body'], type: 'string_too_long', msg: 'too long' }] } })
    await openChatAt('/groups/g-1/chat')
    type('a'.repeat(4000))
    box().setSelectionRange(4000, 4000)
    press(button())
    press(one('Turkey'))
    fireEvent.click(sendButton())
    await quiet()
    expect(screen.getByRole('alert').textContent).toMatch(/That message is too long/)
    expect(box().value).toBe(`${'a'.repeat(4000)}🦃`)
  })
})

describe('what closes it', () => {
  test('a second press, Escape in the panel, Escape in the box, and Send', async () => {
    await openChatAt('/groups/g-1/chat')
    press(button())
    press(button())
    expect(panel()).toBeNull()

    byKeyboard(button())
    key('Escape')
    expect(panel()).toBeNull()
    expect(document.activeElement).toBe(box())

    press(button())
    act(() => box().focus())
    key('Escape')
    expect(panel()).toBeNull()

    press(button())
    press(one('Pie'))
    fireEvent.click(sendButton())
    expect(panel()).toBeNull()
    await quiet()
  })
})

describe('focus', () => {
  test('on a computer a press goes back to the box, where typing goes on; the second press too', async () => {
    await openChatAt('/groups/g-1/chat')
    press(button())
    press(one('Pie'))
    expect(document.activeElement).toBe(box())
    act(() => box().blur())
    press(button())
    expect(document.activeElement).toBe(box())
  })

  test('on a phone no press moves focus: the keyboard stays down where it was down, and up where it was up', async () => {
    stubScreen({ hover: false })
    await openChatAt('/groups/g-1/chat')
    const toBox = vi.spyOn(box(), 'focus')
    press(button())
    press(one('Pie'))
    press(button())
    expect(toBox).not.toHaveBeenCalled()
    expect(document.activeElement).toBe(document.body)

    act(() => box().focus())
    const away = vi.fn()
    box().addEventListener('blur', away)
    press(button())
    press(one('Pie'))
    press(button())
    expect(away).not.toHaveBeenCalled()
    expect(document.activeElement).toBe(box())
  })

  test('from the keyboard, opening goes to the emoji and choosing stays there', async () => {
    await openChatAt('/groups/g-1/chat')
    byKeyboard(button())
    expect(focused()).toBe('Grinning')
    key('ArrowRight')
    byKeyboard(one('Big smile'))
    expect(box().value).toBe('😃')
    expect(focused()).toBe('Big smile')
  })
})

describe('the one tab stop and the arrows', () => {
  const stops = () => all().filter((each) => each.tabIndex === 0)

  test('left and right through them all, across the groups, stopping at the ends; Home and End', async () => {
    await openChatAt('/groups/g-1/chat')
    byKeyboard(button())
    expect(stops()).toHaveLength(1)
    key('ArrowLeft')
    expect(focused()).toBe('Grinning')
    for (let n = 0; n < EMOJI_GROUPS[0].emoji.length; n += 1) key('ArrowRight')
    expect(focused()).toBe('Thumbs up')
    expect(stops().map((each) => each.getAttribute('aria-label'))).toEqual(['Thumbs up'])
    key('ArrowLeft')
    expect(focused()).toBe('Sick with a thermometer')
    key('End')
    expect(focused()).toBe('Football')
    key('ArrowRight')
    expect(focused()).toBe('Football')
    key('Home')
    expect(focused()).toBe('Grinning')
  })

  test('up and down by the rows as they are drawn, into the group above or below', async () => {
    // Seven across: 30 smileys in rows of 7, 7, 7, 7 and 2.
    vi.spyOn(HTMLElement.prototype, 'offsetTop', 'get').mockImplementation(function (this: HTMLElement) {
      const row = this.parentElement
      if (row === null || !row.classList.contains('emojis')) return 0
      return Math.floor([...row.children].indexOf(this) / 7) * 44
    })
    await openChatAt('/groups/g-1/chat')
    byKeyboard(button())
    const name = (group: number, at: number) => EMOJI_GROUPS[group].emoji[at][1]
    key('ArrowRight')
    key('ArrowDown')
    expect(focused()).toBe(name(0, 8))
    key('ArrowUp')
    key('ArrowUp')
    expect(focused()).toBe(name(0, 1))
    for (let n = 0; n < 4; n += 1) key('ArrowDown')
    expect(focused()).toBe(name(0, 29))
    key('ArrowDown')
    expect(focused()).toBe(name(1, 1))
    key('ArrowUp')
    expect(focused()).toBe(name(0, 29))
    // From over a gap in a short last row, to its end.
    key('ArrowLeft')
    key('ArrowUp')
    for (let n = 0; n < 4; n += 1) key('ArrowRight')
    expect(focused()).toBe(name(0, 25))
    key('ArrowDown')
    expect(focused()).toBe(name(0, 29))
    key('End')
    key('ArrowDown')
    expect(focused()).toBe('Football')
  })
})
