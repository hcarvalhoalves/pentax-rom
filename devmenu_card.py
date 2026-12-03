#!/usr/bin/env python3
"""Put the Development Menu files on a mounted SD card (PRIME IV: K-1 Mark II
and KP).

    devmenu_card.py CARD_DIR

CARD_DIR is the card's mounted root (e.g. /Volumes/K-1 or /Volumes/KP). Only
copies files: no formatting. One card serves both bodies: each reads only its
own mode-set file, C:\\<model id>.<project>, holding [OPEN_DEBUG_MENU]; both
read DEVELOP.MOD, which must be exactly these 10 bytes. Then, camera off: insert
the card, leave the card door OPEN and power on (MENU is not needed). With the
door closed the camera boots normally. The mechanism and every page:
prime-iv/firmware/ARCHITECTURE.md, "Debug menu (Development Menu)".
"""
import os
import sys

FILES = {
    "00078400.597": b"[OPEN_DEBUG_MENU]\n",    # K-1 Mark II (78400 = 0x13240, project 597)
    "00078380.581": b"[OPEN_DEBUG_MENU]\n",    # KP (78380 = 0x1322C, project 581)
    "DEVELOP.MOD": bytes.fromhex("07012C1F10031E16052D"),   # no LF: 11 bytes is refused
}


def main():
    if len(sys.argv) != 2 or not os.path.isdir(sys.argv[1]):
        sys.exit(__doc__.split("\n\n")[1].strip() + "\n(CARD_DIR must be the card's mounted root)")
    card = sys.argv[1]
    for name, data in FILES.items():
        path = os.path.join(card, name)
        with open(path, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        assert open(path, "rb").read() == data
        try:                                   # macOS's AppleDouble twin on FAT
            os.remove(os.path.join(card, "._" + name))
        except FileNotFoundError:
            pass
        print("wrote %s (%d bytes)" % (path, len(data)))
    print("Eject the card; camera off, insert it, leave the card door OPEN, power on.\n"
          "Look only: SD=>CAMERA, ERASE, CLEAR, REGION CODE, LENS and RELEASE AGING items\n"
          "write factory data, the lens or the NAND (see ARCHITECTURE.md, Debug menu).")


if __name__ == "__main__":
    main()
