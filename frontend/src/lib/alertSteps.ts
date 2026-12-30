// More detailed instructions: adding the app to a phone and turning alerts on,
// one small thing to press a step, for someone who has never done either. The
// short steps stay lib/alerts.ts's; these open beneath them on a press.
//
// Every word is here, and components/DetailedSteps.tsx draws them. In a line,
// what stands between ** and ** is what to press or look for. A picture only
// repeats what its step says, so a screen reader misses nothing.
//
// WHERE THE BUTTONS ARE is Apple's and Google's own guides' (support.apple.com,
// "Turn a website into an app", iOS 27 and 26 and iPadOS 27; support.google.com,
// "Use notifications to get alerts", Android), read 2026-12-30. They move with
// a new version, so a step says what else it may look like.
import { PRODUCT_NAME } from '../brand'
import type { Browser } from './alertDevice'
import { ADD, ADD_TO_HOME_SCREEN, ALERTS, CODE, ON_THIS_DEVICE, SHARE, TURN_ON } from './alerts'

export const MORE_DETAIL = 'More detailed instructions'

export type Picture =
  | 'linesBar'
  | 'dotsBar'
  | 'shareBar'
  | 'shareTop'
  | 'shareRow'
  | 'viewMore'
  | 'addRow'
  | 'addTop'
  | 'icon'
  | 'askApple'
  | 'askAndroid'
  | 'androidTop'

export interface Step {
  line: string
  // Said smaller, beneath: where the screen looks different.
  hint?: string
  picture?: Picture
}

export interface Part {
  heading: string
  // A line beneath the heading.
  line?: string
  steps: Step[]
}

// Where the steps are opened: beneath an iPhone's short steps, beside Turn on
// alerts on Groups, beside the switch on You, or where alerts are blocked.
export type From = 'homeScreen' | 'groups' | 'you' | 'blocked'

const ALREADY_SHARE = "See a square with an arrow pointing up instead? That's Share. Press it and skip the next step."

// --- finding Share, in each browser that has it ---------------------------------------------

const OPEN_SHARE: Step = {
  line: `A list opens. Press **${SHARE}**, near the top.`,
  picture: 'shareRow',
}

const FIND_SHARE: Partial<Record<Browser, Step[]>> = {
  safariLines: [
    {
      line: 'Look at the web address, at the bottom of the screen. Press the **three short lines** on its left.',
      hint: `Can't see them? Press the web address once and they come back. ${ALREADY_SHARE}`,
      picture: 'linesBar',
    },
    OPEN_SHARE,
  ],
  safariDots: [
    {
      line: 'Look at the web address, at the bottom of the screen. Press the **three dots** on its right.',
      hint: `Can't see them? Press the web address once and they come back. ${ALREADY_SHARE}`,
      picture: 'dotsBar',
    },
    OPEN_SHARE,
  ],
  safariShare: [
    {
      line: `Look at the row of buttons at the bottom of the screen. Press **${SHARE}** in the middle, a square with an arrow pointing up.`,
      hint: "Can't see the row? Slide the page down a little with your finger and it comes back.",
      picture: 'shareBar',
    },
  ],
  safariIPad: [
    {
      line: `Look at the top of the screen, to the right of the web address. Press **${SHARE}**, a square with an arrow pointing up.`,
      hint: `Can't see it? Press the three short lines or the three dots beside the web address, then ${SHARE}.`,
      picture: 'shareTop',
    },
  ],
  chromeApple: [
    {
      line: `Look at the web address. Press **${SHARE}** at its right-hand end, a square with an arrow pointing up.`,
      hint: "Can't see it? Slide the page down a little with your finger and it comes back.",
      picture: 'shareTop',
    },
  ],
}

// --- the rest of an iPhone's and an iPad's --------------------------------------------------

// Before 26 the panel has no View More, and no switch for a web app.
function addToHomeScreen(browser: Browser): Step[] {
  const older = browser === 'safariShare'
  const add: Step = {
    line: `${older ? 'A panel slides up. Slide it up further with your finger, and press' : 'Press'} **${ADD_TO_HOME_SCREEN}**, a plus sign in a square.`,
    hint: `${older ? '' : 'You may need to scroll down to it. '}Not there at all? Scroll to the very bottom, press Edit Actions, then press ${ADD_TO_HOME_SCREEN}.`,
    picture: 'addRow',
  }
  if (older) return [add, { line: `Press **${ADD}**, at the top right.`, picture: 'addTop' }]
  return [
    {
      line: 'A panel opens. Look along its row of round buttons and press **View More**, an arrow pointing down.',
      hint: `See ${ADD_TO_HOME_SCREEN} already? Press it and skip the next step. No View More? Scroll down instead.`,
      picture: 'viewMore',
    },
    add,
    {
      line: `If you see **Open as Web App**, leave it on. Then press **${ADD}**, at the top right.`,
      picture: 'addTop',
    },
  ]
}

const OPEN_AND_SIGN_IN: Part = {
  heading: `Open ${PRODUCT_NAME} from your Home Screen`,
  steps: [
    {
      line: `Go to your Home Screen, where your apps are. Find the **${PRODUCT_NAME} bird** and press it.`,
      hint: `Can't see it? Swipe left to look on your other screens. From now on, always open ${PRODUCT_NAME} here.`,
      picture: 'icon',
    },
    {
      line: 'Type your email address, tick the box, and press **Email me a sign-in code**.',
      hint: `You sign in once more here, even if you're signed in already.`,
    },
    {
      line: `Open the email and find the **${CODE}**. Go back to ${PRODUCT_NAME} from your Home Screen, type the code, and press **Sign in**.`,
      hint: "Don't press the link in the email. It opens your browser, where alerts can't work.",
    },
  ],
}

const NO_BUTTON = `Don't see it? Press **You** at the bottom right, scroll down to **${ALERTS}**, and press the switch beside **${ON_THIS_DEVICE}**.`

function turnOnStep(from: From): Step {
  if (from === 'homeScreen') {
    return { line: `You're on the Groups page. Near the top, press **${TURN_ON}**.`, hint: NO_BUTTON }
  }
  if (from === 'you') {
    return { line: `Just above, press the switch beside **${ON_THIS_DEVICE}**.` }
  }
  return { line: `Just above, press **${TURN_ON}**.` }
}

function turnOnApple(from: From): Part {
  return {
    heading: 'Turn on alerts',
    steps: [
      turnOnStep(from),
      {
        line: `A question from your device pops up, about notifications. That's what alerts are. Press **Allow**.`,
        hint: "That's it. Alerts are on.",
        picture: 'askApple',
      },
    ],
  }
}

const DONT_ALLOW = "Pressed Don't Allow by mistake?"

const UNBLOCK_APPLE: Part = {
  heading: DONT_ALLOW,
  steps: [
    { line: "Open your device's own **Settings**, the gray gear." },
    {
      line: `Press **Notifications**, scroll down, and press **${PRODUCT_NAME}**.`,
      hint: `Not in the list? Take the ${PRODUCT_NAME} bird off your Home Screen, then add it again.`,
    },
    { line: 'Turn on **Allow Notifications**.' },
    turnOnAgain(),
  ],
}

function turnOnAgain(): Step {
  return {
    line: `Close ${PRODUCT_NAME} and open it again. Press **You**, scroll down to **${ALERTS}**, and press the switch beside **${ON_THIS_DEVICE}**.`,
  }
}

// In a browser where the steps would be a guess: Safari, whose steps are known.
function openInSafari(address: string): Part[] {
  return [
    {
      heading: `First, open ${PRODUCT_NAME} in Safari`,
      line: 'It looks like you are in a different browser, or inside another app. The next part is easier in Safari.',
      steps: [
        { line: 'Go to your Home Screen and press **Safari**, the blue compass.' },
        { line: `Press the web address, type **${address}**, and press **Go**.` },
        {
          line: `Sign in. On the Groups page, press **${MORE_DETAIL}** again.`,
          hint: 'It then shows you the rest, step by step.',
        },
      ],
    },
  ]
}

// --- Android ------------------------------------------------------------------------------

function turnOnAndroid(browser: Browser, from: From): Part {
  const app = browser === 'samsung' ? 'Samsung Internet' : browser === 'chromeAndroid' ? 'Chrome' : null
  return {
    heading: 'Turn on alerts',
    steps: [
      turnOnStep(from),
      {
        line: "A question pops up, about notifications. That's what alerts are. Press **Allow**.",
        hint: 'No question? Look for a small message just under the web address, and press that.',
        picture: 'askAndroid',
      },
      {
        line: `Your phone may ask once more${app === null ? '' : `, this time about ${app}`}. Press **Allow** again.`,
        hint: "That's it. Alerts are on.",
      },
    ],
  }
}

const PHONE_SETTINGS_HEADING = 'Still no alerts?'

function phoneSettings(app: string): Part {
  return {
    heading: PHONE_SETTINGS_HEADING,
    steps: [
      { line: "Open your phone's own **Settings**, and press **Notifications**." },
      { line: `Find **${app}** in the list of apps, and turn it on.`, hint: 'You may need to press App notifications first.' },
    ],
  }
}

const BLOCKED_HEADING = 'If alerts are blocked'

function unblockAndroid(browser: Browser): Part[] {
  if (browser === 'homeScreenAndroid') {
    return [
      {
        heading: BLOCKED_HEADING,
        steps: [
          { line: `On your Home screen, press the **${PRODUCT_NAME} bird** and keep your finger on it. A small menu opens.` },
          { line: 'Press **App info**, or the letter i in a circle.' },
          { line: 'Press **Notifications**, and turn them on.' },
          turnOnAgain(),
        ],
      },
    ]
  }
  if (browser === 'samsung') {
    return [
      {
        heading: BLOCKED_HEADING,
        steps: [
          { line: 'Press the **three lines** at the bottom right, then **Settings**.' },
          { line: 'Press **Notifications**, then **Manage site notifications**.' },
          { line: `Find ${PRODUCT_NAME}'s web address, and turn it on.` },
          turnOnAgain(),
        ],
      },
      phoneSettings('Samsung Internet'),
    ]
  }
  if (browser === 'chromeAndroid') {
    return [
      {
        heading: BLOCKED_HEADING,
        steps: [
          { line: 'Press the **three dots**, one above the other, to the right of the web address.', picture: 'androidTop' },
          { line: 'Press **Site controls**, then **Permissions**.' },
          { line: 'Press **Notifications**, and allow them.' },
          turnOnAgain(),
        ],
      },
      phoneSettings('Chrome'),
    ]
  }
  return [
    {
      heading: BLOCKED_HEADING,
      steps: [
        { line: "Open your browser's menu, then its **Settings**." },
        { line: `Find **Notifications**, then ${PRODUCT_NAME}'s web address, and allow it.` },
        turnOnAgain(),
      ],
    },
  ]
}

const ANDROID_HOME: Part = {
  heading: `Want ${PRODUCT_NAME} beside your other apps?`,
  line: 'Alerts work without this.',
  steps: [
    { line: 'Press the **three dots**, one above the other, to the right of the web address.', picture: 'androidTop' },
    { line: 'Scroll down and press **Install and create shortcut**.', hint: 'It may say Add to Home screen instead.' },
    { line: `Press **Install**, and **Install** again if it asks. The ${PRODUCT_NAME} bird is now with your apps.` },
  ],
}

// --- a computer -----------------------------------------------------------------------------

const COMPUTER_BLOCKED: Part = {
  heading: BLOCKED_HEADING,
  steps: [
    { line: 'Press the small mark at the left end of the web address.' },
    {
      line: 'Find **Notifications**, and allow them.',
      hint: "Not there? Open your browser's own settings and search for notifications.",
    },
    turnOnAgain(),
  ],
}

function turnOnComputer(from: From): Part {
  return {
    heading: 'Turn on alerts',
    steps: [
      turnOnStep(from),
      {
        line: "A small box opens near the web address, asking about notifications. That's what alerts are. Press **Allow**.",
        hint: "That's it. Alerts are on.",
      },
    ],
  }
}

// --- all of them ------------------------------------------------------------------------------

// The parts for this browser, opened from there. `address` is where the app is
// (`window.location.host`), for a person who has to type it.
export function detailedSteps(browser: Browser, from: From, address: string): Part[] {
  switch (browser) {
    case 'safariLines':
    case 'safariDots':
    case 'safariShare':
    case 'safariIPad':
    case 'chromeApple':
      return [
        {
          heading: `Put ${PRODUCT_NAME} on your Home Screen`,
          steps: [...(FIND_SHARE[browser] ?? []), ...addToHomeScreen(browser)],
        },
        OPEN_AND_SIGN_IN,
        turnOnApple('homeScreen'),
        UNBLOCK_APPLE,
      ]
    case 'otherApple':
      return openInSafari(address)
    case 'homeScreenApple':
      return from === 'blocked' ? [UNBLOCK_APPLE] : [turnOnApple(from), UNBLOCK_APPLE]
    case 'computer':
      return from === 'blocked' ? [COMPUTER_BLOCKED] : [turnOnComputer(from), COMPUTER_BLOCKED]
    default: {
      const blocked = unblockAndroid(browser)
      if (from === 'blocked') return blocked
      return [turnOnAndroid(browser, from), ...blocked, ...(browser === 'chromeAndroid' ? [ANDROID_HOME] : [])]
    }
  }
}
