// The emoji button beside Send, and the panel it opens above the box (CK-117;
// THE DESIGN I). The device's own emoji (lib/emoji.ts): nothing is downloaded
// and nothing kept.
//
// A PRESS PUTS ONE WHERE THE CARET IS and leaves the panel open. Escape, a
// second press on the button, or Send closes it.
//
// FOCUS. No press of a pointer takes focus from the box, so a phone's keyboard
// stays up if it is up and down if it is down. On a computer the box has focus
// after a press, so typing goes on. From the keyboard, opening goes to the
// emoji and choosing stays there; Escape and the second press go back to the
// box.
//
// ONE TAB STOP: Tab reaches one emoji and leaves the panel from it. The arrows
// move inside — left and right through them all, up and down by the rows as
// they are drawn, across the groups — with Home and End.
import { useEffect, useId, useRef, useState, type KeyboardEvent, type MouseEvent, type RefObject } from 'react'
import { ADD_EMOJI, EMOJI, EMOJI_GROUPS } from '../lib/emoji'
import { Icon } from './Icons'
import { hasKeyboard } from './keyboard'

// Where each group begins among them all.
const STARTS = EMOJI_GROUPS.map((_, n) => EMOJI_GROUPS.slice(0, n).reduce((sum, group) => sum + group.emoji.length, 0))
const COUNT = EMOJI_GROUPS.reduce((sum, group) => sum + group.emoji.length, 0)

function groupAt(index: number): number {
  return STARTS.findLastIndex((start) => start <= index)
}

// A press of a pointer leaves focus where it is.
function keepFocus(event: MouseEvent) {
  event.preventDefault()
}

// From the keyboard, a click has no detail.
function fromKeyboard(event: MouseEvent): boolean {
  return event.detail === 0
}

export function EmojiButton({
  open,
  onOpen,
  onPick,
  box,
}: {
  open: boolean
  onOpen: (open: boolean) => void
  onPick: (emoji: string) => void
  box: RefObject<HTMLTextAreaElement | null>
}) {
  const panelId = useId()
  // The one tab stop, kept while the page is open.
  const [stop, setStop] = useState(0)
  const buttons = useRef<(HTMLButtonElement | null)[]>([])
  const toPanel = useRef(false)

  useEffect(() => {
    if (!open || !toPanel.current) return
    toPanel.current = false
    buttons.current[stop]?.focus()
  }, [open, stop])

  function toBox() {
    box.current?.focus({ preventScroll: true })
  }

  function onButton(event: MouseEvent) {
    if (open) {
      onOpen(false)
      if (hasKeyboard() || fromKeyboard(event)) toBox()
      return
    }
    toPanel.current = fromKeyboard(event)
    onOpen(true)
  }

  function onEmoji(event: MouseEvent, emoji: string, index: number) {
    setStop(index)
    onPick(emoji)
    if (hasKeyboard() && !fromKeyboard(event)) toBox()
  }

  // How many stand in a group's first row, as it is drawn.
  function acrossOf(group: number): number {
    const start = STARTS[group]
    const { length } = EMOJI_GROUPS[group].emoji
    const top = buttons.current[start]?.offsetTop
    let across = 1
    while (across < length && buttons.current[start + across]?.offsetTop === top) across += 1
    return across
  }

  function below(index: number): number {
    const group = groupAt(index)
    const at = index - STARTS[group]
    const { length } = EMOJI_GROUPS[group].emoji
    const across = acrossOf(group)
    if (at + across < length) return index + across
    // The last row may be a short one.
    if (Math.floor(at / across) < Math.floor((length - 1) / across)) return STARTS[group] + length - 1
    if (group === EMOJI_GROUPS.length - 1) return index
    return STARTS[group + 1] + Math.min(at % across, EMOJI_GROUPS[group + 1].emoji.length - 1)
  }

  function above(index: number): number {
    const group = groupAt(index)
    const at = index - STARTS[group]
    const across = acrossOf(group)
    if (at >= across) return index - across
    if (group === 0) return index
    const { length } = EMOJI_GROUPS[group - 1].emoji
    const theirs = acrossOf(group - 1)
    const lastRow = Math.floor((length - 1) / theirs) * theirs
    return STARTS[group - 1] + Math.min(lastRow + (at % theirs), length - 1)
  }

  function onKeyDown(event: KeyboardEvent) {
    if (event.key === 'Escape') {
      event.preventDefault()
      onOpen(false)
      toBox()
      return
    }
    const index = buttons.current.indexOf(document.activeElement as HTMLButtonElement)
    if (index === -1) return
    const to = {
      ArrowLeft: Math.max(0, index - 1),
      ArrowRight: Math.min(COUNT - 1, index + 1),
      ArrowDown: below(index),
      ArrowUp: above(index),
      Home: 0,
      End: COUNT - 1,
    }[event.key]
    if (to === undefined) return
    event.preventDefault()
    setStop(to)
    buttons.current[to]?.focus()
  }

  return (
    <>
      <button
        type="button"
        className="emojibtn"
        aria-label={ADD_EMOJI}
        aria-expanded={open}
        aria-controls={open ? panelId : undefined}
        onMouseDown={keepFocus}
        onClick={onButton}
        onKeyDown={(event) => {
          if (open && event.key === 'Escape') onKeyDown(event)
        }}
      >
        <Icon name="smile" />
      </button>
      {open && (
        <div id={panelId} className="emojipanel" role="group" aria-label={EMOJI} onKeyDown={onKeyDown}>
          {EMOJI_GROUPS.map((group, n) => (
            <div key={group.name} role="group" aria-label={group.name}>
              <p aria-hidden="true">{group.name}</p>
              <div className="emojis">
                {group.emoji.map(([emoji, name], position) => {
                  const index = STARTS[n] + position
                  return (
                    <button
                      key={emoji}
                      ref={(element) => {
                        buttons.current[index] = element
                      }}
                      type="button"
                      aria-label={name}
                      tabIndex={index === stop ? 0 : -1}
                      onMouseDown={keepFocus}
                      onClick={(event) => onEmoji(event, emoji, index)}
                    >
                      <span aria-hidden="true">{emoji}</span>
                    </button>
                  )
                })}
              </div>
            </div>
          ))}
        </div>
      )}
    </>
  )
}
