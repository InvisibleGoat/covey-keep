import { useEffect, useRef, useState } from 'react'
import { useAuth } from '../auth/useAuth'
import { authFetch, TOS_VERSION } from '../lib/api'
import {
  CARD_EXPLAINER,
  LINK_NOT_SENT,
  TOO_MANY_LINKS,
  askForDeletionLink,
  linkSent,
  whereTheLinkGoes,
} from '../lib/accountDeletion'
import { TRY_THE_REST, saveLabel, saveNextLabel } from '../lib/downloads'
import { listGatherings } from '../lib/frame'
import type { GatheringListItem } from '../lib/gatherings'
import { readPublishedPhotos } from '../lib/media'
import {
  ACCEPT,
  ACCEPT_FAILED,
  ACCEPT_UNREACHABLE,
  ACCEPTING,
  DELETE_YOUR_ACCOUNT,
  DOWNLOAD_YOUR_PHOTOS,
  NO_PHOTOS_AT_ALL,
  NOT_READY_HEADING,
  NOT_READY_LINE,
  SIGN_OUT,
  TERMS_HEADING,
  TERMS_LEDE,
  downloadFromLabel,
  noPhotosIn,
} from '../lib/terms'
import { BrandMark } from './AuthArt'
import { TermsLabel } from './TermsLabel'
import { useDownloadRun, type Run } from './useDownloadRun'
import { useFocusRequest } from './useFocusRequest'

// THE TERMS SCREEN (CK-112; THE DESIGN C, THE WORDS approved by Steven
// 2026-12-09): drawn in place of a signed-in page — by RequireAuth, and by the
// three landings outside it — while `/auth/me` says `terms_current: false`
// (lib/terms.ts::termsPending). The server refuses every route behind a session
// but seven until the person accepts; this screen uses four of them: accepting,
// the gatherings list and a gathering's photos with their download links, and
// asking for the deletion link — so a person who will not accept can still
// leave with their photos or their account, as the terms' section 4 says. Sign
// out is the fifth.
//
// No frame and no other read: the address stays as it was, and on acceptance
// the person held is marked current, so the page the address names renders.
// Focus follows the Focus after an answer convention: the <h1> as the screen
// appears; a failed Accept back on its button, its line an alert.

type GatheringsRead = { state: 'idle' | 'loading' | 'failed' } | { state: 'loaded'; gatherings: GatheringListItem[] }

export function TermsScreen() {
  const { person, signOut, updatePerson } = useAuth()
  const headingRef = useRef<HTMLHeadingElement>(null)
  const acceptCard = useRef<HTMLDivElement>(null)
  const acceptButton = useRef<HTMLButtonElement>(null)
  const focusInAccept = useFocusRequest(acceptCard)

  const [ticked, setTicked] = useState(false)
  const [accepting, setAccepting] = useState(false)
  const [acceptError, setAcceptError] = useState<string | null>(null)

  useEffect(() => {
    headingRef.current?.focus()
  }, [])

  async function accept() {
    if (!ticked || accepting) return
    setAccepting(true)
    setAcceptError(null)
    let line = ACCEPT_FAILED
    try {
      const response = await authFetch('/me/terms-acceptance', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ version: TOS_VERSION }),
      })
      if (response.ok) {
        // The page the address names renders in this screen's place.
        updatePerson((held) => (held === null ? held : { ...held, terms_current: true }))
        return
      }
    } catch {
      line = ACCEPT_UNREACHABLE
    }
    setAccepting(false)
    setAcceptError(line)
    focusInAccept(acceptButton)
  }

  return (
    <main className="auth-screen terms-screen">
      <BrandMark />
      <h1 ref={headingRef} tabIndex={-1}>
        {TERMS_HEADING}
      </h1>
      <p className="terms-lede">{TERMS_LEDE}</p>

      <div ref={acceptCard} className="auth-card">
        <label className="tos-row">
          <input type="checkbox" checked={ticked} onChange={(event) => setTicked(event.target.checked)} />
          <TermsLabel />
        </label>
        <button
          ref={acceptButton}
          type="button"
          className="btn-primary"
          disabled={!ticked || accepting}
          onClick={() => void accept()}
        >
          {accepting ? ACCEPTING : ACCEPT}
        </button>
        {acceptError !== null && (
          <p className="form-error" role="alert">
            {acceptError}
          </p>
        )}
      </div>

      <section className="auth-card" aria-labelledby="terms-not-ready">
        <h2 id="terms-not-ready">{NOT_READY_HEADING}</h2>
        <p>{NOT_READY_LINE}</p>
        <DownloadYourPhotos />
        <DeleteYourAccount email={person?.email ?? ''} />
        <button type="button" onClick={() => void signOut()}>
          {SIGN_OUT}
        </button>
      </section>
    </main>
  )
}

// Download your photos: the gatherings list read once on the press, a button
// for each gathering — full and photos-only alike — and a press runs the grid's
// download run (useDownloadRun, the one copy) over that gathering's published,
// ready photos (readPublishedPhotos: isPublishedPhoto, the grid's set).
function DownloadYourPhotos() {
  const section = useRef<HTMLDivElement>(null)
  const listRef = useRef<HTMLUListElement>(null)
  const saveRef = useRef<HTMLButtonElement>(null)
  const restRef = useRef<HTMLButtonElement>(null)
  const pressed = useRef<HTMLButtonElement | null>(null)
  const focusInSection = useFocusRequest(section)
  const [open, setOpen] = useState(false)
  const [read, setRead] = useState<GatheringsRead>({ state: 'idle' })
  const [line, setLine] = useState<{ text: string; alert: boolean } | null>(null)
  const downloads = useDownloadRun({
    onStop: (next: Run) => {
      if (next.phase === 'ready') focusInSection(saveRef)
      else if (next.phase === 'failed' || next.phase === 'too_many') focusInSection(restRef)
    },
  })

  async function show() {
    setOpen(true)
    if (read.state === 'loading' || read.state === 'loaded') return
    setRead({ state: 'loading' })
    const answer = await listGatherings()
    setRead(answer.ok ? { state: 'loaded', gatherings: answer.gatherings } : { state: 'failed' })
    if (answer.ok) focusInSection(() => listRef.current?.querySelector('button') ?? null)
  }

  async function downloadFrom(gathering: GatheringListItem, button: HTMLButtonElement) {
    pressed.current = button
    downloads.stop()
    setLine(null)
    const answer = await readPublishedPhotos(gathering.id)
    if (!answer.ok) {
      setLine({ text: ACCEPT_FAILED, alert: true })
      focusInSection(() => pressed.current)
      return
    }
    if (answer.photos.length === 0) {
      setLine({ text: noPhotosIn(gathering.title), alert: false })
      return
    }
    downloads.start(answer.photos)
  }

  const { run } = downloads
  return (
    <div ref={section} className="terms-downloads">
      <button type="button" aria-expanded={open} onClick={() => void show()}>
        {DOWNLOAD_YOUR_PHOTOS}
      </button>
      {open && read.state === 'failed' && (
        <p className="form-error" role="alert">
          {ACCEPT_FAILED}
        </p>
      )}
      {open && read.state === 'loaded' && read.gatherings.length === 0 && <p role="status">{NO_PHOTOS_AT_ALL}</p>}
      {open && read.state === 'loaded' && read.gatherings.length > 0 && (
        <ul ref={listRef} className="terms-gatherings">
          {read.gatherings.map((gathering) => (
            <li key={gathering.id}>
              <button
                type="button"
                className="btn btn-small"
                onClick={(event) => void downloadFrom(gathering, event.currentTarget)}
              >
                {downloadFromLabel(gathering.title)}
              </button>
            </li>
          ))}
        </ul>
      )}
      {line !== null && (line.alert ? <p role="alert">{line.text}</p> : <p role="status">{line.text}</p>)}
      {line === null && <p role="status">{downloads.status}</p>}
      {downloads.alert !== null && <p role="alert">{downloads.alert}</p>}
      {run !== null && run.phase === 'ready' && (
        <button ref={saveRef} type="button" className="btn btn-small btn-primary" onClick={downloads.share}>
          {run.done === 0 ? saveLabel(run.k) : saveNextLabel(run.k)}
        </button>
      )}
      {run !== null && (run.phase === 'failed' || run.phase === 'too_many') && (
        <button ref={restRef} type="button" className="btn btn-small btn-primary" onClick={downloads.tryTheRest}>
          {TRY_THE_REST}
        </button>
      )}
    </div>
  )
}

// Delete your account: Settings' delete card's own words and its ask, without
// the download-first line and its link, which point where this screen can't
// go — its own Download your photos sits above.
function DeleteYourAccount({ email }: { email: string }) {
  const section = useRef<HTMLDivElement>(null)
  const deleteButton = useRef<HTMLButtonElement>(null)
  const sendNewButton = useRef<HTMLButtonElement>(null)
  const focusInSection = useFocusRequest(section)
  const [open, setOpen] = useState(false)
  const [asking, setAsking] = useState(false)
  const [sentOnce, setSentOnce] = useState(false)
  const [error, setError] = useState<string | null>(null)

  function show() {
    setOpen(true)
    focusInSection(deleteButton)
  }

  async function ask() {
    const pressedButton = sentOnce ? sendNewButton : deleteButton
    setAsking(true)
    setError(null)
    const outcome = await askForDeletionLink()
    setAsking(false)
    if (outcome === 'sent') {
      setSentOnce(true)
      focusInSection(sendNewButton)
      return
    }
    setError(outcome === 'too_many' ? TOO_MANY_LINKS : LINK_NOT_SENT)
    focusInSection(pressedButton)
  }

  return (
    <div ref={section} className="terms-delete">
      <button type="button" aria-expanded={open} onClick={show}>
        {DELETE_YOUR_ACCOUNT}
      </button>
      {open && (
        <div className="danger-zone">
          <p className="danger-explainer">{CARD_EXPLAINER}</p>
          <p>{whereTheLinkGoes(email)}</p>
          {sentOnce ? (
            <>
              <p role="status">{linkSent(email)}</p>
              <button ref={sendNewButton} type="button" disabled={asking} onClick={() => void ask()}>
                Send a new link
              </button>
            </>
          ) : (
            <button
              ref={deleteButton}
              type="button"
              className="danger-button"
              disabled={asking}
              onClick={() => void ask()}
            >
              Email me the link
            </button>
          )}
          {error !== null && (
            <p className="form-error" role="alert">
              {error}
            </p>
          )}
        </div>
      )}
    </div>
  )
}
