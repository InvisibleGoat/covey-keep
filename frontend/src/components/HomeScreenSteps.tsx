// How to add the app to an iPhone's or an iPad's Home Screen, the only place
// alerts can work there (CK-119): four numbered steps to follow at a glance, what
// to press in the accent with the mark the device draws on it. One copy, for the
// card on Groups and for You → Alerts. More detailed instructions open beneath.
//
// The code and not the email's link: a link opens the browser, never the app on
// the Home Screen, which has a sign-in of its own.
import type { ReactNode } from 'react'
import { PRODUCT_NAME } from '../brand'
import {
  ADD,
  ADD_HINT,
  ADD_TO_HOME_SCREEN,
  CODE,
  HOME_SCREEN,
  HOME_SCREEN_LINE,
  SHARE,
  SHARE_HINT,
  TURN_ON,
} from '../lib/alerts'
import { DetailedSteps } from './DetailedSteps'
import { Icon, type IconName } from './Icons'

function Key({ icon, children }: { icon?: IconName; children: ReactNode }) {
  return (
    <strong className="step-key">
      {icon !== undefined && <Icon name={icon} />}
      {children}
    </strong>
  )
}

// `level` is the detailed steps' headings'.
export function HomeScreenSteps({ level }: { level?: 3 | 4 }) {
  return (
    <>
      <p>{HOME_SCREEN_LINE}</p>
      <ol className="steps">
        <li>
          Press <Key icon="share">{SHARE}</Key>.{' '}
          <em>
            {SHARE_HINT[0]}{' '}
            <strong className="step-key">
              <Icon name="dots" />
              <span className="visually-hidden">{SHARE_HINT[1]}</span>
            </strong>{' '}
            {SHARE_HINT[2]}
          </em>
        </li>
        <li>
          Press <Key icon="addToHome">{ADD_TO_HOME_SCREEN}</Key>, then <Key>{ADD}</Key>. <em>{ADD_HINT}</em>
        </li>
        <li>
          Open {PRODUCT_NAME} from your <Key>{HOME_SCREEN}</Key> and sign in with the <Key>{CODE}</Key> from your email.
        </li>
        <li>
          Press <Key icon="bell">{TURN_ON}</Key>.
        </li>
      </ol>
      <DetailedSteps from="homeScreen" level={level} />
    </>
  )
}
