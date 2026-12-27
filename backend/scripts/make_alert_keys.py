"""Make a deploy's own alert keys (CK-119; the alerts record §6).

    python scripts/make_alert_keys.py

Run on your own machine, once for each deploy: the dev deploy and production
never share a pair. It prints the PUBLIC key, which goes into both services of
that deploy as ALERTS_PUBLIC_KEY, and puts the PRIVATE key on the CLIPBOARD
without printing it, to be pasted into that deploy's WORKER alone as
ALERTS_PRIVATE_KEY. It is written to no file, sent nowhere, and forgotten when
the script ends: when you have pasted it, press Enter and the clipboard is
emptied.

A NEW PAIR ENDS EVERY DEVICE'S ALERTS on that deploy: an address is made for
one public key, so each person's app asks its browser again the next time it
opens. Make one only when a private key may have been seen.

It reads no settings and no database, and needs no network.
"""

import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.services.push import new_pair  # noqa: E402


def _clipboard(text: str) -> bool:
    """Through standard input, so the key is in no command line."""
    for command in (["clip"], ["pbcopy"], ["wl-copy"], ["xclip", "-selection", "clipboard"]):
        try:
            subprocess.run(command, input=text.encode("ascii"), check=True, timeout=10, capture_output=True)
            return True
        except (OSError, subprocess.SubprocessError):
            continue
    return False


def main() -> int:
    public, private = new_pair()
    print("The PUBLIC key. Set it as ALERTS_PUBLIC_KEY on this deploy's API and on its worker:")
    print()
    print(public)
    print()
    if not _clipboard(private):
        print("FAIL: this machine's clipboard could not be reached, so the private key was thrown away.")
        print("Nothing was made. Do not use the public key above.")
        return 1
    print("The PRIVATE key is on your clipboard and is not shown here.")
    print("Paste it as ALERTS_PRIVATE_KEY into this deploy's WORKER, and nowhere else.")
    try:
        input("When you have pasted it and saved, press Enter to empty the clipboard. ")
    finally:
        _clipboard(" ")
    print("Done. The clipboard no longer holds it.")
    print("If Windows keeps your clipboard's history (Windows key + V), clear it there too.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
