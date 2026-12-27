// A chat's alerts, muted by its reader for themselves alone (CK-119). Offered
// where the caller's alerts have been read, whether or not this device has them
// on: a mute follows the person to every device. The button says what a press
// would do, never moves before the server has answered, and keeps focus.
import { useEffect, useRef, useState, type RefObject } from 'react'
import { changeLine, isMuted, mute, useAlerts } from '../lib/alerts'
import type { ChatPlace } from '../lib/chat'
import { useFocusRequest } from './useFocusRequest'

export interface ChatMute {
  offered: boolean
  muted: boolean
  acting: boolean
  // The line of a change that didn't land, until the next press.
  problem: string | null
  press: () => void
  button: RefObject<HTMLButtonElement | null>
}

export function useChatMute(place: ChatPlace): ChatMute {
  const held = useAlerts()
  const button = useRef<HTMLButtonElement>(null)
  const requestFocus = useFocusRequest(button)
  const [acting, setActing] = useState(false)
  const [problem, setProblem] = useState<string | null>(null)
  const alive = useRef(true)
  useEffect(() => {
    alive.current = true
    return () => {
      alive.current = false
    }
  }, [])

  const offered = held.status === 'loaded'
  const muted = offered && isMuted(held.alerts, place)

  async function press() {
    if (acting) return
    setActing(true)
    setProblem(null)
    const outcome = await mute(place, !muted)
    if (!alive.current) return
    setActing(false)
    if (outcome !== 'ok') setProblem(changeLine(outcome))
    requestFocus(button)
  }

  return { offered, muted, acting, problem, press: () => void press(), button }
}
