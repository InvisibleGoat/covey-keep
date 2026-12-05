// CK-110 — lib/downloads.ts, the one module for downloading: the names a
// downloaded photo takes, the device's path (share on a phone, save on a
// computer), the links' outcomes, the batching, and the rule that a presigned
// URL never leaves the module's network call (CK-38's rule).
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import * as downloads from './downloads'
import {
  MAX_DOWNLOAD_BATCH,
  SHARE_BATCH,
  devicePath,
  downloadName,
  fetchPhotos,
  requestDownloadLinks,
  saveFile,
  shareFiles,
} from './downloads'
import downloadsSource from './downloads.ts?raw'

function json(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), { status })
}

const photo = (id: string, filename: string | null = `${id}.HEIC`) => ({ id, gathering_id: 'g-1', filename })

// The navigator's share and canShare, set on the object itself and taken
// away after each test (jsdom has neither; spreading the navigator would lose
// everything on its prototype).
function setNavigator(props: Record<string, unknown>) {
  for (const [key, value] of Object.entries(props)) {
    Object.defineProperty(navigator, key, { value, configurable: true, writable: true })
  }
}

afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
  for (const key of ['share', 'canShare']) delete (navigator as unknown as Record<string, unknown>)[key]
})

// --- the names -------------------------------------------------------------------

test('a name is the file name with its extension replaced by .jpg, Photo.jpg where there is none, never the caption', () => {
  const taken = new Set<string>()
  expect(downloadName({ filename: 'IMG_0569.HEIC' }, taken)).toBe('IMG_0569.jpg')
  expect(downloadName({ filename: 'lake.dock.png' }, taken)).toBe('lake.dock.jpg')
  expect(downloadName({ filename: 'scan' }, taken)).toBe('scan.jpg')
  expect(downloadName({ filename: null }, taken)).toBe('Photo.jpg')
  expect(downloadName({ filename: '   ' }, taken)).toBe('Photo (2).jpg')
  expect(downloadName({ filename: '.heic' }, taken)).toBe('Photo (3).jpg')
  // The caption is never the name, even where it is the photo's displayed name.
  expect(downloadName({ filename: null, caption: 'Grandpa at the grill' } as never, new Set())).toBe('Photo.jpg')
})

test('the characters a file system refuses, and control characters, become a dash', () => {
  const name = downloadName({ filename: 'a/b\\c:d*e?f"g<h>i|j\u0001k\u007f.jpeg' }, new Set())
  expect(name).toBe('a-b-c-d-e-f-g-h-i-j-k-.jpg')
})

test('a name already used in the same batch takes (2), (3) and so on, whatever its case', () => {
  const taken = new Set<string>()
  expect(['IMG_1.HEIC', 'IMG_1.jpg', 'img_1.png', 'IMG_2.jpg', 'IMG_1.HEIC'].map((filename) => downloadName({ filename }, taken))).toEqual([
    'IMG_1.jpg',
    'IMG_1 (2).jpg',
    'img_1 (3).jpg',
    'IMG_2.jpg',
    'IMG_1 (4).jpg',
  ])
  // A fresh batch starts again.
  expect(downloadName({ filename: 'IMG_1.HEIC' }, new Set())).toBe('IMG_1.jpg')
})

// --- the device's path -------------------------------------------------------------

function stubDevice({ coarse, canShare }: { coarse: boolean; canShare: boolean | 'absent' }) {
  vi.stubGlobal(
    'matchMedia',
    vi.fn((query: string) => ({ matches: query === '(pointer: coarse)' && coarse, media: query, addEventListener() {}, removeEventListener() {} })),
  )
  const asked: unknown[] = []
  for (const key of ['share', 'canShare']) delete (navigator as unknown as Record<string, unknown>)[key]
  if (canShare !== 'absent') {
    setNavigator({
      canShare: (data: unknown) => {
        asked.push(data)
        return canShare
      },
      share: vi.fn(async () => {}),
    })
  }
  return asked
}

test('share where the pointer is coarse and the device can share files; save everywhere else', () => {
  const asked = stubDevice({ coarse: true, canShare: true })
  expect(devicePath()).toBe('share')
  // Asked with a JPEG file, the kind a download is.
  const files = (asked[0] as { files: File[] }).files
  expect(files).toHaveLength(1)
  expect(files[0].type).toBe('image/jpeg')
  vi.unstubAllGlobals()
  stubDevice({ coarse: true, canShare: false })
  expect(devicePath()).toBe('save')
  vi.unstubAllGlobals()
  stubDevice({ coarse: true, canShare: 'absent' })
  expect(devicePath()).toBe('save')
  vi.unstubAllGlobals()
  // A computer with a share sheet still saves.
  stubDevice({ coarse: false, canShare: true })
  expect(devicePath()).toBe('save')
  vi.unstubAllGlobals()
  vi.stubGlobal('matchMedia', undefined)
  expect(devicePath()).toBe('save')
})

test('save: a blob: URL on an <a download> clicked by script, then revoked', async () => {
  const made: Blob[] = []
  const revoked: string[] = []
  Object.assign(URL, {
    createObjectURL: (blob: Blob) => {
      made.push(blob)
      return `blob:saved-${made.length}`
    },
    revokeObjectURL: (url: string) => revoked.push(url),
  })
  const clicked: { href: string; download: string; attached: boolean }[] = []
  vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (this: HTMLAnchorElement) {
    clicked.push({ href: this.getAttribute('href') ?? '', download: this.download, attached: document.body.contains(this) })
  })
  vi.useFakeTimers()
  try {
    const file = new File([new Uint8Array(5)], 'IMG_1.jpg', { type: 'image/jpeg' })
    saveFile(file)
    expect(made).toEqual([file])
    expect(clicked).toEqual([{ href: 'blob:saved-1', download: 'IMG_1.jpg', attached: true }])
    // Nothing is left in the page.
    expect(document.querySelector('a[download]')).toBeNull()
    expect(revoked).toEqual([])
    vi.advanceTimersByTime(downloads.REVOKE_AFTER_MS)
    expect(revoked).toEqual(['blob:saved-1'])
  } finally {
    vi.useRealTimers()
  }
})

test('share: the files handed to the share sheet; a cancel is not a failure', async () => {
  const share = vi.fn(async () => {})
  setNavigator({ share })
  const files = [new File([new Uint8Array(1)], 'a.jpg', { type: 'image/jpeg' })]
  expect(await shareFiles(files)).toBe('shared')
  expect(share).toHaveBeenCalledWith({ files })
  share.mockRejectedValueOnce(Object.assign(new Error('closed'), { name: 'AbortError' }))
  expect(await shareFiles(files)).toBe('cancelled')
  share.mockRejectedValueOnce(Object.assign(new Error('no'), { name: 'NotAllowedError' }))
  expect(await shareFiles(files)).toBe('failed')
})

test('share is called inside the call, before anything is awaited', () => {
  const share = vi.fn(() => new Promise<void>(() => {}))
  setNavigator({ share })
  void shareFiles([new File([new Uint8Array(1)], 'a.jpg', { type: 'image/jpeg' })])
  expect(share).toHaveBeenCalledTimes(1)
})

// --- the links -----------------------------------------------------------------------

test('the links: one request with the ids in order; a 429 too_many, a 404 or 422 refused, anything else failed', async () => {
  const bodies: unknown[] = []
  const answers = [
    json(200, { items: [{ media_id: 'm-1', url: 'https://r2.invalid/x?X-Amz-Signature=s', content_type: 'image/jpeg', size_bytes: 5, expires_in: 900 }] }),
    json(429, { detail: { code: 'too_many_downloads' } }),
    json(404, { detail: 'Not Found' }),
    json(422, { detail: [] }),
    json(500, {}),
  ]
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init?: RequestInit) => {
      expect(String(url)).toMatch(/\/gatherings\/g-1\/media\/downloads$/)
      expect(init?.method).toBe('POST')
      bodies.push(JSON.parse(String(init?.body)))
      return answers.shift() as Response
    }),
  )
  const first = await requestDownloadLinks('g-1', ['m-1'])
  expect(first.ok).toBe(true)
  expect(bodies[0]).toEqual({ media_ids: ['m-1'] })
  expect(await requestDownloadLinks('g-1', ['m-1'])).toEqual({ ok: false, reason: 'too_many' })
  expect(await requestDownloadLinks('g-1', ['m-1'])).toEqual({ ok: false, reason: 'refused' })
  expect(await requestDownloadLinks('g-1', ['m-1'])).toEqual({ ok: false, reason: 'refused' })
  expect(await requestDownloadLinks('g-1', ['m-1'])).toEqual({ ok: false, reason: 'failed' })
  vi.stubGlobal('fetch', vi.fn(async () => Promise.reject(new TypeError('offline'))))
  expect(await requestDownloadLinks('g-1', ['m-1'])).toEqual({ ok: false, reason: 'failed' })
})

function stubServer(over: { downloads?: (ids: string[]) => Response; bucket?: (url: string) => Response } = {}) {
  const requests: string[][] = []
  const fetched: { url: string; credentials: RequestCredentials | undefined }[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init?: RequestInit) => {
      const raw = String(url)
      if (raw.startsWith('https://r2.invalid/')) {
        fetched.push({ url: raw, credentials: init?.credentials })
        return over.bucket?.(raw) ?? new Response(new Uint8Array(7), { status: 200 })
      }
      const ids = (JSON.parse(String(init?.body)) as { media_ids: string[] }).media_ids
      requests.push(ids)
      if (over.downloads) return over.downloads(ids)
      return json(200, {
        items: ids.map((id) => ({
          media_id: id,
          url: `https://r2.invalid/media/${id}/archival?X-Amz-Signature=sig-${id}`,
          content_type: 'image/jpeg',
          size_bytes: 7,
          expires_in: 900,
        })),
      })
    }),
  )
  return { requests, fetched }
}

test('fetchPhotos: links in requests of MAX_DOWNLOAD_BATCH, each set spent as it arrives, a named JPEG file per photo in order, with no credentials', async () => {
  expect(MAX_DOWNLOAD_BATCH).toBe(100)
  expect(SHARE_BATCH).toBe(20)
  const { requests, fetched } = stubServer()
  const many = Array.from({ length: 230 }, (_, i) => photo(`m-${i + 1}`))
  const got: string[] = []
  const outcome = await fetchPhotos(many, new Set(), (file, item) => {
    got.push(`${item.id}:${file.name}:${file.type}`)
    // The second set is asked for only once the first is spent.
    if (item.id === 'm-100') expect(requests).toHaveLength(1)
  })
  expect(outcome).toBe('done')
  expect(requests.map((ids) => ids.length)).toEqual([100, 100, 30])
  expect(got).toHaveLength(230)
  expect(got[0]).toBe('m-1:m-1.jpg:image/jpeg')
  expect(fetched.every((f) => f.credentials === 'omit')).toBe(true)
  expect(fetched).toHaveLength(230)
})

test('fetchPhotos stops at the first failure, a 429 is too_many, and a stop asked for between photos stops', async () => {
  stubServer({ bucket: (url) => (url.includes('m-3/') ? new Response(null, { status: 500 }) : new Response(new Uint8Array(2), { status: 200 })) })
  const got: string[] = []
  expect(await fetchPhotos([photo('m-1'), photo('m-2'), photo('m-3'), photo('m-4')], new Set(), (_, item) => void got.push(item.id))).toBe('failed')
  expect(got).toEqual(['m-1', 'm-2'])

  stubServer({ downloads: () => json(429, { detail: { code: 'too_many_downloads' } }) })
  expect(await fetchPhotos([photo('m-1')], new Set(), () => {})).toBe('too_many')

  stubServer()
  let wanted = true
  const seen: string[] = []
  expect(
    await fetchPhotos(
      [photo('m-1'), photo('m-2'), photo('m-3')],
      new Set(),
      (_, item) => {
        seen.push(item.id)
        wanted = false
      },
      () => wanted,
    ),
  ).toBe('stopped')
  expect(seen).toEqual(['m-1'])
})

// --- the presigned URL never leaves the call ---------------------------------------------

test('no file but lib/downloads.ts asks for the links or reads a download link, and the module keeps none', () => {
  const sources = import.meta.glob(['../**/*.ts', '../**/*.tsx', '!../**/*.test.ts', '!../**/*.test.tsx', '!../test-support/**'], {
    query: '?raw',
    import: 'default',
    eager: true,
  }) as Record<string, string>
  const callers = Object.entries(sources)
    .filter(([path, text]) => path !== './downloads.ts' && /requestDownloadLinks|media\/downloads/.test(text))
    .map(([path]) => path)
  expect(callers).toEqual([])
  const code = downloadsSource.replace(/\/\/.*$/gm, '').replace(/\/\*[\s\S]*?\*\//g, '')
  // The link's URL goes to fetch and nowhere else: never logged, stored or
  // put on an element.
  expect(code).not.toMatch(/console\.|localStorage|sessionStorage|\.href\s*=\s*link|setAttribute\(\s*['"]href['"]\s*,\s*link/)
  const urlReads = [...code.matchAll(/\blink\.url\b/g)]
  expect(urlReads).toHaveLength(1)
  expect(code).toMatch(/fetch\(link\.url,/)
})

beforeEach(() => {
  Object.assign(URL, { createObjectURL: () => 'blob:x', revokeObjectURL: () => {} })
})
