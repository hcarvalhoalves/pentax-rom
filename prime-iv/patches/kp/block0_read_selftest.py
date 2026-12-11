"""Emulator proof for kp/block0_read (KP 1.31): drive the vendor command, print it.

Apply together with block0_read:

    ./patch.py kp_v131.zip block0_read block0_read_selftest

The KP twin of k1/block0_read_selftest. With no USB device model (TODO.md) and no
clean mode-logger prologue to splice, the EDIT replaces one mid-function
instruction -- the `add r2, pc, #..` at 0x404ce4d8 that loads "New Mode Id %d"
before the mode-change printf -- with a branch; the detour saves all registers,
drives group 0x06 pages 0/1/2 (FUN_406e6910 0x409c2608) and prints `B0SELFTEST ...`
lines, restores, reproduces the ADR (r2 = 0x404ce718) and returns.
test_block0_read.py checks the lines against block 0 of the booted NAND.
Verification only.

Cave: the image-B zero run at 0x40F84000, clear of block0_read's 0x40F82000.
"""
from pathlib import Path

from common.log_curve import VA, b_

NAME = "block0-read-selftest"
MODEL = b"PENTAX KP"
DESCRIPTION = "Emulator-only proof for block0_read: drive group 0x06 and dump block 0 to the console"

SITE = 0x404CE4D8           # `add r2, pc, #..` loading "New Mode Id %d" (e28f2f8e), per mode change
CAVE = 0x40F84000

CODE_HEX = Path(__file__).with_suffix(".hex").read_text().strip()

# replace the ADR `add r2, pc, #0x238` (e28f2f8e) with `b CAVE`
EDITS = {SITE - VA: (0xE28F2F8E, b_(SITE, CAVE))}


def build(factory):
    code = bytes.fromhex(CODE_HEX)
    o = CAVE - VA
    return {o: (bytes(factory.flat[o:o + len(code)]), code)}, {}
