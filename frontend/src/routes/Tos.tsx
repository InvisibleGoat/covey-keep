import { Link } from 'react-router-dom'
import { PRODUCT_NAME } from '../brand'
import { BrandMark } from '../components/AuthArt'
import { APP_ADDRESS, PRIVACY_EMAIL, SUPPORT_EMAIL, TERMS_EFFECTIVE } from '../lib/terms'

// The Terms of Service, version 12 (CK-119.2; version 11 was CK-119's): the
// published terms, beside the
// Privacy Policy (routes/Privacy.tsx), both accepted with the one checkbox on
// sign-in and, for an account that accepted an older version, on the terms
// screen after sign-in (components/TermsScreen.tsx). The text is the Hub's
// legal-drafts/terms-of-service-draft.md 0.16.0 at commit e8a6f2d,
// from its first section to its last line, WORD FOR WORD; the only thing set
// here is the effective date (lib/terms.ts). The two addresses are mailto
// links and nothing else is a link. decisions/2026-08-31-private-alpha-scope.md
// §3.1 records which draft, at which commit, beside every earlier version.
//
// One number means one text: once any account has accepted version 12, a
// change to a word here is version 13 — TOS_VERSION raised on both sides, the
// text recorded beside the others, every account asked again after sign-in.
// Never a rewrite under this number (CLAUDE.md's Gotcha on the terms).
//
// The look is the notice page's (CK-81, the mockup's screen 19): the mark,
// the heading, the text on one card, the way back. Frameless, outside
// RequireAuth: readable signed out, and from the terms screen.
export function Tos() {
  return (
    <main className="auth-screen notice-screen">
      <div className="notice-page">
        <BrandMark />
        <h1>Terms of Service</h1>
        <article className="auth-card notice-card terms-text">
          <h2>1. What {PRODUCT_NAME} is</h2>
          <p>{PRODUCT_NAME} is a place for a family to plan its gatherings and keep them afterwards: the dates, who is coming, the photos, and what people said. It is at {APP_ADDRESS}.</p>
          <p>{PRODUCT_NAME} is operated by Paper Goose Co, LLC, doing business as {PRODUCT_NAME} ("we," "us"). These terms are an agreement between you and us. You agree to them by checking the box when you make your account, or by accepting them when we ask you to (section 4). Our Privacy Policy, at {APP_ADDRESS}/privacy, says what we store about you and why.</p>
          <p><strong>{PRODUCT_NAME} is not a backup service.</strong> We say this plainly, as a limit on what you should rely on us for. Keep your photos somewhere else too: on your phone, in your own cloud account, wherever you already keep them. Nothing you put here should be the only copy you have.</p>
          <h2>2. Who can use {PRODUCT_NAME}</h2>
          <p><strong>{PRODUCT_NAME} is for adults. You must be 18 or older to have an account.</strong> We don't check ages. By agreeing to these terms, you tell us you are 18 or older.</p>
          <p><strong>Right now {PRODUCT_NAME} is open by invitation.</strong> You can make an account only if someone has invited you, in one of two ways:</p>
          <ul>
            <li>an emailed invitation to a group or a gathering, sent to your address, that hasn't run out, been withdrawn, or been used; or</li>
            <li>a link to a group that one of its members shared with you, while the link still works. You can make your account, but joining the group still waits for one of the people who run it to say yes.</li>
          </ul>
          <p>If you ask to sign in with any other address, we email it a short note saying {PRODUCT_NAME} is open by invitation, and no account is made.</p>
          <p><strong>Children don't have accounts.</strong> A child can still appear in {PRODUCT_NAME}: in a photo someone adds, or by name when someone answers an invitation and says who they are bringing. Our Privacy Policy says what happens to that information.</p>
          <h2>3. Your account and how you sign in</h2>
          <p>Your email address is how you sign in. We email you a 6-digit code and a link, and you sign in with either one. They work for 15 minutes, and only one of them works, once.</p>
          <p>You can change your email address only by proving you control the new one. We email a link to the new address, which works for one hour, and we tell your old address that a change was asked for. When the change goes through, every other sign-in you have ends.</p>
          <p>You may also add a <strong>passkey</strong>. A passkey is a security option, not an easier one: it uses a key kept on your own device. We store its public half and an identifier for it. We never receive or store your fingerprint, your face, or any other biometric. Those never leave your device.</p>
          <p>A sign-in lasts 90 days and is extended as you keep using it, up to one year from when that sign-in began. After that, you sign in again. Signing out ends it.</p>
          <p>Keep your email secure. Someone who can read your email can sign in as you.</p>
          <h2>4. This agreement, and its versions</h2>
          <p>When you make your account, we record which version of these terms you agreed to, when, and the network address you agreed from. We keep that record, even after you delete your account (section 10), because it is the only evidence of what you agreed to.</p>
          <p>If we change these terms, we will give you reasonable notice before the new version takes effect. Then, the next time you use {PRODUCT_NAME}, we will ask you to read and accept the new version, and record your acceptance the same way. Until you accept it, you can download the photos you can see and delete your account, and nothing else.</p>
          <p><strong>We will not apply a new restriction backwards to what you have already added.</strong> If a limit did not exist when you put something here, we will not invent one later and apply it to that content.</p>
          <h2>5. Groups, gatherings, and the people who run them</h2>
          <p><strong>Groups.</strong> Anyone with an account can start a group, such as a family. The person who starts it is its <strong>admin</strong>. The admin can make other members <strong>co-admins</strong>.</p>
          <ul>
            <li>The admin and co-admins run the group. They can rename it, write its description, invite people by email, make, replace and turn off its link, say yes or no to people asking to join, and remove members.</li>
            <li>Only the admin can make or remove co-admins, open or close the chat's past messages, and hand the group to someone else.</li>
            <li>Every member can see the group, its member list (by the names people chose), and its link, and can share the link.</li>
            <li>You can leave a group at any time. An admin hands the group to someone else first, unless they are its only member.</li>
            <li>A group can't be deleted.</li>
          </ul>
          <p><strong>Gatherings.</strong> Anyone with an account can start a gathering. The person who starts it is its <strong>host</strong>. The host can make <strong>co-hosts</strong> from the people invited to it. On a group's gathering, a co-host must be a member of the group.</p>
          <ul>
            <li>The host and co-hosts run the gathering. They can change it and its dates, invite people, see every answer, take photos down, put photos back from the gathering's bin, and remove messages in its chat.</li>
            <li>Some things are the host's alone: turning photo review on or off and deciding on the photos that wait for it, deleting someone else's photo permanently, and choosing co-hosts.</li>
            <li>A gathering can't be deleted. Its host and co-hosts can remove a date from it.</li>
          </ul>
          <p><strong>A group's gatherings.</strong> Any member of a group can start a gathering in it. Everyone else in the group is then <strong>invited</strong>, unless the person starting it chooses otherwise. Each member can be:</p>
          <ul>
            <li><strong>invited</strong>: they see the gathering, answer, add photos, and read its chat;</li>
            <li><strong>shown the photos only</strong>: they see its photos and nothing else; or</li>
            <li><strong>kept a surprise</strong>: they can't see it at all.</li>
          </ul>
          <p>The people who run the gathering can change a member's place later. A member who has already answered, or is a co-host, stays invited. Someone who joins the group later gets a place on its gatherings still to come: invited, where the whole group is invited, or shown the photos, where people were chosen. They get no place on its past gatherings.</p>
          <p><strong>People from outside a group.</strong> A group's gathering is for the group's members until its host, a co-host, or an admin or co-admin of the group who can see the gathering turns on invitations from outside the group. While that is on, the host and co-hosts can invite other people by email. Someone invited this way is invited to that gathering only, and does not become a member of the group. Members are shown who turned it on. Turning it off takes everyone from outside the group out of the gathering, and stops invitations that haven't been used yet.</p>
          <p><strong>Keeping.</strong> Every group and every gathering has one <strong>keeper</strong>: the account whose space its photos count against (section 8).</p>
          <ul>
            <li>The person who starts a group keeps it, and every gathering in it.</li>
            <li>The person who starts a gathering outside any group keeps that gathering.</li>
            <li>Keeping doesn't move when a group is handed over, or when its keeper leaves it. Keeping can't be handed to someone else.</li>
            <li><strong>Keeping doesn't let anyone see anything.</strong> A keeper sees a gathering only if they are invited to it or shown its photos, like anyone else. So a group's keeper may hold photos from a gathering they can't see — a surprise for them, for instance.</li>
          </ul>
          <h2>6. What you add, and who sees it</h2>
          <p><strong>What you add is yours.</strong> Photos, messages, answers, and anything else you add stay yours, and show your name.</p>
          <p>To run {PRODUCT_NAME}, you give us permission to store what you add, to make the copies of your photos we need (section 8), to show what you add to the people these terms say can see it, and to let those people download your photos (section 9). This permission is only for running {PRODUCT_NAME} for you. It ends when what you added is deleted. A photo someone has already downloaded is outside {PRODUCT_NAME}, and deleting it here doesn't reach their copy.</p>
          <p><strong>It does not extend to anything else.</strong> We do not sell what you add. We do not license it to anyone. We do not use it to train artificial-intelligence models. We do not use it in advertising. If any of that were ever to change, section 4 governs: notice first, and <strong>no new use reaches back to what you have already added</strong> without your agreement.</p>
          <p><strong>Photos.</strong> A photo you add to a gathering is published as soon as it is processed, unless the host has turned on review. Then it waits, seen only by you and the host, until the host publishes it or declines it. Nobody at {PRODUCT_NAME} looks at photos before they are published.</p>
          <p>A published photo, with any caption, tags and file name, can be seen by the gathering's host and co-hosts, everyone invited to it, and, on a group's gathering, the members shown its photos. <strong>Anyone who can see a photo in its gathering can download it at full size</strong> (section 9). Invited people can add photos. People shown the photos only can't.</p>
          <p><strong>Covers.</strong> A group or a gathering can have a cover picture, chosen by the people who run it. Someone invited by email sees it before they accept, and so does someone signed in who opens a group's link. They see the group's description too.</p>
          <ul>
            <li>A cover can be one of the gathering's published photos. A group's cover can be a photo from any of its gatherings, and <strong>everyone in the group sees it, including people who can't see the gathering the photo came from.</strong> A photo stops being a cover when it is taken down or deleted.</li>
            <li>Or they can upload a cover picture. An uploaded cover isn't one of the photos. It stays until one of them changes or removes it, even if the person who uploaded it has deleted their account.</li>
          </ul>
          <p><strong>The chat.</strong> Every group and every gathering has a chat.</p>
          <ul>
            <li>A message in a group's chat can be read by the people who were in the group when it was sent. Someone who joins later reads the chat from when they joined, unless the group's admin has opened its past messages. While they are open, every member can read the whole chat, including messages sent before they were opened. The admin can close them again. A line in the chat says when someone joins, and when past messages are opened or closed. If you leave a group, you can no longer read its chat, and your messages stay in it.</li>
            <li>A message in a gathering's chat can be read by its host, its co-hosts, and everyone invited to it, whenever they were invited, including people invited from outside its group. On a group's gathering, a line in its chat says when it is opened or closed to people outside the group, and only the group's members see that line.</li>
            <li>We store each message with your name and the time you sent it.</li>
            <li>Reactions you leave on a message show your name to everyone who can read the message.</li>
            <li>We keep how far you have read in each chat, to show you what is new. Nobody else sees it.</li>
            <li>While you are writing a message, the others in that chat can see that you are typing. Nothing about that is kept.</li>
          </ul>
          <p><strong>Answers to invitations.</strong> For each date of a gathering you are invited to, you can answer Going, Maybe, or Can't make it, give a time you expect to arrive, and name anyone you are bringing. The host or a co-host chooses who sees the answers: everyone invited, only the people going, or only the host and co-hosts. The host and co-hosts always see every answer, and you always see your own. Where only the people going see the answers, the names of the people someone is bringing are shown to the host and co-hosts alone. An answer can't be deleted, but you can change yours to Can't make it and take off anyone you said you were bringing. If the host or a co-host removes a date, the answers to it are deleted.</p>
          <p><strong>Ownership is not an exclusive right to delete.</strong> The people who run a group or gathering can take down what you add to it (section 7). This is how group administration works everywhere else.</p>
          <h2>7. Taking things down and deleting them</h2>
          <p><strong>Your own photos.</strong> In any gathering you can still see, you can send a photo you added to your bin, or delete it permanently at once.</p>
          <ul>
            <li>Your bin is yours alone. For 30 days you can put a photo back or delete it permanently. After 30 days, it is deleted.</li>
            <li>If you can no longer see a gathering, the photos you added stay in it. Ask its host if you'd like them removed.</li>
          </ul>
          <p><strong>Photos taken down by the people who run a gathering.</strong> The host or a co-host can take a published photo down, and the host can decline one waiting for review. Either way it goes to the gathering's bin.</p>
          <ul>
            <li>Only the host and co-hosts see the gathering's bin. The person who added the photo no longer sees it.</li>
            <li>For 30 days the host or a co-host can put it back. After 30 days, it is deleted.</li>
            <li>The host can also delete someone else's photo permanently, at once. A co-host can't.</li>
          </ul>
          <p><strong>What deleting a photo does.</strong> Every copy of the photo is deleted from storage, and so are its caption, tags and file name. All that stays is a bare record that a photo was added and deleted, by whom, to which gathering, and when. Nobody can see it through {PRODUCT_NAME}.</p>
          <p><strong>Messages.</strong> You can delete your own messages, and the people who run a group or gathering can remove other people's messages in it. A deleted or removed message leaves the chat at once, and its reactions are deleted. The people who run that group or gathering can still see it for 30 days. Then it is deleted for good.</p>
          <p><strong>Groups and gatherings</strong> can't be deleted (section 5).</p>
          <h2>8. Space for photos</h2>
          <p><strong>Photos count against the keeper's space</strong> (section 5). Each photo counts as one, whatever its size. A photo in a bin still counts until it is deleted.</p>
          <p><strong>Every account has the same free space.</strong> When a keeper's space is full, new photos can't be added to what they keep until room is made. Nothing already there is deleted. A keeper adding a photo is told how many photos their space can hold and how much room is left; anyone else is told only that the space is full.</p>
          <p><strong>We may change how much free space accounts get.</strong> A change applies to new photos only. If what someone keeps is over a new limit, nothing is deleted; new photos just can't be added.</p>
          <p><strong>{PRODUCT_NAME} has no paid plans right now.</strong> If we offer them later, it will be under a new version of these terms (section 4).</p>
          <p><strong>What {PRODUCT_NAME} takes.</strong> Photos only: JPEG, PNG, WebP, and HEIC, up to 25 MB each. It doesn't take video. A photo that can't be processed is not kept; the person who added it is told why, and can remove the notice.</p>
          <p><strong>How we keep a photo.</strong> We make three copies of each photo, at different sizes, and delete the file you uploaded. Location and other camera details are removed from every copy. Two copies, a small one and a screen-sized one, are what {PRODUCT_NAME} shows. The third is a print-size copy, which {PRODUCT_NAME} never shows on screen: it is the copy you get when you download a photo (section 9). We keep it in slower, cheaper storage from the start. <strong>We also keep a backup of the print-size copy</strong>, in separate storage that {PRODUCT_NAME} never shows, only so that we can put photos back if something goes wrong on our side. When a photo is deleted, its backup is deleted with it, and {PRODUCT_NAME} is still not a backup service for you (section 1).</p>
          <h2>9. Downloading photos, and changes to {PRODUCT_NAME}</h2>
          <p><strong>Downloading photos.</strong> You can download any photo you can see in its gathering, at full size, from the photo viewer. You can also choose several of a gathering's photos, or all of them, and download those. A downloaded photo has no location or other camera details, because no copy we keep has them. Once downloaded, it is outside {PRODUCT_NAME}: deleting the photo here doesn't reach the downloaded copy. Only photos can be downloaded; messages, answers and the rest stay in {PRODUCT_NAME}.</p>
          <p><strong>We may change, limit, or stop offering {PRODUCT_NAME} or any part of it, including its free space.</strong> If we make a change that takes away something you use, or stop offering something, we will give you reasonable notice first, and a chance to download the photos you can see. If we ever shut {PRODUCT_NAME} down entirely, we will tell you <strong>at least 90 days</strong> before it closes, and you can download the photos you can see until then.</p>
          <h2>10. Deleting your account</h2>
          <p>You can delete your account at any time from Settings. Before you do, read what it does, because it is not what most services mean by the word.</p>
          <p><strong>Before anything happens</strong>, we tell you that your photos will stay in their gatherings and that you can download any you want first, and we email you a link, which works once, for one hour. Your account is deleted only when you open that link and confirm there.</p>
          <p><strong>Deleting your account removes who you are. It does not remove what you added to groups and gatherings.</strong></p>
          <ul>
            <li>Your email address is erased. Your name is replaced with "a former member." Your timezone is erased.</li>
            <li><strong>Deleted outright:</strong> every sign-in on every device, every sign-in code and link for your address, any pending change of your email address, any other link to delete your account, every passkey you hold, your reactions, how far you had read in each chat, your devices' addresses for alerts, and your alert choices.</li>
            <li><strong>What you added stays where it is</strong>, under "a former member": your photos, your messages, your answers (with the names of anyone you said you were bringing), and any cover you uploaded. You no longer appear in any group's member list. If you'd rather some of it went, delete your photos and messages first, and change your answers. Copies other people have already downloaded are outside {PRODUCT_NAME}, and deleting your account doesn't reach them.</li>
            <li><strong>A group you were admin of</strong> passes to its longest-serving co-admin, or has no admin if it has none. <strong>A gathering you hosted</strong> has no host from then on; its co-hosts go on running it.</li>
            <li><strong>Anything you kept is kept by nobody.</strong> Everything in it stays, but nobody can add new photos to it.</li>
            <li>We keep the record of which versions of these terms you accepted, when, and from what network address, as the only evidence of what was agreed. We also keep a bare internal record that your account existed, holding no name and no address, because what you left behind points at it.</li>
          </ul>
          <p><strong>This cannot be undone.</strong> Our database keeps no copy of your email address and no hash of it, except in an invitation someone sent to your address, which keeps it until the invitation has run out, seven days after it was sent, and been cleared (our Privacy Policy says when). Our hosting provider's backups of the database, kept for up to 7 days, still hold it until they run out (our Privacy Policy, section 5). If you are invited again and sign up with the same address, that makes a new account with none of your history.</p>
          <p>We tell you all of this before you confirm, because claiming to delete something we don't delete would be the real problem here.</p>
          <h2>11. Acceptable use</h2>
          <p>Don't use {PRODUCT_NAME} to add anything you have no right to share, to harass anyone, to pretend to be someone else, to break the law, or to attack the service. Think before you add a photo of a child, or name one.</p>
          <h2>12. Service availability and liability</h2>
          <p>{PRODUCT_NAME} is provided <strong>as is</strong> and <strong>as available</strong>. We do not promise that it will always be available, that it will be free of errors, or that nothing you add will ever be lost. We disclaim all implied warranties to the extent the law allows, including merchantability, fitness for a particular purpose, and non-infringement.</p>
          <p>Alerts can arrive late, or not at all. Don't rely on one for anything that matters.</p>
          <p>To the fullest extent the law allows, our total liability arising out of or relating to {PRODUCT_NAME} is limited to the greater of the amount you paid us in the 12 months before the claim arose, or US$100, and we are not liable for indirect, incidental, special, consequential, exemplary, or punitive damages, or for lost data or lost profits.</p>
          <p>Some places do not allow some of these exclusions. Where that is so, they do not apply to you.</p>
          <p><strong>What {PRODUCT_NAME} does not do:</strong></p>
          <ul>
            <li>We hold no medical information about anyone, and we never ask for any.</li>
            <li>We do not run background checks or decide whether anyone is suitable to look after children.</li>
            <li>Nobody at {PRODUCT_NAME} reads messages or looks at photos before they appear. What people say in a chat is their own; the people who run a group or gathering decide what to take down.</li>
            <li>A conversation that happens outside {PRODUCT_NAME}, by phone or email, is between the people having it.</li>
          </ul>
          <p><strong>Nothing in {PRODUCT_NAME} is a safety guarantee, a legal-compliance service, or a substitute for your own judgement and supervision.</strong></p>
          <h2>13. Disputes and governing law</h2>
          <p>The laws of the State of Washington govern these terms, and any dispute about them or about {PRODUCT_NAME}, without regard to its rules on conflicts of law. Any such dispute goes to the state or federal courts in Snohomish County, Washington, and you and we agree to their jurisdiction.</p>
          <p>Before taking a dispute to court, please write to us at <a href={`mailto:${SUPPORT_EMAIL}`}>{SUPPORT_EMAIL}</a> and give us 30 days to try to resolve it.</p>
          <h2>14. Contact</h2>
          <p>Questions about these terms or your account: <a href={`mailto:${SUPPORT_EMAIL}`}>{SUPPORT_EMAIL}</a>. Questions about your data: <a href={`mailto:${PRIVACY_EMAIL}`}>{PRIVACY_EMAIL}</a>.</p>
          <p>4920 Evergreen Way # 1016, Everett, WA 98203-2827</p>
          <hr />
          <p className="terms-effective"><strong>Effective:</strong> {TERMS_EFFECTIVE} · <strong>Version:</strong> 12</p>
        </article>
        <Link to="/">Back to sign-in</Link>
      </div>
    </main>
  )
}
