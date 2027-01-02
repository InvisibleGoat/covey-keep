# CoveyKeep — Repo Operational Guide

**Version:** 1.156.3
**Last Updated:** 2027-01-01
**Source:** the one-line list of every phase from CK-2 to CK-80 that stood here moved VERBATIM to `CLAUDE-history.md` at 1.88.0 (2026-10-28); each phase is named in its own changelog entry, here or there.
**Audience:** Any Claude session working in this repo.

**Changelog:**
- **1.156.3** (2027-01-01): CK-119.2 — **look first, then join, and a group's description** — Steven's words of 2027-01-01 (`83d1632`; Hub `api-reference.md` 1.68.0, `database-schema.md` 2.54.0 with migration 0048 and decision 65, `components.md` 1.79.0). A patch, so no entry moves. Every invitation link, a group's shared one included, opens Groups with a card (its picture, the group's description, who sent it), and nothing is accepted or asked without a press. **New:** migration 0048 (`groups.description`, `group_link_openings`), four routes under `/me/invitations`, `tests/test_look_first.py`. No environment variable; **the terms take version 12**, the drafts at Hub `e8a6f2d`. **1950 backend tests and 2476 frontend tests in 117 files; 28 of 29 mutations caught**, the other an equivalent (turning a link off ends it too). **A migration, so the verifier is owed on each deploy** (head 0048, 599).
- **1.156.2** (2027-01-01): CK-119.1 — **an invitation still waiting shows on Groups** — Steven's report and word of 2026-12-29 (`2ad6eab`; Hub `api-reference.md` 1.67.0, `components.md` 1.78.0). A patch, so no entry moves. A sign-in finished in another browser than the one that opened the invitation lost it; the person now finds it by their own address and presses Accept. **New:** `api/my_invitations.py`, `lib/myInvitations.ts`, `components/WaitingInvitations.tsx`, and a test file for each side; the two emailed acceptances' last half is one function each, called by both ways in. No migration, no environment variable, nothing stored; the terms stay at version 11. **1920 backend tests and 2479 frontend tests in 117 files.**
- **1.156.1** (2026-12-31): **Every session gets the latest from GitHub first**, at Steven's word of 2026-12-31: a new section, *First, get the latest from GitHub*, above *Keeping this file small*. The Hub's `CLAUDE.md` 2.30.0 carries the same rule. A patch, so no entry moves. No code changed.
- **1.156.0** (2026-12-28): Phase CK-119 — **alerts** — Steven's approval of 2026-12-26, Q1 place and who with a switch for the words, the design and the words as drafted (Hub `decisions/2026-12-26-alerts.md` 1.0.0, new; `api-reference.md` 1.66.0; `database-schema.md` 2.53.0, migration 0047 and decision 64; `components.md` 1.77.1; `deploy.md` 1.23.0; `media-pipeline.md` 1.39.0). Rule 1 moved the entry 1.153.3 to `CLAUDE-history.md`, which takes 1.38.0 and the version 10 terms bullet as it stood. **Three commits: the code (`cba7f1b`), the iPhone steps made to stand out and version 11's date (`fec2bab`), and this file, which waited for Steven's own word. One migration (head 0047, 592), one router of seven routes, three environment variables; the terms take version 11**, the drafts at Hub `bae717d`:
  - **new, backend:** `services/alerts.py` (the sender, the worker's), `alert_events.py`, `alert_devices.py`, `push.py`, `api/alerts.py`, `models/alert.py`, `alembic/versions/0047_alerts.py`, `scripts/make_alert_keys.py`; and three modules the API's own rules moved into, unchanged, so the worker asks them and copies none: `services/audience.py`, `chat_news.py`, `terms.py`;
  - **new, frontend:** `public/alerts-sw.js`, `lib/alerts.ts`, `lib/alertDevice.ts`, `components/AlertsCard.tsx`, `AlertsSection.tsx`, `HomeScreenSteps.tsx`, `AlertLanding.tsx`, `ChatMute.tsx`, `useChatMute.ts`;
  - **changed:** the acts that write an event (`api/chat.py`, `gatherings.py`, `group_links.py`, `media.py`, `services/ingest.py`), what ends a device (`api/auth.py`, `services/account_deletion.py`, `chat_reading.py`), `config.py`, `worker.py`, both blueprints, both terms pages;
  - **CK-118's rider:** three labels only a screen reader says read *something new* in place of *new messages*;
  - **untouched:** who can read or see anything, both locks (nothing new to install); `WORKING-ON-NOW.md`.

  **1898 backend tests** (1715 before) **and 2441 frontend tests in 115 files** (2389 in 112 before). **76 of 76 mutations caught**, 44 in the backend and 32 in the frontend, each by a named test. From a message to its first device 12.3 s at the middle and 13.5 at most with twenty photos processing, ten of them its deliberate wait. A real alert through Google's service, received and pressed in Chrome against a local API, and the screens at 375 and 1440 in both themes. **A migration, so the verifier is owed on each deploy; and each deploy's key pair is typed in BEFORE the push that reaches it** (the alerts bullet). Report: `D:\projects\temp\CK-119-report.md`.
- **1.155.0** (2026-12-26): Phase CK-118 — **a photo counts as new in the chat** — Steven's approval of 2026-12-26, the design and the words as drafted (Hub `decisions/2026-11-21-the-chat-who-reads-it-and-what-it-keeps.md` 1.11.0 §8, BUILT; `api-reference.md` 1.65.0; `components.md` 1.76.0; `database-schema.md` 2.52.1). Rule 1 moved the entry 1.153.2 to `CLAUDE-history.md`, which takes 1.37.0. **Two commits: the code (`f12cc54`), and this file, which auto mode held for Steven's own word. No migration (head 0046, 545), no route, no environment variable, no audience changed; the terms stay at version 10**, no sentence of either page made false:
  - **CK-117's fix-up, `ca7a180`, which had no entry:** a hidden gathering's link says *, a hidden gathering* only while it is hidden from someone (`hidden_now` on the item), and its photos' link stopped saying *New photos*, which this phase brings back where it is true;
  - **new:** `tests/test_chat_new_photos.py` (17), `routes/chat-new-photos.test.tsx`;
  - **changed:** `api/chat_photos.py` (what is new, the runs, a photo's place), `api/chat.py`, `services/chat_timeline.py`, and two docstrings on what a reading place holds; `lib/timeline.ts`, `lib/chat.ts`, `useChat.ts`, `useThreadScroll.ts`, `ChatView.tsx`;
  - **made faster on the way:** the rule that a gathering's message is read in the group's chat, asked once a gathering and no longer once an item; `GET /chats/new` runs in about half its time;
  - **untouched:** `_visible_media` and who a chat shows a photo to, both terms pages, both blueprints, both locks; `WORKING-ON-NOW.md`.

  **1715 backend tests** (1699 before) **and 2389 frontend tests in 112 files** (2354 in 111 before). **55 of 55 mutations caught**, 27 in the backend and 28 in the frontend, each by a named test. A browser pass against a local API at 375 and 1440 in both themes, a host's, a photos-only member's and a left-out member's chats side by side. Report: `D:\projects\temp\CK-118-report.md`.
- **1.154.0** (2026-12-26): Phase CK-117 — **the family chat is the timeline, and an emoji button** — Steven's approval of 2026-12-26, Q1 (a) and Q2 (a), the words as drafted (Hub `decisions/2026-12-22-topics-and-the-photo-calendar.md` 1.3.0 §1, `decisions/2026-11-21-the-chat-who-reads-it-and-what-it-keeps.md` 1.9.0 §14, `decisions/2026-10-04-a-groups-gathering-stays-in-the-group.md` 1.13.0 §4; `api-reference.md` 1.64.0; `database-schema.md` 2.52.0, migration 0046 and decision 63; `components.md` 1.75.0). Rule 1 moved the entries 1.153.1, 1.153.0, 1.152.0, 1.151.2 and 1.151.1 to `CLAUDE-history.md`, which takes 1.36.0. **Three commits: the emoji button (`6020c9c`), the timeline (`ddbc91c`), and this file, which auto mode held for Steven's own word. One migration; no route changed its audience; the terms stay at version 10**, both pages read whole against the design and no sentence made false:
  - **new:** `alembic/versions/0046_a_message_keeps_whether_its_gathering_was_hidden.py`, `services/chat_timeline.py`, `api/chat_photos.py`, `GET /groups/{id}/chat/photos` and `/gatherings/{id}/chat/photos`; `lib/timeline.ts`, `lib/emoji.ts`, `components/ChatPhotos.tsx`, `EmojiPanel.tsx`, `keyboard.ts`; `tests/test_chat_timeline.py` (45), `lib/timeline.test.ts`, `lib/emoji.test.ts`, `routes/chat-timeline.test.tsx`, `routes/chat-emoji.test.tsx`;
  - **changed:** `api/chat.py`; `api/gatherings.py` and `api/invitations.py` (when a gathering is shown again), `services/account_deletion.py`, `models/post.py`, `models/gathering.py`, `verify_schema.py` (head 0046, 545); `lib/chat.ts`, `useChat.ts`, `useThreadScroll.ts`, `ChatView.tsx`, `ChatEntry.tsx`, `routes/Chat.tsx`, `App.css`;
  - **a leak found before it was committed:** a subquery inside `GET /chats/new` that tied itself to the wrong gathering, so hiding any gathering changed other people's dots (the Gotcha it left);
  - **untouched:** `_visible_media`, who joins and how, both terms pages, both blueprints and every environment variable, both locks; `WORKING-ON-NOW.md`.

  **1699 backend tests** (1654 before) **and 2352 frontend tests in 111 files** (2270 in 107 before). **53 of 53 mutations caught**, 24 in the backend and 29 in the frontend, each by a named test; two were first missed, a photo's audience and a page mixed into a changed view, until a test was added or made to wait. A browser pass against a local API at 375 and 1440 in both themes, a host's, a guest's, a left-out member's and a photos-only member's chats side by side. **A migration, so the verifier is owed on each deploy**: head 0046, 545. Report: `D:\projects\temp\CK-117-report.md`.
- **1.153.4** (2026-12-26): CK-116.1's fourth commit — **the quail is denim** — at Steven's word of 2026-12-26. A patch, so no entry moves. The nine quail files in `public/` recoloured, their names, sizes and transparency as they were: `img/covey-keep-quail-640.webp`, `img/covey-keep-quail-head-192.webp`, the three favicons, `apple-touch-icon.png` and the manifest's three. No code changed. **A phone keeps the icon it saved**: CoveyKeep on a home screen may need removing and adding again. **2270 frontend tests in 107 files**, as before. The scripts: `D:\projects\temp\look-options\denim.py` and `denim_files.py`; the Hub keeps the teal originals in `covey-keep/assets/original`.
- *The 81 changelog entries that stood here — versions **1.153.3 down to 1.85.0** (2026-12-26 back to 2026-10-27), Phases CK-78 to CK-116, CK-113.1, CK-115.1 and CK-116.1's first three commits with CK-114's and CK-115's pushes, CK-105's and CK-115's fix-ups, CK-110's first, second and third, CK-111's, CK-112's and CK-113's, the seventh doc audit's first and fifth fix batches and the eighth's fourth — moved VERBATIM to `CLAUDE-history.md`, 1.122.0 to 1.85.0 at 1.126.0, 1.123.0 at 1.127.0, 1.124.0 at 1.128.0, 1.125.0 at 1.128.1, 1.126.0 at 1.129.0, 1.127.0 at 1.130.0, 1.128.0 at 1.131.0, 1.128.1 at 1.131.1, 1.129.0 at 1.132.0, 1.130.0 at 1.132.1, 1.131.0 at 1.133.0, 1.131.1 at 1.133.1, 1.132.0 at 1.134.0, 1.132.1 at 1.134.1, 1.133.0 at 1.135.0, 1.133.1 at 1.136.0, 1.134.0 at 1.137.0, 1.134.1 at 1.138.0, 1.135.0 at 1.139.0, 1.136.0 at 1.140.0, 1.137.0 at 1.141.0, 1.138.0 at 1.142.0, 1.139.0 at 1.143.0, 1.140.0 at 1.144.0, 1.141.0 at 1.145.0, 1.142.0 at 1.146.0, 1.143.0 at 1.147.0, 1.144.0 at 1.148.0, 1.145.0 and 1.146.0 at 1.149.0, 1.147.0 and 1.148.0 at 1.150.0, 1.148.1 at 1.151.0, 1.149.0, 1.149.1 and 1.150.0 at 1.152.0, 1.151.0 at 1.153.0, 1.151.1, 1.151.2, 1.152.0, 1.153.0 and 1.153.1 at 1.154.0, 1.153.2 at 1.155.0, and 1.153.3 at 1.156.0; nothing in them was rewritten.*
- *The 87 changelog entries that stood here — versions **1.84.0 down to 1.0.0** (2026-10-25 back to 2026-08-17) — moved VERBATIM to `CLAUDE-history.md` at 1.88.0 (2026-10-28); nothing in them was rewritten.*

---

## First, get the latest from GitHub

Some work reaches GitHub from outside this PC. At the start of every session, before reading or changing anything else, run `git fetch` and then `git status` here and in `D:\projects\Project-Hub` (skip a folder this machine does not have). In each one:

- **Nothing new on GitHub:** carry on, uncommitted edits or not.
- **Something new, and no uncommitted edits:** run `git pull --ff-only`, and read this file again if it changed.
- **Something new and uncommitted edits, or a fetch or pull that fails:** stop, and tell Steven in plain words what is new and what is unfinished. Never discard, overwrite, stash, merge or rebase work to get past it without Steven's word.

## Keeping this file small

This file is loaded into every Claude Code session in the code root. The sixth doc audit left it at 207,171 bytes (1.89.0, 2026-10-28), and twenty days later, at 1.124.0, it was 583,838, because nothing told a phase to keep it small (the seventh doc audit, Hub `covey-keep/audits/2026-11-17-doc-audit.md` §24; Steven's go of 2026-11-17). Four rules, the audit's 1, 5, 6 and 7, each one a phase follows without judgement:

1. **The changelog keeps its newest four entries.** The phase that adds an entry moves the oldest one VERBATIM to `CLAUDE-history.md`, as a section appended at its end, widens the newest pointer to name it, and bumps both files. The move is proved as 1.126.0's was: CK-53's six conditions against `git show HEAD:`. A kept line that cites a moved entry by number keeps the number; the entry is found in `CLAUDE-history.md`.
2. **A Deploys bullet is rewritten to the current state, never amended.** No *Restated at* chain and no parenthetical correcting the sentence before it; where the old bullet holds history worth keeping, it moves VERBATIM to `CLAUDE-history.md` first (the 1.89.0 and 1.91.0 method). A phase that makes another phase's bullet false rewrites that bullet in the same commit.
3. **A directory-map line says what the file is now**, in the present tense, with no phase number except on a migration, in about 160 characters at most. At 1.126.0, 51 lines written before this rule name a phase outside a migration (20,408 bytes) and 103 run past 160 characters; a phase that edits one of them writes it to the rule.
4. **The `npm run test` comment is a short list of areas, one line an area**; a phase adds a line, or none. The 39 paragraphs written before this rule (38,191 bytes, about one a phase) are not yet in it: condensing them is authoring Steven has not asked for.

`WORKING-ON-NOW.md`'s three rules — its changelog, its Queued next and its Active phase lead — are in the docs-root `CLAUDE.md`, under *`WORKING-ON-NOW.md` stays small*.

## Commands

### Frontend (`frontend/`)

```
npm install        # once, or after dependency changes
npm run dev        # dev server
npm run build      # type-check (tsc -b) + production build to dist/
npm run test       # vitest (jsdom) — brand pins (CK-14) + gathering surface (CK-17/CK-18)
                   # + the upload surface (CK-38: the four states, the HEIC fallback,
                   #   a video refused inline, no presigned URL outside its fetch)
                   # + the words (CK-40: the name precedence caption → filename → "Photo",
                   #   the caption's null-never-"", the WHOLE tag list on every save,
                   #   the search's debounced q and its way back)
                   # + the review surface (CK-43.1: the queue only for the host of a
                   #   gated gathering, publish and decline switching on the code, the
                   #   batch refusal on the row it names, and THE STRING both ways —
                   #   the waiting line where gated, CK-38's line where open)
                   # + the host's switch (CK-44: present for the host and absent for
                   #   a member, on sends exactly `true` and off an explicit null —
                   #   never false — with §5's statement verbatim on the off path
                   #   alone; THE STRAND pinned as fixed — review off with rows
                   #   waiting keeps the queue and both acts; the waiting sentence on
                   #   every ready+pending row, one predicate with the queue)
                   # + your own photographs (CK-64: the three acts on own ready
                   #   rows only — nothing on anyone else's, the host included —
                   #   Send to bin one click, Delete permanently's second step with
                   #   the record's sentence verbatim and Keep it, Put back's hint
                   #   by seat where gated, the days-left line with nothing about
                   #   the window's end, a refusal on its row from its code,
                   #   "Photo deleted.")
                   # + the host's side (CK-67: Remove from gathering only for
                   #   the host on others' live ready rows, the second step
                   #   with the exact sentence and Leave it inert, the
                   #   Removed view host-only loading removed=true and never
                   #   both flags, its own empty state, the host bin line
                   #   with the days left, Put back with the everyone-will-
                   #   see-it-again hint, the shared delete confirmation,
                   #   and the refusal line that now names Remove from
                   #   gathering)
                   # + co-hosts on the surface (CK-69: the role matrix on
                   #   the detail page — host, co-host, null — with the
                   #   account ids disagreeing on purpose, so caller_role
                   #   is proven to decide; a co-host's edit form with no
                   #   review switch and a save body that never carries the
                   #   override; Make co-host, "Co-host" beside the name,
                   #   Remove as co-host and Step down each behind a second
                   #   step, the four 422 codes and the 404 on the row they
                   #   name; a co-host's Photos in both gate states — the
                   #   sentences, the Removed view's line and hint, Delete
                   #   permanently on their own row and never on another's,
                   #   no review anywhere; the Removed view's own row; the
                   #   refusal naming the bin the act was on; RSVP as a
                   #   co-host; roleFlags gating closed on anything unknown)
                   # + a photograph that cannot be kept (CK-71: each
                   #   reason's line from both seats as literals, the
                   #   number from MAX_PHOTO_MEGAPIXELS, the controls per
                   #   reason — Choose a smaller copy / nothing / Try
                   #   again, Dismiss beside each — the uploader's only
                   #   and none on a non-own failed row; both retry labels
                   #   opening the picker; Dismiss posting once with no
                   #   body and the row leaving on the re-read, no
                   #   confirmation, no notice; a refusal from its code on
                   #   the row with Refresh the list; the ban — deleted,
                   #   corrupt, damaged, virus, error — on every line; the
                   #   device-side "This upload didn't finish." with Try
                   #   again alone)
                   # + the notice (CK-73.3: every load-bearing statement of
                   #   version 2 — the three copies and the deleted original,
                   #   location removed, the bin's 30 days, "a former member",
                   #   invitees' addresses cleared after a week, test-mode
                   #   plans — the NEGATION of version 1's photo sentence over
                   #   the whole rendered page, the brand rule on the source,
                   #   the checkbox mechanism, TOS_VERSION, 7 since CK-112)
                   # + your plan (CK-74: every state as literals — free, paid
                   #   and renewing with the day in the profile zone, paid and
                   #   ending with both sentences, a change scheduled, the
                   #   usage line's three forms and the bar capped; Upgrade
                   #   and Manage your plan posting once and following the
                   #   URL, which appears nowhere else; each refusal from its
                   #   code; the return page waiting, the 2 s / 10 s cadence
                   #   and the slow line under fake timers, polling stopped
                   #   on unmount, the cancelled return saying nothing;
                   #   Recommended on the free view only; the copy ban and
                   #   no Stripe id over every state; the Settings section
                   #   and its link alone when the read fails; the Get more
                   #   space link on keeper_space_full and on nothing else)
                   # + the catch-all (CK-75.1: the route table rendered at
                   #   /groups/invitations/accept#token=abc, /groups/join#token=abc
                   #   and a mistyped path, signed in and out — the location read
                   #   back exactly as it arrived, the screen's heading rendered,
                   #   Home and sign-in absent, no request made (red first against
                   #   the old catch-all, which read / and /home); a newer worker
                   #   taking control switching the copy in through the real
                   #   wiring; the copy as literals with invitation, token, safe
                   #   and lost banned; checkForUpdate once on mount, the ready
                   #   state arriving later; Reload calling the injected reload
                   #   once with no argument; the source scan — no hash, no
                   #   location.href, no storage, no fetch, no navigation; the
                   #   other routes still their own screens at their own paths;
                   #   and the provider — useRegisterSW in exactly one source
                   #   file, the notice with Reload and Not now, Not now returning
                   #   on the next check at the hour and on visibilitychange,
                   #   online-only, a failed check swallowed)
                   # + the account-deleted screen (CK-76.1: the deletion
                   #   through the real route table — RequireAuth in the
                   #   tree, the real AuthProvider over the real session
                   #   store — landing on /account-deleted with the heading
                   #   and only then signed out, red first at / with the
                   #   sign-in form; a direct visit, signed in or out,
                   #   clearing nothing; the copy as literals; a failed
                   #   deletion's line with nothing moved; the signal one
                   #   boolean naming nothing; no request after the delete)
                   # + your groups (CK-78: the way to the list above the
                   #   gatherings — Home's link until CK-82, the frame's tabs since;
                   #   the list in one request with the count and the
                   #   caller's role, the empty state as literals, a failed
                   #   read's Try again re-reading once per press; starting a
                   #   group with exactly {"name"} and no type control, the
                   #   422 on the field, a 201 landing on the page; the role
                   #   matrix — admin, co-admin, member — every row act where
                   #   the classification puts it and nowhere else; each
                   #   second step's first click posting nothing, its keep
                   #   button inert; Step down and Make admin re-rendering as
                   #   a member's; each refusal code on its row, nothing
                   #   re-read; leaving, the 409 in its card; one not-found
                   #   screen for a 404 on either read; no address and no id
                   #   in the markup; /groups/join reaching the catch-all's
                   #   screen until CK-79 and the join landing since)
                   # + joining (CK-79: the sign-in return through the real
                   #   route table and the real AuthProvider — signed out at
                   #   a gated page, parked without its fragment, and the
                   #   callback landing back there; nothing parked, Groups (Home
                   #   until CK-82); a CK-25 token, its screen; a hostile or
                   #   stale path, Groups; an old /home bookmark parked;
                   #   a sign-out and a 401 mid-page parking nothing; the
                   #   validator against every hostile shape; the link's
                   #   `{ expiresAt, share }` with no property holding the URL,
                   #   the device called inside the click, each share outcome's
                   #   line; Requests to join by seat, Approve's second step,
                   #   Decline in one click, each refusal on its row; Invite
                   #   people by seat and link state; the email form and
                   #   Waiting on; the two landings — the fragment consumed and
                   #   parked, no join request on opening, every outcome's
                   #   screen; no URL and no token in any markup)
                   # + gatherings in a group (CK-80: viewOf — only exactly
                   #   'full' is the full view; placesBody — everyone Invited
                   #   sends NEITHER list, pinned on the exact create body; the
                   #   group page's Gatherings section by view, New gathering
                   #   for every seat; the group form's Who it's for, the two
                   #   bulk buttons, the newcomer line, a list 422 on the row it
                   #   names; the photos-only view from a memory body — no When,
                   #   no RSVP, no Edit, no Invitations, no places, no upload, no
                   #   date, and one request; Who it's for by seat, one tap one
                   #   PUT, a co-host's row Invited alone, each refusal on its
                   #   row; the prompt once a date has started; a group
                   #   gathering's section with no email form; no membership id
                   #   in any markup)
                   # + the look (CK-81: every token in the light block is in
                   #   the dark block and the reverse, the accent, page, text
                   #   and honey at the mockup's values; no colour literal in
                   #   any stylesheet but the token file nor in any source;
                   #   honey only on .plan-card-recommended; data-theme="dark"
                   #   on index.html's <html> and no stylesheet asking the
                   #   device; the font file in public/fonts/ with its OFL
                   #   beside it; the focus outline and the reduced-motion
                   #   block; the sign-in heading still the product name with
                   #   every image decorative; the precache patterns; and in
                   #   plan.test.tsx the new lede, the old one absent)
                   # + the frame (CK-82: through the real route table, every
                   #   signed-in route carrying the frame and no frameless one,
                   #   one <main> a page, every nav labelled; the bottom bar's
                   #   tabs (four since CK-91) with the current one per
                   #   section; the drawer a modal dialog — focus in and kept,
                   #   Escape, the scrim and navigation closing it, focus back on
                   #   the button, the page behind stilled; the column from
                   #   900px under a stubbed matchMedia; the menu's groups in the
                   #   server's order, at most five gatherings coming up, soonest
                   #   first, none past or photos-only, the day in the profile's
                   #   zone, no chevron or pin, a failed read's Try again, the
                   #   re-read on navigation, the footer; You's words as
                   #   literals, Appearance writing covey-keep:theme and the
                   #   attribute at once, an unknown value light; the pre-paint
                   #   script executed against every stored value; /home and a
                   #   signed-in / landing on /groups; Settings on the one mapper
                   #   and EmailChangeResult's cancelled read)
                   # + the notice's version 3 (CK-83b: the whole card paragraph
                   #   by paragraph — version 2's every sentence unchanged and
                   #   in order, the covers paragraph after the photographs —
                   #   the paragraph sentence by sentence, TOS_VERSION === 3,
                   #   7 since CK-112)
                   # + covers on the surface (CK-84: the cover component — null
                   #   and absent the empty cover, a set cover fetched once at
                   #   its variant's layer into a blob: URL with alt="", the
                   #   ground alone while loading or failed, a 409 no_cover the
                   #   empty cover, a new set_at fetched again, no presigned URL
                   #   in any markup or second request; the cache — concurrent
                   #   asks one fetch, a menu re-read after a navigation
                   #   fetching no picture, a newer version revoking the older,
                   #   the session's end revoking every object URL; the cover
                   #   on every menu row, list row and both page cards, the
                   #   <h1> inside the card; Change cover by seat and its
                   #   aria-expanded; the upload under fake timers — the exact
                   #   intent body, the PUT, the confirm, the poll at
                   #   POLL_INTERVAL_MS, every line as a literal, the old cover
                   #   until ready, the polling stopped on unmount while the
                   #   confirm still goes out; Remove cover's step by source;
                   #   Use as cover and Use as the group's cover by seat and
                   #   only on a published photo; the covers' styles adding no
                   #   token)
                   # + the two lists (CK-85: Groups — the page head with
                   #   New group and no lede, the first group the featured
                   #   card and the rest under More groups in the server's
                   #   order, one link a card, Open group aria-hidden, the
                   #   count in people with the role only where held, the
                   #   empty covers; Your gatherings — the featured card the
                   #   soonest with its badge in the profile zone forced to
                   #   differ from the runner's, Coming up soonest first,
                   #   Past most recent first with a date in progress, four
                   #   then Show all in place, Photos you can see after Past
                   #   with no badge or date, an empty section's heading
                   #   absent, no Cards / Calendar switch; the menu's
                   #   Gatherings coming up the page's first five through
                   #   isComingUp; the card lines as literals; the featured
                   #   card at the web layer and a grid card at the
                   #   thumbnail layer; the page class on the two routes
                   #   alone — four since CK-86, five since CK-87; the lists' styles adding
                   #   no token)
                   # + a group's page and its People page (CK-86: the wide
                   #   cover card with the <h1> and the count inside; New
                   #   gathering and People, links for every seat; the
                   #   strip in the one rule's order, each card's one line
                   #   as literals, the badge on coming-up cards alone in
                   #   the profile zone, a photos-only card with no date or
                   #   badge, the thumbnail layer, its empty line and failed
                   #   read; none of the moved sections and nothing unbuilt;
                   #   no member read; the People page at its own route with
                   #   the group page's CK-78 and CK-79 pins moved whole,
                   #   the crumb and a rename following it, People, the
                   #   count and the role line, the five sections in order
                   #   by seat, its reads; Remove cover's step the card's
                   #   own; the New group heading; the styles adding no
                   #   token, the strip at every width)
                   # + a gathering's page (CK-87: the crumb by kind in both
                   #   views; the <h1>, the type and the decedent line inside
                   #   the wide card at the web layer; the badge on the
                   #   soonest date still ahead in the profile zone, none
                   #   once every date has started, none in the photos-only
                   #   view; no group line, no Back to your gatherings, no
                   #   Hosted by; Add photos for the invited tier —
                   #   ONE press clicking the file input synchronously,
                   #   focus to Upload, Upload through today's calls — and
                   #   Edit gathering for the
                   #   organisers over today's form; each date's chip as
                   #   literals and following a saved answer with one read of
                   #   the gathering; the place and the map on one line; the
                   #   row's order; the RSVP block beneath the row; the
                   #   photos-only view reading no date and no answer; the
                   #   order of the page by seat; a card's date and time kept
                   #   whole in a no-wrap element, the text unchanged;
                   #   listItemLine gone; the styles adding no token)
                   # + the empty cover at every width (CK-87.1: the wide
                   #   card's empty cover a row of its own — the badge and
                   #   the empty cover in .cover-lead, Change cover the
                   #   picture's last child and the same element across a
                   #   set and a clear, focus kept; with a cover set, no
                   #   lead; the 72px, 148px and 56px insets gone and the
                   #   grid and the wrapping row in their place, naming no
                   #   colour and adding no token; When's line naming its
                   #   weekday as literals — the same day, across midnight,
                   #   no end — in a zone forced to differ from the
                   #   runner's, on the page and in lib/datetime)
                   # + the cover cards at every width (CK-87.2: the words
                   #   over a set cover kept below Change cover, never on
                   #   an empty cover; the featured card's picture a least
                   #   height with its words in the flow, below its badge,
                   #   and its empty cover a row above them; a grid card's
                   #   quail sized to fit its 4:3 frame; an empty cover's
                   #   scrim on the words' own box in the three scrim
                   #   tokens; Co-admin and Admin in a no-wrap piece on the
                   #   featured card and a grid card, the text unchanged)
                   # + the featured card's link over its whole picture
                   #   (CK-87.3: with no cover the words' box static, so the
                   #   link's ::after takes the frame as its box; over a
                   #   cover the words' box still positioned, and no other
                   #   featured-card rule unpositions it; the link's ::after
                   #   and the badge's z-index and pointer-events unchanged)
                   # + a gathering's photos as a grid and the photo viewer
                   #   (CK-88: the section open on load in both views with
                   #   no toggle, the count from an unfiltered All read; the
                   #   All view's order by seat; the grid of published,
                   #   ready photos alone, each a button holding its
                   #   thumbnail and no control, 6 then 8 under a stubbed
                   #   matchMedia, See all in place with its focus and kept
                   #   through re-reads, every match with a search, no URL
                   #   minted for a tile not rendered; the viewer a modal
                   #   dialog portalled into the body, the root inert and
                   #   restored, focus to Close and back, the bar, the web
                   #   layer and never archival, Added by in a zone forced
                   #   to differ and no date in the photos-only view, the
                   #   arrows the stage's own and disabled at the ends, the
                   #   strip, the keys, Escape's three steps, full screen and
                   #   zoom, a click beside the photo doing nothing, one
                   #   history entry of exactly { photoViewer: true } — Back
                   #   closing it, Close popping it — the frame's scroll
                   #   unmoved, at most three web layers, all revoked, a
                   #   re-read keeping the photo by id; the acts by seat with
                   #   their steps, sentences, focus, refusals and landings;
                   #   a row's thumbnail opening its photo alone, and one that
                   #   can't be shown with its line and Retry beside its button,
                   #   no button inside a button; the styles
                   #   naming no colour and adding no token)
                   # + a group's photos in sections (CK-88.1b: through the
                   #   real route table — the head, the sum of published_count
                   #   and the server's order against dates and a strip that
                   #   differ; a section missing from the gatherings list not
                   #   drawn and not counted; a banner at the web layer once
                   #   where a cover is set, a plain head reading no picture
                   #   where none is, no quail and no No cover photo yet
                   #   anywhere; the banner's ground alone while held back and
                   #   on a 409; the count line as literals in a zone forced to
                   #   differ — past, coming up, in progress, no date,
                   #   photos-only, singular; 6 tiles, 8 under a stubbed
                   #   matchMedia, none minted before it is near; See all on
                   #   every section; no gathering list read on load and one
                   #   on a press; the total reading published_count until the
                   #   list lands, Next past the eighth, the photo kept by id,
                   #   waiting and binned rows out; a failed list read, the
                   #   photo gone, a late answer, another opening; no act for
                   #   anyone and no read of the group's seat; Added by with
                   #   no day in the photos-only view; one history entry of
                   #   exactly { photoViewer: true }; the empty line and the
                   #   failed read, Try again one request per press; no false
                   #   empty line between two groups; the page's reads, never
                   #   /members, no presigned URL in any markup; and the
                   #   arrival at #photos, in both views — every tile out, no
                   #   second See all, mints still bounded, one scroll after
                   #   the first read, focus on the heading, none on a close)
                   # + a page keeps its place (CK-88.2: through the real route
                   #   table with the real AuthProvider, on a stub scroller that
                   #   clamps to a settable height, window and column — Back and
                   #   Forward re-applied and held as a gated read lands, and
                   #   again when more lands above; a new page at the top of
                   #   both; the crumb, a tab and a menu row to the page just
                   #   left at the place, a page visited earlier at the top, the
                   #   same card straight after its crumb at the place in it; a
                   #   hash always arriving, Back to one neither scrolling nor
                   #   focusing with every tile out; the viewer writing nothing,
                   #   on a return too, and a link pressed from an entry it left
                   #   behind saved under the right key; wheel, touchstart,
                   #   pointerdown and keydown each stopping the re-apply, the
                   #   window under fake timers, a pathname change keeping the
                   #   target; moving on after a return, the hold closed by a
                   #   wheel or the window, saving where the person moved, by
                   #   history and by a link; a layout change at the top, and
                   #   crossing the breakpoint — the new scroller's place, the
                   #   hold ended; a path as its pathname and its search;
                   #   scrollRestoration
                   #   manual and put back; a sign-out's memory gone; Show all
                   #   and See all on a return and folded on a new visit, focus
                   #   not moved to the first revealed; focus by detail 0 and
                   #   detail 1, with preventScroll, the nearer of two links,
                   #   nothing stale, waiting for the place, cancelled by an act;
                   #   no markup moved)
                   # + Rail and panel (CK-89: exactly rail is Rail and panel,
                   #   anything else, a missing key or a throwing storage One
                   #   list, a write alone throwing held for the load, one module
                   #   naming the key; You's Menu layout first, the menu following
                   #   at once; One list unchanged but for its nav's name, with no
                   #   panel and no chevron; the panel read from the address
                   #   through Back and Forward, a gathering in a group that
                   #   group's, a standalone one Home's, a left group's Home's;
                   #   Home's panel's limits and empty headings; a group's panel's
                   #   back row, cover at the web layer, its chevron rows and
                   #   gatherings in the one rule's order, its words as literals;
                   #   no /members and no group gatherings read; the Home tile, a
                   #   tile and the back row keeping the drawer open and every
                   #   other press closing it, under StrictMode too, a modified
                   #   click leaving nothing stale and nothing in navigation
                   #   state; focus on the back row, on the Home tile, never
                   #   scrolling, and not stolen from the page on closing; Photos
                   #   arriving from another page, the same page and a second
                   #   press, once per key, never on a return or a viewer's close;
                   #   the strip in either layout; the gutter's rule on the
                   #   tabbar's pages alone; a focus ring kept inside its scroller)
                   # + the menu kept fresh (CK-89.1: after a rename, an approval
                   #   and a removal on a People page, and after a gathering's
                   #   save and a date added, edited or removed, the menu's rows
                   #   new with no page change, in both layouts and in the drawer;
                   #   the re-read the menu's two reads once, never /members nor
                   #   a group's gatherings; a refused act re-reading nothing; no
                   #   facts line on a group's panel, the count the People row's)
                   # + the calendar (CK-91: the tab, a group's calendar and the
                   #   Calendar view through the real route table, in a zone
                   #   forced to differ from the runner's — the month read once
                   #   from its first day to the next month's, a date on every day
                   #   it covers and not past an end at midnight, the covers and
                   #   chips, the day's label; one tab stop and the arrows; a press,
                   #   an arrow, Today and Previous and Next replacing the address,
                   #   Back landing on the same day; the day's list, its line, each
                   #   row's time line, the answer chip while ahead and the photo
                   #   count once over, Nothing on this day. only after the answer,
                   #   a late answer ignored, a failed read's Try again; a group's
                   #   calendar opening at its next date, Showing and Show all
                   #   groups keeping the day, the not-found screen asking nothing
                   #   for a bad id; the fourth section and tab, the group's panel's
                   #   Calendar row and the group page's button; the switch stored
                   #   by one module, the Calendar view reading no list; never
                   #   /gatherings or /members from the calendar)
                   # + inviting people outside the group (CK-93: outsideFlags
                   #   failing closed on an absent field, a null and a value
                   #   it does not know; every line as a literal — the
                   #   turn-off sentence's counts and its pending clause,
                   #   the alert's passive form; through the real route
                   #   table, the card by the body's may_change and by view
                   #   — the host, a co-host, a group admin who organises
                   #   nothing (the switch alone, no roster read), a
                   #   co-admin only shared with (after Photos), a
                   #   standalone gathering (nothing); the switch unmoved
                   #   until the PUT lands, the turn-on step always, no
                   #   preview before a turn-off press, one press with
                   #   nobody and nothing pending, the turn-off step's
                   #   sentence and focus, each refusal; the email form and
                   #   Waiting on while on, the 409 members_only re-reading
                   #   the gathering; one roster read per reload; the line
                   #   for members, in the Chat card in the full view and at
                   #   the top of Photos in the photos-only view; the
                   #   alert, Got it posting once with nothing re-read and
                   #   focus on the <h1>; an outsider's crumb to Gatherings,
                   #   no group read from the viewer, their row with no Make
                   #   co-host; the address in Waiting on alone)
                   # + focus after a failed change (CK-93.1: focus dropped to
                   #   the body by hand, as Chrome drops it from a disabled
                   #   control — a failed Turn it on or Turn it off back on
                   #   its button with the step open and a second press
                   #   sending the same body, a failed one-press turn-off on
                   #   the switch, a failed preview on Try again, a 404 on
                   #   Refresh, Refresh and already-off and members_only on
                   #   the switch, a failed Got it on Got it; a person who
                   #   moved elsewhere while it waited keeping their place,
                   #   a success's move included; .address-list on every
                   #   list that shows an invited address, and no wrap rule
                   #   on .occurrence-list)
                   # + focus after an answer (CK-94: the hook — the request
                   #   state spent after the render that draws its target,
                   #   the container rule, the same target twice, a
                   #   function target read late; through the real route
                   #   table, every row of the tables on Settings, the
                   #   gathering forms, a gathering's page and a group's
                   #   People page, each request held on a released promise
                   #   and focus dropped to the body by hand — a 422 on its
                   #   field, a failure on the control pressed, a success on
                   #   the control that carries the act on, a row that left
                   #   on the section's heading; each step opening on the
                   #   group its sentence labels, never its destructive
                   #   button, and each keep button back on the opener; a
                   #   person who moved on keeping their place on each
                   #   surface; Settings' and the passkeys' error lines
                   #   alerts and Saved. a status)
                   # + focus after an answer in the photos (CK-95: through
                   #   the real route table on a fake server of photos, every
                   #   row of the four tables — a gathering's Photos rows,
                   #   the section, the batch and the upload, the photo
                   #   viewer, a group's photos and Change cover — held on a
                   #   released promise, focus dropped to the body by hand;
                   #   THE ROW GONE spent only by a read begun after the act,
                   #   in the queue, the Removed view and All photos; the
                   #   viewer's three steps opening on the step and a second
                   #   press sending nothing, every keep on its opener; the
                   #   viewer's targets kept to the photo on screen; a person
                   #   who moved on, or pressed an arrow, keeping their place)
                   # + focus after an answer, the rest (CK-96: through the
                   #   real route table on a fake server (test-support/
                   #   world96.ts) — sign-in's sent card, Use a different
                   #   address and its alerts; Your plan's refusals,
                   #   already_subscribed landing on Manage your plan once
                   #   the read lands, the Checkout wait keeping Back to
                   #   settings; the join landing's new screens; every
                   #   failed read's Try again landing on its heading or
                   #   <h1> and, failing again, on the new Try again; the
                   #   RSVP block's, the invitation list's in each section,
                   #   the co-host list's and the passkeys' new Try again;
                   #   the three Cancels; Revoke's line on both pages,
                   #   gone on the next press; the remove-date sentence no
                   #   alert; the foot's scroll padding in a block of its
                   #   own; CK-95's riders — a stale body landing nothing,
                   #   a refusal line gone after Use as cover and a save, a
                   #   tag's 422 on its chip's Remove; a person who moved
                   #   on keeping their place)
                   # + the focus leftovers (CK-97: Your plan's
                   #   already_subscribed line beneath Upgrade at once and
                   #   beneath Manage your plan once the read shows a plan
                   #   held, focus there; the co-host line and its Try again
                   #   drawn with the roster failed too; a Try again on You
                   #   and the two invitation pages, failing again and
                   #   landing; Decline it waiting in its open step,
                   #   Declining…; the Removed view's delete reading the
                   #   gathering bin's words; a view switch or another
                   #   gathering drawing none of the old list or its count;
                   #   no row's Remove from gathering; Edit this date and Add
                   #   another date on Starts, Invite people on the email
                   #   field; a person who moved on keeping their place)
                   # + Show co-hosts and the review gate (CK-98: Show
                   #   co-hosts on Co-hosts at once, the list's read landing
                   #   or failing moving nothing; a standalone gathering's
                   #   Invite people still on Email address; moving between
                   #   two gatherings, no Awaiting your review from the last
                   #   one's rows and no re-read from its in-flight row; from
                   #   the queue view, a review-off gathering read once in
                   #   the All view, a stranded photo included, and a
                   #   review-on one's queue kept; Remove this date on the
                   #   next date's Starts, else the previous; a tag chip's
                   #   Remove on the next chip's, else the previous, else Add
                   #   a tag; Add tag on the cleared field; a person who moved
                   #   on keeping their place)
                   # + the touch area (CK-99: every named control's ::after 44 by 44, positioned, no colour; two inputs' wordless labels; the rows, the columns, the gaps; Add another date; the possessive)
                   # + sign-up by invitation (CK-100: the sent card's three lines, the same for any address; the notice paragraph by paragraph and TOS_VERSION, 7 since CK-112)
                   # + an invitation sent to another address (CK-101: the step on both landings, its words, Accept as and its confirmation, Sign out keeping the token, focus)
                   # + the notice's version 5 (CK-102: version 4's every paragraph unchanged and the chat's after the covers, sentence by sentence; TOS_VERSION, 6 since CK-104)
                   # + the chat's screens (CK-103: the pages, the check and the merge, sending, Delete and Remove, a held message's row, the thread's place, focus, the ways in)
                   # + the notice's version 6 (CK-104: version 5's every paragraph unchanged but the chat's one new sentence, the paragraph after it sentence by sentence; TOS_VERSION 6, 7 since CK-112)
                   # + the chat's second pair (CK-105: where a chat opens and what holds it, the button and its dot, the reading place, reactions, typing, the dot)
                   # + the polish (CK-106: the mat's radius rule, the slim Chat card's line, its dot and second read, the chat's column from 900px)
                   # + the shelf and the riders (CK-108: the form offers no Memorial while one made before reads Memorial; a 5xx on a send a lost answer)
                   # + the deletion link (CK-109: the card asks and deletes nothing; the page previews, drops the fragment, deletes on the press)
                   # + download (CK-110: the viewer's Download on both paths, the select mode and its batches, the names; no link in the markup)
                   # + the plans and the link (CK-111: four surfaces by plans_offered, /plan the catch-all's, the parked link in the sign-in body)
                   # + the terms (CK-112: both pages word for word against the drafts, the label's links, the screen by terms_current, accepting, the decline path, the landings)
                   # + version 8 (CK-114: both pages word for word against the drafts at 0586122; TOS_VERSION 8, 9 since CK-115)
                   # + sign-in codes (CK-115: the card's field and answers, the reload, Send a new code, one landing for a link, a code and a passkey; version 9)
                   # + the icons and dark by default (CK-115.1: the tab's, an iPhone's and the manifest's icons; only a stored light is light; sign-in asks the API for nothing)
                   # + past messages (CK-116: the admin's card, its step and refusals, a chat opened or closed under its reader; version 10)
                   # + the timeline and the emoji button (CK-117: a gathering's messages and photos in the group's chat, a hidden one a link, landing at a message, the panel)
                   # + new photos in the chat (CK-118: where it opens, the line, the reading place, the button's dot, what is read out, the Chat card)
                   # + an invitation still waiting (CK-119.1: its card on Groups, Accept on the press alone, one gone meanwhile, a failure, no card where none waits)
                   # + alerts (CK-119: the card, You → Alerts, a chat's mute, a press's landing, the device kept in step, the service worker; version 11)
                   # + look first, then join (CK-119.2: each link to Groups, the card's picture, description and presses, a description written; version 12)
```

### Dev database (repo root)

```
docker compose up -d             # start covey-keep-db (postgres:16)
docker compose down              # stop it (named volume persists data)
```

The container maps host port **5434** (not 5432 — a native Windows PostgreSQL 17
service owns 5432, and the stopped crowdproof-postgres container maps 5433).
All backend env vars live in `backend/.env` (gitignored; template with the full
surface in `backend/.env.example` — since CK-5 that includes `SESSION_SECRET`,
`APP_BASE_URL`, `API_BASE_URL`, `EMAIL_MODE`; the first three are required, so
an `.env` missing them crashes uvicorn/alembic on boot).

### Backend (`backend/`)

```
pip install -r requirements.txt -r requirements-dev.txt
                                 # the TWO LOCKS, hash-checked (CK-72): exactly the
                                 # tree Render installs, plus pytest / pytest-asyncio /
                                 # httpx / uv — into a FRESH venv on Python 3.13.1, and
                                 # again after any change to either lock (dev machines)
uv pip compile requirements.in --universal --python-version 3.13 --generate-hashes -o requirements.txt
                                 # regenerate the runtime lock after editing
                                 # requirements.in — NEVER edit requirements.txt by hand,
                                 # never pip freeze, always --universal (the Gotcha);
                                 # uv keeps the versions already locked, so this moves
                                 # nothing you did not change. Then the dev lock:
uv pip compile requirements-dev.in --universal --python-version 3.13 --generate-hashes -o requirements-dev.txt
uvicorn app.main:app --reload    # run from backend/
alembic upgrade head             # apply migrations (dev DB must be up)
alembic downgrade base           # tear schema back down
alembic revision --autogenerate -m "..."   # new migration; always hand-review
pytest                           # dev DB container must be up: the suite drops +
                                 # recreates covey_keep_test on it and migrates to head
python scripts/verify_schema.py  # read-only schema + data-integrity check against
                                 # the dev DB (or a deploy — see below)
python scripts/verify_r2_credentials.py   # proves the R2 credential split against the
                                 # live buckets: writes + deletes ONE generated test
                                 # object; run from the Render Web Shell (see below)
python scripts/verify_email_delivery.py   # sends ONE message, no link, through the email
                                 # adapter to an inbox you type; with EMAIL_MODE=provider
                                 # for that command alone, from the API's Web Shell,
                                 # after a key, sender or DNS change (see below);
                                 # prints nothing secret
python scripts/invite_first_account.py   # the first account's invitation (CK-111): asks for
                                 # the address, shows it back, writes one row on a y;
                                 # refuses once a real account exists; run once, in the
                                 # production API's Web Shell, at the cutover (Deploys)
python scripts/make_alert_keys.py   # one deploy's pair for alerts (CK-119), on your own machine: prints the public half,
                                 # puts the private half on the clipboard and never on screen or in a file; a pair for each deploy
python scripts/restore_from_backup.py   # the photo backup (CK-114), in a WORKER's Shell: --check
                                 # (default: counts and ids, nothing changed), or --apply --media <id> /
                                 # --all-missing (asks once; puts back lost layers from the backups)
python -m app.worker             # the ingest worker (CK-35; processing since CK-36):
                                 # poll forever — Render's start command; reads
                                 # WorkerSettings (seven vars, and the alerts' three
                                 # while ALERTS_MODE is on; the two R2_WORKER_*
                                 # halves from the SHELL, never .env). Since CK-36
                                 # it decodes, strips EXIF, writes three layers and
                                 # deletes the original AFTER the ready commit.
                                 # Since CK-37 its `ready` line carries the
                                 # claim-to-ready time in ms (record §6.3's p95).
                                 # Since CK-41 the line after it says whether the
                                 # photograph went `live` (the gathering resolves
                                 # open) or stays `pending` for the host.
                                 # Since CK-51b a `covey-keep.ingest` INFO line
                                 # rides beside them — THE MONITOR: `charged 1
                                 # photograph; stored N bytes against 1134630
                                 # modeled (0.53x)` — charged against stored at
                                 # the one UPDATE; a ratio drifting above 1.0
                                 # across many photographs means the PRICE is
                                 # wrong, never the count.
                                 # Since CK-54 it also DESTROYS one: a row the
                                 # API marked `destroying` is claimed by the
                                 # same mechanism, its three published objects
                                 # deleted FIRST and `destroyed` committed
                                 # after - the INVERSE of the publish order,
                                 # and for the mirror-image reason. It
                                 # initiated nothing until CK-59.
                                 # Since CK-59 it SWEEPS THE BIN — DARK until
                                 # SWEEP_ENABLED=true is set in the worker's
                                 # dashboard (the seventh variable; off by
                                 # default in the code; "true" in render.yaml
                                 # since CK-73.2 — ON on the deploy since (gt),
                                 # 2026-10-19): from an
                                 # idle poll only, once per 15 min, at most 20
                                 # `ready`+`removed` rows past REMOVED_BIN a
                                 # pass, each MARKED through the one statement
                                 # (services/destruction.py) and destroyed by
                                 # the CK-54 step above — never a bulk UPDATE,
                                 # never a second routine. One INFO line per
                                 # pass that marked anything: `bin sweep: N
                                 # photograph(s) marked for destruction; their
                                 # retrieval window has closed` — the count and
                                 # nothing else. The startup line says
                                 # `sweep=on|off`.
                                 # Since CK-62 a rejected credential backs the
                                 # loop off for a MINUTE (MISCONFIGURED_BACKOFF,
                                 # jittered) instead of the 5 s idle interval it
                                 # fell through to from CK-35 — the ERROR line
                                 # still once per pass; NOT_READY (the database
                                 # unreachable or unmigrated) keeps the 5 s on
                                 # purpose, so it picks up the moment the schema
                                 # lands.
python -m app.worker --once      # drain what is claimable now, then exit
                                 # (0 = drained to idle, 1 = DB/credential not ready);
                                 # with SWEEP_ENABLED on it also sweeps once and
                                 # drains the marks first — the operator's sweep.
                                 # Since CK-83b both forms run a SECOND LADDER,
                                 # uploaded covers (services/cover_ingest.py), one
                                 # job of each ladder per pass; --once exits when
                                 # both are idle. Its lines say `cover image <id>`.
                                 # Since CK-102 each sweep pass first DELETES the chat's held messages past REMOVED_BIN, in one statement.
                                 # Since CK-114 each `ready` waits on a BACKUP of the archival layer (R2_BUCKET_BACKUP),
                                 # a destruction deletes it, and an idle poll's backup pass copies what still waits.
                                 # Since CK-119 the loop that polls forever runs a SECOND TASK beside the photo work, sending alerts
                                 # (services/alerts.py) while ALERTS_MODE is on; --once never sends one.
python tests/fixtures/media/make_fixtures.py   # regenerate the GPS-bearing test
                                 # fixtures (synthetic pixels, a public landmark)
```

Render installs `requirements.txt` only — since CK-72 the universal, hash-checked
LOCK compiled from `requirements.in`, never a hand-edited file — and the dev tools
stay in `requirements-dev.in` → `requirements-dev.txt`, constrained to it;
`tests/test_requirements_lock.py` pins that no dev tool is in the runtime lock.

**The local `.env` and the seven `R2_*` lines (found at CK-43, homed here at
CK-43.1).** The dev machine's `backend/.env` carries **none** of the seven
`R2_*` variables, and since CK-33 the web `Settings` requires all seven with
no default — so anything that constructs it outside the test suite crashes at
boot with a missing-field error: **`alembic upgrade head`, `alembic check`,
and `python scripts/verify_schema.py` against the local dev DB**. `pytest`
needs nothing (`conftest.py` supplies its own seven on a reserved TLD), and
Render has the real values. The fix is placeholders **exported in the shell
for that session — never written to `.env`, never real values**:

```powershell
$env:R2_ENDPOINT_URL = 'https://r2.invalid'
$env:R2_BUCKET_QUARANTINE = 'quarantine.invalid'
$env:R2_BUCKET_PUBLISHED = 'published.invalid'
# the two key ids: exactly 32 hexadecimal characters, the shape the boot check requires since CK-61
$env:R2_UPLOAD_ACCESS_KEY_ID = '00000000000000000000000000000000'; $env:R2_UPLOAD_SECRET_ACCESS_KEY = 'placeholder'
$env:R2_SERVE_ACCESS_KEY_ID = '00000000000000000000000000000000'; $env:R2_SERVE_SECRET_ACCESS_KEY = 'placeholder'
# Stripe (CK-73): four more required settings; the key must start rk_test_ and the secret whsec_, the shapes the boot check requires
$env:STRIPE_API_KEY = 'rk_test_placeholder'; $env:STRIPE_WEBHOOK_SECRET = 'whsec_placeholder'
$env:STRIPE_PRICE_LOOKUP_100K = 'ck_photos_100k_monthly'; $env:STRIPE_PRICE_LOOKUP_300K = 'ck_photos_300k_monthly'
# alerts need nothing here (CK-119): ALERTS_MODE is off unless set, and off needs no key
# or, in place of the four Stripe lines (CK-111): plans off, the four then optional and unread
# $env:BILLING_MODE = 'off'
```

(`hide_input_in_errors` means the boot error names the missing field and
echoes nothing — so the symptom is a bare validation error, not a hint about
R2 — or, since CK-73, about Stripe: the four `STRIPE_*` settings are required
the same way while `BILLING_MODE` is `stripe`, its default, and the block above
carries them, or `BILLING_MODE=off` in their place since CK-111.) Adding the lines — seven, and
four more since CK-73 — to `.env` with placeholders would also work and
is Steven's call, not a session's: `.env` is Steven's file.

### Deploys (push-driven; no local commands)

| What | URL | Trigger |
|---|---|---|
| Frontend prod | https://app.coveykeep.com | merge to `main` |
| Frontend dev | https://develop--covey-keep.netlify.app | push to `develop` |
| Backend prod API | https://api.coveykeep.com — Render `covey-keep-api-prod` | merge to `main` |
| Ingest worker prod | Render `covey-keep-worker-prod` (no URL — serves nothing) | merge to `main` — the same merge deploys both production services |
| Backend dev API | https://covey-keep-api.onrender.com | push to `develop` |
| Ingest worker dev | Render `covey-keep-worker` (no URL — serves nothing) | push to `develop` — the same push deploys both services |

- Netlify builds from `netlify.toml` (base `frontend/`, the old address's redirect, the SPA fallback) on the Node version
  in `frontend/.nvmrc` — exact, `22.23.4` since 1.78.1 (its entry is in `CLAUDE-history.md`); never leave it to Netlify's default. `VITE_API_URL`
  is a Netlify env var with **one value per deploy context**, in the dashboard alone
  (`netlify.toml` sets none): Production `https://api.coveykeep.com`, Deploy
  Previews and Branch deploys the dev API — baked in at **build** time, so changing
  it requires a redeploy of that context. `app.coveykeep.com` is the site's primary
  domain, a CNAME at Cloudflare, DNS only. **Netlify does not redirect
  `covey-keep.netlify.app` to it on its own**, so `netlify.toml`'s first rule
  does: that host, and that host alone, 301 to `https://app.coveykeep.com`, the
  path kept, before the SPA fallback because Netlify takes the first rule that
  matches (`tests/test_netlify_redirects.py`). `develop--covey-keep.netlify.app`,
  a deploy preview and a deploy's permalink are other hosts, which Netlify's docs
  do not name: the dev deploy still serving after a push to `develop` is the proof.
- Render builds from **two Blueprints** (CK-113): the dev deploy's reads
  `render.yaml` on `develop` — `covey-keep-api`, `covey-keep-worker` and Postgres
  `covey-keep-db-dev` — and production's, `covey-keep-production`, reads
  `render.production.yaml` on `main` — `covey-keep-api-prod`,
  `covey-keep-worker-prod` and `covey-keep-db-prod` (Postgres 16, `basic-256mb`,
  with point-in-time recovery). No resource is named in both, so a sync of one
  never touches the other; `tests/test_production_blueprint.py` pins the
  production file. Ohio, every resource. Each API's `preDeployCommand` runs
  `alembic upgrade head` before each deploy — a push to `develop` migrates the
  dev DB and a merge to `main` production's; a failing migration aborts the
  deploy. Neither worker has one, ever.
- Backend CORS origins come from `ALLOWED_ORIGINS` (comma-separated), and **each
  API admits its own frontend alone**: `https://develop--covey-keep.netlify.app`
  in `render.yaml`, `https://app.coveykeep.com` in `render.production.yaml`; code
  default is `http://localhost:5173`.
- Auth env surface (CK-5): `APP_BASE_URL` / `API_BASE_URL` / `EMAIL_MODE=provider`
  (the email bullet below) are literal values in each blueprint — production's
  `https://app.coveykeep.com` and `https://api.coveykeep.com`, so production's
  custom domain answers before its first sign-in link is sent.
  **`SESSION_SECRET` is `sync: false` on the dev deploy** — the blueprint declares
  the slot, the Render dashboard holds the value (Render never populates a
  `sync: false` var added after the service exists) — **and `generateValue: true`
  on production**, made once by Render at the Blueprint's creation and seen by
  nobody. The app crashes on boot without it, by design.
- WebAuthn env surface (CK-10): `WEBAUTHN_RP_ID` (bare domain) and
  `WEBAUTHN_ORIGIN` (full origin) are literal values in each blueprint — the dev
  deploy's `develop--covey-keep.netlify.app`, production's RP ID `coveykeep.com`
  and origin `https://app.coveykeep.com` (Steven, 2026-12-10) — and `config.py`'s
  defaults cover local dev (`localhost` / `http://localhost:5173`). **A passkey is
  cryptographically bound to its RP ID and does not survive a domain change**:
  production is on its final domain from its first day and started with no
  account, so nobody re-enrols, and the two deploys' passkeys are never offered
  across. The passkey UI stays quiet (settings-only, never promoted); promoting
  it is a decision of its own.
- R2 env surface (CK-33): seven variables, **all required, no defaults** —
  `R2_ENDPOINT_URL`, `R2_BUCKET_QUARANTINE`, `R2_BUCKET_PUBLISHED`,
  `R2_UPLOAD_ACCESS_KEY_ID`/`R2_UPLOAD_SECRET_ACCESS_KEY` (quarantine only,
  read+write — signs the presigned PUTs) and
  `R2_SERVE_ACCESS_KEY_ID`/`R2_SERVE_SECRET_ACCESS_KEY` (published only, read
  only — signs the presigned GETs). The dev deploy's dashboard values were set on
  2026-09-07, before `render.yaml` declared the slots (the SESSION_SECRET
  ordering); the blueprint carries the two bucket names as plain values and
  everything else as `sync: false` — including the endpoint URL, which
  carries the account id this repo does not record, and which a placeholder
  `value:` would overwrite on the next blueprint sync. **The worker
  credential never enters this service** (CK-35). **Production has its own**
  (CK-113): the buckets `coveykeep-prod-quarantine` and `coveykeep-prod`, three
  tokens of its own typed at its Blueprint's creation, the quarantine lifecycle
  rule and both CORS policies copied from dev's with `https://app.coveykeep.com`
  alone; the third bucket, `coveykeep`, is referenced by nothing. **Each deploy
  has a BACKUP bucket too** (CK-114; the photo backup bullet below),
  `coveykeep-dev-backup` and `coveykeep-prod-backup`: the worker's alone, its
  token scoped to its three buckets; never this service's. **After a
  deploy, and after any change to a token or bucket, Steven runs
  `python scripts/verify_r2_credentials.py` from the Web Shell of the API it
  concerns** (`cd ~/project/src/backend`) — the credentials never leave Render, the
  output is safe to paste, and an assertion-3 failure ("serve credential is
  REFUSED reading quarantine") is a finding about live infrastructure, never
  a reason to relax the assertion. **The endpoint is checked at boot since
  CK-113.1**, beside the key ids since CK-61 (`_r2_endpoint_url_shape`, both
  classes): exactly `https://`, a host name in botocore's own label rule, and
  one `/` or none, never stripped and never looser than botocore; a value
  outside it refuses to boot naming `r2_endpoint_url`, its length and the first
  bad character's position and code point, never the value (production's build
  met one ending in a character nobody sees, 2026-12-17). Before a push, the
  CK-113.1 report's one-line Shell check reads each service's value and prints
  `PASS` or `FAIL`, never the value. Since CK-33 a local `.env` needs the seven
  lines too (real values only when exercising presigning — reuse the
  dashboard's two tokens, never mint a third; placeholders boot fine — the endpoint `https://r2.invalid` (`.env.example`'s since CK-113.1), the two access key ids 32 hexadecimal characters since CK-61, and the secrets any shape).
- Upload intents (CK-34): `POST /gatherings/{id}/media/intents` mints
  presigned PUTs into quarantine and `POST /media/{id}/confirm` HEADs the
  key before moving the row to `uploaded`. **A presigned URL is a bearer
  credential and is never logged, on any path** — the response body is the
  only place one appears (pinned by test). **Since CK-50 the quota's
  subject is the gathering's RESOLVED KEEPER, never the host**
  (`_enforce_limits` → `keeping.resolved_keeper_of`; that account's row
  locked `FOR UPDATE`; **the reserved quantity the batch's ITEM COUNT
  since CK-51b** — the declared bytes until then): a gathering that
  resolves to no keeper refuses every upload — no quota subject, a
  memorial too — and a hostless gathering with a keeper accepts; the
  refusal names neither host nor keeper, and no copy describes a way to
  come to keep a gathering (the claim surface is unbuilt). **Since CK-51b
  the quota COUNTS PHOTOGRAPHS** (`decisions/2026-09-20-photographs-are-the-currency.md`
  §3, §8; the bin record §4–§5): `account_quota` is 10,000
  photo-equivalents, `account_usage` is `photo_count` plus the in-flight
  rows over the gatherings that resolve to the keeper, a photograph is 1
  whatever it weighed, and the memorial ceiling is 5,000 photographs —
  one unit across every gathering type — for the memorials made before
  CK-108, which shelved the type: no new gathering is one (the CK-108
  bullet below). **The refusal has two audiences
  since CK-51b.1, and both narrowed at CK-65** (keeping-explained §5.2,
  §5.5), decided by the caller's account against the resolved keeper's,
  because only the keeper can free room: **the keeper** reads the room
  form in EVERY bin state, and no usage figure, no owner and no byte
  unit — *this space holds 10,000 photos and has room for 2 more, and
  you're adding 3*, or *…and has no room left, …* — **and no refusal
  names a bin since CK-65**: the bin clause is retired, because the
  keeper may not empty any bin (the destroy audience is the host and
  the uploader, CK-54; a binned photograph is visible only to whoever
  removed it, CK-63), and no "waiting to be cleared" line stands in
  (allowed only once the sweep is on, which the API cannot know) —
  `keeping.account_bin_count` has no route caller, kept for a
  sweep-gated keeper surface; **everyone else** — a host who does not
  keep the gathering included — reads *this space is full, so this
  photo can't be added* / *…so these 3 photos can't be added* and
  nothing more: no allowance (once members are shown who keeps a
  gathering it discloses the keeper's plan — keeping-explained §5.2),
  no room figure (usage in disguise — CK-50's rule), no bin, no
  direction naming whose space it is, and no offer-to-keep line until
  the offer flow exists (moment 6; CK-50's rule). The number a refusal
  names is CHARGED, never visible:
  a binned photograph still counts. `PHOTOGRAPH_BYTES` (1,134,630) is a
  cost model with one runtime use — the worker's monitor line — and is
  never a quota unit. **Since CK-36 the worker
  processes what confirm accepts**: within a poll it reads the original,
  decodes it (JPEG/PNG/WebP/HEIC — the real format from the bytes, and
  since CK-70 a JPEG that carries a second image, which Pillow names MPO,
  decodes from its primary frame alone with nothing past it; ≈50 MP
  guard from the header), applies the EXIF orientation, strips every byte
  of metadata, writes the three layers to `coveykeep-dev`, moves the row to
  `ready` with the derivative rows, `total_bytes` and — since CK-51a (0024) —
  `photo_count` in one transaction (the two columns in ONE UPDATE statement,
  so they cannot diverge; since CK-51b the count is what the quota reads
  and an INFO line after the UPDATE — the monitor — logs the charged
  photograph beside the stored bytes), and
  only then deletes the quarantine original; anything that cannot be
  processed dead-letters on its first attempt and its original goes after
  that commit. The 24-hour lifecycle rule is now the backstop for what a
  crash leaves behind, not the only thing that ever clears quarantine.
  **Since CK-41 `publication_state` moves at `ready`** — `pending → live`
  where the gathering resolves open through the publication ladder (every
  gathering today; the bullet below), in the same statement, and stays
  `pending` where it resolves gated, for the host — whose review (the
  queue, publish, decline) is built at CK-43 (the bullet below).
  **Production holds the family's photographs from its first day** (CK-113);
  the dev deploy's family content is deleted about two weeks after production
  opens, on Steven's date, and from then on the dev deploy holds Steven's own
  test images alone.
- Reading back (CK-37): `GET /gatherings/{id}/media` lists the
  photographs **the caller may see** and
  `GET /media/{id}/url?layer=web|thumbnail` mints one presigned GET through
  the serve credential for a `ready` row. **Who may see a photograph is
  decided per `publication_state`, in one SQL criterion both endpoints
  apply** (`_visible_media`): `live` → the read audience — the host, an
  invitee (a co-host is one by construction), or a member the gathering is
  shared with, and never the keeper by keeping (the CK-77 bullet below);
  **`pending` → the uploader and the host, and nobody else** — not a
  co-host, not a keeper; a `failed` row is `pending` too and is its
  uploader's alone (the CK-71 bullet below); `removed` → the bin of whoever
  removed it, for 30 days after `removed_at`: the uploader for their own
  removal, the host and co-hosts for a row someone other than its uploader
  removed, and nobody for a row with no recorded remover (the CK-63 and
  CK-66 bullets below). A row in destruction is visible to nobody. Not
  interim; never widen `pending` "for now." 404 before any other refusal;
  `archival` is never served for viewing (422) — only as a download (the
  Download bullet below); a row that is not `ready` is listed with
  its state and draws 409 `not_ready` for a URL. No read moves
  `publication_state`: the worker moves it at `ready` where the gathering
  resolves open, and publish, decline, remove and restore move it after
  that. A presigned GET is a bearer credential like the PUT — never logged,
  pinned with the root at DEBUG.
- The upload surface (CK-38): the **Photos** section of the gathering page,
  `/gatherings/:id` (`components/GatheringMedia.tsx`, `lib/media.ts`) —
  since CK-87 also reached by Add photos under the cover, whose one press
  opens the picker; since CK-88 open on load, with its count, the grid of
  published photos and the photo viewer (the CK-88 bullet below).
  Intent → PUT → confirm per file; **a HEIC's `file.type` is empty in the
  browser**, so the declared type falls back to the extension (it is signed
  into the PUT — a wrong one reads as an R2 permissions failure);
  **Content-Length is never set** by hand; the picker's `accept` mirrors the
  allowlist and is never the authority — a video draws the server's 422
  inline, the batch refused whole. **A presigned URL never leaves the
  network call**: not into state, a log, an error, or the DOM — the intent
  response is a local of the handler, and a layer is fetched into a `blob:`
  object URL rather than handed to an `<img>` (which means **the published
  bucket's CORS must allow GET from the frontend origin** — a thumbnail that
  will not show while the URL endpoint answers 200 is that rule,
  out-of-band, not code). **The copy is derived from `status` and
  `publication_state`, never fixed** (`mediaStateMessage`): a `live` photo
  reads "Everyone in this gathering can see it." (since CK-88 the photo
  viewer's state line — a published photo is a tile in the grid, not a
  row); a `ready`+`pending` row
  says who can see it and that it waits for the host to publish or decline
  it (the review bullets below); a removed row reads its bin's line; and
  **no string calls a pending photograph shared, or claims anything screens
  or approves it** — pinned at the source. A `failed` row's line and
  controls follow its `failure_reason` and are its uploader's alone — Choose
  a smaller copy, Try again or no retry, with Dismiss beside each, and a
  retry re-uploads from the device, never re-queues (the CK-71 bullet
  below). The list polls every 3 s only while something is in flight.
  `archival` is never requested for viewing; only `lib/downloads.ts` fetches
  it, on a download (the Download bullet below). In the photos-only view the
  section offers no upload (the CK-80 bullet below).
- Words on a photograph (CK-39; migration 0018): the intent takes an
  optional per-item `filename` (**a display string and nothing else** —
  never a key, a path or a header; nothing backfilled, so the pre-0018 rows
  read NULL forever); **`PATCH /media/{id}`** writes a caption and REPLACES
  the tag set, **for the uploader alone — the host draws the 404** (moderation
  is removal, not re-captioning); **`?q=` on the media list** is the naive
  substring search with no index, **inside `_visible_media` and never
  beside it** — a term matching a photograph the caller may not see returns
  nothing. `media_tags` carries **no `gathering_id` and no tagged
  `person_id`, ever** (verifier-asserted); a person tag gets its own record.
  The router logs no word; `q` on the request line is the access log's, as
  every path is. **The surface is CK-40** (next bullet).
- The naming surface (CK-40; frontend only): the intent sends each file's
  name **trimmed** and **`size_bytes` from the `File` and nothing else**
  (the PUT signs `Content-Length`, which fetch forbids setting — a
  disagreement is refused on the signature and reads as a credentials
  failure; a client-side resize or strip would invalidate a size declared
  before it); a row is called by **its caption, then its filename, then
  "Photo"** (`lib/media.ts::mediaName`), so the name survives a reload;
  the caption-and-tags editor renders **on the caller's own rows only and
  never on a failed one**, the caption under the CK-22 clearing rule
  (`null`, never `""`) and **every save carrying the WHOLE tag list** —
  the server replaces the set, a partial list is silent data loss; a tag
  is text, never a link; the search box sets `q` after a debounce, sends
  none for an empty box, and renders its filtered and empty states with a
  way back. Per gathering; no person tags, no suggesting names.
- The publication gate (CK-41; migration 0019): **whether a photograph
  waits for the host is a default the product sets and the host owns,
  resolved through a ladder at publish time and never frozen at create**
  (`app/services/publication.py`; `decisions/2026-09-09-consent-gate-defaults.md`
  §1): the gathering's own setting (`gatherings.requires_approval` — the
  host's choice, written through `PATCH /gatherings/{id}`'s
  `requires_approval_override`; the switch bullet below), else the home
  group's default (rung 2: no column exists, so it answers nothing), else
  the type's template (`capability_profiles.requires_approval`, reached
  through the home group since CK-76 — the household template is `false`),
  else the join shape (privately joined does not wait; a link anyone can use
  does — the share link, unbuilt, will be its producer), with an
  ORGANIZATION host gated as a backstop beneath the two rungs a person sets.
  **Every gathering a person hosts resolves open unless the host has turned
  review on** — a groupless one at the join shape, a group's gathering at
  the household template — and where it resolves open the worker moves
  `pending → live` in the same guarded statement that moves `status` to
  `ready`; a gathering that resolves open is **unreviewed**, and no copy may
  call it safe, screened, reviewed or consent-verified. **`requires_approval`
  is nullable with no server default — NULL means inherit — and creation
  writes nothing to it** (the deliberate inversion of database-schema
  decision 22; do not "fix" the create path back). Every gathering body
  carries `requires_approval` as the EFFECTIVE value beside
  `requires_approval_override`, the host's own; the override is writable
  (`true` / `false` / an explicit `null` = inherit) and the effective value
  is refused. The resolver's `source` is not exposed: the switch's accuracy
  statement needs only the inherited answer, and every gathering the switch
  renders on inherits open today; the trigger is the share link or rung 2.
  No `groups` column for rung 2, no share link, and no profile row beyond
  the one seeded household profile.
- The host's review (CK-43; migration 0020): **what a host does with
  a photograph nobody has published**, decided in
  `decisions/2026-09-13-the-hosts-review.md` before it was built.
  **The host, and nobody else** — not a co-host, not a keeper, not the
  uploader on their own photograph; everyone else draws the media 404 on the
  queue and on both acts. **The queue** is
  `GET /gatherings/{id}/media?awaiting_review=true` — the `ready`+`pending`
  rows, a filter on `_visible_media` in the same `WHERE` as `q`, never a
  second criterion beside it; a `removed` row is in nobody's queue.
  **Publish** (`POST /media/{id}/publish`; the batch
  `POST /gatherings/{id}/media/publish`, up to 50, refused whole)
  moves `ready`+`pending` → `live` and stamps **`published_at`** and
  **`published_by_person_id`**; **decline**
  (`POST /media/{id}/decline`) moves it → `removed` with `removed_at` and
  the host as its remover — into the gathering's bin, where the host and
  co-hosts can put it back for 30 days and its uploader no longer sees it
  (on the host's own photograph, the host's own bin; the CK-63 and CK-66
  bullets below); no fourth state. A `live` row is refused (`not_pending`):
  taking a published photograph down is `POST /media/{id}/remove` (the
  removal bullet below). Guarded updates with stable codes (`not_ready`
  carrying the rung, `already_live`, `not_pending`); a `failed` row has
  nothing to publish; **a `removed` row is never resurrected by approval**.
  **The publisher is NULL when the rule published it** — the worker stamps
  only the date, in the same `CASE` as `live`; **nothing is backfilled**
  (every `live` row at 0020 reads NULL forever), and neither column may be
  made NOT NULL. **Approval moves no byte.** The router logs nothing. A host
  gates a gathering through the product's switch (the CK-44 bullet below);
  nothing is planted in psql.
- The review surface (CK-43.1; frontend only): **the host's review
  reached through the product** — inside the Photos section of
  `/gatherings/:id`, never a route (`components/GatheringMedia.tsx`; the
  helpers and every string in `lib/media.ts`). **One gate on all of it: the
  caller is the host AND review is on or anything the host can see is
  waiting** — `isHost && (requiresApproval || anyWaiting(items))`, the
  strand rule (the CK-44 bullet below), `requiresApproval` being the detail
  body's effective `requires_approval`, read and never written. Where that
  is false nothing of the review renders — not disabled, not
  hidden-but-present — and where review is off and nothing waits, no review
  string reaches the page (pinned at the render); a non-host's own waiting
  row names the host as the one who acts. Where it is true: **the queue is a
  view of the same list** ("Awaiting your review" → `?awaiting_review=true`,
  composing with `q`, the same rows through the same rendering; its empty
  state "Nothing is waiting for your review." — never "No photos yet."; **no
  polling** — only the host's act moves a queued row), beside "All photos"
  and "Removed from this gathering" in the view switch every organiser sees
  (the CK-67 bullet below); **Publish** and **Decline** on every
  `ready`+`pending` row the host sees (still rows since CK-88 — only a
  published photo is a tile — and a row's thumbnail opens the photo alone in
  the viewer, with no act, so the host sees it large first), switching on the 409's **code** and
  never its wording, the refusal kept on the row (a refusal re-reads
  nothing; a refresh control is the way on); decline on a **deliberate
  second step** — "The gathering won't see this photo. You can still see it
  yourself for 30 days." on the host's own photograph, otherwise the Remove
  step's host form, "Only you and any co-hosts will be able to see this
  photo. You can put it back for 30 days." — with Decline it and Leave it
  waiting; **bulk approve** through the batch endpoint with checkboxes in
  the queue view, **the item-level 422 landing on the row it names** and
  "Nothing was published" beside the button. **THE STRING** (record §8):
  every `ready`+`pending` row reads who can see it and then **"Waiting for
  the host to publish or decline it."** for the uploader, **"Waiting for you
  to publish or decline it."** for the host — who is usually the uploader
  too. The publication stamp rides the body and is rendered nowhere. The
  switch is the CK-44 bullet's, the takedown and the gathering's bin the
  CK-67 bullet's; there is no notification copy.
- The host's switch (CK-44; no migration): **the last phase of the
  publication arc, and the arc is complete** (`decisions/2026-09-09-consent-gate-defaults.md`
  2.3.0 §10.3, §5; `decisions/2026-09-13-the-hosts-review.md` 1.2.0 §13).
  **Backend**: `PATCH /gatherings/{id}` accepts `requires_approval_override`
  — `true` gates, `false` opens, **an explicit `null` clears to inherit**
  (the CK-22 rule exactly), absent leaves alone; host-only (the gathering
  404 for everyone else); `updated_at` stamped; the body re-resolves the
  effective value; **`requires_approval` still refused** — one writable
  representation of the gate, never two; **nothing touches a media row on
  any path** — turning review off publishes nothing that waited. **The
  switch is two-state at the surface** (`routes/GatheringDetail.tsx`, the
  Edit gathering form — opened from the actions under the cover since CK-87:
  "Review photos before they're published"): on writes
  `true`, off writes NULL — **never `false`**, which is accepted by the API
  and produced by nothing until a group default exists for "open
  regardless" to differ from. **§5's accuracy statement renders on the
  turning-off path and only that path** — a plain hint, no block, no
  warning styling, no confirmation, no lecture; nothing on the way on: *"Turning
  this off means photos are published as soon as they're ready — everyone
  in this gathering can see them, and nobody looks at them first. Photos
  already waiting still need your decision, and “Awaiting your review”
  stays until they get it."* Its premise is structural today (the switch
  renders only for the host, a person, whose gathering inherits open — a
  groupless, privately joined one at the join shape, a group's gathering
  at the household template since CK-76); the body does not yet say what
  inherit resolves to — the share link or rung 2 must make it conditional. **The
  strand is closed by construction**: `components/GatheringMedia.tsx`'s
  gate is **`isHost && (requiresApproval || anyWaiting(items))`**
  (`lib/media.ts::anyWaiting`, derived from the list as loaded) — the
  review renders while anything the host can see is waiting, whatever the
  switch says, and closes by itself when the last row is decided; a
  `ready`+`pending` row's line always says what it waits on (one
  predicate for the sentence and the acts; `mediaStateMessage` lost
  `gated`). No auto-publish, no refusal of the switch, no new state, no
  change to `_visible_media`; whether the switch is delegable to a co-host
  is `co-hosts.md`'s question, recorded there.
- Groups (CK-45; migration 0021): **the first surface on a table that had
  existed since 0001 with no writer** — `app/api/groups.py`
  (`decisions/2026-09-14-groups-get-a-surface.md`); joining, co-admins, the
  member list, leaving, removal and handing over are Groups 1's (the CK-75
  bullet below). `POST /groups` creates a **HOUSEHOLD** group — and only
  that: `TEAM`, `CONGREGATION` and `CLUB` are schema-valid and
  endpoint-refused (a field-level 422 naming rung 2 of the publication
  ladder — the CK-25 `SMS` shape, binding until the home group's default
  exists; `capability_profiles` keeps its one seeded row and the router
  seeds nothing). **The creator is admin, first member and — since CK-75 —
  keeper, in one transaction**, so a group is never created without a
  member (its only member may later leave it empty — CK-75); every
  membership's `household_id`, `sub_group_id` and `role_id` stay NULL: no
  reader consumes them, and one of the seeded rungs is `observer`, the
  retired word. `GET /groups` (member-or-admin, one statement),
  `GET /groups/{id}`, `PATCH /groups/{id}` (rename, by the admin or a
  co-admin since CK-75; `name` never clearable; `updated_at` stamped by
  patches alone). **Every authorization check lives on the PERSON spine** —
  `groups.admin_person_id`, `memberships.person_id`, the co-admin rows — and
  the gatherings rule (an account fact plus a person fact) does not
  transfer; do not reach for `account_id` here. 404-not-403 byte-identical
  to a missing id; `member_count` computed at read time over the members
  whose person is not anonymized; **the group body carries no roster**, no
  email and no person id but `admin_person_id` (the member list, display
  names only, is its own route); `name` is never logged. **A group is never
  deleted** — it is archived (`decisions/2026-09-17-a-group-is-archived-never-deleted.md`;
  archiving and `groups.archived_at` unbuilt), so no delete route exists.
  **Deleting an account lapses the person's group roles**
  (`services/groups.py::lapse_group_roles`): on each group they
  administered the longest-serving co-admin becomes the admin, or the admin
  goes NULL where there is none; their co-admin rows and open join requests
  are deleted; **their memberships are kept**, attributed to the anonymized
  row; and the account lapse NULLs `groups.keeper_account_id` wherever
  their account kept a group. **Each group has a chat** — `POST /groups`
  makes its container in the same transaction (the CK-102 bullet below).
  Not built: sub-groups, the home group's default (rung 2), archiving.
- The ingest worker (CK-35): a **second Render service, `covey-keep-worker`**,
  off the same push and the same database — **with NO `preDeployCommand`,
  ever**. Only the web service runs `alembic upgrade head`; two migration
  processes racing one database fail on the first deploy after the worker
  exists (pipeline record §8), so the worker tolerates an unmigrated schema
  by logging and retrying, never crash-looping. **Two paces after a poll
  that settled nothing (CK-62)**: a rejected worker credential
  (`Poll.BACKOFF`) sleeps `MISCONFIGURED_BACKOFF` — 60 s, jittered —
  because only a dashboard edit clears it and that edit redeploys the
  worker, so the interval is never on the recovery path (from CK-35 to
  CK-62 it fell through to the 5 s idle sleep, one doomed store call and
  one ERROR line per pass — check (gx) counted 24 minutes of it); and
  `NOT_READY` — the database unreachable or unmigrated — keeps the 5 s
  idle interval DELIBERATELY, because picking up the moment the schema
  lands is exactly the behaviour the sentence before this one describes.
  Its environment is **seven
  variables, exactly, REQUIRED, one optional boolean, `SWEEP_ENABLED`,
  the bin sweep's switch, off by default, and the alerts' three, required
  while `ALERTS_MODE` is `on` (the alerts bullet); neither a bucket's name nor a
  boolean grants a power — the worker token's scope is what reaches a
  bucket, and the alerts' private key opens nothing but the devices that
  asked** (`WorkerSettings` in `config.py`): `DATABASE_URL`
  (`fromDatabase`), `R2_ENDPOINT_URL` (`sync: false`), the three bucket
  names (quarantine, published and the backup, `R2_BUCKET_BACKUP`),
  `R2_WORKER_ACCESS_KEY_ID` / `R2_WORKER_SECRET_ACCESS_KEY` (`sync: false`)
  — **not `SESSION_SECRET`, not `R2_UPLOAD_*`, not `R2_SERVE_*`**, for which
  it has no field; and **`R2_WORKER_*` must never be entered in
  `covey-keep-api`'s dashboard** (read-write on all three buckets, the
  combination the split prevents, invisible to the verifier script).
  A service created from the blueprint with `sync: false` slots boots once
  into failure by design: set the values in the worker's own dashboard,
  then redeploy — harmless there (no request depends on it), never
  acceptable on the API. **Render runs two workers for ≈61 s on every
  deploy** (measured at CK-35): the row is protected by `SKIP LOCKED`, the
  bucket-side delete by the rule that deleting an absent object is a
  success (CK-36). Detail: `reference/operations/deploy.md`,
  `reference/backend/media-pipeline.md` §5.6–5.7.
- The archival respec (CK-46): `processing.py` writes the archival layer at
  **3200 px long edge, JPEG q85** — it was 4000 px q90 until 2026-09-16, and
  **every photograph ingested before then keeps that spec forever**: no
  migration, no backfill, no re-ingest path, because transcode-on-ingest is
  unfixable retroactively and reprocessing a print master to reclaim bytes
  is refused (`decisions/2026-08-25-media-derivative-layers.md` 1.2.0 §2/§9).
  So a deployed archival row's `size_bytes` says which spec wrote it, and a
  gathering's `total_bytes` mixes the two honestly. The target is the real
  print requirement's (a 300 dpi 8×10 needs 2400×3000, a full-bleed page
  about 2475×3075; 3200 covers both with margin) and it is measured, not
  assumed: roughly half the archival bytes and 40–45% of the three-layer
  total, web and thumbnail unchanged. **The targets are ordered largest-first
  — `ARCHIVAL_LONG_EDGE > WEB_LONG_EDGE > THUMBNAIL_LONG_EDGE`, pinned** —
  because the layers derive from each other and the resize never upscales;
  an archival target at or below the web target would silently serve print
  masters as web images. The web layer's spec is a separate decision with
  its own arithmetic; do not fold it into a "while we're here."
- The keeper, resolved (CK-49a the shape, migration 0022; CK-49b the
  cutover, no migration; CK-49c the contract, migration 0023): **who keeps a gathering is a column, answered
  through the resolver, and every consumer asks it**
  (`decisions/2026-09-17-keeper-model-v2.md` 1.4.0 §3.1). Three nullable
  columns — `gatherings.owning_group_id` (FK→groups, **written since
  CK-76**: the belongs-to link's column, present from 0022 so the CHECK
  was honest and read by the resolver's first rung, written by `POST
  /gatherings` with a `group_id` since CK-76 — the CK-76 bullet below;
  publication rung 3 reached through it since then, rung 2 still
  unbuilt), `groups.keeper_account_id` and
  `gatherings.keeper_account_id` (FK→accounts) — backfilled once at 0022,
  under the CHECK `ck_gatherings_group_gathering_has_no_keeper` (at most
  one of the two set; both NULL is the Unkept rung, a state). **Since
  CK-49b the column is the truth**: `services/keeping.py::resolve_keeper`
  (the group's keeper, else the gathering's own, else `UNKEPT`; every
  answer names its rung; `groups.archived_at` is never an input — do not
  add the parameter; both set is refused) is asked by the quota sum
  (`account_usage`, over the gatherings that resolve to the account), by
  the deletion lapse, and — FROM CK-49b TO CK-77 — by the read audience
  (`resolved_keeper_of` for a loaded row; `keeps_gathering`, the same
  ladder as ONE SQL criterion, in the list's one statement and
  `_visible_media` — safe only because of the CHECK, pinned to agree with
  the resolver); **since CK-77 KEEPING LETS NO ONE IN** (keeping-explained
  §5.11): no audience criterion names a keeper column or the resolver,
  `keeps_gathering` has no caller and is kept for the storage screen, and
  the keeper is still charged — the CK-77 bullet below; `keep()`
  writes the column and `unkeep()` NULLs it, the stamp unchanged in
  meaning. **The old kept relation is GONE (CK-49c, migration 0023)**: it
  stayed through CK-49b's deploy because Render runs the pre-deploy
  migration while the old instance still serves, and 0023 re-ran 0022's
  backfill under the release guard — `keeper_account_id IS NULL AND
  last_keeper_left_at IS NULL AND owning_group_id IS NULL`, and the kept
  row's account not anonymized — and THEN dropped it; the column is the
  only representation there is, and no relation, boolean or counter may
  ever stand beside it "for safety" (two representations is decision 20's
  defect). **The index on both `keeper_account_id`s LANDED at 0024 (CK-51a)** —
  `ix_gatherings_keeper_account_id` and `ix_groups_keeper_account_id`, owed
  since the 0023 kickoff's migration was the re-run and the drop alone and
  re-homed past CK-50's "no migration"; `account_usage`'s WHERE is their
  reader; `owning_group_id` gained its index at 0033 (CK-76), with its
  writer and its first readers by the column. Do not build the five-rung ladder or touch `grace_state`'s 30/90 ahead of
  its surfaces — that is behaviour, not representation, and it is deferred
  with its reason (v2 1.4.0 §5). **The upload gate asks the resolver too,
  since CK-50** (v2 §6): `api/media.py::_enforce_limits` resolves the
  keeper through `resolved_keeper_of`, locks that account's row
  `FOR UPDATE` and checks its headroom — the host is not consulted; a
  gathering that resolves to no keeper refuses the upload (no quota
  subject — a memorial too), a hostless one with a keeper does not, and
  the refusal names neither host nor keeper. **The reserved quantity is
  the batch's item count since CK-51b, and the unit is the photograph**
  (`decisions/2026-09-20-photographs-are-the-currency.md` §3): the
  "modeled reservation size" that CK-50 queued behind a decision record
  was DISSOLVED by that record rather than chosen — nothing is reserved
  in bytes, so there is no modeled size to pick — and the "HEIC
  under-reserves by 30–54%" premise it rested on was measured at the
  4000/q90 spec CK-46 retired (post-respec the declared size
  OVER-reserves by 90%; record §10). Do not reintroduce a byte quantity
  into the reservation, the quota or a refusal; `PHOTOGRAPH_BYTES` audits
  the count from the worker's monitor line and derives nothing.
- Removal and destruction (CK-54; migration 0025): **the path that destroys
  a photograph's stored bytes**
  (`decisions/2026-09-20-the-bin-counts-and-empties.md` §6, §7.1, §7.2).
  **Two endpoints, never one flag**: `POST /media/{id}/remove` (to bin
  — destroys nothing and **frees nothing**: the photograph is still stored,
  so it still counts, bin record §3 — and it is the takedown of a `live`
  photograph) and `POST /media/{id}/destroy` (immediate, irreversible, and
  it reaches a `removed` row too — the per-photograph *empty the bin*). A
  `permanent` flag would mean one client bug permanently destroys what
  should have gone to the bin, and there is no restore. **`decline` is
  separate** — pending-only, a `live` row 409 `not_pending`. **Who may
  act**: `remove` is the host's, a co-host's, or the uploader's own
  (`_may_send_to_bin`); `destroy` is the host's or the uploader's own, never
  a co-host's (`_may_destroy`); **NEVER THE KEEPER**, who holds a reference
  and not a right to destroy; everyone else draws the media 404. **The API
  marks and the worker destroys**: the mark moves `ready` → `destroying`,
  clears `filename` and `caption` (since CK-108) and drops `photo_count`
  and `total_bytes` in **ONE statement**, in the transaction that moves the
  row off `ready`, and deletes the photograph's `media_tags` after it
  (`services/destruction.py::mark_for_destruction` — one copy with two
  callers, this endpoint and the 30-day sweep; its own `ready` guard the
  concurrency guard, and it never commits) — so the room is free the instant
  the request returns and the verifier's two count invariants hold
  unchanged. Then the worker deletes the three published objects and commits
  `destroyed`, **in that order — the INVERSE of the publish transaction's**,
  because a row claiming destruction over bytes still in the bucket is the
  one promise this routine exists to keep; delete-first fails safe, since
  deleting an absent object is a success. **A row in destruction is visible
  to NOBODY** (`_visible_media`'s destruction term — what makes the row,
  which keeps its provenance and no word, unreachable by any list, search
  or surface), so a second destroy draws the 404, not a
  refusal; its `publication_state` is left as it was, which is why the
  verifier's live-row assertion admits both destruction rungs. **A spent
  destruction stays at `destroying`** with its `last_error`: uncounted,
  invisible, and owed a bucket operation — never `failed`, which would make
  it visible again. The sweep (the CK-59 bullet below), restore (CK-63) and
  both bins' surfaces (CK-64, CK-67) are built, and since CK-83a both
  `remove` and the mark clear any cover the photograph is (the covers
  bullet below); not built: emptying a bin
  in one act — each is emptied one photograph at a time (the account-level
  bin was withdrawn, two-bins §6) — and a per-account bin ceiling. A
  host who removes someone else's photograph reaches it again in the
  gathering's bin, and its uploader never does (the CK-66 bullet below).
- The sweep (CK-59; no migration): **the bin's automatic half — shipped
  dark at CK-59, and ON since check `(gt)`, 2026-10-19.**
  `services/destruction.py::sweep_expired_bin` finds the
  `ready` + `removed` rows whose `removed_at` is at or past
  `now − REMOVED_BIN` — the same constant `_visible_media` reads, so the
  two clocks the bin record §6.1 names meet at one instant: nothing is
  swept while someone could still see it, and nothing sits
  invisible-and-still-charged past the window — and calls
  `mark_for_destruction` on each **row by row, never a bulk UPDATE**,
  committing per row: the statement's own `ready` guard is the
  concurrency safety (two workers cannot double-decrement) and it only
  works per row. **It marks; the CK-54 worker step destroys** — no
  second routine, no second decrement, no `delete_published_object` call
  here, and the mark clears the words for it as for a person (CK-108). It never reads who removed a row, so both bins clear at the
  window (CK-63). **No memorial branch, no type branch, no account branch,
  and NO FIXTURE EXEMPTION** — no id allowlist, no date floor (bin record
  §7.4, §8; each decided). **The worker runs it only when `SWEEP_ENABLED`
  is on** — `WorkerSettings.sweep_enabled: bool = False` in code;
  turned on by hand in the worker's dashboard at
  `(gt)`, and `"true"` in `render.yaml` since CK-73.2, so a Blueprint sync
  keeps it on while a local worker and the suite stay dark — and only from
  an idle poll (the queue drains first, always), once per `SWEEP_INTERVAL`
  (15 min; the first pass at the first idle poll after boot), at most
  `SWEEP_BATCH` (20) rows a pass, because every mark is a destroy job
  claimed AHEAD of any fresh upload (`claim_next` orders by `created_at`
  across both ladders) and twenty bounds that at ≈11 s; a pass that marked
  anything is drained before the loop sleeps, so `--once` with the switch
  on is the operator's sweep from a shell. One INFO line per pass that
  marked anything — the count, nothing else; silence otherwise. **Each
  pass first deletes the chat's held messages** (`sweep_expired_messages`,
  CK-102): every `removed` post whose `removed_at` is at or past
  `now − REMOVED_BIN` — the constant the chat's read compares, so those
  two clocks meet at one instant too — in ONE DELETE, because a held
  message has no bytes, counter or job to go row by row for; its own try,
  and its own line, `message sweep: N held message(s) deleted; their 30
  days have passed`, the count alone. **The
  module boundary is the caller set**: `destruction.py` holds what the API
  and the worker both call and never imports `ingest`, `processing`,
  `storage` or botocore (the Gotcha below); `handle_destroying` stays in
  `ingest.py`. A destruction that cannot finish stays at `destroying` and
  says why in `last_error` (CK-54, CK-57). **The two decline rows of
  2026-09-14** (`ck43-eg-decline.png`, `ck44-em-decline.png`, the project's
  only decline evidence) were captured first and destroyed on the sweep's
  first pass, at `(gt)`. Not built: emptying a bin in one act — each bin is
  emptied one photograph at a time (two-bins §4) — and a per-account bin
  ceiling (bin record §7.5).
- Who removed it, and restore (CK-63; migration 0026): **two bins, and a
  photograph is in exactly one — the bin of whoever removed it**
  (`decisions/2026-09-27-two-bins.md` §1–§4). `media.removed_by_person_id`
  — nullable, a person FK with no delete rule, no default, NOTHING
  BACKFILLED — is written by `POST /media/{id}/remove` (the caller's id)
  and `POST /media/{id}/decline` (the host's) in the SAME guarded
  statement as `removed_at`, cleared with it by `POST /media/{id}/restore`,
  and left alone by `destroy` and the sweep (a destroyed row keeps its
  remover as provenance). **`_visible_media`'s `removed` branch admits
  the uploader only when the remover is them**: a photograph the host
  removed or declined is in the GATHERING's bin — no reader until CK-66
  gave it the host (the CK-66 bullet below); a row with NO recorded
  remover (every removal before 0026, the two 2026-09-14 declines among
  them) is visible to nobody, on purpose — do not "fix" NULL to mean the
  uploader, and do not backfill; a host removing their OWN upload keeps
  it in their own bin; an uploader can never reach a host-removed row.
  **The uploader's restore is theirs alone, on their own self-removed
  photograph, within `REMOVED_BIN`**; everyone outside the row's bin
  draws the media 404 byte-identical to a missing id.
  **Where it goes, the gate decides and the restorer does not** — never
  a parameter, never "back to what it was": `publication.resolve_gathering`
  at restore time with the two facts the worker's publish step reads;
  gated → `pending` (the queue, both publication stamps cleared), open →
  `live` (an existing stamp kept; a never-published row stamped now with
  a NULL publisher). **No count moves** — a binned photograph was never
  uncounted. One guarded UPDATE; a rowcount of 0 is the lost race (the
  sweep marked it), refused. The remover's person id rides no body. The
  sweep never reads the column: both bins clear at the window. The only
  frontend change at CK-63 was the decline confirmation's copy; the
  uploader's controls are CK-64's (the bullet below). Detail:
  `reference/backend/api-reference.md` (`POST /media/{id}/restore`),
  `reference/backend/media-pipeline.md` §5.16.
- Your own photographs (CK-64; frontend only): **the three acts, on the
  caller's own `ready` rows and nowhere else** — since CK-88 Send to bin and
  Delete permanently on a published photo of one's own in the photo viewer
  (the CK-88 bullet below), the binned row keeping Put back and Delete
  permanently — `Send to bin` (one click,
  undoable), `Put back` (the server decides where it goes; a hint from
  the reader's seat where the gathering requires approval) and `Delete
  permanently` (an inline second step with the bin record §7.1's sentence
  verbatim, `Keep it` beside it — never a browser dialog) — through
  `lib/media.ts::binMedia` and `binRefusalMessage`, the codes the
  contract and `not_pending` the lost race on all three. Never on someone
  else's row, the host included (the host's controls on someone else's
  row are CK-67's, and different acts — the bullet below); never on a
  failed or in-flight row. The
  bin's line counts the days the way back stays open (`binDaysLeft`,
  rounded up, never negative) and **never says a binned photograph is
  deleted, emptied or cleared after the window** — written while the sweep
  shipped off; it has been on since `(gt)`, 2026-10-19, and whether the
  line should now say so is a copy decision not yet made. A destroyed
  row leaves the
  list on the re-read and *Photo deleted.* says why. No backend change:
  every endpoint existed and was verified on the deploy before this
  phase. Detail: `reference/frontend/components.md`, the Photographs
  convention's personal-bin bullets.
- The gathering's bin (CK-66; backend only, no migration): **the host and
  co-hosts read it and restore from it, and the host empties it, one
  photograph at a time** (`decisions/2026-09-27-two-bins.md` §1, §4; the
  surface is the CK-67 bullet below). `_visible_media`'s `removed` branch
  has a second seat: **the host or a co-host sees a removed row whose
  RECORDED remover is someone other than the uploader** — a moderation
  removal or a decline — within the same window; the role test is
  **`_moderates`**, ONE named expression — the SQL `may_administer` — and
  `destroy` never reads it: it stays behind `_may_destroy` (the host, or the
  uploader for their own), so a co-host reads and restores and never empties
  (co-hosts §4 as amended). The bin's shape is **`_in_gathering_bin`** —
  `IS DISTINCT FROM`, never `!=`, because a guest upload's NULL
  uploader would make `!=` NULL and silently hide the row. **`?removed=true`
  on the media list is the bin as a view**: gathering-bin rows only,
  composing with `q`; NO organiser test is written on the flag — the
  criterion composed with visibility IS the test — so anyone else reads a
  200 and an empty list, never a refusal that confirms the bin exists
  (deliberately not the queue's 404); **the DEFAULT list excludes
  gathering-bin rows** while personal-bin rows stay in the
  uploader's default list; the two flags together are a 422. **The host's
  restore goes `live`, whatever the gate says** — review is the host's, so
  putting it back IS approving it (two-bins §4): the publication pair kept
  WHOLE where `published_at` is set (a rule-published row keeps its NULL
  publisher — a fact, not a blank), a declined never-published row stamped
  at restore time with the HOST's person id. **A co-host's restore passes
  through the gate**, as the uploader's restore of their own removal does —
  `pending` where the gathering requires approval, back in the host's queue
  and out of the co-host's sight, `live` where it is open. `destroy` needs
  nothing of its own here — the host reaches gathering-bin rows because the
  audience shows them: the per-photograph empty; no bulk empty exists. **The
  uploader of a row someone else removed still sees nothing, ever**;
  NULL-remover rows stay hidden from everyone; the keeper, invitees and
  strangers gain nothing; no count moves; the sweep clears both bins at the
  window. Detail: `reference/backend/api-reference.md` (the `removed` view;
  the restore section), `reference/backend/media-pipeline.md` §5.16.
- The host's side (CK-67; frontend only): **Remove from gathering, and the
  gathering's bin as the Removed view** — the surface for CK-66's backend
  (`decisions/2026-09-27-two-bins.md` §1–§4), for every ORGANISER: the host
  or a co-host, read from the body's `caller_role` (the CK-69 bullet below).
  `Remove from gathering` renders on someone ELSE's `live`, `ready` row —
  in the photo viewer since CK-88, where a published photo's acts are — and
  on no other — a pending row keeps the host's Decline (one act per state),
  an organiser's own rows keep CK-64's controls, anyone else is offered
  nothing — behind a deliberate second step whose sentence follows the seat
  and the gate (`takedownSentence`): the host reads "Only you and any
  co-hosts will be able to see this photo. You can put it back for
  30 days."; a co-host reads "Only the host and co-hosts will be able to see
  this photo." and then "You can put it back for 30 days." where the
  gathering is open, or "If you put it back within 30 days, the host will
  look at it again before anyone else sees it." where it requires approval —
  Remove it / Leave it, posting CK-54's `remove` through `binMedia`; the
  step shares a row with no other step. The **Removed view** ("Removed from
  this gathering") is a third view on the same list (`removed=true`, never
  both view flags, composing with `q`) in a view switch every organiser
  sees, and nobody else gets a switch at all; it has its own empty state
  ("Nothing has been removed from this gathering.") and every row in it is a
  gathering-bin row, whoever uploaded it, with the bin line by seat —
  "Removed from this gathering. Only you and any co-hosts can see it, and
  you can put it back for N more days." for the host, "Only the host and
  co-hosts can see it" for a co-host — on the personal line's clock, forms
  and ban. **Put back** is one click to `restore`, its hint saying everyone
  will see it again, or — on a co-host's restore where the gathering
  requires approval — that the host will look at it again. **Delete
  permanently** is CK-64's step with the same constant and sentence, to
  `destroy`, one photograph at a time — on someone else's row the host's
  alone. No bulk empty, no multi-select, no notice to the uploader (two-bins
  §8, open). The decline-on-a-live-row refusal points at Remove from
  gathering. Detail: `reference/frontend/components.md`, the Photographs
  convention's host-side bullets and the Co-hosts on the surface convention.
- Co-hosts (CK-68; migration 0027): **the host stays singular and stays the
  consent controller; a co-host is a row beside them**
  (`decisions/2026-09-03-co-hosts.md` §1–§5, as amended by two-bins §4).
  `gathering_co_hosts` — one row per (gathering, account), keyed on the
  ACCOUNT as `host_account_id` is, `added_by_account_id` as provenance, no
  delete rule anywhere, no capability column ever (one flag and a reserved
  list, never a permission matrix). **Two helpers, and every check in the
  backend is one or the other** (`api/gatherings.py`): `is_host` — the
  RESERVED set: `pending` visibility, the queue, publish, decline, the
  batch, the review switch (a co-host's `requires_approval_override` on
  `PATCH /gatherings/{id}` is a field-level 422 and the whole request is
  refused), destroying someone else's photograph, adding or removing
  co-hosts; `may_administer` — the host OR a co-host: the gathering's
  PATCH, occurrences, invitations, the full RSVP list, taking a published
  photograph down, reading the gathering's bin and restoring from it
  **through the gate** (`pending` where gated — only the host's restore is
  the host's approval). The loaders are `_gathering_for_organiser` /
  `_occurrence_for_organiser` and `_gathering_for_host`; no bare "admin"
  names a gathering role. **`api/media.py::_moderates` IS the SQL
  `may_administer`** and `_may_remove` is split into `_may_send_to_bin`
  and `_may_destroy`, so `remove` widened and `destroy` did not. **The
  three endpoints** (`api/co_hosts.py`): `POST /gatherings/{id}/co-hosts`
  (the host alone; the subject an accepted invitee named by the accepted
  invitation's id — the handle the host already reads; 422 codes
  `not_invited` / `is_host` / `already_co_host` / `account_deleted`),
  `GET …/co-hosts` (the organisers; display names and the handle,
  `is_self`), `DELETE …/co-hosts/{invitation_id}` (the host removes
  anyone; a co-host steps down; a co-host naming another is hidden).
  **`caller_role`** — `host` | `co_host` | `null` — on every gathering
  body; never the co-host list itself. Account deletion deletes the
  account's co-host rows beside relinquishing host; a co-host persists on
  a hostless gathering and still organises it (co-hosts §7,
  provisionally). A keeper who holds no accepted invitation cannot be made
  a co-host through this surface (recorded). The frontend is CK-69 (the
  bullet below). Detail: `reference/backend/api-reference.md` (Co-hosts
  router; the classification, one line per check).
- Co-hosts on the surface (CK-69; frontend only): **the role comes from the
  body, and every gated control reads one of two flags on purpose**
  (`decisions/2026-09-03-co-hosts.md` §4, §7 as amended; CK-68's
  classification, one line per control in `reference/frontend/components.md`'s
  Co-hosts convention). `lib/gatherings.ts::roleFlags(gathering.caller_role)`
  → `isHost` (the reserved set) and `organises` (the host or a co-host —
  the delegable set); anything else gates closed; **no surface compares
  account ids to decide a role** (`host_account_id` stays on the type and
  gates nothing). A co-host gets the edit form without the review switch
  (`gatheringPatch` never writes `requires_approval_override` for anyone
  but the host — the server refuses a co-host's whole body on it), the
  date controls, the Invitations section, the full RSVP list and its
  total, Remove from gathering, the Removed view and Put back from it
  (through the gate — the sentence and the hint say so where the gathering
  requires approval); the host alone keeps the review, Delete permanently
  on someone else's photograph, and choosing co-hosts. **Co-host management
  lives inside the Invitations section**: the list loads with the
  invitations; the host reads a hint saying what they hand over, makes a
  co-host from an Accepted row in one click (the accepted invitation's id
  — the handle the host already reads), and removes one behind a second
  step; a co-host steps down from their own row alone, behind a second
  step, and the page re-renders as an invitee's; refusals switch on the
  422's code (`lib/coHosts.ts`). **Every row in the Removed view is a
  gathering-bin row, whoever uploaded it**, and the copy that said "only
  you" now names the organisers from the reader's seat (the CK-67 bullet's
  restatement above). Nobody is told they were made or unmade a co-host —
  no notification exists (open, in the record). Detail:
  `reference/frontend/components.md` 1.23.0, the Co-hosts convention.
- A photograph that cannot be kept (CK-71; migration 0028): **a `failed`
  row says WHY, for the person, and its uploader can dismiss it**
  (`decisions/2026-09-06-media-pipeline-architecture.md` §6.5 as amended).
  `media.failure_reason` — `too_large` | `unreadable` | `upload_incomplete`
  | `interrupted`, nullable, no default — is written by the worker at the
  dead-letter in the SAME guarded statement as `failed` and `last_error`,
  set iff the row is `failed` (verifier-asserted), and **never derived from
  `last_error`** at runtime: `last_error` stays operator-only and rides no
  body; `failure_reason` rides every media body. **A `failed` row is
  visible to its uploader alone** — `_visible_media`'s second `status`
  term; the host no longer lists a guest's failed row and draws the media
  404 on it everywhere (the host's own failed row is still theirs; a guest
  upload's failed row is visible to nobody — the guest flow is unbuilt).
  **`POST /media/{id}/dismiss` deletes the row** — 204, the uploader's
  alone, 409 `not_failed` for a row that has not failed, the tags by
  CASCADE, no store call, no count moved, no bin, no window. The frontend's
  line and controls follow the reason (`lib/media.ts::failureMessage`,
  `failureRetry`): Choose a smaller copy / nothing / Try again, and Dismiss
  beside each, the uploader's only; the device-side lines are untouched.
  **The deploy's three `IMG_1721.jpeg` rows backfill to `unreadable`**
  (0028's INFO line reports the count per reason and the count left NULL —
  zero expected); a dead-letter by the OLD worker in the deploy window
  would land with a NULL reason and fail the verifier's line until
  classified by hand with the same prefixes. Detail:
  `reference/backend/media-pipeline.md` §5.17, `reference/backend/api-reference.md`
  (`POST /media/{id}/dismiss`), `reference/frontend/components.md`.
- Paid tiers (CK-73, the backend; CK-74, the screens; migrations 0029–0031):
  **two photo plans on Stripe — 100,000 photographs at $4.99 a month,
  300,000 at $9.99 — sold through Stripe-hosted Checkout and the Customer
  Portal, and the allowance read from a local row**
  (`decisions/2026-10-10-paid-tiers-on-stripe.md`). **Stripe owns the money;
  CoveyKeep owns the allowance**: `GET /billing` (the plan, Stripe's status,
  the period end, `ends_at`, `scheduled_change`, the allowance, `used`,
  `plans` and `next` — never a Stripe id, and no Stripe call),
  `POST /billing/checkout` (409 `already_subscribed` for an account already
  holding a paid plan), `POST /billing/portal` (404 with no customer) and
  the unauthenticated `POST /billing/stripe/webhook` — the signature
  verified over the raw body, the subscription FETCHED by id for the ten
  handled types (the four subscription and Checkout events, and the six
  `subscription_schedule.*` events, because a schedule can change without
  any field on the subscription changing) and upserted into `subscriptions`
  (the nudge, never the payload; out-of-order and duplicate delivery
  converge on Stripe's current state), one INFO line per handled event
  carrying the type and id and nothing else, and a subscription Stripe no
  longer holds answered with a 200 and one ERROR line naming the event and
  subscription ids, never the 503. **`ends_at`** is when the plan ends if it
  is ending — `cancel_at` when set, else the period end when the boolean is
  true — derived and never stored: under `2026-09-30.endive` the portal
  cancels through `cancel_at` with `cancel_at_period_end` left false, and
  migration 0030 stores `cancel_at` beside the boolean.
  **`scheduled_change`** is a downgrade waiting for renewal — the next plan,
  its allowance and the instant — from migration 0031's `scheduled_plan` and
  `scheduled_plan_at` (both or neither), which the upsert writes from the
  one fetch's four-level expansion (`schedule.phases.items.price`); null
  whenever `ends_at` is set, and never read by the allowance. **`used`** is
  the caller's own charged count (`keeping.account_usage`, the gate's
  reading) and **`plans`** the three offers with the prices from
  `keeping.PLAN_MONTHLY_PRICE_CENTS`. **`keeping.account_quota` reads the
  row and never calls Stripe** — `active` and `past_due` are paid (a card
  Stripe is still retrying keeps the plan; revenue recovery cancels after
  the final retry, and `canceled` is the free tier with nothing frozen,
  hidden or deleted), every other status is the free tier; no allowance is
  stored anywhere; the quota path, the upload path and the worker never
  import `stripe`. **Checkout offers cards only, and no Link**: every
  Checkout Session carries `allowed_payment_method_types: ["card"]`
  (Steven's decision of 2026-10-22: cards with Apple Pay and Google Pay
  riding them cover nearly everyone, and the list is fixed in code so
  sandbox and live match) and
  `wallet_options: {"link": {"display": "never"}}` (Stripe Link off by
  Steven's decision of 2026-10-21 — the card filter alone did not hide it);
  check `(jk)` confirmed on 2026-10-22 that Link is gone from Checkout and
  *Bank* with it, so the Dashboard's Link switch was never needed. **The
  screens** (CK-74): `/plan` and Settings → Your plan, every number from
  `GET /billing`; the keeper's own room refusal carries `keeper_space_full`,
  which the upload form's Get more space link to `/plan` hangs on; the
  return from Checkout is a wait on `/plan?checkout=complete`, never an
  error; an ending plan's Free card carries no cancel line, a failed read
  has Try again, and the waiting page has its heading and a way back.
  **Deleting an account reaches Stripe first**: the customer deleted — which
  cancels its subscriptions at once — BEFORE the anonymization transaction,
  refused with a 503 `billing_unavailable` and nothing anonymized if Stripe
  cannot be reached, the two billing rows deleted in the transaction. **Whether
  a deploy sells plans is `BILLING_MODE`** (CK-111): exactly `stripe` or `off`,
  any other spelling refusing to boot; `stripe`, the default, written in
  `render.yaml` as a plain value for the dev deploy; `off`, which
  `render.production.yaml` writes on `covey-keep-api-prod`, with no Stripe key
  there (Steven, 2026-12-03; CK-113), answers the Billing
  router's four routes 404 as an unknown path, sets `/auth/me`'s
  `plans_offered` false so the screens above are hidden (`/plan` the
  catch-all's screen), and needs none of the four values below. **Four
  dashboard values on `covey-keep-api` ALONE, required with no default while
  the mode is `stripe`, and shape-checked whenever set** —
  `STRIPE_API_KEY` (a RESTRICTED sandbox key, boot-checked to
  start `rk_test_`: a full-access `sk_` key and a live `rk_live_` key each
  refuse to boot naming the field), `STRIPE_WEBHOOK_SECRET` (`whsec_`),
  `STRIPE_PRICE_LOOKUP_100K`, `STRIPE_PRICE_LOOKUP_300K` — set in
  the dashboard before the push that first declared them, as any new one
  must be (the SESSION_SECRET / R2 ordering: a push made first crash-loops
  the API naming the first missing `stripe_*` field, fixed in the dashboard
  and never by relaxing the check), never on the worker. The webhook
  endpoint is registered at
  `https://covey-keep-api.onrender.com/billing/stripe/webhook` against the
  SDK's API version, `2026-09-30.endive` (`stripe==16.0.0`). **Test cards
  only, in the sandbox; live mode is its own gate** (record §13 — the boot
  check refuses a live key until it is discharged). A Checkout or portal URL
  is a bearer credential for a payment surface and is never logged; the
  `stripe` logger is held at WARNING, and the API's own log lines reach the
  deploy through `app/logging_setup.py` (the Gotcha below). Not built: the
  keeping flows that read `holds_paid_plan` (checkout's 409 is its one
  reader today), annual prices, a third plan, a trial, metering, a retention
  offer, notifications, live mode. Detail:
  `reference/backend/api-reference.md` (Billing
  router), `reference/backend/database-schema.md` (migrations 0029–0031),
  `reference/operations/deploy.md` (Stripe env surface).
- Groups 1 (CK-75; migration 0032): **a group is joined through one link the
  family shares — every join waiting for the admin's or a co-admin's yes —
  or an emailed invitation that admits directly; every member sees the
  member list; co-admins; leaving, removal and handing over; the keeper
  written at creation** (`decisions/2026-10-23-joining-a-group-and-co-admins.md`
  §2, §3, §5–§8; the screens are Groups 3; the belongs-to link is Groups 2a,
  CK-76 — the bullet below).
  **The link's token is never stored**: `<link id>.<MAC>` under the
  session secret (`security.py`), recomputed for any member on every
  read, never logged, in the URL fragment —
  `${APP_BASE_URL}/groups/join#token=…` — a route no bundle has until
  Groups 3, which since CK-75.1 the app's catch-all keeps exactly as it
  arrived, fragment and all, saying the page isn't available (until
  CK-75.1 it redirected to `/` and dropped the token — CK-75's finding 1,
  the CK-75.1 bullet below); rotating
  `SESSION_SECRET` kills every link as it kills every session. **No new
  environment variable**, nothing at Stripe, nothing in a dashboard.
  **Every check on the person spine** — `is_group_admin` (reserved:
  appointing and removing co-admins, handing over, opening the chat's past
  messages) and
  `may_administer_group` (the admin or a co-admin: renaming, approving
  and declining joins, the link, emailed invitations, removing ordinary
  members); the read audience a member or the admin. **Every group body
  carries `caller_role` and no longer `backup_admin_person_id`** — the
  column is retired, written by nothing, verifier-asserted NULL, and NOT
  dropped: the old instance selects it during the pre-deploy window, so
  the drop is a later contract step (UNMAPPED at CK-76 and DROPPED at
  0034, CK-77 — the bullets below; the verifier asserts its absence
  since). **Running a group and keeping it
  never touch**: no hand-over, promotion, leave or removal moves
  `keeper_account_id`. **The deletion leg** (`services/groups.py::
  lapse_group_roles`) promotes the longest-serving co-admin or NULLs the
  admin, deletes the person's co-admin rows and open join requests, keeps
  memberships. **The backfill's INFO line on the deploy is check `(jl)`'s**:
  `0032 backfilled groups.keeper_account_id from the admin's account: N
  group(s) …` — every group created through the API since 0022 whose
  creator still holds an account should be counted, and zero is a
  finding. The reaper's three new customers: invitations and links by
  `expires_at`, join requests by `decided_at`. Detail:
  `reference/backend/api-reference.md` (the Groups router, rewritten;
  the classification one line per check),
  `reference/backend/database-schema.md` (migration 0032; decision 48).
- A gathering in a group (CK-76; migration 0033): **the belongs-to link,
  written at last — any member creates a gathering IN a household group,
  the group's keeper keeps it, and every other member is invited by a
  row** (`decisions/2026-10-23-joining-a-group-and-co-admins.md` §4;
  `decisions/2026-09-02-groups-as-homes.md` §3; the archive record §6.1;
  `decisions/2026-10-04-a-groups-gathering-stays-in-the-group.md` §4, §9;
  the screens are Groups 3; the host's choice of who is invited — shared
  with, left out — is CK-77, Groups 2b, BUILT — the bullet below). `POST /gatherings` with a
  `group_id`: the caller's PERSON a member (`member_of`; else the GROUP's
  404, nothing written) and the group a HOUSEHOLD (else a 422 at
  `group_id`); one transaction writes `owning_group_id`, NO keeper of the
  gathering's own (the CHECK; `keep()` does not run — the group's keeper
  answers through the resolver's first rung, and **the upload gate
  charges that account**, its first real group subject), the creator as
  host, the dates, and one person-targeted `gathering_invitations` row
  per other live member, `invited_by` the creator
  (`services/groups.py::invite_group_members`). **Every member's place
  is a row, never a lookup**: leaving and removal change none of them. A
  newcomer gets rows for the group's UPCOMING gatherings when they join —
  both admission paths, one helper (`invite_newcomer_to_upcoming_gatherings`),
  `invited_by` NULL (the rule), never the past; upcoming is a date whose
  end is at or after now (a season with a date ahead, a date in
  progress). **Members only**: an emailed invitation to a group gathering
  is a 409 `members_only` before anything is written or sent, never a
  destination lookup — while its outside invitations are off, since CK-92
  (the bullet below). **The list is the read audience** — kept OR
  invited OR host OR co-host at CK-76, one statement (the CK-68 gap
  closed); since CK-77 invited OR host OR co-host OR shared with, the
  kept term gone — and
  `GET /groups/{id}/gatherings` lists the group's gatherings for its
  members; **`group`** (`{"id", "name"}` or null) on every gathering
  body. **Rung 3 of the publication ladder is reached through the home
  group**: `resolve_gathering` carries `template_default` from all three
  callers, and a household group's gathering resolves open from TEMPLATE
  (the same `live`). **`groups.backup_admin_person_id` is unmapped and
  not dropped** — DROPPED at 0034, CK-77, with its FK and the
  `alembic/env.py` `include_object` hook that passed it over until then. A gathering never moves between groups or
  gains one later. Detail: `reference/backend/api-reference.md` (the
  Gatherings router's group paragraph, `POST /gatherings`, `GET
  /groups/{id}/gatherings`, the Invitations router's members-only
  paragraph), `reference/backend/database-schema.md` (migration 0033;
  decision 49).
- Choosing who is invited (CK-77; migration 0034): **on a group's gathering
  each member holds one of three places, every one a row the host
  controls, and keeping lets no one in**
  (`decisions/2026-10-04-a-groups-gathering-stays-in-the-group.md` §4, §9,
  §10, §11; `decisions/2026-09-02-participation-terminology.md` §4, §5;
  `decisions/2026-09-27-keeping-explained.md` §5.11; the screens are
  Groups 3). **INVITED** is the person-targeted `gathering_invitations`
  row — logistics and memory; **SHARED WITH** and **LEFT OUT** are rows
  in `gathering_member_places` (`member_place`: `shared_with` |
  `left_out`), a SIBLING relation and never a kind on the invitation row,
  so a place row grants nothing until a read path opts in — `shared_with`
  is opted into by exactly `_gathering_for_memory` and `_visible_media`'s
  `live` branch, `left_out` by nothing (`services/chat_timeline.py::is_hidden`
  reads it only to say the gathering is hidden from someone). **Two read tiers**
  (`api/gatherings.py`): `_gathering_for_invited` (named
  `_gathering_for_read` until CK-77 — the host, a co-host, an invitee;
  the upload intent, RSVP, the publish batch) and `_gathering_for_memory`
  (the invited tier or a `shared_with` row; the detail and the media
  list), and **`caller_view`** — `full` | `memory` — on every gathering
  body: in the memory view `occurrences`, `rsvp_list_visibility`,
  `next_occurrence` and `occurrence_count` are NULL, withheld and never
  empty (the CK-30 precedent). **THE KEEPER IS NO AUDIENCE**: from CK-49b
  to CK-77 the resolved keeper was a term of the detail, the list and the
  `live` media branch; since CK-77 no audience criterion names a keeper
  column or the resolver — a keeper who is neither host, co-host, invited
  nor shared with draws the 404 a stranger draws, a gathering in their own
  group they are left out of included (the surprise party is for them) —
  and **the quota path is untouched**: `_enforce_limits` and
  `account_usage` still charge the resolved keeper for every photograph in
  what they keep. `keeps_gathering` has no caller and is kept for the
  storage screen; a pin fails if any router names it. **The host chooses
  at create** — `POST /gatherings` with `group_id` takes `invited` and
  `left_out`, lists of membership ids; the rest are shared with
  (`services/groups.py::place_group_members`); item-level 422s
  `not_a_member` / `is_host` / `duplicate`, nothing written on any — **or
  through the places routes**: `GET /gatherings/{id}/places` (who stands
  where, by membership id and display name; `place` null for a member
  with no row of either kind) and `PUT /gatherings/{id}/places/{membership_id}`
  (`{"place"}`; delegable; 409 `is_co_host` and 409 `has_answered` keep an
  invited member invited, 422 `is_host`, 409 `not_in_a_group` on a
  standalone gathering, the member 404 for a bad id). **Once chosen,
  chosen**: `gatherings.invitees_chosen` (default false, under the CHECK
  that keeps it off a standalone gathering) moves only toward true and
  decides a newcomer's place — an invitation row on a whole-group
  gathering, a `shared_with` row on a chosen one (both admission paths,
  one helper). **The upload audience is the invited tier**: a member only
  shared with sees the photographs and adds none. **The contract step**:
  `groups.backup_admin_person_id` is dropped at 0034 with its FK and the
  `alembic/env.py` hook (retired CK-75, unmapped CK-76). No notification,
  no screens, no sharing outside the group, nothing on a standalone
  gathering (its memory tier has no writer yet). Detail:
  `reference/backend/api-reference.md` (the Gatherings router's
  authorization paragraph — the two tiers — `POST /gatherings`'s two
  lists, the places routes, `GET /gatherings` and `GET /gatherings/{id}`),
  `reference/backend/database-schema.md` (migration 0034; decision 50).
- The catch-all keeps the address (CK-75.1; frontend, and two backend
  docstrings): **`<Route path="*">` renders `routes/PageNotAvailable.tsx`
  and never navigates** — the address a person arrived at stays exactly as
  it arrived, path, query and fragment, signed in or out — where until
  CK-75.1 it was `<Navigate to="/" replace />`, which replaced the whole
  address with `/` and sent a signed-in person on to `/home`: the group
  invitation CK-75 mints lost its `#token=` that way (check `(jo)`), and a
  tab on a stale bundle sent a typed `/plan` to Welcome (CK-74's checks).
  The screen reads nothing from the address (pinned by a source scan),
  asks the one service-worker owner for an update once on mount, and when
  a newer version has taken control (CK-8.1's `onNeedReload`) offers
  **Reload** — a plain reload of the same address, which the newer bundle
  then routes — above *This page isn't available* and **Go to CoveyKeep**
  → `/`. **The service worker has ONE owner**, `components/AppUpdateProvider.tsx`
  (`useRegisterSW` exactly once, pinned by a glob over every source file;
  `updateReady`, `dismissed`, `checkForUpdate`, the hourly and on-visible
  checks), read by the notice and by the catch-all through `useAppUpdate()`;
  `injectRegister: null` and `registerType` untouched, no reload ever
  forced. Under tests the plugin's virtual module is aliased to an inert
  stub in `vitest.config.ts` (the Gotcha below). Check `(jt)`, the update
  path, rides the next push that changes `frontend/`: a tab left on this
  bundle, a new route opened in it, the newer-version line, Reload.
- Your groups (CK-78; frontend only): **Groups 3a — the list, a group's
  page, its members, and running it**, the screens for CK-45's and CK-75's
  backend (`decisions/2026-10-23-joining-a-group-and-co-admins.md` §5–§7).
  Three routes behind `RequireAuth`, reached from the frame's Groups (the
  CK-82 bullet below; from Home's *Your groups* until Home was retired):
  `/groups` (one request; name, count, the caller's role; a real empty
  state; Try again on a failed read), `/groups/new` (one field, **no type
  control**, `group_type` never sent — headed *New group* since CK-86) and
  `/groups/:id`, the group's page — since CK-86 in the mockup's shape, with
  the member list with initials, renaming, co-admins, removal, handing over
  and leaving, beside joining's sections, on its People page,
  `/groups/:id/people` (the next two bullets and the CK-86 bullet below). **The role is the body's `caller_role` through
  `lib/groups.ts::groupRoleFlags`** — `isAdmin` for the reserved acts,
  `organises` for the delegable ones, anything unknown closed; no surface
  compares person ids. Every act but Make co-admin takes a second step
  inline on its row; a refusal lands on its row from its code; a 404 on
  either read is one not-found screen; nothing identifying is ever rendered
  — the membership id is the handle in calls alone. **`/groups/join` and
  `/groups/invitations/accept` are joining's landings** (the CK-79 bullet
  below), routes of their own outside `RequireAuth` that `/groups/:id` never
  captures, so a join URL keeps its fragment. Not built: the
  claim flow. Detail: `reference/frontend/components.md`, the Groups on the
  surface convention.
- Joining on the surface (CK-79; frontend only): **Groups 3b — the group's
  link, requests to join, emailed invitations, the two landings, and the
  sign-in return** (`decisions/2026-10-23-joining-a-group-and-co-admins.md`
  §2, §3, §12). The group page gained — on its People page since CK-86 —
  **Requests to join** (organisers:
  initials, name and the day asked; Approve behind a second step that says
  the person will see the members and the group's upcoming gatherings, and
  read the chat's past messages while those are open; Decline in one click) and **Invite people** (every member: Share the link,
  the day it stops working; organisers make it, replace it and turn it off,
  and invite by email with *Waiting on* — the one place an address shows,
  to organisers alone). **The link never leaves its call**:
  `lib/groupJoining.ts` hands the page `{ expiresAt, share }`, and `share`
  gives the URL to the device's share sheet or clipboard inside the click —
  never rendered, kept in state, logged or sent. **`/groups/join`** and
  **`/groups/invitations/accept`** are landings outside `RequireAuth`: the
  fragment consumed and parked across the sign-in round trip, the preview
  first; **joining and asking to join are each a press, never an opening**
  (Steven): signed in, each goes to Groups, where the card is (the *Look first,
  then join* bullet), and an emailed one sent to another address asks (the
  CK-101 bullet below).
  **The sign-in return**
  (`lib/returnPath.ts`): `RequireAuth` parks the path and query — never the
  fragment — of a gated page opened signed out, and `AuthCallback` lands
  there after the magic link; a sign-out or a 401 that ends a session parks
  nothing, and a sign-out clears what is parked. **A declined requester is
  not told**; the people who run the group are alerted that someone asked, and
  the one who asked that they're in (the alerts bullet). **Building is not using**:
  sending the link outside the household is the name gate's. Not built: a
  gathering's share link, texts sent by CoveyKeep, the contact picker, a QR
  code. Detail:
  `reference/frontend/components.md` 1.31.0, the Joining on the surface and
  Sign-in return conventions. Since CK-115 a code and a passkey land by the
  same return (the sign-in codes bullet below).
- Gatherings in a group (CK-80; frontend only): **Groups 3c — the group's
  gatherings, each member's place, the photos-only view, and the prompt to
  share** (`decisions/2026-10-04-a-groups-gathering-stays-in-the-group.md`
  §4, §9–§11). The group page lists its gatherings (`GET
  /groups/{id}/gatherings`) — as the strip since CK-86 — with **New
  gathering** for every member, which
  opens `/groups/:id/gatherings/new` — `GatheringNew` with the group's
  members: each member but the caller **Invited**, **Sees the photos** or
  **Kept a surprise** (Steven's words for the API's `invited`,
  `shared_with` and `left_out`, which stay the terms; `lib/places.ts`
  holds the one table). **Everyone Invited sends neither list** — the
  whole-group create, so a later newcomer is invited too
  (`placesBody`). **The photos-only view**: wherever `viewOf(caller_view)`
  is not `full`, the gathering page shows the header, one line and the
  photos — no dates, no RSVP, no upload, no date on a photo — and never
  reads or asks for what the view withholds. On a group's gathering the
  organisers get **Who it's for** (one tap, one PUT per change; a co-host
  stays Invited) and, once a date has started, **the prompt to share** for
  each member still kept a surprise; the Invitations section is co-host
  management alone, because every emailed invitation to a group's gathering
  is the 409 `members_only` while its outside invitations are off (the
  default; the backend since CK-92, the bullet below). **Nobody is told a place but an
  invitation**: someone invited is alerted that they were, where they have
  alerts on; no one is ever told they are kept a surprise, only see the photos,
  or were moved. Not built: calendar feeds and reminders before a date (the
  calendar is CK-90's and CK-91's), profile
  pictures; the two chats are CK-102's backend and CK-103's screens, and
  sharing outside the group, its setting, the line about who can see it (§6)
  and the alert CK-92's backend and CK-93's screens (their bullets below). Detail:
  `reference/frontend/components.md` 1.32.0, the Gatherings in a group
  convention.
- The look (CK-81; frontend only): **CoveyKeep's tokens, type and lifted
  cards, every screen in them, and its words unchanged** — the design
  merge's first phase (`decisions/2026-10-31-the-design-and-how-it-is-merged.md`
  §3; the design chat's snapshot and its handoff §2;
  `reference/frontend/theme-system.md` 2.0.0). **One token file is the only
  place a colour is named** — `src/styles/tokens.css`: the mockup's tokens
  under its own names (`--pg-*`, `--pg-events-*`, `--ck-*`) in a light block
  (`:root`, `[data-theme="light"]`) and a dark block
  (`[data-theme="dark"]`) carrying the same names, plus ten `--ck-*` tokens
  for the mockup's literals the app uses (the hero card's sheen, rule,
  track, tag, meter and button; the recommended badge's shadow); not
  `--ck-bezel` nor the landing page's `--ck-pledge-*` (the Gotcha below).
  **The accent is denim on plain charcoal** (Steven, 2026-12-25), in place of
  the mockup's teal: white words on it in both themes, and words and small
  marks in `--ck-active-ink`; the ground glow's tokens are at zero.
  **The theme is the attribute**: `index.html` carries `data-theme="dark"`
  statically, the default since CK-115.1; light is `data-theme="light"` —
  chosen on You and stored on the device since CK-82 (the bullet below) — and
  no stylesheet follows the device.
  **The type**: Source Serif 4, variable 400–600, self-hosted at
  `/fonts/sourceserif.woff2` with its SIL OFL 1.1 licence beside it, for
  headings, card titles, the brand name and the plan's numbers; the body
  the system stack. **The page** (`src/styles/base.css`): the paper grain
  (.09 in light, 0 in dark), a 3px accent focus outline, and motion that `prefers-reduced-motion` turns off.
  **The vocabulary** (`App.css`): every class kept — cards radius 18 and
  always lifted, pill buttons at 48px (small 40px; a submit or
  `.btn-primary` the denim pill, every other quiet, `.danger-button` red
  with its words), links in `--ck-active-ink`, fields radius 10, chips 999,
  a picture in its 4px mat at the card's corner less the mat, 14 (since
  CK-106; a 7px mat and 12 until then), a photo's thumbnail at 12; each
  screen one centred column, as before. **The screens the mockup draws in full** take its design with
  their own words: sign-in and its sent state (three matted, tilted prints
  — two stock photographs with no people and, in the middle, an AI-generated
  picnic of nobody real — the lockup and two columns from
  900px), the invitation landing and its checking state, `/auth/callback`'s
  waiting and failure screens, the notice's styling, and **Your plan**: the
  current plan on the hero gradient, *Current plan*, and **honey on the
  recommended card alone** (`.plan-card-recommended`); its lede reads
  *Space for the photos in the groups and gatherings you keep.* **The font
  and the images are served from the app's own origin and precached**:
  `workbox.globPatterns` keeps workbox-build's default
  `**/*.{js,wasm,css,html}` whole and adds `**/*.{woff2,webp}`;
  `injectRegister` stays `null`. **The icons are the quail** (CK-115.1): the
  tab's and an iPhone's linked in `index.html`, an installed app's in the
  manifest, whose two colours are the dark page's, read from `tokens.css` at
  build. The frame is CK-82's
  (the bullet below), covers on the surface CK-84's (the covers bullets
  below), the two lists' layout CK-85's (the two-lists bullet below), a
  group's page's layout CK-86's, a gathering's CK-87's (the two page bullets
  below), and the photo grid and viewer CK-88's (its bullet below). Detail:
  `reference/frontend/components.md` 1.34.0, the Styling convention.
- The frame (CK-82; frontend only): **the menu, the top and bottom bars,
  You with its theme switch, and Home retired** — the design merge's second
  phase (`decisions/2026-10-31-the-design-and-how-it-is-merged.md` §1.4,
  §3; the handoff §3; the mockup's screens 01, 02, 05 and 13). **One layout
  route carries every signed-in page**: `App.tsx`'s pathless route whose
  element is `RequireAuth` around `components/Frame.tsx`, the page through
  its `<Outlet />` with its own `<main>` — the two gathering lists and forms,
  a gathering's page, the groups list and form, a group's page and its
  gathering form, Settings, Your plan, You and `/home`; `RequireAuth`'s
  behaviour is unchanged. **The frameless routes stay outside** — `/`,
  `/auth/callback`, `/invitations/accept`, `/groups/join`,
  `/groups/invitations/accept`, `/tos`, `/privacy`, `/email-change`,
  `/account-deleted` and the catch-all. **Below 900px** — the window,
  through `matchMedia`, so the bars are absent on a wide screen rather than
  hidden, and absent on a chat's two addresses too (the chat's screens,
  below) — a sticky top bar (the 48px menu button, the quail's head and the
  product name from `brand.ts`), the bottom bar's tabs **Groups, Gatherings,
  Calendar and You** (58px, the current one tinted with `aria-current="page"`;
  Calendar since CK-91, the calendar bullet below), and **the menu as a drawer that is a modal
  dialog** — `role="dialog"`, `aria-modal`, the label *Menu*; focus moves
  in and Tab wraps inside it, the page behind is inert and does not scroll;
  Escape, the scrim and any navigation close it and focus returns to the
  menu button; closed, it is inert and hidden. **From 900px** the menu is a
  304px column, no bars, the frame pinned to the window so the menu and the
  page column scroll separately. **The menu** (`components/Menu.tsx`, One
  list): the brand, the sections (four since CK-91), *Your groups* (the server's order,
  its cover — the empty cover where none is set, since CK-84 — *{n} people*,
  *members* until CK-85) and *Gatherings coming up* (the full-view
  items still ahead, soonest first, at most five, the day in the profile's
  zone — *Thu, Oct 15*; a photos-only item never — since CK-85 the first
  five of Your gatherings' *Coming up*, through the one rule), each row opening its
  page directly — no chevron, pin, activity line or panel in this layout (Rail
  and panel, its second layout, is the CK-89 bullet below); an empty
  list leaves its heading out; a failed read is one quiet line with Try
  again; both lists re-read on every page change; the footer's initials,
  name, *Signed in*, a way to Settings and *a Paper Goose product*
  (`brand.ts`'s `MAKER_LINE`). **You** (`routes/You.tsx`, `/you`): the
  initials and name, *Initials until you add a profile picture*, Display →
  Appearance (**Light**, *Paper by day.*; **Dark**, *Easier on the eyes at
  night.*), Settings, Your plan with `planLine` from `GET /billing`, Sign
  out, and the maker's line; no Favorites (*Menu layout*, first under Display
  since CK-89). **The theme is
  stored on the device by `lib/theme.ts` alone** — `covey-keep:theme`,
  `light` or `dark`, anything else or a throwing storage dark (the default
  since CK-115.1) — and **applied before the first paint** by the one inline
  script in `index.html`'s `<head>`, which sets `data-theme="light"` for
  exactly `light`; no "match my device" (the Gotcha below). **Home is retired**:
  sign-in lands on `/groups`, `/home` forwards there inside the layout (a
  signed-out visit parks it), and Sign out lives on You. **The riders**:
  Settings' two forms are on the one mapper (`lib/formErrors.ts`,
  `components/FieldError.tsx`), the email form keeping *That doesn't look
  like an email address.* for a 422 on `new_email`; `EmailChangeResult`'s
  effect cancels on unmount; both *Back to your gatherings* links point at
  `/gatherings`. Not built (the calendar is CK-90's and CK-91's, their bullets
  below): a gathering's panel, pins,
  activity times,
  Favorites; covers on the surface are CK-84's (the covers bullets below). Detail:
  `reference/frontend/components.md` 1.35.0, the Frame, You and Theme
  storage conventions.
- Covers from photographs (CK-83a; migration 0035; backend only): **an
  organiser makes one of the published photographs a gathering's cover, or a
  group's, and the cover clears the moment that photograph stops being
  published** (`decisions/2026-10-31-the-design-and-how-it-is-merged.md`
  §1.3, §3 item 3). **The shape is a pointer on the subject** —
  `cover_media_id` (FK → `media`), `cover_set_at` (the cover's version) and
  `cover_set_by_person_id` (provenance, in no body) on each of `gatherings`
  and `groups`, all set or all NULL (the CHECK), with a partial index on the
  pointer. **Cleared, never resolved through liveness**:
  `services/covers.py::clear_covers_of` NULLs every pointer to a photograph
  in the transaction that removes it (`remove_media`) or marks it for
  destruction (`mark_for_destruction` — the destroy endpoint and the sweep),
  so a restore never brings a cover back; the module imports the models and
  SQLAlchemy alone. **The routes** (`app/api/covers.py`, no logger): `PUT` and
  `DELETE /gatherings/{id}/cover` for the host or a co-host, `/groups/{id}/cover`
  for the admin or a co-admin — the photograph one the caller can see
  (`_visible_media`, never widened), of the subject's own (`not_in_gathering`;
  for a group, from one of its gatherings — `not_in_group`), `ready` and
  `live` (`not_published`); the same photograph twice writes nothing.
  `GET …/cover/url?layer=` serves the subject's read audience — a gathering's
  memory tier, **a group's every member, including one who cannot see the
  gathering the photograph came from** (the organiser's judgement; CK-84's
  confirming step says so) — without asking `_visible_media`, and answers
  with no media id field; **no group body ever names the photograph**. **The
  lock order is the photograph, then the subject**: the set path reads the
  photograph `FOR SHARE` before writing the subject, as removal and
  destruction take it `FOR UPDATE` before clearing (the Gotcha below). Every
  gathering and group body carries `cover`; a cover change stamps no
  `updated_at`. **The screens are CK-84's** (Use as cover in a gathering's
  photo viewer since CK-88, Use as the group's cover behind its confirming
  step — the covers-on-the-surface bullet below); the private test notice's version 3, one text for
  both kinds of cover, landed at CK-83b, before them. Uploaded covers are
  CK-83b's (the next bullet); not built: a cover each person chooses for
  themselves. Detail: `reference/backend/api-reference.md` (the Covers
  router), `reference/backend/database-schema.md` (migration 0035; decision
  51).
- Uploaded covers (CK-83b; migration 0036; backend, and the notice): **an
  organiser uploads a cover picture from the device — the way a new group
  or gathering gets one — the worker processes it like a photograph and
  makes it the cover, and the latest act on the subject wins**
  (`decisions/2026-10-31-the-design-and-how-it-is-merged.md` §1.3, §3 item
  3). **A `cover_images` row is one upload and its job — a sibling of
  `media`, never a kind of it** (decision 52): in no media list, search,
  bin or queue, never `_visible_media`'s, and counted nowhere — not
  `photo_count`, not `total_bytes`, not `account_usage`. The subject points
  at a `ready` one with `cover_image_id`, at most one of the two sources
  (the widened CHECK). **Its keys are derived, under `covers/`, never
  `media/`** — `covers/<id>` in quarantine, `covers/<id>/web` and
  `/thumbnail` published — so its URL names no photograph; the quarantine
  rule is bucket-wide and every credential bucket-scoped, so no R2 change.
  **The routes** (`app/api/covers.py`): `POST /gatherings/{id}/cover/upload`
  and `/groups/{id}/cover/upload` for the organisers (the photographs'
  allowlist and 25 MB cap in the media router's words; a presigned PUT,
  never logged), `POST /cover-images/{id}/confirm` and `GET
  /cover-images/{id}` for the uploader alone. **The worker's second ladder**
  (`services/cover_ingest.py`, worker-only) mirrors the media ladder's
  rules, processes through `processing.render_cover_layers` — the
  photographs' own path, its web and thumbnail bytes equal a photograph's —
  deletes the original after `ready`, and runs **one job of each ladder per
  pass**, so a cover never waits behind a queue of photographs. **The latest
  act wins**: an upload intent, a set and a clear each supersede every
  upload in flight (a `processing` one only flagged — the worker never
  deletes an object it may still write, and settles it to `destroying`
  after its writes), and a set, a clear or a newer upload's `ready` retires
  the uploaded cover it replaces, whose objects the worker then destroys;
  until an upload is `ready` the old cover, or none, stands. **The lock
  order is the photograph, then the subject, then cover images** (the
  Gotcha below). Deleting the uploader's account leaves the cover (Steven,
  2026-11-01). **The private test notice carried one paragraph on
  covers**, from its version 3 until the published terms replaced it as
  version 7 at CK-112 (its bullet below). The surface is
  CK-84's (the next bullet). Detail: `reference/backend/api-reference.md` (the Covers
  router), `reference/backend/database-schema.md` (migration 0036; decision
  52), `reference/backend/media-pipeline.md` §5.18.
- Covers on the surface (CK-84; frontend only): **a cover on every group
  and gathering, set by uploading a picture or by using one of the photos,
  changed and removed by the organisers** — the design merge's fourth phase
  (`decisions/2026-10-31-the-design-and-how-it-is-merged.md` §1.3, §3 item
  4; Steven's answers and words of 2026-11-01). **One component,
  `components/Cover.tsx`** — a 42px thumbnail in the ring mat, or a page's
  cover card with the page's `<h1>` over the scrim; the layer follows the
  variant (`thumbnail`, `web`, never `archival`); no cover is the empty
  cover (the quail on the accent's pale tint, *No cover photo yet* on the card); a cover that
  has not arrived, or cannot be shown, the ground alone — on the menu's
  rows, the Groups and Gatherings lists (their rows; since CK-85 their
  cards, the featured card at the web layer and a grid card at the
  thumbnail layer — the two-lists bullet below), a group page's strip of
  gatherings (its Gatherings rows until CK-86), and at the top of a group's
  and a gathering's page — a group's at the mockup's measure since CK-86, a
  gathering's since CK-87 —
  the photos-only
  view included. **The image never carries its presigned URL beyond one
  fetch** (`lib/covers.ts::fetchCoverObjectUrl`, the CK-38 rule): minted
  through the cover URL route, spent with no credentials, held as a `blob:`
  URL. **One cache** keeps the menu from re-reading pictures on every page
  change — one entry per subject, id and layer at its newest `set_at`, a
  newer version revoking the older object URL, and every object URL revoked
  when the session changes (`lib/session.ts`'s `subscribe`); a page that
  lands a cover act tells the menu (`announceCoverChange`). **Change cover**
  (`components/PageCover.tsx`) is the organisers' — a gathering's host and
  co-hosts in the full view, a group's admin and co-admins — a frosted pill
  on the card over an inline panel: **Upload a picture** (intent, PUT,
  confirm, then the cover image read every `POLL_INTERVAL_MS` until `ready`;
  the old cover stands until then, and the upload finishes even after a
  navigation) and **Remove cover** behind a second step saying what happens
  (an uploaded picture deleted; a photo staying in its gathering). **In a
  gathering's photo viewer** (the opened photo until CK-88), on a published
  one alone: **Use as cover** for the gathering's organisers in one click, and
  **Use as the group's cover** for the group's admin and co-admins — the group
  read once, the first time the viewer opens from the grid — behind the step
  saying everyone in the group will see it, including people who cannot see
  the gathering. **No group's page or row names the photograph behind its
  cover**; refusals read the house line, never the server's words. The pages'
  layouts are CK-85's, CK-86's and CK-87's (the next three bullets) and the
  viewer CK-88's (its bullet below). Not built: *Kept by*, faces, pins, *Hosted
  by*, a cover each person chooses for themselves. Detail:
  `reference/frontend/components.md` 1.37.0, the Covers on the surface
  convention.
- The two lists (CK-85; frontend only): **the Groups and Gatherings lists
  in the mockup's layout — the featured card, More groups, Coming up, Past
  and the photos you can see** — the design merge's fifth phase
  (`decisions/2026-10-31-the-design-and-how-it-is-merged.md` §3 item 5;
  Steven's four answers of 2026-11-01). **The page column**: both list pages
  take the mockup's — up to 1180px, the words at the left — through
  `.list-screen` (`.page-column` since CK-86, which a group's page and its
  People page take too, and a gathering's page since CK-87) beside an
  unchanged `.auth-screen`, so every other
  page keeps the centred column until its phase; the page head puts the
  heading at the left and the primary button at the right. **Two variants of
  the cover component**: `hero`, the featured card at the web layer, its
  `<h2>` link and meta line over the scrim with **Open group** or **Open
  gathering** as a picture of a button; `tile`, a grid card at the thumbnail
  layer; the layer from one table, never `archival`; whole-card links, the
  lift, and the date badge in the profile's zone on a coming-up card alone.
  **Groups**: *Groups* and **New group**, no lede (pins and last-active
  ordering are not built), the first group in the server's order as the
  featured card and the rest under *More groups*, each with *{N} people* and
  the caller's role. **Your gatherings**, from the one list read: **one rule
  decides what is coming up — a full-view item whose next date starts at or
  after now — and the menu's *Gatherings coming up* is its first five**, so
  the two never disagree; a date in progress reads as past. The soonest is
  the featured card, the rest *Coming up*; *Past* most recent first, four,
  then **Show all {N} past gatherings** in place; **Photos you can see**
  after Past, every photos-only item with *You can see its photos* and no
  date. An empty section leaves its heading out. **The cards hold at every
  width since CK-87.2**: the featured card's picture is a least height, so a
  long name grows it rather than rising into its badge or off its top, and
  with no cover its empty cover is a row of its own above the words; a grid
  card's quail shrinks to fit its 4:3 frame where the frame is short (from
  375px up it is as it was); *Co-admin* never breaks at its hyphen; and an
  empty cover's title sits on a dark band (below). **The featured card opens
  from anywhere on its picture, with a cover or without, since CK-87.3**:
  CK-87.2's row put the words' box at the picture's foot, and while that box
  was positioned the link's `::after` covered the words' band alone, so with
  no cover a click on the quail, *No cover photo yet* or the picture above
  the words did nothing (the top 44px of the picture at 360, 123px at 1000,
  196px at 1440); with no cover the words' box is static, so the link covers
  the frame again — no box moved, the link no wider than the picture. A coming-up grid card
  with no cover still has its badge over the quail's tail — left as it is
  by Steven's answer, reported. **A count says *people*
  everywhere** — the cards, the menu and a group page's header — while
  *Members* keeps its word. Not built: pins, *Pinned*, *Active … ago* and
  last-active ordering, a past card's
  photo count and a span of days (no list body carries either); the Cards /
  Calendar switch is CK-91's (the calendar bullet below). Detail:
  `reference/frontend/components.md` 1.38.0, the two lists convention.
- A group's page and its People page (CK-86; frontend only): **the group's
  page in the mockup's shape — its cover, New gathering and People, and the
  strip of its gatherings — and Members, Requests to join, Invite people,
  rename and Leave on a page of their own** — the design merge's sixth
  phase (`decisions/2026-10-31-the-design-and-how-it-is-merged.md` §1.3, §3
  item 6; Steven's four answers of 2026-11-01). **The group's page**
  (`/groups/:id`): the cover card at the mockup's measure — the cover's
  `wide` variant, the page column's width, 16:10 on a phone and 3:1 from
  640px, the picture growing to hold a name that wraps — with the name, its
  `<h1>`, and *{N} people* over the scrim, and Change cover for the admin
  and co-admins as before; **New gathering** (the primary pill) and
  **People** (the quiet one), links for every member; then the Chat card
  (the chat's screens, below) and the strip,
  *Gatherings*: the group's gatherings as grid cards 168px wide, scrolling
  sideways, **in Your gatherings' order through the one rule** (coming up
  soonest first, past most recent first, then the photos-only ones), each
  card's one line the line a card's date reads everywhere, the badge on a
  coming-up card alone, a photos-only card with *You can see its photos*
  and no date — **at every width**, because this app's menu has no details
  panel to list them (Steven). **It reads the group, its gatherings, its
  photos and, once for the card, its chat — never the member list.** Add photos is left out (posting to a group is not
  in this arc), so New gathering is the primary. **The People page**
  (`/groups/:id/people`, inside the frame): the crumb back to the group by
  its name, *People*, the count and the role line, then Members, Requests to
  join, Invite people, Rename the group and Leave this group — **moved
  unchanged** in every act, step, refusal, read and word, the link still
  never leaving its call and the pending addresses still to organisers
  alone — the cards at 720px, and since CK-116 Past messages, the admin's
  alone, before Rename the group. **The New group form is headed *New group*.**
  **The page column is `.page-column`** (`.list-screen` until CK-86) on the
  two lists, a group's page and its People page — and a gathering's page
  since CK-87; every other page keeps the centred column. The photos in
  sections are CK-88.1b's (its bullet below). Not built: Add photos and
  *Posted to the group* (posting to a group),
  *Kept by*, the pin, member faces, *Active … ago*; the menu's
  People row is CK-89's, in Rail and panel; a gathering's page in the mockup's layout is CK-87's
  (the next bullet). Detail: `reference/frontend/components.md` 1.39.0, the
  group page and its People page convention.
- A gathering's page (CK-87; frontend, and one field on the gathering body):
  **the gathering's page in the mockup's layout — the crumb, the cover at
  the mockup's measure, Add photos and Edit gathering, When with each date's
  answer, and the page's cards in today's order** — the design merge's
  seventh phase (`decisions/2026-10-31-the-design-and-how-it-is-merged.md`
  §3 item 7; Steven's four answers of 2026-11-01). **The page**
  (`/gatherings/:id`, both views in the page column): **the crumb** — the
  group by name back to its page, or *Gatherings* back to the list — in
  place of the group line and *Back to your gatherings*; **the cover's
  `wide` card** with the title, its `<h1>`, the type and, for a memorial,
  *In memory of {name}* over the scrim, and **the date badge** on the
  soonest date still ahead — the full view's alone, none once every date
  has started (a date in progress past); Change cover as before. **The
  empty cover** — on a group's page too — **is a row of its own above the
  words** since CK-87.1: the badge, the quail and *No cover photo yet*,
  then Change cover in its own column; where the row is crowded — below
  412px with the badge and Change cover, below 357px with Change cover
  alone — the line drops beneath the badge and the quail, and the title
  starts below it, nothing overlapping from 320px up (until CK-87.1 fixed
  insets laid it over the picture, and at 360px the line ran into the
  title). **Since CK-87.2**: **over a set cover the words keep below Change
  cover**, as below the badge, so a long title grows the picture rather than
  running under the pill; and **with no cover the scrim is drawn on the
  words' own box** — on a page's card and a list's featured card alike — so
  a title's top line always sits in the dark band, at 3:1 or better in light
  however many lines it takes (until then 1.1–2.7:1, measured). **Add
  photos** — the invited tier's — **opens the device's picker in one
  press**: a handle on `GatheringMedia` clicks its file input inside the
  click, before anything is awaited, and Upload sends the chosen files as
  before. **Chat**, beside it, is a link to the gathering's chat for everyone
  in the full view. **Edit gathering**, the organisers', opens today's form
  beneath the actions. **When**: each date's line naming its weekday —
  *Sat, Jul 4, 2026, 4:00 PM – 11:00 PM*, a date that crosses midnight
  ending *– Sun, Jul 5, 1:00 AM* (CK-87.1; the mockup's form) — its place
  and map on one line, and its row — **the caller's own answer as a chip** (*Going*,
  *Maybe*, *Can't make it*, or *Not answered*), *RSVP and who's coming*
  (the block beneath the row, a second press closing it), and the
  organisers' date controls; **the chip follows a saved answer without the
  gathering read again**. The Chat card (the chat's screens, below), Photos
  (open on load since CK-88, the next bullet),
  Who it's for and the co-host or invitations section follow, the last two
  unchanged inside. **The photos-only view** keeps its shape — the
  crumb, the cover with no badge, its line, the photos — and still reads no
  date and no answer. **The backend's one field**: **`caller_response` on
  every date a gathering body carries** — the caller's own RSVP, matched by
  their person, read in ONE statement for all the body's dates
  (`app/api/gatherings.py::_caller_responses`), null on the create body's
  dates with nothing read, absent in the memory view, and not on the PATCH
  body, which carries no dates; nothing new disclosed or stored (the caller
  reads the same answer from the RSVP list), so the notice needs no new
  version. **A card's date is kept whole** on the two lists and a group
  page's strip — each date and time in a `.nowrap` element, the text
  unchanged — and `lib/gatherings.ts::listItemLine` is removed. Not built:
  *Hosted by* (not decided). Detail:
  `reference/frontend/components.md` 1.41.0, the gathering page convention;
  `reference/backend/api-reference.md` 1.44.0, `GET /gatherings/{id}`.
- A gathering's photos (CK-88; frontend only): **a grid of the published
  photos, opened in the photo viewer, which carries their actions** — the
  design merge's eighth phase, first half
  (`decisions/2026-10-31-the-design-and-how-it-is-merged.md` §1.4, §3 item
  8; Steven's answers of 2026-11-02). **The Photos section is open on
  load** in both views — no toggle — with its heading and the count of
  published photos (*{N} photos*, from the last All-view read made without
  a search); the photos-only view loads in two requests, the detail and the
  photo list. **The grid**: every published, ready photo a tile — a button
  holding its thumbnail and no control — 6 on a phone and 8 from 640px,
  then **See all N photos**, which shows the rest in place and stays; every
  match with a search; a tile not rendered mints nothing. **The photo
  viewer** (`components/PhotoViewer.tsx`): a modal dialog over the whole
  window — portalled into the body, the app's root `inert` beneath it —
  never a route: the bar (Close, the name over *{gathering} · {i} of {n}*,
  Full screen), the web layer with Previous and Next photo fixed on the
  stage (the arrows never move), *Added by {name} · {day}* (no date in the
  photos-only view), the tags, the state line, the acts and the strip; from
  900px the words in a 360px column; full screen on a click on the photo
  alone, zoom on a double-click or a pinch, the keys, Escape's three steps;
  the web layer only, never archival, at most three held; its Download
  fetches the full-size copy and shows nothing of it (the Download bullet
  below). **Opening it adds
  one history entry, its state `{ photoViewer: true }` and nothing else;
  Back closes it.** **The acts a published photo's row carried are the
  viewer's now** — Edit caption and tags, Send to bin and Delete
  permanently on your own; Remove from gathering on someone else's, for an
  organiser; the covers, the group's read the first time the viewer opens
  from the grid — with the same steps, sentences, refusals and calls; every
  other photo stays a row with its acts, and a row's thumbnail opens its
  photo alone, with no act; one that can't be shown keeps its button, with
  its line and *Retry* beside it. The group page's photos in sections are
  CK-88.1a's route and CK-88.1b's surface (the next two bullets); Download
  and the grid's select mode are CK-110's (the Download bullet below). Not
  built: Like, React and Favorite, share, video. Detail:
  `reference/frontend/components.md` 1.44.0, the Photographs convention.
- A group's photos (CK-88.1a; backend only, no migration): **the route
  behind the group page's photos in sections — each gathering's count and
  its newest eight published photos, in one read** — the design merge's
  eighth phase, second half, split in two at its kickoff (Steven,
  2026-11-03: CK-88.1a the route, CK-88.1b the surface;
  `decisions/2026-10-31-the-design-and-how-it-is-merged.md` §3 item 8).
  `GET /groups/{id}/media` (`api/media.py::list_group_media`), for the
  group's read audience (`_group_for_read`; everyone else the group's 404):
  `{"sections": [{"gathering_id", "published_count", "media"}]}` — a
  section per gathering of the group holding a published (`ready`, `live`)
  photo the caller can see, its newest `GROUP_MEDIA_PREVIEW` (8) as the
  gathering's own list's items to the same caller, `published_count` all
  of them, and the sections newest photo first. **The audience is
  `_visible_media`, ANDed with `ready`, `live` and the group in the same
  WHERE — never beside it**, so a member left out of a gathering, its
  keeper by keeping and anyone outside its memory tier learn nothing of it
  here, not even a count; **the count is never `gatherings.photo_count`**,
  the keeper's charge, which counts a binned photo. **One statement after
  the group's read**, however many sections (window functions; pinned). No
  gathering field but the id — the page joins to `GET
  /groups/{id}/gatherings` — no URL, no logger. When a person opens a photo
  there, the viewer reads that gathering's whole list (CK-88.1b). The group
  page's Photos are CK-88.1b's (the next bullet). Not built: *Posted to the
  group* (not in this arc). Detail: `reference/backend/api-reference.md` 1.45.0,
  `GET /groups/{id}/media`.
- A group's photos on its page (CK-88.1b; frontend only): **the group page's
  Photos, after the strip — each gathering's preview, opened in the photo
  viewer for viewing only** — the design merge's eighth phase, second half, its
  second part, which makes §3 item 8 whole
  (`decisions/2026-10-31-the-design-and-how-it-is-merged.md` §1.4, §3 item 8;
  Steven's six answers of 2026-11-03). **`components/GroupPhotos.tsx`** reads
  `GET /groups/{id}/media` once on its own key and joins it by `gathering_id` to
  the strip's list, handed down with its moment and its failure — **no
  gathering's list on load, and never the member list**. The head, *{N} photos ·
  newest first*, the sum of `published_count` over the sections drawn; **the
  sections in the server's order, never re-sorted, a section whose gathering is
  not in the list neither drawn nor counted**. **A cover set is a banner**
  (`Cover`'s `banner`: the web layer, 2:1 and 3.2:1 from 640px, a least height,
  the link over the whole of it — the words unpositioned, the CK-87.3 lesson —
  minted only as it nears the viewport, and the ground alone with its words on
  the full scrim while held back, on a failure or a 409); **no cover is the plain
  head** (Steven: most gatherings have none) — the name a link and the count line,
  **and the empty cover is never drawn in a section**. The count line is *{N}
  photos · Jul 4, 2026* on a full-view gathering that is not coming up and has a
  date, and *{N} photos* alone otherwise, nothing reading `next_occurrence` on a
  photos-only one. Then the preview, 6 on a phone and 8 from 640px, a tile not
  rendered minting nothing, and *See all {N} photos* on every section. **The
  arrival**: `/gatherings/<id>#photos` lands with every photo a tile and no second
  *See all*, the section in view and focus on its heading — `GatheringMedia`'s
  `arrivedAtPhotos`, read once at mount, **its one scroll waiting for the first
  read to settle** (run at mount it stopped short on a page not yet tall enough;
  jsdom cannot see that, the browser found it) and never run again, because a
  viewer closing pops back to the hash. **The viewer offers no act, to anyone, and
  reads nothing about the group's seat**; it opens at once on the section's eight
  and reads that gathering's whole list once per opening, its published photos
  replacing the set with the photo kept by id, the total it names
  `published_count` until the list lands (`PhotoViewer`'s optional `total`); a
  failed read stays on the eight, the photo gone from the list closes it and
  re-reads the sections once, and a late answer is ignored. *No photos yet. Photos
  added to its gatherings show up here.*, and *Some photos couldn't be loaded just
  now.* with Try again re-reading whichever failed. **Each load belongs to a
  group's id**, so moving between two groups' pages never flashes the empty line.
  **One copy of what the two pages share**: `usePreviewWide`, `useViewerEntry`,
  `useNearViewport` and `whoFor` moved out unchanged, the CK-88 pins green and
  unedited. Not built: *Posted to the group* and Add photos on a group's page (not
  in this arc), Like, React and Favorite, share, video; the viewer's Download
  is CK-110's (the Download bullet below). Detail:
  `reference/frontend/components.md` 1.45.0, the Photographs convention.
- A page keeps its place (CK-88.2; frontend only): **Back, Forward and a link to
  the page just left land where the person was, on every signed-in page** —
  before CK-89, and not an item of the merge record, because the mockup has no
  history to draw (Steven's three answers of 2026-11-04). **One rule, in the
  frame**: `components/useKeepPlace.ts`, called once, in place of the frame's old
  reset, and pages do not opt in. **It acts only when the pathname changes**, so
  the viewer's entries move nothing. **Three kinds of page, decided before the
  page mounts**: a return by history (`location.key` in the record), a return by
  a link (a new key, no hash, at the path of the page left to reach this one —
  the crumb above all, a tab or a menu row too, no link changed), and a new page,
  at the top of whichever scroller is active, at once, which the phone had never
  had. **A link with a hash always arrives.** Going back and forth between two
  pages keeps both places: group page → a gathering → its crumb → that
  gathering's card again opens the gathering where the person was in it. **The
  record is in memory alone**, gone on a sign-out or a reload, and is never stored,
  logged or sent, so the notice takes no new version. **A return is held**: the
  place is written at once and on every DOM change in the column until 5 s have
  passed, the person acts (`wheel`, `touchstart`, `pointerdown`, `keydown`), the
  pathname changes or the frame goes; a read slower than the window fails softly,
  where it clamped. **Back to a `#photos` entry lands at the place, not the
  heading.** **Past's *Show all* and a gathering's *See all* stay open on a return**
  and fold on a new visit. **A keyboard person's focus goes back to the link they
  pressed**, without scrolling, if it is still there and nothing else has it; a
  mouse or a touch sees no difference, by `event.detail`. `history.scrollRestoration`
  is `manual` while the frame is mounted. Not built: a reload or a discarded tab
  starts at the top, crossing a frameless page starts at the top, the place is
  pixels and not elements, the strip's sideways scroll, a search on a gathering's
  Photos, any caching of reads (Back still shows the loading state before the jump),
  and iOS Safari's gesture snapshot is unmeasured. Detail:
  `reference/frontend/components.md` 1.46.0, the A page keeps its place convention.
- Rail and panel (CK-89; frontend only): **the second menu layout and the
  setting that chooses it** — the design merge's ninth phase
  (`decisions/2026-10-31-the-design-and-how-it-is-merged.md` §1.3, §1.4, §3 item
  9, §7; Steven's four answers of 2026-11-06). **The setting**: You's *Menu
  layout*, first under Display — **One list** or **Rail and panel** — stored by
  `lib/menuLayout.ts` alone under `covey-keep:menu-layout`, exactly `rail` being
  Rail and panel; the menu follows at once, a sign-out leaves it, another tab
  takes it on its next load, and it never leaves the device. **One list is the
  default and is unchanged**: every row opens its page (Steven, 2026-10-31), no
  panel, no chevron; its nav and the panel's are named *Main*, the dialog stays
  *Menu*. **Rail and panel** is `.rail` beside `.panel`, each scrolling on its
  own, 358px from 900 where One list is 304, so the page has 54px less: the rail
  is the Home tile, each group's tile and `+`. **The panel is read from the
  address and the menu's two reads, never a second state** (`lib/frame.ts::panelOf`),
  so Back and Forward cannot disagree with it: a group's address and a gathering
  in that group show that group's panel, everything else Home's. **Home's panel**:
  the brand and the sections, *Coming up* in a group, at most four, and *Not in a
  group*. **A group's panel**:
  the back row, the cover, *Group page*, *Chat* (since CK-103), *Photos*,
  *Calendar* (since CK-91) and *People* — the menu's People
  row, whose line is the group's count — and *Gatherings*, whose rows open their
  pages directly; since CK-89.1 there is no facts line beneath the cover, because
  its *{N} people* was the People row's line word for word (Steven, 2026-11-07).
  **There is no gathering's panel** (Steven; §2's banner). **The menu reads its two
  lists and the chats with something new** (`GET /chats/new`, the dot's; the CK-105
  bullet), never `/members` nor a group's gatherings. **It re-reads at once after an
  act that changes what it draws with no page change** (CK-89.1): a rename, an
  approval and a removal on a People page, and Edit gathering's save and a date
  added, edited or removed on a gathering's page, each announce
  `lib/frame.ts::announceMenuChange` on success alone, and the menu reads its two
  lists once more, the old ones kept on screen until the new ones land; a refused
  act announces nothing, and an act that navigates needs nothing. **The drawer's one exception**:
  a plain press on the Home tile, a group's tile or the back row keeps it open with
  the page moving behind it, held in a ref in `Frame` and never in navigation
  state; every other navigation closes it. **Focus** lands on the back row, or on
  the Home tile from it, never scrolling. **`GroupPhotos` owns the arrival at
  `#photos`**, once per key, because `useKeepPlace` acts only on a pathname change;
  so *Photos* arrives from the group's own page too. **The strip stays at every
  width in either layout.** **The drawer's 10px is gone**: `:root:has(.tabbar)
  { scrollbar-gutter: stable; }`, so a page does not widen under the open drawer;
  with classic scrollbars below 900 its scrim stops at the gutter, reported. Not
  built: a gathering's panel, a panel in One list, pins, *Kept by* and
  *Active…*, a photo count on a past
  row, Favorites, a toast, and another tab following a choice before its next load
  or another person's act before the next page change. Detail:
  `reference/frontend/components.md` 1.49.0, the Rail and panel convention.
- The calendar (CK-90; backend only, no migration): **every date of every
  gathering the person is invited to, in a range of instants, and one
  group's** — the design merge's tenth phase
  (`decisions/2026-10-31-the-design-and-how-it-is-merged.md` §3 item 10;
  `decisions/2026-10-04-calendars-and-alerts-by-scope.md` §2; Steven's
  approval of 2026-11-07). **The Calendar router, the fifteenth**
  (`app/api/calendar.py`): `GET /calendar?from=&to=` (*My calendar*) and
  `GET /groups/{id}/calendar?from=&to=` (*the group's calendar*, after
  `_group_for_read` — everyone else, a member who has left included, the
  group's 404 byte-identical to a missing group's). **The audience is the
  invited tier exactly** — the host column, `co_hosts_gathering`, a
  person-targeted invitation row — and **never** a member only shared with,
  one left out, the keeper by keeping (CK-77) or a pending emailed
  invitation; no membership is read, so a member who has left a group keeps
  its dates on `GET /calendar`. **The range is half-open in instants**,
  `[from, to)`, each with an offset (a naive one a field-level 422), at most
  `CALENDAR_MAX_SPAN` (62 days); **the server never computes a day or reads
  a zone** — CK-91 places each date in the profile's zone. **`{"dates",
  "gatherings"}`**: each date the detail's date (`_occurrence_body` and the
  caller's own `caller_response`) plus `position`, its place among ALL its
  gathering's dates; each gathering once, in the order of its first date,
  with the list item's `id`, `title`, `gathering_type`, `cover` and `group`
  plus `date_count` and **`published_count` — `ready` + `live` ANDed with
  `_visible_media`, never `gatherings.photo_count`**, the keeper's charge.
  **One statement after the auth read** (and the group's), the window
  functions numbering every date before the range applies — pinned by the
  statement counter. No logger, no URL, nothing stored, no route of another
  router changed. The screens are CK-91's. Detail:
  `reference/backend/api-reference.md` 1.46.0, the Calendar router.
- The calendar on the surface (CK-91; frontend only): **its tab, the
  Cards/Calendar view on Your gatherings, and a group's calendar**, the design
  merge's eleventh and last phase, which makes the merge whole
  (`decisions/2026-10-31-the-design-and-how-it-is-merged.md` §3 item 11;
  `decisions/2026-10-04-calendars-and-alerts-by-scope.md` §2; the mockup's
  screens 06 and 07). **One component, `components/CalendarView.tsx`**, drawn in
  three places: the **Calendar** tab at `/calendar` — the bottom bar's third of
  four and a section of the menu in both layouts — a **group's calendar** at
  `/calendar?group=<id>`, reached from the group page's **Calendar** button and
  the group's panel's **Calendar** row (*This group's dates*), and the
  **Calendar** view on Your gatherings, chosen with *Show gatherings as* —
  **Cards** or **Calendar** — and stored on the device by `lib/gatheringsView.ts`
  alone (`covey-keep:gatherings-view`, a display choice never sent). **Every day is
  the profile's zone's.** **It reads CK-90's route alone, one request per shown
  month**, and draws every date the route answers: **who sees a date is the
  route's**, the invited tier. A date covers each day from its start to the
  instant before its end; the month card holds a button per day — covers on a
  phone, chips from 640px, each cover the thumbnail layer — and the day's list
  each date's time line, where it is, and **the caller's own answer while the
  date is ahead or the photos they can see once it is over**. **The selected day
  is the address** (`?day=`, written by replace), so moving adds no history
  entry and Back from a gathering lands on the same day; a group's calendar opens
  at its next date. *Nothing on this day.* waits for the month's answer. A group
  the caller cannot read is the group page's not-found screen. Not built: the
  feed, and reminders before a date and alerts of a change to one (the calendars
  record §3–§5; the next phase), a group picker
  beyond *Showing {name} only* and Show all groups, a week or a day view, a
  gathering's panel, and another person's answer followed before the calendar
  next mounts. Detail: `reference/frontend/components.md` 1.50.0, The calendar
  convention.
- Inviting people outside the group (CK-92; migration 0037; backend only):
  **a group's gathering is members only until someone turns its outside
  invitations on; while on, it takes emailed invitations from its
  organisers as a standalone gathering does, and turning it off removes
  the outsiders**
  (`decisions/2026-10-04-a-groups-gathering-stays-in-the-group.md` §5, §6,
  §11; `decisions/2026-10-23-joining-a-group-and-co-admins.md` §6, §9;
  Steven's answers of 2026-11-10). **The setting** is two columns on
  `gatherings` — `outside_invitations_since`, set exactly while it is on
  and the alert's version, and `outside_invitations_by_person_id` — under
  two CHECKs (both or neither; only on a group's gathering), deferred on
  the model so the list and the calendar never load them. `PUT
  /gatherings/{id}/outside-invitations` (`{"on"}`) and `GET` the same
  (what turning it off would do: the outsiders' display names and the
  count of pending invitations that still work — not consumed, revoked or
  expired, since CK-92.1 — no address) for **the gathering's host or a
  co-host, or the group's admin or a co-admin who can read it on the
  memory tier** (`may_change_outside_invitations`, classified in both
  tables) — a group organiser left out of the gathering draws its 404 like
  everyone else, and a standalone gathering is 409 `not_in_a_group`. **ONE
  LOCK**: the PUT, the invitation create, an acceptance on a group's
  gathering and — since CK-92.1 — the places route each take the
  gathering's row lock first (`_lock_setting`, `SELECT … FOR UPDATE`) and
  read the setting under it, so they take turns; no photograph or cover
  image is locked, so the cover lock order is untouched. **Off**, the
  create's 409 `members_only` stands, naming the setting. **An outsider**
  — a person with no membership of the group and no place on the gathering
  who accepts — holds an invitation row with `from_outside` true, the
  invited tier, and never a membership: the group's own routes answer them
  its 404. A member who accepts ends with one place, invited, and so,
  since CK-92.1, does a former member still holding a place row — not an
  outsider, so a turn-off leaves them alone (decision 53, amended).
  **Joining the group clears `from_outside`** (both admission paths), and
  nothing sets it back. **Turning it off**, in one transaction, deletes
  every `from_outside` row and revokes every live pending invitation, so
  no read path consults the setting (database-schema decision 53); answers
  are kept and leave the RSVP list, which shows the invited tier alone (a
  host who deleted their account is out of it too, by Steven's answer);
  turning it back on brings nobody back. **The detail body** carries
  `outside_invitations` (`{"on", "since", "by", "may_change"}`),
  `caller_in_group` and `outside_alert` — null on a standalone gathering —
  and `POST /gatherings/{id}/outside-alert/dismiss` keeps a member's
  dismissal on the server (`gathering_outside_alert_dismissals`, never
  reaped). **A co-host of a group's gathering must be a member**
  (`not_a_member`). No logger, no URL, no environment variable; the
  verifier at 458, its members-only line narrowed to live pending rows on
  a gathering that is off. The switch, the ask, the line, the alert and
  the turn-off confirmation are CK-93's (the next bullet). Detail:
  `reference/backend/api-reference.md` 1.48.0,
  `reference/backend/database-schema.md` (migration 0037; decision 53,
  amended at CK-92.1).
- Inviting people outside the group, the surface (CK-93; frontend only):
  **the switch and its two steps, the line, the alert, and an outsider's
  page** — the screens for CK-92's backend
  (`decisions/2026-10-04-a-groups-gathering-stays-in-the-group.md` §5–§7,
  §11 items 7 and 8; Steven's four answers of 2026-11-12). **The body
  decides**: `lib/outsideInvitations.ts::outsideFlags` is the one read of
  `outside_invitations`, `caller_in_group` and `outside_alert`, each flag
  true only for exactly the value that turns it on, so a body without them —
  a standalone gathering's — renders nothing new. **The card**
  (`components/OutsideInvitations.tsx`), *Invite people outside {group}*
  with a switch, for everyone the body says `may_change` — after Who it's
  for in the full view, after Photos in the photos-only view: **the switch
  never moves before the server has answered**; turning it on always takes
  its step (**Turn it on** / **Not now**); turning it off reads the preview
  on the press and never before, and asks — naming the first outsider, how
  many more, and whether invitations will stop working — only when it would
  name someone or stop one, otherwise one press (Steven's answer 3). While
  it is on, the gathering's organisers in the full view get the email form
  and *Waiting on* in the card — CK-25's, moved into
  `components/InviteByEmail.tsx` and shared with a standalone gathering's
  section — and a send the server refuses with `members_only` says it was
  turned off meanwhile and re-reads the gathering. **The page reads the
  roster once per reload** for the Co-hosts section and the card. **The
  line** (the record §6), for the group's members alone, is in the
  gathering's Chat card and at the top of its chat, and in the photos-only
  view, which has neither, at the top of the Photos section, in the mockup's
  tinted `.gline`. **The alert** (§5), beneath the cover card for
  whoever the body says `outside_alert`, names the opener — passive when
  their account is gone — and **Got it** posts the dismissal once, which
  the server keeps; nothing is stored on the device. **An outsider's page
  never reaches for the group**: its crumb is *Gatherings* and the photo
  viewer reads no group; an outsider's row in the Invited list reads
  *{name} · From outside {group}*, with no Make co-host. No backend change.
  **Since CK-93.1 a failed change puts focus back where it can be tried
  again** — a failed step's own button, the step still open; the switch
  after a failed one-press turn-off, Refresh, an already-off preview and the
  email form's `members_only`; Try again after a failed preview; Refresh
  after a 404; Got it after a failed dismissal — because Chrome drops focus
  to the body from the disabled control a press leaves behind; every move,
  a success's too, takes focus only from the body or from inside the card
  (the alert for Got it). **Every list that shows an invited address
  carries `.address-list`**, which wraps a long one inside its card: the
  outside card's and a standalone gathering's *Waiting on*, and the People
  page's Pending invitations. The line in the
  conversation when the setting changes is the chat's (its bullets below).
  The words the
  kickoff added beside the approved ones are approved as written (Steven,
  2026-11-12; the decision record 1.8.0, §11 item 8). Since CK-94 the card
  and the alert run on the shared focus hook (the next bullet). Detail:
  `reference/frontend/components.md` 1.53.0, the Gatherings in a group
  convention.
- Focus after an answer (CK-94; frontend only): **every act that waits on
  the server says where focus goes after its answer, success and failure
  alike**, on Settings, the gathering forms, a gathering's page and a
  group's People page — CK-93.1's fault, measured on every one of them first
  (Steven's answer of 2026-11-12): a press disables the control it was made
  on, or the answer removes or replaces it, Chrome drops focus to the body,
  and a keyboard person is left nowhere. **One hook**,
  `components/useFocusRequest.ts`, lifted from CK-93.1's card:
  `requestFocus(target)` holds the request in state, spent by one effect
  after the render that draws its target, and only where focus is on the
  body or inside the act's section (`mayTakeFocus`), so a person who moved
  elsewhere while it waited keeps their place; the outside card and the
  alert run on it. **The rule**: a 422 that names a field, that field; else
  the control pressed, if it is still there and enabled; else the control
  that carries the act on (the button that opens the closed form again, the
  field cleared for the next entry, the control that replaced the one
  pressed); else the section's heading. **A press that opens a second step
  goes to the step** — a group labelled by its sentence, **never its
  destructive button**, so a second Enter confirms nothing (until CK-94
  two steps opened on their own destructive button: a double Enter
  removed a co-admin or turned off the group's link) — and its keep button
  goes back to the opener; a navigation away needs nothing. **No act's flow,
  no word, and `disabled` stays** (`aria-disabled` weighed and not taken);
  Settings' three error lines and the passkeys' gained `role="alert"`, and
  *Saved.* `role="status"`. The photos came onto the rule at CK-95, every
  other surface that waits on the server at CK-96, their leftovers at
  CK-97, and Show co-hosts and the presses that take their own control away
  at CK-98 (the next four bullets). Detail:
  `reference/frontend/components.md` 1.57.0, the Focus after an answer
  convention.
- Focus after an answer in the photos (CK-95; frontend only): **a
  gathering's Photos section, the photo viewer, a group's photos and Change
  cover on the same hook and the same rule**, no change to either — the
  first of CK-94's named gaps. Measured first at 375, 64 of the 76 rows
  ended on the body, and **the viewer's three steps opened on their own
  acting button** (CK-88's `autoFocus`): Enter on Delete permanently and
  Enter again destroyed the photograph, on Remove from gathering took it
  down, on Use as the group's cover set the cover. **Each step now opens on
  itself** — a group labelled by its sentence — as a row's Decline, Delete
  permanently and Remove from gathering steps and Change cover's Remove
  cover step do, so the second Enter sends nothing; every keep button goes
  back to its opener. **The containers**: a row's act, the row; the
  section's own acts, the section; the upload form and the queue's batch,
  the form; the viewer's acts, its words column, and its Retry, its stage;
  a group's photos, their section; Change cover, its panel. **In the viewer
  a target is the photograph's only while it is on screen.** **THE ROW
  GONE**: where a success takes the row out of the view on screen, the act
  leaves a marker that only a read begun after it spends, once that read
  lands — never the poll already in flight, never at the act's answer — and
  focus goes to the row's own carry-on control where it is still listed,
  else in the queue the Publish of the row now in its place, in the Removed
  view that row's Put back, else the Photos heading; a re-read that fails,
  the section's Try again. A 422 on the files goes to the file input, on a
  caption to its field, on one photo of the batch to that row's checkbox
  (described by the error since CK-94), and since CK-96 on one tag to that
  chip's Remove; every other failure to the control pressed.
  **No act's flow and no word changed; `disabled` stays.** Found and left
  (the CK-95 report): *Decline it* never disabled, a gathering-bin row's
  destroy refusal reading the personal bin's line, a row's Remove from
  gathering seen only during a view switch — still left at CK-96 and fixed
  at CK-97 (the CK-97 bullet below); the fourth, a tag's 422 described by
  no field, fixed at CK-96. Detail: `reference/frontend/components.md`
  1.56.0, the Focus after an answer convention's photo tables.
- Focus after an answer, the rest (CK-96; frontend only): **every surface
  that waits on the server is on the rule now** — sign-in, Your plan, the
  group's link landing, every failed read's Try again, a gathering's three
  Cancels, Revoke's failure and a step at a phone's foot — on CK-94's hook
  and rule, unchanged. **A Try again**: when its read lands, the heading of
  what it read, or the `<h1>` of the screen it lands on, a not-found screen
  included; when it fails again, the new Try again — the menu's, the
  calendar's, both lists', a gathering's page and its Who it's for, a
  group's page and its strip, the group gathering form, the People page's
  four, Your plan's and the join landing's; a heading that becomes a target
  gains `tabIndex={-1}` and nothing else. **Four reads gained a Try again**
  (Steven, 2026-11-14): the RSVP block, the invitation list (one roster read
  behind the outside card, Invitations and Co-hosts, focus landing in the
  section whose button was pressed), the co-host list and Settings'
  passkeys. **Sign-in**: the sent card's heading; Use a different address,
  the address field; its three error lines alerts. **Your plan**:
  `already_subscribed` lands on Manage your plan once the plan read lands;
  the Checkout wait keeps Back to settings the same element. **The join
  landing**: a new screen's `<h1>`. **The three Cancels**: back on the
  button that opened the form. **Revoke's failure** (Steven, 2026-11-14):
  a line beneath that row's Revoke, an alert — *Something went wrong.
  Nothing changed — try again.*, or the network line — gone on the row's
  next press and on a re-read, focus on that Revoke. **The remove-date
  step's sentence** labels the step and is no longer an alert. **The
  phone's foot**: `:root:has(.tabbar) { scroll-padding-bottom: … }`, the
  bar's height and the safe area, in a block of its own beside the gutter's,
  so a focused step at the foot sits above the bottom bar; no
  `scroll-padding-top`. **The menu's Try again is described by its line**,
  not an alert. **CK-95's riders**: the Photos headings' own scroll margin;
  a load the page moved past while its body was read lands nothing and
  spends nothing; Use as cover and the editor's save (on landing) drop a
  photo's refusal line; a tag's 422 on its chip's Remove, which its error
  describes. **No act's flow and no word changed but Steven's two;
  `disabled` stays.** Its report's leftovers are CK-97's (the next
  bullet). Detail: `reference/frontend/components.md` 1.56.0, the Focus
  after an answer convention.
- Focus after an answer, the leftovers (CK-97; frontend only): **what
  CK-95's and CK-96's reports left, on the same hook and rule** (Steven's
  answers of 2026-11-14). **Your plan**: a refused `already_subscribed`'s
  line beneath that Upgrade at once, an alert; once the plan read shows a
  plan held, it moves beneath **Manage your plan**, no alert, Manage
  described by it and focused. **The co-host list's line and its Try
  again** draw whenever that read failed, the roster failed too. **You**: a
  Try again beneath the profile line, re-reading `/auth/me` into
  `updatePerson`, landing on the `<h1>` You. **The two invitation pages**:
  *The invitation couldn't be checked just now.*, an alert, with a Try
  again that runs the preview or the acceptance again (the second sentence
  dropped, Steven). **Decline it waits in its open step**, *Declining…*.
  **The Removed view's Delete permanently** passes the gathering's bin, so
  a refusal reads the gathering's line — no refusal today's server sends
  reads differently, so this is not visible on the deploy. **A view switch,
  or moving to another gathering, never draws the old list**: the list
  carries the view and the gathering it was read for, and until they match
  what is shown the section draws no rows, tiles, empty line or count for
  it. **The row's Remove from gathering is removed** (Steven): it showed
  only in that stale frame; the photo viewer's is unchanged. **A press that
  replaces itself with a form puts focus on the form's first field**: Edit
  this date and Add another date on Starts, a standalone gathering's Invite
  people on Email address. **No word changed but the dropped sentence;
  `disabled` stays.** Found and left: a group's gathering's Show co-hosts
  left focus on the body, opening a list with no field — on its heading
  since CK-98 (the next bullet). Detail:
  `reference/frontend/components.md` 1.57.0, the Focus after an answer
  convention.
- Show co-hosts and the review gate (CK-98; frontend only): **CK-97's one
  found-and-left line and a stale read in the Photos section**, on the same
  hook and rule (Steven's answers of 2026-11-16). **Show co-hosts**, on a
  group's gathering, puts focus on the section's heading, *Co-hosts*, at
  once; its list's read landing or failing moves nothing more. **The review
  gate and the poll read the list only while it was read for the gathering
  on screen**, any view: moved to another gathering, the last one's waiting
  rows open no *Awaiting your review* and its in-flight rows schedule no
  re-read of the new one. The queue's fallback rule is unchanged and now
  runs at once on a move to a gathering whose review is off, so the view is
  All, read once — **a stranded waiting photo included** (Steven), where the
  stale list had kept the queue view. **A press that takes its own control
  away**: the New gathering form's *Remove this date* on the Starts of the
  date now in its place, else the previous date's; a tag chip's *Remove* on
  the Remove of the chip now in its place, else the previous chip's, else
  *Add a tag*; and **Add tag** on the cleared *Add a tag* field. **No word,
  route, request or act's flow changed; `disabled` stays.** Detail:
  `reference/frontend/components.md` 1.57.0, the Focus after an answer
  convention.
- The touch area (CK-99; frontend only): **every control a person presses
  is at least 44 by 44 CSS pixels to the touch, at every width from 320 to
  1440, in both themes, and nothing is seen** — one block at the end of
  `App.css`, by class: the control a positioned box and a transparent
  `::after` reaching 44 by 44 about its centre (its own box where it is drawn
  larger, so a round control has its square's corners), naming no colour,
  the focus ring on the control. Where two controls sit closer than 44,
  neither passes the midpoint: a day's sides reach 1px, Map's foot 4.5px.
  Drawn to reach it (Steven's rulings of 2026-11-19): Who it's for's and the
  RSVP block's radio rows 44 tall; on a gathering's page Who it's for's
  member boxes in columns at least 18rem wide (two at 1180, three at 1440);
  the Photos view switch's wrapped rows 4px apart and a photo's two rows of
  acts 8px. Accepted under 44 (Steven): *Map* (44 by about 36.5), the
  notice's link inside the sign-in checkbox's label, and the calendar's days
  at 320 (38.3 wide). Two inputs no `::after` draws on — the queue's photo
  checkbox and the Photos upload's file chooser — each sit alone in a label
  with no words whose `::after` is the touch area, and in the queue view a
  waiting row's thumbnail sits 7px lower so the checkbox's square meets it
  (Steven, 2026-11-19). On the New gathering form **Add another date** puts
  focus on the new date's *Starts*; the group's settled cover line takes
  the possessive (`lib/possessive.ts`: *The Lees' cover is set.*). No route,
  read, request or body field changed; `disabled` stays. Detail:
  `reference/frontend/components.md` 1.59.1, the Styling convention.
- Sign-up by invitation (CK-100; backend, the notice and the sign-in card;
  no migration; the email a link and a code since CK-115, the next bullet): **an account is made only for an address holding a live
  emailed invitation, a reserved test address prints in the log in either
  mode, and the email mode is guarded at boot** — real email made ready to
  switch on, and not switched (Steven's approval of 2026-11-19;
  `decisions/2026-08-31-private-alpha-scope.md` 1.6.0, condition 3
  enforced by code). **`POST /auth/request-link`** sends the sign-in email to
  an address that holds an account, as before, and to an address with none
  only if it holds a live emailed invitation — a row in
  `gathering_invitations_pending` or `group_invitations_pending`, channel
  EMAIL, not consumed, not revoked, not past its expiry, matched on the
  normalized address (`api/auth.py::_live_invitation`) — or is reserved;
  anyone else is sent the invite-only note, *CoveyKeep is open by
  invitation*, with no link and no token. **`GET /auth/verify` asks again**
  before it makes an account, so an invitation revoked, expired or accepted
  by someone else since the request makes nobody: the uniform error, the
  consume rolled back. The 202 is byte-identical in every case but its
  `request_id`, fresh for everyone, and never gains a send-status field; the token row is written for a refused request
  too, so the rate limits count it. Since CK-111 two more ways in: a
  **group's live link** — the parked token sent as `group_link_token`, read
  only for an address admitted no other way, the token row keeping the
  link's id (`magic_link_tokens.group_link_id`) and never the token, and
  verify asking again whether the link is still live; signing up joins
  nothing, the request still waiting for a yes — and the **first account's
  invitation** (`account_invitations`, written by
  `scripts/invite_first_account.py` alone, refused once a real account
  exists, spent at sign-up). The note's first paragraph is the words
  Steven approved on 2026-12-03, its subject and second paragraph
  unchanged. An email change is unchanged. **Reserved test addresses** —
  example.com, .net and .org, and the `example`, `test`, `invalid` and
  `localhost` top-level names (RFC 2606, RFC 6761), each with every name
  beneath it — are decided by ONE function,
  `services/email.py::is_reserved_address`, never a substring test: their
  message prints in console form, link and all, in either mode, never sent
  to the provider, and they may sign up with no invitation; in provider
  mode no other address is printed, a hash prefix standing in. **A send
  never holds the event loop**: `send_email` is a coroutine every caller
  awaits, its provider call (a 10 s timeout) runs in a worker thread, and
  console mode and a reserved address print inline. **The mode
  is guarded** (`config.py`): `EMAIL_MODE` exactly `console` or `provider`,
  any other spelling refusing to boot; provider mode refusing to boot
  without `EMAIL_API_KEY` and `EMAIL_FROM`; `EMAIL_FROM` a bare address
  whenever it is set; each refusal naming the variable and never the value;
  the key shape-unchecked, because Resend's documentation states no prefix.
  **`render.yaml`** declares `EMAIL_FROM` (`hello@coveykeep.com`, a plain
  value), `EMAIL_API_KEY` (`sync: false`, held in `covey-keep-api`'s
  dashboard, never on the worker) and `EMAIL_MODE: provider`, the switch
  (the email bullet below). The smoke script,
  `python scripts/verify_email_delivery.py`, runs from the API's Web Shell
  with `EMAIL_MODE=provider` for that one command: one message with no
  link to an inbox the operator types, the adapter's status line and PASS
  or FAIL, nothing secret printed, no database touched — run before the
  switch, and again after any change to the key, the sender or the
  domain's records. **The private test notice took
  version 4** — version 3 with its photos paragraph's third sentence
  rewritten into three and its server-log paragraph replaced by one saying
  emails are sent through Resend; the published terms replaced the notice
  as version 7 at CK-112 (its bullet below), and the
  validator still reads `1 <= value <= TOS_VERSION`. **The deploy window**:
  Netlify usually goes live before Render, so a sign-in requested from the
  new bundle (sending 4) before the API has redeployed is a 422 for those
  minutes. The sign-in card says *a message from CoveyKeep is on its way*
  and adds *Not there in a few minutes? Check your spam folder.* No route,
  field, migration, dependency or verifier assertion changed. Detail:
  `reference/backend/api-reference.md` 1.49.0, the Auth router.
- Sign-in codes (CK-115; migration 0044; backend, the sign-in card and the
  terms): **every sign-in email carries a 6-digit code beside its link, typed
  on the page that asked for it; one record, two ways to use it, and only one
  of them works, once** (Steven's approval of 2026-12-22, Q1 (a); Hub
  `decisions/2026-08-20-sign-in-ergonomics.md` §1, BUILT; database-schema
  decision 61). **`POST /auth/request-link`**'s 202 carries `request_id`, a
  fresh id in every answer, so a code can be tried only by the browser that
  asked; the email's subject is *Your CoveyKeep sign-in code* and the code is
  its first line, never in the subject. **`POST /auth/verify-code`**, id and
  code in the body: the session in a 200, or a 409 — `wrong_code`,
  `code_locked`, `code_expired` — none saying whether an account exists.
  **The try is taken first**, by a guarded UPDATE committed before anything is
  compared, five a code (`MAX_CODE_ATTEMPTS`), so requests at once never get a
  sixth: never move the comparison before it. **Five wrong codes stop the
  code, never the link.** **Ten wrong codes a day for an address**
  (`services/code_limit.py`), in the API's memory alone, a hash of the address
  and times, a restart emptying it. The code is stored only as an HMAC under
  `SESSION_SECRET` over the row's id (`security.py::sign_in_code_hash`), and
  is logged nowhere but a reserved address's console print. A link and a code
  share one function, `api/auth.py::_redeem`. **The card** (`routes/SignIn.tsx`)
  never sends a code by itself and never focuses the field on opening;
  `lib/pendingSignIn.ts` keeps `{ requestId, sentAt }` on the device for 15
  minutes, never the address or a code, so a reload draws the card again;
  a sign-in, *Use a different address*, `code_expired` and the press on a
  landing's sign-in link clear it — the press, never the landing's opening.
  **One landing for a link, a code and a passkey**,
  `lib/signInLanding.ts::takeSignInLanding`, called in the handler before
  `signIn` and carried by SignIn's own redirect (the CK-76.1 Gotcha). An email
  change and a deletion keep their links alone. No environment variable.
  **The deploy window**: Netlify usually goes live before Render, so for those
  minutes a sign-in from the new page is a 422. Detail:
  `reference/backend/api-reference.md` 1.62.0; `reference/frontend/components.md`
  1.72.0, The sign-in code convention.
- An invitation asks when the address differs (CK-101; backend and the two
  invitation landings; no migration): **an emailed invitation — a group's,
  a standalone gathering's or a group's gathering's — opened by a signed-in
  account it was not sent to writes nothing and asks**
  (`decisions/2026-10-23-joining-a-group-and-co-admins.md` §3, AMENDED;
  FINDING 1 of CK-100's switch checks; Steven's approval of 2026-11-20).
  **`POST /invitations/accept` and `POST /group-invitations/accept`** take
  `AcceptBody` — the token and `confirm_other_address`, a strict boolean,
  false by default; `TokenBody` is unchanged, so the two previews and the
  group's link refuse the field. Since CK-119.2 the app calls them from this
  step alone. **Sent to the caller**
  (`api/invitations.py::sent_to_caller`, one copy) is an EMAIL row whose
  stored destination equals the caller's address normalized by
  `normalize_email`, exact. After the dead statuses, which answer first as
  before, and before anything is written or locked: not sent to the caller
  and not confirmed answers `already_accepted` where the caller is already
  in — a member, or holding an invitation row — with the token NOT consumed,
  and otherwise `{"status": "other_address", "group_id": null,
  "group_name"}` or `{"status": "other_address", "gathering_id": null,
  "gathering_title"}`: no token spent, no row, no place moved, no lock, and
  **never the destination**. Confirmed, it accepts exactly as before, a
  group's gathering through `_accept_into_group_gathering` unchanged. Every
  other answer keeps its keys. **The landings** draw the step
  (`components/InvitationStep.tsx`): the signed-in account's own name and
  address, never the invited one; **Accept as {name}** sends the token again
  with the confirmation; **Sign out and use the invited address** ends the
  session and leaves the parked token, so the landing runs again signed out
  — the preview, then Sign in to accept; both quiet pills; focus on the
  step's `<h1>`, never a button; a failed Accept keeps the step with the
  house line beneath it and focus back on the button. The gathering landing
  runs once per auth state, as the group landing does. **The deploy
  window**: a new bundle with the old API never sees `other_address` and
  accepts on opening, as before, for those minutes; an old bundle with the
  new API reads `other_address` as *That invitation link didn't work* and
  clears its parked token — the server wrote nothing, so opening the email
  again on the new bundle works, and the update notice offers the reload.
  Nothing stored, no log line, no route, the verifier at 458. Detail:
  `reference/backend/api-reference.md` 1.51.0 (both acceptances),
  `reference/frontend/components.md` 1.60.0 (the Joining on the surface
  convention's step).
- Look first, then join (CK-119.1, CK-119.2; migration 0048; backend, the landings and
  Groups): **every invitation link opens Groups and waits there, and nothing is
  accepted or asked without a press** (Steven's words of 2027-01-01; Hub
  `decisions/2026-10-23-joining-a-group-and-co-admins.md` §2, §3, AMENDED).
  `POST /me/invitations/open` says what a link is and never accepts it; `GET
  /me/invitations` lists what waits, in four kinds: an emailed `group` or `gathering`,
  found by the account's own address; a `group_link` this person opened or signed in
  from (`group_link_openings`: the link's id, never its token, gone with the link, on
  asking, joining, *Not now* or a deletion); and a `join_request` not yet decided. So
  each is found from any browser. The presses are the links' own (`redeem_*`,
  `ask_to_join`), never copies; anyone else's is the 404 of a missing one; **who
  decides is unchanged**. The card (`components/WaitingInvitations.tsx`) shows the
  picture, for exactly as long as it waits, who sent it and **the group's
  description** (`groups.description`, 1 to 500 characters, the admin's and
  co-admins'), and never a member, a gathering, a date, a photo or the chat. **The
  deploy window**: a new bundle on the old API can't open a link for those minutes, and
  says so with Try again; an old bundle on the new API accepts on opening, as it did.
  Detail: `reference/backend/api-reference.md` 1.68.0, the My invitations router;
  `reference/frontend/components.md` 1.79.0.
- Messages in the chat (CK-102; migration 0038; backend and the notice):
  **a group and a gathering each have a chat — messages, a 30-day hold for
  the people who run the place, and the lines the chat writes itself; its
  screens are the next bullet's**
  (`decisions/2026-11-21-the-chat-who-reads-it-and-what-it-keeps.md` §2–§9,
  §14 phase 1; Steven's approval of 2026-11-21, Q1–Q4 each as recommended).
  **Migration 0038** gives `posts` its first writer: `posts.kind`
  (`message`, `joined`, `outside_invitations_on`, `outside_invitations_off`),
  a body on a message alone, 1 to 4,000 characters, `removed_by_person_id`,
  `occurrence_id`'s `SET NULL`, and two indexes —
  `ix_posts_gathering_id_created_at_id` (the read) and
  `ix_posts_author_person_id_created_at` (the sending limit's count);
  and `gathering_type` gains `group_media` by `ADD VALUE`, named by nothing
  else in the migration (the CK-71 Gotcha). **A group's chat lives in its
  CONTAINER**: one `group_media` gathering a group, with no host, date,
  invitation, place, cover or outside setting, so no route but the chat's
  reaches it; `POST /groups` makes it in the group's transaction, and
  `services/group_chat.py::container_for` otherwise makes it under the
  group's row lock — in an admission BEFORE the membership's INSERT, whose
  key-share lock on the group that row lock would wait on; `POST /gatherings`
  refuses the type at its field. **The Chat router, the sixteenth**
  (`api/chat.py`): `GET` and `POST /groups/{id}/chat` for the group's
  members, each reading from the instant their membership began — or the
  whole chat while the group's past messages are open (the past-messages
  bullet below) — and only while it lasts: leaving ends it, coming back is a
  new window, and the admin's seat alone opens nothing; `GET` and `POST /gatherings/{id}/chat`
  for the invited tier (`_gathering_for_invited`), an outsider included,
  whenever invited; newest first by `(created_at, id)` with an opaque
  `before` cursor; a poll from `since` reaching back `CHAT_LOOKBACK` (10 s),
  so a message whose transaction began before the last read is still
  caught, at most 200 and then `truncated`; sending trimmed, 30 a minute,
  then 429 `too_many_messages`; and **`POST /messages/{id}/remove`** for the
  writer and the people who run the place — a group's admin and co-admins,
  a gathering's host and co-hosts — a guarded UPDATE whose rowcount decides,
  so two removes at once give one 204 and one 409 `already_removed`, and a
  line is 409 `not_a_message` (Q3a). **The hold**: a removed message leaves
  every other read at once, named in their poll's `removed`, and stays in
  place, marked with when, by whom, whether its writer deleted it and
  whether the caller took it out (`by_self`), for
  the people who run the place inside their own window until
  `removed_at + REMOVED_BIN` (30 days); the worker's sweep deletes it then
  (the sweep bullet above). **The join line** is written on both ways in,
  at the membership's instant in its transaction — never at a group's
  creation or for anyone already in (Q3b); **the setting line** on each
  change of a gathering's outside invitations, drawn for the group's
  members alone. No logger in the router, and no word, name or chat's id in
  any record; a database error under a send prints none either, since every
  engine under `app/` hides a statement's parameters (the API's and the
  worker's, pinned), and **a refusal never carries the value it refused**:
  every 422 FastAPI answers, on every route, is written by
  `app/refusals.py`, with no `input` and in ASCII, so a body that can't be
  written back is a 422 that prints nothing, never a 500 that prints it
  (pinned). Deleting an account keeps every post under *a former member*.
  **The private test notice took version 5** — version 4 with one paragraph
  on the chat after the covers paragraph; the published terms replaced the
  notice as version 7 at CK-112. **The deploy window**:
  Netlify usually goes live before Render, so a sign-in requested from the
  new bundle (sending 5) before the API has redeployed is a 422 for those
  minutes; the old instance serving during the pre-deploy names no post and
  never reads the new label. Reactions, what is new and typing are the
  bullet after next's, and the messages of a group's gatherings in its own
  chat the timeline bullet's. Not built: photos posted straight to the group, replies,
  editing, search, an archived group's chat and export. Detail:
  `reference/backend/api-reference.md` 1.53.0, the Chat router;
  `reference/backend/database-schema.md` 2.44.0, migration 0038 and
  decision 54.
- The chat's screens (CK-103; frontend, and two fields on answers that
  existed; no migration): **reading, sending, deleting and removing in a
  group's chat and a gathering's, and the ways in**
  (`decisions/2026-11-21-the-chat-who-reads-it-and-what-it-keeps.md` §14
  phase 2; Steven's answers of 2026-11-24 — a held message in look B, and
  the two steps saying what a press does and no more). **`/groups/:id/chat`
  and `/gatherings/:id/chat`** (`routes/Chat.tsx`; one screen,
  `components/ChatView.tsx`) are in the frame's layout route with **neither
  bar under 900px**; from 900px the menu's column stays and the chat fills
  the page column beside it (the CK-106 bullet). The header (Back,
  the cover, the name, *{N} people · Chat* or *{N} invited · Chat*), **the
  thread, the only scroller**, and the box fill what can be seen of the
  window — under 900px it follows `visualViewport`, so the box sits above a
  phone's keyboard — and the update notice covers none of them. **The
  check** (`components/useChat.ts`): 2 s after the last answer, 5 s after
  one that failed, never two at once, none while the tab is hidden and one
  at once on its return; its instant is the server's clock and never the
  device's, sent as `X-Chat-Since` and never in the address. **The merge**
  is one pure function in `lib/chat.ts`: the
  server's order to the microsecond, an id that left never back, a held
  message never replaced by a live copy of itself. In the photos-only view
  the address asks nothing for the chat and is the not-found screen, as a
  404 on any of its reads or on a send is; a late answer for another place
  draws nothing. **The notice** at the top is the group's approved line, one
  of two by its past messages; on a gathering, the line about who can see it for the group's members, read
  again when a setting line arrives, and *Everyone invited to this
  gathering can read this chat.* for everyone else, with a second line for the
  group's members on how its messages show in the group's chat. **Sending** leaves the
  box open while a send waits, so a phone's keyboard stays up and what is
  typed meanwhile is kept, with Send disabled and a second send refused: a
  201 takes the words that went out of the box and leaves what was typed
  after them, a refusal keeps everything, and a lost answer is checked for
  at once; Enter sends where a mouse and a keyboard are, and is a new line
  on a phone. **Delete** on your own message and **Remove** on another's where
  the message's own `may_remove` is true, each behind a step labelled by its
  sentence. **A held message is one dashed row in its place — what happened
  and *Show it* — its words out of the page until the press**, with the
  time and the days left when shown; the server alone decides who is sent
  one, and which are shown is the page's own state. **In the thread nothing
  another person does moves what is on screen**, an earlier page included
  (`components/useThreadScroll.ts`, by hand); where it opens, the caller's
  own send and the button to the newest are the CK-105 bullet's. One polite
  live region says
  what a check brought from other people. **Nothing of a chat is stored on
  the device, in an address or in a log**; a link opens only on a press and
  no preview is fetched. **The ways in**: the **Chat card** on a group's
  page and on a gathering's in the full view (`components/ChatPreview.tsx`,
  slim since CK-106 — its bullet; a failed read's Try again, and a 404 is no
  card), the **Chat**
  pill on a gathering's page for everyone in the full view, and the *Chat*
  row of a group's panel, whose *Group page* row now reads *Cover, chat and
  photos*; the photos-only view has none of them and reads nothing. **The
  backend's two fields**: `invited_count` on a gathering's detail and the
  setting route's answer, and no other body (the people holding an
  invitation row, not anonymized, the host aside; null in the photos-only
  view), and `by_self` on a held message. **The deploy window**: a new
  bundle on the old API reads neither, so for those minutes a gathering's
  header says *Chat* alone and the row of a message you removed yourself
  gives your name; an old bundle ignores both. No route, no log line and no
  migration, so no verifier run is owed. Not built: a photo button in the box
  and keeping unsent words; the second pair's screens are the CK-105 bullet's,
  and a gathering's messages and photos in a chat the timeline bullet's. Detail:
  `reference/frontend/components.md` 1.62.0, The chat on the surface
  convention; `reference/backend/api-reference.md` 1.53.0.
- Reactions, reading, what is new and typing in the chat (CK-104; migration
  0039; backend and the notice): **the chat's second pair, its backend; its
  screens are the next bullet's**
  (`decisions/2026-11-21-the-chat-who-reads-it-and-what-it-keeps.md` §4, §5,
  §8, §14 phase 3; Steven's answers of 2026-11-25, Q1–Q5 as recommended).
  **Migration 0039** makes `post_reaction_kind` by `CREATE TYPE` (`like`,
  `heart`, `laugh`, `surprise`, `sad`, `thumbs_up`, `celebrate`),
  `post_reactions` — one row a person, a message and a kind, going with its
  message by cascade — `posts.reactions_updated_at`, and
  `chat_read_positions`: a person's PLACE in one chat, the read's own
  `(created_at, id)` — a message's, or a photo's `published_at` and id —, never a
  time and never a foreign key.
  **Reactions**: `PUT /messages/{id}/reactions` (`{"kind", "on"}`, the kind in
  the body and so in no address) leaves or takes back one of the caller's own
  on a live message they can read, idempotent both ways, one guarded statement
  with the message's stamp in the same transaction; `GET` names who left each
  kind; a line is 409 `not_a_message`, a removed message the 404 for everyone,
  and none is left on one: deleting or removing a message deletes every
  reaction on it in its transaction, after its guarded UPDATE has taken.
  Every item carries `reactions`, by kind, the count — **null in a memorial's
  chat** — and whether the caller's is there, read in the item's own
  statement; a poll returns a message whose reactions changed. **Reading**:
  `PUT /groups/{id}/chat/read` and `/gatherings/{id}/chat/read`
  (`{"through"}`) move the caller's own place forward and never back, to any
  item they are shown now; reading never moves it, and no answer carries
  anyone else's. `GET …/chat?open=true` is the page at the first message they
  haven't read, or the first new photo, with up to 20 items before it, `first_unread`, `unread` (to
  100, then 100 or more) and `newer`, and `?after=<newer>` goes on to the
  newest; no place, or nothing unread, is the newest page. **Unread is other
  people's live messages alone** (Q1), and the photos they added are new in the same
  way and in no number, each read in either chat it shows in read in both (the
  timeline bullet). `GET /chats/new` answers the ids of the
  caller's chats with something unread, by the two doors' own rules, in one
  statement; a chat never opened is in it if anyone else has written there.
  **A place is deleted, by one function
  (`services/chat_reading.py::end_chat_access`), in the transaction that ends
  its person's reading**: leaving or being removed from a group, a place
  moving off *invited*, the outside setting turning off, and `unkeep`, which
  no route calls (an account's deletion takes every place at once,
  `forget_in_every_chat`); the typing entry goes with it. The mark takes the
  row that lets its person read `FOR SHARE` and asks again under it, so none
  outlives their way in. **Typing** has no route and no row: the poll's header
  `X-Chat-Typing: 1` (exactly `1`, on a poll alone, else a 422 at
  `x-chat-typing`) notes the caller in `services/chat_typing.py`, in memory,
  read for 6 seconds, and every poll answers `typing`, the other people's
  names, oldest first, to the people who can read that chat — so no address
  and no access line says anyone typed. **The API is one process**
  (`render.yaml`), which that rests on. **One request a check**: a poll may
  send its instant as `X-Chat-Since` in place of `since`, and CORS answers
  `max_age` 7200, so a preflight is asked for once in two hours an address
  where the browser allows it. Deleting an account deletes the person's
  reactions (stamping the live messages they were on), places and typing
  entry. Nothing logged. **The private test notice took version 6**, its
  last — version 5 with one sentence inside the chat's paragraph and one
  paragraph after it; the published terms replaced it as version 7 at
  CK-112, the validator still `1 <= value <= TOS_VERSION`. **The deploy window**: Netlify
  usually goes live before Render, so a sign-in requested from the new bundle
  (sending 6) before the API has redeployed is a 422 for those minutes; the
  old instance serving during the pre-deploy names neither table nor the new
  column; an old bundle ignores every new field; and its migration meant the
  verifier was owed on that deploy. Not built: replies, and
  "seen by", which stays out. Detail: `reference/backend/api-reference.md`
  1.54.1, the Chat router;
  `reference/backend/database-schema.md` 2.45.1, migration 0039 and decision
  55.
- The chat's second pair on the surface (CK-105; frontend only): **reactions,
  where a chat opens and what holds it still, the button to the newest, the
  reading place, the dot and typing** — the screens for CK-104's backend
  (`decisions/2026-11-21-the-chat-who-reads-it-and-what-it-keeps.md` §4, §5,
  §8, §14 phase 4; Steven's answers of 2026-11-26, Q1–Q5 as recommended and
  the words as drafted). **Where a chat opens**: the first read is
  `?open=true`; with `first_unread` set the *New messages* line is drawn above
  that message at the top of the thread's view, the read ones above it, or the
  thread is at its foot where what is below is short; with none, at the
  newest. The line stays where it was drawn for the page's life. While `newer`
  is set a sentinel at the loaded end (an `IntersectionObserver`) reads
  `?after=` one page at a time, added below without moving the view, and a
  check adds nothing across the gap. **What holds the thread still**: nothing
  another person does moves what is on screen, at the foot as anywhere — an
  arrival, chips growing a row, a held row, a newer page, typing — the topmost
  entry kept in place and the list watched by a `ResizeObserver`; only
  opening, the caller's own send (brought into view whole, or its top at the
  view's top where it is taller), the button to the newest, *Show earlier
  messages* and the person's own scrolling move it, and the thread's own size
  changing while its newest is in view keeps the newest in view. **The button
  to the newest** (`.jump`, 44px, over the thread alone) shows while the last
  entry's foot is more than 48px below the view or `newer` is set, with **its
  dot** while a live message or a photo from someone else is below the view, neither seen
  nor reached when the chat opened; a press reads the newest page first across
  a gap, and focus goes to the thread. **The reading place**: an entry is seen
  when, with the tab visible, its foot has been in the view or it has filled
  the view; one `PUT …/chat/read` carries the newest seen, when later than the
  last sent, at most once a second, never two at once, one still owed with
  `keepalive` as the tab is hidden or the page goes, and nothing on opening or
  for what comes into view while hidden. **Reactions** on a live
  message, the caller's own included, never on a line, a held row or a Chat
  card: chips in the server's order, the count unless null (a memorial's
  chat), no total anywhere; **React** opens the picker's seven and *Who
  reacted* beneath it, read as it opens (Q2); one press at a time, its answer
  replacing the item's. **Typing** in the header in place of the count (Q1); a
  check says `X-Chat-Typing: 1` while the box's words changed in the last four
  seconds. **One request a check**: the instant rides `X-Chat-Since`, so the
  address never changes and its preflight is kept two hours. **The dot**
  (`lib/chatsNew.ts`, `components/NewDot.tsx`): one store in the page's memory
  of `GET /chats/new`, read beside the menu's two reads, at once on the tab's
  return and every 60 s while it is visible (Q4), never while it is hidden;
  drawn on One list's rows, Rail and panel's tiles and rows, a group panel's
  *Chat* row and both Chat cards — where since CK-106 it agrees with the
  card's line — and never on the lists' cards or the tabs, nor as a count. **Nothing is stored on the device**; the place moves only as
  messages are seen, and no notice version is owed (version 6, read against
  the screens sentence by sentence). **The deploy window**: the API it reads
  is CK-104's, already live, so there is none; a tab on the old bundle keeps
  CK-103's screens until the update notice's Reload. Not built: a photo
  button in the box; never in this arc "seen by", nor a count of unread messages
  anywhere but the Chat card's line (CK-106) and a hidden gathering's link. Detail: `reference/frontend/components.md` 1.62.0, The chat's
  second pair on the surface convention.
- Polish before the family (CK-106; frontend only): **a thinner mat, a slim
  Chat card, and the chat across the page column on a computer**
  (`decisions/2026-11-21-the-chat-who-reads-it-and-what-it-keeps.md` §8;
  Steven's answers of 2026-11-28, every one as recommended). **The mat** is
  `--mat`, 4px (7px until then), and a picture inside it — a page's cover
  card, a list's featured and grid cards, a group's photo banner — takes the
  card's corner less the mat, `calc(var(--r-card) - var(--mat))`, 14px; a
  photo's thumbnail keeps `--r-photo`, 12. **The Chat card**
  (`components/ChatPreview.tsx`, `lib/chat.ts::cardNews`) is one row: the
  bubble, with the dot on its corner while something is new; *Chat*; one
  line; **Open chat**, its one link, described by the line — and on a group's
  gathering the line about who can see it beneath. Its one read is the open
  read (`?open=true`, which moves no place): the line is *{N} new messages*
  — *1 new message*, *100 or more new messages* at the API's cap — in strong
  words where the read counts what the caller hasn't read; *New messages*,
  no number, where the dot's store alone says so; *New photos* where only
  photos are new, and *and new photos* after the number where both are; *No new
  messages* otherwise; *No messages yet.* with no live message and no photo; and, while the page
  reaches the newest, *· the newest from {name, or you}, {time}*, never a
  line the chat wrote, a held message nor a hidden gathering's link. **The dot and the line agree** once
  the read has landed; before it, or after a failure, the dot is the store's.
  When the store turns this chat new while the page is open, the card reads
  once more, its line standing until the answer; nothing else reads it. No
  entries, no box, and no count anywhere else but a hidden gathering's link; a gathering's Chat pill is
  kept. **The chat from 900px** fills the page column's width and height
  (until then 820px wide and centred): its header's and foot's rules run to
  the window's edge, the thread keeps the messages, the box and the button to
  the newest in a centred measure, 820px as before, and the room at the right
  stays empty; under 900px nothing changed, the thread's scroll rules and
  what moves the reading place included. Nothing stored, no route, field or
  request but the card's open read, and no word but the card's. Detail:
  `reference/frontend/components.md` 1.63.0, the chat conventions;
  `reference/frontend/theme-system.md` 2.2.0.
- The memorial shelved, and a deleted photo's words deleted with it
  (CK-108; migration 0040; backend and frontend): **nobody can make a
  memorial, and a photograph deleted for good keeps no file name, caption
  or tag** (Steven's decisions of 2026-12-03; Hub
  `decisions/2026-09-20-the-bin-counts-and-empties.md` §7.2 as amended,
  `reference/backend/database-schema.md` decision 56). **Shelved, not
  retired**: `POST /gatherings` refuses `memorial` at `gathering_type`
  beside `group_media`, *A memorial can't be created.*, with a name or
  without, alone or in a group, and the New gathering form offers
  `OFFERED_GATHERING_TYPES`, the seven others; `GATHERING_TYPES` keeps the
  label, so a memorial made before still reads *Memorial* on its page, its
  edit form and its chat, and everything that serves one — the ceiling,
  the keeper exemptions, the CHECK, the enum label, `isMemorial` — stays,
  reached by no create. **The words go at the mark**:
  `mark_for_destruction` clears `filename` and `caption` in its guarded
  UPDATE and deletes the photograph's `media_tags` after it, in its
  transaction, so Delete permanently and the sweep clear them through the
  one copy and a destruction that stalls at `destroying` holds none; a
  refused mark writes nothing. Migration 0040 cleared every photograph
  already at either rung (`status::text`, the CK-71 Gotcha), its INFO line
  two counts, its downgrade restoring nothing, and the verifier's line
  says none keeps a word. **A 5xx on a chat send is a lost answer**
  (`lib/chat.ts::sendMessage`), checked for at once as a dropped
  connection is. A migration, so the verifier is owed on the deploy (head
  0040, 502).
- Deleting an account takes a link from its email (CK-109; migration 0041;
  backend and frontend): **Settings asks and deletes nothing; the account is
  deleted only on the press on the page the link opens** (Hub
  `decisions/2026-08-19-content-removal-and-account-deletion.md` §5.1 item 2,
  BUILT; database-schema decision 57). **`POST /me/account-deletion`** — a
  live session, no field — reaps, limits a person to 5 in `RATE_WINDOW`,
  expires their outstanding link, writes an `account_deletion_requests` row
  (a person's id, a token's hash and three times: no address, no IP, no
  session), commits, then sends one email to the account's OWN address, the
  link `${APP_BASE_URL}/account-deletion#token=<raw>`: the token in the
  FRAGMENT, which rides no request, so a mail scanner fetching it sends no
  token anywhere. **The page** (`routes/AccountDeletion.tsx`, frameless,
  outside `RequireAuth`) reads the fragment once and drops it from the
  address, holds the token in memory alone, and previews on opening
  (**`POST /auth/account-deletion/preview`**, unauthenticated, the token in
  the body: `ready` with the address, or `used`, `expired`, `invalid`),
  which changes nothing. **Delete my account** posts
  **`POST /auth/account-deletion/confirm`**: a dead link a 409 with its code;
  Stripe first (`services/account_deletion.py::close_billing`), a refusal a
  503 with the link unspent; then ONE transaction — the guarded consume, the
  deletion contract (`delete_account`, moved unchanged from the retired
  `POST /me/delete`) and every other link of the person — and 204, the
  consumed row kept until the reaper takes it, so a second opening reads
  *already deleted*. A 204 navigates to `/account-deleted` with the one-shot
  signal only when the device is signed in as the account deleted. **An email
  change voids a waiting link.** Nothing logged; no environment variable.
  The verifier is owed on the deploy (head 0041, 508). Detail:
  `reference/backend/api-reference.md` 1.57.0;
  `reference/frontend/components.md` 1.66.0, the Destructive sections
  convention.
- Download (CK-110; no migration; backend and frontend): **any photo a
  person can see, at full size, one or several** — the launch inventory's
  row 3, in place of export for going live (Hub
  `decisions/2026-08-20-export-architecture-and-consent-channel.md`,
  SUPERSEDED IN PART; Steven's Q1 to Q3 of 2026-12-04). **The full-size
  layer, never served before, is served as a download and only so**:
  `POST /gatherings/{id}/media/downloads` (1 to 100 ids) mints one
  presigned GET of each photograph's archival layer through the serve
  credential — no fourth credential, no R2 change — to **whoever can see
  the photo**: the gathering on the memory tier, then `_visible_media` in
  the same WHERE as the gathering, the `ready` rung and the layer, never
  beside it; refused whole at the first entry that fails, one code
  (`not_found`), a repeat `duplicate`; `GET /media/{id}/url` still refuses
  `archival` word for word. **Then the limit**, so a refusal records
  nothing: 1,000 links an hour for each person (Steven's Q2),
  `services/download_limit.py`, **in the API's memory alone** — the
  `chat_typing.py` shape, the check and the record one step with no
  `await`, a restart emptying it, never a row or a log line; a 429
  `too_many_downloads` mints nothing. **The frontend's one module,
  `lib/downloads.ts`**: the links a local, each spent on one fetch with no
  credentials, never in state, the DOM, an `href`, a log or an error; the
  name the file's with `.jpg`, or `Photo.jpg`, never the caption, a repeat
  numbered. **The device's path**: a coarse pointer with a share sheet that
  takes files shares, through Save Images, up to `SHARE_BATCH` (20) a sheet,
  each sheet a press; everything else saves through an `<a download>`, one
  photo at a time. **The photo viewer's Download**, in the bar after Full
  screen, on a gathering's page and a group's; **the grid's Select**, beside
  the count, with Select all, Clear, Download {n} photos, Cancel, Try the
  rest. Nothing downloads across gatherings (Q1): the delete card says to
  download first, with **Go to your gatherings**, and the link's page says
  it again. The archival layer stays on Infrequent Access, moving to
  Standard only if a month's retrieval passes half the gigabytes stored
  there (WON 1.382.0), an operator's rule. Nothing stored, no notice
  version. Detail: `reference/backend/api-reference.md` 1.58.0;
  `reference/backend/media-pipeline.md` 1.37.0 §5.19;
  `reference/frontend/components.md` 1.67.0, the Photographs convention.
- Past messages (CK-116; migration 0045; backend, the People page, the chat and
  the terms): **a group's admin, and nobody else, may open its chat's past
  messages to every member, and close them again; closed is the default**
  (Steven's approval of 2026-12-24, Q1 (a), the whole chat; Hub
  `decisions/2026-10-23-joining-a-group-and-co-admins.md` §6, BUILT for the
  chat; database-schema decision 62). **`PUT /groups/{id}/chat-history`**
  (`{"on"}`, strict) through `_group_for_admin`, the admin asked again under the
  group's row lock: a change writes `groups.chat_history_opened_at` and
  `chat_history_opened_by_person_id` (both or neither) and ONE line in the chat,
  its instant taken under the lock; asking for what is already so writes nothing.
  Every group body carries `chat_history_open`; who and when ride none.
  **Reading and what is new are two windows** (`api/chat.py`): `_window_of`, asked
  fresh at every request, answers every read, the reading place and a message's
  own door; `_since_joining` answers the unread count, where a chat opens and
  `GET /chats/new`, so opening the past makes nothing new for anyone. Leaving
  still ends reading at once, and a gathering's chat is untouched. **The card**
  (`components/PastMessages.tsx`) opens behind a step and closes in one press,
  its switch never moving before the server answers. **A chat open meanwhile
  follows its line, once a line**: on a close everything before it leaves the
  page in the same render and the chat is read again; on an open the past is
  added above with nothing on screen moving. **Code from before 0045 cannot read a
  chat that holds one of the two lines**, so a rollback past it downgrades the
  migration too. Not built: opening the past for one person. Detail:
  `reference/backend/api-reference.md` 1.63.0; `reference/frontend/components.md`
  1.74.0, the Past messages convention.
- The family chat is the timeline (CK-117; migration 0046; backend, the chat's
  screens and the emoji button): **a group's chat shows, in one order of time,
  its own messages and those of every gathering of the group whose chat the
  reader can read — the same row, never a copy — and a gathering hidden from
  someone shows there only as a link, and only to the people who can read it**
  (Steven's approval of 2026-12-26, Q1 (a), Q2 (a); Hub
  `decisions/2026-12-22-topics-and-the-photo-calendar.md` §1 and
  `decisions/2026-11-21-the-chat-who-reads-it-and-what-it-keeps.md` §14, BUILT;
  database-schema decision 63). **One module has the rules**,
  `services/chat_timeline.py`, asked in the statement that reads the items: the
  gathering's invited tier AND the reader's own window in the group. **A member
  left out, one who only sees the photos and anyone from outside get no item,
  link, number or cursor, and every answer is the one they would have had if the
  gathering did not exist** (pinned; this is the failure that matters most).
  **Hidden** is any member `left_out` whose account is not deleted.
  `posts.hidden_when_sent` is stamped by the send under a share lock on the
  gathering's row, which every change of a place takes first; a message shows in
  full only where it was hidden neither then nor now, and NULL — every message
  from before 0046 — stays in its gathering's chat. **A link's words, writer and
  reactions are NULL in the SQL itself** (`api/chat.py::_columns`), for the host
  too. **Photos** are entries read by range beside the page, never posts and never
  in its cursor (`api/chat_photos.py`; `GET /groups/{id}/chat/photos` and
  `/gatherings/{id}/chat/photos`): one person's run with no gap over an hour and
  nothing else THIS reader is shown between two of them — a run cut by what they
  aren't shown would tell them it was there —, standing at its first photo,
  `_visible_media` ANDed and unchanged, from `chat_timeline.starts_at`, the
  migration's own instant. **Read in either chat is read in both, and a link
  reads nothing**: both places are asked, nothing is copied, and
  `gatherings.shown_again_at` keeps what was a link as it was passed new. **A photo
  someone else added is new as a message is** (CK-118): past the reader's one place by
  its `published_at` and id, and shown to them in full in that chat; it lights the dots,
  a chat opens at it, a mark may name it (an entry's `through`, its newest), and it is
  in no number. Someone who only sees a gathering's photos has them new in the group's
  chat; a hidden gathering's light that gathering alone, their link saying `new` until
  read there. `view`
  and `photos` on every answer are two opaque words: when `view` changes an open
  chat is read again whole, its place on screen kept. `may_remove` is said for
  each item: a gathering's message is its writer's and its host's or co-hosts' to
  take out, never the group's admin's. `?at=<id>` opens a chat at one message.
  **The surface** (`lib/timeline.ts`, `components/ChatPhotos.tsx`): the
  gathering's name above its messages, once for several in a row, a link to that
  chat at that message, lit for a moment; *Reply in {gathering}*; up to four
  pictures and *+N*, the photo viewer over the chat for viewing only; a hidden
  gathering's line with its number and *View*. *New photos* above the first new row
  where nothing below it but photos is new; *{name} added {N} photos in {gathering}*
  read out as they arrive; a row that grew is new again until seen. **The emoji button**
  (`components/EmojiPanel.tsx`, `lib/emoji.ts`): 150 of the device's own, put at
  the caret; on a phone a press never moves focus, so the keyboard stays as it
  was. **The deploy window**: a new bundle on the old API sees none of it and asks
  for no photos, and on one from before CK-118 photos are new to nobody; a bundle from
  before CK-117 on the new API draws a gathering's messages with
  no name above them and nothing for a link, and one from before CK-118 no line above a
  new photo and no way to read past it but a later message. A rollback of the code alone reads
  and writes as before. Not built: pictures in a message, the group's album, topics.
  Alerts and a chat's mute are the alerts bullet's. Detail: `reference/backend/api-reference.md` 1.64.0, the
  Chat router, and 1.65.0 for new photos; `reference/frontend/components.md` 1.76.0, the
  timeline and emoji button conventions.
- The published terms, and asking again (CK-112; version 12 since CK-119.2):
  **the Terms of Service at `/tos` and the Privacy
  Policy at `/privacy`, accepted with one checkbox, and every account whose
  newest acceptance is older asked again after sign-in** (Steven's approvals
  of 2026-12-09, 2026-12-10, 2026-12-22, 2026-12-24 and 2026-12-26; Hub `decisions/2026-08-31-private-alpha-scope.md`
  §3.1 and §4). **The pages** are the Hub drafts
  `legal-drafts/terms-of-service-draft.md` 0.16.0 and
  `privacy-policy-draft.md` 0.17.0 at `e8a6f2d` — version 12, version 11's text
  with a group's description and what someone not yet in sees — from the first section
  to the last line, word for word; the operator is Paper Goose Co, LLC, doing
  business as CoveyKeep; the effective date, January 1, 2027, is
  `lib/terms.ts::TERMS_EFFECTIVE`; the checkbox reads *I'm 18 or older, I
  agree to the Terms of Service, and I've read the Privacy Policy.*
  (`components/TermsLabel.tsx`). **`TOS_VERSION` is 12** on both sides, its
  backend home `app/services/terms.py`, which the alerts' sender asks too; the validator still
  `1 <= value <= TOS_VERSION`. **The gate**: `get_auth_context` refuses a
  person whose newest acceptance is not 12 with 403 `terms_not_accepted`,
  after the 401s and after the slide, the newest read in the statement that
  loads the person, so no request gains a statement;
  `get_auth_context_before_terms` serves exactly seven routes — `GET
  /auth/me`, `POST /auth/logout`, `POST /me/terms-acceptance`, `POST
  /me/account-deletion`, `GET /gatherings`, `GET /gatherings/{id}/media` and
  `POST /gatherings/{id}/media/downloads` — and
  `tests/test_terms_acceptance.py` enumerates every route, so another is a
  decision. **Accepting**: `POST /me/terms-acceptance` with `{"version": 12}`,
  a strict integer, one row when the newest is older and nothing when
  current, 204; a sign-in whose link carried a newer version than the
  person's newest writes it too. `/auth/me` carries `terms_current`. **The
  screen** (`components/TermsScreen.tsx`): `RequireAuth` draws it in place
  of every signed-in page while `terms_current` is exactly false — accept,
  or download the photos you can see (the grid's run, one copy in
  `components/useDownloadRun.ts`), ask for the deletion link, or sign out —
  and the three invitation landings draw it first, their tokens kept; the
  first-load time zone capture waits for it. **After CK-119.2's push every dev
  account meets the screen at its next visit, and after its merge every
  production account**, which goes from 10 to 12 and is asked once. **The deploy window**:
  a new bundle on the old API shows no screen to an account at 11, and its
  sign-in sends 12, a 422 until Render is live; an old bundle on the new API
  is refused 403 on nearly every request until the update notice's Reload,
  and its sign-in sends 11, recorded truly. Detail:
  `reference/backend/api-reference.md` 1.63.0;
  `reference/frontend/components.md` 1.74.0, the terms convention.
- Alerts (CK-119; migration 0047; backend, the worker, both blueprints, the app's
  screens and service worker, and the terms): **an alert on a person's own device for
  a message, someone's photos, an invitation to a gathering in their group, and a
  request to join — place and who, never what was said unless that device chose it**
  (Steven's approval of 2026-12-26; Hub `decisions/2026-12-26-alerts.md`;
  database-schema decision 64). **THE RULE: no alert reaches anyone who couldn't see
  the thing in the app, and a gathering hidden from anyone is never named in one** —
  its alerts read *CoveyKeep* · *You have something new*, whatever the device chose.
  **Who hears is asked at sending and written down nowhere**: an act calls
  `services/alert_events.py`, which leaves one row naming a message, a photo, a
  gathering or a request by id, in the act's own transaction and under a savepoint, so
  it never fails the act; the sender (`services/alerts.py`, the worker's alone) then
  asks, one person at a time in one snapshot, the very rules the API asks —
  `chat_news.py` for what is new to them, `chat_timeline.py`, `audience.py`,
  `terms.py` — **never a copy of one: a new kind of alert, and a change to who can
  read something, goes in those modules**. **Once, and not too often**: a message
  waits 10 s and is told of only if still new; photos a minute after the person's last
  and five after their first at most; after one alert from a place the next waits until
  they have read that far or 10 minutes; quiet hours, a mute and a kind turned off save
  nothing up; no row outlives a day. **A device is a row under a sign-in**
  (`alert_devices`): signing out, a session ended or run out, an email change, deleting
  the account, or a 404 or 410 from its service ends it; ten a person. **Its address is
  a URL a client gave us and our server calls**: `https` at `services/push.py`'s listed
  hosts alone, asked as it is written and again as it is called, no redirect followed;
  with its keys it is a credential, in no answer, refusal or log line. A new browser
  maker's host is a line in that list, from the maker's own document. **The routes**
  (`api/alerts.py`, seven): the caller's own device, choices and mutes; nobody else can
  see a mute. **The surface**: `lib/alertDevice.ts` alone asks a browser for anything,
  inside a press; the card on Groups, put away for good by *Not now*
  (`covey-keep:alerts-put-away`, on the device); You → Alerts; the bell in a chat's
  header. **The service worker stays the build's one**, with `public/alerts-sw.js`
  brought in by `workbox.importScripts`; a press opens in the window already open
  (`components/AlertLanding.tsx`), and signed out parks the page for after the sign-in,
  never a fragment. An iPhone or iPad takes alerts only from the Home Screen. **The
  switch, `ALERTS_MODE`**: exactly `off`, the code's default, or `on`, a plain value in
  each blueprint; off, every route is the 404 of an unknown path, no row is written and
  the app says nothing of alerts (`/auth/me`'s `alerts_offered`). **Each deploy has its
  own pair**, from `python scripts/make_alert_keys.py` on Steven's machine:
  `ALERTS_PUBLIC_KEY` in the API's dashboard and the worker's, `ALERTS_PRIVATE_KEY` in
  **the worker's alone, never the API's** — **typed in BEFORE the push that declares
  them**, or both services refuse to boot and Render keeps the last deploy serving.
  A new pair ends every device's alerts until its owner next opens the app there.
  **The deploy window**: a new bundle on the old API shows nothing of alerts, and an old
  bundle on the new API the same; two workers overlap for a minute, and `SKIP LOCKED`
  gives each row to one. Not built: a changed date, time or place, and reminders before a
  date (the next phase); alerts by email or text; a number on the icon; muting a whole
  group. Detail: `reference/backend/api-reference.md` 1.66.0, the Alerts router;
  `reference/operations/deploy.md` 1.23.0, the Alerts env surface;
  `reference/frontend/components.md` 1.77.0, the Alerts convention.
- The photo backup (CK-114; migration 0043; backend, both blueprints and the
  terms): **a copy of every photo's print-size layer in a private third
  bucket the worker alone reaches, written before the photo is `ready` and
  deleted with it** — for CoveyKeep's own failures, never a person's
  (Steven, 2026-12-10; Hub `reference/backend/media-pipeline.md` §5.20,
  `database-schema.md` decision 60). **The bucket**: `coveykeep-dev-backup`
  and `coveykeep-prod-backup`, private, no CORS, no lifecycle rule;
  `R2_BUCKET_BACKUP` on the worker alone, a plain value in each blueprint,
  and each deploy's worker token scoped to its three buckets — Steven's, in
  the dashboard, **before the push that declares it** (pushed without it, the
  worker's writes are refused and CK-57's release holds every new photo at
  `uploaded`, never dead-letters one). The API has no field, name or key for
  it (pinned in `config.py`'s tests and both blueprints'). **The key** is
  `storage.backup_key(id)`, the published archival key in the other bucket;
  every backup write Infrequent Access. **Written before `ready`**:
  `ingest.handle_claimed` puts the archival rendition's bytes after the three
  published writes, on the same ladder, and the ready statement itself stamps
  `media.backed_up_at`, never a second statement. **The backup pass**
  (`ingest.backup_pass`, run by `app/worker.py` from an idle poll, always on,
  `BACKUP_BATCH` 10 a pass, again at the next idle poll while it finds more,
  else after `BACKUP_INTERVAL`, 15 minutes) copies every `ready` photo still
  unstamped — the ones ready before 0043, and a lost copy the restore script
  re-opened — **under the row's lock**, so a mark waits for it or is seen by
  it, and no copy outlives its photo across a crash at any step; one INFO
  line a pass, counts alone; `--once` drains it. **Deleted with its photo**:
  `ingest.handle_destroying` deletes the copy after the three published
  objects, unconditionally, before `destroyed` is committed, and the settle
  clears the stamp — Delete permanently and the bin sweep alike; after a
  dead-letter commits, any copy an earlier attempt left goes too. **Not
  backed up**: covers (an uploaded one can be uploaded again; a chosen one is
  a backed-up photo), the database (Render's point-in-time recovery),
  quarantine (nothing past a day). **The restore**:
  `python scripts/restore_from_backup.py` in a WORKER's Shell — `--check`,
  the default, changes nothing and prints counts and ids (orphans must be 0);
  `--apply --media <id>` or `--all-missing` asks once, then, holding each
  photo's row, puts back the archival layer as the backup's bytes and renders
  the other two again, moving the record by the difference. The terms have
  said it since version 8 (the bullet above).
- Browser session (CK-6, lifetime CK-9): `/auth/verify` 302s to
  `${APP_BASE_URL}/auth/callback#token=<jwt>` — the JWT rides the URL
  **fragment**, never the query string (a code's and a passkey's is the
  answer's body); the frontend stores it in
  `localStorage` (must survive a browser restart — the trusted-device
  promise; the httpOnly cookie re-taken at CK-113 and answered *not yet*, the
  default before public beta — the browser-session record §3). Sessions are
  **90-day sliding** (pushed forward on use, refreshed at most daily) with a
  **365-day absolute cap** from `issued_at`; revoked/expired sessions are
  never extended. Decision records: docs root
  `decisions/2026-08-20-browser-session-storage.md`,
  `decisions/2026-08-20-sign-in-ergonomics.md` §2.
- Email is **provider mode** on both deploys — the dev deploy's since CK-100's
  switch (2026-11-20), production's from its first deploy (CK-113): every email
  goes through Resend from `hello@coveykeep.com` (coveykeep.com verified in
  Resend, with SPF and DKIM and a DMARC record at `p=none`), each API with its
  own key on one account, the two sharing its daily cap (production's first
  wave paced, about 20 invitations a day), and an API's log names a real
  recipient by a hash prefix alone. A **reserved test address**
  (`is_reserved_address`, the *Sign-up by invitation* bullet above) still
  prints in console form, code and link and all, and never reaches Resend — so a
  check signs in `@example.com` throwaways from the log, and any other
  address a check types is a real send. The mode is each blueprint's
  `EMAIL_MODE`, changed by a commit and never a dashboard edit, because the
  blueprint syncs on every push and puts a dashboard value back to the
  file's; never change it as a side effect of another change. **The
  rollback is that line set back to `console`**, which prints every
  message, real addresses, codes and links included, to the log and makes the
  Privacy Policy false (version 12 says every email goes through Resend) —
  a rollback that outlasts an incident owes the terms a new version. Console stays the code default,
  so a local run and the suite print.
- **Verifying a deployed migration (CK-13.1):** a green deploy proves `alembic
  upgrade head` *ran*, not what shape it left — and a backfill only has real
  rows to act on in the deployed DB, which is exactly what local tests never
  exercise. Run `python backend/scripts/verify_schema.py` after every migration
  that reaches Render — on **two databases** since CK-113, the dev DB on the push
  to `develop` and production's on the merge to `main`. From that API's Web Shell
  it needs nothing (Hub `reference/operations/deploy.md`, Route 1, preferred, and
  **production's only route**: `covey-keep-db-prod` takes internal connections
  alone, `ipAllowList: []`); for the dev DB alone, from a workstation, the
  **external** connection string supplied by env var and nothing else:
  ```powershell
  $env:VERIFY_DATABASE_URL = Read-Host "Render external connection string"
  python backend/scripts/verify_schema.py
  ```
  `Read-Host` keeps the value out of PSReadLine's on-disk history. **That string
  is a live credential for a database holding real email addresses** — never
  commit it, never put it in `.env`/`.env.example`/`render.yaml`/a fixture, and
  never paste it into a chat window. The script is read-only (enforced by
  `default_transaction_read_only=on`, not just by intent), prints only counts
  and shapes, and exits non-zero on any failed assertion. **Two rules:**
  extending the assertions is part of shipping a migration, and a failed
  assertion is a **finding** — a schema repair is its own phase with its own
  migration, never a relaxed assertion. With no `VERIFY_DATABASE_URL` it checks
  the local dev DB, which is how the assertions earn trust before a deploy run.
- **Production** (CK-113) serves the family at `https://app.coveykeep.com` and
  `https://api.coveykeep.com`, built by Steven from the cutover runbook: its own
  Blueprint, database, buckets, tokens and email key; `BILLING_MODE` `"off"` and
  no Stripe key; the bare domain and `www` redirected to the app by a temporary
  302 at Cloudflare until the landing page comes; the database's backups by
  Render's point-in-time recovery, and since CK-114 the app's own backup of
  every photo's print-size copy in `coveykeep-prod-backup` (the photo backup
  bullet above; Hub `reference/operations/deploy.md`, *Backups and restore*). **A merge to `main` is a production release**, made on
  Steven's word after the dev deploy's checks.

## Gotchas & lessons learned

- ⚠️ **A subquery inside a subquery names what it correlates, or SQLAlchemy ties it to the nearest query that has the table, and an `EXISTS` about one gathering quietly becomes one about any.** Auto-correlation looks at the enclosing SELECT alone: `exists(select(LeftOut…).where(LeftOut.gathering_id == Shown.id))` two levels down inside `GET /chats/new` put the outer gathering in its own FROM, so *is this one hidden* read *is any hidden*, and leaving someone out of one gathering changed the dots of people who had never heard of it (CK-117, found by `test_for_a_left_out_member_every_answer_is_the_one_from_before_the_gathering_existed` before it was committed). Every subquery in `services/chat_timeline.py`, and every one built to be used inside another, ends in `.correlate_except(<its own tables>)`. Two rules. **(1)** A criterion that decides who sees something is tested by comparing whole answers before and after the thing exists, not by looking for its name. **(2)** After five runs PostgreSQL may plan a statement for any parameters, and a criterion asked once a row is then asked of the whole table: work a group's gatherings out once, as an array (`_ids`, `among`), which the indexes on `gathering_id` serve; an index alone changed nothing (measured on ten families of 5,000 photos: a check's SQL 115 ms, then 35). (CK-117.)

- ⚠️ **A limit in the test tooling is for what hangs, not for what is slow, and a test past one is abandoned, not stopped.** Vitest cannot stop a test past `testTimeout`: it goes on running beside the next tests in its file, on the same document and the same React, and if the limit lands inside an open `act` every later test can fail, so a file of failures whose dumps read `<body><div /></body>` is one failure, and the first is the one to read. Five rules. **(1)** Since 1.110.0 a test has 30 s and a `findBy` or a `waitFor` 5 s (`vitest.config.ts`, `src/test-support/testingLibrary.ts`), against a slowest test of 4.7 s alone and 6.5 s under load. Never lower either to make a run fail fast; a staged limit is how to see the cascade, and the outcome depends on where it lands: on `frame.test.tsx`'s first test 500 and 700 ms cost the whole file and every other limit tried cost that test alone. **(2)** A stub of a browser callback waits for the subscription before it calls back: a real `IntersectionObserver` only calls back after `observe()`, a test's `waitFor` can see the DOM before the effect that subscribes has flushed, and `live.get(element)?.(…)` then does nothing, silently. **(3)** A fixed sleep may stand before *nothing happened* and never before something that must have: that goes in a `waitFor` or a `findBy`, because a navigation is a transition and lands in its own time. **(4)** Prove one of these by staging the delay, a plant restored by sha256 (the subscription 50 ms late, the replace 200, a read 100 or 1500); a rerun cannot, since each fails one run in several. **(5)** Load a run with CPU hogs, never a second suite, and read its file count before its total: one suite beside 48 hogs on this machine's 32 logical CPUs logs `[vitest-pool]: Failed to start forks worker`, answers for 22 to 32 of 57 files, all passing, and exits 1 with *N errors*; two suites in one folder stop short too (6 to 39 files, the console not kept). 16 hogs reach all 57. A backend test's subprocess waits on one named constant, `SUBPROCESS_LIMIT`, 300 s, since CK-107, in every test file that starts one since CK-108, which `test_subprocess_limits.py` reads whole; `test_worker.py`'s 120 s on the worker's `--once` boot stands outside it on purpose, listed in `test_subprocess_limits.py`'s `OTHER_LIMITS` so a change to it shows. (1.110.0.)

- ⚠️ **`scrollbar-gutter: stable` has three faces, and a headless flag makes a fourth that no person has.** Since CK-89 `:root:has(.tabbar)` carries it, so the page does not widen when the open drawer's scroll lock takes the root's scrollbar (the 10px of CK-88.2's `(ni)`). Measured on the same pages at 375, 390 and 600: **under mobile emulation and on real overlay scrollbars** (`--enable-features=OverlayScrollbar,FluentOverlayScrollbar`) it changes nothing at any width, its computed value still `stable`; **with classic scrollbars** a long page keeps its widths and a short page is 15px narrower, the bar's room now reserved; **`--hide-scrollbars` on a non-mobile window** hides the bar and keeps the gutter, so a long page too is 15px narrower while `documentElement.clientWidth` reads the full window, because it subtracts a bar and there is none — so a harness that sizes anything from `clientWidth` there is wrong, which read 598 and a 94.66 tile until traced. Three consequences. **(1)** Measure a gutter in all of these, and say which: *identical with scrollbars hidden* holds on overlay scrollbars and mobile emulation, not on the flag alone. **(2)** `100vw` excludes a stable gutter (375 → 360 with classic scrollbars, probed), so `vw`-sized type on a long page moves under a pixel with no width changing, and a box diff shows heights and tops following. **(3)** A fixed overlay stops at the gutter: with classic scrollbars below 900 the open drawer's scrim leaves a bare strip 15px wide, reported at CK-89 and not fixed. A harness note beside it: `Page.captureScreenshot`'s `captureBeyondViewport`, which a `clip` turns on, lost the focus ring at 1440 — take a viewport shot of a ring. (CK-89.)

- ⚠️ **One hook owns a navigation's scroll, it acts only when the pathname changes, and jsdom cannot see its timing.** Since CK-88.2 `components/useKeepPlace.ts`, called once from `Frame`, decides where every signed-in page lands; nothing else moves a scroller on a navigation, and a page does not opt in. Five rules. **(1) Never write to a scroller on a change of key alone**: the photo viewer's history entries share a pathname, and `routes/page-place.test.tsx` pins that opening and closing it writes nothing, on the window and on the column. The older pins in `routes/photo-viewer.test.tsx` and `routes/group-photos.test.tsx` watched the column alone until CK-89, and with no `matchMedia` jsdom reads as a phone, whose scroller is the window, so they stayed green with this rule broken; they watch both scrollers now, and that plant fails them by name. **(2) Never ask `useNavigationType`**: an initial load reads POP, which would kill `#photos` on a direct open or a reload and in every `MemoryRouter` test; a key in the record can only be Back or Forward, because a push and a replace always make new keys. Decide during render, once per pathname change, so the page mounts knowing, and write the record in a layout effect, never during render. **(3) Never read `scrollTop` at the leaving**: by the layout effect the old page is out of the DOM and the browser has clamped, so the place is what the last scroll event said, and the listener is ignored while a return is held. **(4) A return is held, never applied once, and never fights a hand**: a page comes back on a loading screen and grows, so the place is written again on every DOM change in the column, without stopping on reaching it, until the window, the person's first act, a pathname change or unmount. **(5) jsdom has no layout, so a green suite proves the rule and none of its timing** — the order against a loading screen, the clamp, a real wheel. Measure in a browser, and run one journey at a time: the stand-in's flags are global, and CK-88.2's first delay table read a 66px page at 375 because another journey had changed them under it. `fireEvent.click` defaults to `detail: 0`, which reads as a keyboard press, so a mouse press in a test sets `detail: 1` by hand. A journey that moves a page during a hold acts first (a wheel) or lets the window close: a script's `scrollTop` is no person's act, so the page rightly ignores it and the saved place stays at the target. (CK-88.2.)

- ⚠️ **A pointer to a photograph is set under the photograph's lock and cleared in the transaction that stops it being published — never filtered by the photograph's state at read time.** Since CK-83a a gathering and a group each carry a cover, `cover_media_id`, pointing at one of the published photographs; the rule is that a photograph its uploader took back must not live on as a cover. Four rules. **(1) Clear, in the same transaction, after the state change and only when it took**: `services/covers.py::clear_covers_of` is called by `remove_media` after its guarded UPDATE's rowcount and by `mark_for_destruction` after its mark (the destroy endpoint and the sweep share that copy). A pointer left in place and hidden while its photograph is not `live` would be a second representation of "is this the cover" (decision 20's class) — and a restore would quietly bring it back. A new path that stops a photograph being published calls the helper; a new pointer to a photograph (a profile picture, a book's cover) joins the helper, never a read-time filter. **(2) Take the photograph's lock before the subject's, on every path**: under READ COMMITTED a clearing UPDATE cannot see a pointer another transaction has written and not committed, so a set and a removal in the same instant could each miss the other and commit a cover on a removed photograph. The set path reads the photograph `FOR SHARE` in the SELECT that applies `_visible_media`; removal and destruction lock it `FOR UPDATE` before they clear — the same order, so no deadlock, and whichever takes the photograph first wins. **Since CK-83b the order is the photograph, then the subject, then `cover_images`**: every cover writer — the set (after its photograph), the clear, the upload intent and the worker's `ready` — takes the subject's row lock (`services/covers.py::lock_subject`, `SELECT cover_image_id … FOR UPDATE`) before it touches a cover image, and the worker never deletes an object it may still write: a `processing` upload a later act supersedes is only flagged, and the worker settles it after its writes. **(3) Test the race by staging, and key the hook on the STATEMENT, never on the lock clause under test**: `tests/test_covers.py` stages both orders on the set path's media read (`_stage`, CK-77.1) with CK-77.2's `pg_locks` watcher; the first mutation run keyed the hook on `FOR SHARE` itself, so dropping the lock made the test fail on "the hook never fired" rather than on the behaviour — a mutation must fail the assertion that states the rule. **(4) A response that must not name a photograph cannot carry its presigned URL without naming it**: a published object's key is `media/<id>/<layer>` (`storage.published_key`), so the cover URL answer has no media id field while its URL path carries the id. Harmless here — the id opens nothing, every per-photograph route asks `_visible_media` — and recorded so no later surface promises "the id is never disclosed" on the strength of a field list. (CK-83a.)

- ⚠️ **A colour is named in `src/styles/tokens.css` and nowhere else; the theme is the `data-theme` attribute on `<html>`, never the device's setting; honey is reached by the recommended plan card alone — and vitest blanks every CSS import, `?raw` included, unless `test.css.include` names it, so a stylesheet pin left off that list reads an empty string and passes.** Since CK-81 every stylesheet but the token file, and every `.ts` and `.tsx`, names colours only through tokens — no hex, `rgb(`, `rgba(` or `hsl(` (pinned over every source with comments stripped; the test files are the one named exception, because they hold literals as assertions) — and the light and dark blocks carry the same names (pinned). Four rules. **(1)** A new colour is a new token, in BOTH theme blocks: a value the mockup keeps the same in dark is restated there, never left to inherit, and a literal found in the mockup becomes a `--ck-*` token where the app uses it (CK-81 made ten). **(2)** No stylesheet may contain `prefers-color-scheme`: the page always carries `data-theme`, so a device-following rule could never apply in the app and would only mislead the next reader. **Amended at CK-82: a theme is stored, by one module, and applied before paint.** A person chooses Light or Dark on You; `lib/theme.ts` is the ONE module that reads or writes the stored choice (`covey-keep:theme`, `light` or `dark`; anything else, a missing key or storage that throws reads as dark, the default since CK-115.1) or the attribute, and the one inline script in `index.html`'s `<head>` — before the stylesheet and the bundle — sets `data-theme="light"` for exactly `light`, so a person who chose light never sees a flash of dark. Nothing else names the key or the attribute (pinned in `styles/look.test.tsx`, the pin moved at CK-82 from "nothing" to "one module and one script"); a second reader or writer would be a second truth about the person's choice. There is still no "match my device" (the merge record §1.4). **The menu layout since CK-89 is the same rule**: `lib/menuLayout.ts` is the ONE module that names `covey-keep:menu-layout`, exactly `rail` is Rail and panel and anything else One list (pinned in the same file), a sign-out leaves it as it leaves the theme, and it has no pre-paint script because React reads it before the frame first paints; unlike the theme it holds a refused choice in the module for the page load, asked before storage, because a write can throw where a read still works and storage would then answer what was stored before. **(3)** Honey (`--pg-events-honey`, `-ink`, `-tint`) is referenced only by rules whose selector begins `.plan-card-recommended` (pinned): a fill carrying its own ink, never text on paper, never a state or an action (the honey record); a second use is a recorded decision first. **(4)** `vitest.config.ts` carries `css: { include: [/\.css\?raw$/] }` because vitest's `vitest:css-disable` plugin turns every CSS id it is not told to process into `export default ""`: the first draft of `styles/look.test.tsx` passed its no-colour-literal pin over three empty strings and failed only when a token-block lookup found nothing (found before commit). A component's own `import './App.css'` stays blank under tests, as before; never set `css: true`, which would inject the stylesheets into jsdom, where `[hidden]` and layout rules can change what the role queries see. (CK-81.)

- ⚠️ **A body's withheld field is NULL and is never read as empty: `viewOf` decides what the page asks for, and in the photos-only view nothing reads `occurrences`, `rsvp_list_visibility`, `next_occurrence` or `occurrence_count`.** Since CK-77 a member only shared with a group's gathering reads the memory view — `caller_view: "memory"` with those four NULL — and until CK-80 the gathering page read `gathering.occurrences` unguarded, so opening such a gathering broke the page. Three rules. **(1)** The view is read in one place, `lib/gatherings.ts::viewOf`, and only exactly `'full'` is the full view: `'memory'`, null, a missing field and a value this build does not know are the photos-only view, so a body the page does not understand shows less, never the dates (the `roleFlags` rule, applied to the view). A fixture that omits `caller_view` therefore renders the photos-only view — every detail fixture carries `caller_view: 'full'` since CK-80. **(2)** Never turn a withheld NULL into `[]` or 0 to make a render branch work — that claims a gathering with no dates (the CK-30 precedent: withheld is not empty). The photos-only branch returns before anything reads the dates, and the full branch reads them with a fallback that only satisfies the type. **(3)** The view decides what is ASKED FOR, not just what is shown: the photos-only page requests nothing the server withholds from it (no RSVP list, no places, no invitations, no co-hosts — pinned at one request) and offers nothing it refuses (no upload). A new read on the gathering page asks `viewOf` first. (CK-80.)

- ⚠️ **The sign-in return parks a path and its query — never a fragment, never on a sign-out — and honours only a same-origin relative path.** Since CK-79 `RequireAuth` parks `location.pathname + location.search` (`lib/returnPath.ts`) before its unchanged redirect to `/`, and every way in lands there — the link's callback, and since CK-115 a code and a passkey, all through `lib/signInLanding.ts::takeSignInLanding`, called in the handler and never during a render. Three rules, each with the defect it prevents. **(1) Never the fragment**: this app carries tokens in fragments — the sign-in link, both invitation links, the group's link — so a parked fragment would put a bearer credential in storage for half an hour and hand it to whoever signs in next; `parkReturnPath` drops anything from `#` on, and a stored value carrying one is refused on the way out. **(2) Never on a sign-out or a 401 that ends a session**: the guard parks only when `AuthState.signedOutSinceLoad` is true — this page load has been signed out since its auth state first settled and never signed in, derived during render in `AuthProvider` — because the page a signed-in person was on when their session ended is theirs, and the next person to sign in on a shared device must land on Home, not on it; `signOut` clears whatever is parked. A stored session that fails its FIRST check counts as a signed-out visit and does park — a choice, reversible in one line. `signedOutSinceLoad` is optional on `AuthState`, so a hand-built test context parks nothing: **a test of the return renders the real `AuthProvider`** (the CK-76.1 Gotcha, again). **(3) Only a same-origin relative path reaches `navigate()`**: exactly one leading `/`, no backslash, no control character or space, no fragment, at most 2,000 characters, resolving to its own origin — validated at park AND at take, because whatever wrote storage is not to be trusted, and `//evil.example` is another host to a browser (an open redirect). Fresh is 30 minutes (`RETURN_PATH_TTL`). A new landing screen that sends a person to sign in parks its own address on the way (`/groups/join`, `/groups/invitations/accept`, `/invitations/accept`); never park anything a person did not open. (CK-79.)

- ⚠️ **A wholesale replacement — delete, then insert — is not atomic under READ COMMITTED: two writers each delete only what they can see and insert beside each other, giving a unique violation, a union of two lists, or a case twin. Make the writers take turns on the parent row (`SELECT … FOR UPDATE OF` the parent, `_review_row`'s shape), or check that something already does (`put_rsvp`'s own UPDATE). And a single-use token is consumed by a guarded `UPDATE … WHERE consumed_at IS NULL` with its rowcount checked, never by assigning the attribute on a row read earlier: read-then-assign lets two requests at once both redeem it.** Both halves were live until CK-77.2. **(1)** `api/media.py::patch_media` took no lock before its `delete(MediaTag)` + inserts, so two tag saves at once each deleted nothing of the other's (the other's rows were uncommitted, invisible to the delete's snapshot and not blocking it) and then inserted beside each other: an identical list met `uq_media_tags_media_id_tag` when the first committed — a 500; two different lists stored their union; `Tommy` beside `tommy` stored the case twin `scripts/verify_schema.py` forbids. No `INSERT … ON CONFLICT` can make a replacement atomic (the problem is the rows the delete cannot see, not the insert), so the only fix is taking turns on the parent row — `.with_for_update(of=Media)` on the route's own SELECT, the lock `_review_row` has taken since CK-43 for the same reason — after which the second save waits, deletes what the first committed, and its whole list holds. Before adding a lock, check whether a write on the parent already runs first: `put_rsvp` writes the RSVP row itself (the INSERT and flush on a first answer; `updated_at`, always stamped, on a change — autoflushed by the companions' delete), so `_replace_companions` was serialised all along, and the worker's derivative replacement runs behind `_settle`'s guarded UPDATE on the media row. **(2)** `api/auth.py::verify` did `row.consumed_at = now` on the token row it had read: two openings of one link at once both read it unconsumed, both assigned, both minted a session — a double click on an email that says the link can be used once. A guarded `UPDATE … SET consumed_at = now WHERE id = :id AND consumed_at IS NULL AND expires_at > now`, its rowcount checked BEFORE anything is looked up or written, makes the second opening wait on the first's row lock, re-evaluate, find the stamp set and answer the uniform error (a return without a commit rolls the stamp back with the session, so a refusal after the consume leaves the row as it was). Since CK-107 none does: the email change, both invitation accepts and the two passkey challenges are consumed, and both invitation revokes stamped, by a guarded UPDATE whose rowcount decides — a revoke's guard is the consume's, `consumed_at IS NULL AND revoked_at IS NULL`, so a row is never both spent and withdrawn — each pinned by a staged race in `tests/test_concurrent_consumes.py`. **(3)** Test either by STAGING, never by timing (`tests/test_double_requests.py`): a consume race with `_stage` after the token's SELECT; a replacement race with a HELD competitor — a second session that locks, deletes, inserts and flushes without committing while the route runs as a task, committed when a third connection sees the route's ungranted lock in `pg_locks` (bounded, no fixed sleep); a competitor committed before the delete is simply deleted by it and shows nothing. A watcher that joins `pg_stat_activity` looks once a transaction: PostgreSQL answers it from the transaction's first look, so a connection opened later is never counted — roll the watcher back between looks (measured at CK-115: five opened, still 1; a new transaction, 6). (CK-77.2.)
- ⚠️ **A race backstop's `try` must enclose every statement from the first conflicting write to the commit, because autoflush raises the conflict at the next `execute` — or the write is an `INSERT … ON CONFLICT` and needs no backstop. And never read an ORM object after `db.rollback()`: a rollback expires everything, even with `expire_on_commit=False`, and on an async session any read of an expired object raises `MissingGreenlet`, its id included; `ctx.person` lives in the request's session, so copy `ctx.person.id` to a local before any write that might roll back.** The shape, repeated since CK-25: check whether the row exists, write it, commit, and on the `IntegrityError` a concurrent request's commit causes, roll back and answer the idempotent outcome. Six sites did it and every one answered 500 instead, for one reason or both. **(1)** SQLAlchemy flushes pending adds before the next `execute` — a `delete`, an `INSERT … SELECT`, any statement — so a route that adds a row and then runs one more statement before `db.commit()` meets the unique violation AT THAT STATEMENT, and a `try` around the commit alone never sees it (`put_place` from CK-77, reproduced on the deploy 2026-10-25; the two group admissions, whose newcomer helper's first statement flushed the membership add). Either the `try` starts at the first conflicting write, or the write cannot conflict: `put_place` writes both rows `ON CONFLICT` since CK-77.1 and has no backstop at all. **(2)** `app/db.py` sets `expire_on_commit=False`; that governs COMMITS. `rollback()` expires every object in the session unconditionally, and an expired attribute on an `AsyncSession` object is a lazy load that cannot run outside a greenlet — `row.id` raises `MissingGreenlet` as surely as a relationship would (proved on the dev DB, 2026-10-24). `get_auth_context` loads the `Person` through `Depends(get_db)` and FastAPI caches that dependency per request, so the route's `db` and `ctx.person` are ONE session, and `ctx.person.id` after a rollback raises too. A backstop works from plain values captured before the write — a path parameter, `person_id = ctx.person.id` at the top of the handler — or reloads by one (`await db.get(Model, captured_id)` issues its own SELECT, an expired identity-map entry included). **(3)** Test a race by STAGING it, never by timing two requests: the competitor commits from a second session after the route's existence check and before its first flush (`tests/test_race_backstops.py::_stage`, on the route's own statements); staged at the commit the two block each other on the unique index, and the autoflush defect never shows. Nothing is lost on either defect — the first request's write stood — but the second caller was told something had failed that had worked; the likeliest real case is a double tap on a slow phone. (CK-77.1.)
- ⚠️ **Who sees a gathering is decided by rows the host controls — never by keeping, and never by membership at read time; a place row grants nothing until a read path opts in, and `left_out` is opted into by nothing.** From CK-49b to CK-77 the resolved keeper was a term of every read — `resolved_keeper_of` in the detail's loader, `keeps_gathering` in the list's statement and `_visible_media`'s `live` branch — because the cutover swapped the kept relation for the column and kept the audience the relation had given. Keeping is holding photographs in your space and nothing else (keeping-explained §5.11, Steven 2026-10-24): in a family group the keeper is often the very person a surprise is for, and a group can be kept by someone outside it (CK-75), so since CK-77 no audience criterion names `keeper_account_id` or the resolver, and the keeper is still charged for every photograph in what they keep (`_enforce_limits`, `account_usage` — the quota path, untouched). Four rules. **(1)** A read path admits a caller through `_gathering_for_invited` (the host, a co-host, an invitation row) or `_gathering_for_memory` (that, or a `shared_with` row in `gathering_member_places`) and through nothing else; `keeps_gathering` stays in `services/keeping.py` with no caller, for the storage screen — a listing of what is charged — and `tests/test_member_places.py` fails if a router names it or if any router but `api/media.py` names `resolved_keeper_of`. **(2)** The two places that are not *invited* are rows in a SIBLING relation, never a `kind` on `gathering_invitations`: every check that reads the invitation row means *invited* and stayed correct by construction, and a place row is read by nothing until a read path opts in — `shared_with` by exactly the memory loader and the `live` media branch, `left_out` by nothing. Do not add a kind column, and do not make a surface compute a place from membership — a member's place is a row (`place_group_members` at create, `invite_newcomer_to_upcoming_gatherings` at join, the places route), so leaving and removal change nothing (the archive record §6.1). **(3)** The memory view withholds with NULL — `occurrences`, `rsvp_list_visibility`, `next_occurrence`, `occurrence_count` — never `[]` or 0, which would claim a gathering with no dates (the CK-30 precedent). **(4)** A test that seats a keeper who is neither host nor invited expects the stranger's 404, byte-identical, and still asserts the charge — eleven test files had read the keeper as admitted and every one moved at CK-77; `test_media_reads.py`'s `_cast` is the seat's one definition. (CK-77.)
- ⚠️ **A navigation in React Router 7 is a transition; an auth or session change made in the same handler is urgent and renders first, so a guarded route can redirect before the navigation lands — never clear a session in the same tick as navigating away from a guarded route.** `useNavigate()` ends in `MemoryRouter`'s / `BrowserRouter`'s location update, which both wrap in `React.startTransition` (unless `useTransitions === false`), so the new location is low-priority work; `clearToken()` notifies `lib/session.ts`'s listeners and `AuthProvider`'s subscriber calls `setStatus('signedOut')`, an urgent update. React renders the urgent update alone first — the route still the old one — so `RequireAuth` on that route sees signed-out, renders `<Navigate to="/" replace />`, and that navigation supersedes the pending one. From CK-8 to CK-76.1 `Settings.tsx::handleDelete` did exactly this — `navigate('/account-deleted')` then `clearToken()`, with a comment promising one batched render — and a person deleting their account landed on the sign-in form at `/` with no explanation (CK-76's observation 1, six samples; CK-75's checks had seen it and could not tell why). The lockfile has carried `react-router` 7.18.2 and React 19.2.8 since CK-6, so the batching was never real: nothing drove the deletion through the real route table with `RequireAuth` until `routes/account-deleted.test.tsx`, whose red run read `/`, the sign-in form and `signedOut`. Three rules. **(1)** A handler on a guarded route that must end the session navigates and does nothing else; the destination — an unguarded route — ends the session once it has rendered, on a one-shot signal carried in the navigation's state (`ACCOUNT_DELETED_SIGNAL`, `lib/accountDeleted.ts`), and spends the signal by replacing the entry's state, so a reload, Back or a later visit finds none; a direct visit to the destination never signs anyone out. **(2)** A signal in navigation state rides the history entry, which outlives the session it ends: it carries no id, no email and no token, ever (pinned as the exact object and by a source scan). **(3)** A test of a flow that crosses a guard renders the REAL route table with the REAL `AuthProvider` over the real session store — a component rendered alone under a fake context value cannot see the ordering, which is how `routes/settings.test.tsx`'s three stayed green beside the defect — and `useTransitions={false}` on the router is not the fix: it would make every navigation urgent to win one race. The same holds for `authFetch`'s 401 rule: a 401 arriving while a guarded route is on screen clears the token urgently and bounces, so the window between a deletion's 204 and the clear must hold no request (the test's server answers 401 to everything after the deletion, and the log holds nothing after `POST /me/delete`). (CK-76.1.)
- ⚠️ **A catch-all route that navigates destroys the address it caught — a fragment-carried token included — so it renders and never redirects; and a backend that mints a URL into a route not yet built says only that the route doesn't exist yet, never where the link lands.** From CK-6 to CK-75.1 `App.tsx`'s last route was `<Route path="*" element={<Navigate to="/" replace />} />`: any address the running bundle had no route for was replaced with `/` — path, query and fragment — and `/` sent a signed-in person on to `/home`. Two faces of one line: a route the deploy did not have yet (CK-75's `/groups/invitations/accept#token=…`, which check `(jo)` watched lose its token on a CURRENT bundle, 2026-10-23) and a route a stale bundle did not have yet (`/plan` typed into an open tab at CK-74's checks showed Welcome until the update notice was taken). Since CK-75.1 the catch-all renders `routes/PageNotAvailable.tsx`, which never navigates, never reads the address, asks the one service-worker owner (`components/AppUpdateProvider.tsx`) for an update once on mount, and offers Reload when a newer version has taken control — the reload loads the same address, fragment intact, and the newer bundle routes it. Three rules. **(1)** The catch-all renders; nothing in it may navigate — no `Navigate`, no `navigate()`, no `window.location` assignment — and nothing in it may read, store, log or show the address (pinned by a source scan with comments stripped; the one `window.location` use is `.reload`). **(2)** A router docstring, a kickoff or a record that mints a URL into a route the frontend has not built says only that the route does not exist yet — never *lands on the not-found screen*, never *the `/plan` precedent*: CK-75's kickoff put that claim in two docstrings and three Hub documents, and the app had no such screen. **(3)** The service worker has ONE owner: `useRegisterSW` is called in `AppUpdateProvider.tsx` and nowhere else (pinned by a glob over every source file), `injectRegister` stays `null`, and a new reader of the update state goes through `useAppUpdate()`. Under tests the plugin's virtual module is aliased to an inert stub (`src/test-support/pwaRegister.ts`) in `vitest.config.ts`, because Vite's import analysis refuses an unresolvable import before any `vi.mock()` can intercept it — mock the id, never import the stub. (CK-75.1.)
- ⚠️ **Checkout's Link is not a payment method the `allowed_payment_method_types` filter governs — and a Stripe parameter's documentation says what a session ACCEPTS, not what Checkout SHOWS.** CK-74.1 sent `allowed_payment_method_types: ["card"]` to turn Stripe Link off, on the strength of the SDK's own words: the key is *a filter on the dynamically computed set of eligible payment methods*, `link` is among its literals, so leaving `link` out would leave Link out. Check `(jh)` on the deploy (2026-10-22) measured otherwise: the filter worked as a filter — Cash App Pay, Klarna and Amazon Pay were gone — and Link stayed whole: the pre-ticked *Save my information with Link for faster checkout* box, the phone-number field beneath it, *By paying, you agree to Link's Terms and Privacy.* and the Link button in the wallet row. Link is a WALLET with a setting of its own — `wallet_options: {"link": {"display": "never"}}` (`SessionCreateParamsWalletOptionsLink.display`, *Specifies whether Checkout should display Link as a payment option*, `auto` or `never`) — which `checkout_url` sends since CK-74.2 beside the filter, the filter now standing as Steven's decision of 2026-10-22 in its own right. Three rules. **(1)** A Checkout change is not done until someone has LOOKED at the sandbox's Checkout page on a fresh throwaway: a probe against the installed SDK proves a parameter exists and what it accepts, never what the hosted page renders. `(jk)` was that look for this one, and it passed on 2026-10-22 — Link gone from Checkout, and *Bank* with it — so the fallback it held ready, the Dashboard's Link switch, was never needed. **(2)** Do not read a payment-method list's literals as the set of things Checkout can show: wallets ride other methods or carry settings of their own — Apple Pay and Google Pay ride `card` and appear in neither list, and Link appears in the `allowed_` list and is governed by `wallet_options` anyway. **(3)** A record that says a surface is off because the code sends a parameter is a claim about the code until a check confirms it on the deploy. CK-74.1's banner, §13 item 7 and DATA-HANDLING said Link was off from the day they were written while the deploy offered it to anyone who pressed Upgrade; CK-74.2 says so beside each of them under new banners rather than rewriting them, and the 1.76.0 entry (in `CLAUDE-history.md` since 1.88.0) stands as written. (CK-74.2.)
- ⚠️ **`/tos` and `/privacy` are the published terms, version 12 since CK-119.2 (11 at CK-119, 10 at CK-116, 9 at CK-115, 8 at CK-114, 7 at CK-112), and they describe what the product does: a phase that stores a new kind of data, changes what deleting an account does, or makes any sentence on either page false owes them a NEW version — and every account is then asked again after sign-in.** `routes/Tos.tsx` and `routes/Privacy.tsx` are the Hub drafts' published text at a named Hub commit, word for word, and the one checkbox records agreement to both by number alone: `TOS_VERSION` on both sides (`app/services/terms.py`, `lib/api.ts`), written into `tos_acceptances` at sign-up, by a sign-in whose link carried a newer number than the person's newest, and by `POST /me/terms-acceptance`. Since CK-112 the number is enforced: the gate refuses every route behind a session but seven to an account whose newest acceptance is older, and the app draws the terms screen. The private test notice that stood at `/tos` before (versions 1 to 6, CK-26 to CK-104; each text in the Hub's `decisions/2026-08-31-private-alpha-scope.md` §3.1) taught the rules: from CK-36 to CK-73.3 it said *"Photo upload doesn't exist yet, so no photos are stored"* while nine phases stored new kinds of data, and a test PINNED the sentence present, so the suite stayed green — a test on a claim about what is NOT built passes until the thing is built and then goes on passing. Four rules. **(1)** A phase that stores a new kind of data about a person, changes what deleting an account leaves behind, or makes a sentence on either page false has the Hub draft revised and approved first, then raises `TOS_VERSION` on both sides and takes the pages from the draft at a named Hub commit, word for word, with `lib/terms.ts::TERMS_EFFECTIVE` set to the day; §3.1 names the draft versions, the commit and the date, and the tests move with it. Every account meets the terms screen at its next visit, which is the point. **(2)** Never rewrite the text under an existing number once any account has accepted it — one number means one text — and never narrow the validator's lower bound (`1 <= value <= TOS_VERSION`): a browser still on an old bundle sends the number of the text it showed, which is the true record, and that account then meets the screen. **(3)** Pin what the pages SAY, word for word: `routes/tos.test.tsx` and `routes/privacy.test.tsx` hold every heading, paragraph, list item and table cell of the drafts as literals, and a phase that changes them compares the rendered text with the drafts by a parser of its own (CK-112's: `D:\projects\temp\CK-112-measure\measure.mjs`; CK-114's: `D:\projects\temp\CK-114-work\compare-terms.py`, over the pages rendered by a throwaway test; CK-115's, CK-116's, CK-119's and CK-119.2's the same, in `CK-115-work`, `CK-116-work`, `CK-119-work` and `CK-119.2-work`). **(4)** A sentence that tells a person what they can DO is checked against what the product lets them do (CK-73.4 corrected two of the notice's under one number, before any account had accepted it). (CK-73.3; the published terms and asking again, CK-112; version 8, CK-114; version 9, CK-115; version 10, CK-116; version 11, CK-119; version 12, CK-119.2.)
- ⚠️ **The API process configures ONLY the `covey-keep` logger namespace, never the root, and keeps `propagate` True — and until CK-73.1 it configured nothing, so every INFO line the API ever wrote was dropped.** The worker calls `logging.basicConfig(level=INFO, stream=sys.stdout)` in its own entry point (`app/worker.py::main`), which configures the ROOT; the web service has no entry point of its own — uvicorn imports `app.main` — and nothing in it ever configured logging, so Python's root sat at WARNING with no handler, every INFO record from `covey-keep.billing` (and from any other app logger) was dropped before it reached a stream, and WARNING/ERROR lines surfaced only through Python's last-resort handler on stderr. CK-73's check (iq) looked for the webhook's INFO line in Render's log and found uvicorn's access lines alone — the first time anyone had looked for an API INFO line at all. Since CK-73.1 `app/logging_setup.py::configure_logging`, called once at `app.main`'s import, sets the **`covey-keep` namespace** to INFO with ONE marked handler to stdout in the worker's format, idempotent (a reimport or uvicorn's reloader finds the mark and adds nothing). Two rules bind whoever touches it: **(1) never the root** — a root `basicConfig(level=INFO)` makes every library's INFO line visible too, and the `stripe` and `botocore` INFO lines carry request URLs, which is why storage.py and services/billing.py pin those loggers and why only our own namespace is turned on; **(2) never `propagate = False`** — the suite's `caplog` captures at the root, and CK-73's never-log pins ("no URL, no email, no payload in any log record, with the root at DEBUG") read `caplog.records`, so a namespace that stopped propagating would make every one of them pass VACUOUSLY over an empty list; in production the root has no handler (uvicorn configures only `uvicorn.*`, with `disable_existing_loggers: False`), so nothing is written twice. Two consequences: the worker must never import `logging_setup` (a namespace handler beside its root handler would write every worker line twice — its import graph does not load `app.main`, pinned since CK-59 and re-asserted at CK-73.1), and **turning a line on is a data-handling act** — every INFO-or-above call the web import graph reaches was enumerated at CK-73.1 (nine, all on `covey-keep.billing`, ids and plan names only), and a new logger under the namespace is visible on the deploy the moment it is written. A traceback is a record too — uvicorn logs an escaped exception's — so since CK-102's fix-ups every engine under `app/` is built with `hide_parameters=True`, which keeps a statement's parameters out of a database error's, and every `RequestValidationError` is answered by `app/refusals.py`, which drops the value FastAPI's own 422 repeats (`input`) BEFORE anything encodes it and writes ASCII, so no refusal can fail while it is written (both pinned); never answer one any other way. Since CK-107 asyncpg's own words are covered too: a text a route takes refuses a NUL or half a surrogate pair at its field, and an instant with no UTC instant at its (`app/text.py`), so neither reaches the database; and an error that escapes anyway is answered by `app/database_errors.py`, a fixed 500 inside CORS and one line naming its class, SQLSTATE, constraint, method and route template, never its text, its `DETAIL` or the path (all pinned). (CK-73.1.)
- ⚠️ **A `StripeObject` is NOT a dict in stripe-python 16 — `.get()` and `.items` raise, and subscript is the one spelling.** The SDK's objects no longer subclass `dict`: at 16.0.0 `sub.get("customer")` raises `AttributeError: 'get' is a dict method, but a Subscription is not a dict`, and `sub.items` is refused the same way — so is any field whose name is a dict method's. Read a field as `sub["items"]` / `sub["customer"]` (a missing field is a `KeyError`) or by attribute where the name is safe (`sub.status`, `sub.id`); `services/billing.py::_field` is the one helper, and it is why `sync_subscription` never spells `.get`. Found by the first probe against the installed SDK, before any test ran — and the trap for a TEST is the mirror image: a stub that hands the upsert a plain `dict` passes where the real object fails, which is why every subscription a test hands it is built with the SDK's own `construct_from`, in the pinned API version's shape. (CK-73.)
- ⚠️ **The lock is universal and must stay so — compile it with `uv pip compile --universal`, never with `pip freeze` or a platform-specific `pip-compile` on Windows, which drops `uvloop` from the Linux deploy.** `uvicorn[standard]` requires `uvloop` only where `sys_platform != 'win32'` (and not on cygwin or PyPy — read from the installed `uvicorn-0.53.0` METADATA), and `pytest` requires `colorama` only ON Windows; a resolve performed on this machine without `--universal` would omit the first and include the second with no marker, and Render would then build without the event loop uvicorn is deployed with — a lock that passes every local check and changes the production runtime. Since CK-72 `requirements.txt` carries environment markers (`uvloop==0.23.0 ; … sys_platform != 'win32'`, `cffi` and `pycparser` excluded on PyPy) so ONE file serves the Linux deploy and the Windows dev machine, and `tests/test_requirements_lock.py` fails if `uvloop` leaves the lock or loses its marker. Two companions: `uv` keeps the versions already in a lock, so a recompile after editing `requirements.in` moves nothing else — a version move is `--upgrade-package <name>`, deliberately, and its own reviewed change — and `requirements.txt` is never edited by hand (the header says how it was made; the test checks the shape of every line). The regeneration commands are in the Commands block. (CK-72.)
- ⚠️ **A fresh database catches the enum-label trap the deploy hides, and the suite's database is fresh: a migration that names a label added by `ALTER TYPE … ADD VALUE` fails the suite even when that label committed on the deploy weeks ago.** 0028's backfill first wrote `WHERE status = 'failed'` — a 0016 `ADD VALUE` label, committed on the deploy and the dev DB since 2026-09-07, where the migration ran clean — and the suite, which builds `covey_keep_test` from 0001 in ONE transaction (`alembic/env.py`'s single `begin_transaction`), failed it with *unsafe use of new value "failed" of enum type media_status*. Measured on PostgreSQL 16.15 (CK-71): a label added by `ADD VALUE` is unusable in the transaction that added it EVEN WHEN the type was created in that same transaction — 0025's docstring calls a fresh database "the one exemption", and it is the opposite: the fresh database is where the trap fires for every label a prior migration added, and what it cannot catch is a label whose `ADD VALUE` already committed locally; the labels of a type CREATED in the transaction are fine (made by `CREATE TYPE`, not `ADD VALUE`), and a text cast over the column reads existing rows without constructing any label. Two consequences: a migration that must read or write an existing enum label a prior migration added compares `column::text` (0028's `status::text = 'failed'` is the same rows as `status = 'failed'`), and "the suite passed, so the deploy will" and "the dev DB upgraded, so the suite will" are each wrong in one direction — run the suite AND an upgrade of the dev DB before calling a migration clean. (CK-71.)
- ⚠️ **Pillow names a JPEG that carries a second image `MPO`, not `JPEG`: a format allowlist must list the real names a content type can arrive as, never the names alone.** Some JPEGs carry more than one image — the Multi-Picture Format (MPF, CIPA DC-007), which phones write to embed an HDR gain map or a portrait depth map after the photograph — and Pillow's JPEG opener hands such a file back as `MpoImageFile` with `format == "MPO"`. `DECODABLE_FORMATS` listed `JPEG` alone from CK-36 to CK-70, so an ordinary iPhone JPEG (`IMG_1721.jpeg`, 2026-09-30) passed the intent's `image/jpeg` and dead-lettered at the decoder — the allowlist and the decoder disagreeing, which CK-36's pin exists to prevent and could not see, because it pinned the NAMES the two lists spelled rather than what a phone writes under an admitted type. Since CK-70 the set is `{JPEG, MPO, PNG, WEBP, HEIF}`, enumerated from the INSTALLED Pillow and pillow-heif (`tests/test_processing.py` decodes a sample per name, each first shown to carry it), and the decoder renders frame 0 only — nothing in `processing.py`'s code may name `.seek(` (pinned); the file's other images are dropped by the rule that drops every other embedded byte, and an HDR gain map is not applied. Three facts travel with it: Pillow 12.3.0 reports an Android Ultra HDR JPEG (MPF plus an `hdrgm` XMP) as plain `JPEG`, base image only, and a later Pillow that names it `MPO` lands in the same set with the same outcome; Pillow's native AVIF plugin also accepts a `mif1`/`msf1`-branded HEIF, but its factory raises `SyntaxError` on one, so `Image.open` moves on to pillow-heif whatever the registration order (in the worker's process `HEIF` is registered first regardless, because `processing.py` registers it at import); and a dead-lettered row is terminal — its original went at the dead-letter — so the person uploads again and nothing revives it. To widen the set again, enumerate from the installed libraries (CK-70's report carries the script), never from memory. (CK-70.)
- ⚠️ **botocore reports a HEAD's error as the bare numeric status and a GET's as the named S3 code — a classifier evaluated on a HEAD must handle both, and `_is_credential_rejected` is the one place that knows it.** An S3 error is named from the XML body and a HEAD response has no body, so botocore synthesises `Error.Code` from the status: against one rejected credential in one process, `head_object` → `'401'`, `get_object` → `'Unauthorized'`, `head_bucket` → `'401'`, `list_objects_v2` → `'Unauthorized'` (check (gv), 2026-09-25; `RestXMLParser._parse_error_from_http_status` is the line). The ingest ladder's first store call is a HEAD, so from CK-35 to CK-60 `CREDENTIAL_REJECTED_CODES` — named forms only — could not match a rejected credential on the read path, the release never fired, and a mistyped key id would have dead-lettered every queued row in about twenty-one minutes; `_ABSENT_CODES` seventeen lines away had carried both forms for exactly this reason. Since CK-61 all three sites (read, write, destroy) ask `services/ingest.py::_is_credential_rejected(exc)`: the named set OR an HTTP status of 401/403 read from `ResponseMetadata.HTTPStatusCode`. **The set stays named-only — never add `"401"`/`"403"` to it**; a third classifier calls the helper or reads the status the same way, and never copies the mixed `_ABSENT_CODES` (annotated as the superseded form and left exactly as it is). **`'400'` is excluded deliberately**: a key id of the wrong LENGTH draws `InvalidArgument` / 400 because R2 length-validates before it authenticates, and that is a malformed request, not a credential fact — admitting 400 would release every genuinely bad request forever. That case is caught at boot instead: **an R2 access key id is exactly 32 hexadecimal characters, and all three (`R2_UPLOAD_*`, `R2_SERVE_*`, `R2_WORKER_*`) are shape-validated in `config.py` since CK-61** — a wrong-length or non-hex id refuses to boot naming the field and the length, never the value; the secrets are deliberately NOT shape-checked (their format is unmeasured). Two consequences: a local placeholder for a key id must be 32 hex (thirty-two zeros boot; `'placeholder'` and `replace-me` no longer do), and **a test that stubs a `ClientError` with a named code proves nothing about a HEAD** — build it with `tests/test_worker.py::_botocore_error`, which runs botocore's own parser over a raw response. (CK-61.)
- ⚠️ **`last_error` means "why this row is not progressing RIGHT NOW" — narrower than the column's name — and a released row now says so.** Since CK-57 every outcome on both ladders overwrites or clears it: the retry text while a row waits on a backoff, the dead-letter text when it is dead, `ERROR_CREDENTIAL_REJECTED` when the worker's credential was refused, NULL when nothing is wrong. Read it as *the last thing that ever went wrong* and you will misdiagnose a row — and before CK-57 that reading was the only one available, because `_release_misconfigured` settled `status` and `claimed_at` alone, so a stale reason from an earlier transient failure survived a release with nothing to say it was stale. The one lag is a HELD row (`claimed_at` set): the claim writes nothing, so the column shows what the row was waiting on before the claim until the outcome replaces it — which is why both verifier lines on it exclude held rows. It is OPERATOR-ONLY: never in an API body (`_media_body` omits it on purpose), read by the worker's log lines and a person in psql; never put it in a response. And *untouched* in the release class names `attempts` and `available_at` — the penalty half — and not this column. (CK-57.)
- ⚠️ **`api/media.py` must never import `services/ingest.py`, and `services/destruction.py` must never import `ingest`, `processing`, `storage` or botocore.** `ingest.py` imports `processing.py`, and `processing.py` is Pillow and pillow-heif — a codec stack the web process never executes. CK-58 added `from app.services import ingest` to the router for one function and, unmeasured, put 21 PIL modules and pillow-heif into every API worker's import graph; CK-59 moved that function (`mark_for_destruction`) and the sweep beside it into `services/destruction.py`, which needs the models and sqlalchemy alone, and the API imports THAT. The boundary follows the caller set — what the API and the worker both call lives in `destruction.py`; what only the worker runs (`handle_destroying`, the claim, the store calls) stays in `ingest.py`, and since CK-108 neither imports the other (the worker imports each). Check it the way CK-59 did, not by grep: `import app.main` then assert `app.services.processing`, `app.services.ingest` and every `PIL.*` are absent from `sys.modules`. A constant wanted on both sides goes in `destruction.py` or `retention.py` (`REMOVED_BIN`'s home), never in `ingest.py`. (CK-59.)
- ⚠️ **The bin sweep ships OFF, and a switch turned on before 2026-10-14 sweeps nothing.** `WorkerSettings.sweep_enabled` defaults to `False` and `render.yaml` says `"false"`; the sweep runs only when the worker's dashboard holds `SWEEP_ENABLED=true`, and it marks only rows whose `removed_at` is at or past `now − REMOVED_BIN` (30 days). The two deployed decline rows were removed on 2026-09-14, so their window closes on **2026-10-14** — a sweep enabled earlier logs nothing until then, and that silence is not a failure. When they go, the `ZZ CK-43 gated subject` counters drop by exactly two rows' worth and `media` keeps its count (the rows survive at `destroyed`, words and all). (CK-59.) **Amended at CK-73.2 (2026-10-19): `(gt)` passed on 2026-10-19 — the capture first, the switch second, both rows destroyed as predicted — and `render.yaml` now says `"true"`, so a Blueprint sync can no longer put the dashboard back to off; the code default stays `False`, so a local worker and the suite are still dark, and the sentence above stands as the history of the dark shipment.**
- ⚠️ **The deployed artifact must be a function of the commit — and until CK-60 it was not.** `requirements.txt` left `fastapi`, `uvicorn`, `sqlalchemy`, `asyncpg`, `alembic`, `pydantic-settings` and `tzdata` unpinned; both services build with `pip install -r requirements.txt`, which re-resolves against PyPI on every build; there is no lockfile. So SQLAlchemy moved 2.0.54 → 2.1.0 between CK-56's deploy and CK-58's with no commit behind it — a release whose Linux wheel had been on PyPI for under two hours — and (gm), which compared the two deploys and called the extraction clean, was comparing two changes while able to see one. **Never infer "the diff did this" from two deploys until both build logs' `Successfully installed` lines agree with each other and with the file**; a green verifier proves the state, not the cause. Since CK-60 the seven are pinned exactly and **SQLAlchemy is held at 2.0.54 deliberately, one minor behind the last resolve** — the version every real destruction and the 187 → 190 verifier work ran under; bumping to 2.1 is its own reviewed change with its own checks, never a "while we're here". **Two things still float**: the transitive tree (`greenlet`, `starlette`, `mako`, `pydantic-core` and the rest re-resolve every build — a lockfile plus a changed `buildCommand` is owed and is Steven's decision), and the LOCAL venv, which no pull rebuilds — it had run 2.0.52 since 2026-08-18, a version neither deploy ever carried, so **after any change to `requirements.txt`, `pip install -r requirements.txt` in `backend/.venv` before trusting a green suite, and record which versions it ran against**. `alembic` is the sharpest of the seven: the pre-deploy runs it against the live database while the old instance still serves. (CK-60.) **⚠️ AMENDED at CK-72 (2026-10-11) — the two floating things named above are fixed, and the sentences stand as history.** `requirements.txt` is now the universal, hash-checked LOCK compiled from `requirements.in` against Render's verified installed set for `e2e48b0` (CK-71): `greenlet`, `starlette`, `mako`, `pydantic-core` and every other transitive package are a function of the commit, each with its hashes, and both services' `Successfully installed` lines must match the lock exactly (check (il) — a moved version there is a stop, never a reason to re-lock). The local venv is rebuilt from the two locks — `pip install -r requirements.txt -r requirements-dev.txt` into a fresh venv — so the suite runs on the deploy's tree: CK-72's rebuild moved seventeen packages the venv had carried since 2026-08-18 (`starlette` 1.6.0 → 1.7.0, `greenlet` 3.5.5 → 3.5.6, `pydantic-core` 2.46.4 → 2.50.0 among them) with every direct pin unchanged. `render.yaml`'s build command did not change, because the lock IS `requirements.txt`; `uv` is the compiler and a dev tool only. (CK-72.)
- ⚠️ **`claimed_at` means "a worker holds this row" on BOTH ladders, not just `processing`.** `_claim` (`app/services/ingest.py`) stamps it unconditionally, because a destroy job is claimed IN PLACE — `destroying` is both the queue and the claim, so the rung does not move when a worker takes one. A `destroying` row therefore carries a stamp while it is held and has none when it is freshly marked or has dead-lettered, which makes "set iff `processing`" false and NOT repairable as an iff on that rung. The verifier asserted the iff until CK-56 and read 189/1 on any held destruction — a ≈543 ms window per row, so five runs missed it, but a stalled claim needs a live worker to clear it and Phase B's sweep makes the window routine. Tell a claim from a dead-letter by `claimed_at`, never by the rung: "the rung is `failed`" is true on the ingest ladder alone. (CK-56.)
- ⚠️ **`PUBLISHED_PREFIX = "media/"` (`app/services/storage.py` l.159) — the constant's NAME says published and its VALUE does not.** `published` is the BUCKET (`R2_BUCKET_PUBLISHED`); `media/` is the key prefix inside it, so a published object's key is `media/<media_id>/<layer>` — never `published/…`. The quarantine side has the same shape (`QUARANTINE_PREFIX = "uploads/"`: an original's key is `uploads/<media_id>`), and the one home for both layouts is `storage.quarantine_key` / `storage.published_key`. This cost CK-54's dev-deploy verification a check written against the wrong path. Read a key layout from those two functions, never from a bucket's name. (CK-55.)

## Directory map

```
covey-keep/            # the code root (this repo)
├── frontend/          # Vite + React + TypeScript PWA (vite-plugin-pwa, react-router-dom); Netlify builds it
│   ├── .gitignore         # Vite's stock ignores (node_modules, dist, editor files)
│   ├── .nvmrc             # Netlify's Node version, exact (22.23.4); moving it is a reviewed one-line change
│   ├── .oxlintrc.json     # oxlint: rules-of-hooks and only-export-components
│   ├── README.md          # install, run and build
│   ├── index.html         # the app shell: data-theme="dark", then the one pre-paint script that sets a stored light; the icons' links; its %PRODUCT_NAME% title is filled at build by vite.config.ts's brandTitle
│   ├── package.json       # scripts (dev, build = tsc -b && vite build, lint = oxlint, test = vitest run) and dependencies
│   ├── package-lock.json  # npm's lockfile; generated, never edited by hand
│   ├── tsconfig.json      # references the app and node configs
│   ├── tsconfig.app.json  # compiler options for src/
│   ├── tsconfig.node.json # compiler options for the Vite config files (nodenext)
│   ├── vite.config.ts     # React, brandTitle, VitePWA (autoUpdate; woff2 and webp precached), the manifest; injectRegister MUST stay null; importScripts: alerts-sw.js
│   ├── vitest.config.ts   # jsdom; a 30 s limit on a test; the test-support setup file; aliases virtual:pwa-register/react to the test-support stub; processes ?raw CSS alone (vitest blanks the rest)
│   ├── public/            # static files served as they are, from the app's own origin
│   │   ├── alerts-sw.js   # alerts in the app's one service worker (workbox.importScripts): shows what is sent, opens what is pressed; no session, no request
│   │   ├── favicon.ico, favicon-32x32.png, favicon-16x16.png # the browser tab's icon, the quail's head
│   │   ├── apple-touch-icon.png # an iPhone's home-screen icon: the quail on off-white, opaque (iOS fills a transparent one with black)
│   │   ├── icon-192.png, icon-512.png, icon-maskable-512.png # the manifest's icons; maskable is Android's, inside the safe circle
│   │   ├── icons.svg   # an SVG symbol sprite from the Vite scaffold
│   │   ├── fonts/      # the self-hosted display face, precached
│   │   │   ├── sourceserif.woff2    # Source Serif 4, variable 400–600: headings, card titles, the brand name, the plan's numbers
│   │   │   └── SourceSerif4-OFL.txt # its SIL OFL 1.1 licence, shipped beside it (the licence's own obligation)
│   │   └── img/        # the pictures before the app, precached; every one decorative (alt="")
│   │       ├── covey-keep-quail-640.webp      # the full quail: the sign-in lockup and the waiting screens
│   │       ├── covey-keep-quail-head-192.webp # the quail's head: the small brand mark
│   │       ├── holiday-table-print.webp       # the middle sign-in print (a holiday table, no people), its edges darkened in the file, sized to its largest frame at 2×
│   │       ├── string-lights-print.webp       # a sign-in print (stock, no people), sized to its largest frame at 2×
│   │       └── thanksgiving-print.webp        # a sign-in print (stock, no people), sized to its largest frame at 2×
│   └── src/               # the application; each test sits beside its subject (*.test.ts, *.test.tsx)
│       ├── main.tsx       # the entry: StrictMode, BrowserRouter, AuthProvider, App
│       ├── App.tsx        # the route table in AppUpdateProvider; ONE layout route (RequireAuth around Frame) for every signed-in page; `*` is PageNotAvailable
│       ├── App.css        # the class vocabulary every screen reuses, in the look, and the touch area (every control 44 to the touch); names no colour
│       ├── index.css      # the stylesheet entry: styles/tokens.css, then styles/base.css
│       ├── styles/        # the look (CK-81)
│       │   ├── tokens.css     # THE ONLY PLACE A COLOUR IS NAMED: the mockup's tokens, a light and a dark block with the same names
│       │   ├── base.css       # the font face, the page, the grain and the glow, focus, the type, motion
│       │   ├── touch-area.test.ts # every named control's ::after 44 by 44, positioned, no colour; the midpoint caps; two inputs' labels; the rows, the gaps
│       │   └── look.test.tsx  # the tokens, colour's one home, honey, each stored choice's one module, the mat, the chat's column, the font, the precache
│       ├── vite-env.d.ts  # type references for Vite and vite-plugin-pwa
│       ├── brand.ts       # PRODUCT_NAME, TAGLINE and MAKER_LINE — the only frontend home for user-visible brand strings
│       ├── brand.test.tsx # pins the heading, tagline and title to brand.ts
│       ├── auth/          # session state
│       │   ├── AuthContext.tsx # AuthProvider: the session, signIn/signOut, the /auth/me load, the zone capture once terms are current; signOut clears the return
│       │   ├── context.ts      # the AuthState and Person types (plans_offered and terms_current optional) and the context object
│       │   ├── useAuth.ts      # the useAuth() hook
│       │   ├── profile.ts      # mergeProfile: a profile's answer over the person held now; nothing held, nothing written
│       │   └── profile.test.ts # the answer's fields replace, the rest kept; null and another person write nothing
│       ├── components/    # shared components and the app-update provider
│       │   ├── AppUpdateProvider.tsx # THE one owner of the service worker: useRegisterSW exactly once; hourly and on-visible checks
│       │   ├── AuthArt.tsx           # the pictures before the app — the sign-in prints, the quail, the small brand mark — the frame's quail head, and the empty cover (EmptyCover, and EmptyCoverCard on a page's card); every image alt=""
│       │   ├── Cover.tsx             # THE cover component: a 42px thumbnail, a page's cover card at the mockup's measure (wide — a group's page and a gathering's, with a badge on a gathering's; with no cover its empty cover a row in the flow, .cover-lead, beside Change cover), a list's featured card (hero) or grid card (tile), a section's head on a group's page (banner: never the empty cover, minted as it nears the viewport), or a group's panel in Rail and panel (panel: the web layer, the words on their own scrim), or a calendar day's cover (mark: the thumbnail layer, sized by its container); the layer from the variant's one table, the empty cover or the ground; a blob: URL from the cache, never a presigned one; DateBadge; CardLine (a card's date and time kept whole)
│       │   ├── cover.test.tsx        # the component's states and layers, no presigned URL anywhere, the covers' styles adding no token, the menu through the cache; the wide card's empty cover a row in the flow
│       │   ├── PageCover.tsx         # a page's cover card (the wide card, and a gathering page's badge) with the <h1> inside; for organisers Change cover over its panel: Upload a picture (followed to ready), Remove cover's step — the card's own — the hint; after an answer focus in the panel: the step on itself, never its Remove cover, a landing on Upload a picture (CK-95)
│       │   ├── Frame.tsx             # every signed-in page's frame: the two bars (none on a chat), a drawer or a column for the menu; useKeepPlace; the dot
│       │   ├── frame.test.tsx        # the frame through the real route table: which routes carry it, the bars, the drawer as a dialog, the column, Home retired
│       │   ├── Menu.tsx              # the menu in either layout: One list, or the rail and a panel read from the address; re-reads on its signal; the dot
│       │   ├── menu.test.tsx         # the two lists, at most five coming up, never photos-only, Try again, the re-read on navigation, the footer
│       │   ├── Icons.tsx             # the mockup's hand-drawn icons, the chat's bubble and Send's among them, 24px, currentColor, aria-hidden; no icon set
│       │   ├── appUpdate.ts          # the update-state context and its type
│       │   ├── useAppUpdate.ts       # useAppUpdate(), every reader's hook
│       │   ├── AlertLanding.tsx      # a pressed alert in a window already open: goes to its address, or parks it for after the sign-in
│       │   ├── AlertsCard.tsx        # the card on Groups that offers alerts on this device, once; an iPhone's Home Screen steps; the browser asked inside the press
│       │   ├── AlertsSection.tsx     # You → Alerts: this device, whether it shows what messages say, the four kinds, quiet hours; no switch moves before the answer
│       │   ├── PwaUpdatePrompt.tsx   # the update notice (Reload, Not now), a reader of the provider
│       │   ├── app-update.test.tsx   # one registration owner in the tree, the notice, the checks
│       │   ├── RequireAuth.tsx       # route guard: signed out goes to `/` (parking path + query, never the hash); terms not current, the terms screen
│       │   ├── FieldError.tsx        # FieldError and FormLevelErrors: the 422 mapper's rendering half, role="alert"
│       │   ├── PasskeySection.tsx    # Settings' passkey list: add and remove; quiet, never promoted; after an answer focus on Add a passkey, the Remove pressed, or the next Remove (CK-94); its error line an alert; since CK-96 a failed read's line an alert with Try again, landing on Add a passkey
│       │   ├── GatheringMedia.tsx    # the Photos section: count, Select, upload, rows, words, search, review, both bins, the grid, the viewer's set and acts
│       │   ├── DownloadSelection.tsx # the grid's select mode: its group and line, Select all, Download {n}, Cancel, Done; the run useDownloadRun's
│       │   ├── useDownloadRun.ts     # THE ONE DOWNLOAD RUN: saved one by one or shared in sets, its lines, Try the rest; the select mode and the terms screen call it
│       │   ├── TermsScreen.tsx       # the terms screen: accept, or download your photos, delete your account, sign out; in place of a page while terms wait
│       │   ├── TermsLabel.tsx        # the terms checkbox's approved label, its two names links to /tos and /privacy; on sign-in and the terms screen
│       │   ├── GroupPhotos.tsx       # a group's photos in sections: its one read joined to the strip's list by gathering_id, the head, a banner or a plain head, the preview, See all, the photo viewer for viewing only; no act and no read of the group's seat; the arrival at #photos from another page or its own, once per key, none on a return; Try again's answer on the heading or the new Try again (CK-95)
│       │   ├── usePreviewWide.ts     # the preview's width and its 6 and 8; one copy for both pages
│       │   ├── useViewerEntry.ts     # the viewer's one history entry, exactly { photoViewer: true }: its push, pop and Back effect; one copy for both pages
│       │   ├── useNearViewport.ts    # a ref and whether its element is near the viewport (a 200px margin; at once under jsdom); read by LazyThumbnail and the banner
│       │   ├── useKeepPlace.ts       # THE ONE OWNER OF A NAVIGATION'S SCROLL, called once from Frame: acts only on a pathname change; a return by history or by a link to the page just left, or a new page at the top; the record in a ref alone; a return held until the window (5 s), the person's act, a pathname change or the frame going; focus back to a link pressed from the keyboard
│       │   ├── pagePlace.ts          # the context a page reads about its own visit: isReturn, shownAll, rememberShownAll; outside the frame every page is a new visit
│       │   ├── CalendarView.tsx      # the calendar, one component for the tab, a group's calendar and Your gatherings' Calendar view: one read per shown month of CK-90's route alone, in the profile's zone; the month card (a button per day, one tab stop, the arrows), covers on a phone and chips from 640px, the day's list with each row's answer chip or photo count; every move replaces ?day=, never a history entry; Nothing on this day. only once the answer lands; Try again landing on the day's heading or the new Try again (CK-96)
│       │   ├── ChatView.tsx          # a chat's screen: the header (typing), the thread of rows (the only scroller), the box; the line, a landing lit, focus
│       │   ├── ChatEntry.tsx         # a thread's entries: a message (its gathering's name, chips, React, Reply in), a hidden gathering's link, a held row, a line
│       │   ├── ChatPhotos.tsx        # someone's photos in a chat, up to four and +N, and the photo viewer over the chat, for viewing only
│       │   ├── EmojiPanel.tsx        # the box's emoji button and its panel: at the caret, by arrows, focus never moved by a press on a phone
│       │   ├── keyboard.ts           # hasKeyboard: a mouse and a keyboard's device, where Enter sends; one copy
│       │   ├── ChatMute.tsx          # the bell in a chat's header, and the strip that says its alerts are muted; useChatMute.ts's state
│       │   ├── ChatPreview.tsx       # the Chat card, one row: the bubble and its dot, Chat, a line from the open read, Open chat; read again on the dot's turn
│       │   ├── NewDot.tsx            # the dot: NewWords, its visually hidden words, and NewMark, its aria-hidden mark; drawn from lib/chatsNew.ts's store
│       │   ├── useChat.ts            # a chat kept current: the open read or one message, later pages, the check, a changed view read again, photos, sending, the place
│       │   ├── useChat.test.tsx      # the hook on fake timers under StrictMode, every answer given by hand
│       │   ├── useChatMute.ts        # a chat's alerts, muted by its reader for themselves alone; the button says what a press would do
│       │   ├── useChatRows.ts        # a chat's elements by message id (rows, React, chips, picker buttons), for focus and for the thread's place
│       │   ├── useThreadScroll.ts    # where a thread stands: opens at the line, one message or the newest, held still, the caller's send in view, the dot, seen
│       │   ├── useVisualViewport.ts  # the part of the window that can be seen, a phone's keyboard aside
│       │   ├── chatArrival.ts        # the context that tells a chat its <h1> is owed focus, where the drawer closed on it
│       │   ├── OutsideInvitations.tsx # inviting people outside the group: the card (its switch never moved before the server answers; the turn-on step always, the turn-off step only when the preview names someone or something pending; the page's email form and Waiting on handed in) and the alert (Got it posts the dismissal once); after a failed change focus goes back where it can be tried again, and no move takes focus from outside the card or the alert (CK-93.1), on the shared hook since CK-94; reads only what the page hands it — the body decides
│       │   ├── PastMessages.tsx      # the People page's Past messages card, the admin's: a step to open, one press to close; the switch waits for the server
│       │   ├── HomeScreenSteps.tsx   # how to add the app to an iPhone's Home Screen: four numbered steps, one copy for the card and You
│       │   ├── InvitationStep.tsx    # the landings' step for an invitation sent elsewhere: Accept as {name}, or Sign out and use the invited address
│       │   ├── InviteByEmail.tsx     # CK-25's email form and Waiting on, one copy for a standalone gathering's Invitations section and the outside card; Waiting on's list carries `.address-list`; the page holds the state and the handlers, and the field's and the button's refs (fieldRef, submitRef: where focus goes after an answer, CK-94); since CK-96 a failed Revoke's line beneath that row's Revoke, an alert, and each Revoke a ref
│       │   ├── WaitingInvitations.tsx # what waits on Groups, a card each: an emailed invitation (Accept), an opened group link (Ask to join, Not now), a request not yet decided
│       │   ├── useFocusRequest.ts    # THE ONE FOCUS MECHANISM after an answer (CK-94, lifted from CK-93.1's card): requestFocus(target), the request held in state and spent after the render that draws its target, and only from the body or inside the act's section (mayTakeFocus); firstFieldWithError, useRefMap
│       │   ├── useFocusRequest.test.tsx # the hook: state spent once after the render that draws its target, the container rule, the same target twice, a function target and container read when spent
│       │   └── PhotoViewer.tsx       # the photo viewer, a modal dialog: the bar (Close, Full screen, Download), the web layer, the words and acts, the strip; TagList, LazyThumbnail
│       ├── lib/           # API types, calls, copy and helpers, one module per subject
│       │   ├── api.ts                # API_URL, apiFetch, authFetch (a 401 clears the session); TOS_VERSION = 11, never renumbered
│       │   ├── session.ts            # the session token in localStorage
│       │   ├── timezone.ts           # IANA zone helpers: zone names, never offsets
│       │   ├── datetime.ts           # wall clock ↔ instant in an explicit IANA zone (the profile zone); formatDay, formatWeekdayDay, formatTime, formatDayWithYear, badgeParts; formatInstantRange, When's line with its weekday
│       │   ├── datetime.test.ts      # conversions against a zone forced to differ from the runner's
│       │   ├── formErrors.ts         # the one path from a 422 body to inline field errors, with each field's error type
│       │   ├── formErrors.test.ts    # the mapper: loc to field, form-level fallbacks, error types
│       │   ├── url.ts                # safeHttpUrl: the render guard for user-controlled URLs, http and https only
│       │   ├── url.test.ts           # the guard against the backend validator's hostile set
│       │   ├── accountDeleted.ts     # ACCOUNT_DELETED_SIGNAL: the one-shot navigation state that lets /account-deleted end the session
│       │   ├── accountDeletion.ts    # the deletion link: the ask, the preview, the confirm, the fragment read once, every line; the token in memory alone
│       │   ├── invitations.ts        # gathering-invitation types, acceptInvitation (confirm_other_address optional), the parked token; REVOKE_REFUSED
│       │   ├── gatherings.ts         # gathering types, labels, the form's offer (no memorial); roleFlags, viewOf; the lists' sections
│       │   ├── gatherings.test.ts    # roleFlags and viewOf gate closed on anything unknown; the coming-up rule, the sections and the card lines
│       │   ├── myInvitations.ts      # a link opened, what waits, the presses and Not now, and every line; nothing stored
│       │   ├── outsideInvitations.ts # inviting people outside the group: outsideFlags, the one read of the three body fields, failing closed; the PUT, the preview and the dismissal answering codes; turnOffNeedsStep; every line, the approved words as written
│       │   ├── outsideInvitations.test.ts # the flags fail closed; the turn-off sentence's forms; the calls' codes; every line as a literal
│       │   ├── places.ts             # a member's place on a group's gathering: the three labels, readPlaces, setPlace, placesBody
│       │   ├── places.test.ts        # the three words; everyone Invited sends neither list
│       │   ├── possessive.ts         # a name's possessive: an apostrophe alone after a final s, 's otherwise; one copy
│       │   ├── possessive.test.ts    # The Lees', Chris', Anna's, the empty name; the settled cover line through it
│       │   ├── coHosts.ts            # co-host types, the add and remove calls, and their copy
│       │   ├── coHosts.test.ts       # each call answers the code, never the wording; the copy
│       │   ├── rsvps.ts              # RSVP types, labels, NOT_ANSWERED, companions and totalGoing; arrival time is a bare clock time, never zone-converted
│       │   ├── rsvps.test.ts         # arrival time under a zone forced to differ from the runner's
│       │   ├── groups.ts             # group types, calls and copy; groupRoleFlags (isAdmin, organises), the one read of the role; the count in people; readGroupMedia, a group's photos in sections
│       │   ├── covers.ts             # covers: the one-fetch read into a blob: URL, the cache, the change signal, set, clear, upload, every approved line
│       │   ├── covers.test.ts        # the read, the cache, the session clearing, the upload's exact calls, the codes, the words as literals
│       │   ├── groups.test.ts        # the flags, every call's codes, the copy
│       │   ├── chatHistory.ts        # past messages: historyCard, the one read of the setting and the seat; the PUT's codes; the card's approved words
│       │   ├── chatHistory.test.ts   # who gets the card, the call's codes, every word as a literal
│       │   ├── groupJoining.ts       # joining's calls (acceptance, confirm_other_address optional), parked tokens, copy; the link's URL in share alone
│       │   ├── groupJoining.test.ts  # no property holds the URL; the device is called inside the click
│       │   ├── returnPath.ts         # the sign-in return: a same-origin relative path, never a fragment, fresh for 30 minutes
│       │   ├── returnPath.test.ts    # every hostile path refused at park and at take
│       │   ├── pendingSignIn.ts      # a sign-in asked for and not finished: its request's id and time on the device for 15 minutes; never the address or a code
│       │   ├── pendingSignIn.test.ts # exactly { requestId, sentAt }, the 15 minutes, malformed and throwing storage
│       │   ├── signInLanding.ts      # where a sign-in lands, one copy for a link, a code and a passkey: the return, a parked invitation, else /groups
│       │   ├── frame.ts              # the sections, the menu's two reads, panelOf (a chat: its group's panel), isChatAddress, announceMenuChange
│       │   ├── frame.test.ts         # the sections, sectionOf, at most five coming up and never photos-only; panelOf's table of addresses, the panels' limits and order
│       │   ├── theme.ts              # THE ONE MODULE that reads or writes the stored theme (covey-keep:theme) or the attribute; dark by default
│       │   ├── theme.test.ts         # exactly dark is dark; storage failures; index.html's pre-paint script, executed
│       │   ├── menuLayout.ts         # THE ONE MODULE that names the menu layout's key (covey-keep:menu-layout): exactly rail is Rail and panel; a refused choice held for the load; a subscription, so the menu follows You at once
│       │   ├── calendar.ts           # the calendar's days (strings in the profile's zone, dayOf and dayStart the only bridges), the month's read range, the days a date covers, the selection, every line and word, the read, useCalendarDay (?day= by replace)
│       │   ├── calendar.test.ts      # the days in a zone forced to differ, across a daylight-saving change and east of UTC; the days a date covers; the selection; every line as literals
│       │   ├── chat.ts               # the chat's types, calls, merge, every approved line; a 5xx on a send a lost answer; nothing stored
│       │   ├── chat.test.ts          # the merge in the server's order, what a send leaves in the box, the calls' codes, links, day lines, every line
│       │   ├── timeline.ts           # a chat's rows: a run's name once, a hidden gathering's in one line, photos and where each row ends; the photos' read and arrivals
│       │   ├── timeline.test.ts      # the rows, the joining, new and read, where a row ends, a day between, the photos of a range and what arrived, every line
│       │   ├── emoji.ts              # the emoji panel's six groups, 150 of the device's own, each with its name
│       │   ├── emoji.test.ts         # the groups and that no emoji or name is there twice
│       │   ├── alerts.ts             # alerts: the caller's choices, device and mutes in memory, every call and line; a device kept in step with the sign-in
│       │   ├── alertDevice.ts        # what this device's browser can do, its address (never kept, shown or logged), Not now; the one asker of a browser
│       │   ├── alertDevice.test.ts   # what each browser can do, the address given, asked again or let go of, Not now kept
│       │   ├── alertsWorker.test.ts  # alerts-sw.js run as served, against a stand-in worker: what it shows, what a press opens, what it closes
│       │   ├── chatsNew.ts           # THE DOT'S STORE, in memory: GET /chats/new beside the menu's reads, every 60 s while visible; emptied with the session
│       │   ├── chatsNew.test.ts      # the pace on fake timers, hidden and back, never two at once, a change of session, the open chat kept out
│       │   ├── gatheringsView.ts     # THE ONE MODULE that names Your gatherings' view key (covey-keep:gatherings-view): exactly calendar is the Calendar view; a refused choice held for the load; a subscription
│       │   ├── gatheringsView.test.ts # exactly calendar is the Calendar view; a throwing read, a write alone throwing; the subscription
│       │   ├── menuLayout.test.ts    # exactly rail is Rail and panel; a throwing read, a write alone throwing; the subscription
│       │   ├── media.ts              # media types, the upload and read helpers (a presigned URL never leaves its call), every photo state's copy; photoCountLabel, the one copy of a photo count; isPublishedPhoto, what the grid holds; whoFor, and readPublishedPhotos, the viewer's set on a group's page
│       │   ├── media.test.ts         # the HEIC fallback, the state lines, the upload helpers
│       │   ├── media-words.test.ts   # size from the File, the trimmed filename, the caption and tags patches
│       │   ├── media-review.test.ts  # the waiting line from each seat, the review calls and refusal lines
│       │   ├── media-bin.test.ts     # the bin acts, their refusal lines, the days-left count
│       │   ├── media-failure.test.ts # each failure reason's line and retry
│       │   ├── downloads.ts          # Download: the links (a local, one fetch each), the full-size File, its name, share or save, every line; no URL kept
│       │   ├── downloads.test.ts     # the names, the device's path, save and share, the links' outcomes, the batches; no other file asks for a link
│       │   ├── billing.ts            # plansOffered (exactly true); the plan screen's types, Checkout and portal acts (URL followed in the call), copy
│       │   ├── billing.test.ts       # every number from the body; the URL never returned
│       │   ├── terms.ts              # the terms: TERMS_EFFECTIVE, the address and mailboxes, termsPending (exactly false), the terms screen's words
│       │   └── passkeys.ts           # WebAuthn ceremonies and usernameless sign-in
│       ├── routes/        # one screen per route in App.tsx's table, tests beside them
│       │   ├── SignIn.tsx                   # `/`: the prints, the lockup, the form, the sent card with the code's field (drawn again after a reload), Use a passkey; focus
│       │   ├── AuthCallback.tsx             # `/auth/callback`: the session from the fragment, then takeSignInLanding's page
│       │   ├── Gatherings.tsx               # `/gatherings`: the featured card, Coming up, Past with Show all (still open on a return), Photos you can see; its empty state, Try again; since CK-91 the switch, Cards or Calendar (stored through lib/gatheringsView.ts), the Calendar view reading the calendar route alone; Try again landing on the <h1> or the new Try again (CK-96)
│       │   ├── GatheringNew.tsx             # `/gatherings/new`, and a group's form with Who it's for; no Memorial offered
│       │   ├── GatheringDetail.tsx          # `/gatherings/:id`: crumb, cover, When, RSVP, Chat card, Photos, Who it's for, outside card, invitations, co-hosts
│       │   ├── Groups.tsx                   # `/groups`: the featured card and More groups, each card's count in people and the role kept whole; Try again landing on the <h1> or the new Try again (CK-96)
│       │   ├── GroupNew.tsx                 # `/groups/new`: headed New group; one Name field and no type control; a refused create puts focus on the field or Start group (CK-94)
│       │   ├── GroupDetail.tsx              # `/groups/:id`: the cover card, actions, Chat card, the strip, the photos in sections; never reads the members
│       │   ├── GroupPeople.tsx              # `/groups/:id/people`: the crumb, People, Members and their acts, requests to join, invite people (the Pending invitations list carrying `.address-list`), past messages, rename, leave — moved from the group's page unchanged; after every act's answer focus where the Focus after an answer convention's table says, each step a group labelled by its sentence, never its destructive button (CK-94); since CK-96 its four Try agains landing on their headings or the new Try again, and a failed Revoke's line on its row
│       │   ├── GroupGatheringNew.tsx        # `/groups/:id/gatherings/new`: reads the group and its members, then GatheringNew with inGroup; Try again landing on the form's <h1> or the new Try again (CK-96)
│       │   ├── GroupJoin.tsx                # `/groups/join`, signed in or out: the shared link's landing; signed in, on to Groups, nothing asked; Try again
│       │   ├── GroupInvitationAccept.tsx    # `/groups/invitations/accept`: signed in, on to Groups, nothing accepted, or the step where sent elsewhere; Try again
│       │   ├── InvitationAccept.tsx         # `/invitations/accept`: signed in, on to Groups, nothing accepted, or the step where sent elsewhere; Try again
│       │   ├── Settings.tsx                 # `/settings`: profile, Your plan where offered, sign-in email, passkeys, the delete card (asks for the link); focus
│       │   ├── Plan.tsx                     # `/plan` where plans are offered, else the catch-all's screen: the plan, usage, the other plans, Checkout's wait
│       │   ├── Tos.tsx                      # `/tos`: the Terms of Service, version 12 — the Hub draft at e8a6f2d word for word (the Gotcha)
│       │   ├── Privacy.tsx                  # `/privacy`: the Privacy Policy, version 12 — the Hub draft at e8a6f2d word for word, tables with header cells
│       │   ├── EmailChangeResult.tsx        # `/email-change`: an email-change confirmation's outcome
│       │   ├── AccountDeletion.tsx          # `/account-deletion`: the link's page; the fragment read once and dropped, a preview, deletion on the press alone
│       │   ├── AccountDeleted.tsx           # `/account-deleted`: ends the session once rendered, on the deletion's one-shot signal alone
│       │   ├── PageNotAvailable.tsx         # `*`: keeps the address, reads nothing from it, offers Reload when a newer version waits
│       │   ├── Calendar.tsx                 # `/calendar`: the Calendar tab, and a group's calendar at ?group=<id> (its name read first, its opening day from its gatherings only with no day; Showing … only and Show all groups; the group page's not-found screen for a group the caller cannot read); Try again landing on the <h1> or the new Try again (CK-96)
│       │   ├── You.tsx                      # `/you`: the person, Menu layout and Appearance, Alerts, Settings, Your plan where offered, Sign out; Try again
│       │   ├── account-deleted.test.tsx     # the deletion from its link, real route table, lands on /account-deleted, then signs out
│       │   ├── account-deletion.test.tsx    # the card asks, deletes nothing, says to download first; the page: preview, fragment gone, each state, its list
│       │   ├── add-another-date.test.tsx    # Add another date on the new date's Starts, on both New gathering forms; a person elsewhere keeping their place
│       │   ├── alerts.test.tsx             # alerts, real route table: the card, You → Alerts, a chat's mute, a press's landing, the device in step with the sign-in
│       │   ├── calendar.test.tsx            # the calendar through the real route table: the tab, a group's calendar and the Calendar view; the read, the days, the moves and the address, the day's list, the states, the frame's fourth section, the panel's row, the switch
│       │   ├── Chat.tsx                    # `/groups/:id/chat` and `/gatherings/:id/chat`: ChatView, keyed by its place, at one message (?at=) or ready to answer
│       │   ├── chat-emoji.test.tsx        # the emoji button: at the caret, focus by device, the arrows, what closes it, what is sent
│       │   ├── chat-timeline.test.tsx     # the timeline, real route table: a gathering's messages and photos, links, a landing, Reply in, a view changed under its reader
│       │   ├── chat.test.tsx               # both chat pages, real route table: drawing, sending, Delete and Remove by seat, held rows, the live region
│       │   ├── chat-ways-in.test.tsx       # the Chat card on both pages, the pill, the photos-only view's none of it, the panel's row
│       │   ├── chat-card.test.tsx          # the slim Chat card: one open read, the line's every form, the dot agreeing with it, the second read
│       │   ├── chat-dot.test.tsx           # the dot in both layouts and on both cards, one read beside the menu's, nowhere else, the session
│       │   ├── chat-new-photos.test.tsx    # new photos, real route table: where a chat opens, the line, the reading place, the button's dot, what is read out, the card
│       │   ├── chat-reactions.test.tsx     # the chips by seat and kind, a memorial's, none on a line, held row or card; React, the picker, who reacted
│       │   ├── chat-reading.test.tsx       # where a chat opens, what holds it, the caller's send, the button and its dot, reading on, the place, typing
│       │   ├── focus-chat.test.tsx         # focus after every act's answer in a chat, a 404 and the drawer's row, a person who moved on keeping their place
│       │   ├── co-hosts.test.tsx            # the role from caller_role; co-host management from both seats; a step found by its sentence (CK-94)
│       │   ├── covers.test.tsx              # covers through the pages: the lists, the cards, Change cover by seat, the upload, Remove cover, the viewer
│       │   ├── downloads.test.tsx           # the viewer's Download and the select mode, on a computer and a phone: lines, batches, Try the rest, focus; no URL
│       │   ├── focus-covers.test.tsx        # focus after an answer on Change cover — Upload a picture's endings, Remove cover's step, Keep it, its refusal and landing — and on a group's photos' Try again, a person who moved on keeping their place
│       │   ├── focus-entry.test.tsx         # focus after an answer on sign-in, Your plan and the group's link landing — the sent card, Use a different address, the refusals, already_subscribed, the Checkout wait, a new screen, each Try again — a person who moved on keeping their place (CK-96)
│       │   ├── focus-forms.test.tsx         # focus after a refused or landed create on the gathering forms and New group, and a person who moved on keeping their place
│       │   ├── focus-gathering.test.tsx     # focus after every act's answer on a gathering's page — RSVP, the edit forms, When, the invite form, Revoke, the prompt, Who it's for, the co-hosts — each step on its group, each keep on its opener, a person who moved on keeping their place
│       │   ├── focus-photos.test.tsx        # focus after every act's answer in a gathering's Photos section — each row act, its step and keep, THE ROW GONE in the queue, the Removed view and All photos, the editor, Refresh the list, the batch, Show all photos, the upload, Try again — a person who moved on keeping their place; a tag's 422 on its chip's Remove since CK-96; CK-95's four switchingToQueue tests gone with the row's Remove from gathering (CK-97)
│       │   ├── focus-leftovers.test.tsx     # the focus leftovers (CK-97): Your plan's already_subscribed line, the co-host line with the roster failed, You's and the invitation pages' Try again, Decline it's wait, the Removed view's delete words, a view switch and another gathering drawing nothing old, no row's Remove from gathering, the date forms and Invite people on their first field
│       │   ├── focus-heading-and-gate.test.tsx # Show co-hosts and the review gate (CK-98): Show co-hosts on Co-hosts at once, its read moving nothing more; a move between two gatherings opening no review and scheduling no re-read from the last one's rows, the queue view to All on a review-off gathering (a stranded photo included); Remove this date, a tag chip's Remove and Add tag landing where the next control is
│       │   ├── focus-people.test.tsx        # focus after every act's answer on a group's People page — rename, the member acts, requests, the link, the invite form, Revoke, Leave — each step on its group and never its destructive button, each keep on its opener, a person who moved on keeping their place
│       │   ├── focus-reads.test.tsx         # every failed read's Try again — the menu in both layouts, the calendar, both lists, a gathering's page and Who it's for, a group's page and its strip, the group gathering form, the People page's four — landing on its heading or <h1>, failing again on the new Try again, the menu's described by its line (CK-96)
│       │   ├── focus-rest.test.tsx          # the four reads given a Try again (the RSVP block, the invitation list in each section, the co-host list, the passkeys), Revoke's line on both pages and the three Cancels (CK-96)
│       │   ├── focus-riders.test.tsx        # CK-95's riders: a stale queue body landing nothing and leaving THE ROW GONE owed, a refusal line gone after Use as cover and after a save (CK-96)
│       │   ├── focus-settings.test.tsx      # focus after every act's answer on Settings: profile, email change, passkeys, the delete card; errors alerts, Saved. a status
│       │   ├── focus-viewer.test.tsx        # focus after every act's answer in the photo viewer — its three steps on the step and a second press sending nothing, each keep, refusals, Use as cover, the editor, Refresh the list, Retry on both pages — the targets kept to the photo on screen, an arrow or a move outside the words column keeping its place; a tag's 422 on its chip's Remove since CK-96
│       │   ├── gathering-in-group.test.tsx  # a group's gathering: the photos-only view, Who it's for and its grid, the prompt to share
│       │   ├── gathering-page.test.tsx      # a gathering's page in the mockup's layout: the head, the badge, Add photos in one press, Edit gathering, When's line with its weekday, the chips, the row, the order by seat, the arrival at #photos
│       │   ├── gatherings.test.tsx          # the list, the form, the detail, editing, the host's switch; the remove-date sentence no alert since CK-96
│       │   ├── group-detail.test.tsx        # a group's page: the wide card, the actions by seat, the strip in the one rule's order, no member read beside the photos' one read
│       │   ├── group-gathering-new.test.tsx # the group form and its exact create body
│       │   ├── group-invitation-accept.test.tsx # the emailed group invitation's landing
│       │   ├── group-join.test.tsx          # the link's landing: nothing sent before the press
│       │   ├── group-people.test.tsx        # the People page by role: members, requests, invites, rename, leave — the group page's pins moved — the crumb, the order; a step found by its sentence (CK-94)
│       │   ├── past-messages.test.tsx      # past messages, real route table: the card by seat, its step, refusals and focus; Approve's sentence; a chat under its reader
│       │   ├── group-photos.test.tsx        # a group's photos in sections through the real route table: the head, the order, the join, the two heads, the count line, the preview, lazy mints, See all, the viewer's set and its refusals, viewing only, the history, the states, two groups, the reads
│       │   ├── groups.test.tsx              # the Groups tab before Gatherings, the featured card and More groups, starting a group
│       │   ├── invitation-other-address.test.tsx # the step on both landings, real route table: its words, Accept as, a failed Accept, Sign out, focus
│       │   ├── invitations.test.tsx         # a gathering invitation's landing and the host's invite form
│       │   ├── lists.test.tsx               # Your gatherings' sections, Show all, the switch beneath the head with Cards pressed, the menu agreeing with the page, the page column's routes, the lists' styles
│       │   ├── media-bin.test.tsx           # your own photographs: Send to bin, Put back, Delete permanently; a step found by its sentence (CK-95)
│       │   ├── media-failure.test.tsx       # a failed row's line and controls by reason
│       │   ├── media-gathering-bin.test.tsx # Remove from gathering and the Removed view, host and co-host; a step found by its sentence (CK-95)
│       │   ├── media-photos-only.test.tsx   # the Photos section with no upload and the dates withheld
│       │   ├── media-review.test.tsx        # the queue, publish, decline, the batch, the strand rule; a step found by its sentence (CK-95)
│       │   ├── media-words.test.tsx         # the caption and tags editor, and search
│       │   ├── media.test.tsx               # the upload surface: the states, HEIC, a refused video, no presigned URL outside its fetch
│       │   ├── menu-freshness.test.tsx      # the menu re-read after an act with no page change: a rename, an approval and a removal, a gathering's save and its dates, in both layouts; the menu's two reads once; a refusal re-reading nothing; a step found by its sentence (CK-94)
│       │   ├── outside-invitations.test.tsx # inviting people outside the group through the real route table: the card by seat and view, the switch unmoved until the server answers, both steps, the form and Waiting on, one roster read, the line, the alert and Got it, an outsider's page and row; since CK-98 Turn it off's test focuses the switch before pressing it, Show co-hosts having put focus outside the card
│       │   ├── page-not-available.test.tsx  # the catch-all keeps the address
│       │   ├── page-place.test.tsx          # a page keeps its place through the real route table on a stub scroller: Back and Forward, a new page, the crumb, a hash, the viewer, the person acting, moving on after a return, the layouts and the breakpoint, a path's search, scrollRestoration, a sign-out, the lists that opened, focus, no markup moved
│       │   ├── photo-viewer.test.tsx        # the section open on load and its count, the grid and See all, the viewer (modal, inert, focus, the bar, the layers, the keys, full screen and zoom, the history entry, the frame's scroll), the acts by seat, a row's photo alone, and its thumbnail when it can't be shown; the viewer's steps found by their sentence and taking focus on the step (CK-95)
│       │   ├── plan.test.tsx                # the plan screen in every state
│       │   ├── plans-offered.test.tsx       # the four plan surfaces by plans_offered, /plan the catch-all's with no read; the sign-in body's parked link
│       │   ├── profile-answer.test.tsx      # a profile's answer keeps plans_offered: the capture and the save, real route table and provider
│       │   ├── rail-and-panel.test.tsx      # Rail and panel through the real route table: the setting, One list unchanged, the panel from the address, Home's and a group's panels, the reads, the drawer's exception under StrictMode too, focus, the arrival at #photos, the strip, the gutter's rule; the foot's scroll padding in a block of its own, and no scroll-padding-top (CK-96)
│       │   ├── rsvps.test.tsx               # the RSVP block, companions, arrival time
│       │   ├── settings.test.tsx            # Settings' Your plan section
│       │   ├── settings-errors.test.tsx     # Settings' two forms on the one mapper; the two Back to your gatherings links; EmailChangeResult's cancelled read
│       │   ├── sign-in-card.test.tsx        # the sent card's lines as literals, the same for any address
│       │   ├── sign-in-code.test.tsx        # the emailed code, real route table: the field, each answer, the reload, Send a new code, focus, the landings; no code kept
│       │   ├── sign-in-return.test.tsx      # the sign-in return through the real route table
│       │   ├── tos.test.tsx                 # the Terms of Service block by block against the draft, its links, the date, TOS_VERSION; the checkbox's label
│       │   ├── privacy.test.tsx             # the Privacy Policy block by block against the draft, its tables and links, the date; both pages signed in or out
│       │   ├── terms-screen.test.tsx        # the terms screen, real route table and provider: by terms_current, accepting, downloads, deletion, the landings
│       │   ├── touch-labels.test.tsx        # the checkbox and the file chooser each alone in a wordless label that reaches them; the checkbox's queue-only
│       │   ├── waiting-invitations.test.tsx # an invitation waiting on Groups, real route table: its words, the press, one gone meanwhile, a failure, no card
│       │   └── you.test.tsx                 # You's words, Menu layout first and the stored choice, Appearance and the stored theme, the rows, Sign out; no Favorites
│       └── test-support/  # files only the test suite loads
│           ├── focus.ts       # gate, settle, dropFocusToBody and pressHeld: a request held on a released promise, and focus dropped to the body by hand as Chrome drops it from a disabled control (jsdom does not)
│           ├── chat.ts       # withEmptyChat (the chat's and the dot's reads answered empty first) and builders of entries, pages, checks
│           ├── chatWorld.ts  # the fake server behind the chat tests (a view, photos, one message), the app around it, stage, the clock stopped
│           ├── photos.ts      # the fake server behind the photos' focus tests (CK-95): a gathering's photos, their acts, the viewer's layers, the uploads, the covers and a group's page, each answer changing the world as the backend would; photosWorld.answer refuses an act, photosWorld.hold holds it; a second gathering (CK-97), with its own detail and photos and a log of every list read (CK-98)
│           ├── world96.ts     # the fake server behind CK-96's focus tests: sign-in, the plan, the join landing, the menu, the calendar, the lists, a gathering's and a group's pages, the People page, Settings' passkeys; world96.answer refuses a read or an act, world96.hold holds it, world96.inflight counts what is still in flight; the two invitation pages' preview and accept (CK-97)
│           ├── push.ts        # a browser that takes alerts: its registration, the address it gives, its one question answered as a test says
│           ├── pwaRegister.ts # the inert virtual:pwa-register/react the tests resolve to; never imported by app code
│           └── testingLibrary.ts # the one setup file: a 5 s limit on a findBy or a waitFor
├── backend/           # Python 3.13 + FastAPI; Render builds both services from it, the API and the worker
│   ├── .env.example         # every environment variable, placeholders in the shapes the boot checks require
│   ├── README.md            # install and run
│   ├── alembic.ini          # Alembic's configuration
│   ├── pytest.ini           # asyncio auto mode on one session-wide event loop
│   ├── requirements.in      # THE file a person edits: the direct runtime requirements, every line `==`
│   ├── requirements.txt     # GENERATED: the universal, hash-checked lock both services install; never edited — compile it from requirements.in
│   ├── requirements-dev.in  # the dev tools a person edits (pytest, pytest-asyncio, httpx, uv), constrained to the runtime lock
│   ├── requirements-dev.txt # GENERATED: the dev lock; never edited — compile it from requirements-dev.in
│   ├── app/                 # the FastAPI application and the ingest worker
│   │   ├── __init__.py      # __version__, carried in the outbound email User-Agent
│   │   ├── main.py          # the FastAPI app: CORS (a two-hour preflight), GET /health, 18 routers, the refusal handler and backstop, logging
│   │   ├── logging_setup.py # the API's logging: the covey-keep namespace at INFO to stdout; never the root, propagate kept True (the Gotcha)
│   │   ├── refusals.py      # the 422 for what FastAPI refuses, on every route: never the refused value, written in ASCII, logged nowhere
│   │   ├── database_errors.py # the backstop for a database error that escapes a route: a fixed 500 inside CORS and one line, never its text or the path
│   │   ├── text.py          # Text, SavableJson, Instant: a NUL or half a surrogate pair, or an instant with no UTC instant, refused at its field; no logger
│   │   ├── worker.py        # the worker (python -m app.worker [--once]): claims, processes, destroys; the backup pass; sweeps when on; alerts beside it
│   │   ├── brand.py         # PRODUCT_NAME and FROM_DISPLAY_NAME — the only backend home for user-visible brand strings
│   │   ├── config.py        # Settings (the API's) and WorkerSettings (seven, SWEEP_ENABLED, the alerts' three); endpoint, key ids and the three modes checked at boot
│   │   ├── db.py            # the async engine (hide_parameters=True, as the worker's) and session factory (expire_on_commit=False)
│   │   ├── security.py      # token hashing, the sign-in code's keyed hash, the stdlib HS256 session JWT, the group link's derived token (never stored)
│   │   ├── api/             # the routers, registered in main.py
│   │   │   ├── __init__.py          # empty package marker
│   │   │   ├── deps.py              # get_auth_context (slides, refuses terms not current) and the seven routes' get_auth_context_before_terms
│   │   │   ├── auth.py              # /auth: request-link, verify and verify-code (one redeem, five tries), email-change, deletion link, me, logout
│   │   │   ├── profile.py           # /me: profile, email change, accepting the terms, asking for the deletion link (the account's own address)
│   │   │   ├── passkeys.py          # /me/passkeys enrolment and usernameless /auth/passkey sign-in
│   │   │   ├── gatherings.py        # gatherings and dates (a memorial refused), the read tiers, roles, places, the outside setting
│   │   │   ├── invitations.py       # gathering invitations: create, list, revoke, preview, accept (asking when sent elsewhere); members_only
│   │   │   ├── rsvps.py             # an occurrence's RSVP: the upsert with named companions and the filtered list, the invited tier alone; no delete, by design
│   │   │   ├── media.py             # uploads, reads, downloads, words, review, bins, dismiss; a group's photos; _visible_media the one audience; never imports ingest
│   │   │   ├── co_hosts.py          # co-hosts: the host makes and removes them, a co-host steps down, the organisers read the list; a group's gathering's co-host a member (not_a_member)
│   │   │   ├── covers.py            # covers: set, clear and upload (the organisers), confirm and read an upload (the uploader alone), the cover URL (the subject's read audience); the photograph FOR SHARE, then the subject's lock; no logger
│   │   │   ├── groups.py            # groups: create, read, rename, members, co-admins, leave, remove, hand over, past messages; all on the person spine
│   │   │   ├── group_links.py       # the group's link (derived, never stored), joining through it, approving and declining requests
│   │   │   ├── group_invitations.py # emailed group invitations; acceptance admits directly, asking first when sent to another address
│   │   │   ├── my_invitations.py    # /me/invitations: a link opened, what waits for the caller, accepting, asking, Not now, its picture; 404 for anyone else's; no logger
│   │   │   ├── calendar.py          # the calendar: every date in a range of every gathering the caller hosts, co-hosts or is invited to, and one group's; the invited tier exactly; one statement; published_count through _visible_media, never photo_count; no logger
│   │   │   ├── chat.py              # the chat by each door's audience, a group's its timeline: read, poll, send, remove, hold, reactions, read place, new, typing
│   │   │   ├── chat_photos.py       # the photos beside a chat's messages: by range, one entry a run, and which are new; _visible_media ANDed; no URL, no logger
│   │   │   ├── alerts.py            # /me/alerts: this device, the kinds, quiet hours; a chat's mute; the caller's own alone, never an address in an answer; no logger
│   │   │   └── billing.py           # GET /billing, checkout, portal, the Stripe webhook; never imports stripe itself
│   │   ├── services/        # logic the routers and the worker share
│   │   │   ├── __init__.py    # empty package marker
│   │   │   ├── account_deletion.py # the deletion contract: close_billing (Stripe first), delete_account (every leg, never commits)
│   │   │   ├── alert_devices.py # the devices alerts go to and what ends one: one address one person, ten a person; no logger
│   │   │   ├── alert_events.py # one row for something that may be told of, naming what and never who, in the act's transaction; it never fails the act
│   │   │   ├── alerts.py      # worker-only: who hears of each event, asked at sending by the API's own rules; the waits, the words, the sending, the clearing
│   │   │   ├── audience.py    # who sees what, as SQL, asked by the routers and the worker: visible_media, moderates, who runs and who is in a group
│   │   │   ├── billing.py     # THE one module that imports stripe: sessions, fetch-and-upsert, close_customer; stripe logger at WARNING
│   │   │   ├── chat_news.py   # what is new to one reader, a message or a photo: the dots, the counts, where a chat opens, and what alerts
│   │   │   ├── chat_reading.py # how far a person has read: mark_read, and end_chat_access, the one function every path that ends their reading calls
│   │   │   ├── chat_timeline.py # what a group's chat shows of its gatherings, as SQL: who can read, hidden then and now, read in either; every subquery correlated by name
│   │   │   ├── chat_typing.py # who is typing: a store in memory, read for six seconds; one process, no row, no line
│   │   │   ├── code_limit.py  # each address's wrong sign-in codes in the last day: in memory alone, a hash of the address, ten; no logger
│   │   │   ├── cover_ingest.py # worker-only: the uploaded-cover ladder — claim, render, ready makes it the cover under the subject's lock, destruction; never imported by the API
│   │   │   ├── covers.py      # clear_covers_of (a photograph cover); lock_subject, supersede_uploads, retire_cover_image (the latest act wins); the models and sqlalchemy only
│   │   │   ├── destruction.py # mark_for_destruction (clears covers and words) and both sweeps; never imports ingest, processing, storage, botocore
│   │   │   ├── download_limit.py # each person's download links in the last hour: in memory alone, 1,000; check and record one step; no logger
│   │   │   ├── email.py       # the two-mode email adapter, a coroutine; the provider's call in a worker thread; is_reserved_address: a reserved address prints
│   │   │   ├── group_chat.py  # a group's chat container (made under the group's row lock), the lines a chat writes itself; models, sqlalchemy
│   │   │   ├── group_links.py # whether a group's link is live: one test for the link routes and sign-up; never logs, never stores a token
│   │   │   ├── groups.py      # the person-spine group writes: the deletion leg's succession, a group gathering's invitation and place rows; joining clears from_outside
│   │   │   ├── ingest.py      # worker-only: the claim service, the publish transaction (the backup first), the destruction ladder, the backup pass
│   │   │   ├── keeping.py     # resolve_keeper, keep/unkeep, the quota in photographs, the paid entitlement; never imports stripe
│   │   │   ├── processing.py  # pure: decode, orient, strip all metadata, render three layers (archival 3200 JPEG, web 2560 and thumb 400 WebP); render_cover_layers: the same path, web and thumbnail
│   │   │   ├── publication.py # pure: the publication gate's ladder, each answer with its rung
│   │   │   ├── retention.py   # purge_stale, the ephemeral-data reaper (never keyed on consumed_at; PURGE_GRACE > RATE_WINDOW); REMOVED_BIN, 30 days
│   │   │   └── storage.py     # the one home for R2: three clients, presigning, key layouts (backup_key, covers/), the backup's calls; never logs a URL
│   │   └── models/          # SQLAlchemy models, one module per cluster
│   │       ├── __init__.py     # imports every model, so Base.metadata is whole for alembic
│   │       ├── base.py         # Base, the naming convention, the uuid and created_at helpers, db_enum
│   │       ├── enums.py        # every enum and its PostgreSQL type; post_kind, post_reaction_kind, and gathering_type's group_media, a group's chat container
│   │       ├── account.py      # Account: the supertype every person and organization points at
│   │       ├── auth.py         # magic-link tokens (a link's and a code's hashes), sessions, email changes, deletion links, account invitations, WebAuthn, ToS
│   │       ├── household.py    # Household and Person
│   │       ├── organization.py # Organization
│   │       ├── group.py        # Group, SubGroup, GroupCoAdmin, GroupInvitationPending, GroupLink (no token column, ever), GroupLinkOpening, GroupJoinRequest
│   │       ├── membership.py   # Membership: a person in a group
│   │       ├── capability.py   # RoleLadder, Role and CapabilityProfile (a group type's template)
│   │       ├── gathering.py    # Gathering (the outside-invitation columns and shown_again_at deferred), Occurrence, invitations, co-hosts, member places, the alert's dismissals
│   │       ├── rsvp.py         # RSVP and RSVPCompanion (names, not people)
│   │       ├── media.py        # Media (a photograph and its job), MediaDerivative (one row per layer, no state of its own), MediaTag
│   │       ├── cover_image.py  # CoverImage: one uploaded cover and its job — a sibling of Media, never a kind of it; no key column
│   │       ├── alert.py        # Alerts: devices, choices, muted chats, waiting events, what was settled, the waits; no words, no names
│       ├── billing.py      # BillingCustomer and Subscription; no allowance column and no is-paid boolean, ever
│   │       ├── consent.py      # ConsentRecord
│   │       ├── attendance.py   # AttendanceRecord: who was actually there
│   │       ├── items.py        # ItemSlot and ItemClaim: what to bring to a date
│   │       ├── post.py         # Post (a message or the chat's own line; removal, reaction, hidden stamps), PostReaction, ChatReadPosition (a message's or a photo's place), ChatTimeline
│   │       └── next_step.py    # the next-step suggestion tables
│   ├── alembic/             # migrations; head 0048, applied by the API's pre-deploy step alone
│   │   ├── README         # Alembic's stock note
│   │   ├── env.py         # the async env, its engine hiding parameters; fileConfig keeps app loggers enabled; no include_object hook
│   │   ├── script.py.mako # a new migration's template
│   │   └── versions/      # one file per migration, each with its phase
│   │       ├── 0001_phase_1_spine_with_build_once_columns.py # the Phase 1 spine: people, households, groups, memberships, the content tables (CK-3)
│   │       ├── 0002_auth_tables_and_household_role_ladder.py # magic-link tokens, sessions, ToS acceptances, the household ladder (CK-5)
│   │       ├── 0003_magic_link_tokens_carry_tos_version.py # the accepted ToS version on a magic-link token (CK-6)
│   │       ├── 0004_profile_columns_on_people.py # people.timezone (an IANA name) and people.updated_at (CK-7)
│   │       ├── 0005_anonymization_stamp_on_people.py # people.anonymized_at: deletion is anonymization (CK-8)
│   │       ├── 0006_email_change_requests.py # email_change_requests (CK-9)
│   │       ├── 0007_webauthn_credentials_and_challenges.py # WebAuthn credentials and challenges (CK-10)
│   │       ├── 0008_accounts_gatherings_occurrences_invitations.py # accounts, gatherings, occurrences, invitations; events dropped (CK-12)
│   │       ├── 0009_kept_relation_grace_memorial_admin.py # the keeper lifecycle: grace stamp, memorial CHECK, host claim state (CK-13)
│   │       ├── 0010_updated_at_on_gatherings.py # gatherings.updated_at (CK-16)
│   │       ├── 0011_gathering_invitations_pending.py # pending invitations: channel and destination, hashed tokens (CK-25)
│   │       ├── 0012_rsvp_visibility_and_stay_included.py # rsvps.stay_included and gatherings.rsvp_list_visibility (CK-27)
│   │       ├── 0013_host_account_id.py       # gatherings.admin_account_id renamed host_account_id (CK-28)
│   │       ├── 0014_rsvp_companions_replace_head_counts.py # rsvp_companions replace the head counts; rsvps.updated_at (CK-29)
│   │       ├── 0015_rsvps_cascade_with_their_occurrence.py # an RSVP cascades with its occurrence (CK-30)
│   │       ├── 0016_media_derivatives_job_columns_and_occurrence_label.py # the media ladder, job columns, media_derivatives (CK-32)
│   │       ├── 0017_uploaded_at_stamped_at_confirm.py # media.uploaded_at, stamped at confirm (CK-34)
│   │       ├── 0018_filename_caption_and_media_tags.py # media.filename, media.caption, media_tags (CK-39)
│   │       ├── 0019_requires_approval_inherits_and_ready_rows_go_live.py # requires_approval nullable: NULL inherits (CK-41)
│   │       ├── 0020_publication_stamp.py     # media.published_at and published_by_person_id (CK-43)
│   │       ├── 0021_updated_at_on_groups.py  # groups.updated_at (CK-45)
│   │       ├── 0022_keeper_shape_columns_check_and_backfill.py # owning_group_id, the keeper columns, the CHECK (CK-49a)
│   │       ├── 0023_guarded_rerun_then_drop_kept_gatherings.py # the guarded backfill re-run; kept_gatherings dropped (CK-49c)
│   │       ├── 0024_photo_count_and_keeper_column_indexes.py # gatherings.photo_count and the keeper-column indexes (CK-51a)
│   │       ├── 0025_destruction_rungs.py     # media_status gains destroying and destroyed (CK-54)
│   │       ├── 0026_removed_by_person_id.py  # media.removed_by_person_id: who removed it (CK-63)
│   │       ├── 0027_gathering_co_hosts.py    # gathering_co_hosts (CK-68)
│   │       ├── 0028_failure_reason.py        # media.failure_reason, backfilled once (CK-71)
│   │       ├── 0029_billing_customers_and_subscriptions.py # billing_customers and subscriptions (CK-73)
│   │       ├── 0030_subscriptions_cancel_at.py # subscriptions.cancel_at (CK-73.1)
│   │       ├── 0031_subscriptions_scheduled_plan.py # subscriptions.scheduled_plan and scheduled_plan_at (CK-73.2)
│   │       ├── 0032_group_membership_co_admins_link_and_keeper_backfill.py # co-admins, group invitations, links, join requests (CK-75)
│   │       ├── 0033_index_gatherings_owning_group_id.py # ix_gatherings_owning_group_id (CK-76)
│   │       ├── 0034_member_places_invitees_chosen_and_the_backup_column_dropped.py # gathering_member_places, invitees_chosen (CK-77)
│   │       ├── 0035_covers_from_photographs.py # the cover pointer on gatherings and groups, its CHECKs and partial indexes (CK-83a)
│   │       ├── 0036_uploaded_covers.py # cover_images, cover_image_id on gatherings and groups, the cover CHECK widened (CK-83b)
│   │       ├── 0037_outside_invitations.py # the outside-invitation setting, its two CHECKs, from_outside, the alert's dismissals (CK-92)
│   │       ├── 0038_the_chat_posts_kind_and_the_group_media_label.py # posts.kind, words on a message alone, its CHECKs, a reading index; group_media (CK-102)
│   │       ├── 0039_reactions_and_reading_positions.py # post_reactions and its enum, posts.reactions_updated_at, chat_read_positions (CK-104)
│   │       ├── 0040_a_destroyed_photos_words_deleted.py # a photograph being or been destroyed: its file name, caption and tags cleared (CK-108)
│   │       ├── 0041_account_deletion_requests.py # account_deletion_requests: a person's id, a token's hash and three times (CK-109)
│   │       ├── 0042_account_invitations_and_the_group_link_on_a_sign_in.py # account_invitations; magic_link_tokens.group_link_id (CK-111)
│   │       ├── 0043_media_backed_up_at.py # media.backed_up_at: when a photo's backup was written, nothing backfilled (CK-114)
│   │       ├── 0044_a_sign_in_code_on_the_sign_in_record.py # magic_link_tokens.code_hash and code_attempts, nothing backfilled (CK-115)
│   │       ├── 0045_a_groups_past_messages_opened_to_its_members.py # groups.chat_history_opened_at and _by_person_id, two post_kind labels (CK-116)
│   │       ├── 0046_a_message_keeps_whether_its_gathering_was_hidden.py # posts.hidden_when_sent, gatherings.shown_again_at, chat_timeline (CK-117)
│   │       ├── 0047_alerts.py # alert_devices, alert_settings, chat_mutes, alert_events, alert_settled, alert_holds (CK-119)
│   │       └── 0048_a_groups_description_and_the_links_a_person_opened.py # groups.description, group_link_openings (CK-119.2)
│   ├── scripts/             # operator scripts, run from backend/
│   │   ├── verify_schema.py         # the read-only verifier: head 0048, 599 assertions; run after every migration on Render
│   │   ├── invite_first_account.py  # the first account's invitation: one row on a y, refused once a real account exists; run once at the cutover
│   │   ├── make_alert_keys.py       # one deploy's pair for alerts: prints the public half, the private half to the clipboard alone; no settings, no network
│   │   ├── restore_from_backup.py   # the photo backup's check and restore, in a worker's Shell: --check changes nothing; --apply asks once
│   │   ├── verify_email_delivery.py # sends one message, no link, to an inbox the operator types; run from the Render Web Shell after a key or DNS change
│   │   └── verify_r2_credentials.py # proves the R2 credential split against live R2 (one generated object); run from the Render Web Shell
│   └── tests/               # the pytest + httpx ASGI suite; needs the dev DB container up
│       ├── conftest.py                   # sets the environment before app.config loads; drops, recreates and migrates covey_keep_test each run
│       ├── fixtures/                     # test fixtures
│       │   └── media/ # the GPS-bearing photographs the processing and worker tests feed in
│       │       ├── gps-oriented.jpg # a JPEG with a real GPS IFD (a public landmark) and orientation 6
│       │       ├── gps.png          # the same GPS IFD in a PNG
│       │       ├── gps.heic         # the same GPS IFD in a HEIC
│       │       ├── gps-mpo.jpg      # the JPEG's primary frame with a green second image: an MPO
│       │       └── make_fixtures.py # regenerates the four fixtures
│       ├── test_account_deletion.py      # deleting an account through its link: anonymization, retained contributions, every leg; the helper
│       ├── test_account_deletion_link.py # the ask, its email and fragment, the preview, the confirm, the email change's void, 0041, the verifier
│       ├── test_alert_devices.py        # the routes by seat, the hosts, one address one person, what ends a device, off and on at boot, 0047, the verifier
│       ├── test_alerts.py               # who hears of each kind and who never does, once, the waits, hidden, the words, retries, the claim
│       ├── test_auth.py                  # magic-link sign-in, ToS versions, rate limits
│       ├── test_backup.py                # the photo backup: the bucket, the key, before ready, the pass, deleted with its photo, both races
│       ├── test_billing.py               # paid plans, offline: allowance, config shapes, checkout, portal, webhook, deletion's Stripe leg
│       ├── test_billing_mode.py          # BILLING_MODE: the boot check, the four values by mode, the router's 404, plans_offered, deletion under off
│       ├── test_brand.py                 # brand strings built from app/brand.py
│       ├── test_calendar.py              # the calendar: the invited tier by seat, the group route's 404 first, the half-open range and its refusals, the caller's own answer, position and date_count, the photo count against the charge, the body against the detail and the list, one statement
│       ├── test_caller_response.py       # the caller's own answer on each date of a gathering body, in one statement
│       ├── test_chat.py                  # the chat: who reads each kind and from when, sending, the poll's lookback, removing and the hold, the limit
│       ├── test_chat_0039.py             # 0039's round trip and INFO line; the verifier's nine shape and eight data lines, each red on its plant
│       ├── test_chat_container.py        # the group's chat container: made with the group or on first use, one under a race, refused elsewhere
│       ├── test_chat_history.py          # past messages: the admin's PUT, each window open and closed, what is new, the lines, the races, 0045, the verifier
│       ├── test_chat_new_photos.py       # new photos: by seat, read in either chat, one place for both kinds, the runs, hidden, a mark through one, the opening
│       ├── test_chat_reactions.py        # reactions: the seven kinds, who may, idempotent, item and poll, a memorial's; removal and deletion
│       ├── test_chat_reading.py          # how far a person has read: the mark, open and after, what counts, chats/new by seat, every path that ends a reading
│       ├── test_chat_schema.py           # migration 0038's round trip and its INFO line; the verifier's chat lines, each red on its plant
│       ├── test_chat_sweep.py            # the message sweep: at its window and not a second short, one statement, the switch, its line
│       ├── test_chat_timeline.py         # the timeline: by seat and window, a hidden gathering in no answer, the stamp's races, read in either chat, photos, 0046
│       ├── test_chat_typing.py           # typing by the poll's header: who sees whom, six seconds, no row or record; X-Chat-Since; preflight age
│       ├── test_co_hosts.py              # every delegable and reserved check by seat; the co-host endpoints
│       ├── test_concurrent_consumes.py   # the consumes and revokes, two at once (staged), a deletion link's too: spent once, never both spent and withdrawn
│       ├── test_cover_images.py          # uploaded covers: routes by seat, the latest act wins, the worker's ladder, the races both orders, the verifier's lines
│       ├── test_covers.py                # covers: setting and reading by seat, every refusal in order, clearing, the bodies, the race both orders
│       ├── test_database_backstop.py     # an escaped database error: a fixed 500 inside CORS, one line, never its text, DETAIL or path
│       ├── test_destroyed_words.py       # 0040's round trip and INFO line; the verifier's words line, red on each plant
│       ├── test_destruction.py           # remove, destroy, the marking statement and the words it clears, the destruction ladder, the sweep
│       ├── test_double_requests.py       # two identical requests at once get one answer (staged races)
│       ├── test_downloads.py             # downloads: who by seat, the rung and the gathering, the cap and the repeat, the hour's limit, nothing logged
│       ├── test_email_change.py          # email change with proof of control
│       ├── test_email_mode.py            # reserved test addresses in the log, both directions; the boot check; the blueprint's two slots
│       ├── test_email_off_the_loop.py    # the email sends off the event loop: the provider's call in a thread, every caller awaiting it
│       ├── test_failure_reason.py        # failure_reason at every dead-letter, the uploader-only failed row, dismiss
│       ├── test_first_account.py         # the account invitation: admits, spent, reaped, deleted; the script's write and refusals; 0042, the verifier
│       ├── test_gathering_bin.py         # the gathering's bin: the removed view, the host's restore and destroy
│       ├── test_gatherings.py            # gathering and occurrence CRUD, the creation transaction, a memorial refused, the review switch
│       ├── test_group_gatherings.py      # a group's gathering: create, its invitations, newcomers, members_only, the template rung
│       ├── test_group_invitations.py     # emailed group invitations
│       ├── test_group_links.py           # the group's derived link token and joining through it
│       ├── test_group_media.py           # a group's photos in sections: by seat, published alone, the count and the eight, the order, the items, one statement
│       ├── test_group_membership.py      # members, co-admins, leave, remove, hand over, succession
│       ├── test_groups.py                # create, read and rename a group
│       ├── test_hidden_parameters.py     # a dropped connection's error prints no words and no address; every engine in app/, alembic/ and scripts/ hides them
│       ├── test_invitation_other_address.py # an invitation sent elsewhere: the asking, the confirmation, already in, dead statuses first, no lock
│       ├── test_invitations.py           # gathering invitations and acceptance through the session
│       ├── test_invited_count.py         # invited_count: who it counts, null in the photos-only view, on two answers and no other, one statement
│       ├── test_keeper_shape.py          # the keeper columns, the CHECK, resolve_keeper
│       ├── test_keeping.py               # keep, unkeep, derived grace, the memorial exemption, usage
│       ├── test_media_intents.py         # upload intents, confirm, the quota and ceiling refusals, the intent reap
│       ├── test_media_reads.py           # who may see a photograph, and the presigned read
│       ├── test_media_schema.py          # the media schema's shape
│       ├── test_media_words.py           # filename, caption, tags, and search inside the audience
│       ├── test_look_first.py           # look first, then join: a description, opening each kind, the shared link, Not now, the picture, 0048, the verifier
│       ├── test_member_places.py         # invited, shared with, left out; keeping lets no one in
│       ├── test_my_invitations.py        # invitations waiting by address: found and accepted, nobody else's, dead ones, twice at once, the setting off; three kinds
│       ├── test_netlify_redirects.py     # netlify.toml: the old netlify.app address 301 to the app, before the fallback; the fallback unchanged; one host rule
│       ├── test_outside_invitations.py   # inviting people outside the group: the setting by seat, invitations and acceptance, the outsider never a member, the turn-off, joining's clear, the detail's three fields, the alert, the roster, the races staged, the verifier and the round trip; a former member's place kept, the places route's lock pinned at its wait, the preview's count, the deleted host's answer
│       ├── test_passkeys.py              # passkeys, against a software authenticator
│       ├── test_photo_count.py           # photo_count moving with total_bytes in one statement; the round-trip fixture
│       ├── test_processing.py            # decode, orient, strip, render, against the real fixtures
│       ├── test_production_blueprint.py  # production's blueprint: names, main, values, boot; internal connections; the backup the workers' alone
│       ├── test_profile.py               # GET and PATCH /me/profile
│       ├── test_publication.py           # the publication ladder, pure
│       ├── test_push.py                 # one alert to one device: each standard's own example, the hosts, no redirect, an answer's outcome, nothing secret in an error
│       ├── test_r2_endpoint.py           # the R2 endpoint at boot: a measured corpus, never looser than botocore, the message, the Shell check, the scripts
│       ├── test_race_backstops.py        # race backstops that survive their own rollback (staged races; the competitor bounded, and the places route's two held behind its lock)
│       ├── test_refusals.py              # a refusal never carries the value it refused, and one that can't be written back is a 422 that prints nothing
│       ├── test_removal_attribution.py   # who removed it, the uploader's own bin, restore
│       ├── test_requirements_lock.py     # the locks stay universal, hashed and in step with the .in files
│       ├── test_restore_from_backup.py   # the restore script: --check changes nothing, --apply puts layers back, keeps the record true, asks
│       ├── test_retention.py             # the reaper: grace beyond the rate window, the ephemeral-tables guard
│       ├── test_review.py                # the host's queue, publish, decline and the batch
│       ├── test_rsvps.py                 # the RSVP upsert, companions, visibility, removing an answered date
│       ├── test_schema_keeper.py         # the accounts and gatherings spine's shape
│       ├── test_sessions.py              # sliding sessions and the 365-day cap
│       ├── test_sign_in_codes.py         # the emailed code: the email, five tries, the day's ten, one session under every race, who learns nothing, 0044
│       ├── test_sign_up_by_group_link.py # a live group link admits a new address, its id kept and never the token; verify asks again; joins nothing
│       ├── test_sign_up_by_invitation.py # a link only for an account, a live invitation or a reserved address; the note; verify asks again
│       ├── test_storage.py               # the R2 client types and presigning, no network
│       ├── test_subprocess_limits.py     # every test file's subprocess limits: one named constant, 300 s; the worker's 120 s boot listed
│       ├── test_terms_acceptance.py      # the terms gate on every route, the seven, terms_current, the statements, accepting, verify's acceptance
│       ├── test_text_and_instants.py     # what the database can't hold refused at every text and instant field, the words kept whole; the pin over every route
│       ├── test_verify_email_delivery.py # the email smoke script, offline: one message, nothing secret printed, no database
│       ├── test_verify_r2_credentials.py # the R2 verifier's negative tests, stub-driven
│       └── test_worker.py                # the worker: claim, retry, dead-letter, publish, backoff, the sweep
├── .gitignore         # Node, Python, .env (not .env.example), editor and log files
├── docker-compose.yml # the dev database: covey-keep-db, postgres:16, host port 5434
├── netlify.toml       # the frontend build (base frontend/), the old netlify.app address 301 to app.coveykeep.com, then the SPA fallback
├── render.yaml        # the dev deploy's blueprint, read on develop: covey-keep-api, covey-keep-worker (no pre-deploy step, ever), covey-keep-db-dev
├── render.production.yaml # production's blueprint, read on main: covey-keep-api-prod, covey-keep-worker-prod (no pre-deploy step), covey-keep-db-prod
├── README.md          # what CoveyKeep is, in one paragraph
├── CLAUDE.md          # this file: commands, deploys, gotchas, this map
└── CLAUDE-history.md  # this file's older changelog, its Source line, its old map and restated Deploys bullets; not auto-loaded
```

Branching: `develop` → `main` (work lands on develop; **a merge to main is a production release** — the Netlify production context and both production Render services, production's migration included — made on Steven's word after the dev deploy's verification).

## Canonical docs pointer

- **Code root:** `D:\projects\covey-keep` (this repo — source, npm, build, test).
- **Docs root:** `D:\projects\Project-Hub\covey-keep` (project facts, WORKING-ON-NOW, reference docs, decisions).

The two roots are **siblings under `D:\projects`**, not nested — the docs are only reachable by absolute path, never by a relative path from this repo.

**How a phase runs:** `D:\projects\Project-Hub\covey-keep\source\covey-keep-project-instructions.md`, its *Roles and division of labor* and *Workflow rhythm* sections: since 2026-11-07 a phase starts from the Claude desktop app's Code tab once Steven approves its kickoff, and its session and the planning session pass the work back and forth.

Reference-doc reads are **kickoff-triggered**: the phase kickoff names which docs under the docs root to read; do not sweep `reference/` speculatively.

**Inline fallback (coord-011):** if this session's filesystem access does not extend outside this repo, the kickoff inlines the relevant doc content — work from the inlined material rather than attempting the absolute paths.
