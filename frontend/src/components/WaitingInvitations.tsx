// The invitations waiting for the signed-in person, a card each, at the top of
// Groups (CK-119.1; lib/myInvitations.ts): where someone lands who signed in
// from another browser than the one that opened their invitation. Drawn only
// once the read has answered, and only where one waits.
//
// Accept goes straight to the group or the gathering. One that expired or was
// withdrawn meanwhile says so in its card, focus on the card's heading; a
// failure says so beneath the button, focus back on it.
import { useEffect, useId, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { changeLine } from '../lib/alerts'
import {
  ACCEPT,
  ACCEPTING,
  acceptMyInvitation,
  EXPIRED_LINE,
  INACTIVE_LINE,
  invitationHeading,
  invitedByLine,
  readMyInvitations,
  type WaitingInvitation,
} from '../lib/myInvitations'
import { useFocusRequest } from './useFocusRequest'

export function WaitingInvitations() {
  const [waiting, setWaiting] = useState<WaitingInvitation[]>([])
  useEffect(() => {
    let cancelled = false
    void readMyInvitations().then((found) => {
      if (!cancelled) setWaiting(found)
    })
    return () => {
      cancelled = true
    }
  }, [])
  return waiting.map((one) => <InvitationCard key={one.id} invitation={one} />)
}

function InvitationCard({ invitation }: { invitation: WaitingInvitation }) {
  const navigate = useNavigate()
  const headingId = useId()
  const [busy, setBusy] = useState(false)
  const [over, setOver] = useState<string | null>(null)
  const [problem, setProblem] = useState<string | null>(null)
  const card = useRef<HTMLElement>(null)
  const headingRef = useRef<HTMLHeadingElement>(null)
  const acceptRef = useRef<HTMLButtonElement>(null)
  const requestFocus = useFocusRequest(card)
  const alive = useRef(true)
  useEffect(() => {
    alive.current = true
    return () => {
      alive.current = false
    }
  }, [])

  async function accept() {
    setBusy(true)
    setProblem(null)
    const outcome = await acceptMyInvitation(invitation)
    // Moved on while it waited: they are in, and stay where they went.
    if (!alive.current) return
    if (outcome.status === 'in') {
      navigate(outcome.path)
      return
    }
    setBusy(false)
    if (outcome.status === 'failed' || outcome.status === 'unreachable') {
      setProblem(changeLine(outcome.status))
      requestFocus(acceptRef)
      return
    }
    setOver(outcome.status === 'expired' ? EXPIRED_LINE : INACTIVE_LINE)
    requestFocus(headingRef)
  }

  const by = invitedByLine(invitation)
  return (
    <section ref={card} className="auth-card alerts-card" aria-labelledby={headingId}>
      <h2 id={headingId} ref={headingRef} tabIndex={-1}>
        {invitationHeading(invitation)}
      </h2>
      {over !== null ? (
        <p role="alert">{over}</p>
      ) : (
        <>
          {by !== null && <p>{by}</p>}
          <div className="alerts-card-acts">
            <button
              ref={acceptRef}
              type="button"
              className="btn-primary"
              aria-describedby={headingId}
              disabled={busy}
              onClick={() => void accept()}
            >
              {busy ? ACCEPTING : ACCEPT}
            </button>
          </div>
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
