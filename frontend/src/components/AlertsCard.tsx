// The card on Groups that offers alerts on this device (CK-119): once, until
// they are on here or a person puts it away for good with *Not now*. The
// browser's own question is asked inside the press and never otherwise.
//
// On an iPhone or an iPad outside the Home Screen, where they can't work, it
// says how to add the app there. A browser told not to before is not asked
// about again here — You → Alerts says where to change that — but one told not
// to by this press says so in the card.
//
// It is drawn only once the caller's alerts have been read, so where the deploy
// has none, or the read failed, there is no card. Focus after the answer is the
// shared hook's; where the card goes, the page's to say (`onGone`).
import { useEffect, useId, useRef, useState } from 'react'
import { deviceCan, homeScreenDevice, isPutAway, putAway } from '../lib/alertDevice'
import {
  ASK_HEADING,
  ASK_LINE,
  changeLine,
  homeScreenHeading,
  NOT_NOW,
  REFUSED_LINE,
  TURN_ON,
  turnOnHere,
  useAlerts,
} from '../lib/alerts'
import { DetailedSteps } from './DetailedSteps'
import { HomeScreenSteps } from './HomeScreenSteps'
import { useFocusRequest } from './useFocusRequest'

export function AlertsCard({ onGone }: { onGone: () => void }) {
  const held = useAlerts()
  const headingId = useId()
  const [away, setAway] = useState(isPutAway)
  const [can] = useState(deviceCan)
  const [asking, setAsking] = useState(false)
  const [refused, setRefused] = useState(false)
  const [problem, setProblem] = useState<'failed' | 'unreachable' | null>(null)
  const card = useRef<HTMLElement>(null)
  const turnOnRef = useRef<HTMLButtonElement>(null)
  const notNowRef = useRef<HTMLButtonElement>(null)
  const requestFocus = useFocusRequest(card)
  const alive = useRef(true)
  useEffect(() => {
    alive.current = true
    return () => {
      alive.current = false
    }
  }, [])

  if (held.status !== 'loaded' || held.alerts.device.on || away) return null
  if (can !== 'can' && can !== 'homeScreen') return null
  const { public_key: publicKey } = held.alerts

  async function turnOn() {
    setAsking(true)
    setProblem(null)
    const outcome = await turnOnHere(publicKey)
    if (outcome === 'on') return onGone()
    if (!alive.current) return
    setAsking(false)
    if (outcome === 'refused') {
      setRefused(true)
      requestFocus(notNowRef)
      return
    }
    if (outcome !== 'leftOpen') setProblem(outcome)
    requestFocus(turnOnRef)
  }

  return (
    <section ref={card} className="auth-card alerts-card" aria-labelledby={headingId}>
      <h2 id={headingId}>{can === 'homeScreen' ? homeScreenHeading(homeScreenDevice()) : ASK_HEADING}</h2>
      {refused ? (
        <p role="alert">{REFUSED_LINE}</p>
      ) : can === 'homeScreen' ? (
        <HomeScreenSteps />
      ) : (
        <p>{ASK_LINE}</p>
      )}
      <div className="alerts-card-acts">
        {can === 'can' && !refused && (
          <button
            ref={turnOnRef}
            type="button"
            className="btn-primary"
            disabled={asking}
            onClick={() => void turnOn()}
          >
            {TURN_ON}
          </button>
        )}
        <button
          ref={notNowRef}
          type="button"
          disabled={asking}
          onClick={() => {
            putAway()
            setAway(true)
            onGone()
          }}
        >
          {NOT_NOW}
        </button>
      </div>
      {problem !== null && (
        <p className="form-error" role="alert">
          <span aria-hidden="true">⚠ </span>
          {changeLine(problem)}
        </p>
      )}
      {can === 'can' && <DetailedSteps key={refused ? 'blocked' : 'groups'} from={refused ? 'blocked' : 'groups'} />}
    </section>
  )
}
