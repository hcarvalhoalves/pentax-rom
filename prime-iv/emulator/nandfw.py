#!/usr/bin/env python3
"""Program a PRIME IV update file into an emulated NAND, or read it back.

    nandfw.py write NAND.img UPDATE.BIN   program (the "factory programmer")
    nandfw.py NAND.img [OUT.bin]          read back what is flashed

NAND.img is the board's image file (nand-image=, every byte inverted; 2112-byte
pages, 64 a block). The board boots from it alone (EMULATION.md, "Boot from
the NAND"), so every run starts from an image programmed here or by the
camera's own updater.

write lays UPDATE.BIN down as the camera's user update does (ARCHITECTURE.md,
"The user update"; FACT, B FUN_40514C98 / FUN_40898674, and byte-compared
with NANDs the updater wrote on the board, EMULATION.md):
- file bytes 0x200..0x1000200 (the still-compressed stream and what follows
  it), 128 KiB a block, into the main areas of 128 good physical blocks from
  1 (up to 0xBF); their spares stay erased;
- block 0: the 128-entry map at main +0x1000 and the map of logical blocks
  0x3C..0x3F at +0x800 (pages 2 and 1 of the boot block: the "sdram code"
  and "sram code" LUTs, FACT from the KP's SD Writer); the rest of block 0
  is kept as it was, except an erased page 0, which gets a factory header
  (B reads it at boot, K-1 II FUN_4025BD00, and sets the NAND ECC_CORRECTION
  register 0x328001B0 from +0x10C): "FUJITSU!", then 12 NAND.PAR words,
  36 SDRAM.PAR, 4 zero, 16 NAND.PAR, zero to 0x7FF (FACT, layout,
  ARCHITECTURE.md "The pre-loader"); the KP values are secondhand (a real
  KP, sinu0/pentax-kp-fw, facts only), the K-1 II's entry 0x40200000 and
  the withheld words (clock, Denali and SDRAM timings: 0, the board ignores
  them) INF; a non-erased page 0 (a real factory one) is never changed;
- drive A: holds the package's A: files (the updater's resource step); a new
  image is made by mknand.py (A:, B:, E: from the package, the ADJUST_GENERAL
  record and its backup E:Adjust.bin); in an existing one only A: is replaced, so settings (partition 0,
  B:, E:) and the card stay.
What differs from the camera's own update: A:'s FAT layout (the camera
formats A: itself: its own FAT size, file order and RTC time stamps) and the
physical blocks its FTL picks; the files are the same bytes, and the
firmware reads A: only by name. The MBR the updater writes in logical
sector 0 is not written (the firmware runs without it, as on every image
mknand.py made). INF: a block with a bad-block mark (spare byte 0 of page 0
or 0x3F not 0xFF) is skipped, as the updater skips a block that fails;
the board's chip never fails, so the updater uses blocks 1..128.

read follows block 0's map, prints what it finds and decodes the stream
(pdecomp); OUT.bin gets the flat image.
"""
import os
import struct
import sys

R = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [R, os.path.join(R, "..", "firmware")]
import mknand  # noqa: E402
import pdecomp  # noqa: E402
import respkg  # noqa: E402

PAGE, MAIN, PPB = 2112, 2048, 64
BLK = PPB * PAGE
NBLK = 1024
FLASHED = 0x1000200                      # file bytes 0x200.. go to the NAND
INV = bytes(range(255, -1, -1))          # the image file is inverted
A_LBS = range(mknand.A[0] // 0x100, (mknand.A[0] + mknand.A[1]) // 0x100)


def block(f, b):
    f.seek(b * BLK)
    raw = f.read(BLK).translate(INV)
    return b"".join(raw[p * PAGE:p * PAGE + MAIN] for p in range(PPB))


def stream(path):
    """The flashed bytes in logical order (the 128-entry map), or None."""
    with open(path, "rb") as f:
        m128 = struct.unpack_from("<128H", block(f, 0), 0x1000)
        if 0xFFFF in m128:
            return None
        return b"".join(block(f, b) for b in m128)


def package(fw):
    """The update file's A:, B:, E: trees, as mknand.build takes them."""
    base, top = respkg.locate(fw), {}
    for name, off, size in respkg.parse(fw):
        *dirs, leaf = name[3:].split("\\")
        d = top.setdefault(name[0], {})
        for x in dirs:
            d = d.setdefault(x, {})
        d[leaf] = fw[base + off:base + off + size]

    def tree(d):
        return [(n, tree(v) if isinstance(v, dict) else v) for n, v in sorted(d.items())]
    return {k: tree(v) for k, v in top.items()}


def tag(img, b):
    """The FTL's logical block in physical block b, or None (erased)."""
    sp = img[b * BLK + MAIN:b * BLK + PAGE]
    return None if sp == b"\xff" * 64 else struct.unpack_from(">H", sp, mknand.META)[0]


ENTRY = {0x245: 0x40300000, 0x255: 0x40200000}   # +0x18 project: KP, K-1 II


def page0(fw):
    """The factory page 0 (main area) for FW's body."""
    w = [0, 0x40000000, 0x80, 3, ENTRY[struct.unpack_from("<I", fw, 0x18)[0]],
         4, 0, 0x34000000, 1, 0, 0, 0] + [0] * 52 + [1, 4, 1, 0]
    return (b"FUJITSU!" + struct.pack("<68I", *w)).ljust(MAIN, b"\0")


def erased0(path):
    with open(path, "rb") as f:
        return f.read(MAIN).translate(INV) == b"\xff" * MAIN


def program(img, fw):
    """Lay FW's flashed part into IMG (bytearray, the whole chip, not
    inverted) as the user update does; -> the physical blocks used."""
    good = [b for b in range(1, 0xC0)
            if img[b * BLK + MAIN] == 0xFF and img[b * BLK + 0x3F * PAGE + MAIN] == 0xFF]
    if len(good) < 128:
        sys.exit("nandfw: only %d good blocks in 1..0xBF" % len(good))
    good = good[:128]
    data = fw[0x200:FLASHED]
    for i, b in enumerate(good):
        for p in range(PPB):
            o = b * BLK + p * PAGE
            img[o:o + PAGE] = data[(i * PPB + p) * MAIN:][:MAIN] + b"\xff" * 64
    b0 = bytearray(b"".join(img[p * PAGE:p * PAGE + MAIN] for p in range(PPB)))
    if b0[:MAIN] == b"\xff" * MAIN:
        b0[:MAIN] = page0(fw)
    struct.pack_into("<4H", b0, 0x800, *good[0x3C:0x40])
    struct.pack_into("<128H", b0, 0x1000, *good)
    for p in range(PPB):
        img[p * PAGE:(p + 1) * PAGE] = b0[p * MAIN:(p + 1) * MAIN] + b"\xff" * 64
    return good


def write(path, fw):
    """Program FW into the NAND image PATH (made if missing). -> 'new',
    'reprogrammed' or 'unchanged' (already holds FW's flashed bytes)."""
    if len(fw) < FLASHED:
        sys.exit("nandfw: %d bytes: not a PRIME IV update file" % len(fw))
    if os.path.exists(path) and stream(path) == fw[0x200:FLASHED] and \
            not erased0(path):
        return "unchanged"
    fresh = bytearray(mknand.build(package(fw))[0])
    fresh += b"\xff" * (NBLK * BLK - len(fresh))
    if not os.path.exists(path):
        program(fresh, fw)
        mknand.save(fresh, path)
        return "new"
    with open(path, "rb") as f:
        img = bytearray(f.read().translate(INV))
    img += b"\xff" * (NBLK * BLK - len(img))
    # drive A: from the package: the old A: blocks erased, the new ones in
    # erased blocks from the FTL's first (0xC0)
    for b in range(mknand.FIRST_PHYS, NBLK):
        if tag(img, b) in A_LBS:
            img[b * BLK:(b + 1) * BLK] = b"\xff" * BLK
    free = (b for b in range(mknand.FIRST_PHYS, NBLK) if img[b * BLK:(b + 1) * BLK] == b"\xff" * BLK)
    for b in range(mknand.FIRST_PHYS, NBLK):
        if tag(fresh, b) in A_LBS:
            n = next(free)
            img[n * BLK:(n + 1) * BLK] = fresh[b * BLK:(b + 1) * BLK]
    program(img, fw)
    mknand.save(img, path)
    return "reprogrammed"


def main(path, out=None):
    with open(path, "rb") as f:
        b0 = block(f, 0)
    w = struct.unpack_from("<68I", b0, 8)
    print("page 0: %r, words 0..5 %s, +0x108 %#x, +0x10C %#x" %
          (b0[:8], " ".join("%#x" % x for x in w[:6]), w[64], w[65]))
    m4 = struct.unpack_from("<4H", b0, 0x800)
    m128 = struct.unpack_from("<128H", b0, 0x1000)
    print("block 0: map of logical 0x3C..0x3F %s, map of 128 %s .. %s" %
          (m4, m128[:4], m128[-2:]))
    if 0xFFFF in m128:
        sys.exit("no firmware map in block 0 (nothing flashed)")
    flat, nlz, nraw, end = pdecomp.decompress(stream(path), start=0)
    print("stream: %d blocks + %d stored, ends at 0x%x; 0x%x bytes decoded" %
          (nlz, nraw, end, len(flat)))
    if out:
        open(out, "wb").write(flat)


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "write":
        print("nandfw: %s: %s" % (sys.argv[2], write(sys.argv[2], open(sys.argv[3], "rb").read())))
    elif len(sys.argv) in (2, 3) and sys.argv[1] != "write":
        main(*sys.argv[1:])
    else:
        sys.exit(__doc__)
