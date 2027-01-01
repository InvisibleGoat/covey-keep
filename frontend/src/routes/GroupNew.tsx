// /groups/new — start a group (CK-78, Groups 3a; `POST /groups`). The name,
// and since CK-119.2 an optional description. NO TYPE CONTROL: the API
// accepts HOUSEHOLD alone (the
// rung-2 gate) and refuses every other type, and offering a control the
// API rejects is worse than none (the CK-18 lesson) — so `group_type` is
// never sent. The button waits for a non-blank character (presence only,
// the "can plausibly succeed" idiom); every other rule — blank after
// trimming, over-long — is the server's, and its 422 lands on the field
// through the one mapper. A 201 lands on the new group's page. Headed *New
// group* since CK-86 — the words of the button that opens it, on the Groups
// page (Steven, 2026-11-01); it read *Start a group* until then. The submit
// button keeps *Start group*, and the Groups page's empty state keeps *Start
// a group*.
import { useEffect, useRef, useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { FieldError, FormLevelErrors } from '../components/FieldError'
import { firstFieldWithError, useFocusRequest } from '../components/useFocusRequest'
import { describedBy, errorId, noErrors, type FormErrors } from '../lib/formErrors'
import { createGroup, DESCRIPTION_HINT, MAX_DESCRIPTION } from '../lib/groups'

export function GroupNew() {
  const navigate = useNavigate()
  const [name, setName] = useState('')
  const [description, setDescription] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [errors, setErrors] = useState<FormErrors>(noErrors())

  // Focus after an answer (CK-94): a refusal on the name goes to the field,
  // anything else back to Start group, which the press disabled.
  const form = useRef<HTMLFormElement>(null)
  const submit = useRef<HTMLButtonElement>(null)
  const requestFocus = useFocusRequest(form)

  // Cancel-on-unmount for the submit handler (the CK-18 convention).
  const alive = useRef(true)
  useEffect(() => {
    alive.current = true
    return () => {
      alive.current = false
    }
  }, [])

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    setSubmitting(true)
    setErrors(noErrors())
    const outcome = await createGroup(name, description)
    if (!alive.current) return
    if (outcome.ok) {
      navigate(`/groups/${outcome.group.id}`)
      return
    }
    setErrors(outcome.errors)
    setSubmitting(false)
    requestFocus(() => firstFieldWithError(form.current) ?? submit.current)
  }

  return (
    <main className="auth-screen">
      <h1>New group</h1>

      <form ref={form} className="auth-card" onSubmit={(event) => void handleSubmit(event)}>
        <label htmlFor="group-name">Name</label>
        <input
          id="group-name"
          type="text"
          maxLength={200}
          value={name}
          aria-describedby={describedBy(errors, 'name')}
          onChange={(event) => setName(event.target.value)}
        />
        <p className="field-hint">Most groups are named for a family — the Hawkins Family, the Lees.</p>
        <FieldError errors={errors} field="name" />

        <label htmlFor="group-description">Description (optional)</label>
        <textarea
          id="group-description"
          rows={3}
          maxLength={MAX_DESCRIPTION}
          value={description}
          aria-describedby={errors.fields.description ? errorId('description') : 'group-description-hint'}
          onChange={(event) => setDescription(event.target.value)}
        />
        <p className="field-hint" id="group-description-hint">
          {DESCRIPTION_HINT}
        </p>
        <FieldError errors={errors} field="description" />

        <button ref={submit} type="submit" disabled={name.trim() === '' || submitting}>
          {submitting ? 'Starting…' : 'Start group'}
        </button>
        <FormLevelErrors errors={errors} />
      </form>

      <Link to="/groups">Back to your groups</Link>
    </main>
  )
}
