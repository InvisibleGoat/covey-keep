// Version 8 (CK-114; version 7 was CK-112's): the Terms of Service at /tos and
// the Privacy Policy at /privacy, copied word for word from the drafts (Hub
// `covey-keep/legal-drafts/terms-of-service-draft.md` 0.12.0 and
// `privacy-policy-draft.md` 0.13.0, at Hub commit 0586122), and the screen that
// asks again when the version changes. Nothing in either page differs from the
// drafts but the effective date, set here.
//
// The brand rule: the pages' sources carry no spelling of the product's name;
// it comes from brand.ts. The host and the two addresses below are not the
// brand but a hostname (brand.ts: a hostname is never the brand), kept here so
// neither page's source spells one.
import type { AuthStatus, Person } from '../auth/context'
import { PRODUCT_NAME } from '../brand'

// The day version 8 took effect: the day of CK-114's push, a day after its
// commit, so the planning session moved it from December 11 (version 7 took
// effect on December 10, 2026, the day of CK-112's). Shown on both pages'
// last line, in the drafts' form.
export const TERMS_EFFECTIVE = 'December 12, 2026'

export const APP_ADDRESS = 'app.coveykeep.com'
export const SUPPORT_EMAIL = 'support@coveykeep.com'
export const PRIVACY_EMAIL = 'privacy@coveykeep.com'

// ASKING AGAIN (CK-112; THE DESIGN C.12). The server is the gate: an account
// whose newest acceptance is older than TOS_VERSION is refused 403
// `terms_not_accepted` on every route but seven, and `/auth/me` says
// `terms_current: false`. The screen shows for EXACTLY false: a body without
// the field — an old API, in the deploy window — shows none, because the
// server decides, and a person not yet loaded shows none either.
export function termsPending(status: AuthStatus, person: Person | null): boolean {
  return status === 'signedIn' && person !== null && person.terms_current === false
}

// THE WORDS (Q3, approved by Steven, 2026-12-09).
export const TERMS_HEADING = `${PRODUCT_NAME} has new terms`
export const TERMS_LEDE = `Please read the Terms of Service and the Privacy Policy. To keep using ${PRODUCT_NAME}, accept them below.`
export const ACCEPT = 'Accept and continue'
export const ACCEPTING = 'Accepting…'
export const ACCEPT_FAILED = 'Something went wrong. Nothing changed — try again.'
// The house network line (lib/formErrors.ts::networkErrors), word for word.
export const ACCEPT_UNREACHABLE = "Couldn't reach the server. Check your connection and try again."
export const NOT_READY_HEADING = 'Not ready to accept?'
export const NOT_READY_LINE = 'Until you accept them, you can download the photos you can see, or delete your account.'
export const DOWNLOAD_YOUR_PHOTOS = 'Download your photos'
export const DELETE_YOUR_ACCOUNT = 'Delete your account'
export const SIGN_OUT = 'Sign out'
export const NO_PHOTOS_AT_ALL = 'There are no photos for you to download.'

export function downloadFromLabel(title: string): string {
  return `Download photos from ${title}`
}

export function noPhotosIn(title: string): string {
  return `${title} has no photos to download.`
}

export type AcceptOutcome = 'accepted' | 'failed' | 'unreachable'
