// The two chats' addresses (CK-103): `/groups/:id/chat` and
// `/gatherings/:id/chat`, inside the frame. Each is components/ChatView with
// its place, keyed by it: a move from one chat to another is a new page, so
// nothing typed, opened or shown in one is there in the next.
//
// `?at=<message>` opens it at that message (CK-117: from the group's chat,
// where a gathering's messages show), and a navigation that says `reply` opens
// it with its box ready. Neither says anything about who is looking.
import { useLocation, useParams, useSearchParams } from 'react-router-dom'
import { ChatView } from '../components/ChatView'
import { placeKey, type ChatPlace } from '../lib/chat'

function ChatAt({ kind }: { kind: ChatPlace['kind'] }) {
  const { id } = useParams()
  const [search] = useSearchParams()
  const { state } = useLocation()
  const place: ChatPlace = { kind, id: id ?? '' }
  const reply = typeof state === 'object' && state !== null && (state as { reply?: unknown }).reply === true
  return <ChatView key={placeKey(place)} place={place} at={search.get('at')} reply={reply} />
}

export function GroupChat() {
  return <ChatAt kind="group" />
}

export function GatheringChat() {
  return <ChatAt kind="gathering" />
}
