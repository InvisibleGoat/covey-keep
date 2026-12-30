import type { ReactNode } from 'react'

// The frame's icons (CK-82): the design chat's hand-drawn inline SVGs, path
// for path from the mockup (handoff §7) — a 24-unit view box, a 1.8 stroke
// (2 for the menu and the chevron), round caps and joins, drawn in
// `currentColor`. Every one is decorative: `aria-hidden`, beside words that
// name what it marks, or inside a control whose label does. No icon set is
// added.

export type IconName =
  | 'groups'
  | 'gatherings'
  | 'you'
  | 'menu'
  | 'gear'
  | 'plan'
  | 'signOut'
  | 'chevron'
  | 'plus'
  | 'back'
  | 'addpic'
  | 'prev'
  | 'next'
  | 'expand'
  | 'shrink'
  | 'zoomIn'
  | 'zoomOut'
  | 'home'
  | 'photos'
  | 'calendar'
  | 'cards'
  | 'chat'
  | 'send'
  | 'smile'
  | 'down'
  | 'download'
  | 'bell'
  | 'bellOff'
  | 'share'
  | 'addToHome'
  | 'dots'
  | 'pageMenu'
  | 'dotsUp'

const ICONS: Record<IconName, { paths: ReactNode; width?: number }> = {
  groups: {
    paths: (
      <>
        <circle cx="9" cy="8" r="3.2" />
        <path d="M3.5 19c.6-3.2 2.8-5 5.5-5s4.9 1.8 5.5 5" />
        <circle cx="17" cy="9" r="2.6" />
        <path d="M15.6 14.3c2.3.1 4.2 1.7 4.9 4.7" />
      </>
    ),
  },
  gatherings: {
    paths: (
      <>
        <rect x="3.5" y="5" width="17" height="15" rx="3" />
        <path d="M3.5 10h17M8 3v4M16 3v4" />
        <path d="M8 14h3" />
      </>
    ),
  },
  you: {
    paths: (
      <>
        <circle cx="12" cy="8.5" r="3.6" />
        <path d="M5 20c.9-3.7 3.8-5.8 7-5.8s6.1 2.1 7 5.8" />
      </>
    ),
  },
  menu: { paths: <path d="M4 7h16M4 12h16M4 17h16" />, width: 2 },
  gear: {
    paths: (
      <>
        <circle cx="12" cy="12" r="3" />
        <path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z" />
      </>
    ),
  },
  plan: {
    paths: (
      <>
        <rect x="3" y="5.5" width="18" height="13" rx="2.5" />
        <path d="M3 10h18M7 15h4" />
      </>
    ),
  },
  signOut: {
    paths: (
      <>
        <path d="M14 4h4a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-4" />
        <path d="M10 16l-4-4 4-4M6 12h10" />
      </>
    ),
  },
  chevron: { paths: <path d="M9 5l7 7-7 7" />, width: 2 },
  // The list pages' New group and New gathering (CK-85; the mockup's `plus`).
  plus: { paths: <path d="M12 5v14M5 12h14" />, width: 2 },
  // The People page's crumb back to its group (CK-86; the mockup's `back`).
  back: { paths: <path d="M15 5l-7 7 7 7" />, width: 2 },
  // The chat and its Send (CK-103; the mockup's `chat` and `send`).
  chat: { paths: <path d="M5 5h14a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2h-8l-4 3v-3H5a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2z" /> },
  send: {
    paths: (
      <>
        <path d="M4 12l16-8-6 16-2.5-6.5z" />
        <path d="M11.5 13.5L20 4" />
      </>
    ),
    width: 2,
  },
  // A message's React and the button to the newest (CK-105; the look's
  // `smile` and `down`).
  smile: {
    paths: (
      <>
        <circle cx="12" cy="12" r="8.5" />
        <path d="M8.5 14c.9 1.3 2.1 2 3.5 2s2.6-.7 3.5-2" />
        <circle cx="9.2" cy="10" r=".7" fill="currentColor" />
        <circle cx="14.8" cy="10" r=".7" fill="currentColor" />
      </>
    ),
  },
  down: { paths: <path d="M6 9l6 6 6-6" />, width: 2 },
  // A chat's alerts, and muted (CK-119).
  bell: {
    paths: (
      <>
        <path d="M6.5 10a5.5 5.5 0 0 1 11 0c0 4.5 1.5 6 2 6.7h-15c.5-.7 2-2.2 2-6.7Z" />
        <path d="M10 19.5a2.2 2.2 0 0 0 4 0" />
      </>
    ),
  },
  bellOff: {
    paths: (
      <>
        <path d="M9 5.4a5.5 5.5 0 0 1 8.5 4.6c0 2.2.4 3.7.8 4.7M14.5 16.7h-10c.5-.7 2-2.2 2-6.7 0-.6.1-1.2.3-1.7" />
        <path d="M10 19.5a2.2 2.2 0 0 0 4 0M4.5 4l15.5 16" />
      </>
    ),
  },
  // A gathering page's Add photos (CK-87; the mockup's `addpic`).
  addpic: {
    paths: (
      <>
        <rect x="3" y="5" width="15" height="14" rx="3" />
        <circle cx="8.5" cy="10" r="1.6" />
        <path d="M4 17l4.5-4 3 2.5 2.5-2 4 3.5" />
        <path d="M19.5 3v5M17 5.5h5" />
      </>
    ),
  },
  // The photo viewer (CK-88; the mockup's `prev`, `next`, `expand`,
  // `shrink`, `zoomIn` and `zoomOut`): the arrows, Full screen and Leave full
  // screen, and the zoom button in full screen.
  prev: { paths: <path d="M15 5l-7 7 7 7" />, width: 2 },
  next: { paths: <path d="M9 5l7 7-7 7" />, width: 2 },
  expand: { paths: <path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5" />, width: 2 },
  shrink: { paths: <path d="M9 4v5H4M15 4v5h5M9 20v-5H4M15 20v-5h5" />, width: 2 },
  // Download (CK-110): an arrow down onto a tray, for the viewer's bar.
  download: { paths: <path d="M12 4v11M7.5 10.5L12 15l4.5-4.5M5 19h14" />, width: 2 },
  zoomIn: {
    paths: (
      <>
        <circle cx="10.5" cy="10.5" r="6.5" />
        <path d="M20 20l-4.8-4.8M10.5 7.5v6M7.5 10.5h6" />
      </>
    ),
    width: 2,
  },
  zoomOut: {
    paths: (
      <>
        <circle cx="10.5" cy="10.5" r="6.5" />
        <path d="M20 20l-4.8-4.8M7.5 10.5h6" />
      </>
    ),
    width: 2,
  },
  // A group's panel rows (CK-89; the mockup's `home` and `photos`).
  home: {
    paths: (
      <>
        <path d="M4 11l8-6.5L20 11" />
        <path d="M6 9.5V19a1 1 0 0 0 1 1h3.5v-5h3v5H17a1 1 0 0 0 1-1V9.5" />
      </>
    ),
  },
  photos: {
    paths: (
      <>
        <rect x="3" y="4.5" width="18" height="15" rx="3" />
        <circle cx="9" cy="10" r="1.8" />
        <path d="M4 17l5-4.5 3.5 3 3-2.5 4.5 4" />
      </>
    ),
  },
  // The calendar (CK-91; the mockup's `cal`): the Calendar tab and row, the
  // group's Calendar button and row, and the switch's Calendar.
  calendar: {
    paths: (
      <>
        <rect x="3.5" y="5" width="17" height="15" rx="3" />
        <path d="M3.5 10h17M8 3v4M16 3v4" />
        <circle cx="8.5" cy="14.5" r=".6" />
        <circle cx="12" cy="14.5" r=".6" />
        <circle cx="15.5" cy="14.5" r=".6" />
      </>
    ),
  },
  // The three marks an iPhone and an iPad draw on the buttons the Home Screen
  // steps name: Share, Add to Home Screen, and the three dots Share can be behind.
  share: {
    paths: (
      <>
        <path d="M12 15V3.5M8.2 7 12 3.2 15.8 7" />
        <path d="M8.5 10.5H7a2 2 0 0 0-2 2V19a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-6.5a2 2 0 0 0-2-2h-1.5" />
      </>
    ),
  },
  addToHome: {
    paths: (
      <>
        <rect x="4" y="4" width="16" height="16" rx="4" />
        <path d="M12 8.5v7M8.5 12h7" />
      </>
    ),
  },
  dots: { paths: <path d="M5.5 12h.01M12 12h.01M18.5 12h.01" />, width: 3 },
  // Two more the detailed steps name: Safari's three short lines, and Chrome's
  // three dots on an Android phone, one above the other.
  pageMenu: { paths: <path d="M4 7h16M4 12h16M4 17h9" />, width: 2 },
  dotsUp: { paths: <path d="M12 5.5h.01M12 12h.01M12 18.5h.01" />, width: 3 },
  // The switch's Cards (CK-91; the mockup's `cards`).
  cards: {
    paths: (
      <>
        <rect x="3.5" y="4" width="7.5" height="7.5" rx="2" />
        <rect x="13" y="4" width="7.5" height="7.5" rx="2" />
        <rect x="3.5" y="13.5" width="7.5" height="7.5" rx="2" />
        <rect x="13" y="13.5" width="7.5" height="7.5" rx="2" />
      </>
    ),
  },
}

export function Icon({ name, className = 'ico' }: { name: IconName; className?: string }) {
  const icon = ICONS[name]
  return (
    <svg
      className={className}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={icon.width ?? 1.8}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
    >
      {icon.paths}
    </svg>
  )
}

// The Like mark (CK-105; the mockup's LIKE_FILL, defined once): filled, in
// `currentColor`. Decorative beside a name that says it, or an image named
// Like where it stands alone.
export function LikeMark({ label }: { label?: string }) {
  const named = label === undefined ? { 'aria-hidden': true as const } : { role: 'img', 'aria-label': label }
  return (
    <svg className="ck-like" viewBox="0 0 24 24" focusable="false" {...named}>
      <path
        fill="currentColor"
        d="M12 21C6.2 17 3.4 13.8 3.4 10.6 3.4 8.2 5.2 6.4 7.5 6.4 9.3 6.4 10.9 7.4 12 9 13.1 7.4 14.7 6.4 16.5 6.4 18.8 6.4 20.6 8.2 20.6 10.6 20.6 13.8 17.8 17 12 21Z"
      />
      <path d="M12 8.6C11.4 5.6 12.6 3.4 15 3.1" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
      <circle cx="15.9" cy="3.3" r="1.9" fill="currentColor" />
    </svg>
  )
}
