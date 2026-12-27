// A chat's mute (CK-119; the state and the press are useChatMute.ts's): the bell
// in the chat's header, and the strip beneath the header that says the alerts
// are muted, and that nobody else can see it.
import { MUTE, MUTED_LINE, UNMUTE } from '../lib/alerts'
import { Icon } from './Icons'
import type { ChatMute } from './useChatMute'

export function MuteButton({ mute }: { mute: ChatMute }) {
  if (!mute.offered) return null
  const says = mute.muted ? UNMUTE : MUTE
  return (
    <button
      ref={mute.button}
      type="button"
      className="iconbtn"
      aria-label={says}
      title={says}
      disabled={mute.acting}
      onClick={mute.press}
    >
      <Icon name={mute.muted ? 'bellOff' : 'bell'} />
    </button>
  )
}

export function MuteLine({ mute }: { mute: ChatMute }) {
  if (!mute.offered) return null
  return (
    <>
      <div role="status">{mute.muted && <p className="chat-muted">{MUTED_LINE}</p>}</div>
      {mute.problem !== null && (
        <p className="chat-muted form-error" role="alert">
          <span aria-hidden="true">⚠ </span>
          {mute.problem}
        </p>
      )}
    </>
  )
}
