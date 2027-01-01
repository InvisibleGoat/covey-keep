// What waits for the signed-in person, a card each, at the top of Groups
// (CK-119.1; CK-119.2; lib/myInvitations.ts): where every invitation's link
// ends. A card shows the picture, the name, the group's description and who
// sent it, and NOTHING IS ACCEPTED OR ASKED WITHOUT A PRESS.
//
// An emailed invitation has Accept, which goes straight to the group or the
// gathering. A group's shared link has Ask to join, after which its card says
// it is waiting for a yes, and Not now, which puts it away and tells nobody.
// One that ended meanwhile says so in its card, focus on the card's heading; a
// failure says so beneath the buttons, focus back on the one pressed. A read
// that failed says so with Try again, because a link sends people here.
import { useEffect, useId, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useAuth } from '../auth/useAuth'
import { joinConsentLine, REQUEST_IN_LINE } from '../lib/groupJoining'
import {
  ACCEPT,
  ACCEPTING,
  ASK,
  ASKING,
  invitationHeading,
  invitedByLine,
  NOT_NOW,
  pictureOf,
  pressInvitation,
  putLinkAway,
  READ_FAILED,
  readMyInvitations,
  TRY_AGAIN,
  type WaitingInvitation,
} from '../lib/myInvitations'
import { Cover } from './Cover'
import { useFocusRequest } from './useFocusRequest'

// `onGone`: a card was put away, or the read came back with none, and focus
// has nowhere here to go.
export function WaitingInvitations({ onGone }: { onGone: () => void }) {
  const [waiting, setWaiting] = useState<WaitingInvitation[] | null>([])
  const [attempt, setAttempt] = useState(0)
  const [retrying, setRetrying] = useState(false)
  const retryOwed = useRef(false)
  const box = useRef<HTMLDivElement>(null)
  const tryAgainRef = useRef<HTMLButtonElement>(null)
  const requestFocus = useFocusRequest(box)
  const gone = useRef(onGone)
  useEffect(() => {
    gone.current = onGone
  })

  useEffect(() => {
    let cancelled = false
    void readMyInvitations().then((found) => {
      if (cancelled) return
      setWaiting(found)
      setRetrying(false)
      if (!retryOwed.current) return
      retryOwed.current = false
      if (found === null) requestFocus(tryAgainRef)
      else if (found.length > 0) requestFocus(() => box.current?.querySelector('h2') ?? null)
      else gone.current()
    })
    return () => {
      cancelled = true
    }
  }, [attempt, requestFocus])

  if (waiting === null) {
    return (
      <div ref={box} className="list-state">
        <p className="form-error" role="alert">
          {READ_FAILED}
        </p>
        <button
          ref={tryAgainRef}
          type="button"
          disabled={retrying}
          onClick={() => {
            retryOwed.current = true
            setRetrying(true)
            setAttempt((n) => n + 1)
          }}
        >
          {TRY_AGAIN}
        </button>
      </div>
    )
  }
  if (waiting.length === 0) return null
  return (
    <div ref={box}>
      {waiting.map((one) => (
        <InvitationCard
          key={one.id}
          invitation={one}
          onPutAway={() => {
            setWaiting((all) => all?.filter((other) => other.id !== one.id) ?? all)
            onGone()
          }}
        />
      ))}
    </div>
  )
}

function InvitationCard({
  invitation,
  onPutAway,
}: {
  invitation: WaitingInvitation
  onPutAway: () => void
}) {
  const { person } = useAuth()
  const navigate = useNavigate()
  const headingId = useId()
  const [busy, setBusy] = useState<'press' | 'away' | null>(null)
  const [asked, setAsked] = useState(invitation.kind === 'join_request')
  const [over, setOver] = useState<string | null>(null)
  const [problem, setProblem] = useState<string | null>(null)
  const card = useRef<HTMLElement>(null)
  const headingRef = useRef<HTMLHeadingElement>(null)
  const pressRef = useRef<HTMLButtonElement>(null)
  const awayRef = useRef<HTMLButtonElement>(null)
  const requestFocus = useFocusRequest(card)
  const alive = useRef(true)
  useEffect(() => {
    alive.current = true
    return () => {
      alive.current = false
    }
  }, [])

  const link = invitation.kind === 'group_link'

  async function press() {
    setBusy('press')
    setProblem(null)
    const outcome = await pressInvitation(invitation)
    // Moved on while it waited: it stands, and they stay where they went.
    if (!alive.current) return
    if (outcome.status === 'in') {
      navigate(outcome.path)
      return
    }
    setBusy(null)
    if (outcome.status === 'failed') {
      setProblem(outcome.line)
      requestFocus(pressRef)
      return
    }
    if (outcome.status === 'asked') setAsked(true)
    else setOver(outcome.line)
    requestFocus(headingRef)
  }

  async function notNow() {
    setBusy('away')
    setProblem(null)
    const failed = await putLinkAway(invitation.id)
    if (!alive.current) return
    if (failed === null) {
      onPutAway()
      return
    }
    setBusy(null)
    setProblem(failed)
    requestFocus(awayRef)
  }

  const by = invitedByLine(invitation)
  return (
    <section ref={card} className="auth-card alerts-card invite-card" aria-labelledby={headingId}>
      <Cover
        subject={pictureOf(invitation)}
        id={invitation.id}
        cover={invitation.cover}
        variant="invite"
      />
      <h2 id={headingId} ref={headingRef} tabIndex={-1}>
        {invitationHeading(asked ? { kind: 'join_request', name: invitation.name } : invitation)}
      </h2>
      {over !== null ? (
        <p role="alert">{over}</p>
      ) : (
        <>
          {by !== null && <p>{by}</p>}
          {invitation.description && <p className="group-description">{invitation.description}</p>}
          {asked ? (
            <p>{REQUEST_IN_LINE}</p>
          ) : (
            <>
              {link && <p>{joinConsentLine(person?.display_name ?? null)}</p>}
              <div className="alerts-card-acts">
                <button
                  ref={pressRef}
                  type="button"
                  className="btn-primary"
                  aria-describedby={headingId}
                  disabled={busy !== null}
                  onClick={() => void press()}
                >
                  {busy === 'press' ? (link ? ASKING : ACCEPTING) : link ? ASK : ACCEPT}
                </button>
                {link && (
                  <button
                    ref={awayRef}
                    type="button"
                    aria-describedby={headingId}
                    disabled={busy !== null}
                    onClick={() => void notNow()}
                  >
                    {NOT_NOW}
                  </button>
                )}
              </div>
            </>
          )}
        </>
      )}
      {problem !== null && (
        <p className="form-error" role="alert">
          <span aria-hidden="true">⚠ </span>
          {problem}
        </p>
      )}
    </section>
  )
}
