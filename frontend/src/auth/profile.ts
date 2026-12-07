import type { Person } from './context'

// What PATCH /me/profile answers (backend/app/api/profile.py::_profile_body):
// the profile's own fields — and updated_at, which no reader takes — and none
// of what /auth/me carries beside them, plans_offered and account_id among it.
export type ProfileAnswer = Pick<Person, 'id' | 'display_name' | 'email' | 'timezone'>

// A profile's answer laid over the person held now (CK-111's fix-up): its
// fields replace theirs and everything else /auth/me carried is kept, so a
// save never drops plans_offered or account_id. Nothing held any more — a
// sign-out while the request waited — or another person held writes nothing.
// The one copy: the provider's first-sign-in capture and Settings' save both
// go through it, each as a functional update, so it reads the person held at
// the moment the answer lands and never one captured when the request left.
export function mergeProfile(held: Person | null, answer: ProfileAnswer): Person | null {
  if (held === null || held.id !== answer.id) return held
  return { ...held, ...answer }
}
