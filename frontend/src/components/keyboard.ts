// Whether this device has a mouse and a keyboard, as far as a page can tell:
// where Enter sends a message (CK-103), and where the box takes focus after an
// emoji (CK-117). On a phone taking focus would bring its keyboard up.
const KEYBOARD = '(hover: hover) and (pointer: fine)'

export function hasKeyboard(): boolean {
  return typeof window.matchMedia === 'function' && window.matchMedia(KEYBOARD).matches
}
