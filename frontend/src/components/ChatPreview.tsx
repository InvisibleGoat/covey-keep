// The Chat card on a group's page and on a gathering's in the full view
// (CK-103; slim since CK-106, THE DESIGN §3 of its kickoff, Steven's answers of
// 2026-11-28): one row — the bubble, with the dot on its corner while the chat
// has something new; Chat; one line saying what is new; Open chat — and, on a
// gathering, the line about who can see it beneath.
//
// ONE READ, NEVER A CHECK. The open read once (`?open=true`, which moves no
// place): its `unread` is the caller's own count, and its page names the newest
// live message while nothing newer is past it (`lib/chat.ts::cardNews`). The
// chat itself is where anything is followed, sent, deleted or removed.
//
// THE DOT AND THE LINE AGREE. Once the read has landed the dot is lit exactly
// while the line says something is new; the store's word (lib/chatsNew.ts)
// counts as new where the read counts nothing. When the store turns this chat
// from not new to new after the read has landed, the card reads once more — and
// only then — keeping its line until the answer lands.
//
// The answer is the place's own: one for another place counts as loading, so
// moving between two groups' pages draws nothing of the last. A 404 — or the
// 422 an id that names nothing draws — is no card at all.
import { useEffect, useId, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  cardNews,
  CHAT,
  OPEN_CHAT,
  placeKey,
  PREVIEW_FAILED,
  readOpen,
  TRY_AGAIN,
  type ChatAnswer,
  type ChatPage,
  type ChatPlace,
} from '../lib/chat'
import { isNew, useChatsNew } from '../lib/chatsNew'
import { Icon } from './Icons'
import { NewMark } from './NewDot'
import { useFocusRequest } from './useFocusRequest'

type Read = { place: string; answer: ChatAnswer<ChatPage>; at: number }

export function ChatPreview({
  place,
  zone,
  line = null,
}: {
  place: ChatPlace
  zone: string
  // The line about who can see a group's gathering, for its members.
  line?: string | null
}) {
  const headingId = useId()
  const newsId = useId()
  const { kind, id } = place
  const key = placeKey(place)
  const storeNew = isNew(useChatsNew(), place)
  const [read, setRead] = useState<Read | null>(null)
  const [attempt, setAttempt] = useState(0)
  const current = read?.place === key ? read : null
  const status = current?.answer.status ?? 'loading'

  useEffect(() => {
    let cancelled = false
    async function load() {
      const answer = await readOpen({ kind, id })
      if (!cancelled) setRead({ place: placeKey({ kind, id }), answer, at: Date.now() })
    }
    void load()
    return () => {
      cancelled = true
    }
  }, [kind, id, attempt])

  // The store's turn to new, once a read for this place has landed: one more read.
  const landed = current !== null
  const turned = useRef({ key, storeNew })
  useEffect(() => {
    const was = turned.current
    turned.current = { key, storeNew }
    if (was.key === key && !was.storeNew && storeNew && landed) setAttempt((count) => count + 1)
  }, [key, storeNew, landed])

  // Try again (CK-96's rule): landing on the heading, failing again on the new
  // Try again. The marker is set by the press alone.
  const section = useRef<HTMLElement>(null)
  const heading = useRef<HTMLHeadingElement>(null)
  const tryAgain = useRef<HTMLButtonElement>(null)
  const retryOwed = useRef(false)
  const moveFocus = useFocusRequest(section)
  useEffect(() => {
    if (status === 'loading' || !retryOwed.current) return
    retryOwed.current = false
    moveFocus(status === 'failed' ? tryAgain : heading)
  }, [status, moveFocus])

  if (status === 'notFound') return null

  const to = kind === 'group' ? `/groups/${id}/chat` : `/gatherings/${id}/chat`
  const news = current?.answer.status === 'ok' ? cardNews(current.answer.value, storeNew, zone, current.at) : null
  // Before an answer, or after a failed one, there is no line to disagree with.
  const fresh = news === null ? storeNew : news.fresh
  const described = status === 'loading' || news !== null

  return (
    <section ref={section} className="auth-card chatprev" aria-labelledby={headingId}>
      <div className="chathead">
        <span className="chatico">
          <Icon name="chat" />
          {fresh && <NewMark />}
        </span>
        <div className="chatnews">
          <h2 ref={heading} id={headingId} tabIndex={-1}>
            {CHAT}
          </h2>
          {status === 'loading' && <p id={newsId}>Loading…</p>}
          {news !== null && (
            <p id={newsId}>
              {news.fresh ? <strong>{news.lead}</strong> : news.lead}
              {news.newest}
            </p>
          )}
        </div>
        <Link className="btn btn-small" to={to} aria-describedby={described ? newsId : undefined}>
          {OPEN_CHAT}
        </Link>
      </div>
      {line !== null && <p className="gline">{line}</p>}
      {status === 'failed' && (
        <div className="list-state">
          <p className="form-error" role="alert">
            <span aria-hidden="true">⚠ </span>
            {PREVIEW_FAILED}
          </p>
          <button
            ref={tryAgain}
            type="button"
            onClick={() => {
              retryOwed.current = true
              setRead(null)
              setAttempt((count) => count + 1)
            }}
          >
            {TRY_AGAIN}
          </button>
        </div>
      )}
    </section>
  )
}
