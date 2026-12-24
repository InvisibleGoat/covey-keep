// Past messages, on a group's People page (CK-116): the card that lets every
// member read the chat from before they joined, for the group's admin alone —
// the page draws it only where lib/chatHistory.ts's `historyCard` says so.
// Built as the outside-invitations card is (components/OutsideInvitations.tsx).
//
// THE SWITCH NEVER MOVES BEFORE THE SERVER HAS ANSWERED: `aria-checked` is the
// group body's, and a press only asks. Off, a press opens the step, which
// takes focus itself, labelled by its sentence; on, one press closes them.
//
// THE STEP AND THE ACT ARE THE PAGE'S, one of each at a time across it
// (routes/GroupPeople.tsx), and so is the refusal's line, which goes with the
// page's next act. Focus after every answer is the shared hook's, from the
// body or from inside the card alone.
import { useEffect, useId, useRef, type ReactNode } from 'react'
import {
  CHANGE_FAILED,
  CLOSED_HINT,
  NOT_ALLOWED,
  NOT_NOW,
  OPEN_PAST_MESSAGES,
  openHint,
  openSentence,
  PAST_MESSAGES,
  REFRESH,
  setChatHistory,
  SWITCH_LABEL,
} from '../lib/chatHistory'
import type { Group } from '../lib/groups'
import { useFocusRequest } from './useFocusRequest'

export type PastProblem = 'notAllowed' | 'failed'

function ErrorLine({ children }: { children: ReactNode }) {
  return (
    <p className="form-error" role="alert">
      <span aria-hidden="true">⚠ </span>
      {children}
    </p>
  )
}

export function PastMessages({
  group,
  open,
  stepOpen,
  acting,
  problem,
  onStep,
  onActing,
  onProblem,
  onLanded,
  onRefresh,
}: {
  group: Group
  // The setting as the page holds it, never a press.
  open: boolean
  // Whether the page's one open step is this card's.
  stepOpen: boolean
  // Whether any act on the page is waiting for its answer.
  acting: boolean
  problem: PastProblem | null
  onStep: (open: boolean) => void
  // This card's act has begun, or has been answered.
  onActing: (acting: boolean) => void
  onProblem: (problem: PastProblem | null) => void
  onLanded: (group: Group) => void
  onRefresh: () => void
}) {
  const headingId = useId()
  const labelId = useId()
  const hintId = useId()
  const sentenceId = useId()
  const cardRef = useRef<HTMLElement>(null)
  const switchRef = useRef<HTMLButtonElement>(null)
  const stepRef = useRef<HTMLDivElement>(null)
  const confirmRef = useRef<HTMLButtonElement>(null)
  const refreshRef = useRef<HTMLButtonElement>(null)
  const requestFocus = useFocusRequest(cardRef)

  const alive = useRef(true)
  useEffect(() => {
    alive.current = true
    return () => {
      alive.current = false
    }
  }, [])

  async function turn(on: boolean) {
    if (acting) return
    onProblem(null)
    onActing(true)
    const outcome = await setChatHistory(group.id, on)
    if (!alive.current) return
    onActing(false)
    if (outcome.ok) {
      requestFocus(switchRef)
      onStep(false)
      onLanded(outcome.group)
      return
    }
    if (outcome.code === 'not_found') {
      requestFocus(refreshRef)
      onStep(false)
      onProblem('notAllowed')
      return
    }
    // The switch stays as it was, and the step stays open to try again.
    requestFocus(on ? confirmRef : switchRef)
    onProblem('failed')
  }

  function close() {
    requestFocus(switchRef)
    onStep(false)
  }

  function press() {
    // A second press with the step open leaves it, as Not now does.
    if (stepOpen) return close()
    if (open) return void turn(false)
    requestFocus(stepRef)
    onStep(true)
  }

  return (
    <section ref={cardRef} className="auth-card outside-card" aria-labelledby={headingId}>
      <h2 id={headingId}>{PAST_MESSAGES}</h2>
      <div className="switch-row">
        <span id={labelId}>{SWITCH_LABEL}</span>
        <button
          ref={switchRef}
          type="button"
          role="switch"
          className="ck-switch"
          aria-checked={open}
          aria-labelledby={labelId}
          aria-describedby={hintId}
          disabled={acting}
          onClick={press}
        >
          <span className="ck-switch-track" aria-hidden="true">
            <span className="ck-switch-thumb" />
          </span>
        </button>
      </div>
      <p id={hintId} className="field-hint">
        {open ? openHint(group.name) : CLOSED_HINT}
      </p>

      {stepOpen && (
        <div ref={stepRef} className="outside-step" role="group" aria-labelledby={sentenceId} tabIndex={-1}>
          <p id={sentenceId}>{openSentence(group.name)}</p>
          <div className="outside-step-actions">
            <button
              ref={confirmRef}
              type="button"
              className="btn-primary"
              disabled={acting}
              onClick={() => void turn(true)}
            >
              {OPEN_PAST_MESSAGES}
            </button>
            <button type="button" disabled={acting} onClick={close}>
              {NOT_NOW}
            </button>
          </div>
        </div>
      )}

      {problem === 'notAllowed' && (
        <>
          <ErrorLine>{NOT_ALLOWED}</ErrorLine>
          <button
            ref={refreshRef}
            type="button"
            onClick={() => {
              // Refresh goes as it is pressed: to the switch, while there is one.
              requestFocus(switchRef)
              onRefresh()
            }}
          >
            {REFRESH}
          </button>
        </>
      )}
      {problem === 'failed' && <ErrorLine>{CHANGE_FAILED}</ErrorLine>}
    </section>
  )
}
