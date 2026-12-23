// WHERE A SIGN-IN LANDS (CK-79's order; one function since CK-115), whichever
// way a person signed in — the emailed link, the emailed code or a passkey:
//   1. the sign-in return — a page `RequireAuth` turned them away from, or a
//      landing screen that sent them to sign in — when one is parked, valid
//      and fresh (lib/returnPath.ts; taking it clears it);
//   2. else a gathering invitation's acceptance screen when its token is
//      parked (CK-25);
//   3. else Groups — Home is retired (CK-82).
//
// It TAKES the parked path, so it is called once, in the handler that ends the
// sign-in and BEFORE `signIn` — never during a render, which StrictMode runs
// twice and an abandoned render would spend for nothing.
import { readInvitationToken } from './invitations'
import { takeReturnPath } from './returnPath'

export function takeSignInLanding(): string {
  return takeReturnPath() ?? (readInvitationToken() ? '/invitations/accept' : '/groups')
}
