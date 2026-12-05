// Download: any photo a person can see, at full size, one or several (CK-110;
// the launch inventory's row 3; THE WORDS, Steven's, 2026-12-04). The one
// module for downloading.
//
// - THE FULL-SIZE COPY, served only as a download: `POST /gatherings/{id}/
//   media/downloads` answers one presigned GET of each photo's archival layer
//   to whoever can see it, within each person's hour. Viewing never reads it
//   (lib/media.ts::fetchLayerObjectUrl stays on web and thumbnail).
// - A PRESIGNED URL NEVER LEAVES ITS NETWORK CALL (CK-38's rule): the links
//   are a local of `fetchPhotos`, each spent on ONE fetch as its set arrives,
//   and never put into state, the DOM, an href, a log or an error. The page
//   holds a `File` — bytes and a name — and nothing that opens anything.
//   No other file asks for the links (pinned by a source scan).
// - THE DEVICE'S PATH, decided once a download: SHARE where the pointer is
//   coarse and the share sheet takes files — phones and tablets, through the
//   sheet's Save Images — otherwise SAVE: a `blob:` URL on an <a download>
//   clicked by script, then revoked. A computer with a share sheet still
//   saves, because a download is what a computer expects. Safari opens the
//   share sheet only straight from a press, and fetching a full-size photo
//   uses that press up, so on a phone the fetch is one press and the sheet a
//   second; `shareFiles` calls the sheet before it awaits anything.
// - THE NAME: the photo's file name with its extension made .jpg (every
//   full-size copy is a JPEG), or Photo.jpg; never the caption.
import { authFetch } from './api'

// The most photos one request may name — the backend's own bound.
export const MAX_DOWNLOAD_BATCH = 100
// The most files handed to one share sheet. Steven measures the real number
// on their iPhone at check (sj); a fix-up moves this if it is wrong.
export const SHARE_BATCH = 20
// How long a saved photo's `blob:` URL is kept after its click, so a browser
// that starts the download a moment later still finds it.
export const REVOKE_AFTER_MS = 1000

// --- THE WORDS -----------------------------------------------------------------------

export const DOWNLOAD = 'Download'
export const GETTING_FULL_SIZE = 'Getting the full-size photo…'
export const SAVE_PHOTO = 'Save photo'
export const DOWNLOAD_FAILED = "The photo couldn't be downloaded just now."
export const TOO_MANY_DOWNLOADS =
  "You've downloaded a lot of photos in the last hour. Try again in a little while."
export const TRY_AGAIN = 'Try again'

export const SELECT = 'Select'
export const CHOOSE_PHOTOS = 'Choose the photos to download.'
export const CLEAR = 'Clear'
export const CANCEL = 'Cancel'
export const DONE = 'Done'
export const TRY_THE_REST = 'Try the rest'

export function selectPhotoLabel(name: string): string {
  return `Select ${name}`
}

export function selectAllLabel(n: number): string {
  return `Select all ${n}`
}

export function downloadChosenLabel(n: number): string {
  if (n === 0) return 'Download photos'
  return n === 1 ? 'Download 1 photo' : `Download ${n} photos`
}

export function downloadingLine(i: number, n: number): string {
  return `Downloading ${i} of ${n}…`
}

export function downloadedLine(n: number): string {
  return n === 1 ? '1 photo downloaded.' : `${n} photos downloaded.`
}

export function gettingLine(i: number, n: number): string {
  return `Getting ${i} of ${n}…`
}

export function saveLabel(k: number): string {
  return k === 1 ? 'Save 1 photo' : `Save ${k} photos`
}

export function savedSoFarLine(done: number, n: number): string {
  return `${done} of ${n} saved.`
}

export function saveNextLabel(k: number): string {
  return `Save the next ${k}`
}

export function savedLine(n: number): string {
  return n === 1 ? '1 photo saved.' : `${n} photos saved.`
}

export function partFailedLine(done: number, n: number): string {
  return `Some photos couldn't be downloaded just now. ${done} of ${n} were downloaded.`
}

// --- the photos and their names --------------------------------------------------------

export interface DownloadablePhoto {
  id: string
  gathering_id: string
  filename: string | null
}

// Characters a file system refuses, and control characters.
// eslint-disable-next-line no-control-regex
const REFUSED = /[/\\:*?"<>|\u0000-\u001f\u007f]/g

// The name a downloaded photo takes: its file name with the extension
// replaced by .jpg, or Photo.jpg where it has none; refused characters a dash;
// a name already used in `taken` (this batch, case aside) numbered " (2)",
// " (3)"… The chosen name is added to `taken`. Never the caption.
export function downloadName(photo: { filename: string | null }, taken: Set<string>): string {
  const given = (photo.filename ?? '').trim()
  const dot = given.lastIndexOf('.')
  const stem = (dot > 0 ? given.slice(0, dot) : dot === 0 ? '' : given).replace(REFUSED, '-').trim()
  const base = stem === '' ? 'Photo' : stem
  let name = `${base}.jpg`
  for (let n = 2; taken.has(name.toLowerCase()); n += 1) name = `${base} (${n}).jpg`
  taken.add(name.toLowerCase())
  return name
}

// --- the device -----------------------------------------------------------------------

export type DevicePath = 'share' | 'save'

const COARSE = '(pointer: coarse)'

// Share on a phone or a tablet whose share sheet takes files; save otherwise.
export function devicePath(): DevicePath {
  const coarse = typeof window.matchMedia === 'function' && window.matchMedia(COARSE).matches
  if (!coarse) return 'save'
  const nav = navigator as Navigator & { canShare?: (data: ShareData) => boolean }
  if (typeof nav.canShare !== 'function' || typeof nav.share !== 'function') return 'save'
  try {
    const probe = new File([new Uint8Array(1)], 'Photo.jpg', { type: 'image/jpeg' })
    return nav.canShare({ files: [probe] }) ? 'share' : 'save'
  } catch {
    return 'save'
  }
}

// A computer's download: a `blob:` URL on an <a download>, clicked by script,
// then revoked. The anchor is in the page for the click alone.
export function saveFile(file: File): void {
  const href = URL.createObjectURL(file)
  const anchor = document.createElement('a')
  anchor.href = href
  anchor.download = file.name
  anchor.hidden = true
  document.body.append(anchor)
  anchor.click()
  anchor.remove()
  window.setTimeout(() => URL.revokeObjectURL(href), REVOKE_AFTER_MS)
}

export type ShareFilesOutcome = 'shared' | 'cancelled' | 'failed'

function isAbort(error: unknown): boolean {
  return error !== null && typeof error === 'object' && (error as { name?: unknown }).name === 'AbortError'
}

// A phone's download: the share sheet with the files ready. Called straight
// from a press, and the sheet asked for before anything is awaited. A sheet
// the person closes (AbortError) is not a failure.
export async function shareFiles(files: File[]): Promise<ShareFilesOutcome> {
  try {
    await navigator.share({ files })
    return 'shared'
  } catch (error) {
    return isAbort(error) ? 'cancelled' : 'failed'
  }
}

// --- the links and the bytes ----------------------------------------------------------------

interface DownloadLink {
  media_id: string
  url: string
  content_type: string
  size_bytes: number
  expires_in: number
}

export type LinksOutcome =
  | { ok: true; links: DownloadLink[] }
  | { ok: false; reason: 'too_many' | 'refused' | 'failed' }

// One request for up to MAX_DOWNLOAD_BATCH links. `refused` is a 404 (the
// gathering) or a 422 (an id); `too_many` the person's hour. The answer is
// the caller's local, spent at once.
export async function requestDownloadLinks(gatheringId: string, ids: string[]): Promise<LinksOutcome> {
  try {
    const response = await authFetch(`/gatherings/${gatheringId}/media/downloads`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ media_ids: ids }),
    })
    if (response.status === 429) return { ok: false, reason: 'too_many' }
    if (response.status === 404 || response.status === 422) return { ok: false, reason: 'refused' }
    if (!response.ok) return { ok: false, reason: 'failed' }
    const body = (await response.json()) as { items: DownloadLink[] }
    return { ok: true, links: body.items }
  } catch {
    return { ok: false, reason: 'failed' }
  }
}

// The full-size bytes behind one link, with no credentials; null on failure.
export async function fetchFullSize(link: DownloadLink): Promise<Blob | null> {
  try {
    const object = await fetch(link.url, { method: 'GET', credentials: 'omit' })
    if (!object.ok) return null
    return await object.blob()
  } catch {
    return null
  }
}

export type FetchOutcome = 'done' | 'too_many' | 'failed' | 'stopped'

// Each photo's full-size copy as a named JPEG `File`, in order, handed to
// `take` as it arrives; the links minted in sets of MAX_DOWNLOAD_BATCH, a
// gathering at a time, each set spent before the next is asked for. Stops at
// the first failure, and between photos when `stillWanted` says so. The
// links never leave this function.
export async function fetchPhotos(
  photos: DownloadablePhoto[],
  taken: Set<string>,
  take: (file: File, photo: DownloadablePhoto) => void | Promise<void>,
  stillWanted: () => boolean = () => true,
): Promise<FetchOutcome> {
  let index = 0
  while (index < photos.length) {
    const gatheringId = photos[index].gathering_id
    const set: DownloadablePhoto[] = []
    while (index < photos.length && set.length < MAX_DOWNLOAD_BATCH && photos[index].gathering_id === gatheringId) {
      set.push(photos[index])
      index += 1
    }
    if (!stillWanted()) return 'stopped'
    const minted = await requestDownloadLinks(
      gatheringId,
      set.map((photo) => photo.id),
    )
    if (!minted.ok) return minted.reason === 'too_many' ? 'too_many' : 'failed'
    const byId = new Map(minted.links.map((link) => [link.media_id, link]))
    for (const photo of set) {
      if (!stillWanted()) return 'stopped'
      const link = byId.get(photo.id)
      if (link === undefined) return 'failed'
      const blob = await fetchFullSize(link)
      if (blob === null) return 'failed'
      // The bytes, not the Blob, make the File: every browser takes either,
      // and a test's document takes only the bytes.
      const bytes = await blob.arrayBuffer()
      const file = new File([bytes], downloadName(photo, taken), { type: link.content_type || 'image/jpeg' })
      await take(file, photo)
    }
  }
  return 'done'
}
