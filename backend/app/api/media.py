"""The media router. Upload intents and the confirm step (CK-34) — the
first surface that writes a `media` row, and the one conceptual decision it
makes: MAY THIS UPLOAD BE ACCEPTED, and if so, issue the credential for it.
And, since CK-37, reading a photograph back — which turns on a second,
consent-shaped question: WHO MAY SEE ONE THAT NO HOST HAS APPROVED (see
READING BACK, below the accept/refuse list).

The shape (media pipeline record §1, §6.6, §9): the API never sees the
bytes. A caller declares what they intend to upload — a content type, a
byte size, optionally the date it belongs to — and for each accepted item
this router creates the media row at `pending_upload` and returns a
presigned PUT into the quarantine bucket with the declared size SIGNED IN
(storage.presign_upload — R2 itself rejects a body of another length; the
size limit is signed, not trusted). The caller PUTs directly to R2, then
calls confirm, which VERIFIES rather than trusts: it HEADs the key and moves
the row to `uploaded` only if the object exists at the declared size.

Everything here is part of the accept/refuse decision:

- THE AUDIENCE — INTERIM, and recorded as interim. Uploading is an ATTENDEE
  capability (participation-terminology record §5 — deliberately not a
  keeper one: "keeping is where the perks live, never the entry fee"), and
  attendance has no surface (attendance_records is unwritten). So the rule
  cannot be implemented yet, and this router takes THE INVITED TIER —
  api/gatherings.py::_gathering_for_invited: the host, a co-host, or an
  accepted invitee — as the stand-in (the participation record §5 at 1.2.0,
  Steven 2026-10-24: "until attendance has a surface, the uploaders are the
  host, the co-hosts and the invited"). OUTSIDE IT, each drawing the
  gathering's 404: a member only SHARED WITH the gathering (memory only —
  they see the photographs and add none; a host who wants theirs changes
  their place to invited), a member LEFT OUT, and THE KEEPER BY KEEPING
  (CK-77 — keeping lets no one in; from CK-49b to CK-77 the resolved keeper
  was in this audience, through `_gathering_for_read`'s keeper term). It is
  NOT gated on keeping in the other direction either (an invitee who keeps
  nothing may upload; pinned by test). REPLACED BY the phase that gives
  attendance a surface; an interim not written down as interim becomes the
  rule by default, which is why this paragraph and the api-reference both
  say it.
- THE DECLARED CONTENT TYPE — advisory here, enforced later. A `.mov`
  renamed `.jpg` passes any intent-time allowlist; the worker verifies the
  real type from the bytes (CK-36 — processing.DECODABLE_FORMATS is this
  list's real-bytes counterpart, and the two may never disagree; since
  CK-70 that counterpart lists every real name an admitted type can
  arrive as — `image/jpeg` is `JPEG` or, when the file carries a second
  image, `MPO`). The allowlist is still worth having: it
  stops the honest mistake at the cheapest point and gives the file picker
  something to mirror (`accept`). Video is refused EXPLICITLY (record
  §6.4) — never accepted-then-failed — and the case that makes this the
  common path rather than the exotic one is a Live Photo: an iPhone share
  sheet hands over a paired HEIC and MOV from one gesture, so the MOV half
  arrives here as a matter of course and must draw a usable 422, not a
  dead-lettered job and a host with no idea why.
- THE SIZE — 25 MB per file, images only. The ~50 megapixel guard record
  §6.6 lists beside it is NOT this router's: at intent time there is a
  declared type and a signed byte count, and pixel dimensions are
  unknowable without the bytes. It is the worker's check (CK-36 —
  processing.MAX_PIXELS, refused from the header before any pixel).
- THE BATCH — at most 50 items per request, refused WHOLE if any item is
  invalid: partial acceptance would need a per-item error shape the
  frontend does not have and would leave the caller reconciling which
  intents exist.
- THE QUOTA — IN PHOTOGRAPHS, since CK-51b (decisions/2026-09-20-
  photographs-are-the-currency.md §3): a photograph is 1 whatever the file
  weighed, and the batch's ITEM COUNT is the quantity throughout — the
  reservation, the comparison and the refusal. A RESERVATION, not a check
  (record §6.6): every in-flight upload counts ONE inside
  services/keeping.py::account_usage, THE one quota path (a second one is
  the failure to avoid, for the reason CK-13 banned a second refcount).
  No byte figure is read on this path and none appears in its copy (the
  25 MB per-file cap is a transfer guard and keeps _human_bytes as its
  only caller). Gated on the gathering's RESOLVED
  KEEPER — since CK-50 (keeper record v2 §6): the owning group's keeper,
  else the gathering's own, through keeping.resolved_keeper_of, never the
  host (CK-34 charged the host, which was right under the old model and
  wrong once host and keeper are two facts, v2 §7 — a person who merely
  runs the day must not pay for bytes they do not keep) — and on nobody
  else: the uploader may be over their own quota and still upload
  (blocking a grandmother's upload because a cousin is full turns one
  person's spending decision into everyone else's outage). The keeper
  account row is locked for the check-and-insert so two concurrent batches
  cannot both pass against the same headroom. WHO IS ASKING decides how
  much a refusal says (CK-51b.1; narrowed on both sides at CK-65 —
  keeping-explained §5.2, §5.5) — the caller's account against the
  resolved keeper's, the one comparison against a keeper column any
  router makes since CK-77 (the quota's; no audience makes one).
  Since CK-74 the keeper's form alone carries the type `keeper_space_full`
  (KEEPER_SPACE_FULL) on its 422 entry — the one refusal that may point at
  more space, because it is the keeper's space; the wording is unchanged.
  THE KEEPER, asking about their own space, reads the allowance, the
  room left and what is being added — their own numbers, the ones they
  can act on. NO REFUSAL NAMES A BIN (CK-65; keeping-explained §5.5 —
  the bin clause CK-51b built is retired): the keeper may not empty any
  bin — the destroy audience has been the host and the uploader since
  CK-54, never the keeper, and since CK-63 a binned photograph is
  visible only to whoever removed it — so "Empty the bin to make room"
  named an affordance the keeper does not have, the CK-50 defect in the
  keeper's own form; and a "waiting to be cleared" line may exist only
  once the sweep is switched on, which the API cannot know.
  keeping.account_bin_count has no route caller (kept — see its
  docstring). EVERYONE ELSE reads that the space is full and how many
  photos the batch is, and NOTHING else: not the allowance
  (keeping-explained §5.2 — once members are shown who keeps a
  gathering, that figure discloses the keeper's plan), not the room left
  (usage in disguise — CK-50's rule), not a bin, not a name. A
  host who does not keep the gathering reads the withheld form. Neither
  form names anyone's usage figure or WHOSE storage it is (the caller may
  be neither host nor keeper). The count a refusal names is CHARGED,
  never visible (bin record §4): a binned photograph still counts because
  it is still stored. A gathering that resolves to NO keeper (the Unkept
  rung — both columns NULL) refuses every upload: no quota subject.
- THE MEMORIAL CEILING — 5,000 PHOTOGRAPHS per memorial gathering (keeper
  record §9.4; in photographs since CK-51b, currency record §8 — one unit
  across every gathering type). Memorials are exempt from the ACCOUNT quota
  and are NOT exempt from their own ceiling; the comparison is against the
  memorial gathering's OWN count (keeping.gathering_units, published plus
  in flight), never an account's — a different check from every other
  type, and therefore the one that is easy to omit by writing the
  exemption and stopping. This router is the only place it can ever be
  enforced. The memorial refusal never named a bin, and since CK-65 no
  refusal does (bin record §7.4's memorial-bin question stays the sweep
  phase's).
- THE REAP — an abandoned intent is normal traffic (record §4) and holds a
  reservation; unreaped it leaks quota forever. purge_stale (CK-24) reaps
  `pending_upload` rows 24 hours after intent — the same number as the
  quarantine bucket's lifecycle ceiling, so the row and the object leave
  on one clock — at the top of this endpoint, its fifth customer, and THE
  FIRST CONTENT TABLE it has touched: the `where` criterion is what keeps
  it off ready, published photographs (retention.py's second invariant).
  The cost, stated: an abandoned batch holds its reservation for a day —
  since CK-51b at most 50 photo-equivalents against 10,000, half a percent
  (it was up to 1.25 GB against a 10 GB tier while the reservation was in
  bytes). No second state releases it earlier — `failed` means the retry
  ladder is spent and is not borrowed.

Nothing else moves. Confirm flips `pending_upload → uploaded` and stamps
`uploaded_at` (decided at CK-34, migration 0017: NULL until confirm) and
`available_at` (the claim predicate). `publication_state` stays `pending`
on every row this router creates — processing is not publishing, and
neither is uploading (record §5); `gatherings.total_bytes` moves at publish
and is untouched here; no derivative row is written here. Since CK-36 the
worker processes what confirm accepts within a poll (services/ingest.py —
decode, strip, three layers, `ready`, then the original deleted).

Non-enumeration, the gatherings posture: a gathering the caller may not
read draws the 404 byte-identical to a missing id; a media row that is not
the caller's own intent draws the media 404, identical to a missing id —
only the uploader ever received the id, so nobody else has a reason to
hold it.

READING BACK (CK-37; decisions/2026-09-09-who-may-see-an-unapproved-
photograph.md). Two endpoints: the list for a gathering
(`GET /gatherings/{id}/media`) and a presigned GET for one layer of one
photograph (`GET /media/{id}/url?layer=`). Both apply ONE rule — in SQL,
`_visible_media`, never in the response layer — and it has three cases, of
which only one is the gathering's ordinary read audience:

  live     THE MEMORY TIER'S audience (CK-77): the host, an accepted
           invitee, or a member SHARED WITH the gathering (a `shared_with`
           place row — the one place in this module that opts into the
           place table; the participation record §4: photographs are
           memory, and memory reaches the shared-with). NEVER THE KEEPER
           by keeping (CK-77 — keeping lets no one in; from CK-37 to CK-77
           the resolved keeper was a term here), never a left-out member.
           Since CK-41 the state of every photograph in a gathering that
           resolves open through the publication ladder (every gathering
           whose host has not turned review on); since CK-43 also what the host's publish writes where a
           gathering resolves gated.
  pending  THE UPLOADER AND THE HOST, AND NOBODY ELSE — a co-host is
           nobody here (CK-68: reserved, co-hosts §4). A row not yet
           `ready`, or a `ready` one in a gathering that resolves gated
           (a host gates one by turning review on, CK-44). The
           machine finished (`ready`); the person did not approve. A keeper is not an approver, and an
           invitation grants visibility of the gathering, never of
           unreviewed media (record §5; the-book-model §10: publication is
           reserved to the host). Letting the read audience see pending
           rows "because the gate isn't built yet" would show unapproved
           photographs of children to an entire gathering — the precise
           failure the consent architecture exists to prevent, arriving as
           an omission rather than a decision. A `failed` ROW IS THE
           UPLOADER'S ALONE (CK-71; pipeline record §6.5 — failure belongs
           to the uploader): a dead-lettered row stays `pending`, and until
           CK-71 that alone showed it to the host, who could do nothing
           with it. The second `status` term in `_visible_media` keeps it
           from them.
  removed  THE BIN OF WHOEVER REMOVED IT (two-bins record §1–§3, CK-63;
           the gathering's bin readable since CK-66): for REMOVED_BIN
           after `removed_at` — the uploader, WHEN THE UPLOADER REMOVED
           IT (`removed_by_person_id` names them); and THE HOST OR A
           CO-HOST (`_moderates` — the SQL `may_administer`, CK-68), when
           the recorded remover is someone OTHER than the uploader — a
           moderation removal or a decline, the GATHERING's bin. The
           uploader of a host-removed photograph still sees nothing, ever;
           a row with no recorded remover (removed before 0026) is visible
           to nobody, the host included. Until CK-63 this read "the
           uploader, nobody else, ever" and a host's decline sat in the
           uploader's view; until CK-66 the gathering's bin had no reader.

404-not-403 throughout. A photograph the caller may not see draws the
media 404 byte-identical to a missing id, on every per-object path and
BEFORE any other refusal (the archival refusal, the not-ready refusal),
so neither can confirm a row exists. The list requires the gathering's
read audience first (a stranger draws the gathering 404) and then filters
rows by the rule: a keeper who uploaded nothing sees an empty list, not an
error — the gathering is theirs to read; the photographs are not.

A URL for VIEWING is minted for `web` and `thumbnail` only — `archival` is
the print master on Infrequent Access, billed per retrieval, and it is served
only as a DOWNLOAD, through its own route (CK-110, below), never for viewing
— and only for a `ready` row: every other rung appears in the list with its state and no link
(record §2: pending is a real state, not a spinner, and the list is where
it becomes visible). Each URL is one presigned GET through the SERVE
credential (storage.presign_read — the credential CK-33 proved cannot read
quarantine), PRESIGN_TTL long, issued only to a caller the rule has already
admitted, and NEVER LOGGED — this is the first endpoint that mints URLs at
volume, and record §9 bites hardest here; pinned with the root logger at
DEBUG on the success path and every refusal path. The two read endpoints
move nothing; `publication_state` is moved by the worker at `ready` where
the gathering resolves open (CK-41) and by the host's review where it
resolves gated (CK-43, below).

A GROUP'S PHOTOGRAPHS IN SECTIONS (CK-88.1a; the merge record §3 item 8).
A third reader of the same rule: `GET /groups/{id}/media` answers, for each
gathering of a group, how many published photographs the caller can see
there and the newest GROUP_MEDIA_PREVIEW of them, in ONE statement —
`_visible_media` ANDed with `ready`, `live` and the group in the same
WHERE, never beside it, so it shows nobody a photograph, or a count of
photographs, that the gathering's own list would not; the count is of
those photographs, never the keeper's charge. No URL is in it.

THE HOST'S REVIEW (CK-43; decisions/2026-09-13-the-hosts-review.md). The
gated branch of the publication ladder given its surface: what a host does
with a photograph nobody has published. Three things, and every one of
them runs INSIDE `_visible_media` — the queue is a filter on it, never a
second criterion beside it (the CK-39 rule for `q`), and the acts require
the row to be visible to the caller before anything else is asked.

  the queue  `GET /gatherings/{id}/media?awaiting_review=true` — the
             `ready` + `pending` rows, HOST-ONLY: a non-host draws the
             media 404, never an empty list (an empty list would say "there
             is a queue and it is empty," a fact only the host holds).
             Composes with `q`.
  publish    `POST /media/{id}/publish`, and the batch
             `POST /gatherings/{id}/media/publish` (up to fifty ids,
             refused WHOLE on any bad item — the CK-34 batch precedent —
             every refusal an item-level 422 on the entry, carrying the
             code the single act would have drawn). `ready` + `pending` →
             `live`, stamping `published_at` and `published_by_person_id`
             (migration 0020 — the consent-evidence columns; the worker
             stamps the date and leaves the publisher NULL, so NULL means
             "the rule published this" and non-NULL means "a host did").
  decline    `POST /media/{id}/decline` — `ready` + `pending` → `removed`,
             stamping `removed_at` — and, since CK-63, `removed_by_person_id`
             with the host's id. THE QUEUE'S BOTTOM: a queue with only
             an approve action never empties (record §4), and decline is
             the state that already exists — a fourth `declined` state
             would be a second representation of "not published"
             (decision 20's defect class). Since CK-63 the declined row is
             in the GATHERING's bin (two-bins §3): the uploader does not
             see it again, and nobody else does until that bin has a
             surface. NOT a general removal: a `live`
             row is refused (409 `not_pending`); the takedown is its own
             phase with its trigger recorded. No bulk decline.

  who        THE HOST, AND NOBODY ELSE — not a keeper, not a co-host
             (built at CK-68, and this stayed reserved — co-hosts §4),
             not the uploader on their own photograph
             (the-book-model §10; co-hosts §4: reserved, never delegable).
             Everyone else draws the media 404 byte-identical to a missing
             id, on the queue and on both acts (404-not-403).
  what       a `ready` row that is `pending`. `failed` has nothing to
             publish; an in-flight row has nothing to look at (no URL
             exists for it); a `removed` row is NEVER resurrected by
             approval — the worker's `CASE` and the host's guard agree.
             A removed row is in its remover's bin (CK-63), and since
             CK-66 the host reads the GATHERING's bin, so publish and
             decline on a row they removed or declined draw the 409
             (`not_pending` carrying `removed`) rather than the 404 an
             invisible row drew; the way back is `restore`, never a
             queue act. Stable codes: `not_ready` (the rung),
             `already_live`, `not_pending` (the state).
  how        GUARDED UPDATES (the worker's `_settle` precedent): `WHERE
             status = 'ready' AND publication_state = 'pending'` — a row
             that moved since the caller read it changes nothing and the
             response is its current state. A second publish of a `live`
             row does not re-stamp.
  quota      UNTOUCHED. `total_bytes` moved at `ready`; publication is not
             a byte (pinned).

WORDS ON A PHOTOGRAPH (CK-39; decisions/2026-09-10-captions-tags-and-
finding-a-photograph.md). Three things a photograph can be known by, and
a way to find it by any of them — backend only; the editor and the search
box are CK-40.

  filename  the uploader's original file name, an optional per-item field
            on the intent, stored on the row and never changed. It closes
            CK-38's finding: after a reload a row read "Photo — added by
            You" because the table had nowhere to put the name, and on a
            `failed` row that meant "Try again" was re-uploading blind. A
            DISPLAY STRING AND NOTHING ELSE — attacker-controlled text that
            never reaches a storage key (quarantine_key and published_key
            are pure functions of the row id), a path, or a header; nothing
            relies on its extension (the declared type is advisory and the
            worker's decode decides). Trimmed, capped, a blank refused: NULL
            is the one representation of "no name", and the five rows that
            predate 0018 read NULL forever — nothing is backfilled.
  caption   the person's own words over the file name — `PATCH /media/{id}`
            under the Patch-semantics convention (CK-22): absent leaves it
            alone, explicit null clears it (NULL, never ""), a blank draws
            the field-level 422 `_clean_location` draws.
  tags      rows in `media_tags`, the uploader's words about their own
            photograph. THE LIST REPLACES THE SET, never appends (a caller
            expecting append and getting replace is a data-loss bug that
            reads as a UI bug — the api-reference says so). Trimmed, capped
            in length and in count; the same tag twice is refused, and two
            tags differing only in case are ONE tag (case preserved as
            typed, equality case-insensitive — the search is too). No
            `person_id` on the table, not even nullable: a person tag is a
            claim about someone else and gets its own record when decided.
  who       THE UPLOADER, AND NOT THE HOST. A host may remove a photograph
            (the removal rule, keeper record §2.8 — the publication phase's
            write); re-captioning someone else's photograph is putting
            words in their mouth, a different power from moderation. The
            edit follows the read rule exactly and then narrows: the caller
            must be admitted by `_visible_media` AND be the uploader, and
            anyone else — the host included — draws the media 404 identical
            to a missing id (404-not-403, the gatherings posture).
  q         `GET /gatherings/{id}/media?q=` — a case-insensitive substring
            match over caption, tag text and filename, the NAIVE query with
            no index, said out loud: a `%term%` cannot use an ordinary
            index, and choosing between a trigram index and full-text
            search (which stems words — right for prose, questionable for
            names) needs data this product does not have. Revisit trigger:
            the first gathering holding a few hundred photographs. THE
            SEARCH RUNS INSIDE THE AUDIENCE FILTER, NEVER BESIDE IT —
            `_visible_media` decides what the caller may see and `q`
            narrows that set; a term matching a photograph the caller may
            not see returns nothing (pinned), because a search that reached
            such rows would leak a photograph's existence through a result
            count or a near-miss — the failure 404-not-403 exists to
            prevent, arriving through a different door. Per gathering, and
            it stays so; cross-gathering search is a later decision with
            its own audience question.

WHO REMOVED IT, AND RESTORE (CK-63; the gathering's bin readable since
CK-66; decisions/2026-09-27-two-bins.md §1–§4, migration 0026). Two bins,
and a photograph is in exactly one — the bin of WHOEVER REMOVED IT.
`media.removed_by_person_id` is the one fact that decides which, written
by `remove` and `decline` in the same guarded statement as `removed_at`.

  your bin       you removed your own upload. Only you see it (the
                 `removed` branch of `_visible_media` requires the
                 remover to be the caller), only you restore it
                 (`POST /media/{id}/restore`), only you destroy it. The
                 host and everyone else stay out — Steven's rule, the
                 record's §2: nobody may undo your taking it back.
  the gathering's bin
                 the host removed or declined someone's upload — the
                 recorded remover is someone OTHER than the uploader. The
                 uploader NEVER sees it again: from their side it is gone
                 from the gathering. THE HOST READS IT (CK-66) — AND A
                 CO-HOST (CK-68): it opens for them (`/url`), lists under
                 `removed=true` (never in the default list), restores
                 (below — the host straight to `live`, a co-host through
                 the gate), and THE HOST ALONE destroys — emptying the
                 gathering's bin, one photograph at a time. The role test
                 is `_moderates`, ONE place — the SQL `may_administer`
                 since CK-68, which widened exactly it: a co-host reads
                 and restores, never empties (co-hosts §4 as amended). A host
                 removing THEIR OWN upload is its uploader, so that row
                 is in their own bin. Correct under the record.
  no remover     a row removed before 0026 — visible to NOBODY, the host
                 included. We cannot tell a self-removal from a decline
                 after the fact, and showing a declined photograph to its
                 uploader is the harm the record exists to prevent, so the
                 unknown case is hidden rather than guessed at. Nothing is
                 backfilled.
  restore        two ways back, decided by whose bin the row is in.
                 THE UPLOADER, on their own self-removed photograph,
                 within REMOVED_BIN: WHERE IT GOES, THE GATE DECIDES AND
                 THE RESTORER DOES NOT — the gathering's setting and the
                 host account's kind are read exactly as the worker's
                 publish step reads them and `publication.resolve_gathering`
                 answers — gated → `pending` (the host's queue, both
                 publication stamps cleared), open → `live` (an existing
                 `published_at` kept; a never-published row stamped now
                 with a NULL publisher, the worker's convention). A
                 restore by anyone but the host never bypasses the host's
                 review (two-bins §4). THE HOST, on a gathering-bin row
                 (CK-66): `live`, WHATEVER the gate says — review is the
                 host's, so the host putting a photograph back IS the
                 host approving it; an existing publication stamp is
                 kept whole (a rule-published row keeps its NULL
                 publisher), and a never-published row — a declined one —
                 is stamped now with THE HOST's person id, because a
                 person published it, not the rule. Everyone else draws
                 the media 404 byte-identical to a missing id, the
                 uploader of a host-removed row included. A CO-HOST
                 (CK-68), on a gathering-bin row: THE GATE DECIDES, as
                 for the uploader — only the host's restore is the host's
                 approval (two-bins §4); gated → `pending`, back to the
                 host. NO COUNT MOVES
                 on any path: a binned photograph was never uncounted
                 (bin record §3). ONE guarded UPDATE, keyed on the row
                 still being `ready`, `removed` and in THIS CALLER's
                 reach (their own removal, or the gathering's bin); a
                 rowcount of 0 is the lost race (the sweep may have
                 marked it a moment earlier) and is refused, never
                 half-applied.

A PHOTOGRAPH THAT CANNOT BE KEPT (CK-71; pipeline record §6.5 as amended;
migration 0028). A dead-lettered row carries `failure_reason` — four values,
each naming what the uploader can do (`too_large`, `unreadable`,
`upload_incomplete`, `interrupted`), written by the worker beside
`last_error` at the dead-letter and never derived from it — on every media
body, where `last_error` never goes. It is visible to its uploader alone
(above), and the uploader's ONE act on it is `POST /media/{id}/dismiss`: a
hard DELETE of the row. A failed row holds nothing — the original went at
the dead-letter, there are no layers, and it was never counted — so there
is nothing to keep it for but the operator's record, which survives in the
worker's dead-letter log line (the row id and `last_error`); the filename
and any tags are the uploader's own data, and they asked for them to go.
No bin, no window, no `dismissed_at`, no store call, no count moved.
Anyone who cannot see the row draws the media 404; a row that is not
`failed` draws 409 `not_failed` (not `not_ready`, which means "wait"); a
second dismiss is the 404. Nothing revives, re-queues or reprocesses a
failed row — the person uploads again.

DATA-HANDLING: the first bytes into the bucket that will hold photographs
of children move through URLs this router mints. A PRESIGNED URL IS A
BEARER CREDENTIAL (record §9, binding): it carries the upload Access Key ID
and a valid signature, and is NEVER LOGGED — not on success, not on the
error paths, which is where it would actually happen. Nothing in this
module logs at all; the response body is the only place a URL appears
(pinned by test), and storage.py's result types redact it from their repr.
The quarantine window opens here: an original with EXIF GPS intact
genuinely lands in R2, bounded by the lifecycle rule CK-33 verified — and,
since CK-36, closed within a poll by the worker that strips it and deletes
the original after the ready commit. Uploads on the dev deploy are Steven's
own test images only (private-alpha scope). Since CK-39 a caption is FREE
TEXT ON A PHOTOGRAPH OF A CHILD, written by someone else and made
searchable — smaller than a person tag and not a nothing (the decision
record's honest note: captions plus search already build a soft version of
what person tagging would formalise). This module logs no caption, tag,
filename or search term — it still has no logger (pinned with the root at
DEBUG); the one place a search term appears is the request line, because
`q` rides the query string and an access log records it the way it
records every path (the media id in `/media/{id}/url` included) — the
transport's, stated in the api-reference. None of the words reaches a
reader the audience rule excludes (the search leak test is the
enforcement). Since CK-43 this module holds THE ACT THE CONSENT
ARCHITECTURE HAS ALWAYS DESCRIBED AND NEVER HAD — a person deciding that a
photograph may be seen — and the gate is not widened by it: `pending` is
still the uploader and the host; the queue is the host's existing
visibility given an action; approval is the host's alone; decline is
removal — into the GATHERING's bin since CK-63, out of the uploader's
sight; the publication stamp is
consent evidence and never telemetry, and the publisher's person id rides
no body. Nothing on the deploy is gated, and nothing here can gate
anything (CK-44); the only gated subject is planted by hand. Since CK-63
this module decides WHO CAN SEE A REMOVED PHOTOGRAPH, photographs of
children included: a photograph the host removed or declined leaves its
uploader's view at once; a row whose remover is unknown is hidden from
everyone rather than guessed at; the uploader's restore is theirs alone,
on their own self-removed photograph, and passes back through the host's
review gate wherever the gathering has one. Since CK-66 the HOST reads
the gathering's bin — photographs THEY removed or declined, which they
could already see before removing, so the audience does not grow; it
persists for the retrieval window so a mistaken removal can be undone.
A host restore publishes, and the host is the one person whose approval
publishing needs (CK-15 §4's controller). The uploader, the keeper and
every invitee gain nothing; no count moves on any of it, and the
remover's person id rides no body — like the publisher's. Since CK-68 a
CO-HOST (decisions/2026-09-03-co-hosts.md) may take a published photograph
down, read the gathering's bin and restore from it — through the host's
gate, never around it — and may NOT see an unapproved photograph, publish,
decline, change the review switch or destroy anyone's: this module widens
who can act on a gathering and deliberately not who decides a consent
question (co-hosts §8), and the host stays the one identifiable controller.
Since CK-71 this module NARROWS who can see a photograph's failure — the
host loses sight of other people's failed uploads, which held nothing to
review or publish, and nobody gains sight of anything — and DELETES a row
on its uploader's request: a failed row holds no photograph, no bytes and
no count, only the person's own filename and tags; the operator's record
of the failure is the worker's log line. The four `failure_reason` values
name what the person can do, never the file's contents, and are safe in
every body; `last_error` stays operator-only.
"""

import asyncio
from datetime import datetime, timedelta, timezone
from typing import Annotated, Optional
from uuid import UUID

from botocore.exceptions import BotoCoreError, ClientError
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy import and_, case, delete, exists, func, literal_column, not_, or_, select, update
from sqlalchemy.dialects.postgresql import aggregate_order_by, array_agg
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthContext, get_auth_context, get_auth_context_before_terms, get_db
from app.api.gatherings import (
    _field_422,
    _gathering_for_invited,
    _gathering_for_memory,
    _home_facts,
    administers_gathering,
    is_host,
)
from app.api.groups import _group_for_read
from app.config import settings
from app.models import (
    Account,
    Gathering,
    GatheringInvitation,
    GatheringMemberPlace,
    GatheringType,
    Media,
    MediaDerivative,
    MediaLayer,
    MediaStatus,
    MediaTag,
    MemberPlace,
    Occurrence,
    Person,
    PublicationState,
)
# The module, not its names: the limits are read at call time, so a test
# can narrow FREE_TIER_PHOTOGRAPHS / MEMORIAL_CEILING_PHOTOGRAPHS on
# keeping itself.
from app.services import covers, destruction, download_limit, keeping, publication
from app.services.retention import REMOVED_BIN, purge_stale
from app.services.storage import (
    ServeClient,
    UploadClient,
    head_quarantine_object,
    presign_read,
    presign_upload,
    quarantine_key,
    serve_client,
    upload_client,
)
from app.text import Text

router = APIRouter(prefix="", tags=["media"])

# 25 MB per file (record §6.6). Decimal, the convention keeping.py states
# for every byte figure. The value is signed into the presigned PUT as
# Content-Length, so R2 enforces it on the body; this check is the cheap
# early refusal, never the enforcement.
MAX_UPLOAD_BYTES = 25_000_000

# 50 intents per request (record §6.6).
MAX_INTENTS_PER_REQUEST = 50

# The image allowlist — what the pipeline INTENDS to process. Advisory at
# intent time (a renamed .mov passes it; the worker verifies the bytes); its
# job is to refuse the honest mistake early and to be mirrored by the file
# picker. HEIC/HEIF are here because a phone's library offers them as a
# matter of course (launch shape: phone-first); GIF, TIFF and BMP are not —
# none is a photograph a family takes, and every type admitted is a decoder
# path the worker must carry. Widening it is one line here plus one in
# processing.DECODABLE_FORMATS (the two may never disagree — pinned), and
# ONE CONTENT TYPE CAN ARRIVE AS MORE THAN ONE REAL FORMAT NAME: `image/jpeg`
# arrives as `JPEG` or, when the file carries a second image (an HDR gain
# map, a portrait depth map), as `MPO` — CK-70, found on the deploy when an
# ordinary phone photograph passed this list and dead-lettered at the
# decoder. So the decoder's set lists every real name an admitted type can
# produce, and the pin proves each of them decodes — never the names alone.
# Video is REFUSED — `video/quicktime` is the MOV half of
# a Live Photo, and it draws the 422 below rather than a dead-lettered job.
IMAGE_CONTENT_TYPES = frozenset(
    {"image/jpeg", "image/png", "image/webp", "image/heic", "image/heif"}
)

# Unconfirmed intents are reaped this long after intent — the quarantine
# bucket's own lifecycle ceiling (record §6.3), so the row and the object
# leave on ONE number. Must clear PRESIGN_TTL by a wide margin (CK-24's
# binding constraint: a reaper that deletes a row mid-upload is worse than
# no reaper); 24 hours against 15 minutes does. Pinned by test.
INTENT_REAP_AFTER = timedelta(hours=24)

# The stable markers on confirm's refusals (the CK-30 `confirmation_required`
# precedent): the frontend switches on these, never on wording.
NOT_PENDING = "not_pending"
OBJECT_MISSING = "object_missing"
SIZE_MISMATCH = "size_mismatch"
STORAGE_UNAVAILABLE = "storage_unavailable"
# The read side's one 409 (CK-37): the caller may see the row, but it is not
# `ready`, so there is no object to issue a URL for. Carries the rung.
NOT_READY = "not_ready"
# The review's third code (CK-43): publish on a row that is already `live`
# — nothing changes, and the stamp is not re-written. `not_pending` and
# `not_ready` are reused: a code is a stable marker, and the message
# beside it is the act's own.
ALREADY_LIVE = "already_live"
# Removal's one code of its own (CK-54): `remove` on a row already in the
# bin. Nothing to do — and re-stamping `removed_at` would quietly restart
# the contributor's retrieval window, which is a worse answer than a
# refusal. `destroy` never draws it: destroying a binned photograph is
# exactly the per-photograph "empty the bin".
ALREADY_REMOVED = "already_removed"
# Restore's one code of its own (CK-63): `restore` on a row that is not in
# the bin — `live` or `pending`. Nothing to put back. `not_ready` is reused
# for a row with nothing stored (a `failed` row is visible to its uploader
# and the host, and has no layers to restore).
NOT_REMOVED = "not_removed"
# Dismiss's one code of its own (CK-71): `dismiss` on a row that is not
# `failed`. Not `not_ready` — that code means "wait", and a failed row is
# the opposite: nothing will ever arrive. Carries the rung.
NOT_FAILED = "not_failed"
# The KEEPER's own room refusal (CK-74; paid-tiers record §12) carries this
# as its 422 entry's `type`, in place of Pydantic's `value_error`: the ONE
# refusal that may point the person at more space, because the space is
# theirs — the upload form's "Get more space" link renders on this code and
# never on the wording, which is unchanged. The non-keeper form, the
# memorial ceiling and the keeperless refusal keep `value_error`: only the
# keeper may be pointed at more space (CK-50's rule and keeping-explained
# moment 6 bind the rest, until the offer flow ships).
KEEPER_SPACE_FULL = "keeper_space_full"

# The lost-race 409 for a removal, a destruction or a restore (CK-54;
# restore since CK-63). Unreachable under the row lock for the first two,
# kept for the same reason the review's is: a surprise must read as a
# refusal and never as a half-applied act — here, a decrement without a
# mark, or the reverse. For a restore it is REACHABLE at the window's own
# instant: the sweep's SELECT takes no lock, so a row it selected as
# expired may be restored before its mark, or marked before the restore's
# guarded UPDATE runs — the second is this refusal (rowcount 0, nothing
# written).
_CHANGED_WHILE_DECIDING = {
    "code": NOT_PENDING,
    "message": "this photo changed while you were looking at it — reload and try again",
}

# The batch publish takes at most this many ids per request (CK-43) — the
# intent batch's number, for the same reason: bounded work per request.
MAX_PUBLISH_PER_REQUEST = 50

# REMOVED_BIN — the contributor's retrieval window (30 days) — is imported
# from services/retention.py, its home since CK-58: ONE number with two
# readers, `_visible_media` below and the sweep (CK-59) in the worker,
# which must not import this module. Its comment travelled with it; do not
# define it again here.

# The two rungs of the destruction ladder (CK-54, migration 0025). Named
# together because they are always asked about together: a row at either is
# visible to nobody (`_visible_media`), counted by nobody (outside
# `keeping.IN_FLIGHT_STATUSES`, and not `ready`, so neither the quota nor
# the bin count sees it), and reachable by no act on this router.
DESTRUCTION_STATUSES = (MediaStatus.DESTROYING, MediaStatus.DESTROYED)

# The layers a read FOR VIEWING may be issued for (CK-37). The archival layer
# is the print master on Infrequent Access (media-layers record §4): every
# retrieval is billed, so it is never viewed — since CK-110 it is served only
# as a download, through `POST /gatherings/{id}/media/downloads` and within
# each person's limit (services/download_limit.py). Never a default here;
# never widened to make a gallery "sharper".
SERVABLE_LAYERS = frozenset({MediaLayer.WEB, MediaLayer.THUMBNAIL})
# The refusal for any other layer — one string, read by `read_url` and by
# api/covers.py's two cover URL routes (CK-83a), so the wording cannot drift.
ARCHIVAL_NOT_SERVED = (
    "only the web and thumbnail layers can be viewed — the archival layer "
    "is the print master and isn't served"
)

# The most photographs one download request may name (CK-110): the page asks
# for a large selection in sets of this many, each set spent as it arrives.
MAX_DOWNLOAD_BATCH = 100
# The refusal past each person's hour of download links (CK-110, Q2).
TOO_MANY_DOWNLOADS = "too_many_downloads"

# Words on a photograph (CK-39). The caps are bounds for a column, never
# arithmetic anything depends on: a file name at the conventional
# filesystem bound; a caption at a sentence or two (the person's own words
# over the file name — a paragraph belongs in a post); a tag at a name or
# a short phrase; a bounded list, because an unbounded list of free text is
# unbounded free text about a photograph of a child. The search term is
# capped so a pathological request cannot grow the ILIKE pattern.
MAX_FILENAME_LENGTH = 255
MAX_CAPTION_LENGTH = 500
MAX_TAG_LENGTH = 50
MAX_TAGS_PER_MEDIA = 20
MAX_SEARCH_LENGTH = 200
# How many of a gathering's published photographs a group's section carries
# (CK-88.1a): the mockup's group page shows the first 6 on a phone and 8
# from 640px, so the route answers the larger and the page draws what fits.
GROUP_MEDIA_PREVIEW = 8

_upload: Optional[UploadClient] = None
_serve: Optional[ServeClient] = None


def _upload_client() -> UploadClient:
    """One UploadClient per process, built on first use — client
    construction loads the S3 service model, which is not per-request
    work. storage.py deliberately caches nothing; this is the endpoint
    phase's decision about how to hold one."""
    global _upload
    if _upload is None:
        _upload = upload_client(settings)
    return _upload


def _serve_client() -> ServeClient:
    """One ServeClient per process, built on first use (the same holding
    rule as the upload client). The serve credential signs reads from the
    published bucket and nothing else — CK-33's verifier proves it is
    refused on quarantine, which is what lets "nothing is ever served from
    quarantine" rest on the credential rather than on this module."""
    global _serve
    if _serve is None:
        _serve = serve_client(settings)
    return _serve


async def _head(upload: UploadClient, key: str) -> Optional[tuple[int, str]]:
    """The confirm step's question — did the declared bytes land? — run off
    the event loop (botocore blocks on the network). Tests stub this name."""
    return await asyncio.to_thread(head_quarantine_object, upload, key=key)


async def _head_or_unavailable(key: str) -> Optional[tuple[int, str]]:
    """`_head` through the upload credential, with the store's failure to
    answer turned into the 503 `storage_unavailable` — one body for both
    confirm steps, this router's and an uploaded cover's (api/covers.py,
    CK-83b, which imports no botocore). Nothing about the request is logged
    — the exception class alone rides the response, never a URL, a key id,
    or the message."""
    try:
        return await _head(_upload_client(), key)
    except (ClientError, BotoCoreError) as exc:
        raise HTTPException(
            503,
            detail={
                "code": STORAGE_UNAVAILABLE,
                "message": f"storage did not answer ({exc.__class__.__name__}); try again",
            },
        )


def _media_not_found() -> HTTPException:
    # One body for "no such row" and "not your intent" — the uploader alone
    # ever received the id, and a photograph's existence is not public
    # information (the gatherings posture).
    return HTTPException(404, "No such photograph.")


def _item_422(index: int, field: str, message: str) -> HTTPException:
    # An item-level field error, landing on the offending entry — the shape
    # FastAPI's own list validation errors have (loc: body, items, N, field),
    # so the frontend renders it from the one mapper.
    return HTTPException(
        422,
        detail=[{"loc": ["body", "items", index, field], "msg": message, "type": "value_error"}],
    )


def _human_bytes(value: int) -> str:
    # Decimal units; the largest unit that reads as a whole-ish number.
    # Copy, not arithmetic: nothing parses this. ONE CALLER since CK-51b:
    # the 25 MB per-file cap's message (MAX_UPLOAD_BYTES). No quota or
    # ceiling refusal may reach for it — those are in photographs, and a
    # byte figure in one is the wrong currency (pinned).
    for unit, size in (("GB", 1_000_000_000), ("MB", 1_000_000), ("KB", 1_000)):
        if value >= size:
            scaled = value / size
            return f"{scaled:.0f} {unit}" if scaled >= 10 else f"{scaled:.1f} {unit}"
    return f"{value} bytes"


def _clean_content_type(value: str) -> str:
    # Exact match on a lowercased, trimmed MIME type; a parameter
    # (`image/jpeg; charset=…`) is not a type and is refused. The value is
    # signed into the PUT as Content-Type, so what is stored is exactly what
    # the browser must send.
    value = value.strip().lower()
    if value not in IMAGE_CONTENT_TYPES:
        raise ValueError(
            "only photos can be uploaded (JPEG, PNG, WebP, or HEIC) — videos, "
            "including the video half of a Live Photo, aren't supported yet"
        )
    return value


def _clean_size_bytes(value: int) -> int:
    # Positive and at most MAX_UPLOAD_BYTES — the cheap early refusal; the
    # value is signed into the PUT as Content-Length, which is the
    # enforcement. A module function (CK-83b) so an uploaded cover's intent
    # (api/covers.py) applies the photographs' cap in the photographs' words,
    # as it applies `_clean_content_type`.
    if value <= 0:
        raise ValueError("a photo's size must be a positive number of bytes")
    if value > MAX_UPLOAD_BYTES:
        raise ValueError(
            f"each photo is limited to {_human_bytes(MAX_UPLOAD_BYTES)}"
        )
    return value


# The three text cleaners — gatherings.py's `_clean_location` discipline,
# reused rather than reinvented: trim, refuse a blank (NULL is the ONE
# representation of "no value"; a blank is not a value and not a clear — a
# clear is an explicit null on the PATCH, CK-22), cap the length. Each has
# its own message because each lands on a different field. None of the
# three inspects, parses, or splits its value: a file name is never a path
# here, and a caption is never anything but words.


def _clean_filename(value: str) -> str:
    value = value.strip()
    if not value:
        raise ValueError("a file name cannot be blank — leave it out instead")
    if len(value) > MAX_FILENAME_LENGTH:
        raise ValueError(f"a file name is limited to {MAX_FILENAME_LENGTH} characters")
    return value


def _clean_caption(value: str) -> str:
    value = value.strip()
    if not value:
        raise ValueError("a caption cannot be blank — send null to remove it")
    if len(value) > MAX_CAPTION_LENGTH:
        raise ValueError(f"a caption is limited to {MAX_CAPTION_LENGTH} characters")
    return value


def _clean_tag(value: str) -> str:
    value = value.strip()
    if not value:
        raise ValueError("a tag cannot be blank — remove the empty entry instead")
    if len(value) > MAX_TAG_LENGTH:
        raise ValueError(f"a tag is limited to {MAX_TAG_LENGTH} characters")
    return value


# Item-level, so a bad tag's 422 lands on the entry that provoked it
# (["body", "tags", N]) — the companions shape.
TagText = Annotated[Text, AfterValidator(_clean_tag)]


class MediaIntentIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    content_type: Text
    # Declared, then SIGNED into the presigned PUT — never trusted on its
    # own (record §6.6). Required: an intent without a size cannot be
    # signed and reserves nothing.
    size_bytes: int
    # The optional date label (a label, never an owner — SET NULL at 0016).
    # Validated against the gathering in the endpoint: it needs the row.
    occurrence_id: Optional[UUID] = None
    # The uploader's original file name (CK-39) — a display string, stored
    # as given (trimmed) and never touched again. Not a path, not a key,
    # not a header; see the module docstring. Optional: a client that has
    # no name to give sends none, and the row reads NULL.
    filename: Optional[Text] = None

    @field_validator("content_type")
    @classmethod
    def _content_type(cls, value: str) -> str:
        return _clean_content_type(value)

    @field_validator("filename")
    @classmethod
    def _filename(cls, value: Optional[str]) -> Optional[str]:
        # An explicit null on a CREATE is the same as absent — no name. A
        # blank is neither: refused, so "" never becomes a second spelling
        # of "no name" through the front door.
        return None if value is None else _clean_filename(value)

    @field_validator("size_bytes")
    @classmethod
    def _size(cls, value: int) -> int:
        return _clean_size_bytes(value)


class MediaIntentsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # min/max on the list: an empty batch and an over-long one are both
    # field-level 422s at ["body", "items"] from the model itself.
    items: list[MediaIntentIn] = Field(min_length=1, max_length=MAX_INTENTS_PER_REQUEST)


def _media_body(row: Media) -> dict:
    # Never the uploader's email, never a URL. `uploaded_at` is null until
    # confirm (0017). `filename` and `caption` (0018) are columns on the row
    # and ride every body; tags are rows of their own and ride the list
    # items and the PATCH response, which load them — never a body that has
    # not (an intent has none by construction; a confirm may be preceded by
    # a tag write, and a body claiming `[]` there would be a lie).
    return {
        "id": str(row.id),
        "gathering_id": str(row.gathering_id),
        "occurrence_id": str(row.occurrence_id) if row.occurrence_id else None,
        "status": row.status.value,
        "publication_state": row.publication_state.value,
        "upload_content_type": row.upload_content_type,
        "upload_size_bytes": row.upload_size_bytes,
        "uploaded_at": row.uploaded_at.isoformat() if row.uploaded_at is not None else None,
        "created_at": row.created_at.isoformat(),
        "filename": row.filename,
        "caption": row.caption,
        # The publication stamp's WHEN (0020, CK-43): null until published.
        # Never the WHO — a person id rides no body (the roster rule); the
        # host is the only person it could be.
        "published_at": row.published_at.isoformat() if row.published_at is not None else None,
        # WHY a `failed` row failed, FOR THE PERSON (0028, CK-71): one of
        # four values naming what they can do, never the file's contents;
        # null on every other row. `last_error` stays out — it is the
        # operator's, and this is the value that stands in for it in a body.
        "failure_reason": row.failure_reason.value if row.failure_reason is not None else None,
    }


async def _enforce_limits(
    db: AsyncSession, gathering: Gathering, count: int, caller_account_id: UUID
) -> None:
    """The quota reservation and the memorial ceiling, against DB state —
    IN PHOTOGRAPHS (CK-51b): `count` is the batch's item count, and it is
    the quantity throughout — reserved, compared, and named in the copy. No
    byte figure is read here. Field-level 422s on the batch
    (["body", "items"]) — the refusal is about the batch as a whole — and
    never anyone's usage figure and never WHOSE storage it is (the caller
    may be neither host nor keeper, and another account's usage is not
    theirs to learn).

    THE SUBJECT IS THE GATHERING'S RESOLVED KEEPER (CK-50; keeper record v2
    §6) — one lookup through the resolver, THAT account's row locked, the
    same 422s, the same memorial branch. The host is not consulted here at
    all: the host and the keeper are two facts (v2 §7), and charging the
    host meant a person who merely runs the day paying for bytes they do
    not keep. THE UNIT changed at CK-51b and nothing else did: the lock,
    the batch-level 422, the keeperless 422 and the memorial branch are
    CK-50's, verbatim in shape.

    WHO IS ASKING decides how much the refusal says (CK-51b.1; narrowed on
    both sides at CK-65 — keeping-explained §5.2, §5.5).
    `caller_account_id` — the id, not the context, so the function stays
    DB-shaped — is compared against the resolved keeper's; one resolution,
    the quota's own (since CK-77 no loader resolves the keeper — keeping
    lets no one in, and the keeper may be outside the gathering's audience
    altogether while still paying for it). THE KEEPER,
    asking about their own space, reads the allowance, the room left and
    what is being added — their own numbers, and the ones they can act on.
    EVERYONE ELSE reads that the space is full and how many photos they
    tried to add, and nothing more: no allowance (once members are shown
    who keeps a gathering, that figure discloses the keeper's plan —
    keeping-explained §5.2), no room left (usage in disguise — CK-50's
    rule), no bin, no name, and no direction naming whose space it is. A
    host who does not keep the gathering reads the withheld form; an
    ORGANIZATION keeper leaves every caller reading it (open in the
    records — the org member surface).

    NO REFUSAL NAMES A BIN (CK-65; keeping-explained §5.5 — the bin clause
    CK-51b built is retired). The keeper may not empty any bin: bins are
    the remover's or the gathering's (two-bins record), and the destroy
    audience has been the host and the uploader since CK-54 — never the
    keeper — so "Empty the bin to make room" offered the keeper an act
    they do not have, the CK-50 defect in the keeper's own form. And no
    "waiting to be cleared" line may replace it here: the record allows
    one only once the sweep is switched on, and the API cannot know that
    (that line belongs to a later phase with a way to know). The bin is
    counted on NO path — `account_bin_count` has no route caller (see its
    docstring in keeping.py).

    THE KEEPER'S FORM CARRIES A CODE (CK-74; paid-tiers record §12): its
    422 entry's `type` is `keeper_space_full`, so the upload form can offer
    the keeper — and the keeper alone — a way to more space; the message is
    byte-identical to CK-65's. Every other refusal here keeps `value_error`,
    because only the keeper may be pointed at more space (CK-50's rule;
    moment 6 binds the non-keeper form until the offer flow ships)."""
    resolution = await keeping.resolved_keeper_of(db, gathering)
    if resolution.keeper_account_id is None:
        # The Unkept rung (v2 §5) — both columns NULL, read-only and
        # claimable: nobody answers for the bytes, and bytes with no quota
        # subject is the failure the keeper model exists to prevent.
        # Refused, memorial or not (the branch below never runs for it).
        # The copy says what is true and stops: the claim surface — the
        # way someone comes to keep it — is unbuilt, so nothing here may
        # describe one.
        raise _field_422(
            "gathering_id",
            "nobody keeps this gathering, so photos can't be added to it",
            where="path",
        )
    # Serialise the check-and-insert per keeper account: two concurrent
    # batches must not both pass against the same headroom. The lock is
    # released by the caller's commit (or rollback on a refusal).
    keeper = (
        await db.execute(
            select(Account).where(Account.id == resolution.keeper_account_id).with_for_update()
        )
    ).scalar_one()
    if gathering.gathering_type == GatheringType.MEMORIAL:
        # Exempt from the account quota; bounded by its own ceiling — the
        # gathering's own COUNT, published plus in flight (in photographs
        # since CK-51b; the branch's shape is CK-34's). Never consulted an
        # account, still doesn't. This refusal never named a bin (bin
        # record §7.4), and since CK-65 no refusal does.
        own = await keeping.gathering_units(db, gathering)
        ceiling = keeping.MEMORIAL_CEILING_PHOTOGRAPHS
        if own + count > ceiling:
            these = "this one" if count == 1 else f"these {count:,}"
            raise _field_422(
                "items",
                f"a memorial holds up to {ceiling:,} photos, and {these} would go past it",
            )
        return
    usage = await keeping.account_usage(db, keeper)
    quota = await keeping.account_quota(db, keeper)
    if usage + count > quota:
        # Neutral about whose account it is: "this space" names neither the
        # host nor the keeper, and no number below is anyone's usage.
        if caller_account_id != resolution.keeper_account_id:
            # Not the keeper: the withheld form (CK-51b.1; the allowance
            # dropped at CK-65, keeping-explained §5.2 — with the keeper's
            # name shown to members, "it holds 10,000 photos" discloses
            # the keeper's plan). The space and the batch, nothing else:
            # no allowance, no room figure, no bin, no name.
            these = "this photo" if count == 1 else f"these {count:,} photos"
            raise _field_422(
                "items",
                f"this space is full, so {these} can't be added",
            )
        # The keeper, about their own space: the allowance, the room left
        # in it, and what is being added are what they can act on (currency
        # record §3). The room form in EVERY case, whatever the bin holds —
        # the bin clause is retired (CK-65; keeping-explained §5.5: the
        # keeper empties no bin), and the bin is not counted.
        room = max(quota - usage, 0)
        room_clause = f"has room for {room:,} more" if room > 0 else "has no room left"
        # The type is the one stable code on this gate (KEEPER_SPACE_FULL,
        # CK-74): the plan screen's link hangs on it, the message does not
        # change, and no other refusal here carries anything but
        # `value_error`.
        raise _field_422(
            "items",
            f"this space holds {quota:,} photos and {room_clause}, and you're adding {count:,}",
            error_type=KEEPER_SPACE_FULL,
        )


@router.post("/gatherings/{gathering_id}/media/intents", status_code=201)
async def create_intents(
    gathering_id: UUID,
    body: MediaIntentsIn,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Decide whether these uploads may be accepted and, if so, issue one
    presigned PUT per item. All or nothing: the rows are created and
    presigned inside one transaction, and any refusal — a foreign date, the
    quota, the ceiling — leaves no row behind.

    THE AUDIENCE IS THE INVITED TIER (`_gathering_for_invited`): the host,
    a co-host, or an accepted invitee — the attendee capability's INTERIM
    answer until attendance has a surface (the participation record §5,
    1.2.0; the module docstring). A member only shared with the gathering
    and a keeper by keeping are OUTSIDE it (CK-77) and draw the gathering's
    404 — the shared-with see the photographs and add none, and the keeper
    is charged for what others add, through `_enforce_limits` below."""
    gathering = await _gathering_for_invited(db, ctx, gathering_id)
    now = datetime.now(timezone.utc)

    # Reap abandoned intents (CK-24's mechanism, fifth customer — see the
    # module docstring). `pending_upload` ONLY: the criterion is what keeps
    # the reaper off ready photographs. Keyed off created_at, the intent
    # instant; the presigned URL died PRESIGN_TTL after it.
    await purge_stale(
        db,
        Media,
        Media.created_at,
        now,
        grace=INTENT_REAP_AFTER,
        where=[Media.status == MediaStatus.PENDING_UPLOAD],
    )

    # The date label must be this gathering's. One query for the whole
    # batch; an item naming another gathering's date (or no date at all)
    # draws an item-level 422 and the batch is refused whole.
    labelled = [(i, item.occurrence_id) for i, item in enumerate(body.items) if item.occurrence_id]
    if labelled:
        own_dates = set(
            (await db.scalars(select(Occurrence.id).where(Occurrence.gathering_id == gathering.id))).all()
        )
        for index, occurrence_id in labelled:
            if occurrence_id not in own_dates:
                raise _item_422(index, "occurrence_id", "that date isn't part of this gathering")

    # The quantity is the batch's item count (CK-51b): a photograph is 1,
    # whatever it declared. The declared sizes are signed into the PUTs
    # below and read by nothing here. The caller's account decides how
    # much a refusal says (CK-51b.1; narrowed at CK-65): the keeper reads
    # their own allowance and room; everyone else that the space is full
    # and how many photos the batch is — nothing more.
    await _enforce_limits(db, gathering, len(body.items), caller_account_id=ctx.person.account_id)

    rows = [
        Media(
            gathering_id=gathering.id,
            occurrence_id=item.occurrence_id,
            uploader_person_id=ctx.person.id,
            upload_content_type=item.content_type,
            upload_size_bytes=item.size_bytes,
            # The display name of the upload (0018) — stored, never used
            # for the key below, which is a function of the row id alone.
            filename=item.filename,
            # The rung, stated (0016: no default). uploaded_at stays NULL
            # until confirm (0017).
            status=MediaStatus.PENDING_UPLOAD,
            # The host's gate, untouched by anything in this router.
            publication_state=PublicationState.PENDING,
        )
        for item in body.items
    ]
    db.add_all(rows)
    # Flush for the ids: the quarantine key is derived from them.
    await db.flush()

    upload = _upload_client()
    intents = []
    for row in rows:
        presigned = presign_upload(
            upload,
            key=quarantine_key(row.id),
            content_length=row.upload_size_bytes,
            content_type=row.upload_content_type,
        )
        # DO NOT LOG `presigned.url` — a bearer credential for one write into
        # the bucket that holds unprocessed photographs, carrying the upload
        # Access Key ID and a valid signature (record §9). The response body
        # is the only place it goes.
        intents.append(
            {
                "media": _media_body(row),
                "upload": {
                    "url": presigned.url,
                    "method": presigned.method,
                    "headers": presigned.headers,
                    "expires_in": presigned.expires_in,
                },
            }
        )
    # Commit AFTER presigning: a presign failure (misconfiguration) leaves no
    # row behind, and the batch is atomic either way.
    await db.commit()
    return {"intents": intents}


@router.post("/media/{media_id}/confirm")
async def confirm_upload(
    media_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """The client saying "done" is not evidence. HEAD the quarantine key and
    require the object present at exactly the declared size; only then move
    `pending_upload → uploaded`, stamping uploaded_at and available_at. A
    missing object, a size mismatch, or a row not in pending_upload is a
    refusal that changes nothing — a 409 with a stable code (the CK-30
    marker precedent), so a second confirm is refused rather than absorbed.
    Nothing else moves: `uploaded` means claimable by the worker, and
    publication_state stays pending (record §5)."""
    row = await db.get(Media, media_id)
    if row is None or row.uploader_person_id != ctx.person.id:
        raise _media_not_found()
    if row.status != MediaStatus.PENDING_UPLOAD:
        raise HTTPException(
            409,
            detail={
                "code": NOT_PENDING,
                "message": "this upload has already been confirmed",
            },
        )
    key = quarantine_key(row.id)
    # The store answering with something other than present/absent (or not
    # answering) is the 503, raised inside (one body for both confirm steps).
    found = await _head_or_unavailable(key)
    if found is None:
        raise HTTPException(
            409,
            detail={
                "code": OBJECT_MISSING,
                "message": "the upload hasn't arrived — send the photo to the upload URL first",
            },
        )
    size, _content_type = found
    if size != row.upload_size_bytes:
        # R2 refuses a body whose length differs from the signed
        # Content-Length, so this is the belt on top of those braces: a row
        # is never marked uploaded against an object of another size.
        raise HTTPException(
            409,
            detail={
                "code": SIZE_MISMATCH,
                "message": "the uploaded photo isn't the size that was declared — upload it again",
            },
        )
    now = datetime.now(timezone.utc)
    row.status = MediaStatus.UPLOADED
    row.uploaded_at = now
    # Claimable from now (record §6.2: the claim predicate is
    # `available_at <= now()`); the worker moves it along the backoff
    # ladder on a transient failure.
    row.available_at = now
    await db.commit()
    return _media_body(row)


# --- reading back (CK-37) ----------------------------------------------------


def _moderates(account_id: UUID):
    """WHO MAY READ THE GATHERING'S BIN, RESTORE FROM IT, AND SEND SOMEONE
    ELSE'S PUBLISHED PHOTOGRAPH TO IT, as one SQL criterion against the
    joined `Gathering` (CK-66; two-bins record §1.3): THE HOST OR A
    CO-HOST — `api/gatherings.py::administers_gathering`, the SQL
    `may_administer`, since CK-68. Until then this read the host column
    alone and promised that co-hosts would widen HERE and nowhere else;
    they did. This expression gates the bin's read (`_visible_media`'s
    gathering-bin branch, and so `/url` and the `removed=true` view), the
    restore (`_restorable_row`) and the takedown (`_may_send_to_bin`).
    EMPTYING never reads it: `destroy` stays behind `_may_destroy` (the
    host, or the uploader for their own — co-hosts §4 as amended by
    two-bins: a co-host may bin and restore, never empty or delete
    permanently), so this criterion gates nothing irreversible. A NULL
    `host_account_id` (the claimable state) matches nobody on the host
    half; a co-host row on a hostless gathering still matches (co-hosts
    §7, provisionally)."""
    return administers_gathering(account_id)


def _in_gathering_bin():
    """A row that is IN THE GATHERING'S BIN, by shape alone (two-bins
    record §1.3; CK-66): `removed`, with a RECORDED remover who is someone
    other than the uploader — a moderation removal or a decline. A
    self-removal has remover = uploader (the personal bin); a NULL remover
    is NO recorded remover, nobody's bin. `IS DISTINCT FROM`, never `!=`:
    a guest upload has a NULL `uploader_person_id`, and `removed_by !=
    NULL` is NULL, which would silently drop the guest's removed
    photograph out of the host's bin. WHO may look at such a row is
    `_moderates`' question, asked beside this in `_visible_media`; this
    expression only says WHICH bin the row is in, so `list_media` can
    show the bin view (visibility AND this) and keep the default list
    clean (visibility AND NOT this) without a second spelling of the
    criterion."""
    return and_(
        Media.publication_state == PublicationState.REMOVED,
        Media.removed_by_person_id.is_not(None),
        Media.removed_by_person_id.is_distinct_from(Media.uploader_person_id),
    )


def _visible_media(ctx: AuthContext, now: datetime):
    """WHO MAY SEE THIS PHOTOGRAPH — the decision record's rule as ONE SQL
    criterion over `Media` joined to its `Gathering` (the join is the
    caller's; `Gathering.host_account_id` is read here). Used by both read
    endpoints, so the list and the per-object read can never disagree, and
    evaluated in the database rather than in the response layer, so a row
    the caller may not see is never even fetched.

    Three cases, and only `live` is the gathering's read audience:
      - `live`    → host, accepted invitee, or SHARED WITH (CK-77: a
                    `shared_with` row in `gathering_member_places` — the
                    memory tier, the participation record §4; as EXISTS
                    subqueries, list_gatherings' shape). NEVER THE KEEPER
                    (CK-77 — keeping lets no one in; from CK-49b to CK-77
                    `keeping.keeps_gathering` stood here) and never a
                    `left_out` row, which no read path opts into.
      - `pending` → the UPLOADER or the HOST, and nobody else. A keeper is
                    not an approver; an invitation is visibility of the
                    gathering, not of unreviewed media. A `failed` row is
                    `pending` too and is the UPLOADER's ALONE — the second
                    `status` term, (2) below (CK-71).
      - `removed` → the bin of whoever removed it, within REMOVED_BIN of
                    `removed_at` (CK-63; the gathering's bin readable
                    since CK-66 — two-bins record §1–§3). Two branches:
                    (a) THE UPLOADER, when the remover is the caller —
                    their own bin; (b) THE HOST OR A CO-HOST
                    (`_moderates` — the SQL `may_administer` since CK-68,
                    the one place they widened), when the remover is
                    RECORDED and is someone OTHER than the uploader —
                    the gathering's bin (`_in_gathering_bin`, which
                    spells why it is `IS DISTINCT FROM` and never `!=`).
                    The consequences, each intended: the uploader of a
                    host-removed photograph still sees NOTHING — (b) is
                    the host's alone, and §2 of the record forbids the
                    uploader a way back to a moderation removal; a row
                    with a NULL remover (removed before 0026) is visible
                    to NOBODY, the host included — conservative on
                    purpose, because a self-removal and a decline cannot
                    be told apart after the fact and showing a declined
                    photograph to its uploader is the harm the record
                    exists to prevent; a host who removes THEIR OWN
                    photograph is its uploader and its remover, so it
                    stays in their own bin and never appears in the
                    gathering's; an uploader still cannot reach a
                    photograph the host removed (`_removable_row` and
                    `_restorable_row` read through this criterion), while
                    the host can now OPEN a gathering-bin photograph (to
                    decide), RESTORE it, and DESTROY it — emptying, one
                    photograph at a time. A removed row with no
                    `removed_at` is malformed and is visible to nobody
                    (the strict direction).

    TWO THINGS HERE CONSULT `status`, AND ONLY TWO — each because the
    publication-state branches above cannot carry it.

    (1) A ROW IN DESTRUCTION IS VISIBLE TO NOBODY (CK-54), whatever its
    publication state. The
    bin record §7.2 kept a destroyed photograph's `media` row — and until
    CK-108 its filename, its caption and its tags, which the mark now
    clears (database-schema decision 56). The row is still kept, with its
    provenance, and it must be UNREACHABLE BY ANY LIST, SEARCH OR SURFACE;
    that record says it "follows from the row leaving `ready`". It does
    not follow on its own — every branch above turns on
    `publication_state`, so a destroyed `live` row would go on being
    listed. So the exclusion is written here, in the one criterion both
    read endpoints (and the words patch, and the review acts) apply, rather
    than left to each of them to remember. It is also what makes a destroy
    IMMEDIATE from the caller's side: the moment the marking statement
    commits, the photograph is gone from every surface, before a single
    byte has been deleted.

    (2) A `failed` ROW IS VISIBLE TO ITS UPLOADER ALONE (CK-71; pipeline
    record §6.5: "failure belongs to the uploader"). A dead-lettered row
    stays `pending` — no dead-letter path touches `publication_state` — so
    without this term the `pending` branch would show it to the host, who
    can do nothing with it: there is no photograph to review, nothing to
    publish or decline, and the only act a failed row admits (dismiss, the
    end of this module) is the uploader's. Until CK-71 the host read every
    guest's failure beside a "Try again" that opened the host's own picker
    — an artifact of a failed row staying `pending`, never a decision. A
    host's OWN failed row is still theirs, because they are its uploader.
    A guest upload's failed row (no uploader person) is visible to nobody;
    the guest flow is unbuilt, and that is recorded rather than decided.

    Nothing else consults `status`: a `pending_upload` row is as visible to
    its uploader as a `ready` one — the list shows the rung; the URL
    endpoint refuses to mint for anything but `ready` separately."""
    account_id = ctx.person.account_id
    person_id = ctx.person.id
    # The host column alone — NOT `_moderates`: `live` admits the read
    # audience (a co-host is in it by construction, as an accepted
    # invitee), and `pending` is RESERVED (below).
    hosts = Gathering.host_account_id == account_id
    is_uploader = Media.uploader_person_id == person_id
    invited = exists(
        select(GatheringInvitation.id).where(
            GatheringInvitation.person_id == person_id,
            GatheringInvitation.gathering_id == Media.gathering_id,
        )
    )
    # The memory tier's own term (CK-77): a `shared_with` place row — the
    # photographs reach the shared-with, nothing else does. `left_out` is
    # deliberately not a term anywhere.
    shared_with = exists(
        select(GatheringMemberPlace.gathering_id).where(
            GatheringMemberPlace.person_id == person_id,
            GatheringMemberPlace.gathering_id == Media.gathering_id,
            GatheringMemberPlace.place == MemberPlace.SHARED_WITH,
        )
    )
    return and_(
        Media.status.notin_(DESTRUCTION_STATUSES),
        # (2) in the docstring (CK-71): a failed row is the uploader's
        # alone. `is_uploader` is NULL for a guest upload (no uploader
        # person), so such a failed row is visible to nobody.
        or_(Media.status != MediaStatus.FAILED, is_uploader),
        or_(
            and_(
                Media.publication_state == PublicationState.LIVE,
                or_(hosts, invited, shared_with),
            ),
            # RESERVED (CK-68; co-hosts §4; who-may-see §2): the uploader
            # and THE HOST. Never `_moderates` here — a co-host is not an
            # approver, and seeing what the host has not decided on is the
            # approver's half of the consent gate. Do not widen. (A `failed`
            # row is `pending` too; the status term above keeps it from the
            # host — CK-71.)
            and_(Media.publication_state == PublicationState.PENDING, or_(is_uploader, hosts)),
            and_(
                Media.publication_state == PublicationState.REMOVED,
                Media.removed_at.is_not(None),
                Media.removed_at > now - REMOVED_BIN,
                or_(
                    # (a) Your bin (CK-63): your own upload, removed by
                    # YOU. A NULL remover fails this on purpose.
                    and_(is_uploader, Media.removed_by_person_id == person_id),
                    # (b) The gathering's bin (CK-66): the host — or a
                    # co-host, since CK-68 — where someone other than the
                    # uploader removed it — a moderation removal or a
                    # decline. `_in_gathering_bin`
                    # carries the IS DISTINCT FROM (a guest upload has a
                    # NULL uploader) and the IS NOT NULL (a pre-0026 row
                    # is in nobody's bin).
                    and_(_moderates(account_id), _in_gathering_bin()),
                ),
            ),
        ),
    )


def _tags_of_row():
    """A photograph's tags as ONE correlated scalar subquery — an array,
    ordered case-insensitively then exactly (tags are a set; the response
    order is deterministic and not the order they were typed), empty when
    there are none. In the list's select list so the list stays ONE
    statement however many photographs or tags it carries (the CK-20
    statement-count discipline; pinned)."""
    return (
        select(
            func.coalesce(
                array_agg(aggregate_order_by(MediaTag.tag, func.lower(MediaTag.tag), MediaTag.tag)),
                literal_column("ARRAY[]::text[]"),
            )
        )
        .where(MediaTag.media_id == Media.id)
        .correlate(Media)
        .scalar_subquery()
    )


def _contains(column, term: str):
    # Case-insensitive substring, the term taken LITERALLY: `%`, `_` and
    # the escape character are escaped so "100%" matches "100%" and not
    # "100 anything". Never a regex — a person's search box is not a query
    # language.
    escaped = term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return column.ilike(f"%{escaped}%", escape="\\")


def _matches(term: str):
    """The search criterion (CK-39): caption, file name, or any tag. ANDed
    with `_visible_media` by the caller — it narrows the visible set and
    can never widen it (the module docstring; pinned)."""
    return or_(
        _contains(Media.caption, term),
        _contains(Media.filename, term),
        exists(
            select(MediaTag.id).where(MediaTag.media_id == Media.id, _contains(MediaTag.tag, term))
        ),
    )


def _list_item(row: Media, display_name: Optional[str], tags: list[str], ctx: AuthContext) -> dict:
    # The media body plus who uploaded it (a display name, never an email,
    # never a person id — the RSVP roster's rule), whether it is the
    # caller's own, the bin clock when it is in the bin, and the tags
    # (CK-39). `last_error` is deliberately absent: it is operator terms
    # (record §6.5 — copy names the outcome, never the file), and
    # `status: "failed"` is the fact.
    body = _media_body(row)
    body["uploader_display_name"] = display_name if display_name is not None else row.guest_name
    body["is_own"] = row.uploader_person_id == ctx.person.id
    body["removed_at"] = row.removed_at.isoformat() if row.removed_at is not None else None
    body["tags"] = list(tags)
    return body


@router.get("/gatherings/{gathering_id}/media")
async def list_media(
    gathering_id: UUID,
    q: Optional[Text] = Query(default=None, max_length=MAX_SEARCH_LENGTH),
    awaiting_review: bool = Query(default=False),
    removed: bool = Query(default=False),
    # Served before the current terms are accepted (CK-112): the terms
    # screen reads a gathering's photos to download them.
    ctx: AuthContext = Depends(get_auth_context_before_terms),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """The photographs of this gathering THE CALLER MAY SEE — filtered by
    `_visible_media` in the query, newest first. The gathering itself must
    be readable in THE MEMORY TIER (`_gathering_for_memory`, CK-77: the
    host, a co-host, an invitee, or a member shared with it — a stranger, a
    left-out member and a keeper by keeping draw the gathering 404); within
    it, a caller who is neither the host nor an uploader sees exactly the
    `live` rows — a member only shared with sees those and nothing else,
    which is the memory view's whole content. Every rung appears
    (`pending_upload` through `failed`) with its state; no URL is in this
    body — one is minted per object, per layer, on request.

    `q` (CK-39) narrows that set — and only narrows it: the search
    criterion is ANDed with the audience rule in the same WHERE, so a term
    that matches a photograph the caller may not see returns nothing, the
    same nothing a term matching no photograph returns. A blank or absent
    `q` is not a search.

    `awaiting_review=true` (CK-43) is the host's queue — the `ready` +
    `pending` rows, and a filter on `_visible_media` in the same WHERE like
    `q`, never a second criterion beside it. HOST-ONLY — a co-host is a
    non-host here (reserved, CK-68): a non-host draws
    the media 404 (never an empty list — an empty list would say there is
    a queue and it is empty, a fact only the host holds). Composes with
    `q`.

    `removed=true` (CK-66) is the GATHERING'S BIN — the rows someone other
    than the uploader removed (`_in_gathering_bin`), a filter on
    `_visible_media` exactly like the queue's, composing with `q`. The
    organisers alone — the host, and a co-host since CK-68 — can see such
    rows, so for anyone else the view is an EMPTY
    LIST, never a refusal — deliberately not the queue's 404: nothing in
    the answer confirms the bin exists, and no host test is written here
    at all (the criterion composed with visibility IS the host test). THE
    DEFAULT LIST EXCLUDES gathering-bin rows in the same breath, so the
    host's ordinary list never mixes removed photographs in with live
    ones; the uploader's own personal-bin rows keep appearing in the
    default list exactly as before (CK-64's surface depends on that). The
    two flags together are a 422: a photograph cannot be awaiting review
    and in the bin at once, and a combined view would have to invent
    which criterion wins."""
    gathering, _view = await _gathering_for_memory(db, ctx, gathering_id)
    if removed and awaiting_review:
        raise _field_422(
            "removed",
            "the bin and the review queue are separate views — ask for one at a time",
            where="query",
        )
    now = datetime.now(timezone.utc)
    criteria = [Media.gathering_id == gathering.id, _visible_media(ctx, now)]
    if awaiting_review:
        if not is_host(gathering, ctx):
            raise _media_not_found()
        criteria.append(_awaiting_review())
    if removed:
        criteria.append(_in_gathering_bin())
    else:
        # The gathering's bin is a VIEW, not a mixture: its rows stay out
        # of the default list (and, vacuously, out of the queue — a
        # removed row is never `pending`). Personal-bin rows are not "in
        # the gathering's bin" and are untouched by this.
        criteria.append(not_(_in_gathering_bin()))
    term = q.strip() if q else ""
    if term:
        criteria.append(_matches(term))
    rows = (
        await db.execute(
            select(Media, Person.display_name, _tags_of_row())
            .join(Gathering, Gathering.id == Media.gathering_id)
            # Outer: a guest upload (a later phase) has no person row.
            .outerjoin(Person, Person.id == Media.uploader_person_id)
            .where(*criteria)
            .order_by(Media.created_at.desc(), Media.id)
        )
    ).all()
    return {"media": [_list_item(row, display_name, tags, ctx) for row, display_name, tags in rows]}


@router.get("/groups/{group_id}/media")
async def list_group_media(
    group_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """A GROUP'S PHOTOGRAPHS IN SECTIONS (CK-88.1a; the merge record §3 item
    8, its second half): for each gathering of the group (`owning_group_id`)
    holding a published photograph the caller can see, its id, how many
    such photographs it holds, and the newest GROUP_MEDIA_PREVIEW of them —
    what the group page draws, in one request, where reading every
    gathering's list would fetch every row of every gathering. When a
    photograph is opened, the page reads that gathering's own list.

    WHO: the group's read audience first (`_group_for_read` — a member or
    the admin; everyone else draws the group's 404, byte-identical to a
    missing group). Then THE ONE RULE — `_visible_media`, ANDed with
    `ready`, `live` and the group in the same WHERE, never a second
    criterion beside it (the `q` and queue rule): a member left out of a
    gathering, its keeper by keeping and anyone else outside its memory tier
    learn nothing of it here — no section, no count — and a waiting
    photograph, either bin, a failed or in-flight row and one in
    destruction are in no section, whoever may see them in the gathering's
    own list.

    WHAT: `{"sections": [{"gathering_id", "published_count", "media"}]}`.
    No gathering field but the id — the page joins to `GET
    /groups/{id}/gatherings`, which decides what each caller may read about
    a gathering — and no section for a gathering with nothing to show. Each
    item is `_list_item` with `_tags_of_row()`, so it equals the item `GET
    /gatherings/{id}/media` answers the same caller. The photographs run in
    the list's order (`created_at` descending, then `id`); the sections by
    their newest photograph, most recent first, ties by `gathering_id`.
    `published_count` counts the published photographs the caller can see,
    all of them — NEVER `gatherings.photo_count`, the keeper's charge, which
    counts every stored photograph, a waiting one and a binned one included:
    read here, it would tell every member about photographs they cannot see.
    So binning a published photograph lowers this count and leaves the charge
    where it was.

    ONE STATEMENT after the group's read, however many sections (the CK-20
    discipline; pinned): the inner select numbers, counts and dates the
    visible rows per gathering with window functions, and the outer select
    takes the first GROUP_MEDIA_PREVIEW of each with the uploader's name
    and the tags — so the tags are read for the photographs shown alone. No
    URL: a thumbnail is minted per photograph through `GET /media/{id}/url`,
    as on the gathering's page."""
    group = await _group_for_read(db, ctx, group_id)
    now = datetime.now(timezone.utc)
    visible = (
        select(
            Media.id.label("media_id"),
            Media.gathering_id.label("gathering_id"),
            func.row_number()
            .over(partition_by=Media.gathering_id, order_by=(Media.created_at.desc(), Media.id))
            .label("position"),
            func.count().over(partition_by=Media.gathering_id).label("published_count"),
            func.max(Media.created_at).over(partition_by=Media.gathering_id).label("newest_at"),
        )
        .join(Gathering, Gathering.id == Media.gathering_id)
        .where(
            Gathering.owning_group_id == group.id,
            Media.status == MediaStatus.READY,
            Media.publication_state == PublicationState.LIVE,
            _visible_media(ctx, now),
        )
        .subquery()
    )
    rows = (
        await db.execute(
            select(Media, Person.display_name, _tags_of_row(), visible.c.published_count)
            .join(visible, visible.c.media_id == Media.id)
            # Outer: a guest upload (a later phase) has no person row.
            .outerjoin(Person, Person.id == Media.uploader_person_id)
            .where(visible.c.position <= GROUP_MEDIA_PREVIEW)
            .order_by(visible.c.newest_at.desc(), visible.c.gathering_id, visible.c.position)
        )
    ).all()
    sections: list[dict] = []
    for row, display_name, tags, published_count in rows:
        gathering_id = str(row.gathering_id)
        if not sections or sections[-1]["gathering_id"] != gathering_id:
            sections.append({"gathering_id": gathering_id, "published_count": published_count, "media": []})
        sections[-1]["media"].append(_list_item(row, display_name, tags, ctx))
    return {"sections": sections}


@router.get("/media/{media_id}/url")
async def read_url(
    media_id: UUID,
    layer: MediaLayer,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """A presigned GET for ONE layer of ONE photograph, issued only to a
    caller `_visible_media` admits. The order of refusals is the point:
    visibility first (404, byte-identical to a missing id — a photograph's
    existence is not public information), then the layer (422: `archival`
    is never served for viewing — only as a download, CK-110), then the rung (409 `not_ready`: the caller may see
    the row, and there is no object yet — or ever, for `failed`)."""
    now = datetime.now(timezone.utc)
    row = (
        await db.execute(
            select(Media)
            .join(Gathering, Gathering.id == Media.gathering_id)
            .where(Media.id == media_id, _visible_media(ctx, now))
        )
    ).scalar_one_or_none()
    if row is None:
        raise _media_not_found()
    if layer not in SERVABLE_LAYERS:
        raise _field_422("layer", ARCHIVAL_NOT_SERVED, where="query")
    if row.status != MediaStatus.READY:
        raise HTTPException(
            409,
            detail={
                "code": NOT_READY,
                "status": row.status.value,
                "message": "this photo isn't ready to view yet"
                if row.status != MediaStatus.FAILED
                else "this photo couldn't be processed, so there is nothing to view",
            },
        )
    derivative = await db.scalar(
        select(MediaDerivative).where(
            MediaDerivative.media_id == row.id, MediaDerivative.layer == layer
        )
    )
    if derivative is None:
        # The publish transaction writes all three rows with `ready` in one
        # commit and the verifier asserts it; a ready row without its layer
        # is an integrity failure, not a client error.
        raise RuntimeError(f"media {row.id} is ready with no {layer.value} derivative row")
    presigned = presign_read(_serve_client(), key=derivative.storage_key)
    # DO NOT LOG `presigned.url` — a bearer credential for one read of one
    # published object, carrying the serve Access Key ID and a valid
    # signature (record §9). The response body is the only place it goes.
    return {
        "media_id": str(row.id),
        "layer": layer.value,
        "content_type": derivative.content_type,
        "size_bytes": derivative.size_bytes,
        "url": presigned.url,
        "method": presigned.method,
        "expires_in": presigned.expires_in,
    }


# --- downloading the full-size copy (CK-110) ---------------------------------


class MediaDownloadsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # min/max on the list: an empty request and an over-long one are both
    # field-level 422s at ["body", "media_ids"] from the model itself.
    media_ids: list[UUID] = Field(min_length=1, max_length=MAX_DOWNLOAD_BATCH)


@router.post("/gatherings/{gathering_id}/media/downloads")
async def download_media(
    gathering_id: UUID,
    body: MediaDownloadsIn,
    # Served before the current terms are accepted (CK-112): the terms
    # screen's Download your photos.
    ctx: AuthContext = Depends(get_auth_context_before_terms),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """One presigned GET of each listed photograph's ARCHIVAL layer — the
    full-size copy, served only here and only as a download (CK-110; the
    version 7 drafts' Download). WHOEVER CAN SEE A PHOTO CAN DOWNLOAD IT:
    the gathering is read on the memory tier (its 404 for anyone else), and
    each id must be a `ready` photograph OF THIS GATHERING that
    `_visible_media` admits, in the same WHERE, never beside it — published
    photographs for their audience, a waiting one for its uploader and the
    host, a binned one for whoever holds that bin. Refused WHOLE on the first
    entry that fails, the publish batch's shape: one code, `not_found`, for a
    missing id, someone else's, another gathering's or one not `ready`, so the
    request confirms nothing; a repeat refused at its second entry.

    THEN THE LIMIT, and only then, so a refusal above records nothing: a
    request that would pass the person's hour is a 429 `too_many_downloads`
    and nothing is minted (services/download_limit.py, in memory alone).

    The answer is the items in the request's order. NEVER LOGGED: this module
    has no logger, and no URL, key or id reaches a record (pinned with the
    root at DEBUG); the response body is the only place a URL goes."""
    gathering, _view = await _gathering_for_memory(db, ctx, gathering_id)
    seen: set[UUID] = set()
    for index, media_id in enumerate(body.media_ids):
        if media_id in seen:
            raise _batch_item_422(index, "that photo is listed twice", "duplicate")
        seen.add(media_id)
    now = datetime.now(timezone.utc)
    derivatives = {
        derivative.media_id: derivative
        for derivative in (
            await db.execute(
                select(MediaDerivative)
                .join(Media, Media.id == MediaDerivative.media_id)
                .join(Gathering, Gathering.id == Media.gathering_id)
                .where(
                    Media.gathering_id == gathering.id,
                    Media.id.in_(body.media_ids),
                    Media.status == MediaStatus.READY,
                    MediaDerivative.layer == MediaLayer.ARCHIVAL,
                    _visible_media(ctx, now),
                )
            )
        ).scalars()
    }
    for index, media_id in enumerate(body.media_ids):
        if media_id not in derivatives:
            # One message for "no such row", "not this gathering's", "not
            # visible to you" and "not ready" — the request confirms nothing.
            raise _batch_item_422(index, "no such photograph", "not_found")
    if not download_limit.store.take(ctx.person.id, len(body.media_ids)):
        raise HTTPException(
            429,
            detail={
                "code": TOO_MANY_DOWNLOADS,
                "message": "you've downloaded a lot of photos in the last hour — try again in a little while",
            },
        )
    serve = _serve_client()
    items = []
    for media_id in body.media_ids:
        derivative = derivatives[media_id]
        presigned = presign_read(serve, key=derivative.storage_key)
        # DO NOT LOG `presigned.url` — a bearer credential for one read of the
        # full-size copy (record §9). The response body is its only place.
        items.append(
            {
                "media_id": str(media_id),
                "url": presigned.url,
                "content_type": derivative.content_type,
                "size_bytes": derivative.size_bytes,
                "expires_in": presigned.expires_in,
            }
        )
    return {"items": items}


# --- words on a photograph (CK-39) ------------------------------------------


class MediaPatch(BaseModel):
    """Merge patch (CK-22) over the two things an uploader may say about
    their own photograph. `caption`: absent leaves it alone, explicit null
    clears it, a blank is refused. `tags`: a list that REPLACES the set —
    never appends — and is never null (the empty list is how every tag is
    removed; a null on a list would be a second spelling of that). The
    patchable surface is these two ONLY: `filename` is a fact about the
    upload, fixed at intent, and everything else on the row belongs to the
    machine or to the host."""

    model_config = ConfigDict(extra="forbid")

    caption: Optional[Text] = None
    tags: Optional[list[TagText]] = None

    @field_validator("caption")
    @classmethod
    def _caption(cls, value: Optional[str]) -> Optional[str]:
        # Runs only when the field is present, so this None is an explicit
        # null — the clear request, passed through. A blank stays rejected
        # inside _clean_caption.
        return None if value is None else _clean_caption(value)

    @field_validator("tags")
    @classmethod
    def _tags(cls, value: Optional[list[str]]) -> list[str]:
        if value is None:
            raise ValueError("tags cannot be null — send an empty list to remove every tag")
        if len(value) > MAX_TAGS_PER_MEDIA:
            raise ValueError(f"a photo can carry up to {MAX_TAGS_PER_MEDIA} tags")
        return value

    @model_validator(mode="after")
    def _something_to_patch(self) -> "MediaPatch":
        # Presence, not value: {"caption": null} has an all-None value set
        # and is a real patch (it clears the caption).
        if not self.model_fields_set:
            raise ValueError("nothing to update — provide caption and/or tags")
        return self


def _distinct_tags(tags: list[str]) -> list[str]:
    """The same tag twice on one photograph is refused — and `Tommy` and
    `tommy` are the same tag (case is preserved as typed; equality is
    case-insensitive, the way the search is). App-layer so the 422 lands
    on the entry that repeats, not on the list. The UNIQUE on
    (media_id, tag) beneath it is an exact-match constraint, not a backstop
    a request reaches: two saves at once take turns on the photograph's row
    (patch_media's lock, CK-77.2), so a replacement never meets it — before
    CK-77.2 a race did, as a 500."""
    seen: set[str] = set()
    for index, tag in enumerate(tags):
        key = tag.lower()
        if key in seen:
            raise HTTPException(
                422,
                detail=[
                    {
                        "loc": ["body", "tags", index],
                        "msg": "that tag is already on this photo",
                        "type": "value_error",
                    }
                ],
            )
        seen.add(key)
    return tags


async def _tags_for(db: AsyncSession, media_id: UUID) -> list[str]:
    return list(
        await db.scalars(
            select(MediaTag.tag)
            .where(MediaTag.media_id == media_id)
            .order_by(func.lower(MediaTag.tag), MediaTag.tag)
        )
    )


@router.patch("/media/{media_id}")
async def patch_media(
    media_id: UUID,
    body: MediaPatch,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Caption and tags — THE UPLOADER'S, AND NOT THE HOST'S (the module
    docstring: moderation is removal, and re-captioning someone else's
    photograph is a different power). The row must be visible to the
    caller under the read rule AND theirs: anyone else, the host included,
    draws the media 404 identical to a missing id. Nothing else on the row
    moves — not `status`, not `publication_state`, not `filename`. Two saves
    at once take turns on the row (CK-77.2): the second waits, then replaces
    the first's whole list with its own — one list, the last writer's."""
    now = datetime.now(timezone.utc)
    row = (
        await db.execute(
            select(Media)
            .join(Gathering, Gathering.id == Media.gathering_id)
            .where(
                Media.id == media_id,
                _visible_media(ctx, now),
                Media.uploader_person_id == ctx.person.id,
            )
            # LOCKED FOR THE SAVE (CK-77.2; `_review_row`'s shape). The tag
            # write below is a wholesale replacement — delete, then insert —
            # which is not atomic under READ COMMITTED: two saves at once
            # each delete only what they can see and insert beside each
            # other, so an identical list met the UNIQUE as a 500, two
            # different lists left their union, and `Tommy` beside `tommy`
            # left the case twin the verifier forbids. No ON CONFLICT makes a
            # replacement atomic; the two saves must take turns on the
            # photograph's row, and the second then replaces the first's
            # whole list with its own. (The companions' replacement is
            # serialised by the RSVP row's own UPDATE, which always runs
            # first; this save has no such write unless the caption changes.)
            .with_for_update(of=Media)
        )
    ).scalar_one_or_none()
    if row is None:
        raise _media_not_found()
    # Merge patch (CK-22): a field applies iff it was PRESENT in the body.
    provided = body.model_fields_set
    if "caption" in provided:
        # An explicit null lands here as None and writes NULL — never "".
        row.caption = body.caption
    if "tags" in provided:
        tags = _distinct_tags(body.tags)
        # Wholesale replacement: the list IS the value (the companions
        # shape). The Core delete executes immediately, before the inserts
        # flush, so the unique never sees this save's old and new rows
        # together — and under the row lock above it never sees another
        # save's rows either: the two take turns (CK-77.2).
        await db.execute(delete(MediaTag).where(MediaTag.media_id == row.id))
        for tag in tags:
            db.add(MediaTag(media_id=row.id, tag=tag, added_by_person_id=ctx.person.id))
    await db.commit()
    return {**_media_body(row), "tags": await _tags_for(db, row.id)}


# --- the host's review (CK-43) -----------------------------------------------
# decisions/2026-09-13-the-hosts-review.md. The gated branch of the
# publication ladder, given its surface: the queue, publish, decline. Every
# rule above the fold: THE HOST ALONE; a `ready` row that is `pending`;
# decline IS `removed`; guarded updates; quota untouched; the router still
# logs nothing.


# `is_host` — the one actor of the review — is api/gatherings.py's since
# CK-68: ONE definition of the reserved set's question, imported above.
# `host_account_id` NULL (the claimable state) means nobody — a hostless
# gathering has no queue and no acts, which is the same fact the ladder
# resolves it open on (nobody could ever approve). A co-host is not it.


def _awaiting_review():
    """The queue's criterion — what the host has to decide on: processed
    (`ready`, so a URL exists and the host can look) and not yet decided
    (`pending`). ANDed with `_visible_media` by the caller, like `q`."""
    return and_(
        Media.status == MediaStatus.READY,
        Media.publication_state == PublicationState.PENDING,
    )


def _review_refusal(row: Media, *, publish: bool) -> Optional[dict]:
    """Why this row cannot be published (or declined) right now, as the
    stable-code detail of a 409 — or None when it can. The order says
    which fact wins when two apply: the publication state first (a `live`
    or `removed` row is a decision already made, whatever its rung), then
    the rung (nothing to publish, nothing to look at)."""
    state = row.publication_state
    if state == PublicationState.LIVE:
        return {
            "code": ALREADY_LIVE if publish else NOT_PENDING,
            "publication_state": state.value,
            "status": row.status.value,
            "message": "this photo is already published"
            if publish
            else "this photo is already published — to take it down, remove it",
        }
    if state == PublicationState.REMOVED:
        # A takedown is never undone by a queue action — the worker's rule
        # (`live` only over `pending`), applied to the host's hand.
        return {
            "code": NOT_PENDING,
            "publication_state": state.value,
            "status": row.status.value,
            "message": "this photo has been removed and can't be published"
            if publish
            else "this photo has already been removed",
        }
    if row.status != MediaStatus.READY:
        return {
            "code": NOT_READY,
            "publication_state": state.value,
            "status": row.status.value,
            "message": "this photo couldn't be processed, so there is nothing to publish"
            if row.status == MediaStatus.FAILED
            else "this photo isn't ready yet",
        }
    return None


async def _review_row(db: AsyncSession, ctx: AuthContext, media_id: UUID, now: datetime) -> Media:
    """The row an act may touch: visible to the caller under the read rule
    AND in a gathering the caller HOSTS — anyone else, the uploader on
    their own photograph, a keeper and a co-host (CK-68: reserved)
    included, draws the media 404 byte-identical to a missing id
    (404-not-403). Locked for the act."""
    row = (
        await db.execute(
            select(Media)
            .join(Gathering, Gathering.id == Media.gathering_id)
            .where(
                Media.id == media_id,
                _visible_media(ctx, now),
                Gathering.host_account_id.is_not(None),
                Gathering.host_account_id == ctx.person.account_id,
            )
            .with_for_update(of=Media)
        )
    ).scalar_one_or_none()
    if row is None:
        raise _media_not_found()
    return row


def _review_guard():
    # The guarded update's predicate (the worker's `_settle` precedent): a
    # row that moved since the caller read it changes nothing.
    return and_(
        Media.status == MediaStatus.READY,
        Media.publication_state == PublicationState.PENDING,
    )


async def _act(db: AsyncSession, row: Media, *, publish: bool, **values) -> None:
    """Refuse with the row's current state, or apply the guarded update.
    Under the row lock the guard cannot lose a race; it stays in the WHERE
    anyway, because the discipline is the predicate, not the lock — and a
    lost race, were one possible, would read back as a refusal, never a
    500."""
    refusal = _review_refusal(row, publish=publish)
    if refusal is not None:
        raise HTTPException(409, detail=refusal)
    result = await db.execute(
        update(Media)
        .where(Media.id == row.id, _review_guard())
        .values(**values)
        .execution_options(synchronize_session=False)
    )
    if result.rowcount != 1:
        await db.rollback()
        raise HTTPException(
            409,
            detail={
                "code": NOT_PENDING,
                "message": "this photo changed while you were deciding — reload and try again",
            },
        )
    await db.commit()
    await db.refresh(row)


@router.post("/media/{media_id}/publish")
async def publish_media(
    media_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """THE HOST PUBLISHES A PHOTOGRAPH: `ready` + `pending` → `live`,
    stamping `published_at` and `published_by_person_id` (0020). One
    column moves; no byte moves (`total_bytes` moved at `ready`). Refusals,
    in order: 404 for anyone who is not this gathering's host (or for a row
    the caller may not see); 409 `already_live` (nothing changes, the stamp
    is not re-written); 409 `not_pending` for a `removed` row the host can
    see (their own — a takedown is never undone); 409 `not_ready` carrying
    the rung for anything not yet processed, `failed` included."""
    now = datetime.now(timezone.utc)
    row = await _review_row(db, ctx, media_id, now)
    await _act(
        db,
        row,
        publish=True,
        publication_state=PublicationState.LIVE,
        published_at=now,
        published_by_person_id=ctx.person.id,
    )
    return _media_body(row)


@router.post("/media/{media_id}/decline")
async def decline_media(
    media_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """THE HOST DECLINES A PHOTOGRAPH: `ready` + `pending` → `removed`,
    stamping `removed_at` AND `removed_by_person_id` (the host's id — CK-63)
    in the same guarded statement — the queue's bottom, and it is the state
    that already exists. WHOSE BIN: the GATHERING's (two-bins record §3) —
    a decline is moderation, so the uploader does NOT see the photograph
    again (until CK-63 they kept it in their view for REMOVED_BIN, which
    let a declined photograph be seen by the person it was declined from),
    and nothing is destroyed — the layers stay, the row stays `ready`, the
    photograph goes on counting. THE HOST reads it in the gathering's bin
    (CK-66, `removed=true` on the list) and can put it back — a host
    restore is the host approving, so it goes `live` — or destroy it;
    until CK-66 that bin had no reader. NOT a general removal: a
    `live` row is refused (409 `not_pending` carrying `live`) — the
    takedown is `remove` (CK-54). `published_at` is untouched (a declined
    photograph was never published; that NULL is what tells a declined row
    from a taken-down one)."""
    now = datetime.now(timezone.utc)
    row = await _review_row(db, ctx, media_id, now)
    await _act(
        db,
        row,
        publish=False,
        publication_state=PublicationState.REMOVED,
        removed_at=now,
        # Who removed it, in the SAME statement as when (CK-63). The host's
        # id here puts the row in the gathering's bin, not the uploader's.
        removed_by_person_id=ctx.person.id,
    )
    return _media_body(row)


class MediaPublishBatchIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # min/max on the list: an empty batch and an over-long one are both
    # field-level 422s at ["body", "media_ids"] from the model itself.
    media_ids: list[UUID] = Field(min_length=1, max_length=MAX_PUBLISH_PER_REQUEST)


def _batch_item_422(index: int, message: str, code: str) -> HTTPException:
    # An item-level error landing on the offending entry (the intent
    # batch's shape, so the frontend renders it from the one mapper) —
    # carrying the code the single act would have drawn, so the frontend
    # can switch on it rather than on the wording.
    return HTTPException(
        422,
        detail=[
            {
                "loc": ["body", "media_ids", index],
                "msg": message,
                "type": "value_error",
                "code": code,
            }
        ],
    )


@router.post("/gatherings/{gathering_id}/media/publish")
async def publish_media_batch(
    gathering_id: UUID,
    body: MediaPublishBatchIn,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """One-tap bulk approve (roadmap §3): the host publishes up to fifty of
    this gathering's photographs in ONE transaction, refused WHOLE on any
    bad item and leaving nothing changed (the CK-34 batch precedent — a
    partial success no caller can interpret is worse than a refusal). Every
    refusal is an item-level 422 on the entry that provoked it, carrying
    the code the single act would have drawn; a missing id, another
    gathering's id, and an id the caller may not act on all read "no such
    photograph" — byte-identical, so the batch confirms nothing. The
    gathering must be the caller's to host (404 otherwise — the invited
    tier's loader first, then `is_host`; a member only shared with is
    outside both); the rows are
    locked for the check-and-update, so two sessions racing one queue
    cannot both stamp a row, and every row in a batch carries the same
    `published_at`."""
    gathering = await _gathering_for_invited(db, ctx, gathering_id)
    if not is_host(gathering, ctx):
        raise _media_not_found()
    now = datetime.now(timezone.utc)
    seen: set[UUID] = set()
    for index, media_id in enumerate(body.media_ids):
        if media_id in seen:
            raise _batch_item_422(index, "that photo is listed twice", NOT_PENDING)
        seen.add(media_id)
    rows = {
        row.id: row
        for row in (
            await db.execute(
                select(Media)
                .join(Gathering, Gathering.id == Media.gathering_id)
                .where(
                    Media.gathering_id == gathering.id,
                    Media.id.in_(body.media_ids),
                    _visible_media(ctx, now),
                )
                .with_for_update(of=Media)
            )
        ).scalars()
    }
    for index, media_id in enumerate(body.media_ids):
        row = rows.get(media_id)
        if row is None:
            # One message for "no such row", "not this gathering's", and
            # "not visible to you" — the batch confirms nothing.
            raise _batch_item_422(index, "no such photograph", "not_found")
        refusal = _review_refusal(row, publish=True)
        if refusal is not None:
            raise _batch_item_422(index, refusal["message"], refusal["code"])
    result = await db.execute(
        update(Media)
        .where(Media.id.in_(body.media_ids), _review_guard())
        .values(
            publication_state=PublicationState.LIVE,
            published_at=now,
            published_by_person_id=ctx.person.id,
        )
        .execution_options(synchronize_session=False)
    )
    if result.rowcount != len(body.media_ids):
        # Unreachable under the locks; kept so a surprise reads as a
        # refusal and never as a partial publish.
        await db.rollback()
        raise HTTPException(
            409,
            detail={
                "code": NOT_PENDING,
                "message": "a photo changed while you were deciding — reload and try again",
            },
        )
    await db.commit()
    for row in rows.values():
        await db.refresh(row)
    return {"media": [_media_body(rows[media_id]) for media_id in body.media_ids]}


# --- removal and destruction (CK-54) -----------------------------------------
# decisions/2026-09-20-the-bin-counts-and-empties.md §6, §7.1, §7.2. The two
# removal paths, and the first code in this product that destroys a
# photograph's stored bytes.
#
# TWO ENDPOINTS, NOT ONE FLAG. `permanent: true` on a single endpoint would
# mean one client bug — a stale default, a mistyped key, a form that posts
# twice — permanently destroys what should have gone to the bin, and there
# is no restore. Two paths make the irreversible one unreachable by
# accident, and it costs one route.
#
# THIS IS ALSO THE TAKEDOWN OF A PUBLISHED PHOTOGRAPH, arriving here rather
# than in a phase of its own: `remove` and `destroy` both act on a `live`
# row, which `decline` has always refused (409 `not_pending`, and it still
# does — decline is the REVIEW's bottom, for a photograph nobody has
# published, and it is unchanged by this phase). media-pipeline.md §11's
# takedown item is closed by these two, not by a third act.
#
#   remove   `ready` + (`live` | `pending`) → `removed`, stamping
#            `removed_at` and — since CK-63 — `removed_by_person_id` with
#            the caller's id, in the same statement. Destroys nothing: the
#            three layers stay, the row stays `ready`, the photograph goes
#            on counting against the keeper's allowance (bin record §3 — we
#            are still storing it), and it sits in the REMOVER's bin for
#            REMOVED_BIN: the uploader's own when the uploader removed it,
#            the gathering's when the host did (two-bins record §3).
#   restore  `ready` + `removed` → `live` or `pending`, THE GATE DECIDING
#            (CK-63, below the two paths): the uploader alone, on a row
#            they removed themselves, within REMOVED_BIN. Clears both
#            removal columns; moves no count.
#   destroy  `ready`, ANY publication state → `destroying`, and in ONE
#            statement the gathering's `photo_count` and `total_bytes` drop
#            together. Immediate, irreversible, and it reaches a `removed`
#            row as well as a live one — which is what makes it the
#            per-photograph "empty the bin" the record's manual path
#            describes.
#
# WHO — TWO ANSWERS SINCE CK-68, because the two acts are on opposite
# sides of the reserved line (co-hosts §4 as amended by two-bins §4).
# `remove` — sending to the bin, the takedown: THE HOST, A CO-HOST, AND THE
# UPLOADER FOR THEIR OWN (`_may_send_to_bin`) — moderation is delegable,
# and it can be undone. `destroy` — permanent: THE HOST AND THE UPLOADER
# FOR THEIR OWN (`_may_destroy`), NEVER A CO-HOST — a co-host may bin and
# restore, never empty or delete permanently. Until CK-68 one Python
# check, `_may_remove`, served both acts; it is split into the two SQL
# criteria so that `remove` widened and `destroy` did not. And NOT THE
# KEEPER on either (bin record §7.1; the removal rule: ownership governs
# provenance and retrieval, not an exclusive delete right, and a keeper
# holds a REFERENCE, never a right to publish or destroy). A keeper who is
# neither draws the media 404 byte-identical to a missing id, and it is
# pinned.
# TWO BINS, AND THE AUDIENCE RULE DECIDES WHICH ONE A ROW IS IN (CK-63;
# until then this comment said "the bin is the UPLOADER's"): a removed row
# is in the bin of WHOEVER REMOVED IT, and `_visible_media`'s `removed`
# branch admits the uploader only when the remover is them, and the HOST
# where the remover is someone other than the uploader (CK-66). So a
# host-removed row is the HOST's to reach again — open, restore, destroy;
# destroying a gathering-bin row IS emptying that bin, one photograph at
# a time — and the UPLOADER's to reach never: from their side it is gone
# from the gathering (until CK-66 neither could reach it, because the
# gathering's bin had no reader). A host who bins their OWN photograph is
# its uploader and its remover, so it stays in their own bin — theirs to
# destroy or restore, and never in the gathering's bin view. A bulk
# "empty the gathering's bin" is deliberately not built.
#
# THE DECREMENT RIDES THE MARKING STATEMENT, and that is the whole reason
# the API marks rather than the worker. `photo_count` and `total_bytes`
# drop in ONE statement — the mirror of CK-51a's single-statement increment
# (services/ingest.py step 4), for the same reason: in one statement they
# cannot diverge, so the verifier's two assertions stay one fact checked
# twice. AND NO NEW INVARIANT IS CREATED: `photo_count` equals the count of
# `ready` rows stays true automatically, because the row leaves `ready` in
# the same transaction that decremented. A shape that needed a new
# invariant would be a shape with a new way to be wrong. THE STATEMENT ITSELF
# IS services/destruction.py::mark_for_destruction (extracted at CK-58,
# homed there at CK-59 so that this router never imports the worker's
# image stack) — one copy, called from here today and from the 30-day
# sweep at CK-59, so the second caller cannot re-type it and drift.
#
# THE BYTES GO LATER, AND THE ROW IS UNCOUNTED FIRST. Between the mark and
# the worker's delete the photograph is charged to nobody while its layers
# may still exist — bounded by the retry ladder, invisible to everyone, and
# legible through `last_error` if it ever sticks (services/ingest.py names
# it as this phase's residual failure mode). The other order — bytes first,
# count after — would charge a keeper for a photograph the product had
# already told them was gone.


def _may_send_to_bin(ctx: AuthContext):
    """WHO MAY SEND A PHOTOGRAPH TO THE BIN, as one SQL criterion against
    `Media` joined to its `Gathering`: the uploader of THIS photograph, or
    anyone who administers the gathering — the host or a co-host
    (`_moderates`, the SQL `may_administer`). The delegable side of the
    reserved line (CK-68): a takedown is moderation, and it can be put
    back. Never the keeper."""
    return or_(Media.uploader_person_id == ctx.person.id, _moderates(ctx.person.account_id))


def _may_destroy(ctx: AuthContext):
    """WHO MAY DESTROY A PHOTOGRAPH, as one SQL criterion: the uploader of
    THIS photograph, or THE HOST — the joined row's own column, so a NULL
    host matches nobody. NEVER A CO-HOST (CK-68; co-hosts §4 as amended by
    two-bins §4: a co-host may bin and restore, never empty or delete
    permanently), never the keeper. The reserved side of the line, and
    the one this split exists to keep narrow: `_moderates` is not read
    here, so widening it can never widen who destroys."""
    return or_(
        Media.uploader_person_id == ctx.person.id,
        Gathering.host_account_id == ctx.person.account_id,
    )


async def _removable_row(
    db: AsyncSession, ctx: AuthContext, media_id: UUID, now: datetime, *, may
) -> Media:
    """The row a removal or a destruction may touch: visible to the caller
    under the read rule AND admitted by `may` — the act's own criterion,
    `_may_send_to_bin` or `_may_destroy`, in the same WHERE, so the row a
    caller may not act on is never fetched and draws the media 404
    byte-identical to a missing id (404-not-403): a keeper, an accepted
    invitee, a stranger — and, on `destroy`, a co-host. Locked for the act.

    A row already in destruction is excluded by `_visible_media` itself, so
    a second destroy draws the same 404 as a missing id rather than a
    refusal: the photograph is gone, and "gone" is the honest answer."""
    row = (
        await db.execute(
            select(Media)
            .join(Gathering, Gathering.id == Media.gathering_id)
            .where(Media.id == media_id, _visible_media(ctx, now), may)
            .with_for_update(of=Media)
        )
    ).scalar_one_or_none()
    if row is None:
        raise _media_not_found()
    return row


def _removal_refusal(row: Media, *, destroy: bool) -> Optional[dict]:
    """Why this photograph cannot be removed or destroyed right now, as the
    stable-code detail of a 409 — or None when it can. Both acts need a
    `ready` row: only a `ready` row has stored layers, which is what
    `remove` promises to keep and `destroy` promises to take. An in-flight
    row would race the worker for the same id; a `failed` one has nothing
    stored at all and is not charged for anything."""
    if row.status != MediaStatus.READY:
        return {
            "code": NOT_READY,
            "publication_state": row.publication_state.value,
            "status": row.status.value,
            "message": "this photo couldn't be processed, so there is nothing stored to remove"
            if row.status == MediaStatus.FAILED
            else "this photo isn't ready yet",
        }
    if not destroy and row.publication_state == PublicationState.REMOVED:
        # Already in the bin — nothing to do, and saying so is better than
        # re-stamping `removed_at` and quietly restarting the window.
        return {
            "code": ALREADY_REMOVED,
            "publication_state": row.publication_state.value,
            "status": row.status.value,
            "message": "this photo is already in the bin",
        }
    return None


@router.post("/media/{media_id}/remove")
async def remove_media(
    media_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """SEND A PHOTOGRAPH TO THE BIN — `ready` + (`live` | `pending`) →
    `removed`, stamping `removed_at`. THE TAKEDOWN OF A PUBLISHED
    PHOTOGRAPH, which nothing has offered until now (`decline` is the
    review's act and refuses a `live` row, unchanged).

    NOTHING IS DESTROYED AND NOTHING IS FREED. The three layers stay in the
    bucket, the row stays `ready`, and the photograph goes on counting
    against the keeper's allowance — because it is still stored, which is
    bin record §3's whole argument and the reason no count moves here.

    WHOSE BIN IT LANDS IN IS WHO REMOVED IT (CK-63; two-bins record §3):
    `removed_by_person_id` is written here with the caller's id, in the
    same guarded statement as `removed_at`, never a second one. The
    uploader removing their own keeps it in THEIR bin for REMOVED_BIN —
    they alone see it, and `restore` puts it back. The host — or a co-host,
    since CK-68: taking a published photograph down is moderation, and
    delegable (co-hosts §4 as amended by two-bins) — removing someone
    else's sends it to the GATHERING's bin: the uploader does not
    see it again (until CK-63 they did — this docstring said "the uploader
    keeps it for REMOVED_BIN; nobody else sees it again", true only when
    the uploader removed it), and THE HOST reads it there (CK-66,
    `removed=true` on the list; until then that bin had no reader) — to
    put back, or to destroy.

    The host, a co-host, or the uploader for their own (`_may_send_to_bin`);
    everyone else draws the media 404 — a co-host on a `pending` row too,
    which they cannot see (reserved). 409 `not_ready` for a row with
    nothing stored, `already_removed` for one already binned.

    AND ANY COVER IT IS GOES (CK-83a): a gathering's or a group's cover
    that is this photograph is cleared in the same transaction
    (services/covers.py::clear_covers_of) — a photograph taken back must
    not live on as a cover, and a restore does not bring the cover back."""
    now = datetime.now(timezone.utc)
    row = await _removable_row(db, ctx, media_id, now, may=_may_send_to_bin(ctx))
    refusal = _removal_refusal(row, destroy=False)
    if refusal is not None:
        raise HTTPException(409, detail=refusal)
    result = await db.execute(
        update(Media)
        .where(
            Media.id == row.id,
            Media.status == MediaStatus.READY,
            Media.publication_state.in_((PublicationState.LIVE, PublicationState.PENDING)),
        )
        # When AND who, in one statement (CK-63). The two columns move
        # together or not at all — the verifier asserts a remover always
        # has a removed_at.
        .values(
            publication_state=PublicationState.REMOVED,
            removed_at=now,
            removed_by_person_id=ctx.person.id,
        )
        .execution_options(synchronize_session=False)
    )
    if result.rowcount != 1:
        await db.rollback()
        raise HTTPException(409, detail=_CHANGED_WHILE_DECIDING)
    # A COVER NEVER OUTLIVES ITS PHOTOGRAPH'S PUBLICATION (CK-83a; the merge
    # record §1.3): in this transaction, after the state change and only
    # because it took, every gathering or group whose cover this photograph
    # is goes back to no cover — cleared, never filtered at read time, so a
    # later restore does not bring it back. The row lock `_removable_row`
    # took is what makes it whole: a set of this photograph as a cover takes
    # the same row `FOR SHARE` first (api/covers.py), so it either committed
    # before this removal began — and this statement clears it — or it waits
    # and then reads the photograph removed.
    await covers.clear_covers_of(db, row.id)
    await db.commit()
    await db.refresh(row)
    return _media_body(row)


@router.post("/media/{media_id}/destroy")
async def destroy_media(
    media_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """DESTROY A PHOTOGRAPH PERMANENTLY — immediate, irreversible, and the
    first path in this product that ends with a photograph's bytes gone
    (bin record §7.1). `ready` in ANY publication state → `destroying`:
    published, waiting for review, or already in the bin, which is what
    makes this the per-photograph "empty the bin" as well as the permanent
    delete. There is no restore, by definition — `restore` (CK-63, below)
    reaches the bin and never a destruction. The remover recorded on a
    binned row is left as it was: a destroyed row keeps its provenance,
    and who removed it is part of that (two-bins §5).

    ONE STATEMENT DECREMENTS `photo_count` AND `total_bytes` — the mirror of
    the publish transaction's increment, and the reason the API marks and
    the worker destroys (see the section comment above). THE MARK AND THE
    DECREMENT ARE `services/destruction.py::mark_for_destruction` since CK-58 —
    one copy of the marking statement, extracted so that the 30-day sweep
    (CK-59) marks through the same statement rather than a second one it
    could drift from; this endpoint is its first caller and the sweep its
    second. The room is freed the moment this returns; the worker deletes
    the three published objects and commits `destroyed` within a poll.

    THE ROW SURVIVES, WITHOUT ITS WORDS (CK-108; database-schema decision
    56): uploader, gathering, timestamps; its filename and caption cleared
    and its tags deleted by the mark, so the answer here carries neither.
    It is unreachable from the moment this commits, because
    `_visible_media` excludes the destruction rungs.

    WHAT THIS DOES NOT REACH, so no copy may claim it does: a photograph
    already in a PRINTED BOOK (consent record §1's edge — the print file is
    a separate artifact with its own retention; revocation forbids a
    reprint, not the copy in someone's hands). The confirmation the
    frontend shows says "from CoveyKeep" for exactly that reason.

    The host, or the uploader for their own (`_may_destroy`) — never the
    keeper, who holds a reference and not a right to destroy, and NEVER A
    CO-HOST (CK-68 — reserved, co-hosts §4 as amended by two-bins §4: a
    co-host may bin and restore, never empty or delete permanently);
    everyone else draws the media 404, a co-host on a gathering-bin row
    they can read included. 409 `not_ready` for a row with nothing
    stored. Any cover the photograph is clears with the mark (CK-83a —
    inside `mark_for_destruction`, so the sweep clears through it too)."""
    now = datetime.now(timezone.utc)
    row = await _removable_row(db, ctx, media_id, now, may=_may_destroy(ctx))
    refusal = _removal_refusal(row, destroy=True)
    if refusal is not None:
        raise HTTPException(409, detail=refusal)
    # The mark and the decrement, in this transaction — ONE function,
    # services/destruction.py::mark_for_destruction (CK-58; moved there at
    # CK-59, off the worker's import graph), because it has two
    # callers: this endpoint, a person's choice, and the 30-day sweep
    # (CK-59), the clock. Its own `status = 'ready'` guard is the
    # CONCURRENCY guard — distinct from `_removal_refusal`'s policy check
    # above, which tests the same column for the 409 and its copy — and a
    # False here is the lost race: unreachable under the row lock, refused
    # rather than half-applied.
    if not await destruction.mark_for_destruction(db, row):
        await db.rollback()
        raise HTTPException(409, detail=_CHANGED_WHILE_DECIDING)
    await db.commit()
    await db.refresh(row)
    return _media_body(row)


# --- restore (CK-63; the host's, CK-66) --------------------------------------
# decisions/2026-09-27-two-bins.md §4. The way back from EACH bin, for the
# one person that bin belongs to. The uploader, on a photograph they
# removed themselves, within REMOVED_BIN — the gate decides where it goes.
# The host, on a gathering-bin row (CK-66) — `live`, whatever the gate
# says, because review is the host's and putting it back IS approving it.
# No count moves on either path.
#
# WHY RESTORE WAITED ON ATTRIBUTION, stated so nobody shortcuts it: without
# `removed_by_person_id` a restore endpoint would let an uploader restore a
# photograph the host declined — "I removed it" would become "I asked the
# host not to show it" in the other direction — which the record forbids
# outright (§2). A co-host's restore (CK-68) widened `_moderates` and lands
# on the gate's answer, not `live` (two-bins §4: only a restore by the host
# is the host's approval) — the third path below, the uploader's
# destination with the gathering-bin restorer condition.


async def _restorable_row(
    db: AsyncSession, ctx: AuthContext, media_id: UUID, now: datetime
) -> tuple[Media, Gathering]:
    """The row a restore may touch: visible to the caller under the read
    rule — which, for a `removed` row, already means their own removal or
    the gathering's bin they moderate, within REMOVED_BIN — AND the caller
    is its uploader or an organiser, the host or a co-host (`_moderates`;
    stated again rather than inferred from the branch: a `live` or
    `pending` row is visible to more people than those, and the 409s below
    must still be theirs alone to draw).
    Anyone else — a keeper, an accepted invitee, a stranger, and the
    uploader of a row the HOST removed — draws the media 404
    byte-identical to a missing id (404-not-403). A row past the window is
    a 404 too: the bin has closed. Locked for the act. Returns the
    gathering beside the row because the uploader's path resolves the gate
    from it."""
    found = (
        await db.execute(
            select(Media, Gathering)
            .join(Gathering, Gathering.id == Media.gathering_id)
            .where(
                Media.id == media_id,
                _visible_media(ctx, now),
                or_(
                    Media.uploader_person_id == ctx.person.id,
                    _moderates(ctx.person.account_id),
                ),
            )
            .with_for_update(of=Media)
        )
    ).first()
    if found is None:
        raise _media_not_found()
    media, gathering = found
    return media, gathering


def _restore_refusal(row: Media) -> Optional[dict]:
    """Why this photograph cannot be put back right now, as the stable-code
    detail of a 409 — or None when it can. The rung first (a `failed` row
    is visible to its uploader and the host, and has nothing stored to
    restore), then the state (`live` and `pending` are not in the bin). A
    `destroying` row never reaches here: `_visible_media` excludes it, so
    it draws the 404."""
    if row.status != MediaStatus.READY:
        return {
            "code": NOT_READY,
            "publication_state": row.publication_state.value,
            "status": row.status.value,
            "message": "this photo couldn't be processed, so there is nothing stored to put back"
            if row.status == MediaStatus.FAILED
            else "this photo isn't ready yet",
        }
    if row.publication_state != PublicationState.REMOVED:
        return {
            "code": NOT_REMOVED,
            "publication_state": row.publication_state.value,
            "status": row.status.value,
            "message": "this photo isn't in the bin, so there is nothing to put back",
        }
    return None


async def _gate_destination(db: AsyncSession, gathering: Gathering) -> dict:
    """Where a restore by someone OTHER than the host lands — the uploader's
    (CK-63) and the co-host's (CK-68) shared answer: the gate, resolved
    NOW — at restore time, never from what the row was before it was
    removed, never from a parameter (CK-41's rule applied to the second act
    that publishes). The gathering's own setting, the host account's kind
    and — since CK-76 — the home group's template (rung 3) are read exactly
    as the worker's publish step reads them, through the gatherings
    router's one facts read."""
    facts = await _home_facts(db, gathering)
    gate = publication.resolve_gathering(
        host_setting=gathering.requires_approval,
        host_kind=facts.host_kind,
        template_default=facts.template_default,
    )
    if gate.requires_approval:
        # Back to the host's queue, both stamps cleared: a pending row
        # carries no published_at (the verifier's invariant), and the
        # host's publish writes the pair again.
        return dict(
            publication_state=PublicationState.PENDING,
            published_at=None,
            published_by_person_id=None,
        )
    # Live again. An existing stamp is kept; a never-published row is
    # stamped now with a NULL publisher — the rule published it, the
    # worker's convention. `published_by_person_id` is not written: where
    # `published_at` was NULL the publisher already was (a publisher is
    # always dated — the verifier's other invariant).
    return dict(
        publication_state=PublicationState.LIVE,
        published_at=func.coalesce(Media.published_at, func.now()),
    )


@router.post("/media/{media_id}/restore")
async def restore_media(
    media_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """PUT A PHOTOGRAPH BACK FROM THE BIN — `ready` + `removed` → `live`
    or `pending`, clearing `removed_at` and `removed_by_person_id`
    (two-bins record §4). Three restorers, two bins: THE UPLOADER, on a
    photograph THEY removed, within REMOVED_BIN; THE HOST (CK-66), on a
    gathering-bin row — one someone other than the uploader removed; and
    A CO-HOST (CK-68), on a gathering-bin row, THROUGH THE GATE. Nobody
    else: a keeper, a stranger, and the uploader of a row the host or a
    co-host removed each draw the media 404 byte-identical to a missing
    id — the uploader still cannot restore a moderation removal (two-bins
    §2).

    THE UPLOADER'S RESTORE: WHERE IT GOES, THE GATE DECIDES — THE
    RESTORER DOES NOT, and no parameter may. The gathering's own setting,
    the host account's kind and — since CK-76 — the home group's template
    are read exactly as the worker's publish step reads them
    (services/ingest.py step 4), through `_gate_destination` and the
    gatherings router's `_home_facts` (named `_host_kind` until CK-76),
    and `publication.resolve_gathering` answers. GATED → `pending`: the
    photograph waits for the host again, in the queue, and BOTH
    publication stamps are cleared — "no pending row carries a
    published_at" is a verifier invariant, and the host's publish stamps
    the pair afresh. A restore never bypasses the host's review, even of
    a photograph that was published, removed and put back. OPEN → `live`:
    an existing `published_at` (and publisher) is kept — the photograph
    was published, and going to the bin and back does not re-date that; a
    never-published row (waiting when the host turned review off, then
    removed) is stamped with the transaction's now() and a NULL publisher
    — the rule published it, the worker's convention. Not "back to what
    it was": a photograph removed while `live` from a gathering that has
    since turned review on waits for the host.

    THE HOST'S RESTORE: `live`, WHATEVER THE GATE SAYS (two-bins §4 —
    only a restore by someone OTHER than the host passes back through the
    gate). Review is the host's, so the host putting a photograph back IS
    the host approving it; sending it to their own queue would hand them
    the same decision twice. The publication pair is kept whole where
    `published_at` is set — a rule-published row keeps its NULL publisher,
    which is a recorded fact ("the rule published this"), never an
    absence to fill in — and a never-published row (a DECLINED one, the
    case that matters) is stamped with the transaction's now() and THE
    HOST's person id, because a person published it, not the rule.

    THE CO-HOST'S RESTORE (CK-68): THE UPLOADER'S DESTINATION WITH THE
    GATHERING-BIN RESTORER CONDITION — the gate decides, at restore time,
    and a co-host is not an approver: gated → `pending`, back in the
    host's queue with both stamps cleared (the co-host who put it back can
    no longer see it until the host decides — `pending` is reserved);
    open → `live`, an existing stamp kept and a never-published row
    stamped now with a NULL publisher (the rule published it). Only the
    host's restore is the host's approval (two-bins §4), so a co-host's
    never bypasses the gate — even of a photograph the co-host removed
    themselves a moment earlier.

    NO COUNT MOVES, on any path. `photo_count` and `total_bytes` are
    untouched: a binned photograph was never uncounted (bin record §3 —
    it was still stored), so restoring cannot push an account over its
    allowance; the room it occupies is the room it always occupied.
    `account_bin_count` — which no route reads since CK-65 — drops by one
    because the row leaves `removed`, not because anything here counts.

    ONE GUARDED UPDATE on every path — `WHERE id AND status = 'ready' AND
    publication_state = 'removed'` AND whichever restorer condition
    applies: removed BY THIS CALLER (the uploader's), or removed by
    someone other than the uploader (the host's and the co-host's — the
    gathering-bin shape, `IS DISTINCT FROM` for the guest-upload case). A rowcount of 0
    is the lost race: the sweep may have marked the row `destroying`
    between the read and the write (the sweep's SELECT takes no lock; at
    the window's own instant both can select the row), or a second
    restore landed first. Rolled back and refused with the lost-race 409
    — never half-applied. Refusals before it: 404 (the rule), 409
    `not_ready` carrying the rung for a row with nothing stored, 409
    `not_removed` for a row not in the bin."""
    now = datetime.now(timezone.utc)
    row, gathering = await _restorable_row(db, ctx, media_id, now)
    refusal = _restore_refusal(row)
    if refusal is not None:
        raise HTTPException(409, detail=refusal)
    # Whose bin this row is in, and who the caller is, decide the path —
    # the same facts that admitted the caller: a visible `removed` row is
    # either the caller's own removal (uploader AND remover) or the
    # gathering's bin read by an organiser; the two cannot overlap, because
    # the gathering-bin shape requires the remover to differ from the
    # uploader. Three paths, ONE guarded UPDATE each.
    own_restore = (
        row.uploader_person_id == ctx.person.id
        and row.removed_by_person_id == ctx.person.id
    )
    gathering_bin = (
        Media.removed_by_person_id.is_not(None),
        Media.removed_by_person_id.is_distinct_from(Media.uploader_person_id),
    )
    if own_restore:
        # The uploader, from their own bin (CK-63): the gate decides.
        destination = await _gate_destination(db, gathering)
        restorer = (Media.removed_by_person_id == ctx.person.id,)
    elif is_host(gathering, ctx):
        # The host, from the gathering's bin (CK-66): live, the gate not
        # consulted — this act IS the approval the gate exists to get.
        # The pair moves together or not at all: where `published_at` is
        # set the publisher is left exactly as it was (NULL means the
        # rule published it — a fact, not a blank); where it is NULL the
        # publisher was too (the verifier's invariant), and both are
        # stamped — the date now, the publisher this host.
        destination = dict(
            publication_state=PublicationState.LIVE,
            published_at=func.coalesce(Media.published_at, func.now()),
            published_by_person_id=case(
                (Media.published_at.is_(None), ctx.person.id),
                else_=Media.published_by_person_id,
            ),
        )
        restorer = gathering_bin
    else:
        # A co-host, from the gathering's bin (CK-68): the gate decides, as
        # for the uploader — a co-host is not an approver, and only the
        # host's restore is the host's approval (two-bins §4). The
        # gathering-bin restorer condition, so the guard reaches exactly
        # the rows `_moderates` admitted.
        destination = await _gate_destination(db, gathering)
        restorer = gathering_bin
    result = await db.execute(
        update(Media)
        .where(
            Media.id == row.id,
            Media.status == MediaStatus.READY,
            Media.publication_state == PublicationState.REMOVED,
            *restorer,
        )
        # The destination and the two removal columns cleared, in ONE
        # statement: a remover never survives a restore (the verifier
        # asserts no live or pending row carries one).
        .values(**destination, removed_at=None, removed_by_person_id=None)
        .execution_options(synchronize_session=False)
    )
    if result.rowcount != 1:
        await db.rollback()
        raise HTTPException(409, detail=_CHANGED_WHILE_DECIDING)
    await db.commit()
    await db.refresh(row)
    return _media_body(row)


# --- dismiss (CK-71) -----------------------------------------------------------
# A photograph that cannot be kept says why (`failure_reason`, on every
# body — the worker writes it at the dead-letter, services/ingest.py), and
# its uploader can dismiss it. Pipeline record §6.5: FAILURE BELONGS TO THE
# UPLOADER — made true in `_visible_media` (a failed row is the uploader's
# alone) and here (the one act a failed row admits is theirs).
#
# DISMISS IS A HARD DELETE, AND THE REASONS ARE STATED SO NOBODY ADDS A BIN
# TO IT. A failed row holds nothing: the quarantine original was deleted at
# the dead-letter (the 24-hour lifecycle rule backstops a delete that
# failed then), there are no derivative rows (the publish transaction never
# ran), and it was never counted (neither `ready` nor in flight — the
# reservation released at `failed`). What it does hold is the operator's
# record of the failure, which also lives in the worker's dead-letter
# WARNING line (the row id and `last_error`), and the person's own
# filename — and possibly tags written through PATCH — which they are
# asking to remove. So: no `dismissed_at`, no bin, no window, no reap, no
# count. `media_tags` and `media_derivatives` go by their CASCADE (a
# failed row has no derivatives; it may have tags).
#
# NO STORE CALL, and this router still imports neither `storage`'s delete
# for it nor `ingest` at all (the Gotcha: `ingest` pulls the image stack
# into the web process). Nothing revives, re-queues or reprocesses a failed
# row: a dismissed row is gone, and the person uploads again.


@router.post("/media/{media_id}/dismiss", status_code=204)
async def dismiss_media(
    media_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """DISMISS A PHOTOGRAPH THAT COULD NOT BE KEPT — the uploader's, on a
    `failed` row, and the row is DELETED. 204 with no body.

    Through `_visible_media` first, so anyone who cannot see the row draws
    the media 404 byte-identical to a missing id — and since CK-71's
    audience term only the uploader can see a failed row, so the host, a
    co-host, the keeper, an invitee and a stranger all draw it. A row that
    is not `failed` draws 409 `not_failed` carrying the rung: not
    `not_ready`, because that code means "wait", and a failed row is the
    opposite — nothing will ever arrive. ONE guarded DELETE, keyed on the
    row still being `failed` AND the caller being its uploader — the
    uploader condition is in the statement, not inferred from the audience,
    so nobody but the uploader can delete whatever the audience may later
    admit; a rowcount of 0 (a second dismiss, a race with another tab) is
    the 404, never a 500. Nothing is logged; no count moves — nothing
    counted the row."""
    now = datetime.now(timezone.utc)
    row = (
        await db.execute(
            select(Media)
            .join(Gathering, Gathering.id == Media.gathering_id)
            .where(Media.id == media_id, _visible_media(ctx, now))
            .with_for_update(of=Media)
        )
    ).scalar_one_or_none()
    if row is None:
        raise _media_not_found()
    if row.status != MediaStatus.FAILED:
        raise HTTPException(
            409,
            detail={
                "code": NOT_FAILED,
                "publication_state": row.publication_state.value,
                "status": row.status.value,
                "message": "this photo didn't fail, so there is nothing to dismiss",
            },
        )
    result = await db.execute(
        delete(Media)
        .where(
            Media.id == row.id,
            Media.status == MediaStatus.FAILED,
            Media.uploader_person_id == ctx.person.id,
        )
        .execution_options(synchronize_session=False)
    )
    if result.rowcount != 1:
        await db.rollback()
        raise _media_not_found()
    await db.commit()
    return Response(status_code=204)
