// CK-82 — the theme, stored on the device. The value under test: the key is
// `covey-keep:theme` and holds `light` or `dark`; exactly `light` reads as
// light, and anything else, a missing key or storage that throws reads as
// dark, the default since CK-115.1 (Steven, 2026-12-24; light until then);
// choosing applies the attribute at once and stores it, and a storage
// failure still applies it for this page load. And index.html's pre-paint
// script — the one other place that touches the key — sits in <head> before
// the bundle, reads that key and nothing else, is wrapped in try, and sets
// light for exactly `light` and for nothing else, so a person who chose light
// never sees a flash of dark.
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import indexHtml from '../../index.html?raw'
import { chooseTheme, readTheme, THEME_KEY } from './theme'

function resetTheme() {
  document.documentElement.setAttribute('data-theme', 'dark')
  localStorage.clear()
}

beforeEach(resetTheme)

afterEach(() => {
  vi.restoreAllMocks()
  resetTheme()
})

test('the key is covey-keep:theme', () => {
  expect(THEME_KEY).toBe('covey-keep:theme')
})

test('exactly `light` reads as light; dark, anything else and a missing key read as dark', () => {
  expect(readTheme()).toBe('dark')
  localStorage.setItem(THEME_KEY, 'light')
  expect(readTheme()).toBe('light')
  for (const value of ['dark', 'sepia', 'Light', 'LIGHT', ' light', '', 'true', '{"theme":"light"}']) {
    localStorage.setItem(THEME_KEY, value)
    expect(readTheme(), JSON.stringify(value)).toBe('dark')
  }
})

test('storage that throws reads as dark at load, and as light once light was chosen on this page load', () => {
  vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => {
    throw new Error('blocked')
  })
  expect(readTheme()).toBe('dark')
  chooseTheme('light')
  expect(readTheme()).toBe('light')
})

test('choosing applies the attribute at once and stores the choice', () => {
  chooseTheme('dark')
  expect(document.documentElement.dataset.theme).toBe('dark')
  expect(localStorage.getItem(THEME_KEY)).toBe('dark')
  chooseTheme('light')
  expect(document.documentElement.dataset.theme).toBe('light')
  expect(localStorage.getItem(THEME_KEY)).toBe('light')
})

test('a storage failure still applies the choice for this page load', () => {
  vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
    throw new Error('quota')
  })
  expect(() => chooseTheme('light')).not.toThrow()
  expect(document.documentElement.dataset.theme).toBe('light')
  // Storage reads, but holds nothing: the next load paints dark.
  expect(localStorage.getItem(THEME_KEY)).toBeNull()
})

// ---------------------------------------------------------------------------
// index.html's pre-paint script.
// ---------------------------------------------------------------------------

const scripts = [...indexHtml.matchAll(/<script\b([^>]*)>([\s\S]*?)<\/script>/g)]
const inline = scripts.filter(([, attributes]) => !/\bsrc=/.test(attributes))
const prePaint = inline[0]?.[2] ?? ''

function runPrePaint() {
  new Function(prePaint)()
}

test('the pre-paint script: one inline script, in <head>, before the bundle', () => {
  expect(inline).toHaveLength(1)
  const at = indexHtml.indexOf(inline[0][0])
  expect(at).toBeGreaterThan(indexHtml.indexOf('<head>'))
  expect(at).toBeLessThan(indexHtml.indexOf('</head>'))
  // It is the first script in the file, so it runs before the stylesheet or
  // the bundle loads.
  expect(scripts[0][0]).toBe(inline[0][0])
  expect(at).toBeLessThan(indexHtml.indexOf('<script type="module"'))
  // And the static dark it refines is on <html> before it.
  expect(indexHtml).toContain('<html lang="en" data-theme="dark">')
  expect(indexHtml.indexOf('<html lang="en" data-theme="dark">')).toBeLessThan(at)
})

test('the pre-paint script reads only covey-keep:theme, writes nothing, and is wrapped in try', () => {
  expect(prePaint.trim()).toMatch(/^try\s*\{[\s\S]*\}\s*catch\s*\{\s*\}$/)
  const keys = [...prePaint.matchAll(/localStorage\.(\w+)\(\s*'([^']*)'/g)].map(([, method, key]) => `${method} ${key}`)
  expect(keys).toEqual([`getItem ${THEME_KEY}`])
  expect(prePaint).not.toMatch(/setItem|removeItem|clear\(|sessionStorage|prefers-color-scheme|matchMedia/)
})

test('the pre-paint script sets light for exactly `light`, and leaves dark for anything else', () => {
  localStorage.setItem(THEME_KEY, 'light')
  runPrePaint()
  expect(document.documentElement.getAttribute('data-theme')).toBe('light')

  for (const value of [null, 'dark', 'sepia', 'Light', '']) {
    resetTheme()
    if (value !== null) localStorage.setItem(THEME_KEY, value)
    runPrePaint()
    expect(document.documentElement.getAttribute('data-theme'), JSON.stringify(value)).toBe('dark')
  }
})

test('the pre-paint script: storage that throws leaves dark, and throws nothing', () => {
  vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => {
    throw new Error('blocked')
  })
  expect(runPrePaint).not.toThrow()
  expect(document.documentElement.getAttribute('data-theme')).toBe('dark')
})
