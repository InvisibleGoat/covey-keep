// CK-110 — Download: any photo you can see, at full size, one or several
// (THE DESIGN points 4–6 and 9; THE WORDS, Steven's, 2026-12-04, as literals
// here). The values under test:
// - THE VIEWER'S DOWNLOAD, in the bar after Full screen, for every photo the
//   viewer shows. On a computer one press mints one link, fetches, saves a
//   JPEG named from the file and puts focus back on Download. On a phone the
//   press fetches with "Getting the full-size photo…" and a SECOND press,
//   Save photo, opens the share sheet with the file ready; a cancelled share
//   says nothing and offers Save photo again. A failure and the limit each
//   read their line, an alert, with Try again; moving to another photo while
//   one runs drops its answer.
// - THE SELECT MODE: Select beside the count; the tiles toggle buttons named
//   "Select {photo name}", pressing one selecting and never opening the
//   viewer; Select all {N} counting every published photo, the undrawn ones
//   included; Clear; Download {n} photos (disabled at none); Cancel. The links
//   in requests of MAX_DOWNLOAD_BATCH; on a computer one photo at a time with
//   "Downloading {i} of {n}…", then the done line and Done; on a phone up to
//   SHARE_BATCH a sheet, Save {k} photos, then "{done} of {n} saved." and Save
//   the next {k}. A failure partway keeps what was done, and Try the rest
//   downloads only the rest; a 429 reads the limit line.
// - FOCUS after each answer (the CK-94 rule), and a person who moved
//   elsewhere keeping their place.
// - NO PRESIGNED URL IN THE MARKUP, ever: a watcher on the document fails the
//   test the moment one appears.
import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import appCss from '../App.css?raw'
import baseCss from '../styles/base.css?raw'
import { GatheringMedia } from '../components/GatheringMedia'
import { MAX_DOWNLOAD_BATCH, SHARE_BATCH } from '../lib/downloads'
import { withEmptyChat } from '../test-support/chat'
import { dropFocusToBody, gate, settle, type Gate } from '../test-support/focus'

const TITLE = 'Sunday Supper'
const ZONE = 'America/Chicago'
const ADDED_AT = '2026-07-04T13:00:00+00:00'

const GETTING = 'Getting the full-size photo…'
const FAILED = "The photo couldn't be downloaded just now."
const LIMIT = "You've downloaded a lot of photos in the last hour. Try again in a little while."
const CHOOSE = 'Choose the photos to download.'
const PART_FAILED = (done: number, n: number) =>
  `Some photos couldn't be downloaded just now. ${done} of ${n} were downloaded.`

type Row = Record<string, unknown> & { id: string }

function json(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), { status })
}

function photo(n: number, over: Record<string, unknown> = {}): Row {
  return {
    id: `m-${n}`,
    gathering_id: 'g-1',
    occurrence_id: null,
    status: 'ready',
    publication_state: 'live',
    upload_content_type: 'image/heic',
    upload_size_bytes: 1000,
    uploaded_at: ADDED_AT,
    created_at: ADDED_AT,
    uploader_display_name: 'Nate Okafor',
    is_own: false,
    removed_at: null,
    filename: `IMG_${n}.HEIC`,
    caption: null,
    tags: [],
    published_at: ADDED_AT,
    failure_reason: null,
    ...over,
  }
}

const photos = (count: number, over: (n: number) => Record<string, unknown> = () => ({})) =>
  Array.from({ length: count }, (_, i) => photo(i + 1, over(i + 1)))

// The world the fake server answers from.
interface World {
  rows: Row[]
  // The answer to each downloads request, in turn; past the list, every id
  // served.
  answers: ((ids: string[]) => Response)[]
  // Ids whose full-size object the bucket refuses (once each, unless kept).
  failing: Set<string>
  // A gate the bucket holds every full-size fetch on, while set.
  hold: Gate | null
  requests: string[][]
  fetched: { id: string; credentials: RequestCredentials | undefined }[]
}

let world: World

function served(ids: string[]): Response {
  return json(200, {
    items: ids.map((id) => ({
      media_id: id,
      url: `https://r2.invalid/media/${id}/archival?X-Amz-Signature=dl-${id}`,
      content_type: 'image/jpeg',
      size_bytes: 1000,
      expires_in: 900,
    })),
  })
}

function stubServer() {
  const mock = vi.fn(async (url: string, init?: RequestInit) => {
    const method = init?.method ?? 'GET'
    const raw = String(url)
    if (raw.startsWith('https://r2.invalid/')) {
      const full = raw.match(/\/media\/([\w-]+)\/archival\?/)
      if (full) {
        world.fetched.push({ id: full[1], credentials: init?.credentials })
        if (world.hold) await world.hold.promise
        if (world.failing.has(full[1])) {
          world.failing.delete(full[1])
          return new Response(null, { status: 500 })
        }
        return new Response(new Uint8Array(1000), { status: 200 })
      }
      return new Response(new Uint8Array(raw.includes('/web?') ? 100 : 3), { status: 200 })
    }
    const path = raw.replace(/^https?:\/\/[^/]+/, '')
    if (method === 'POST' && path === '/gatherings/g-1/media/downloads') {
      const ids = (JSON.parse(String(init?.body)) as { media_ids: string[] }).media_ids
      world.requests.push(ids)
      const answer = world.answers.shift()
      return answer ? answer(ids) : served(ids)
    }
    if (method === 'GET' && path.startsWith('/gatherings/g-1/media')) {
      return json(200, { media: world.rows })
    }
    const layer = path.match(/^\/media\/([\w-]+)\/url\?layer=(\w+)$/)
    if (method === 'GET' && layer) {
      return json(200, { url: `https://r2.invalid/media/${layer[1]}/${layer[2]}?X-Amz-Signature=v`, method: 'GET' })
    }
    throw new Error(`no stub for ${method} ${path}`)
  })
  vi.stubGlobal('fetch', withEmptyChat(mock))
  return mock
}

function renderSection(over: Partial<Parameters<typeof GatheringMedia>[0]> = {}) {
  return render(
    <MemoryRouter initialEntries={['/gatherings/g-1']}>
      <Routes>
        <Route
          path="/gatherings/:id"
          element={
            <>
              <button type="button">Elsewhere</button>
              <GatheringMedia
                gatheringId="g-1"
                isHost={false}
                requiresApproval={false}
                occurrences={null}
                canUpload={false}
                gatheringTitle={TITLE}
                zone={ZONE}
                pollIntervalMs={20}
                searchDebounceMs={20}
                {...over}
              />
            </>
          }
        />
      </Routes>
    </MemoryRouter>,
  )
}

// What the device was handed: a save per photo (its name and its bytes), and
// each share sheet's files.
const saves: { name: string; href: string }[] = []
const created: { url: string; size: number }[] = []
const revoked: string[] = []
const sheets: File[][] = []
let shareAnswer: (() => Promise<void>) | null = null
let markupLeak: string | null = null
let watcher: MutationObserver | null = null
// Object URLs unique across the file, so a revoke an earlier test's timer
// still owes can never be read as this test's.
let objectUrls = 0

function setNavigator(props: Record<string, unknown>) {
  for (const [key, value] of Object.entries(props)) {
    Object.defineProperty(navigator, key, { value, configurable: true, writable: true })
  }
}

// A phone: a coarse pointer and a share sheet that takes files.
function aPhone() {
  vi.stubGlobal(
    'matchMedia',
    vi.fn((query: string) => ({ matches: query === '(pointer: coarse)', media: query, addEventListener() {}, removeEventListener() {} })),
  )
  setNavigator({
    canShare: (data: { files?: File[] }) => Array.isArray(data.files),
    share: vi.fn((data: { files: File[] }) => {
      sheets.push(data.files)
      return shareAnswer ? shareAnswer() : Promise.resolve()
    }),
  })
}

const cancelOnce = () => {
  shareAnswer = () => {
    shareAnswer = null
    return Promise.reject(Object.assign(new Error('closed'), { name: 'AbortError' }))
  }
}

beforeEach(() => {
  world = { rows: photos(3), answers: [], failing: new Set(), hold: null, requests: [], fetched: [] }
  saves.length = 0
  created.length = 0
  revoked.length = 0
  sheets.length = 0
  shareAnswer = null
  markupLeak = null
  Object.assign(URL, {
    createObjectURL: (blob: Blob) => {
      objectUrls += 1
      const url = `blob:stub-${objectUrls}`
      created.push({ url, size: blob.size })
      return url
    },
    revokeObjectURL: (url: string) => {
      revoked.push(url)
    },
  })
  vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (this: HTMLAnchorElement) {
    saves.push({ name: this.download, href: this.getAttribute('href') ?? '' })
  })
  // The presigned URL never reaches the markup: watched on every change.
  watcher = new MutationObserver(() => {
    const html = document.documentElement.outerHTML
    if (markupLeak === null && /r2\.invalid|X-Amz/.test(html)) markupLeak = html
  })
  watcher.observe(document.documentElement, { subtree: true, childList: true, attributes: true, characterData: true })
  stubServer()
})

afterEach(() => {
  watcher?.disconnect()
  expect(markupLeak, 'a presigned URL reached the markup').toBeNull()
  cleanup()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
  for (const key of ['share', 'canShare']) delete (navigator as unknown as Record<string, unknown>)[key]
})

const tileName = (i: number, n: number) => `Photo ${i} of ${n} in ${TITLE}`

async function openViewer(i = 2, n = 3) {
  fireEvent.click(await screen.findByRole('button', { name: tileName(i, n) }))
  return screen.getByRole('dialog')
}

const downloadButton = (viewer: HTMLElement) => within(viewer).getByRole('button', { name: 'Download' })

// =============================================================================
// The viewer's Download
// =============================================================================

test('Download sits in the bar after Full screen, an icon with its label', async () => {
  renderSection()
  const viewer = await openViewer()
  const bar = viewer.querySelector('.vbar') as HTMLElement
  const names = within(bar)
    .getAllByRole('button')
    .map((button) => button.getAttribute('aria-label') ?? button.textContent)
  expect(names).toEqual(['Close', 'Full screen', 'Download'])
  const button = downloadButton(viewer)
  expect(button.textContent).toBe('Download')
  expect(button.querySelector('svg[aria-hidden="true"]')).not.toBeNull()
})

test('on a computer one press mints one link, fetches with no credentials, saves a JPEG named from the file, revokes, and puts focus back on Download', async () => {
  world.hold = gate()
  renderSection()
  const viewer = await openViewer()
  const button = downloadButton(viewer)
  button.focus()
  fireEvent.click(button)
  expect(await within(viewer).findByText(GETTING)).toBeTruthy()
  expect(within(viewer).getByRole('status').textContent).toBe(GETTING)
  await waitFor(() => expect(button.hasAttribute('disabled')).toBe(true))
  dropFocusToBody()
  await act(async () => world.hold?.release())
  await waitFor(() => expect(saves).toHaveLength(1))
  expect(world.requests).toEqual([['m-2']])
  expect(world.fetched).toEqual([{ id: 'm-2', credentials: 'omit' }])
  expect(saves[0].name).toBe('IMG_2.jpg')
  expect(saves[0].href).toMatch(/^blob:/)
  expect(created.find((c) => c.url === saves[0].href)?.size).toBe(1000)
  await waitFor(() => expect(revoked).toContain(saves[0].href), { timeout: 3000 })
  await waitFor(() => expect(document.activeElement).toBe(downloadButton(viewer)))
  expect(within(viewer).queryByText(GETTING)).toBeNull()
  expect(sheets).toHaveLength(0)
})

test('on a phone the first press fetches and the second, Save photo, opens the share sheet with the file — never before the fetch has landed', async () => {
  aPhone()
  world.hold = gate()
  renderSection()
  const viewer = await openViewer()
  fireEvent.click(downloadButton(viewer))
  expect(await within(viewer).findByText(GETTING)).toBeTruthy()
  expect(within(viewer).queryByRole('button', { name: 'Save photo' })).toBeNull()
  expect(sheets).toHaveLength(0)
  dropFocusToBody()
  await act(async () => world.hold?.release())
  const save = await within(viewer).findByRole('button', { name: 'Save photo' })
  await waitFor(() => expect(document.activeElement).toBe(save))
  expect(sheets).toHaveLength(0)
  expect(saves).toHaveLength(0)
  fireEvent.click(save)
  expect(sheets).toHaveLength(1)
  expect(sheets[0].map((file) => [file.name, file.type])).toEqual([['IMG_2.jpg', 'image/jpeg']])
  await waitFor(() => expect(within(viewer).queryByRole('button', { name: 'Save photo' })).toBeNull())
  await waitFor(() => expect(document.activeElement).toBe(downloadButton(viewer)))
  expect(world.requests).toEqual([['m-2']])
})

test('a share the person cancels says nothing and offers Save photo again', async () => {
  aPhone()
  renderSection()
  const viewer = await openViewer()
  fireEvent.click(downloadButton(viewer))
  const save = await within(viewer).findByRole('button', { name: 'Save photo' })
  cancelOnce()
  fireEvent.click(save)
  await settle()
  expect(within(viewer).queryByRole('alert')).toBeNull()
  expect(within(viewer).getByRole('button', { name: 'Save photo' })).toBeTruthy()
  fireEvent.click(within(viewer).getByRole('button', { name: 'Save photo' }))
  expect(sheets).toHaveLength(2)
  // One link, one fetch: the file was ready both times.
  expect(world.requests).toHaveLength(1)
})

test('a failed fetch reads its line, an alert, with Try again taking focus; Try again downloads it', async () => {
  world.failing.add('m-2')
  renderSection()
  const viewer = await openViewer()
  fireEvent.click(downloadButton(viewer))
  const alert = await within(viewer).findByRole('alert')
  expect(alert.textContent).toContain(FAILED)
  const again = within(viewer).getByRole('button', { name: 'Try again' })
  await waitFor(() => expect(document.activeElement).toBe(again))
  expect(saves).toHaveLength(0)
  fireEvent.click(again)
  await waitFor(() => expect(saves.map((s) => s.name)).toEqual(['IMG_2.jpg']))
  expect(within(viewer).queryByRole('alert')).toBeNull()
})

test('the limit reads its line, an alert, with Try again; nothing is fetched', async () => {
  world.answers.push(() => json(429, { detail: { code: 'too_many_downloads', message: 'x' } }))
  renderSection()
  const viewer = await openViewer()
  fireEvent.click(downloadButton(viewer))
  const alert = await within(viewer).findByRole('alert')
  expect(alert.textContent).toContain(LIMIT)
  expect(within(viewer).getByRole('button', { name: 'Try again' })).toBeTruthy()
  expect(world.fetched).toEqual([])
})

test('moving to another photo while one downloads drops its answer: nothing is saved, and the new photo reads nothing', async () => {
  world.hold = gate()
  renderSection()
  const viewer = await openViewer()
  fireEvent.click(downloadButton(viewer))
  await within(viewer).findByText(GETTING)
  fireEvent.click(within(viewer).getByRole('button', { name: 'Next photo' }))
  await waitFor(() => expect(viewer.querySelector('.vtitle b')?.textContent).toBe('IMG_3.HEIC'))
  expect(within(viewer).queryByText(GETTING)).toBeNull()
  await act(async () => world.hold?.release())
  await settle()
  expect(saves).toHaveLength(0)
  expect(within(viewer).queryByRole('alert')).toBeNull()
  // And the new photo downloads on its own press.
  await waitFor(() => expect(downloadButton(viewer).hasAttribute('disabled')).toBe(false))
  fireEvent.click(downloadButton(viewer))
  await waitFor(() => expect(saves.map((s) => s.name)).toEqual(['IMG_3.jpg']))
})

test('a photo opened from its row — a waiting photo of one’s own — has Download too', async () => {
  world.rows = [photo(1), photo(2, { publication_state: 'pending', is_own: true, published_at: null })]
  renderSection()
  const row = await screen.findByRole('button', { name: 'Open photo added by You' })
  fireEvent.click(row)
  const viewer = screen.getByRole('dialog')
  fireEvent.click(downloadButton(viewer))
  await waitFor(() => expect(saves.map((s) => s.name)).toEqual(['IMG_2.jpg']))
  expect(world.requests).toEqual([['m-2']])
})

// =============================================================================
// The select mode
// =============================================================================

const selectButton = () => screen.getByRole('button', { name: 'Select' })
const choose = () => screen.getByRole('group', { name: CHOOSE })

test('Select sits beside the count, and only where the grid has a published photo', async () => {
  world.rows = [photo(1, { publication_state: 'pending', is_own: true, published_at: null })]
  const { unmount } = renderSection()
  await screen.findByText(/IMG_1\.HEIC/)
  expect(screen.queryByRole('button', { name: 'Select' })).toBeNull()
  unmount()
  world.rows = photos(2)
  renderSection()
  await screen.findByRole('button', { name: tileName(1, 2) })
  const head = document.querySelector('.photos-head') as HTMLElement
  expect(within(head).getByRole('button', { name: 'Select' })).toBeTruthy()
})

test('Select opens the select mode on its group, labelled by its line; each tile a toggle named for its photo, which never opens the viewer', async () => {
  renderSection()
  await screen.findByRole('button', { name: tileName(1, 3) })
  fireEvent.click(selectButton())
  const group = choose()
  await waitFor(() => expect(document.activeElement).toBe(group))
  expect(screen.getByText(CHOOSE)).toBeTruthy()
  expect(screen.queryByRole('button', { name: tileName(1, 3) })).toBeNull()
  const first = screen.getByRole('button', { name: 'Select IMG_1.HEIC' })
  expect(first.getAttribute('aria-pressed')).toBe('false')
  fireEvent.click(first)
  expect(first.getAttribute('aria-pressed')).toBe('true')
  expect(screen.queryByRole('dialog')).toBeNull()
  fireEvent.click(first)
  expect(first.getAttribute('aria-pressed')).toBe('false')
})

test('Download’s label follows the count — disabled at none — and Clear empties it', async () => {
  renderSection()
  await screen.findByRole('button', { name: tileName(1, 3) })
  fireEvent.click(selectButton())
  const group = choose()
  const download = () => within(group).getByRole('button', { name: /^Download/ })
  expect(download().textContent).toBe('Download photos')
  expect(download().hasAttribute('disabled')).toBe(true)
  fireEvent.click(screen.getByRole('button', { name: 'Select IMG_1.HEIC' }))
  expect(download().textContent).toBe('Download 1 photo')
  expect(download().hasAttribute('disabled')).toBe(false)
  fireEvent.click(screen.getByRole('button', { name: 'Select IMG_3.HEIC' }))
  expect(download().textContent).toBe('Download 2 photos')
  fireEvent.click(within(group).getByRole('button', { name: 'Clear' }))
  expect(download().textContent).toBe('Download photos')
  expect(screen.getByRole('button', { name: 'Select IMG_1.HEIC' }).getAttribute('aria-pressed')).toBe('false')
})

test('Cancel leaves the select mode and puts focus back on Select; the tiles open the viewer again', async () => {
  renderSection()
  await screen.findByRole('button', { name: tileName(1, 3) })
  fireEvent.click(selectButton())
  fireEvent.click(screen.getByRole('button', { name: 'Select IMG_1.HEIC' }))
  fireEvent.click(within(choose()).getByRole('button', { name: 'Cancel' }))
  await waitFor(() => expect(document.activeElement).toBe(selectButton()))
  expect(screen.queryByRole('group', { name: CHOOSE })).toBeNull()
  fireEvent.click(screen.getByRole('button', { name: tileName(1, 3) }))
  expect(screen.getByRole('dialog')).toBeTruthy()
})

test('Select all {N} selects every published photo in the list — the ones See all has not drawn included — and Download asks for them all, in the grid’s order', async () => {
  world.rows = [...photos(10), photo(11, { publication_state: 'pending', is_own: true, published_at: null })]
  renderSection()
  await screen.findByRole('button', { name: tileName(1, 10) })
  fireEvent.click(selectButton())
  // Six drawn on a phone; ten published.
  expect(screen.getAllByRole('button', { name: /^Select IMG_/ })).toHaveLength(6)
  fireEvent.click(within(choose()).getByRole('button', { name: 'Select all 10' }))
  const download = within(choose()).getByRole('button', { name: 'Download 10 photos' })
  fireEvent.click(download)
  await waitFor(() => expect(saves).toHaveLength(10))
  expect(world.requests).toEqual([Array.from({ length: 10 }, (_, i) => `m-${i + 1}`)])
})

test('on a computer: one photo at a time, “Downloading {i} of {n}…” in a polite live region, then the done line and Done, which takes focus and leaves for Select', async () => {
  world.hold = gate()
  renderSection()
  await screen.findByRole('button', { name: tileName(1, 3) })
  fireEvent.click(selectButton())
  fireEvent.click(within(choose()).getByRole('button', { name: 'Select all 3' }))
  fireEvent.click(within(choose()).getByRole('button', { name: 'Download 3 photos' }))
  const status = await within(choose()).findByText('Downloading 1 of 3…')
  expect(status.closest('[role="status"]')?.getAttribute('aria-live') ?? 'polite').toBe('polite')
  expect(status.closest('[role="status"]')).not.toBeNull()
  // One at a time: the second is not fetched until the first is saved.
  expect(world.fetched.map((f) => f.id)).toEqual(['m-1'])
  dropFocusToBody()
  const held = world.hold
  world.hold = null
  await act(async () => held?.release())
  const done = await within(choose()).findByRole('button', { name: 'Done' })
  expect(within(choose()).getByText('3 photos downloaded.')).toBeTruthy()
  expect(saves.map((s) => s.name)).toEqual(['IMG_1.jpg', 'IMG_2.jpg', 'IMG_3.jpg'])
  await waitFor(() => expect(document.activeElement).toBe(done))
  await waitFor(() => expect(saves.every((save) => revoked.includes(save.href))).toBe(true), { timeout: 3000 })
  fireEvent.click(done)
  await waitFor(() => expect(document.activeElement).toBe(selectButton()))
  expect(screen.queryByRole('group', { name: CHOOSE })).toBeNull()
})

test('one photo reads in the singular: “1 photo downloaded.”', async () => {
  renderSection()
  await screen.findByRole('button', { name: tileName(1, 3) })
  fireEvent.click(selectButton())
  fireEvent.click(screen.getByRole('button', { name: 'Select IMG_2.HEIC' }))
  fireEvent.click(within(choose()).getByRole('button', { name: 'Download 1 photo' }))
  expect(await within(choose()).findByText('1 photo downloaded.')).toBeTruthy()
})

test('the links in requests of MAX_DOWNLOAD_BATCH', async () => {
  expect(MAX_DOWNLOAD_BATCH).toBe(100)
  world.rows = photos(120)
  renderSection()
  await screen.findByRole('button', { name: tileName(1, 120) })
  fireEvent.click(selectButton())
  fireEvent.click(within(choose()).getByRole('button', { name: 'Select all 120' }))
  fireEvent.click(within(choose()).getByRole('button', { name: 'Download 120 photos' }))
  await within(choose()).findByText('120 photos downloaded.', {}, { timeout: 10000 })
  expect(world.requests.map((ids) => ids.length)).toEqual([100, 20])
  expect(saves).toHaveLength(120)
})

test('a name already used in the batch is numbered, and the caption is never the name', async () => {
  world.rows = [photo(1, { filename: 'IMG_1.HEIC', caption: 'The pie table' }), photo(2, { filename: 'IMG_1.HEIC' }), photo(3, { filename: null })]
  renderSection()
  await screen.findByRole('button', { name: tileName(1, 3) })
  fireEvent.click(selectButton())
  fireEvent.click(within(choose()).getByRole('button', { name: 'Select all 3' }))
  fireEvent.click(within(choose()).getByRole('button', { name: 'Download 3 photos' }))
  await within(choose()).findByText('3 photos downloaded.')
  expect(saves.map((s) => s.name)).toEqual(['IMG_1.jpg', 'IMG_1 (2).jpg', 'Photo.jpg'])
})

test('a failure partway keeps what was done: its line, an alert, and Try the rest, which takes focus and downloads only the rest', async () => {
  world.rows = photos(5)
  world.failing.add('m-3')
  renderSection()
  await screen.findByRole('button', { name: tileName(1, 5) })
  fireEvent.click(selectButton())
  fireEvent.click(within(choose()).getByRole('button', { name: 'Select all 5' }))
  fireEvent.click(within(choose()).getByRole('button', { name: 'Download 5 photos' }))
  const alert = await within(choose()).findByRole('alert')
  expect(alert.textContent).toBe(PART_FAILED(2, 5))
  const rest = within(choose()).getByRole('button', { name: 'Try the rest' })
  await waitFor(() => expect(document.activeElement).toBe(rest))
  expect(saves.map((s) => s.name)).toEqual(['IMG_1.jpg', 'IMG_2.jpg'])
  fireEvent.click(rest)
  await within(choose()).findByText('5 photos downloaded.')
  expect(world.requests).toEqual([
    ['m-1', 'm-2', 'm-3', 'm-4', 'm-5'],
    ['m-3', 'm-4', 'm-5'],
  ])
  expect(saves.map((s) => s.name)).toEqual(['IMG_1.jpg', 'IMG_2.jpg', 'IMG_3.jpg', 'IMG_4.jpg', 'IMG_5.jpg'])
})

test('a 429 partway reads the limit line, keeping what was done, and Try the rest goes on from there', async () => {
  world.rows = photos(120)
  world.answers.push(served, () => json(429, { detail: { code: 'too_many_downloads', message: 'x' } }))
  renderSection()
  await screen.findByRole('button', { name: tileName(1, 120) })
  fireEvent.click(selectButton())
  fireEvent.click(within(choose()).getByRole('button', { name: 'Select all 120' }))
  fireEvent.click(within(choose()).getByRole('button', { name: 'Download 120 photos' }))
  const alert = await within(choose()).findByRole('alert', {}, { timeout: 10000 })
  expect(alert.textContent).toBe(LIMIT)
  expect(saves).toHaveLength(100)
  fireEvent.click(within(choose()).getByRole('button', { name: 'Try the rest' }))
  await within(choose()).findByText('120 photos downloaded.', {}, { timeout: 10000 })
  expect(world.requests.map((ids) => ids.length)).toEqual([100, 20, 20])
  expect(world.requests[2][0]).toBe('m-101')
})

test('on a phone: up to SHARE_BATCH fetched a sheet, Save {k} photos, then “{done} of {n} saved.” and Save the next {k}, then the saved line and Done', async () => {
  expect(SHARE_BATCH).toBe(20)
  aPhone()
  world.rows = photos(25)
  world.hold = gate()
  renderSection()
  await screen.findByRole('button', { name: tileName(1, 25) })
  fireEvent.click(selectButton())
  fireEvent.click(within(choose()).getByRole('button', { name: 'Select all 25' }))
  fireEvent.click(within(choose()).getByRole('button', { name: 'Download 25 photos' }))
  expect(await within(choose()).findByText('Getting 1 of 25…')).toBeTruthy()
  const held = world.hold
  world.hold = null
  dropFocusToBody()
  await act(async () => held?.release())
  const save = await within(choose()).findByRole('button', { name: 'Save 20 photos' })
  await waitFor(() => expect(document.activeElement).toBe(save))
  expect(sheets).toHaveLength(0)
  expect(world.requests.map((ids) => ids.length)).toEqual([20])
  fireEvent.click(save)
  expect(sheets).toHaveLength(1)
  expect(sheets[0]).toHaveLength(20)
  expect(sheets[0][0].name).toBe('IMG_1.jpg')
  const next = await within(choose()).findByRole('button', { name: 'Save the next 5' })
  expect(within(choose()).getByText('20 of 25 saved.')).toBeTruthy()
  await waitFor(() => expect(document.activeElement).toBe(next))
  cancelOnce()
  fireEvent.click(next)
  await settle()
  // A cancel says nothing and offers the same button.
  expect(within(choose()).queryByRole('alert')).toBeNull()
  fireEvent.click(within(choose()).getByRole('button', { name: 'Save the next 5' }))
  expect(sheets.map((files) => files.length)).toEqual([20, 5, 5])
  const done = await within(choose()).findByRole('button', { name: 'Done' })
  expect(within(choose()).getByText('25 photos saved.')).toBeTruthy()
  await waitFor(() => expect(document.activeElement).toBe(done))
  expect(saves).toHaveLength(0)
  expect(world.requests.map((ids) => ids.length)).toEqual([20, 5])
})

test('on a phone one photo reads Save 1 photo', async () => {
  aPhone()
  renderSection()
  await screen.findByRole('button', { name: tileName(1, 3) })
  fireEvent.click(selectButton())
  fireEvent.click(screen.getByRole('button', { name: 'Select IMG_1.HEIC' }))
  fireEvent.click(within(choose()).getByRole('button', { name: 'Download 1 photo' }))
  fireEvent.click(await within(choose()).findByRole('button', { name: 'Save 1 photo' }))
  expect(await within(choose()).findByText('1 photo saved.')).toBeTruthy()
})

test('a person who moved elsewhere while the photos downloaded keeps their place', async () => {
  world.hold = gate()
  renderSection()
  await screen.findByRole('button', { name: tileName(1, 3) })
  fireEvent.click(selectButton())
  fireEvent.click(within(choose()).getByRole('button', { name: 'Select all 3' }))
  fireEvent.click(within(choose()).getByRole('button', { name: 'Download 3 photos' }))
  await within(choose()).findByText('Downloading 1 of 3…')
  const elsewhere = screen.getByRole('button', { name: 'Elsewhere' })
  elsewhere.focus()
  const held = world.hold
  world.hold = null
  await act(async () => held?.release())
  await within(choose()).findByRole('button', { name: 'Done' })
  await settle()
  expect(document.activeElement).toBe(elsewhere)
})

// The fix-up: a chosen tile keeps the focus ring. Until it, the chosen mark was
// an outline on .ph[aria-pressed='true'] (0,2,0), which beat base.css's
// :focus-visible (0,1,0), so a focused chosen tile looked like an unfocused one.
test('a chosen tile keeps the focus ring: its mark is an inset ring on a layer above the photo, and no rule on a tile itself sets an outline', () => {
  const strip = (css: string) => css.replace(/\/\*[\s\S]*?\*\//g, '')
  const rules = [...strip(appCss).matchAll(/([^{}]+)\{([^}]*)\}/g)].map((match) => ({
    selectors: match[1].split(',').map((selector) => selector.trim()),
    body: match[2],
  }))
  // base.css's ring is the only outline a tile can have.
  expect(strip(baseCss)).toMatch(/(^|\n):focus-visible\s*\{[^}]*outline:\s*3px solid var\(--pg-events-accent\)/)
  const onTile = /^\.ph(\[[^\]]*\]|:[\w-]+(\([^)]*\))?)*$/
  const tileRules = rules.flatMap((rule) => rule.selectors.filter((selector) => onTile.test(selector)).map((selector) => [selector, rule.body] as const))
  for (const [selector, body] of tileRules) expect(body, selector).not.toMatch(/\boutline\b/)
  // The mark: a layer over the whole tile, above the dimmed photo, that takes no press.
  const marks = rules.filter((rule) => rule.selectors.includes(".ph[aria-pressed='true']::before"))
  expect(marks).toHaveLength(1)
  const mark = marks[0].body
  expect(mark).toMatch(/content:\s*''/)
  expect(mark).toMatch(/position:\s*absolute/)
  expect(mark).toMatch(/inset:\s*0/)
  expect(mark).toMatch(/z-index:\s*[1-9]/)
  expect(mark).toMatch(/border-radius:\s*inherit/)
  expect(mark).toMatch(/pointer-events:\s*none/)
  expect(mark).toMatch(/box-shadow:\s*inset 0 0 0 4px var\(--pg-events-accent\)/)
})

// The second fix-up: every button the viewer's bar, its Download line and the
// select mode draw is an app button — the pill, the icon button or the link —
// never the browser's own. Until it, Download (the bar) and Save photo (the
// line, a phone's path) carried no button class: 111 by 35, in a grey bevel.
const APP_BUTTON = ['btn', 'iconbtn', 'link-button']
const plainButtons = (root: Element) =>
  [...root.querySelectorAll('button')]
    .filter((button) => !APP_BUTTON.some((name) => button.classList.contains(name)))
    .map((button) => button.textContent || button.getAttribute('aria-label'))

test('every button in the viewer’s bar, its Download line and the select mode is an app button: Download and Save photo the pill', async () => {
  aPhone()
  world.failing.add('m-3')
  renderSection()
  const viewer = await openViewer()
  const bar = viewer.querySelector('.vbar') as HTMLElement
  expect(plainButtons(bar)).toEqual([])
  expect(downloadButton(viewer).classList.contains('btn')).toBe(true)
  fireEvent.click(downloadButton(viewer))
  const save = await within(viewer).findByRole('button', { name: 'Save photo' })
  expect(save.classList.contains('btn')).toBe(true)
  expect(save.classList.contains('btn-primary')).toBe(true)
  expect(plainButtons(viewer.querySelector('.vdownload') as HTMLElement)).toEqual([])
  fireEvent.click(within(viewer).getByRole('button', { name: 'Next photo' }))
  fireEvent.click(downloadButton(viewer))
  await within(viewer).findByRole('alert')
  expect(plainButtons(viewer.querySelector('.vdownload') as HTMLElement)).toEqual([])
  fireEvent.click(within(viewer).getByRole('button', { name: 'Close' }))
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  fireEvent.click(selectButton())
  expect(plainButtons(choose())).toEqual([])
  fireEvent.click(within(choose()).getByRole('button', { name: 'Select all 3' }))
  fireEvent.click(within(choose()).getByRole('button', { name: 'Download 3 photos' }))
  await within(choose()).findByRole('button', { name: /^Save \d photos?$/ })
  expect(plainButtons(choose())).toEqual([])
})

// The third fix-up (Steven, 2026-12-05, "Icon-only first"): below 640px the
// viewer's Download draws as the bar's icon buttons do, 48 by 48 with its icon
// alone, so the photo's name has room; its word stays in the DOM, clipped out of
// sight and never display: none or visibility: hidden, so its name is Download at
// every width. From 640px it is the pill with its label, as before.
test('below 640px Download is the icon alone, 48 by 48, its word clipped and still its name; from 640px the pill with its label', async () => {
  renderSection()
  const viewer = await openViewer()
  const label = downloadButton(viewer).querySelector('.vdownload-label')
  expect(label?.textContent).toBe('Download')
  expect(downloadButton(viewer).classList.contains('btn')).toBe(true)

  const css = appCss.replace(/\/\*[\s\S]*?\*\//g, '')
  // Nothing anywhere takes the word out of the name.
  for (const match of css.matchAll(/([^{}]*\.vdownload-label[^{}]*)\{([^}]*)\}/g)) {
    expect(match[2], match[1].trim()).not.toMatch(/display:\s*none|visibility:\s*hidden/)
  }
  const at = css.indexOf('@media (max-width: 639px)')
  expect(at).toBeGreaterThan(-1)
  let depth = 0
  let end = css.indexOf('{', at)
  for (let i = end; i < css.length; i += 1) {
    if (css[i] === '{') depth += 1
    if (css[i] === '}') depth -= 1
    if (depth === 0) {
      end = i
      break
    }
  }
  const narrow = css.slice(css.indexOf('{', at) + 1, end)
  const rule = (selector: string) =>
    [...narrow.matchAll(/([^{}]+)\{([^}]*)\}/g)].find((match) => match[1].split(',').map((s) => s.trim()).includes(selector))?.[2] ?? ''
  const button = rule('.vbar .vdownload-button')
  expect(button).toMatch(/width:\s*48px/)
  expect(button).toMatch(/height:\s*48px/)
  expect(button).toMatch(/padding:\s*0/)
  expect(button).toMatch(/border-radius:\s*14px/)
  expect(button).toMatch(/background:\s*transparent/)
  const word = rule('.vbar .vdownload-label')
  expect(word).toMatch(/position:\s*absolute/)
  expect(word).toMatch(/width:\s*1px/)
  expect(word).toMatch(/height:\s*1px/)
  expect(word).toMatch(/overflow:\s*hidden/)
  expect(word).toMatch(/clip:\s*rect\(0 0 0 0\)/)
  expect(word).toMatch(/white-space:\s*nowrap/)
  expect(rule('.vbar .vdownload-button:hover:not(:disabled)')).toMatch(/background:\s*var\(--ck-tint\)/)
})
