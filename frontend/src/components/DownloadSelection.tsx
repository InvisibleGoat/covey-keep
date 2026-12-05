import { useEffect, useId, useRef, useState, type RefObject } from 'react'
import {
  CANCEL,
  CHOOSE_PHOTOS,
  CLEAR,
  DONE,
  SHARE_BATCH,
  TOO_MANY_DOWNLOADS,
  TRY_THE_REST,
  devicePath,
  downloadChosenLabel,
  downloadedLine,
  downloadingLine,
  fetchPhotos,
  gettingLine,
  partFailedLine,
  saveFile,
  saveLabel,
  saveNextLabel,
  savedLine,
  savedSoFarLine,
  selectAllLabel,
  shareFiles,
  type DevicePath,
} from '../lib/downloads'
import type { MediaItem } from '../lib/media'
import { useFocusRequest } from './useFocusRequest'

// The grid's select mode's controls and its downloads (CK-110; THE DESIGN
// point 6, THE WORDS). The page holds what is chosen and draws the tiles as
// toggles; this holds the group — labelled by its line, focused as it opens —
// and the run. Everything goes through lib/downloads.ts, so no link reaches
// this file: it holds `File`s at most, and only on the share path between a
// fetch and the press that hands them to the sheet.
//
// - SAVE (a computer): one photo at a time, fetched, saved and revoked,
//   "Downloading {i} of {n}…" in the status line, then the done line and Done.
// - SHARE (a phone): up to SHARE_BATCH fetched, then Save {k} photos — a press,
//   because Safari opens the sheet only straight from one; after each sheet
//   the next set is fetched and Save the next {k} offered, then the saved line
//   and Done. A sheet the person closes says nothing and offers the same
//   button again.
// - A failure or the limit keeps what was done, and Try the rest downloads
//   only the photos not yet done; the names already given stay given, so a
//   repeated name goes on counting.

type Run =
  | { phase: 'working'; done: number; total: number; current: number }
  | { phase: 'ready'; done: number; total: number; k: number }
  | { phase: 'finished'; total: number }
  | { phase: 'failed' | 'too_many'; done: number; total: number }

interface Props {
  // Every photo the grid holds (Select all's), and the chosen ones in the
  // grid's order.
  photos: MediaItem[]
  chosen: MediaItem[]
  onChooseAll: () => void
  onClear: () => void
  // Whether a run is going, so the page holds the tiles still meanwhile.
  onRunning: (running: boolean) => void
  // Cancel and Done: the page leaves the select mode and puts focus on Select.
  onLeave: () => void
}

export function DownloadSelection({ photos, chosen, onChooseAll, onClear, onRunning, onLeave }: Props) {
  const lineId = useId()
  const groupRef = useRef<HTMLDivElement>(null)
  const doneRef = useRef<HTMLButtonElement>(null)
  const restRef = useRef<HTMLButtonElement>(null)
  const saveRef = useRef<HTMLButtonElement>(null)
  const focusInGroup = useFocusRequest(groupRef)
  const [run, setRun] = useState<Run | null>(null)

  // The run's own state, read across awaits: the token a newer run or a
  // Cancel moves on, the photos not yet done, the names given, the files
  // waiting for the share sheet and the path, decided once a run.
  const token = useRef(0)
  const path = useRef<DevicePath>('save')
  const pending = useRef<MediaItem[]>([])
  const done = useRef(0)
  const total = useRef(0)
  const taken = useRef(new Set<string>())
  const ready = useRef<{ files: File[]; names: Set<string> }>({ files: [], names: new Set() })

  useEffect(() => {
    groupRef.current?.focus()
    return () => {
      token.current += 1
    }
  }, [])

  function stopWith(next: Run, focus: RefObject<HTMLButtonElement | null>) {
    setRun(next)
    onRunning(false)
    focusInGroup(focus)
  }

  async function go() {
    const mine = (token.current += 1)
    const stillWanted = () => token.current === mine
    onRunning(true)
    if (path.current === 'save') {
      setRun({ phase: 'working', done: done.current, total: total.current, current: done.current + 1 })
      const outcome = await fetchPhotos(
        pending.current,
        taken.current,
        (file, photo) => {
          saveFile(file)
          done.current += 1
          pending.current = pending.current.filter((item) => item.id !== photo.id)
          setRun({
            phase: 'working',
            done: done.current,
            total: total.current,
            current: Math.min(done.current + 1, total.current),
          })
        },
        stillWanted,
      )
      if (!stillWanted() || outcome === 'stopped') return
      if (outcome === 'done') stopWith({ phase: 'finished', total: total.current }, doneRef)
      else stopWith({ phase: outcome, done: done.current, total: total.current }, restRef)
      return
    }
    // The share path: one sheet's worth, its names kept apart until the
    // sheet takes them.
    const set = pending.current.slice(0, SHARE_BATCH)
    const names = new Set(taken.current)
    const files: File[] = []
    setRun({ phase: 'working', done: done.current, total: total.current, current: done.current + 1 })
    const outcome = await fetchPhotos(
      set,
      names,
      (file) => {
        files.push(file)
        setRun({
          phase: 'working',
          done: done.current,
          total: total.current,
          current: Math.min(done.current + files.length + 1, total.current),
        })
      },
      stillWanted,
    )
    if (!stillWanted() || outcome === 'stopped') return
    if (outcome !== 'done') {
      stopWith({ phase: outcome, done: done.current, total: total.current }, restRef)
      return
    }
    ready.current = { files, names }
    stopWith({ phase: 'ready', done: done.current, total: total.current, k: files.length }, saveRef)
  }

  function start() {
    if (chosen.length === 0) return
    path.current = devicePath()
    pending.current = [...chosen]
    done.current = 0
    total.current = chosen.length
    taken.current = new Set()
    void go()
  }

  // Straight from the press: the sheet is asked for before anything waits.
  function share() {
    const { files, names } = ready.current
    const mine = token.current
    void shareFiles(files).then((outcome) => {
      if (token.current !== mine || outcome === 'cancelled') return
      if (outcome === 'failed') {
        stopWith({ phase: 'failed', done: done.current, total: total.current }, restRef)
        return
      }
      done.current += files.length
      pending.current = pending.current.slice(files.length)
      taken.current = names
      ready.current = { files: [], names: new Set() }
      if (pending.current.length === 0) stopWith({ phase: 'finished', total: total.current }, doneRef)
      else void go()
    })
  }

  function cancel() {
    token.current += 1
    onRunning(false)
    onLeave()
  }

  const status =
    run === null
      ? ''
      : run.phase === 'working'
        ? path.current === 'save'
          ? downloadingLine(run.current, run.total)
          : gettingLine(run.current, run.total)
        : run.phase === 'ready'
          ? run.done > 0
            ? savedSoFarLine(run.done, run.total)
            : ''
          : run.phase === 'finished'
            ? path.current === 'save'
              ? downloadedLine(run.total)
              : savedLine(run.total)
            : ''

  return (
    <div ref={groupRef} className="download-select" role="group" aria-labelledby={lineId} tabIndex={-1}>
      <p id={lineId}>{CHOOSE_PHOTOS}</p>
      <p role="status">{status}</p>
      {run !== null && (run.phase === 'failed' || run.phase === 'too_many') && (
        <p role="alert">{run.phase === 'too_many' ? TOO_MANY_DOWNLOADS : partFailedLine(run.done, run.total)}</p>
      )}
      <div className="download-actions">
        {run === null && (
          <>
            <button type="button" className="btn btn-small" onClick={onChooseAll}>
              {selectAllLabel(photos.length)}
            </button>
            <button type="button" className="btn btn-small" onClick={onClear}>
              {CLEAR}
            </button>
            <button type="button" className="btn btn-small btn-primary" disabled={chosen.length === 0} onClick={start}>
              {downloadChosenLabel(chosen.length)}
            </button>
          </>
        )}
        {run !== null && run.phase === 'ready' && (
          <button ref={saveRef} type="button" className="btn btn-small btn-primary" onClick={share}>
            {run.done === 0 ? saveLabel(run.k) : saveNextLabel(run.k)}
          </button>
        )}
        {run !== null && (run.phase === 'failed' || run.phase === 'too_many') && (
          <button ref={restRef} type="button" className="btn btn-small btn-primary" onClick={() => void go()}>
            {TRY_THE_REST}
          </button>
        )}
        {run !== null && run.phase === 'finished' ? (
          <button ref={doneRef} type="button" className="btn btn-small btn-primary" onClick={onLeave}>
            {DONE}
          </button>
        ) : (
          <button type="button" className="btn btn-small" onClick={cancel}>
            {CANCEL}
          </button>
        )}
      </div>
    </div>
  )
}
