// You → Alerts (CK-119): this device on or off, and whether it shows what
// messages say; then what follows the person to every device — the four kinds,
// and quiet hours in their own time zone.
//
// NO SWITCH MOVES BEFORE THE SERVER HAS ANSWERED: `aria-checked` is the held
// answer's (lib/alerts.ts), and a press only asks, one at a time. Turning this
// device on asks the browser first, inside the press. A browser that was told
// not to, and an iPhone's outside the Home Screen, get the line that says what
// to do in place of the switch; one that can't at all gets neither, and the
// choices still stand for the person's other devices.
//
// The two times are saved a moment after they are changed, or as the field is
// left, and stay as typed while they are.
import { useCallback, useEffect, useId, useRef, useState, type ReactNode } from 'react'
import { deviceCan, homeScreenDevice } from '../lib/alertDevice'
import {
  ALERTS,
  ALERTS_FAILED,
  askAlerts,
  changeLine,
  choose,
  FIRST_QUIET_HOURS,
  FROM,
  homeScreenHeading,
  KIND_LABELS,
  KINDS,
  ON_THIS_DEVICE,
  QUIET_HOURS,
  QUIET_HOURS_HINT,
  REFUSED_LINE,
  SAME_TIMES,
  SHOW_WORDS,
  SHOW_WORDS_HINT,
  showWords,
  TO,
  TRY_AGAIN,
  turnOffHere,
  turnOnHere,
  useAlerts,
  type Alerts,
  type QuietHours,
} from '../lib/alerts'
import { DetailedSteps } from './DetailedSteps'
import { HomeScreenSteps } from './HomeScreenSteps'
import { useFocusRequest, useRefMap } from './useFocusRequest'

const SAVE_AFTER_MS = 700

type Problem = { at: string; line: string } | null

function ErrorLine({ children }: { children: ReactNode }) {
  return (
    <p className="form-error" role="alert">
      <span aria-hidden="true">⚠ </span>
      {children}
    </p>
  )
}

export function AlertsSection() {
  const held = useAlerts()
  const headingId = useId()
  const section = useRef<HTMLElement>(null)
  const heading = useRef<HTMLHeadingElement>(null)
  const tryAgain = useRef<HTMLButtonElement>(null)
  const requestFocus = useFocusRequest(section)
  const [reading, setReading] = useState(false)

  // What another device chose since, read as the page opens.
  useEffect(() => {
    void askAlerts()
  }, [])

  async function readAgain() {
    setReading(true)
    const landed = await askAlerts()
    setReading(false)
    requestFocus(landed ? heading : tryAgain)
  }

  if (held.status === 'loading') return null
  return (
    <section ref={section} className="auth-card you-alerts" aria-labelledby={headingId}>
      <h2 ref={heading} id={headingId} tabIndex={-1}>
        {ALERTS}
      </h2>
      {held.status === 'failed' ? (
        <>
          <ErrorLine>{ALERTS_FAILED}</ErrorLine>
          <button ref={tryAgain} type="button" disabled={reading} onClick={() => void readAgain()}>
            {TRY_AGAIN}
          </button>
        </>
      ) : (
        <Settings alerts={held.alerts} section={section} />
      )}
    </section>
  )
}

function Settings({ alerts, section }: { alerts: Alerts; section: React.RefObject<HTMLElement | null> }) {
  const [can, setCan] = useState(deviceCan)
  const [acting, setActing] = useState(false)
  const [problem, setProblem] = useState<Problem>(null)
  const switches = useRefMap<string>()
  const requestFocus = useFocusRequest(section)
  const alive = useRef(true)
  useEffect(() => {
    alive.current = true
    return () => {
      alive.current = false
    }
  }, [])

  // One change at a time, and the line of one that didn't land beneath its own
  // switch until the next press.
  async function act(at: string, change: () => Promise<string>) {
    if (acting) return
    setActing(true)
    setProblem(null)
    const outcome = await change()
    if (!alive.current) return
    setActing(false)
    if (outcome === 'refused') setCan('refused')
    if (outcome === 'failed' || outcome === 'gone' || outcome === 'unreachable') {
      setProblem({ at, line: changeLine(outcome) })
    }
    requestFocus(() => switches.get(at))
  }

  function row(at: string, label: string, on: boolean, change: () => Promise<string>, hint?: string) {
    return (
      <SwitchRow
        key={at}
        label={label}
        on={on}
        hint={hint}
        disabled={acting}
        line={problem?.at === at ? problem.line : null}
        switchRef={switches.register(at)}
        onPress={() => void act(at, change)}
      />
    )
  }

  const { device } = alerts
  return (
    <>
      {can === 'can' &&
        row('device', ON_THIS_DEVICE, device.on, () => (device.on ? turnOffHere() : turnOnHere(alerts.public_key)))}
      {can === 'can' && !device.on && <DetailedSteps from="you" />}
      {can === 'can' &&
        device.on &&
        row('words', SHOW_WORDS, device.shows_words, () => showWords(!device.shows_words), SHOW_WORDS_HINT)}
      {can === 'refused' && <p role="status">{REFUSED_LINE}</p>}
      {can === 'refused' && <DetailedSteps from="blocked" />}
      {can === 'homeScreen' && (
        <div className="you-alert-steps">
          <h3>{homeScreenHeading(homeScreenDevice())}</h3>
          <HomeScreenSteps level={4} />
        </div>
      )}
      <div className="you-alert-kinds">
        {KINDS.map((kind) => row(kind, KIND_LABELS[kind], alerts[kind], () => choose({ [kind]: !alerts[kind] })))}
      </div>
      {row(
        'quiet',
        QUIET_HOURS,
        alerts.quiet_hours !== null,
        () => choose({ quiet_hours: alerts.quiet_hours === null ? FIRST_QUIET_HOURS : null }),
        QUIET_HOURS_HINT,
      )}
      {alerts.quiet_hours !== null && <Times saved={alerts.quiet_hours} />}
    </>
  )
}

function SwitchRow({
  label,
  hint,
  on,
  disabled,
  line,
  switchRef,
  onPress,
}: {
  label: string
  hint?: string
  on: boolean
  disabled: boolean
  line: string | null
  switchRef: (element: HTMLElement | null) => void
  onPress: () => void
}) {
  const id = useId()
  return (
    <div>
      <div className="switch-row">
        <span id={`${id}-label`}>{label}</span>
        <button
          ref={switchRef}
          type="button"
          role="switch"
          className="ck-switch"
          aria-checked={on}
          aria-labelledby={`${id}-label`}
          aria-describedby={hint === undefined ? undefined : `${id}-hint`}
          disabled={disabled}
          onClick={onPress}
        >
          <span className="ck-switch-track" aria-hidden="true">
            <span className="ck-switch-thumb" />
          </span>
        </button>
      </div>
      {hint !== undefined && (
        <p id={`${id}-hint`} className="field-hint">
          {hint}
        </p>
      )}
      {line !== null && <ErrorLine>{line}</ErrorLine>}
    </div>
  )
}

function Times({ saved }: { saved: QuietHours }) {
  const [typed, setTyped] = useState(saved)
  const [line, setLine] = useState<string | null>(null)
  const latest = useRef({ typed, saved })
  latest.current = { typed, saved }
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null)
  const saving = useRef(false)

  const save = useCallback(async () => {
    if (timer.current !== null) clearTimeout(timer.current)
    timer.current = null
    if (saving.current) return
    const { typed, saved } = latest.current
    if (typed.from === '' || typed.to === '' || (typed.from === saved.from && typed.to === saved.to)) return
    if (typed.from === typed.to) return setLine(SAME_TIMES)
    saving.current = true
    const outcome = await choose({ quiet_hours: typed })
    saving.current = false
    setLine(outcome === 'ok' ? null : changeLine(outcome))
    // What was typed while that waited.
    if (outcome === 'ok' && latest.current.typed !== typed) void save()
  }, [])

  // Left with a change not yet sent.
  useEffect(
    () => () => {
      if (timer.current !== null) void save()
    },
    [save],
  )

  function type(change: Partial<QuietHours>) {
    setTyped((was) => ({ ...was, ...change }))
    setLine(null)
    if (timer.current !== null) clearTimeout(timer.current)
    timer.current = setTimeout(() => void save(), SAVE_AFTER_MS)
  }

  return (
    <div role="group" aria-label={QUIET_HOURS}>
      <div className="you-alert-times">
        {(
          [
            ['from', FROM],
            ['to', TO],
          ] as const
        ).map(([which, label]) => (
          <label key={which}>
            {label}
            <input
              type="time"
              value={typed[which]}
              onChange={(event) => type({ [which]: event.target.value })}
              onBlur={() => void save()}
            />
          </label>
        ))}
      </div>
      {line !== null && <ErrorLine>{line}</ErrorLine>}
    </div>
  )
}
