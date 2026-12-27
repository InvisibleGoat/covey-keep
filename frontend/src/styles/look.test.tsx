// CK-81 — the look's load-bearing rules, pinned at the source: the tokens in
// both themes, one home for colour, honey's one use, the theme as the
// attribute, the self-hosted font and its licence, focus and motion, the
// sign-in lockup, and the precache. The values are the design chat's mockup
// (decisions/2026-10-31-the-design-and-how-it-is-merged.md).
import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, expect, test, vi } from 'vitest'
import indexHtml from '../../index.html?raw'
import viteConfig from '../../vite.config.ts?raw'
import { AuthContext, type AuthState } from '../auth/context'
import { PRODUCT_NAME } from '../brand'
import authArtSource from '../components/AuthArt.tsx?raw'
import { SignIn } from '../routes/SignIn'
import appCss from '../App.css?raw'
import baseCss from './base.css?raw'
import tokensCss from './tokens.css?raw'

afterEach(() => {
  vi.unstubAllGlobals()
})

const stylesheets = import.meta.glob('../**/*.css', {
  query: '?raw',
  import: 'default',
  eager: true,
}) as Record<string, string>
const sources = import.meta.glob(['../**/*.{ts,tsx}', '!../**/*.test.{ts,tsx}'], {
  query: '?raw',
  import: 'default',
  eager: true,
}) as Record<string, string>
// Existence only: the keys are the files, and nothing is loaded.
const publicFonts = Object.keys(import.meta.glob('/public/fonts/*'))

const stripCss = (css: string) => css.replace(/\/\*[\s\S]*?\*\//g, '')
// Block comments, then line comments — but never the `//` of a URL.
const stripTs = (ts: string) =>
  ts.replace(/\/\*[\s\S]*?\*\//g, '').replace(/(^|[^:'"`])\/\/.*$/gm, '$1')

const COLOUR_LITERAL = /#[0-9a-fA-F]{3,8}\b|\brgba?\(|\bhsla?\(/

function block(css: string, selector: string): Record<string, string> {
  const start = css.indexOf(`${selector} {`)
  expect(start, `no block for ${selector}`).toBeGreaterThan(-1)
  const body = stripCss(css.slice(css.indexOf('{', start) + 1, css.indexOf('\n}', start)))
  const tokens: Record<string, string> = {}
  for (const match of body.matchAll(/(--[\w-]+)\s*:\s*([^;]+);/g)) tokens[match[1]] = match[2].trim()
  return tokens
}

const light = block(tokensCss, ':root,\n:root[data-theme="light"]')
const dark = block(tokensCss, ':root[data-theme="dark"]')

test('the tokens: every name in the light block is in the dark block and the reverse', () => {
  const lightNames = Object.keys(light).sort()
  const darkNames = Object.keys(dark).sort()
  expect(lightNames.length).toBeGreaterThan(40)
  expect(darkNames).toEqual(lightNames)
  // Not the prototype's phone frame, nor the landing page's pledge set.
  expect(stripCss(tokensCss)).not.toMatch(/--ck-bezel|--ck-pledge/)
})

// MOVED 2026-12-25, with its reason: denim is the accent and the dark page a
// plain charcoal (Steven, after a tester said the teal looked made by AI); the
// text and honey stay the mockup's.
test('the tokens: the accent, the page, the text and honey, in both themes', () => {
  expect([light['--pg-events-accent'], dark['--pg-events-accent']]).toEqual(['#3D5C83', '#4C709E'])
  expect([light['--pg-bg'], dark['--pg-bg']]).toEqual(['#FEFEFC', '#161616'])
  expect([light['--pg-text'], dark['--pg-text']]).toEqual(['#363636', '#E8E8E4'])
  expect([light['--pg-events-honey'], dark['--pg-events-honey']]).toEqual(['#F2BE4E', '#E8B64A'])
  // The grain: paper by day, clean by night.
  expect([light['--pg-grain-opacity'], dark['--pg-grain-opacity']]).toEqual(['.09', '0'])
})

// CK-106 (Steven's answer to Q2, 2026-11-28): the mat 4px, from the mockup's
// 7px, and every picture inside a mat rounded to the card's corner less the
// mat, so the two curves stay parallel; every other photo keeps its radius.
test('the mat (CK-106): 4px, and the pictures inside it at the card’s corner less the mat', () => {
  const shared = block(tokensCss, ':root')
  expect([shared['--mat'], shared['--r-card'], shared['--r-photo']]).toEqual(['4px', '18px', '12px'])
  const css = stripCss(appCss)
  const ruleOf = (selector: string) => {
    const found = css.match(new RegExp(`(?:^|[}\\n])${selector.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')} \\{([^}]*)\\}`))
    expect(found, selector).not.toBeNull()
    return found![1]
  }
  // The three mats, and the pictures in them.
  for (const selector of ['.psec', '.cover-card', '.cover-go']) expect(ruleOf(selector)).toContain('padding: var(--mat);')
  const inner = 'border-radius: calc(var(--r-card) - var(--mat));'
  for (const selector of ['.pbanner', '.pbanner h3 a::after', '.cover-photo', '.cover-frame']) {
    expect(ruleOf(selector), selector).toContain(inner)
  }
  expect(css.split(inner)).toHaveLength(5)
  // The sign-in prints wear the same mat at every width (Steven, 2026-12-26).
  expect(ruleOf('.print')).toContain('padding: var(--mat);')
  expect(ruleOf('.print img')).toContain('border-radius: calc(8px - var(--mat));')
  expect(css).not.toContain('.auth-split .print {')
  // The thumbnail's ring and its button keep the photo radius.
  expect(ruleOf('.media-thumb')).toContain('border-radius: var(--r-photo);')
  expect(ruleOf('.auth-screen .media-thumb-button')).toContain('border-radius: var(--r-photo);')
})

test('one home for colour: no colour literal in any stylesheet but the token file, nor in any .ts or .tsx', () => {
  // Exceptions, named: the token file itself, and the test files (which
  // hold literals as assertions — plan.test.tsx's honey pin, this file's
  // own). The grain's data URI names no colour and needs no exception.
  const css = Object.entries(stylesheets).filter(([path]) => path !== './tokens.css')
  expect(css.map(([path]) => path).sort()).toEqual(['../App.css', '../index.css', './base.css'])
  for (const [path, text] of css) expect(stripCss(text), path).not.toMatch(COLOUR_LITERAL)
  expect(Object.keys(sources).length).toBeGreaterThan(40)
  for (const [path, text] of Object.entries(sources)) expect(stripTs(text), path).not.toMatch(COLOUR_LITERAL)
  // The token file is where the colours are.
  expect(tokensCss).toMatch(COLOUR_LITERAL)
})

test("honey's one use: its tokens are referenced only by the recommended plan card's rules", () => {
  const honey = /--pg-events-honey/
  const rules = [...stripCss(appCss).matchAll(/([^{}]+)\{([^{}]*)\}/g)]
  const honeyRules = rules.filter(([, , body]) => honey.test(body))
  expect(honeyRules.length).toBeGreaterThan(0)
  for (const [, selector] of honeyRules) {
    for (const part of selector.split(',')) expect(part.trim()).toMatch(/^\.plan-card-recommended\b/)
  }
  // Nowhere else: no other stylesheet reads it, and no source names it.
  for (const [path, text] of Object.entries(stylesheets)) {
    if (path === '../App.css' || path === './tokens.css') continue
    expect(stripCss(text), path).not.toMatch(honey)
  }
  for (const [path, text] of Object.entries(sources)) expect(text, path).not.toMatch(honey)
})

test('the theme is the attribute: index.html paints dark statically, no stylesheet asks the device, and only lib/theme.ts and the one pre-paint script touch the stored choice or the attribute', () => {
  // MOVED AT CK-115.1, with its reason: dark is the default (Steven,
  // 2026-12-24); light was, from CK-81.
  expect(indexHtml).toMatch(/<html lang="en" data-theme="dark">/)
  for (const [path, text] of Object.entries(stylesheets)) expect(text, path).not.toContain('prefers-color-scheme')
  // MOVED AT CK-82, with its reason: until CK-82 no source stored or read a
  // theme at all — the switch was CK-82's. Since CK-82 a person chooses
  // Light or Dark on You, the choice is stored on the device, and it is
  // applied before the first paint. So the pin moves from "nothing" to "one
  // module and one script": lib/theme.ts is the only source that names the
  // key or the attribute, and index.html's one inline script is the only
  // other place — a second reader or writer would be a second truth about
  // which theme a person chose.
  const touchesTheme = /data-?theme|dataset\.theme|covey-keep:theme|THEME_KEY/i
  const touching = Object.entries(sources)
    .filter(([, text]) => touchesTheme.test(stripTs(text)))
    .map(([path]) => path)
  expect(touching).toEqual(['../lib/theme.ts'])
  const inlineScripts = [...indexHtml.matchAll(/<script\b([^>]*)>([\s\S]*?)<\/script>/g)].filter(
    ([, attributes]) => !/\bsrc=/.test(attributes),
  )
  expect(inlineScripts).toHaveLength(1)
  expect(inlineScripts[0][2]).toMatch(touchesTheme)
  // Nor does any stylesheet store or read one: a stylesheet only answers the
  // attribute, through the token file's two blocks.
  for (const [path, text] of Object.entries(stylesheets)) {
    if (path === './tokens.css') continue
    expect(stripCss(text), path).not.toMatch(/data-theme/)
  }
})

test('the menu layout (CK-89): only lib/menuLayout.ts names its key, and no stylesheet, no pre-paint script and no other source touches it', () => {
  const touchesLayout = /menu-layout|MENU_LAYOUT_KEY/
  const touching = Object.entries(sources)
    .filter(([, text]) => touchesLayout.test(stripTs(text)))
    .map(([path]) => path)
    // The one reader of the key's NAME is the module; You and the menu call its functions.
    .filter((path) => !/lib\/menuLayout\.ts$/.test(path))
  // You names the radio group `menu-layout` (an input name, not the key).
  expect(touching).toEqual(['../routes/You.tsx'])
  expect(stripTs(sources['../routes/You.tsx'])).not.toContain('covey-keep:menu-layout')
  expect(indexHtml).not.toMatch(/menu-layout/)
  for (const [path, text] of Object.entries(stylesheets)) expect(text, path).not.toMatch(/menu-layout/)
})

test('the gatherings view (CK-91): only lib/gatheringsView.ts names its key, and no stylesheet, no pre-paint script and no other source touches it', () => {
  // The third stored choice, on the theme's and the menu layout's shape: the
  // Cards / Calendar switch on Your gatherings. A second reader or writer of the
  // key would be a second truth about which view a person chose.
  const touchesView = /gatherings-view|GATHERINGS_VIEW_KEY/
  const touching = Object.entries(sources)
    .filter(([, text]) => touchesView.test(stripTs(text)))
    .map(([path]) => path)
  expect(touching).toEqual(['../lib/gatheringsView.ts'])
  expect(indexHtml).not.toMatch(/gatherings-view/)
  for (const [path, text] of Object.entries(stylesheets)) expect(text, path).not.toMatch(/gatherings-view/)
})

test('alerts (CK-119): only lib/alertDevice.ts names the key Not now is kept under and speaks to a browser’s own alerts, and only lib/alerts.ts puts its question', () => {
  // One module knows that a person put the card away; one press asks. A second
  // place that asked would be a browser's question nobody pressed for.
  const naming = (what: RegExp) =>
    Object.entries(sources)
      .filter(([path, text]) => !path.includes('/test-support/') && what.test(stripTs(text)))
      .map(([path]) => path)
  expect(naming(/alerts-put-away|PUT_AWAY_KEY/)).toEqual(['../lib/alertDevice.ts'])
  expect(naming(/pushManager|PushManager|getNotifications/)).toEqual(['../lib/alertDevice.ts'])
  expect(naming(/requestPermission/)).toEqual(['../lib/alerts.ts'])
  expect(stripTs(sources['../lib/alerts.ts']).match(/requestPermission/g)).toHaveLength(1)
  expect(indexHtml).not.toMatch(/alerts/)
})

test('the calendar (CK-91): its styles name no colour and add no token', () => {
  // Every colour the calendar draws is one the token file already names.
  const start = appCss.indexOf('/* ---------- the calendar (CK-91')
  expect(start).toBeGreaterThan(-1)
  const block = stripCss(appCss.slice(start))
  expect(block).not.toMatch(/#[0-9a-f]{3,8}\b|rgba?\(|hsla?\(/i)
  expect(block).not.toMatch(/--[\w-]+\s*:/)
})

test("the calendar (CK-91): its column may shrink below its content at every width, so a long title in the day's list ends in an ellipsis instead of widening the page", () => {
  // Found in the browser, at the width sweep: with no column template below
  // 1180px the calendar's one implicit column took the day's list's widest
  // row — a long title kept on one line — and the page scrolled sideways
  // from 320 to 628px (the mockup's rule has the same gap; its titles were
  // never that long). jsdom has no layout, so the rule is pinned as written.
  const start = appCss.indexOf('/* ---------- the calendar (CK-91')
  const block = stripCss(appCss.slice(start))
  const base = /\.cal\s*\{([^}]*)\}/.exec(block)
  expect(base, 'the .cal rule').not.toBeNull()
  expect(base![1]).toMatch(/grid-template-columns:\s*minmax\(0,\s*1fr\)\s*;/)
})

test("the calendar (CK-91): a phone's day keeps its covers and its count inside it, wrapping where the day is too narrow for both", () => {
  // Found in the browser, at the width sweep once the page no longer widened:
  // from 320 to 423px a day holding more than two gatherings drew its two
  // covers and *+N* past its own edge, into the next day (the mockup's rule
  // overflows the same way on a 375 phone). jsdom has no layout, so the rule
  // is pinned as written.
  const start = appCss.indexOf('/* ---------- the calendar (CK-91')
  const block = stripCss(appCss.slice(start))
  const marks = /\.marks\s*\{([^}]*)\}/.exec(block)
  expect(marks, 'the .marks rule').not.toBeNull()
  expect(marks![1]).toMatch(/flex-wrap:\s*wrap\s*;/)
  expect(marks![1]).toMatch(/justify-content:\s*center\s*;/)
})

test('the chat (CK-103): its styles name no colour and add no token, and hold the rules jsdom has no layout for', () => {
  const start = appCss.indexOf('/* ---------- the chat (CK-103')
  const end = appCss.indexOf('/* ---------- the touch area (CK-99')
  expect(start).toBeGreaterThan(-1)
  expect(end).toBeGreaterThan(start)
  const css = stripCss(appCss.slice(start, end))
  expect(css).not.toMatch(COLOUR_LITERAL)
  expect(css).not.toMatch(/--[\w-]+\s*:/)
  const rule = (selector: string) => {
    const found = css.match(new RegExp(`(?:^|[}\\n])${selector.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')} \\{([^}]*)\\}`))
    expect(found, selector).not.toBeNull()
    return found![1]
  }
  // The thread is the one scroller, keeps its scroll to itself, and is
  // anchored by hand.
  for (const line of ['overflow-y: auto;', 'overscroll-behavior: contain;', 'overflow-anchor: none;', 'min-height: 0;']) {
    expect(rule('.thread')).toContain(line)
  }
  // A control Tab brings to its edge keeps its whole focus ring (3px, 2px off).
  expect(rule('.thread')).toContain('scroll-padding-block: 0.75rem;')
  expect(rule('.chatbar .iconbtn:focus-visible')).toContain('outline-offset: 1px;')
  // What can be seen of the window, kept by the page; the window's own height without it.
  expect(rule('.chat')).toContain('height: var(--chat-height, 100dvh);')
  expect(rule('.chat')).toContain('top: var(--chat-top, 0px);')
  // Words keep their line breaks and wrap anywhere, in a bubble and shown.
  expect(rule('.bubble')).toContain('white-space: pre-wrap;')
  expect(rule('.bubble')).toContain('overflow-wrap: anywhere;')
  expect(rule('.heldshown p')).toContain('white-space: pre-wrap;')
  expect(rule('.heldrow')).toContain('overflow-wrap: anywhere;')
  // A phone doesn't zoom in on the box, and it stops growing at 140px.
  expect(rule('.composer textarea')).toContain('font-size: 1rem;')
  expect(rule('.composer textarea')).toContain('max-height: 140px;')
  // A message's word hides only where the pointer hovers, and shows on focus.
  expect(css).toMatch(/@media \(hover: hover\) \{\s*\.msg \.act \{\s*opacity: 0;\s*\}\s*\.msg:hover \.act,\s*\.msg:focus-within \.act \{\s*opacity: 1;/)
  // The update notice is beneath the header, over neither Back nor the box.
  expect(rule(':root:has(.chat) .update-notice')).toContain('bottom: auto;')
  // Out of sight and in the page, once in the whole stylesheet.
  expect(stripCss(appCss).match(/\.visually-hidden \{/g)).toHaveLength(1)
  expect(rule('.visually-hidden')).not.toContain('display: none')
})

test('the chat’s second pair (CK-105): in the chat block, naming no colour and adding no token', () => {
  const start = appCss.indexOf('/* ---------- the chat (CK-103')
  const end = appCss.indexOf('/* ---------- the touch area (CK-99')
  const css = stripCss(appCss.slice(start, end))
  expect(css).not.toMatch(COLOUR_LITERAL)
  expect(css).not.toMatch(/--[\w-]+\s*:/)
  // Every new class is styled there and nowhere before it; the touch area
  // after it (CK-99, its own pin) names the four controls on purpose.
  const outside = stripCss(appCss.slice(0, start))
  const startsRule = (name: string, after: string) =>
    new RegExp(String.raw`(^|[},\n])\s*\.${name}` + after)
  for (const name of ['newline', 'jump', 'dot', 'rxadd', 'rx', 'rxchip', 'picker', 'who', 'threadframe', 'chat-later', 'sentinel', 'ck-like']) {
    expect(css, name).toMatch(startsRule(name, String.raw`[\s,{.:\[]`))
    expect(outside, name).not.toMatch(startsRule(name, String.raw`[\s,{.:\[]`))
  }
  // The dot, the line's rule and a chip that is the caller's are the accent,
  // never honey; who is typing is the accent's ink.
  expect(css).not.toMatch(/honey/)
  // MOVED 2026-12-25, with its reason: the dot and the
  // new-message line take the accent's lighter ink,
  // because denim itself is dim on a dark card (3.2:1).
  expect(css).toMatch(/\.dot \{[^}]*background: var\(--ck-active-ink\);/)
  expect(css).toMatch(/\.newline::after \{[^}]*background: var\(--ck-active-ink\);/)
  expect(css).toMatch(/\.chatbar p\.typing \{[^}]*color: var\(--ck-active-ink\);[^}]*white-space: nowrap;/)
  // React hides only where the pointer hovers, and shows on focus and while open.
  expect(css).toMatch(/@media \(hover: hover\) \{\s*\.msg \.rxadd \{\s*opacity: 0;\s*\}\s*\.msg:hover \.rxadd,\s*\.msg:focus-within \.rxadd,\s*\.msg \.rxadd\[aria-expanded='true'\] \{\s*opacity: 1;/)
})

// CK-106 (Steven's answer to Q4, 2026-11-28): from 900px the chat fills the
// page column, its messages and its box in a centred 820px measure; under
// 900px nothing changes.
test('the chat on a computer (CK-106): the page column’s whole width from 900px, the measure inside, and nothing changed under 900px', () => {
  const start = appCss.indexOf('/* ---------- the chat (CK-103')
  const end = appCss.indexOf('/* ---------- the touch area (CK-99')
  const css = stripCss(appCss.slice(start, end))
  // Under 900px: the column fixed to what can be seen of the window, exactly as CK-103 drew it.
  const base = css.match(/(?:^|[}\n])\.chat \{([^}]*)\}/)![1]
  expect(base.split(';').map((line) => line.trim()).filter(Boolean)).toEqual([
    'position: fixed',
    'top: var(--chat-top, 0px)',
    'right: 0',
    'left: 0',
    'display: flex',
    'flex-direction: column',
    'height: 100vh',
    'height: var(--chat-height, 100dvh)',
  ])
  // The one block that changes the column, and only from 900px.
  const blocks = [...css.matchAll(/@media \(min-width: 900px\) \{([\s\S]*?)\n\}/g)].map((match) => match[1])
  const column = blocks.filter((body) => body.includes('.frame-col > .chat'))
  expect(column).toHaveLength(1)
  // Nowhere else in the stylesheet: no other rule reshapes the chat's column.
  const count = (text: string) => text.split('.frame-col > .chat').length - 1
  expect(count(stripCss(appCss))).toBe(count(column[0]))
  expect(count(column[0])).toBe(4)
  const ruleIn = (body: string, selector: string) =>
    body.match(new RegExp(`(?:^|[}\\n])\\s*${selector.replace(/[.*+?^${}()|[\]\\>]/g, '\\$&')} \\{([^}]*)\\}`))?.[1] ?? null
  const chat = ruleIn(column[0], '.frame-col > .chat')!
  expect(chat).toContain('width: 100%;')
  expect(chat).not.toMatch(/max-width|margin-inline/)
  expect(ruleIn(column[0], '.frame-col > .chat .thread')).toContain('padding-inline: max(16px, calc(50% - 394px));')
  expect(ruleIn(column[0], '.frame-col > .chat .chat-foot')).toContain('padding-inline: max(12px, calc(50% - 398px));')
  expect(ruleIn(column[0], '.frame-col > .chat .jump')).toContain('right: max(14px, calc(50% - 396px));')
  // The phone's insets, as they were.
  expect(css).toMatch(/(?:^|[}\n])\.thread \{[^}]*padding: 1rem 16px 1\.25rem;/)
  expect(css).toMatch(/(?:^|[}\n])\.jump \{[^}]*right: 14px;/)
  expect(css).toMatch(/(?:^|[}\n])\.chat-foot \{[^}]*padding: 0\.625rem 12px /)
})

test('the font: Source Serif 4 self-hosted from a file in the repo, its OFL licence beside it', () => {
  const face = /@font-face\s*\{([^}]*)\}/.exec(baseCss)?.[1] ?? ''
  expect(face).toContain('font-family: "Source Serif 4"')
  expect(face).toContain('font-weight: 400 600')
  expect(face).toContain('font-display: swap')
  const url = /url\("([^"]+)"\)/.exec(face)?.[1]
  expect(url).toBe('/fonts/sourceserif.woff2')
  expect(publicFonts).toContain(`/public${url}`)
  expect(publicFonts).toContain('/public/fonts/SourceSerif4-OFL.txt')
  // The display stack and its fallbacks, the body's system stack.
  expect(stripCss(tokensCss)).toContain('--font-display: "Source Serif 4", "Iowan Old Style", Georgia, serif;')
  expect(stripCss(tokensCss)).toMatch(/--font-body: -apple-system, BlinkMacSystemFont,/)
})

test('focus and motion: a 3px accent outline on :focus-visible, and reduced motion turns it all off', () => {
  const css = stripCss(baseCss)
  expect(css).toMatch(/:focus-visible \{\s*outline: 3px solid var\(--pg-events-accent\);\s*outline-offset: 2px;/)
  const reduced = /@media \(prefers-reduced-motion: reduce\) \{([\s\S]*?)\n\}/.exec(css)?.[1] ?? ''
  expect(reduced).toContain('transition: none !important')
  expect(reduced).toContain('animation: none !important')
})

test('the sign-in lockup: the heading is still the product name, and every image on the screen is decorative', () => {
  const signedOut: AuthState = {
    status: 'signedOut',
    person: null,
    signIn: () => {},
    signOut: async () => {},
    updatePerson: () => {},
  }
  const { container } = render(
    <MemoryRouter>
      <AuthContext.Provider value={signedOut}>
        <SignIn />
      </AuthContext.Provider>
    </MemoryRouter>,
  )
  const heading = screen.getByRole('heading', { level: 1 })
  expect(heading.textContent).toBe(PRODUCT_NAME)
  expect(heading.querySelector('img')?.getAttribute('alt')).toBe('')
  const images = Array.from(container.querySelectorAll('img'))
  expect(images).toHaveLength(4) // the quail and three prints
  for (const image of images) expect(image.getAttribute('alt')).toBe('')
  expect(container.querySelector('.auth-art')?.getAttribute('aria-hidden')).toBe('true')
  expect(screen.queryAllByRole('img')).toHaveLength(0)
  // The prints, in order, the middle one Steven's of 2026-12-26 (CK-116.1).
  expect(Array.from(container.querySelectorAll('.print img')).map((img) => img.getAttribute('src'))).toEqual([
    '/img/string-lights-print.webp',
    '/img/holiday-table-print.webp',
    '/img/thanksgiving-print.webp',
  ])
  // Every image the screens before the app draw is decorative, at the source.
  const tags = authArtSource.match(/<img\b[^>]*>/g) ?? []
  expect(tags.length).toBeGreaterThan(0)
  for (const tag of tags) expect(tag).toContain('alt=""')
})

test('the precache: the default pattern kept, the font and the images added, and registration still the provider’s', () => {
  expect(viteConfig).toContain("globPatterns: ['**/*.{js,wasm,css,html}', '**/*.{woff2,webp}']")
  expect(viteConfig).toContain('injectRegister: null,')
  expect(viteConfig).toContain("registerType: 'autoUpdate',")
})

test('the app icons (CK-115.1): the tab and an iPhone from index.html, an installed app from the manifest, every file there', () => {
  // Until CK-115.1 the tab drew Vite's default mark and nothing named an icon
  // for a phone, so a home screen drew the letter C.
  const files = import.meta.glob('../../public/*.{png,ico,svg}', { query: '?url', import: 'default' })
  const names = Object.keys(files).map((path) => path.replace('../../public/', ''))
  const linked = [...indexHtml.matchAll(/<link rel="(icon|apple-touch-icon)"[^>]*href="\/([^"]+)"/g)].map(
    ([, rel, href]) => `${rel} ${href}`,
  )
  expect(linked).toEqual(['icon favicon.ico', 'icon favicon-32x32.png', 'icon favicon-16x16.png', 'apple-touch-icon apple-touch-icon.png'])
  const inManifest = [...viteConfig.matchAll(/src: '\/([^']+)', sizes: '(\d+x\d+)', type: 'image\/png', purpose: '(\w+)'/g)].map(
    ([, src, sizes, purpose]) => `${src} ${sizes} ${purpose}`,
  )
  expect(inManifest).toEqual(['icon-192.png 192x192 any', 'icon-512.png 512x512 any', 'icon-maskable-512.png 512x512 maskable'])
  for (const line of [...linked.map((l) => l.split(' ')[1]), ...inManifest.map((l) => l.split(' ')[0])]) expect(names).toContain(line)
  expect(names).not.toContain('favicon.svg')
  // The installed app opens on the default theme's page colour, read from the
  // token file at build time and named nowhere else.
  expect(viteConfig).not.toMatch(/#[0-9a-f]{3,8}\b/i)
  expect(viteConfig).toContain('theme_color: DARK_PAGE,')
  expect(viteConfig).toContain('background_color: DARK_PAGE,')
})

test('every list that shows an invited address wraps it inside its own line, and no rule on .occurrence-list wraps', () => {
  // CK-93.1 (moved from CK-93's pin, which held the rule to the outside card
  // alone): measured in headless Chrome with a 72-character address and no
  // break opportunity in it, a standalone gathering's Waiting on ran past its
  // card at 320–637px and 900–988px, and a group's People page's Pending
  // invitations at 320–645px and 900–997px. So the rule is one class,
  // .address-list, carried by every list that shows an address — WaitingOn's
  // (the card and a standalone gathering's section, one component) and the
  // People page's — in place of the card-scoped rule. .occurrence-list itself
  // serves the dates, the members, requests, the co-hosts and the Invited
  // list, none of which holds an address, so no rule on it may wrap.
  const css = stripCss(appCss)
  const rule = css.match(/(?:^|\})\s*\.address-list > li \{([^}]*)\}/)
  expect(rule?.[1].trim()).toBe('overflow-wrap: anywhere;')
  for (const each of css.matchAll(/([^{}]+)\{([^}]*)\}/g)) {
    if (!/overflow-wrap/.test(each[2])) continue
    expect(each[1], each[1].trim()).not.toMatch(/\.occurrence-list/)
  }
  expect(css).not.toMatch(/\.outside-card \.occurrence-list/)
  const lists: [string, RegExp][] = [
    ['../components/InviteByEmail.tsx', /<ul className="occurrence-list address-list">/g],
    ['../routes/GroupPeople.tsx', /<ul className="occurrence-list address-list" aria-label="Pending invitations">/g],
  ]
  for (const [file, list] of lists) expect(sources[file].match(list), file).toHaveLength(1)
  // Nothing else carries the class: it is for an invited address alone.
  const carriers = Object.entries(sources).filter(([, text]) => text.includes('address-list')).map(([file]) => file)
  expect(carriers.sort()).toEqual(['../components/InviteByEmail.tsx', '../routes/GroupPeople.tsx'])
})
