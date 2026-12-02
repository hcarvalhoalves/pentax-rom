#!/usr/bin/env python3
"""Read back the firmware the camera's updater wrote into an emulated NAND.

    nandfw.py NAND.img [OUT.bin]

NAND.img is the board's image file (nand-image=, every byte inverted; 2112-byte
pages, 64 a block). The user update writes the update file's bytes
0x200..0x1000200 to 128 good physical blocks from 1 and their map (128 u16) to
block 0 +0x1000 (ARCHITECTURE.md, "The user update"). This follows that map,
prints what it finds and decodes the stream (pdecomp); OUT.bin gets the flat
image, to compare with pdecomp.py / apply.py output (cmp).
"""
import os
import struct
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "..", "firmware"))
import pdecomp  # noqa: E402

PAGE, MAIN, PPB = 2112, 2048, 64


def block(f, b):
    f.seek(b * PPB * PAGE)
    raw = bytes(x ^ 0xFF for x in f.read(PPB * PAGE))
    return b"".join(raw[p * PAGE:p * PAGE + MAIN] for p in range(PPB))


def main(path, out=None):
    with open(path, "rb") as f:
        b0 = block(f, 0)
        m4 = struct.unpack_from("<4H", b0, 0x800)
        m128 = struct.unpack_from("<128H", b0, 0x1000)
        print("block 0: map of logical 0x3C..0x3F %s, map of 128 %s .. %s" %
              (m4, m128[:4], m128[-2:]))
        if 0xFFFF in m128:
            sys.exit("no firmware map in block 0 (nothing flashed)")
        stream = b"".join(block(f, b) for b in m128)
    flat, nlz, nraw, end = pdecomp.decompress(stream, start=0)
    print("stream: %d blocks + %d stored, ends at 0x%x; 0x%x bytes decoded" %
          (nlz, nraw, end, len(flat)))
    if out:
        open(out, "wb").write(flat)


if __name__ == "__main__":
    if len(sys.argv) not in (2, 3):
        sys.exit(__doc__)
    main(*sys.argv[1:])
