import { useEffect, useId, useRef, type RefObject } from 'react'
import {
  CANCEL,
  CHOOSE_PHOTOS,
  CLEAR,
  DONE,
  TRY_THE_REST,
  downloadChosenLabel,
  saveLabel,
  saveNextLabel,
  selectAllLabel,
} from '../lib/downloads'
import type { MediaItem } from '../lib/media'
import { useDownloadRun, type Run } from './useDownloadRun'
import { useFocusRequest } from './useFocusRequest'

// The grid's select mode's controls and its downloads (CK-110; THE DESIGN
// point 6, THE WORDS). The page holds what is chosen and draws the tiles as
// toggles; this holds the group — labelled by its line, focused as it opens —
// and the run. Everything goes through lib/downloads.ts, so no link reaches
// this file: it holds `File`s at most, and only on the share path between a
// fetch and the press that hands them to the sheet.
//
// The run itself — save one by one, or share in sets, and Try the rest — is
// components/useDownloadRun.ts, the one copy, which the terms screen's
// Download your photos runs too (CK-112); this draws its controls and puts
// focus on the one that carries the person on.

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
  const downloads = useDownloadRun({
    onRunning,
    onStop: (next: Run) => {
      const target: RefObject<HTMLButtonElement | null> =
        next.phase === 'finished' ? doneRef : next.phase === 'ready' ? saveRef : restRef
      focusInGroup(target)
    },
  })
  const { run } = downloads

  useEffect(() => {
    groupRef.current?.focus()
  }, [])

  function cancel() {
    downloads.stop()
    onLeave()
  }

  return (
    <div ref={groupRef} className="download-select" role="group" aria-labelledby={lineId} tabIndex={-1}>
      <p id={lineId}>{CHOOSE_PHOTOS}</p>
      <p role="status">{downloads.status}</p>
      {downloads.alert !== null && <p role="alert">{downloads.alert}</p>}
      <div className="download-actions">
        {run === null && (
          <>
            <button type="button" className="btn btn-small" onClick={onChooseAll}>
              {selectAllLabel(photos.length)}
            </button>
            <button type="button" className="btn btn-small" onClick={onClear}>
              {CLEAR}
            </button>
            <button type="button" className="btn btn-small btn-primary" disabled={chosen.length === 0} onClick={() => downloads.start(chosen)}>
              {downloadChosenLabel(chosen.length)}
            </button>
          </>
        )}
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
