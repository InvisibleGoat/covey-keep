import { useEffect, useId, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import type { Person } from '../auth/context'
import { useAuth } from '../auth/useAuth'
import { MAKER_LINE } from '../brand'
import { AlertsSection } from '../components/AlertsSection'
import { Icon } from '../components/Icons'
import { useFocusRequest } from '../components/useFocusRequest'
import { alertsOffered } from '../lib/alerts'
import { authFetch } from '../lib/api'
import { planLine, plansOffered, readBilling, type Billing } from '../lib/billing'
import { initials } from '../lib/groups'
import { chooseMenuLayout, useMenuLayout, type MenuLayout } from '../lib/menuLayout'
import { chooseTheme, readTheme, type Theme } from '../lib/theme'

// /you — You (CK-82; decisions/2026-10-31-the-design-and-how-it-is-merged.md
// §1.4; the mockup's screen 13, with its words, in today's single column).
// The person, with their initials until profile pictures exist; Display →
// Appearance, Light or Dark, stored on this device and applied at once
// (lib/theme.ts); then Settings, Your plan with its line from
// `GET /billing`, and Sign out, which moved here from Home.
//
// Display holds two choices since CK-89: Menu layout first (One list or Rail
// and panel, lib/menuLayout.ts, the menu following at once), then Appearance.
//
// Alerts since CK-119, after Display, where the deploy has any
// (components/AlertsSection.tsx).
//
// Not here, a later phase: Favorites (favourites are unbuilt, the record §4).
//
// Since CK-97 a profile that couldn't be loaded has a Try again beside its
// line (Steven, 2026-11-14): `/auth/me` read once more through `authFetch`,
// the person handed to the session on success, so the menu's footer follows;
// focus on the <h1> You when it lands, on the new Try again when it fails
// again. The line is no alert — it is what the page says, not news.

const MENU_LAYOUTS: { layout: MenuLayout; label: string; hint: string }[] = [
  { layout: 'list', label: 'One list', hint: 'Your groups and gatherings together, with a picture beside each name.' },
  { layout: 'rail', label: 'Rail and panel', hint: 'Group pictures down the side, and the group you pick beside them.' },
]

const APPEARANCE: { theme: Theme; label: string; hint: string }[] = [
  { theme: 'light', label: 'Light', hint: 'Paper by day.' },
  { theme: 'dark', label: 'Dark', hint: 'Easier on the eyes at night.' },
]

export function You() {
  const { person, signOut, updatePerson } = useAuth()
  const mainRef = useRef<HTMLElement>(null)
  const headingRef = useRef<HTMLHeadingElement>(null)
  const tryAgainRef = useRef<HTMLButtonElement>(null)
  const requestFocus = useFocusRequest(mainRef)
  const [reading, setReading] = useState(false)
  const alive = useRef(true)
  const [theme, setTheme] = useState<Theme>(readTheme)
  const menuLayout = useMenuLayout()
  // Your plan's line, read from GET /billing — the screen keeps no numbers
  // of its own. A failed read shows the row without the line. Where the
  // deploy offers no plans (CK-111) there is no row and nothing is read.
  const offered = plansOffered(person)
  const [billing, setBilling] = useState<Billing | null>(null)
  const ids = useId()

  useEffect(() => {
    if (!offered) return
    let cancelled = false
    void (async () => {
      const result = await readBilling()
      if (!cancelled && result.ok) setBilling(result.billing)
    })()
    return () => {
      cancelled = true
    }
  }, [offered])

  useEffect(() => {
    alive.current = true
    return () => {
      alive.current = false
    }
  }, [])

  async function readAgain() {
    setReading(true)
    let loaded: Person | null = null
    try {
      const response = await authFetch('/auth/me')
      if (response.ok) loaded = (await response.json()) as Person
    } catch {
      // Unreachable: the line stays, with Try again.
    }
    if (!alive.current) return
    setReading(false)
    if (loaded) {
      updatePerson(loaded)
      requestFocus(headingRef)
    } else {
      requestFocus(tryAgainRef)
    }
  }

  function choose(next: Theme) {
    chooseTheme(next)
    setTheme(next)
  }

  return (
    <main className="auth-screen you-screen" ref={mainRef}>
      <h1 ref={headingRef} tabIndex={-1}>
        You
      </h1>

      <div className="auth-card you-who">
        {person ? (
          <>
            <span className="avatar" aria-hidden="true">
              {initials(person.display_name)}
            </span>
            <div>
              <p className="you-name">{person.display_name}</p>
              <p className="field-hint">Initials until you add a profile picture</p>
            </div>
          </>
        ) : (
          <div>
            <p id={`${ids}-profile`}>You're signed in, but your profile couldn't be loaded just now.</p>
            <button
              ref={tryAgainRef}
              type="button"
              aria-describedby={`${ids}-profile`}
              disabled={reading}
              onClick={() => void readAgain()}
            >
              Try again
            </button>
          </div>
        )}
      </div>

      <section className="auth-card you-display" aria-labelledby={`${ids}-display`}>
        <h2 id={`${ids}-display`}>Display</h2>
        <fieldset className="you-choice">
          <legend>Menu layout</legend>
          <div className="opts">
            {MENU_LAYOUTS.map((option) => (
              <label key={option.layout} className="opt">
                <input
                  type="radio"
                  name="menu-layout"
                  value={option.layout}
                  checked={menuLayout === option.layout}
                  onChange={() => chooseMenuLayout(option.layout)}
                  aria-labelledby={`${ids}-ml-${option.layout}`}
                  aria-describedby={`${ids}-ml-${option.layout}-hint`}
                />
                <span>
                  <b id={`${ids}-ml-${option.layout}`}>{option.label}</b>
                  <span id={`${ids}-ml-${option.layout}-hint`}>{option.hint}</span>
                </span>
              </label>
            ))}
          </div>
        </fieldset>
        <fieldset className="you-choice">
          <legend>Appearance</legend>
          <div className="opts">
            {APPEARANCE.map((option) => (
              <label key={option.theme} className="opt">
                <input
                  type="radio"
                  name="theme"
                  value={option.theme}
                  checked={theme === option.theme}
                  onChange={() => choose(option.theme)}
                  aria-labelledby={`${ids}-${option.theme}`}
                  aria-describedby={`${ids}-${option.theme}-hint`}
                />
                <span>
                  <b id={`${ids}-${option.theme}`}>{option.label}</b>
                  <span id={`${ids}-${option.theme}-hint`}>{option.hint}</span>
                </span>
              </label>
            ))}
          </div>
        </fieldset>
      </section>

      {alertsOffered(person) && <AlertsSection />}

      <div className="auth-card you-rows">
        <ul className="rows">
          <li>
            <Link className="nrow" to="/settings">
              <Icon name="gear" />
              <span className="t">
                <b>Settings</b>
              </span>
              <Icon name="chevron" className="chev" />
            </Link>
          </li>
          {offered && (
            <li>
              <Link className="nrow" to="/plan">
                <Icon name="plan" />
                <span className="t">
                  <b>Your plan</b>
                  {billing && <span>{planLine(billing)}</span>}
                </span>
                <Icon name="chevron" className="chev" />
              </Link>
            </li>
          )}
          <li>
            {/* Signs out exactly as Home's button did: the session ends, and
                the guard sends the page to sign-in. */}
            <button type="button" className="nrow" onClick={() => void signOut()}>
              <Icon name="signOut" />
              <span className="t">
                <b>Sign out</b>
              </span>
            </button>
          </li>
        </ul>
      </div>

      <p className="badge">{MAKER_LINE}</p>
    </main>
  )
}
