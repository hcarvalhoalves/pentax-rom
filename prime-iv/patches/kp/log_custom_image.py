"""Turn the KP's Flat Custom Image into a Log look (stills, live view, movie).

Firmware: KP v1.31 (fwdc232b.bin). The KP twin of k1/log_custom_image.py (see it
for the design): the same Log curve and identity matrix at KP addresses.

    ./patch.py kp_v131.zip log_custom_image
    ./patch.py kp_v131.zip seasonal_custom_image log_custom_image   (either order)

Flat is CI type 10 here too (stock on the KP; the Custom Image screen shows
contrast -4). FUN_4032D510 (the K-1 II's FUN_40232D10) has no look branch on
a stock KP: with dev +0xD4 == 0 its beq at 0x4032D560 goes to the plain copy
at 0x4032D6F8 (seasonal_custom_image puts its Gold test on that beq and sends
the other looks on to 0x4032D6F8). The patch takes that first word,
`ldr r0, [r5, #0xc40]`, for a branch to a stub (log_custom_image.s, assembled
into log_custom_image.hex): type 10 copies the Log curve
into R / G / B / Y (r9 r8 r7 r6) with memcpy 0x40748D9C and leaves as the
Gold port does (+0xC1A = 1, +0xC40 = 0, then the KP's common tail 0x4032D768,
whose dev +0xE9 test fills R / G / B with 0x1000 as for any look); any other
type re-executes the word and returns. Flat's look matrix (its descriptor
0x41055F88 +4) is 0x40B7668E, the K-1 II's Flat matrix; it becomes the
identity. Cave: the zero run of image B at 0x40F80000, past
seasonal_custom_image's data (which ends below 0x40F71000).

Label (FACT): Flat's 20-language block is 0x40F3E784, pointed to by the
{key, block} entries of the Custom Image screen (0x40A64A34, key 10), the
control panel (0x40A68C2C, movie 0x40A6A33C, index 8) and RAW development
(0x40A84B74, key 10); it reads "V. LOG" as on the K-1 II. seasonal_custom_image copies
those lists, Flat's entry still pointing at the block, so both patches'
labels show in either order. Icon and maker note (ImageTone 11) stay Flat's:
the KP's Icon.bin has no LOG icon (the K-1 II patch reuses its GPS log's) and
a new one would replace Icon.bin, as seasonal_custom_image does; see
k1/log_custom_image.py for the maker-note reasons.
"""
from pathlib import Path

from common.log_curve import VA, b_, blobs

NAME = "log-custom-image"
MODEL = b"PENTAX KP"
DESCRIPTION = "Flat Custom Image -> a Log tone curve with a neutral matrix (KP)"

SITE = 0x4032D6F8            # FUN_4032D510: the plain path's first word
CAVE = 0x40F80000
TABLE = CAVE + 0x80
LABEL = 0x40F3E784          # Flat's 20-language label block ("Flat", "Flad", ...)
FLAT_MATRIX = 0x40B7668E
EDITS = {SITE - VA: (0xE5950C40, b_(SITE, CAVE))}

# the assembled stub (armasm.py kp/log_custom_image.s > kp/log_custom_image.hex)
CODE_HEX = Path(__file__).with_suffix(".hex").read_text().strip()


def build(factory):
    return blobs(factory, CODE_HEX, CAVE, TABLE, FLAT_MATRIX, LABEL), {}
