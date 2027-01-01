// CK-112 — version 7 published: the Terms of Service at /tos. CK-119.2 — version
// 12, copied word for word from the draft (Hub
// `covey-keep/legal-drafts/terms-of-service-draft.md` 0.16.0, at Hub commit
// e8a6f2d; 0.15.0 at bae717d was version 11, CK-119's), from its first `##`
// heading after the header block's rule to its last line, and the sign-in
// checkbox's label (Steven, 2026-12-03). THE PINS MOVED at CK-119.2, each
// with its reason: a group's description, and a cover seen before someone is in
// (sections 5 and 6). Until CK-112
// /tos carried the private test notice, versions 1 to 6, and this file pinned
// it paragraph by paragraph; those texts live word for word in the private-alpha
// record §3.1.
//
// The values under test: every heading, paragraph, list item and table cell of
// the draft renders, in order, as these literals — a word changed anywhere
// fails; bold is <strong> and italics <em>, as the draft marks them; the two
// email addresses are mailto: links and nothing else in the text is a link; the
// last line is the effective date and the version, in the draft's form; nothing
// of the notice is left (no "private test", none of its headings, no `[[`); the
// product's name comes from brand.ts, never a literal in the source; and
// TOS_VERSION is 12.
//
// THE LESSON THIS FILE CARRIES (the /tos Gotcha): from CK-26 to CK-73.3 it
// pinned a sentence about something not built yet, and that pin kept a false
// statement alive for six weeks. The terms describe what the product does; a
// phase that changes what it stores or does owes the draft a change and the
// next version, which the terms screen then asks for.
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, expect, test, vi } from 'vitest'
import { AuthContext, type AuthState } from '../auth/context'
import { PRODUCT_NAME } from '../brand'
import { TOS_VERSION } from '../lib/api'
import { TERMS_EFFECTIVE } from '../lib/terms'
import { SignIn } from './SignIn'
import { Tos } from './Tos'
import tosSource from './Tos.tsx?raw'

const signedOut: AuthState = {
  status: 'signedOut',
  person: null,
  signIn: () => {},
  signOut: async () => {},
  updatePerson: () => {},
}

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

function renderTerms() {
  return render(
    <MemoryRouter>
      <Tos />
    </MemoryRouter>,
  )
}

// The text's own container: the draft's words and nothing else.
function text(): HTMLElement {
  const found = document.querySelector<HTMLElement>('main .terms-text')
  if (found === null) throw new Error('no .terms-text on the page')
  return found
}

// Every heading, paragraph, list item and table cell, in document order.
function blocks(root: HTMLElement): string[] {
  return [...root.querySelectorAll('h2, h3, p, li, th, td')].map((element) => element.textContent ?? '')
}

// The Terms of Service as it renders, block by block: the draft at e8a6f2d,
// `CoveyKeep` from brand.ts, and the effective date the one value the draft
// left for this phase. Generated from the draft by the phase's script and
// checked against the rendered page by its diff (the CK-112 report).
const TERMS = [
  `1. What ${PRODUCT_NAME} is`,
  `${PRODUCT_NAME} is a place for a family to plan its gatherings and keep them afterwards: the dates, who is coming, the photos, and what people said. It is at app.coveykeep.com.`,
  `${PRODUCT_NAME} is operated by Paper Goose Co, LLC, doing business as ${PRODUCT_NAME} ("we," "us"). These terms are an agreement between you and us. You agree to them by checking the box when you make your account, or by accepting them when we ask you to (section 4). Our Privacy Policy, at app.coveykeep.com/privacy, says what we store about you and why.`,
  `${PRODUCT_NAME} is not a backup service. We say this plainly, as a limit on what you should rely on us for. Keep your photos somewhere else too: on your phone, in your own cloud account, wherever you already keep them. Nothing you put here should be the only copy you have.`,
  `2. Who can use ${PRODUCT_NAME}`,
  `${PRODUCT_NAME} is for adults. You must be 18 or older to have an account. We don't check ages. By agreeing to these terms, you tell us you are 18 or older.`,
  `Right now ${PRODUCT_NAME} is open by invitation. You can make an account only if someone has invited you, in one of two ways:`,
  `an emailed invitation to a group or a gathering, sent to your address, that hasn't run out, been withdrawn, or been used; or`,
  `a link to a group that one of its members shared with you, while the link still works. You can make your account, but joining the group still waits for one of the people who run it to say yes.`,
  `If you ask to sign in with any other address, we email it a short note saying ${PRODUCT_NAME} is open by invitation, and no account is made.`,
  `Children don't have accounts. A child can still appear in ${PRODUCT_NAME}: in a photo someone adds, or by name when someone answers an invitation and says who they are bringing. Our Privacy Policy says what happens to that information.`,
  `3. Your account and how you sign in`,
  `Your email address is how you sign in. We email you a 6-digit code and a link, and you sign in with either one. They work for 15 minutes, and only one of them works, once.`,
  `You can change your email address only by proving you control the new one. We email a link to the new address, which works for one hour, and we tell your old address that a change was asked for. When the change goes through, every other sign-in you have ends.`,
  `You may also add a passkey. A passkey is a security option, not an easier one: it uses a key kept on your own device. We store its public half and an identifier for it. We never receive or store your fingerprint, your face, or any other biometric. Those never leave your device.`,
  `A sign-in lasts 90 days and is extended as you keep using it, up to one year from when that sign-in began. After that, you sign in again. Signing out ends it.`,
  `Keep your email secure. Someone who can read your email can sign in as you.`,
  `4. This agreement, and its versions`,
  `When you make your account, we record which version of these terms you agreed to, when, and the network address you agreed from. We keep that record, even after you delete your account (section 10), because it is the only evidence of what you agreed to.`,
  `If we change these terms, we will give you reasonable notice before the new version takes effect. Then, the next time you use ${PRODUCT_NAME}, we will ask you to read and accept the new version, and record your acceptance the same way. Until you accept it, you can download the photos you can see and delete your account, and nothing else.`,
  `We will not apply a new restriction backwards to what you have already added. If a limit did not exist when you put something here, we will not invent one later and apply it to that content.`,
  `5. Groups, gatherings, and the people who run them`,
  `Groups. Anyone with an account can start a group, such as a family. The person who starts it is its admin. The admin can make other members co-admins.`,
  `The admin and co-admins run the group. They can rename it, write its description, invite people by email, make, replace and turn off its link, say yes or no to people asking to join, and remove members.`,
  `Only the admin can make or remove co-admins, open or close the chat's past messages, and hand the group to someone else.`,
  `Every member can see the group, its member list (by the names people chose), and its link, and can share the link.`,
  `You can leave a group at any time. An admin hands the group to someone else first, unless they are its only member.`,
  `A group can't be deleted.`,
  `Gatherings. Anyone with an account can start a gathering. The person who starts it is its host. The host can make co-hosts from the people invited to it. On a group's gathering, a co-host must be a member of the group.`,
  `The host and co-hosts run the gathering. They can change it and its dates, invite people, see every answer, take photos down, put photos back from the gathering's bin, and remove messages in its chat.`,
  `Some things are the host's alone: turning photo review on or off and deciding on the photos that wait for it, deleting someone else's photo permanently, and choosing co-hosts.`,
  `A gathering can't be deleted. Its host and co-hosts can remove a date from it.`,
  `A group's gatherings. Any member of a group can start a gathering in it. Everyone else in the group is then invited, unless the person starting it chooses otherwise. Each member can be:`,
  `invited: they see the gathering, answer, add photos, and read its chat;`,
  `shown the photos only: they see its photos and nothing else; or`,
  `kept a surprise: they can't see it at all.`,
  `The people who run the gathering can change a member's place later. A member who has already answered, or is a co-host, stays invited. Someone who joins the group later gets a place on its gatherings still to come: invited, where the whole group is invited, or shown the photos, where people were chosen. They get no place on its past gatherings.`,
  `People from outside a group. A group's gathering is for the group's members until its host, a co-host, or an admin or co-admin of the group who can see the gathering turns on invitations from outside the group. While that is on, the host and co-hosts can invite other people by email. Someone invited this way is invited to that gathering only, and does not become a member of the group. Members are shown who turned it on. Turning it off takes everyone from outside the group out of the gathering, and stops invitations that haven't been used yet.`,
  `Keeping. Every group and every gathering has one keeper: the account whose space its photos count against (section 8).`,
  `The person who starts a group keeps it, and every gathering in it.`,
  `The person who starts a gathering outside any group keeps that gathering.`,
  `Keeping doesn't move when a group is handed over, or when its keeper leaves it. Keeping can't be handed to someone else.`,
  `Keeping doesn't let anyone see anything. A keeper sees a gathering only if they are invited to it or shown its photos, like anyone else. So a group's keeper may hold photos from a gathering they can't see — a surprise for them, for instance.`,
  `6. What you add, and who sees it`,
  `What you add is yours. Photos, messages, answers, and anything else you add stay yours, and show your name.`,
  `To run ${PRODUCT_NAME}, you give us permission to store what you add, to make the copies of your photos we need (section 8), to show what you add to the people these terms say can see it, and to let those people download your photos (section 9). This permission is only for running ${PRODUCT_NAME} for you. It ends when what you added is deleted. A photo someone has already downloaded is outside ${PRODUCT_NAME}, and deleting it here doesn't reach their copy.`,
  `It does not extend to anything else. We do not sell what you add. We do not license it to anyone. We do not use it to train artificial-intelligence models. We do not use it in advertising. If any of that were ever to change, section 4 governs: notice first, and no new use reaches back to what you have already added without your agreement.`,
  `Photos. A photo you add to a gathering is published as soon as it is processed, unless the host has turned on review. Then it waits, seen only by you and the host, until the host publishes it or declines it. Nobody at ${PRODUCT_NAME} looks at photos before they are published.`,
  `A published photo, with any caption, tags and file name, can be seen by the gathering's host and co-hosts, everyone invited to it, and, on a group's gathering, the members shown its photos. Anyone who can see a photo in its gathering can download it at full size (section 9). Invited people can add photos. People shown the photos only can't.`,
  `Covers. A group or a gathering can have a cover picture, chosen by the people who run it. Someone invited by email sees it before they accept, and so does someone signed in who opens a group's link. They see the group's description too.`,
  `A cover can be one of the gathering's published photos. A group's cover can be a photo from any of its gatherings, and everyone in the group sees it, including people who can't see the gathering the photo came from. A photo stops being a cover when it is taken down or deleted.`,
  `Or they can upload a cover picture. An uploaded cover isn't one of the photos. It stays until one of them changes or removes it, even if the person who uploaded it has deleted their account.`,
  `The chat. Every group and every gathering has a chat.`,
  `A message in a group's chat can be read by the people who were in the group when it was sent. Someone who joins later reads the chat from when they joined, unless the group's admin has opened its past messages. While they are open, every member can read the whole chat, including messages sent before they were opened. The admin can close them again. A line in the chat says when someone joins, and when past messages are opened or closed. If you leave a group, you can no longer read its chat, and your messages stay in it.`,
  `A message in a gathering's chat can be read by its host, its co-hosts, and everyone invited to it, whenever they were invited, including people invited from outside its group. On a group's gathering, a line in its chat says when it is opened or closed to people outside the group, and only the group's members see that line.`,
  `We store each message with your name and the time you sent it.`,
  `Reactions you leave on a message show your name to everyone who can read the message.`,
  `We keep how far you have read in each chat, to show you what is new. Nobody else sees it.`,
  `While you are writing a message, the others in that chat can see that you are typing. Nothing about that is kept.`,
  `Answers to invitations. For each date of a gathering you are invited to, you can answer Going, Maybe, or Can't make it, give a time you expect to arrive, and name anyone you are bringing. The host or a co-host chooses who sees the answers: everyone invited, only the people going, or only the host and co-hosts. The host and co-hosts always see every answer, and you always see your own. Where only the people going see the answers, the names of the people someone is bringing are shown to the host and co-hosts alone. An answer can't be deleted, but you can change yours to Can't make it and take off anyone you said you were bringing. If the host or a co-host removes a date, the answers to it are deleted.`,
  `Ownership is not an exclusive right to delete. The people who run a group or gathering can take down what you add to it (section 7). This is how group administration works everywhere else.`,
  `7. Taking things down and deleting them`,
  `Your own photos. In any gathering you can still see, you can send a photo you added to your bin, or delete it permanently at once.`,
  `Your bin is yours alone. For 30 days you can put a photo back or delete it permanently. After 30 days, it is deleted.`,
  `If you can no longer see a gathering, the photos you added stay in it. Ask its host if you'd like them removed.`,
  `Photos taken down by the people who run a gathering. The host or a co-host can take a published photo down, and the host can decline one waiting for review. Either way it goes to the gathering's bin.`,
  `Only the host and co-hosts see the gathering's bin. The person who added the photo no longer sees it.`,
  `For 30 days the host or a co-host can put it back. After 30 days, it is deleted.`,
  `The host can also delete someone else's photo permanently, at once. A co-host can't.`,
  `What deleting a photo does. Every copy of the photo is deleted from storage, and so are its caption, tags and file name. All that stays is a bare record that a photo was added and deleted, by whom, to which gathering, and when. Nobody can see it through ${PRODUCT_NAME}.`,
  `Messages. You can delete your own messages, and the people who run a group or gathering can remove other people's messages in it. A deleted or removed message leaves the chat at once, and its reactions are deleted. The people who run that group or gathering can still see it for 30 days. Then it is deleted for good.`,
  `Groups and gatherings can't be deleted (section 5).`,
  `8. Space for photos`,
  `Photos count against the keeper's space (section 5). Each photo counts as one, whatever its size. A photo in a bin still counts until it is deleted.`,
  `Every account has the same free space. When a keeper's space is full, new photos can't be added to what they keep until room is made. Nothing already there is deleted. A keeper adding a photo is told how many photos their space can hold and how much room is left; anyone else is told only that the space is full.`,
  `We may change how much free space accounts get. A change applies to new photos only. If what someone keeps is over a new limit, nothing is deleted; new photos just can't be added.`,
  `${PRODUCT_NAME} has no paid plans right now. If we offer them later, it will be under a new version of these terms (section 4).`,
  `What ${PRODUCT_NAME} takes. Photos only: JPEG, PNG, WebP, and HEIC, up to 25 MB each. It doesn't take video. A photo that can't be processed is not kept; the person who added it is told why, and can remove the notice.`,
  `How we keep a photo. We make three copies of each photo, at different sizes, and delete the file you uploaded. Location and other camera details are removed from every copy. Two copies, a small one and a screen-sized one, are what ${PRODUCT_NAME} shows. The third is a print-size copy, which ${PRODUCT_NAME} never shows on screen: it is the copy you get when you download a photo (section 9). We keep it in slower, cheaper storage from the start. We also keep a backup of the print-size copy, in separate storage that ${PRODUCT_NAME} never shows, only so that we can put photos back if something goes wrong on our side. When a photo is deleted, its backup is deleted with it, and ${PRODUCT_NAME} is still not a backup service for you (section 1).`,
  `9. Downloading photos, and changes to ${PRODUCT_NAME}`,
  `Downloading photos. You can download any photo you can see in its gathering, at full size, from the photo viewer. You can also choose several of a gathering's photos, or all of them, and download those. A downloaded photo has no location or other camera details, because no copy we keep has them. Once downloaded, it is outside ${PRODUCT_NAME}: deleting the photo here doesn't reach the downloaded copy. Only photos can be downloaded; messages, answers and the rest stay in ${PRODUCT_NAME}.`,
  `We may change, limit, or stop offering ${PRODUCT_NAME} or any part of it, including its free space. If we make a change that takes away something you use, or stop offering something, we will give you reasonable notice first, and a chance to download the photos you can see. If we ever shut ${PRODUCT_NAME} down entirely, we will tell you at least 90 days before it closes, and you can download the photos you can see until then.`,
  `10. Deleting your account`,
  `You can delete your account at any time from Settings. Before you do, read what it does, because it is not what most services mean by the word.`,
  `Before anything happens, we tell you that your photos will stay in their gatherings and that you can download any you want first, and we email you a link, which works once, for one hour. Your account is deleted only when you open that link and confirm there.`,
  `Deleting your account removes who you are. It does not remove what you added to groups and gatherings.`,
  `Your email address is erased. Your name is replaced with "a former member." Your timezone is erased.`,
  `Deleted outright: every sign-in on every device, every sign-in code and link for your address, any pending change of your email address, any other link to delete your account, every passkey you hold, your reactions, how far you had read in each chat, your devices' addresses for alerts, and your alert choices.`,
  `What you added stays where it is, under "a former member": your photos, your messages, your answers (with the names of anyone you said you were bringing), and any cover you uploaded. You no longer appear in any group's member list. If you'd rather some of it went, delete your photos and messages first, and change your answers. Copies other people have already downloaded are outside ${PRODUCT_NAME}, and deleting your account doesn't reach them.`,
  `A group you were admin of passes to its longest-serving co-admin, or has no admin if it has none. A gathering you hosted has no host from then on; its co-hosts go on running it.`,
  `Anything you kept is kept by nobody. Everything in it stays, but nobody can add new photos to it.`,
  `We keep the record of which versions of these terms you accepted, when, and from what network address, as the only evidence of what was agreed. We also keep a bare internal record that your account existed, holding no name and no address, because what you left behind points at it.`,
  `This cannot be undone. Our database keeps no copy of your email address and no hash of it, except in an invitation someone sent to your address, which keeps it until the invitation has run out, seven days after it was sent, and been cleared (our Privacy Policy says when). Our hosting provider's backups of the database, kept for up to 7 days, still hold it until they run out (our Privacy Policy, section 5). If you are invited again and sign up with the same address, that makes a new account with none of your history.`,
  `We tell you all of this before you confirm, because claiming to delete something we don't delete would be the real problem here.`,
  `11. Acceptable use`,
  `Don't use ${PRODUCT_NAME} to add anything you have no right to share, to harass anyone, to pretend to be someone else, to break the law, or to attack the service. Think before you add a photo of a child, or name one.`,
  `12. Service availability and liability`,
  `${PRODUCT_NAME} is provided as is and as available. We do not promise that it will always be available, that it will be free of errors, or that nothing you add will ever be lost. We disclaim all implied warranties to the extent the law allows, including merchantability, fitness for a particular purpose, and non-infringement.`,
  `Alerts can arrive late, or not at all. Don't rely on one for anything that matters.`,
  `To the fullest extent the law allows, our total liability arising out of or relating to ${PRODUCT_NAME} is limited to the greater of the amount you paid us in the 12 months before the claim arose, or US$100, and we are not liable for indirect, incidental, special, consequential, exemplary, or punitive damages, or for lost data or lost profits.`,
  `Some places do not allow some of these exclusions. Where that is so, they do not apply to you.`,
  `What ${PRODUCT_NAME} does not do:`,
  `We hold no medical information about anyone, and we never ask for any.`,
  `We do not run background checks or decide whether anyone is suitable to look after children.`,
  `Nobody at ${PRODUCT_NAME} reads messages or looks at photos before they appear. What people say in a chat is their own; the people who run a group or gathering decide what to take down.`,
  `A conversation that happens outside ${PRODUCT_NAME}, by phone or email, is between the people having it.`,
  `Nothing in ${PRODUCT_NAME} is a safety guarantee, a legal-compliance service, or a substitute for your own judgement and supervision.`,
  `13. Disputes and governing law`,
  `The laws of the State of Washington govern these terms, and any dispute about them or about ${PRODUCT_NAME}, without regard to its rules on conflicts of law. Any such dispute goes to the state or federal courts in Snohomish County, Washington, and you and we agree to their jurisdiction.`,
  `Before taking a dispute to court, please write to us at support@coveykeep.com and give us 30 days to try to resolve it.`,
  `14. Contact`,
  `Questions about these terms or your account: support@coveykeep.com. Questions about your data: privacy@coveykeep.com.`,
  `4920 Evergreen Way # 1016, Everett, WA 98203-2827`,
  `Effective: ${TERMS_EFFECTIVE} · Version: 12`,
]

const TERMS_STRONG = [
  `${PRODUCT_NAME} is not a backup service.`,
  `${PRODUCT_NAME} is for adults. You must be 18 or older to have an account.`,
  `Right now ${PRODUCT_NAME} is open by invitation.`,
  `Children don't have accounts.`,
  `passkey`,
  `We will not apply a new restriction backwards to what you have already added.`,
  `Groups.`,
  `admin`,
  `co-admins`,
  `Gatherings.`,
  `host`,
  `co-hosts`,
  `A group's gatherings.`,
  `invited`,
  `invited`,
  `shown the photos only`,
  `kept a surprise`,
  `People from outside a group.`,
  `Keeping.`,
  `keeper`,
  `Keeping doesn't let anyone see anything.`,
  `What you add is yours.`,
  `It does not extend to anything else.`,
  `no new use reaches back to what you have already added`,
  `Photos.`,
  `Anyone who can see a photo in its gathering can download it at full size`,
  `Covers.`,
  `everyone in the group sees it, including people who can't see the gathering the photo came from.`,
  `The chat.`,
  `Answers to invitations.`,
  `Ownership is not an exclusive right to delete.`,
  `Your own photos.`,
  `Photos taken down by the people who run a gathering.`,
  `What deleting a photo does.`,
  `Messages.`,
  `Groups and gatherings`,
  `Photos count against the keeper's space`,
  `Every account has the same free space.`,
  `We may change how much free space accounts get.`,
  `${PRODUCT_NAME} has no paid plans right now.`,
  `What ${PRODUCT_NAME} takes.`,
  `How we keep a photo.`,
  `We also keep a backup of the print-size copy`,
  `Downloading photos.`,
  `We may change, limit, or stop offering ${PRODUCT_NAME} or any part of it, including its free space.`,
  `at least 90 days`,
  `Before anything happens`,
  `Deleting your account removes who you are. It does not remove what you added to groups and gatherings.`,
  `Deleted outright:`,
  `What you added stays where it is`,
  `A group you were admin of`,
  `A gathering you hosted`,
  `Anything you kept is kept by nobody.`,
  `This cannot be undone.`,
  `as is`,
  `as available`,
  `What ${PRODUCT_NAME} does not do:`,
  `Nothing in ${PRODUCT_NAME} is a safety guarantee, a legal-compliance service, or a substitute for your own judgement and supervision.`,
  `Effective:`,
  `Version:`,
]

const TERMS_EM: string[] = []

const TERMS_EMAILS = ['support@coveykeep.com', 'support@coveykeep.com', 'privacy@coveykeep.com']

const TERMS_COUNTS = { h2: 14, h3: 0, ul: 11, li: 40, table: 0, th: 0, td: 0, hr: 1 }

test('the page is the Terms of Service: its heading, then every heading, paragraph, list item and table cell of the draft, in order, as literals', () => {
  renderTerms()
  expect(screen.getByRole('heading', { level: 1 }).textContent).toBe('Terms of Service')
  expect(blocks(text())).toEqual(TERMS)
})

test("the draft's structure: its sections are <h2>s, its lists lists, its bold <strong> and its italics <em>", () => {
  renderTerms()
  const root = text()
  expect(root.querySelectorAll('h2')).toHaveLength(TERMS_COUNTS.h2)
  expect(root.querySelectorAll('h3')).toHaveLength(TERMS_COUNTS.h3)
  expect(root.querySelectorAll('ul')).toHaveLength(TERMS_COUNTS.ul)
  expect(root.querySelectorAll('ul > li')).toHaveLength(TERMS_COUNTS.li)
  expect(root.querySelectorAll('table')).toHaveLength(TERMS_COUNTS.table)
  expect(root.querySelectorAll('hr')).toHaveLength(TERMS_COUNTS.hr)
  expect([...root.querySelectorAll('strong')].map((element) => element.textContent)).toEqual(TERMS_STRONG)
  expect([...root.querySelectorAll('em')].map((element) => element.textContent)).toEqual(TERMS_EM)
})

test('the two email addresses are mailto: links, and nothing else in the text is a link', () => {
  renderTerms()
  const links = [...text().querySelectorAll('a')]
  expect(links.map((link) => link.textContent)).toEqual(TERMS_EMAILS)
  expect(links.map((link) => link.getAttribute('href'))).toEqual(TERMS_EMAILS.map((address) => `mailto:${address}`))
})

test("the last line is the effective date and the version, in the draft's form", () => {
  renderTerms()
  // The day of the commit that publishes the version, the one value the draft
  // left. Version 12's is the day of CK-119.2's commit. THE PIN MOVED, with its
  // reason: version 11's was December 28, 2026.
  expect(TERMS_EFFECTIVE).toBe('January 1, 2027')
  const paragraphs = text().querySelectorAll('p')
  expect(paragraphs[paragraphs.length - 1].textContent).toBe(`Effective: ${TERMS_EFFECTIVE} · Version: 12`)
})

test("nothing of the notice is left: no placeholder, no 'private test', none of its headings", () => {
  renderTerms()
  const page = document.querySelector('main')?.textContent ?? ''
  expect(page).not.toContain('[[')
  expect(page).not.toMatch(/private test/i)
  expect(screen.queryByText(`${PRODUCT_NAME} is a private test`)).toBeNull()
  expect(page).not.toMatch(/Nothing you put here will be kept/i)
  expect(page).not.toMatch(/Tell Steven/i)
})

test('the page renders the product name from the brand module, never a literal', () => {
  // The brand.test.tsx discipline: the source holds no spelling of the name,
  // nor of the host or the addresses (lib/terms.ts holds those), so the name
  // on the page can only come from brand.ts.
  expect(tosSource.toLowerCase()).not.toContain('covey')
  renderTerms()
  expect(text().textContent).toContain(`${PRODUCT_NAME} is not a backup service.`)
})

test('TOS_VERSION is 12 — the published terms and privacy policy with a group’s description; 11 without it; 10 without alerts; 9 without past messages; 8 without the sign-in code; 7 without the photo backup; 1 to 6 were the private test notice', () => {
  // One number means one text, forever (the private-alpha record §3, §3.1):
  // 1 is CK-26's notice, 2 CK-73.3's, 3 CK-83b's, 4 CK-100's, 5 CK-102's, 6
  // CK-104's, and 7 the Terms of Service and the Privacy Policy, published at
  // CK-112, 8 the same two with the photo backup and the database's backups,
  // CK-114, 9 with the 6-digit sign-in code, CK-115,
  // 10 with a group's past messages, CK-116, 11 with alerts, CK-119, and 12 with a group's description and what
  // someone invited sees, CK-119.2. THE PIN MOVED at
  // CK-112, with its reason: the terms were published; at CK-114: the backup
  // made a sentence false; at CK-115: *you sign in by opening a link* had
  // stopped being the whole truth; at CK-116: a late joiner may read what
  // came before them; at CK-119: a device's address is stored, and other
  // companies carry the alerts; and at CK-119.2: a description is stored, and
  // someone not yet in sees it and the cover. A phase that changes what the product
  // stores or does owes the drafts a change and moves this to 13, and the
  // terms screen asks every account again.
  expect(TOS_VERSION).toBe(12)
})

test("the sign-in checkbox's label: 18 or older, the Terms of Service and the Privacy Policy, each a link; the mechanism unchanged", async () => {
  const sent: unknown[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn((input: string | URL | Request, init?: RequestInit) => {
      const path = String(input).replace(/^https?:\/\/[^/]+/, '')
      if (path === '/auth/request-link') {
        sent.push(JSON.parse(String(init?.body)))
        return Promise.resolve(new Response(JSON.stringify({ detail: 'sent' }), { status: 202 }))
      }
      return Promise.resolve(new Response(JSON.stringify({ status: 'ok' }), { status: 200 }))
    }),
  )
  render(
    <MemoryRouter>
      <AuthContext.Provider value={signedOut}>
        <SignIn />
      </AuthContext.Provider>
    </MemoryRouter>,
  )

  // THE WORDS (Steven, 2026-12-03; decision 4, WON 1.382.0).
  const checkbox = screen.getByRole('checkbox', {
    name: "I'm 18 or older, I agree to the Terms of Service, and I've read the Privacy Policy.",
  }) as HTMLInputElement
  const label = checkbox.closest('label') as HTMLLabelElement
  expect(label.textContent).toBe("I'm 18 or older, I agree to the Terms of Service, and I've read the Privacy Policy.")
  const links = [...label.querySelectorAll('a')]
  expect(links.map((link) => [link.textContent, link.getAttribute('href')])).toEqual([
    ['Terms of Service', '/tos'],
    ['Privacy Policy', '/privacy'],
  ])
  expect(screen.queryByText(/private test notice/i)).toBeNull()
  expect(screen.queryByText(/agree to take part/i)).toBeNull()

  // Affirmative and unchecked by default, submit disabled until checked.
  expect(checkbox.checked).toBe(false)
  const submit = screen.getByRole('button', { name: /email me a sign-in code/i }) as HTMLButtonElement
  expect(submit.disabled).toBe(true)
  fireEvent.click(checkbox)
  expect(checkbox.checked).toBe(true)
  expect(submit.disabled).toBe(false)

  // The request carries the version the label agrees to.
  fireEvent.change(screen.getByLabelText('Email address'), { target: { value: 'sam@example.com' } })
  fireEvent.click(submit)
  await waitFor(() => expect(sent).toHaveLength(1))
  expect(sent[0]).toEqual({ email: 'sam@example.com', tos_accepted: true, tos_version: 12 })
})
