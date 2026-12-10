import { useEffect, useRef, useState } from 'react'
import {
  SHARE_BATCH,
  TOO_MANY_DOWNLOADS,
  devicePath,
  downloadedLine,
  downloadingLine,
  fetchPhotos,
  gettingLine,
  partFailedLine,
  saveFile,
  savedLine,
  savedSoFarLine,
  shareFiles,
  type DevicePath,
} from '../lib/downloads'
import type { MediaItem } from '../lib/media'

// THE ONE COPY OF A DOWNLOAD RUN (CK-110's, lifted out of DownloadSelection.tsx
// at CK-112 so the terms screen's Download your photos runs it too, not a copy
// of it). Everything goes through lib/downloads.ts, so no link reaches this
// file: it holds `File`s at most, and only on the share path between a fetch
// and the press that hands them to the sheet.
//
// - SAVE (a computer): one photo at a time, fetched, saved and revoked,
//   "Downloading {i} of {n}…" in the status line, then the done line.
// - SHARE (a phone): up to SHARE_BATCH fetched, then Save {k} photos — a press,
//   because Safari opens the sheet only straight from one; after each sheet
//   the next set is fetched and Save the next {k} offered, then the saved line.
//   A sheet the person closes says nothing and offers the same button again.
// - A failure or the limit keeps what was done, and Try the rest downloads
//   only the photos not yet done; the names already given stay given, so a
//   repeated name goes on counting.
//
// The caller draws the controls and decides where focus goes: `onStop` is told
// the run each time it stops for a person — finished, failed, at the limit, or
// ready for the next sheet — and `onRunning` whether a run is going.

export type Run =
  | { phase: 'working'; done: number; total: number; current: number }
  | { phase: 'ready'; done: number; total: number; k: number }
  | { phase: 'finished'; total: number }
  | { phase: 'failed' | 'too_many'; done: number; total: number }

interface Options {
  onRunning?: (running: boolean) => void
  onStop?: (run: Run) => void
}

export interface DownloadRun {
  run: Run | null
  // The status line and, after a failure or the limit, the alert's line.
  status: string
  alert: string | null
  // Start a run over these photos, in this order (nothing for none).
  start: (photos: MediaItem[]) => void
  // Try the rest: the photos not yet done.
  tryTheRest: () => void
  // Save {k} photos: hands the ready set to the share sheet, from the press.
  share: () => void
  // Stop the run: nothing more is fetched, saved or shared.
  stop: () => void
}

export function useDownloadRun({ onRunning, onStop }: Options = {}): DownloadRun {
  const [run, setRun] = useState<Run | null>(null)

  // The run's own state, read across awaits: the token a newer run or a stop
  // moves on, the photos not yet done, the names given, the files waiting for
  // the share sheet and the path, decided once a run.
  const token = useRef(0)
  const path = useRef<DevicePath>('save')
  const pending = useRef<MediaItem[]>([])
  const done = useRef(0)
  const total = useRef(0)
  const taken = useRef(new Set<string>())
  const ready = useRef<{ files: File[]; names: Set<string> }>({ files: [], names: new Set() })

  useEffect(
    () => () => {
      token.current += 1
    },
    [],
  )

  function stopWith(next: Run) {
    setRun(next)
    onRunning?.(false)
    onStop?.(next)
  }

  async function go() {
    const mine = (token.current += 1)
    const stillWanted = () => token.current === mine
    onRunning?.(true)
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
      if (outcome === 'done') stopWith({ phase: 'finished', total: total.current })
      else stopWith({ phase: outcome, done: done.current, total: total.current })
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
      stopWith({ phase: outcome, done: done.current, total: total.current })
      return
    }
    ready.current = { files, names }
    stopWith({ phase: 'ready', done: done.current, total: total.current, k: files.length })
  }

  function start(photos: MediaItem[]) {
    if (photos.length === 0) return
    path.current = devicePath()
    pending.current = [...photos]
    done.current = 0
    total.current = photos.length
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
        stopWith({ phase: 'failed', done: done.current, total: total.current })
        return
      }
      done.current += files.length
      pending.current = pending.current.slice(files.length)
      taken.current = names
      ready.current = { files: [], names: new Set() }
      if (pending.current.length === 0) stopWith({ phase: 'finished', total: total.current })
      else void go()
    })
  }

  function stop() {
    token.current += 1
    onRunning?.(false)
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

  const alert =
    run !== null && (run.phase === 'failed' || run.phase === 'too_many')
      ? run.phase === 'too_many'
        ? TOO_MANY_DOWNLOADS
        : partFailedLine(run.done, run.total)
      : null

  return { run, status, alert, start, tryTheRest: () => void go(), share, stop }
}
