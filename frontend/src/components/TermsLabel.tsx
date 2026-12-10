import { Link } from 'react-router-dom'

// The words of the box a person ticks to accept version 7 (CK-112; Steven's
// approval of 2026-12-03): one copy, on the sign-in form and on the terms
// screen, each name a link to its page. On one line, so its text is exactly
// the approved sentence.
export function TermsLabel() {
  return (
    <span>
      I'm 18 or older, I agree to the <Link to="/tos">Terms of Service</Link>, and I've read the <Link to="/privacy">Privacy Policy</Link>.
    </span>
  )
}
