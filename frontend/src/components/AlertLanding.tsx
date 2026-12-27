// Where a pressed alert lands in a window that is already open (CK-119): the
// service worker (public/alerts-sw.js) says which address, this goes there and
// says so. A window with no one signed in parks it for after the sign-in, as a
// landing does with its own address (lib/returnPath.ts), because the press was
// for that page. Anything but an address inside the app is ignored.
import { useEffect } from 'react'
import { useNavigate } from 'react-router-dom'
import { OPEN_AN_ALERT, OPENED } from '../lib/alertDevice'
import { isValidReturnPath, parkReturnPath } from '../lib/returnPath'
import { getToken } from '../lib/session'

function addressIn(data: unknown): string | null {
  if (typeof data !== 'object' || data === null) return null
  const { type, to } = data as { type?: unknown; to?: unknown }
  if (type !== OPEN_AN_ALERT || typeof to !== 'string') return null
  const [path, ...after] = to.split('#')
  return isValidReturnPath(path) && after.every((hash) => /^[a-z]+$/.test(hash)) ? to : null
}

export function AlertLanding() {
  const navigate = useNavigate()
  useEffect(() => {
    const worker = navigator.serviceWorker as ServiceWorkerContainer | undefined
    if (worker === undefined) return
    function onMessage(event: MessageEvent) {
      const to = addressIn(event.data)
      if (to === null) return
      event.ports[0]?.postMessage(OPENED)
      if (getToken() === null) parkReturnPath(to)
      void navigate(to)
    }
    worker.addEventListener('message', onMessage)
    return () => worker.removeEventListener('message', onMessage)
  }, [navigate])
  return null
}
