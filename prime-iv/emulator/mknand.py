#!/usr/bin/env python3
"""Build a NAND image for -M pentax-k1ii|pentax-kp,nand-image=FILE (K-1 II 2.51 and KP 1.31).

Partition 0 ("drive J", logical sectors 0x100-0x120FF: user data, camera
log, WiFi, adjust items, trial info) is fully mapped, so every read there
succeeds; a read error there makes the firmware format the whole partition
(CFlashMemoryService::RestoreFlashMemoryDriveJ FUN_40671be4), which erases
the adjust data. Its pages are blank except one adjust item, ADJUST_GENERAL
(item 0x57), marked "adjusted"; that record is what E000 tests. Blank items
read as "not enabled", and the firmware fills them from its defaults and
backup files as it does today.

B: and E: (partitions 2 and 3, sectors 0x1E100 + 0x2000 and 0x20100 +
0x14000) are mapped too, each a FAT volume with its boot sector at the
partition's first sector (no MBR): B: FAT12, E: FAT16, 4 sectors a cluster,
512 root entries. With DRIVES (respkg.py's output directory) their root
directories get the package's B/ and E/ files, as the update writer
(FUN_40514870) lays them down: LogData.bin, Mode.bin, ... on B:; Adjust.bin,
AeSensor.bin, Hw1Pixl.bin, ... (the ROM's unadjusted templates) on E:.
Without it they are empty. Partition 1 stays unmapped, so its 0xC0 blocks
are the FTL's free pool.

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

usage: mknand.py OUT.img [DRIVES]   (run with no argument for the self-check)
"""
import os
import struct
import sys

MAIN, SPARE, PPB = 2048, 64, 64
PAGE = MAIN + SPARE
META, FIRST_PHYS, SECT_PER_BLOCK = 0x2C, 0xC0, 0x100
P0, B, E = (0x100, 0x12000), (0x1E100, 0x2000), (0x20100, 0x14000)
SPC, NROOT = 4, 512                      # FAT: sectors a cluster, root entries


def fat(nsect, files):
    """A FAT12/16 volume, its sectors up to the last one used (the rest stay
    erased: free clusters only). files: [(name, data)], 8.3 names."""
    fat16 = nsect // SPC > 4084
    fatsz = -(-(nsect // SPC + 2) * (4 if fat16 else 3) // 2 // 512)
    root = 1 + 2 * fatsz
    data0 = root + NROOT * 32 // 512
    assert ((nsect - data0) // SPC > 4084) == fat16
    bs = bytearray(512)
    bs[0:3] = b'\xeb\x3c\x90'
    struct.pack_into('<8sHBHBHHBHHHII', bs, 3, b'MSDOS5.0', 512, SPC, 1, 2,
                     NROOT, nsect if nsect < 0x10000 else 0, 0xF8, fatsz, 63,
                     255, 0, nsect if nsect >= 0x10000 else 0)
    struct.pack_into('<BBBI11s8s', bs, 36, 0x80, 0, 0x29, 0x50454E54,
                     b'NO NAME    ', b'FAT16   ' if fat16 else b'FAT12   ')
    bs[510:512] = b'\x55\xaa'
    ents = [0xFFF8, 0xFFFF] if fat16 else [0xFF8, 0xFFF]
    dirs, data = bytearray(NROOT * 32), bytearray()
    for i, (name, d) in enumerate(files):
        base, ext = name.upper().split('.')
        n = -(-len(d) // (SPC * 512))
        c0 = len(ents) if n else 0
        ents += [len(ents) + 1 for _ in range(n - 1)] + [ents[1]] * (n > 0)
        struct.pack_into('<8s3sB14xHI', dirs, i * 32, base.ljust(8).encode(),
                         ext.ljust(3).encode(), 0x20, c0, len(d))
        data += d.ljust(n * SPC * 512, b'\0')
    if fat16:
        ft = struct.pack('<%dH' % len(ents), *ents)
    else:
        ents += [0] * (len(ents) % 2)
        ft = b''.join(struct.pack('<I', a | b << 12)[:3]
                      for a, b in zip(ents[::2], ents[1::2]))
    ft = ft.ljust(fatsz * 512, b'\0')
    return bytes(bs) + ft + ft + bytes(dirs) + bytes(data)


def drive(top, letter):
    d = top and os.path.join(top, letter)
    if not d or not os.path.isdir(d):
        return []
    return [(n, open(os.path.join(d, n), 'rb').read())
            for n in sorted(os.listdir(d))]


def build(drives=None):
    # the partitions' logical blocks, packed into physical blocks from 0xC0
    lbs = [lb for s, n in (P0, B, E)
           for lb in range(s // SECT_PER_BLOCK, (s + n) // SECT_PER_BLOCK)]
    phys = {lb: FIRST_PHYS + i for i, lb in enumerate(lbs)}
    img = bytearray(b'\xff' * (FIRST_PHYS + len(lbs)) * PPB * PAGE)
    for lb, pb in phys.items():
        o = pb * PPB * PAGE + MAIN + META
        img[o:o + 8] = bytes([lb >> 8, lb & 0xff] * 2) + b'\xff' * 4

    def sector(s, data):
        lb, off = divmod(s, SECT_PER_BLOCK)
        page, slot = divmod(off, 4)
        o = (phys[lb] * PPB + page) * PAGE + slot * 512
        img[o:o + 512] = data.ljust(512, b'\0')

    sector(0x1100, b'ADJUST_GENERAL')
    sector(0x1101, struct.pack('<4I', 0xA55A5AA5, 1, 0, 0))
    for (start, n), letter in ((B, 'B'), (E, 'E')):
        v = fat(n, drive(drives, letter))
        for i in range(0, len(v), 512):
            sector(start + i // 512, v[i:i + 512])
    return bytes(img), phys


def check(img, phys):
    assert len(img) % (PPB * PAGE) == 0
    b = phys[0x11] * PPB * PAGE
    sp = img[b + MAIN:b + PAGE]
    assert sp[0] == sp[0x2a] == sp[0x2b] == 0xff and sp != b'\xff' * SPARE
    assert img[b + 0x3f * PAGE + MAIN] == 0xff
    assert struct.unpack('>H', sp[META:META + 2])[0] == 0x11
    p = b                                # sectors 0x1100.. live in page 0
    assert img[p:p + 0x20].rstrip(b'\0') == b'ADJUST_GENERAL'
    assert struct.unpack('<2I', img[p + 512:p + 520]) == (0xA55A5AA5, 1)
    # FAT: read a two-cluster file back through its chain, both FAT kinds
    for n in (B[1], E[1]):
        d = bytes(range(256)) * 9
        v = fat(n, [('Mode.bin', b'\xff' * 4), ('Big.bin', d)])
        spc, rsv, nf, nr, _, _, fsz = struct.unpack_from('<BHBHHBH', v, 13)
        root = (rsv + nf * fsz) * 512
        assert v[root + 32:root + 43] == b'BIG     BIN'
        c, size = struct.unpack_from('<H', v, root + 58)[0], \
            struct.unpack_from('<I', v, root + 60)[0]
        out, d0 = b'', root + nr * 32
        while c < 0xFF8:
            out += v[d0 + (c - 2) * spc * 512:][:spc * 512]
            if v[54:59] == b'FAT16':
                c = struct.unpack_from('<H', v, 512 + 2 * c)[0]
            else:
                w = struct.unpack_from('<H', v, 512 + c * 3 // 2)[0]
                c = w >> 4 if c & 1 else w & 0xFFF
        assert out[:size] == d and size == len(d)


def save(img, path):
    """Inverted, erased pages skipped (holes), extended to the whole chip."""
    with open(path, 'wb') as f:
        for o in range(0, len(img), PAGE):
            if img[o:o + PAGE] != b'\xff' * PAGE:
                f.seek(o)
                f.write(bytes(b ^ 0xff for b in img[o:o + PAGE]))
        f.truncate(1024 * PPB * PAGE)


if __name__ == '__main__':
    img, phys = build(sys.argv[2] if len(sys.argv) > 2 else None)
    check(img, phys)
    if len(sys.argv) > 1:
        save(img, sys.argv[1])
    print('ok', len(img))
