"""Turn the KP's Flat Custom Image into a Log look (stills, live view, movie).

Firmware: KP v1.31 (fwdc232b.bin). The KP twin of log_custom_image.py (see it
for the design): the same Log curve and identity matrix at KP addresses.

    ./patch.py kp_v131.zip log_custom_image_kp
    ./patch.py kp_v131.zip kp_custom_image_k1 log_custom_image_kp   (either order)

Flat is CI type 10 here too (stock on the KP; the Custom Image screen shows
contrast -4). FUN_4032D510 (the K-1 II's FUN_40232D10) has no look branch on
a stock KP: with dev +0xD4 == 0 its beq at 0x4032D560 goes to the plain copy
at 0x4032D6F8 (kp_custom_image_k1 puts its Gold test on that beq and sends
the other looks on to 0x4032D6F8). The patch takes that first word,
`ldr r0, [r5, #0xc40]`, for a branch to a stub: type 10 copies the Log curve
into R / G / B / Y (r9 r8 r7 r6) with memcpy 0x40748D9C and leaves as the
Gold port does (+0xC1A = 1, +0xC40 = 0, then the KP's common tail 0x4032D768,
whose dev +0xE9 test fills R / G / B with 0x1000 as for any look); any other
type re-executes the word and returns. Flat's look matrix (its descriptor
0x41055F88 +4) is 0x40B7668E, the K-1 II's Flat matrix; it becomes the
identity. Cave: the zero run of image B at 0x40F80000, past
kp_custom_image_k1's data (which ends below 0x40F71000).
"""
import struct

from log_custom_image import IDENTITY, VA, b_, blobs, copies, curve

NAME = "log-custom-image"
MODEL = b"PENTAX KP"
DESCRIPTION = "Flat Custom Image -> a Log tone curve with a neutral matrix (KP)"

SITE = 0x4032D6F8            # FUN_4032D510: the plain path's first word
CAVE = 0x40F80000
TABLE = CAVE + 0x80
FLAT_MATRIX = 0x40B7668E
EDITS = {SITE - VA: (0xE5950C40, b_(SITE, CAVE))}


def stub():
    w = [0xE5950C14,                     # ldr   r0, [r5, #0xc14]  (develop struct)
         0xE5900044,                     # ldr   r0, [r0, #0x44]   (CI type)
         0xE350000A,                     # cmp   r0, #10           (Flat)
         0x15950C40,                     # ldrne r0, [r5, #0xc40]  (the replaced word)
         b_(CAVE + 16, SITE + 4, cond=1)]    # bne back
    w += copies(CAVE, 4 * len(w), (9, 8, 7, 6), 0x40748D9C, TABLE)
    w += [0xE5C5BC1A,                    # strb  r11, [r5, #0xc1a]
          0xE3A00000,                    # mov   r0, #0
          0xE5850C40]                    # str   r0, [r5, #0xc40]
    w.append(b_(CAVE + 4 * len(w), 0x4032D768))   # b the common tail
    assert 4 * len(w) <= TABLE - CAVE
    return struct.pack("<%dI" % len(w), *w)


def build(factory):
    code = stub()
    return blobs(factory, ((CAVE, code + bytes(TABLE - CAVE - len(code))
                            + struct.pack("<256H", *curve())),
                           (FLAT_MATRIX, IDENTITY))), {}
