// CK-117 — the emoji a message box offers: six short groups with their approved
// names, each emoji once and each with a name of its own for a screen reader.
import { expect, test } from 'vitest'
import { ADD_EMOJI, EMOJI, EMOJI_GROUPS } from './emoji'

const all = EMOJI_GROUPS.flatMap((group) => group.emoji)

test('the words, and the six groups in their order', () => {
  expect([ADD_EMOJI, EMOJI]).toEqual(['Add an emoji', 'Emoji'])
  expect(EMOJI_GROUPS.map((group) => group.name)).toEqual([
    'Smileys',
    'Hands and people',
    'Hearts',
    'Food and parties',
    'Animals and nature',
    'Things',
  ])
})

test('150 in all, none twice, each named and no name twice', () => {
  expect(all).toHaveLength(150)
  expect(new Set(all.map(([emoji]) => emoji)).size).toBe(150)
  expect(new Set(all.map(([, name]) => name)).size).toBe(150)
  for (const [emoji, name] of all) {
    expect(name).toMatch(/^[A-Z][A-Za-z-]*( [A-Za-z-]+)*$/)
    // One emoji, drawn as a picture and not as text.
    expect([...new Intl.Segmenter('en', { granularity: 'grapheme' }).segment(emoji)]).toHaveLength(1)
    expect(emoji).toMatch(/\p{Emoji_Presentation}|\uFE0F/u)
  }
})
