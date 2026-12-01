#!/usr/bin/env python3
"""Enable the four dormant seasonal Custom Image looks on the PENTAX K-1 Mark II.

Firmware: K-1 Mark II v2.51 (fwdc240b.bin), decompressed flat image (pdecomp.py
output, loaded by the emulator at VA 0x40000000, so file offset = VA - 0x40000000).

What ships but is hidden
------------------------
Besides the documented Custom Image looks, 2.51 carries six extra ones, fully:
SATOBI and Gold are enabled in stock; HARUBENI (spring/春紅), KATEN (summer/夏天),
KYUSHU (autumn/九秋) and FUYUNO (winter/冬野) are present -- romaji labels AND
develop data (own CiMode indices 0xe-0x11, DEV parameter records, master-preset
nodes) -- but hidden. They are NOT stubs or SATOBI aliases.

Why they are hidden
-------------------
Every surface (the ArrangeMode selector grid FUN_408a4b34 -> FUN_408a4aa8 ->
FUN_408a4a8c, and in-camera RAW develop) asks FUN_408a4a8c whether a look is
eligible. FUN_408a4a8c (VA 0x408a48c8) is a jump-table switch on the look code.
satobi (0x2b) and gold (0x30) branch straight to the "true" label LAB 0x408a4a60;
the four seasonal codes (0x2c-0x2f) branch to guarded code that returns the four
zero-init .bss bytes DAT_41203e5c..5f, flipped to 1 only when BOTH
SpecModel::IsFunctionValid(idx 3-6) != 0 AND the live scene id matches a per-look
set. On the K-1 II both fail (the capability byte is 0; summer/autumn want SCN
scene codes this body has no mode dial for), so the looks never show. The bytes
are .bss (zeroed at boot), so a static DATA patch cannot set them -- the fix must
be in CODE.

The patch
---------
Repoint the four seasonal jump-table entries to LAB 0x408a4a60, so they take the
same unconditional "true" path satobi and gold already take. One function covers
both the selector grid and develop. Scoped to exactly the four seasonal looks;
every other look dispatches through its own untouched table entry.

  file off  VA          was        now        look
  0x8a4994  0x408a4994  ea000003   ea000031   spring  / HARUBENI
  0x8a4998  0x408a4998  ea00000d   ea000030   summer  / KATEN
  0x8a499c  0x408a499c  ea000017   ea00002f   autumn  / KYUSHU
  0x8a49a0  0x408a49a0  ea000024   ea00002e   winter  / FUYUNO

Verified on the (unmodified) QEMU pentax-k1ii board: the four looks appear in the
Custom Image selector with their names and develop with their own parameters and
colour-response curves.

Usage
-----
  python3 seasonal-custom-image.py FLAT_IMAGE    # patches in place
Apply to the decompressed image the emulator loads, e.g.
  ~/.cache/pentax-rom/fw-<hash>/plain.bin , then relaunch.

ponytail: K-1 II 2.51 only; asserts the original bytes so it refuses any other
image rather than corrupting it. Covers the selector + develop (the user-facing
surfaces); the status-screen seasonal widget row (FUN_40938734/7a0/0c/78) is a
separate surface and is left stock.
"""
import struct
import sys

# file offset -> (original word, patched word). Patched word = B to the true
# label 0x8a4a60 (like satobi/gold), recomputed per entry: imm = (0x8a4a60 -
# (off + 8)) / 4, encoded as 0xEA000000 | imm.
PATCH = {
    0x8a4994: (0xea000003, 0xea000031),   # spring  / HARUBENI
    0x8a4998: (0xea00000d, 0xea000030),   # summer  / KATEN
    0x8a499c: (0xea000017, 0xea00002f),   # autumn  / KYUSHU
    0x8a49a0: (0xea000024, 0xea00002e),   # winter  / FUYUNO
}
TRUE_LABEL = 0x8a4a60


def main(path):
    d = bytearray(open(path, "rb").read())
    if b"PENTAX K-1 Mark II" not in d:
        sys.exit("not a K-1 Mark II flat image (expected decompressed 2.51)")
    for off, (orig, new) in PATCH.items():
        have = struct.unpack_from("<I", d, off)[0]
        if have == new:
            print("0x%06x already patched" % off)
            continue
        if have != orig:
            sys.exit("0x%06x: expected %08x, found %08x -- wrong image/version"
                     % (off, orig, have))
        struct.pack_into("<I", d, off, new)
        tgt = off + 8 + (new & 0xffffff) * 4
        assert tgt == TRUE_LABEL, hex(tgt)
        print("0x%06x: %08x -> %08x  (-> 0x%06x)" % (off, orig, new, tgt))
    open(path, "wb").write(d)
    print("done: seasonal Custom Image looks enabled")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: seasonal-custom-image.py FLAT_IMAGE")
    main(sys.argv[1])
