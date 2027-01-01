// CK-112 — version 7 published: the Privacy Policy at /privacy, a page of its
// own beside /tos (Steven, 2026-12-03). CK-119.2 — version 12: copied word for
// word from the draft (Hub `covey-keep/legal-drafts/privacy-policy-draft.md`
// 0.17.0, at Hub commit e8a6f2d; 0.16.0 at bae717d was version 11, CK-119's),
// from its first `##` heading after the header block's rule to its last line.
// THE PINS MOVED at CK-119.2, each with its reason: a group's description, a
// link someone opened, and what they see before they are in (sections 2, 3, 5
// and 6).
//
// The values under test: every heading, paragraph, list item and table cell of
// the draft renders, in order, as these literals; its sections are <h2>s and
// its subsections <h3>s, its tables tables with header cells, its bold
// <strong> and its italics <em>; the address is a mailto: link and nothing else
// in the text is a link; the last line is the effective date and the version;
// no `[[` and no "private test"; the product's name from brand.ts; and both
// pages frameless and readable signed out, as /tos has been since CK-26.
import { cleanup, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, expect, test, vi } from 'vitest'
import App from '../App'
import { AuthContext, type AuthState } from '../auth/context'
import { PRODUCT_NAME } from '../brand'
import { TERMS_EFFECTIVE } from '../lib/terms'
import { Privacy } from './Privacy'
import privacySource from './Privacy.tsx?raw'

vi.mock('virtual:pwa-register/react', () => ({
  useRegisterSW: () => ({
    needRefresh: [false, () => {}],
    offlineReady: [false, () => {}],
    updateServiceWorker: async () => {},
  }),
}))

const signedOut: AuthState = {
  status: 'signedOut',
  person: null,
  signIn: () => {},
  signOut: async () => {},
  updatePerson: () => {},
}

const signedIn: AuthState = {
  ...signedOut,
  status: 'signedIn',
  person: {
    id: 'person-1',
    display_name: 'Sam Marlowe',
    email: 'sam@example.com',
    timezone: 'America/Chicago',
    account_id: 'acct-1',
    terms_current: true,
  },
}

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

function renderPolicy() {
  return render(
    <MemoryRouter>
      <Privacy />
    </MemoryRouter>,
  )
}

function text(): HTMLElement {
  const found = document.querySelector<HTMLElement>('main .terms-text')
  if (found === null) throw new Error('no .terms-text on the page')
  return found
}

function blocks(root: HTMLElement): string[] {
  return [...root.querySelectorAll('h2, h3, p, li, th, td')].map((element) => element.textContent ?? '')
}

// The Privacy Policy as it renders, block by block: the draft at e8a6f2d,
// `CoveyKeep` from brand.ts, and the effective date the one value the draft
// left for this phase. Generated from the draft by the phase's script and
// checked against the rendered page by its diff (the CK-112 report).
const PRIVACY = [
  `The short version`,
  `We hold your email address, the name you choose, and your timezone; the groups and gatherings you start or join; your answers to invitations, with the names of anyone you say you are bringing; the photos, messages and reactions you add; and routine records of your sign-ins. We do not sell any of it, and we do not use it to train AI models. We do not show advertising today. Section 11 says what would have to happen before that could change, and what we would owe you first. We store no biometrics. The file you upload is kept only until we have made our copies of it, and every copy has its location and other camera details removed. The people who can see a photo can download it, and a downloaded copy is beyond our reach. When you delete your account, we erase who you are and keep what you added, under "a former member," and we tell you that plainly first, because that is the part people are most often misled about.`,
  `The rest of this document is the detail.`,
  `1. Who we are`,
  `${PRODUCT_NAME}, at app.coveykeep.com, is operated by Paper Goose Co, LLC, doing business as ${PRODUCT_NAME}. For questions about anything here, write to privacy@coveykeep.com.`,
  `2. What we collect, and why`,
  `Your account`,
  `What`,
  `Why we have it`,
  `Email address`,
  `It is how you sign in, and how we reach you about your account.`,
  `Display name`,
  `So people know who added what. We start it as the part of your email before the @, and you can change it.`,
  `Timezone`,
  `So a gathering that starts at 6pm says 6pm to you. Section 4 says something specific about this one.`,
  `We do not ask for your date of birth, your phone number, or your postal address. We take no payments.`,
  `Making an account`,
  `${PRODUCT_NAME} is open by invitation. When someone asks for a sign-in link, we check whether the address they typed already has an account, holds a live emailed invitation to a group or a gathering, or came through a group's link a member shared. (The very first account, which is ours, comes by an invitation we write for its address ourselves.) If it does none of these, we email that address a short note saying ${PRODUCT_NAME} is open by invitation, and no account is made. We keep the record of the request either way (below), so that we can limit how often links are asked for.`,
  `Signing in, and keeping you signed in`,
  `When anyone asks for a sign-in link, we record the address they typed, the network (IP) address they asked from, and the time. If the address came through a group's link, we also record which link, never the code in it, so that the group is there to look at once they sign in. The IP address is there to limit sign-in attempts. The link itself is stored only as a one-way hash; we can't rebuild it from what we store. The email also carries a 6-digit code. We store it only as a hash made with a secret key our server holds, and we count wrong tries at it. For a day, in our server's memory alone, we also count the wrong codes tried for an address. Both counts are there to stop guessing. Section 5 says how long the record lasts.`,
  `When you make your account, we record which version of the Terms you accepted, when, and the IP address you accepted from.`,
  `Each sign-in is a record holding when it began, when it ends, when it was last used, and your browser's description of itself (which browser and operating system). This is what lets us end your other sign-ins when your email address changes.`,
  `If you add a passkey, we store its public key, its identifier, a name for it, which ways it can connect, whether it syncs between your devices, a counter used to spot a copied key, and when it was made and last used.`,
  `We never receive or store biometric data. Your fingerprint or face is used by your own device to unlock the key kept there. It never leaves that device. People often assume otherwise, which is why we say it.`,
  `Groups`,
  `For each group: its name, its description if it has one, who started it, who runs it, who its members are and when each joined, and, while its chat's past messages are open, who opened them and when.`,
  `Joining by link. A group's link is worked out afresh each time a member asks for it, and the code in it is never stored. Any member can share it. When someone who is signed in opens it, we record that they did, so that the group is there on their Groups page to look at. Nobody in the group is told. Someone who asks to join is recorded as asking until one of the people who run the group says yes or no.`,
  `Joining by email. When someone who runs a group invites a person by email, we hold the address they typed for someone else, along with the group, who sent it, and when it runs out. The email we send names the person inviting and the group.`,
  `Gatherings and invitations`,
  `For each gathering: its title, its type, its dates, and for each date a place you type and a map link you paste, both optional.`,
  `A place is often a home address, and we treat it that way. A map link is never written to any log, because a map link can identify a home. When you clear a place or a map link, it is removed, not kept somewhere out of sight.`,
  `Inviting by email. When the host or a co-host invites someone by email, we hold the address they typed for someone else, which gathering, who sent it, and when it runs out. The email we send names the person inviting and the gathering. The invitation link is stored only as a one-way hash. Opening it doesn't sign anyone in: accepting needs a sign-in, so the invitation alone identifies nobody. We never use the address to check whether that person already has an account.`,
  `A group's gatherings. For each member, we hold their place on each of the group's gatherings: invited, shown the photos only, or kept a surprise. On a gathering opened to people from outside the group, we hold who turned that on and when, which invited people came from outside the group, and which members have dismissed the notice saying so.`,
  `Answers to invitations`,
  `For each date you are invited to: your answer (Going, Maybe, or Can't make it), whether you'd like to stay included when you can't make it, the time you expect to arrive, and the names of anyone you say you are bringing. Those names are about other people, often children, and you give them to us; we hold them as names only.`,
  `Photos`,
  `When you add a photo, we hold who added it, when, to which gathering, its file name, and any caption and tags. If the host reviews photos, we hold who published it after review and when. If it is taken down, we hold who took it down and when. If it can't be processed, we hold why.`,
  `Section 5a says how a photo is stored. In short: we make three copies at different sizes, and a backup of the largest one, and then delete the file you uploaded. We remove location and other camera details from every copy. Until the copies are made, which usually takes seconds, the file you uploaded is held in a separate place, with its location still in it; it is deleted once the copies exist, or once the photo is found unusable, and a storage rule deletes anything left there after 24 hours.`,
  `Review is off unless the host turns it on. A photo is published, and seen by the people in that gathering, as soon as it is processed. If the host has turned review on, it waits, seen only by the person who added it and the host, until the host publishes it or declines it. Nobody at ${PRODUCT_NAME} looks at photos.`,
  `You can search the photos you can see by their captions, tags, and file names. A search looks only at photos you can already see.`,
  `Covers`,
  `The people who run a group or gathering can give it a cover picture.`,
  `A cover can be one of its published photos. We hold which photo, when it was set, and who set it.`,
  `Or they can upload one. We make two copies of an uploaded cover at different sizes and delete the uploaded file, with location and other camera details removed. An uploaded cover isn't one of the photos. It stays until one of them changes or removes it, which deletes it, even if the person who uploaded it has deleted their account.`,
  `The chat`,
  `Every group and every gathering has a chat.`,
  `Messages. We store each message with your name and the time you sent it. The people who were in a group when a message was sent can read it in the group's chat, and so can people who join later while the group's admin has its past messages open; a gathering's host, co-hosts and everyone invited to it can read its chat. When a message is deleted or removed, we keep who did it and when, for the 30 days the people who run that place can still see it.`,
  `Lines the chat writes itself. A group's chat says when someone joins, and when its past messages are opened or closed. On a group's gathering, the chat says when it is opened or closed to people from outside the group; only the group's members see that line.`,
  `Reactions. We store each reaction with your name.`,
  `How far you've read. We keep your place in each chat, to show you what is new. Nobody else sees it.`,
  `Typing. While you are writing a message, the others in that chat can see that you are typing. We keep that for six seconds in the server's memory, and never write it down.`,
  `Alerts`,
  `Alerts are off until you turn them on, on each device. When you do, we store the address your browser gives us for sending alerts to that device, and the keys that lock them, with your sign-in there. We also store which kinds of alert you want, your quiet hours, which chats you have muted, and whether alerts on that device show what messages say.`,
  `An alert says where something happened and who did it. It shows what a message says only on a device where the person reading it has turned that on, and deleting a message does not take back an alert already sent. While a gathering is being kept a surprise from someone, its alerts say only that there is something new.`,
  `Children`,
  `Photos of children are the most sensitive thing ${PRODUCT_NAME} holds, and we make specific commitments about them.`,
  `No child has an account. Accounts are for adults 18 and over. A child appears in ${PRODUCT_NAME} only through an adult: in a photo someone adds, or by name when someone answers an invitation and says who they are bringing. We do not ask a child's age or date of birth, and we do not check anyone's age.`,
  `We do not scan photos to detect children or faces, and we will not. No AI age or face classifier, ever. Automated age estimation is unreliable in exactly the age range that matters, and it is measurably less accurate for some children than others; we are not willing to make protection depend on it.`,
  `We do not screen photos, and we do not guarantee that no child appears without a parent's agreement. A photo is published when it is processed unless the host has turned on review (above), and the person who adds a photo is responsible for adding it with care. Nothing in ${PRODUCT_NAME} is public: everything is seen only by the people in that group or gathering.`,
  `What is kept on your device`,
  `${PRODUCT_NAME} sets no cookies. It keeps a few things in your browser's own storage on the device you use:`,
  `your sign-in, so you stay signed in (section 10 says how it reaches your browser);`,
  `your choices of light or dark, menu layout, and how your gatherings are shown;`,
  `that you put away our question about alerts, if you did;`,
  `the page you were trying to open when you were asked to sign in, so you land back on it if you sign in within 30 minutes;`,
  `while you're signing in, a reference to the email we just sent, for 15 minutes, so the page can still take your code if it reloads;`,
  `an invitation link you opened before signing in, until it has been used or found not to work;`,
  `the app's own files, so it opens quickly.`,
  `Only your sign-in, that reference, an invitation link and an alert's address are ever sent anywhere, and only to ${PRODUCT_NAME}. Nothing of a chat is kept on the device, except in an alert still on its screen.`,
  `What we do not collect`,
  `We do not use advertising trackers, analytics, or anything that follows you across other sites. We do not work out your location from your IP address. We hold no medical information about anyone and never ask for any.`,
  `Your account holds one email address. Changing it replaces the old one, and we keep no history of the addresses you have used, beyond the short-lived records in section 5.`,
  `3. Who in ${PRODUCT_NAME} sees what`,
  `Your name is shown beside what you add: photos, messages, reactions, answers. Everyone in a group sees its member list, by the names people chose. A gathering shows how many people are invited.`,
  `Photos. A published photo, with its caption, tags and file name, is seen by the gathering's host and co-hosts, everyone invited to it, and, on a group's gathering, the members shown its photos. A photo waiting for review is seen only by the person who added it and the host. A group's cover is seen by everyone in the group, including people who can't see the gathering the photo came from.`,
  `Before someone joins. Someone invited by email, someone signed in who has opened a group's link, and someone waiting for a yes each see the group's or gathering's name, its cover, a group's description, and who invited them by email. They see nothing else of it until they are in.`,
  `Downloads. Anyone who can see a photo in its gathering can download it at full size, without its location or other camera details. A downloaded copy is outside ${PRODUCT_NAME}, so deleting the photo here, or deleting your account, doesn't reach it.`,
  `The chat. Messages and reactions are seen by everyone who can read that chat (section 2). Who is typing is shown to the others in it. How far you've read is seen by nobody else.`,
  `Alerts. Nobody else can see whether you have alerts on, or what you have muted.`,
  `Answers. The host or a co-host chooses who sees the answers to a gathering's dates: everyone invited, only the people going, or only the host and co-hosts. The host and co-hosts always see every answer, and you always see your own. The answers include the names of anyone someone said they were bringing, except where only the people going see them: then those names are shown to the host and co-hosts alone.`,
  `Invited addresses. Only the people who run a group or gathering see the addresses its invitations were sent to, and only while those invitations are waiting to be used.`,
  `People from outside a group. On a group's gathering, someone invited from outside the group is shown as "from outside" that group, and the group's members are told who opened the gathering to them.`,
  `Places. The people who run a group's gathering see each member's place on it. A member kept a surprise sees nothing of that gathering.`,
  `The keeper. Keeping a group or gathering lets no one see anything. A keeper sees a gathering only if they are invited to it or shown its photos.`,
  `4. Your timezone, specifically`,
  `The first time you sign in, we read your timezone from your browser and save it without asking you. This happens only while we have none for you, and never overwrites one you have chosen.`,
  `We say so because it is the one thing we record without an action from you, and because a timezone narrows where in the world you are. You can see and change it in Settings at any time, but not clear it. It is erased when you delete your account.`,
  `We store it as a region name, like America/Chicago, rather than an hour offset. We never work it out from your IP address.`,
  `5. How long we keep things`,
  `Some records below are cleared "on the next request": they are deleted when someone next does the same kind of thing, such as asking for a sign-in link, rather than on a timer. On a quiet day that can leave one waiting longer than its stated time; nothing else keeps it.`,
  `What`,
  `How long`,
  `Your account and profile`,
  `Until you delete your account`,
  `Groups and gatherings`,
  `Kept. Neither can be deleted, and nothing deletes one for age or for having no keeper. What is in them stays until it is taken down or deleted`,
  `Photos`,
  `Three copies, and a backup of the print-size one, for as long as the photo stays. The uploaded file is deleted once the copies exist`,
  `Photos taken down`,
  `30 days in the bin of whoever took it down (your own, or the gathering's for its host and co-hosts), then every copy is deleted, its backup included, with its caption, tags and file name. A bare record that a photo was added and deleted, by whom, to which gathering, and when, stays in our database, where nobody can see it through ${PRODUCT_NAME}`,
  `A photo that couldn't be processed`,
  `The file is deleted at once. Its notice, with the file name, stays until the person who added it removes it`,
  `Uploaded cover pictures`,
  `Until the people who run the group or gathering change or remove it; then deleted`,
  `Messages`,
  `Until deleted or removed; then held for 30 days for the people who run that group or gathering, and then deleted`,
  `Reactions`,
  `Until you take yours back, the message is deleted or removed, or you delete your account`,
  `How far you've read`,
  `Until you can no longer read that chat (you leave the group, or are no longer invited to the gathering), or you delete your account`,
  `Typing`,
  `Six seconds, in the server's memory; never stored`,
  `A device's address for alerts`,
  `Until you turn alerts off there, sign out, or that sign-in ends, or its service tells us it no longer works, or you delete your account`,
  `Which alerts you want, your quiet hours, and the chats you've muted`,
  `Until you change them, or you delete your account. A mute also goes when you can no longer read that chat`,
  `An alert waiting to be sent`,
  `Until it is sent, and never more than a day`,
  `That we sent a device an alert about a chat`,
  `Ten minutes, so that they don't come too often`,
  `How many photos you've downloaded`,
  `Counted for an hour in the server's memory, to limit downloads; never stored`,
  `Answers to invitations`,
  `Until the host or a co-host removes that date. An answer can't be deleted otherwise; you can change it to Can't make it and take off anyone you said you were bringing`,
  `Group memberships`,
  `Until you leave or are removed. If you delete your account, kept under "a former member," and you no longer appear in the member list`,
  `Requests to join a group`,
  `Until someone who runs the group says yes or no; then cleared an hour later, on the next request to join`,
  `A group's link`,
  `It works for 7 days, or until it is replaced or turned off. Its record is cleared an hour after it stops working, on the next new link; the code in it is never stored`,
  `That you opened a group's link`,
  `Until you join, ask to join or press Not now, or you delete your account, and never longer than the link's own record`,
  `Invitations by email, to a group or a gathering`,
  `The link works for 7 days, once. The record, with the address typed, is cleared an hour after it runs out, on the next invitation anyone sends`,
  `Sign-in codes and links, and email-change links`,
  `A sign-in code and its link work for 15 minutes, and an email-change link for one hour, once. The record of the request, with the address and, for a sign-in, the IP address, the number of wrong codes tried and the group's link it came through, if any, is cleared an hour after it runs out, on the next request`,
  `Wrong codes tried for an address`,
  `A day, in our server's memory alone`,
  `The first account's invitation`,
  `We write it once, for our own first account on a new server. It works for 7 days, once. Its record, with the address, is cleared an hour after it runs out, on the next request for a sign-in link`,
  `A link to delete your account`,
  `It works for one hour, once, and is sent only to your account's own address. Its record holds no address and no IP address, and is cleared an hour after the link runs out, on the next request; so is the record of a link that was used`,
  `Sign-ins`,
  `A sign-in works up to 90 days, extended as you use it, to at most one year from when it began. The record of each sign-in, with its browser description, is kept until you delete your account, even after it ends`,
  `Passkeys`,
  `Until you remove one, or delete your account`,
  `Your acceptance of the Terms`,
  `Kept for good, as the record of what you agreed to. After your account is deleted it no longer carries your name or address, but it still holds the version, the date, and the IP address you accepted from`,
  `A dismissed notice about people from outside a group`,
  `Kept`,
  `Our server logs`,
  `Our hosting provider keeps them for up to 30 days. After that they are no longer available to us`,
  `Backups of our database`,
  `Our hosting provider keeps them for up to 7 days, so that we can recover ${PRODUCT_NAME} from a fault on our side. Something deleted from the database stays in them until they run out`,
  `5a. How a photo is stored`,
  `Every photo you add is stored as three copies: a small one, a screen-sized one, and a large print-size one. The file you uploaded is deleted once those exist.`,
  `The small and screen-sized copies are what ${PRODUCT_NAME} shows. The print-size copy is never shown on screen: it is the copy you get when you download a photo, and anyone who can see a photo in its gathering can download it (Terms, section 9). We keep it from the start in slower, cheaper storage, because it is rarely read.`,
  `We also keep a backup of the print-size copy, in separate storage that ${PRODUCT_NAME} never shows or sends anyone, only so that we can put photos back if something goes wrong on our side. When a photo is deleted, its backup is deleted with it, at the same moment as its other copies: the backup is never a way to bring back a photo someone deleted.`,
  `6. What deleting your account does`,
  `Before anything happens, we tell you that your photos will stay in their gatherings and that you can download any you want first, and we email you a link, which works once, for one hour. Your account is deleted only when you open it and confirm there.`,
  `Deleting your account is anonymization, not erasure of everything you touched. The difference matters, and we would rather over-explain it.`,
  `Deleted outright: every sign-in on every device; every sign-in code and link for your address; any pending change of your email address; any other link to delete your account; every passkey, and any passkey setup in progress; your reactions; how far you had read in each chat; your devices' addresses for alerts, and your alert choices; any record that you opened a group's link; and any request to join a group still waiting.`,
  `Erased from your record: your email address and your timezone. Your name becomes "a former member."`,
  `Kept, under "a former member": every photo, message and answer you added (with the names of anyone you said you were bringing), any cover you uploaded, and your group memberships, which no longer show in any member list. We keep them because deleting them would let one person hollow out every group and gathering they were ever in, which is worse for everyone else and can't be undone. Also kept: the record of which versions of the Terms you accepted, when, and from what IP address; and a bare internal record that your account existed, holding no name and no address, which what you left behind points at.`,
  `Copies already downloaded are outside ${PRODUCT_NAME}. Anyone who could see your photos may have downloaded them, and deleting your account doesn't reach those copies.`,
  `What changes for other people:`,
  `A group you were admin of passes to its longest-serving co-admin, or has no admin if it has none. If you were a co-admin, you no longer are.`,
  `A gathering you hosted has no host from then on; its co-hosts go on running it. If you were a co-host, you no longer are.`,
  `Anything you kept is kept by nobody. What is in it stays, but nobody can add new photos to it.`,
  `It can't be undone. Our database keeps no copy of your email address and no hash of it, except in an invitation someone sent to your address, which keeps it until the invitation runs out and its record is cleared (section 5). Our hosting provider's backups of the database, kept for up to 7 days (section 5), still hold it until they run out. If you are invited again and sign up with the same address, that makes a new account with no access to anything from before.`,
  `7. Companies that help us run ${PRODUCT_NAME}`,
  `We use other companies to run ${PRODUCT_NAME}. They act on our instructions, and only for these purposes:`,
  `Who`,
  `What for`,
  `What they see`,
  `Netlify`,
  `Serving the app's pages and files to your browser`,
  `Requests to the app, with IP addresses`,
  `Render`,
  `Running our server, the worker that makes photo copies, and our database`,
  `Everything we store, as our host, and our server logs`,
  `Cloudflare R2`,
  `Storing photo copies and cover pictures, and an uploaded file until its copies are made`,
  `The stored files`,
  `Resend`,
  `Sending our emails: sign-in codes and links, invitations, the invite-only note, messages about a change of email address, and links to delete your account`,
  `Each recipient's address and the message`,
  `The company behind your browser's alerts: Apple, Google, Microsoft or Mozilla`,
  `Delivering alerts to your device, if you turn them on`,
  `Your device's address with them, and when an alert is sent. The alert itself is encrypted, and they can't read it.`,
  `The company behind your browser's alerts comes with your browser. It works under its own terms with you, not on our instructions.`,
  `We do not sell your personal information, and we do not share it for advertising. We will disclose information if the law requires it, and if that ever happens we will tell you, unless we are not allowed to.`,
  `8. Where data is held`,
  `We store your data in the United States. Our server and database run in Render's Ohio region. If you use ${PRODUCT_NAME} from outside the United States, your information is sent to and stored in the United States, whose data protection laws may differ from those where you live.`,
  `9. Your choices`,
  `See and correct your display name and timezone in Settings, at any time.`,
  `Change your email address, with a confirming link to the new address, since it is how you sign in.`,
  `Download any photo you can see in its gathering, at full size, or several or all of a gathering's photos, as the Terms, section 9, describes.`,
  `Take down what you added: send your own photos to your bin, where you can put them back for 30 days, or delete them permanently; delete your own messages; take back your reactions. In a gathering you can no longer see, ask its host.`,
  `Leave a group, after which you can no longer read its chat.`,
  `Turn alerts on or off, for a device, a kind or a chat.`,
  `Remove a passkey, or sign out.`,
  `Delete your account, with the results in section 6.`,
  `Depending on where you live, the law may give you more rights over your information, such as to ask what we hold about you, to get a copy of it, or to have it corrected or deleted. To use any of them, write to privacy@coveykeep.com. We answer within 30 days, and we never treat you differently for asking.`,
  `10. Security, and our logs`,
  `Sign-in links, email-change links and links to delete your account are stored only as one-way hashes; the working link exists only in the email we send. A sign-in code, too, exists only in that email. When you type it, your browser sends it inside the request and never in a web address, so it never reaches our logs. Passkey private keys never exist on our systems at all. After you open a sign-in link, your sign-in is handed to your browser in the part of a web address that browsers never send to servers, which keeps it out of our logs and out of the referrer header.`,
  `What our server logs keep. Our server writes a line for each request: the web address asked for, with any search words in it, and the IP address it came from. Opening a sign-in link or an email-change link writes that link into the log, with its code, which by then has been used or refused. A link to delete your account doesn't: its code is in the part of the address browsers never send, and the page it opens hands the code to our server inside the request rather than in the address, so it never reaches the log. Beyond that, we write nothing you type into the logs: no message, caption, name, or address. When something goes wrong with our database, the log names the kind of error, never the values involved. A link to a stored photo is never logged. When we send an email, the log records that it was sent, with a short code worked out from the address in place of the address itself.`,
  `No service can promise it will never be breached, and we do not. If we learn that someone has got into your personal information without permission, we will email you without undue delay, saying what happened, what it affects and what we are doing about it, and we will tell any authority the law requires us to.`,
  `11. Changes to this policy`,
  `If we change this policy materially, we will give reasonable notice first. Then, the next time you use ${PRODUCT_NAME}, we will ask you to read and accept the new version. We will not apply a new use of your data backwards to what you added under the old policy. If we ever wanted to use what is already here in a way this policy does not describe, we would ask. One change in version 10 does reach messages already sent: a group's admin can open the chat's past messages to everyone in the group, as section 2 says.`,
  `About advertising, since we would rather be straight with you than make a promise we might have to take back. We mean to be paid by the people who use ${PRODUCT_NAME}, not by advertisers, so that we never have to sell attention or data. That is a business bet, and if it fails, the alternative to advertising is not a purer ${PRODUCT_NAME}; it is no ${PRODUCT_NAME}. So we are not promising never. What we do promise: we will not start without telling you in advance, and any new use will apply going forward, never reaching back to what you have already added unless you agree to it separately. Selling your personal information and using your photos to train AI models are different, and those we do not intend to do at all.`,
  `12. Contact`,
  `privacy@coveykeep.com · 4920 Evergreen Way # 1016, Everett, WA 98203-2827`,
  `Effective: ${TERMS_EFFECTIVE} · Version: 12`,
]

const PRIVACY_STRONG = [
  `We do not show advertising today.`,
  `Email address`,
  `Display name`,
  `Timezone`,
  `the network (IP) address they asked from`,
  `the IP address you accepted from`,
  `your browser's description of itself`,
  `passkey`,
  `We never receive or store biometric data.`,
  `Joining by link.`,
  `Joining by email.`,
  `the address they typed for someone else`,
  `place`,
  `map link`,
  `A map link is never written to any log`,
  `Inviting by email.`,
  `the address they typed for someone else`,
  `A group's gatherings.`,
  `the names of anyone you say you are bringing`,
  `three copies`,
  `We remove location and other camera details from every copy.`,
  `Review is off unless the host turns it on.`,
  `Messages.`,
  `Lines the chat writes itself.`,
  `Reactions.`,
  `How far you've read.`,
  `Typing.`,
  `No child has an account.`,
  `We do not scan photos to detect children or faces, and we will not.`,
  `We do not screen photos, and we do not guarantee that no child appears without a parent's agreement.`,
  `Your name`,
  `Photos.`,
  `Before someone joins.`,
  `Downloads.`,
  `The chat.`,
  `Alerts.`,
  `Answers.`,
  `Invited addresses.`,
  `People from outside a group.`,
  `Places.`,
  `The keeper.`,
  `we read your timezone from your browser and save it without asking you.`,
  `A bare record that a photo was added and deleted, by whom, to which gathering, and when, stays in our database, where nobody can see it through ${PRODUCT_NAME}`,
  `The record of each sign-in, with its browser description, is kept until you delete your account`,
  `three copies`,
  `The print-size copy is never shown on screen: it is the copy you get when you download a photo`,
  `We also keep a backup of the print-size copy`,
  `anonymization`,
  `Deleted outright:`,
  `Erased from your record:`,
  `Kept, under "a former member":`,
  `Copies already downloaded`,
  `What changes for other people:`,
  `It can't be undone.`,
  `We do not sell your personal information, and we do not share it for advertising.`,
  `See and correct`,
  `Change your email address`,
  `Download`,
  `Take down what you added`,
  `Leave a group`,
  `Turn alerts on or off`,
  `Remove a passkey`,
  `Delete your account`,
  `What our server logs keep.`,
  `We will not apply a new use of your data backwards to what you added under the old policy.`,
  `About advertising, since we would rather be straight with you than make a promise we might have to take back.`,
  `we will not start without telling you in advance, and any new use will apply going forward, never reaching back to what you have already added unless you agree to it separately.`,
  `Effective:`,
  `Version:`,
]

const PRIVACY_EM = [`never`]

const PRIVACY_EMAILS = ['privacy@coveykeep.com', 'privacy@coveykeep.com', 'privacy@coveykeep.com']

// h3 13, li 43 and td 81 since CK-119: the drafts' part, items and rows on
// alerts. li 40 (39 before) and td 70 (68 before) at CK-115: the drafts' new item
// and row on sign-in codes. td 68 since CK-114: the database's backups row.
const PRIVACY_COUNTS = { h2: 14, h3: 13, ul: 9, li: 44, table: 3, th: 7, td: 83, hr: 2 }

test('the page is the Privacy Policy: its heading, then every heading, paragraph, list item and table cell of the draft, in order, as literals', () => {
  renderPolicy()
  expect(screen.getByRole('heading', { level: 1 }).textContent).toBe('Privacy Policy')
  expect(blocks(text())).toEqual(PRIVACY)
})

test("the draft's structure: sections <h2>, subsections <h3>, lists lists, tables with header cells, bold <strong>, italics <em>", () => {
  renderPolicy()
  const root = text()
  expect(root.querySelectorAll('h2')).toHaveLength(PRIVACY_COUNTS.h2)
  expect(root.querySelectorAll('h3')).toHaveLength(PRIVACY_COUNTS.h3)
  expect(root.querySelectorAll('ul')).toHaveLength(PRIVACY_COUNTS.ul)
  expect(root.querySelectorAll('ul > li')).toHaveLength(PRIVACY_COUNTS.li)
  expect(root.querySelectorAll('hr')).toHaveLength(PRIVACY_COUNTS.hr)
  const tables = [...root.querySelectorAll('table')]
  expect(tables).toHaveLength(PRIVACY_COUNTS.table)
  for (const table of tables) {
    // Each table's first row is its header row, of header cells for columns.
    const head = table.querySelectorAll('thead > tr > th')
    expect(head.length).toBeGreaterThan(0)
    for (const cell of head) expect(cell.getAttribute('scope')).toBe('col')
    expect(table.querySelectorAll('tbody th')).toHaveLength(0)
  }
  expect(root.querySelectorAll('thead th')).toHaveLength(PRIVACY_COUNTS.th)
  expect(root.querySelectorAll('tbody td')).toHaveLength(PRIVACY_COUNTS.td)
  expect([...root.querySelectorAll('strong')].map((element) => element.textContent)).toEqual(PRIVACY_STRONG)
  expect([...root.querySelectorAll('em')].map((element) => element.textContent)).toEqual(PRIVACY_EM)
  expect(root.querySelector('code')?.textContent).toBe('America/Chicago')
})

test('the address is a mailto: link wherever it stands, and nothing else in the text is a link', () => {
  renderPolicy()
  const links = [...text().querySelectorAll('a')]
  expect(links.map((link) => link.textContent)).toEqual(PRIVACY_EMAILS)
  expect(links.map((link) => link.getAttribute('href'))).toEqual(PRIVACY_EMAILS.map((address) => `mailto:${address}`))
})

test("the last line is the effective date and the version, in the draft's form", () => {
  renderPolicy()
  const paragraphs = text().querySelectorAll('p')
  expect(paragraphs[paragraphs.length - 1].textContent).toBe(`Effective: ${TERMS_EFFECTIVE} · Version: 12`)
})

test("no placeholder and no 'private test' on the page", () => {
  renderPolicy()
  const page = document.querySelector('main')?.textContent ?? ''
  expect(page).not.toContain('[[')
  expect(page).not.toMatch(/private test/i)
})

test('the page renders the product name from the brand module, never a literal', () => {
  expect(privacySource.toLowerCase()).not.toContain('covey')
  renderPolicy()
  expect(text().textContent).toContain(`${PRODUCT_NAME}, at app.coveykeep.com, is operated by`)
})

// Both pages through the real route table: frameless, outside RequireAuth,
// readable signed out and signed in, the address kept.
test.each([
  ['/privacy', 'Privacy Policy', signedOut],
  ['/privacy', 'Privacy Policy', signedIn],
  ['/tos', 'Terms of Service', signedOut],
  ['/tos', 'Terms of Service', signedIn],
])('%s renders its page with no frame (%#)', (address, heading, auth) => {
  vi.stubGlobal('fetch', vi.fn(() => Promise.resolve(new Response('{}', { status: 404 }))))
  render(
    <MemoryRouter initialEntries={[address]}>
      <AuthContext.Provider value={auth}>
        <App />
      </AuthContext.Provider>
    </MemoryRouter>,
  )
  expect(screen.getByRole('heading', { level: 1 }).textContent).toBe(heading)
  expect(screen.queryByRole('navigation')).toBeNull()
  expect(document.querySelectorAll('main')).toHaveLength(1)
})
