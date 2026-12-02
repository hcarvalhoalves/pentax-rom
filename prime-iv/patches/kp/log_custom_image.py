"""Turn the KP's Flat Custom Image into a Log look (stills, live view, movie).

Firmware: KP v1.31 (fwdc232b.bin). The KP twin of k1/log_custom_image.py (see it
for the design): the same Log curve and identity matrix at KP addresses.

    ./patch.py kp_v131.zip log_custom_image
    ./patch.py kp_v131.zip custom_image_k1 log_custom_image   (either order)

Flat is CI type 10 here too (stock on the KP; the Custom Image screen shows
contrast -4). FUN_4032D510 (the K-1 II's FUN_40232D10) has no look branch on
a stock KP: with dev +0xD4 == 0 its beq at 0x4032D560 goes to the plain copy
at 0x4032D6F8 (custom_image_k1 puts its Gold test on that beq and sends
the other looks on to 0x4032D6F8). The patch takes that first word,
`ldr r0, [r5, #0xc40]`, for a branch to a stub (log_custom_image.s, assembled
into log_custom_image.hex): type 10 copies the Log curve
into R / G / B / Y (r9 r8 r7 r6) with memcpy 0x40748D9C and leaves as the
Gold port does (+0xC1A = 1, +0xC40 = 0, then the KP's common tail 0x4032D768,
whose dev +0xE9 test fills R / G / B with 0x1000 as for any look); any other
type re-executes the word and returns. Flat's look matrix (its descriptor
0x41055F88 +4) is 0x40B7668E, the K-1 II's Flat matrix; it becomes the
identity. Cave: the zero run of image B at 0x40F80000, past
custom_image_k1's data (which ends below 0x40F71000).

Flat's controls: as on the K-1 II (see k1/log_custom_image.py), the patch
hides contrast, high/low key and highlight / shadow contrast for Flat (code
10, CI type 10) on the three screens that offer them, at KP addresses:
- parameter screen: RestrictionArrangeParameter 0x4076FFBC (bytes +0x52
  saturation, +0x53 filter, +0x54 hue, +0x55..+0x57 toning, +0x58 key,
  +0x59 contrast, +0x5A highlight / shadow, +0x5B sharpness, +0x5D Cross
  Processing); code 10's jump-table entry at 0x40770034 (the plain looks'
  0x4077003C) goes to a stub setting saturation, hue and sharpness only
  (custom_image_k1 hooks the same table's default word, 0x40770008);
- look screen summary: 0x4076C784, `mov r1, r9` at 0x4076C850 becomes a bl
  to a stub clearing r9 / r7 / r6 (key / contrast / highlight-shadow) for
  code 10;
- RAW development's Parameter Adj.: 0x40879AD8, keyed by CI type (+0x61
  saturation, +0x62 hue, +0x63 key, +0x64 contrast with its highlight /
  shadow, +0x65 sharpness); type 10's jump-table entry at 0x40879B20 goes
  to a stub setting saturation, hue and sharpness (custom_image_k1 hooks
  this function's `cmp r2, #12` at 0x40879AEC);
- RAW development's look screen summary: 0x4087F0C4, `mov r1, r9` at
  0x4087F198 becomes a bl to a stub clearing r9 / r8 / r5 for type 10
  (custom_image_k1 hooks 0x4087F118 in the same function).
"""
from pathlib import Path

from common.log_curve import VA, b_, blobs

NAME = "log-custom-image"
MODEL = b"PENTAX KP"
DESCRIPTION = "Flat Custom Image -> a Log tone curve with a neutral matrix (KP)"

SITE = 0x4032D6F8            # FUN_4032D510: the plain path's first word
CAVE = 0x40F80000
TABLE = CAVE + 0x100
FLAT_MATRIX = 0x40B7668E
EDIT_SCREEN = 0x40770034     # 0x4076FFBC's jump table, code 10: b 0x4077003C
SUMMARY = 0x4076C850         # 0x4076C784: >mov r1, r9<; bl (key item)
RAW_DEV = 0x40879B20         # 0x40879AD8's jump table, CI type 10: b 0x40879B28
RAW_SUMMARY = 0x4087F198     # 0x4087F0C4: >mov r1, r9<; bl (key item)
EDITS = {                    # each to the .s entry table at CAVE + 4 * i
    SITE - VA: (0xE5950C40, b_(SITE, CAVE)),
    EDIT_SCREEN - VA: (0xEA000000, b_(EDIT_SCREEN, CAVE + 4)),
    SUMMARY - VA: (0xE1A01009, b_(SUMMARY, CAVE + 8, link=1)),
    RAW_DEV - VA: (0xEA000000, b_(RAW_DEV, CAVE + 12)),
    RAW_SUMMARY - VA: (0xE1A01009, b_(RAW_SUMMARY, CAVE + 16, link=1)),
}

# the assembled stub (armasm.py kp/log_custom_image.s > kp/log_custom_image.hex)
CODE_HEX = Path(__file__).with_suffix(".hex").read_text().strip()


def build(factory):
    return blobs(factory, CODE_HEX, CAVE, TABLE, FLAT_MATRIX), {}
