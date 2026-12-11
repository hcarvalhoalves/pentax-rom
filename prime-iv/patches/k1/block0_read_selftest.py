"""Emulator proof for block0_read (K-1 II): drive the vendor command, print it.

Apply together with block0_read:

    ./patch.py k1II_v251.zip block0_read block0_read_selftest

The emulator models no USB device (TODO.md), so this patch drives the real
vendor dispatcher directly (as a host 0xF0 Send Command would) and prints the
returned bytes to the console UART. It splices FUN_406affc0 ("New Mode Id %d",
reached after boot), runs once, and for pages 0/1/2 calls
FUN_406e6910(dispatcher, 6, 0, cameraCmd) and prints `B0SELFTEST ...` lines
(status, word count, an additive sum of the 512 result words, the first 8
words). test_block0_read.py boots the patched NAND and checks those against
nandfw.py's block 0. See block0_read_selftest.s.

Verification only: do not flash a body with this patch.

Cave: the image-B zero run at 0x40FB0000, clear of block0_read's 0x40FA0000.
"""
from pathlib import Path

from common.log_curve import VA, b_

NAME = "block0-read-selftest"
MODEL = b"PENTAX K-1 Mark II"
DESCRIPTION = "Emulator-only proof for block0_read: drive group 0x06 and dump block 0 to the console"

SITE = 0x406AFFC0           # FUN_406affc0: push {r0,r1,r4-r11,lr}, the "New Mode Id" logger prologue
CAVE = 0x40F44000

CODE_HEX = Path(__file__).with_suffix(".hex").read_text().strip()

# replace the prologue `push {r0,r1,r4-r11,lr}` (e92d4ff3) with `b CAVE`
EDITS = {SITE - VA: (0xE92D4FF3, b_(SITE, CAVE))}


def build(factory):
    code = bytes.fromhex(CODE_HEX)
    o = CAVE - VA
    return {o: (bytes(factory.flat[o:o + len(code)]), code)}, {}
