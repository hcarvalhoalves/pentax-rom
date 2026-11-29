#!/usr/bin/env python3
"""Build a NAND image for -M pentax-k1ii|pentax-kp,nand-image=FILE (K-1 II 2.51 and KP 1.31).

Partition 0 ("drive J", logical sectors 0x100-0x120FF: user data, camera
log, WiFi, adjust items, trial info) is fully mapped, so every read there
succeeds; a read error there makes the firmware format the whole partition
(CFlashMemoryService::RestoreFlashMemoryDriveJ FUN_40671be4), which erases
the adjust data. Its pages are blank except one adjust item, ADJUST_GENERAL
(item 0x57), marked "adjusted"; that record is what E000 tests. Blank items
read as "not enabled", and the firmware fills them from its defaults and
backup files as it does today. B:/E: (partitions 2/3) stay unmapped.

Chip (board): 1024 blocks x 64 pages x (2048 main + 64 spare), raw pages
from block 0. FTL (B FUN_4054a884 / FUN_4054a6fc / FUN_4054a0f8, geometry
dumped at 0x412A25A0): the mount scan starts at physical block 0xC0; a block
whose page-0 spare is not all 0xFF belongs to the logical block in the first
two metadata bytes (big-endian; the board keeps the 8 metadata bytes at spare
+0x2C); bad-block bytes spare[0], [0x2A], [0x2B] of page 0 and spare[0] of
page 0x3F must be 0xFF. Logical sector s (512 bytes) = logical block s //
0x100, page (s % 0x100) // 4, slot s % 4.

ADJUST_GENERAL (FUN_4023dc84(obj, 0x1100, 1, "ADJUST_GENERAL")): sector 0x1100
= the name, zero-padded to 512 (what SetEnable FUN_4023dd38 writes); sector
0x1101 = the 16-byte record, zero-padded. The record holds the firmware's
"adjusted" magic 0xA55A5AA5 (DAT_40262d08) and word 1 = 1, the smallest value
that passes FUN_405119c8's non-zero test. Word 1's meaning is unknown, and
the value comes from no camera.

The file holds every byte inverted (XOR 0xFF), so erased flash is zeros and
can be a sparse hole (apparent size: the whole chip, 138,412,032 bytes). APFS
fills gaps between written pages with allocated zeros, so a fresh image uses
about 37 MB there until the board's first load punches the zero runs out
(about 1.2 MB after a boot); other file systems keep the holes as written.

usage: mknand.py OUT.img       (run with no argument for the self-check)
"""
import struct
import sys

MAIN, SPARE, PPB = 2048, 64, 64
PAGE = MAIN + SPARE
META, FIRST_PHYS, SECT_PER_BLOCK = 0x2C, 0xC0, 0x100
P0_BLOCKS = range(1, 0x121)              # partition 0: sectors 0x100-0x120FF


def build():
    # logical block lb lives in physical block FIRST_PHYS + lb - 1
    img = bytearray(b'\xff' * (FIRST_PHYS + P0_BLOCKS[-1]) * PPB * PAGE)
    for lb in P0_BLOCKS:
        o = (FIRST_PHYS + lb - 1) * PPB * PAGE + MAIN + META
        img[o:o + 8] = bytes([lb >> 8, lb & 0xff] * 2) + b'\xff' * 4

    def sector(s, data):
        lb, off = divmod(s, SECT_PER_BLOCK)
        page, slot = divmod(off, 4)
        o = ((FIRST_PHYS + lb - 1) * PPB + page) * PAGE + slot * 512
        img[o:o + 512] = data.ljust(512, b'\0')

    sector(0x1100, b'ADJUST_GENERAL')
    sector(0x1101, struct.pack('<4I', 0xA55A5AA5, 1, 0, 0))
    return bytes(img)


def check(img):
    assert len(img) % (PPB * PAGE) == 0
    b = (FIRST_PHYS + 0x11 - 1) * PPB * PAGE
    sp = img[b + MAIN:b + PAGE]
    assert sp[0] == sp[0x2a] == sp[0x2b] == 0xff and sp != b'\xff' * SPARE
    assert img[b + 0x3f * PAGE + MAIN] == 0xff
    assert struct.unpack('>H', sp[META:META + 2])[0] == 0x11
    p = b                                # sectors 0x1100.. live in page 0
    assert img[p:p + 0x20].rstrip(b'\0') == b'ADJUST_GENERAL'
    assert struct.unpack('<2I', img[p + 512:p + 520]) == (0xA55A5AA5, 1)


def save(img, path):
    """Inverted, erased pages skipped (holes), extended to the whole chip."""
    with open(path, 'wb') as f:
        for o in range(0, len(img), PAGE):
            if img[o:o + PAGE] != b'\xff' * PAGE:
                f.seek(o)
                f.write(bytes(b ^ 0xff for b in img[o:o + PAGE]))
        f.truncate(1024 * PPB * PAGE)


if __name__ == '__main__':
    img = build()
    check(img)
    if len(sys.argv) > 1:
        save(img, sys.argv[1])
    print('ok', len(img))
