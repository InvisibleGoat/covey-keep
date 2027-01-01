import { Link } from 'react-router-dom'

// The words of the box a person ticks to accept the current version (12 since
// CK-119.2; the words Steven approved on 2026-12-03 for CK-112's 7): one copy, on the sign-in form and on the terms
// screen, each name a link to its page. On one line, so its text is exactly
// the approved sentence.
export function TermsLabel() {
  return (
    <span>
      I'm 18 or older, I agree to the <Link to="/tos">Terms of Service</Link>, and I've read the <Link to="/privacy">Privacy Policy</Link>.
    </span>
  )
}
