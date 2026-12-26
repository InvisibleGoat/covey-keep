// Someone's photos in a chat (CK-117): a run added to one gathering with no gap
// over an hour, one entry with the pictures themselves, up to four and how many
// more, in the group's chat and in the gathering's own. The entry is no
// message: it takes no reaction, no answer and no word.
//
// A press opens the photo viewer over the chat, for viewing only: at once on
// the pictures the entry holds, and on the whole run once the gathering's list
// has been read (GroupPhotos.tsx's way). Its acts stay on the gathering's page.
// A photo gone from the list closes it; the chat's next check takes it from the
// entry. One history entry (useViewerEntry.ts), so Back closes the viewer.
//
// NO ADDRESS OF A PICTURE is in the page: each is minted as it is drawn and
// held as a `blob:` URL (LazyThumbnail).
import { memo, useEffect, useLayoutEffect, useRef, useState } from 'react'
import { atStart, isFormerMember, YOU } from '../lib/chat'
import { formatDayWithYear, formatTime } from '../lib/datetime'
import { initials } from '../lib/groups'
import { mediaStateMessage, readPublishedPhotos, whoFor, type MediaItem } from '../lib/media'
import { addedWords, type PhotoEntry } from '../lib/timeline'
import { PlaceName } from './ChatEntry'
import { LazyThumbnail, PhotoViewer } from './PhotoViewer'
import { useViewerEntry } from './useViewerEntry'

export const ChatPhotos = memo(function ChatPhotos({
  entry,
  named,
  name,
  zone,
  rowRef,
  onOpen,
}: {
  entry: PhotoEntry
  // Its place's name stands above it: the first of several in a row.
  named: boolean
  // The gathering's name, for a picture's own.
  name: string
  zone: string
  rowRef: (element: HTMLLIElement | null) => void
  onOpen: (entry: PhotoEntry, mediaId: string, opener: HTMLElement) => void
}) {
  const { display_name: who, is_self: own } = entry.author
  const more = entry.count - entry.photos.length
  return (
    <li ref={rowRef} className={own ? 'msg me photorow' : 'msg photorow'}>
      {!own && (
        <span className="avatar" aria-hidden="true">
          {isFormerMember(who) ? '' : initials(who)}
        </span>
      )}
      <div>
        {named && entry.place !== null && <PlaceName place={entry.place} opens={entry.opens_chat} />}
        <div className="mhead">
          <span className="by">{own ? YOU : atStart(who)}</span>
          <time dateTime={entry.at}>{formatTime(entry.at, zone)}</time>
        </div>
        <p className="added">{addedWords(entry.count)}</p>
        <ul className={`shots shots-${entry.photos.length}`}>
          {entry.photos.map((photo, position) => (
            <li key={photo.id}>
              <button
                type="button"
                className="ph"
                aria-label={`Photo ${position + 1} of ${entry.count} in ${name}`}
                onClick={(event) => onOpen(entry, photo.id, event.currentTarget)}
              >
                <LazyThumbnail mediaId={photo.id} />
                {more > 0 && position === entry.photos.length - 1 && (
                  <span className="more" aria-hidden="true">
                    +{more}
                  </span>
                )}
              </button>
            </li>
          ))}
        </ul>
      </div>
    </li>
  )
})

export function ChatPhotoViewer({
  entry,
  gatheringId,
  title,
  mediaId,
  zone,
  onClose,
}: {
  entry: PhotoEntry
  gatheringId: string
  title: string
  mediaId: string
  zone: string
  onClose: () => void
}) {
  // The run as it stood when it was opened: a check behind the viewer changes
  // the entry in the chat and never the set on screen.
  const [run] = useState(entry)
  const [current, setCurrent] = useState(mediaId)
  const [set, setSet] = useState<{ photos: MediaItem[]; whole: boolean }>({ photos: run.photos, whole: false })

  const latestClose = useRef(onClose)
  useLayoutEffect(() => {
    latestClose.current = onClose
  })
  // Back: the entry the viewer pushed is left, so it closes and pops nothing.
  const { push, pop } = useViewerEntry(() => latestClose.current())
  const pushed = useRef(false)
  const latestPush = useRef(push)
  useEffect(() => {
    if (pushed.current) return
    pushed.current = true
    latestPush.current()
  }, [])

  useEffect(() => {
    let cancelled = false
    void readPublishedPhotos(gatheringId).then((outcome) => {
      if (cancelled || !outcome.ok) return
      const byId = new Map(outcome.photos.map((photo) => [photo.id, photo]))
      const photos = run.photo_ids.flatMap((id) => byId.get(id) ?? [])
      setSet({ photos, whole: true })
    })
    return () => {
      cancelled = true
    }
  }, [gatheringId, run])

  function close() {
    pop()
    onClose()
  }

  // The list took the photo on screen out of the set.
  const lost = !set.photos.some((photo) => photo.id === current)
  const latest = useRef(close)
  useLayoutEffect(() => {
    latest.current = close
  })
  useEffect(() => {
    if (lost) latest.current()
  }, [lost])
  if (lost) return null

  return (
    <PhotoViewer
      photos={set.photos}
      current={current}
      total={set.whole ? undefined : run.count}
      onMove={setCurrent}
      single={false}
      setLabel={title}
      addedLine={(photo) =>
        // No date for someone who only sees the photos, as on its page.
        run.opens_chat
          ? `Added by ${whoFor(photo)} · ${formatDayWithYear(photo.created_at, zone)}`
          : `Added by ${whoFor(photo)}`
      }
      stateLine={(photo) => mediaStateMessage(photo, { isHost: false, organises: false })}
      onClose={close}
    />
  )
}
