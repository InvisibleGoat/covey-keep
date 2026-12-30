// More detailed instructions: what lib/alertSteps.ts says in each browser and
// from each place, as a person reads it. components/DetailedSteps.tsx's drawing
// is routes/alerts.test.tsx's.
import { describe, expect, test } from 'vitest'
import type { Browser } from './alertDevice'
import { detailedSteps, type From } from './alertSteps'

const AT = 'app.example.com'
const lines = (browser: Browser, from: From = 'homeScreen') =>
  detailedSteps(browser, from, AT).map((part) => part.steps.map((step) => step.line.replaceAll('**', '')))
const headings = (browser: Browser, from: From) => detailedSteps(browser, from, AT).map((part) => part.heading)

describe('an iPhone and an iPad', () => {
  test('Safari 27 in full: the three short lines, Share, View More, and on to Allow', () => {
    expect(lines('safariLines')).toEqual([
      [
        'Look at the web address, at the bottom of the screen. Press the three short lines on its left.',
        'A list opens. Press Share, near the top.',
        'A panel opens. Look along its row of round buttons and press View More, an arrow pointing down.',
        'Press Add to Home Screen, a plus sign in a square.',
        'If you see Open as Web App, leave it on. Then press Add, at the top right.',
      ],
      [
        'Go to your Home Screen, where your apps are. Find the CoveyKeep bird and press it.',
        'Type your email address, tick the box, and press Email me a sign-in code.',
        'Open the email and find the 6-digit code. Go back to CoveyKeep from your Home Screen, type the code, and press Sign in.',
      ],
      [
        "You're on the Groups page. Near the top, press Turn on alerts.",
        "A question from your device pops up, about notifications. That's what alerts are. Press Allow.",
      ],
      [
        "Open your device's own Settings, the gray gear.",
        'Press Notifications, scroll down, and press CoveyKeep.',
        'Turn on Allow Notifications.',
        'Close CoveyKeep and open it again. Press You, scroll down to Alerts, and press the switch beside On this device.',
      ],
    ])
  })

  test('only finding Share differs in the others, and an older one has no View More', () => {
    const [newest, ...rest] = lines('safariLines')
    for (const [browser, first] of [
      ['safariDots', 'Press the three dots on its right.'],
      ['safariIPad', 'Look at the top of the screen'],
      ['chromeApple', 'at its right-hand end'],
    ] as const) {
      const [add, ...others] = lines(browser)
      expect(add[0]).toContain(first)
      expect(add.slice(-3)).toEqual(newest.slice(-3))
      expect(others).toEqual(rest)
    }
    const [older] = lines('safariShare')
    expect(older).toHaveLength(3)
    expect(older.join(' ')).not.toMatch(/View More|Open as Web App/)
  })

  test('in another browser or inside an app: Safari first, with the address to type', () => {
    expect(headings('otherApple', 'homeScreen')).toEqual(['First, open CoveyKeep in Safari'])
    expect(lines('otherApple')[0][1]).toBe(`Press the web address, type ${AT}, and press Go.`)
  })

  test('from the Home Screen: turning them on, or undoing a no', () => {
    expect(headings('homeScreenApple', 'groups')).toEqual(['Turn on alerts', "Pressed Don't Allow by mistake?"])
    expect(headings('homeScreenApple', 'blocked')).toEqual(["Pressed Don't Allow by mistake?"])
  })
})

describe('everything else', () => {
  test.each([
    ['chromeAndroid', ['Turn on alerts', 'If alerts are blocked', 'Still no alerts?', 'Want CoveyKeep beside your other apps?']],
    ['samsung', ['Turn on alerts', 'If alerts are blocked', 'Still no alerts?']],
    ['otherAndroid', ['Turn on alerts', 'If alerts are blocked']],
    ['homeScreenAndroid', ['Turn on alerts', 'If alerts are blocked']],
    ['computer', ['Turn on alerts', 'If alerts are blocked']],
  ] as const)('%s', (browser, all) => {
    expect(headings(browser, 'groups')).toEqual(all)
    // Blocked already: nothing about a question that won't be asked.
    expect(headings(browser, 'blocked')).toEqual(all.filter((one) => /blocked|Still/.test(one)))
  })

  test('the first step names what is on the page it was opened from', () => {
    expect(lines('chromeAndroid', 'groups')[0][0]).toBe('Just above, press Turn on alerts.')
    expect(lines('chromeAndroid', 'you')[0][0]).toBe('Just above, press the switch beside On this device.')
  })
})
