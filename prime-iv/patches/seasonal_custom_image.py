"""Enable the four hidden seasonal Custom Image looks on the PENTAX K-1 Mark II.

Firmware: K-1 Mark II v2.51 (fwdc240b.bin). EDITS are offsets into the
DECOMPRESSED flat image (pdecomp.py output); apply.py maps them back through
recompression.

What ships but is hidden
------------------------
Besides the documented Custom Image looks, 2.51 carries six extra ones, fully:
SATOBI and Gold are enabled in stock; HARUBENI (spring/春紅), KATEN (summer/
夏天), KYUSHU (autumn/九秋) and FUYUNO (winter/冬野) are present -- romaji labels
AND develop data (own CiMode indices 0xe-0x11, DEV parameter records, master-
preset nodes) -- but hidden. They are NOT stubs or SATOBI aliases.

Why they are hidden
-------------------
Every surface (the ArrangeMode selector grid FUN_408a4b34 -> FUN_408a4aa8 ->
FUN_408a4a8c, and in-camera RAW develop) asks FUN_408a4a8c whether a look is
eligible. FUN_408a4a8c (VA 0x408a48c8) is a jump-table switch on the look code.
satobi (0x2b) and gold (0x30) branch straight to the "true" label LAB 0x408a4a60;
the four seasonal codes (0x2c-0x2f) branch to guarded code that returns four
zero-init .bss bytes DAT_41203e5c..5f, set to 1 only when BOTH
SpecModel::IsFunctionValid(idx 3-6) != 0 AND the live scene id matches a per-look
set. On the K-1 II both fail (the capability byte is 0; summer/autumn want SCN
scene codes this body has no mode dial for), so the looks never show.

The patch
---------
Repoint the four seasonal jump-table entries to LAB 0x408a4a60, so they take the
same unconditional "true" path satobi and gold already take. One function covers
both the selector grid and develop. Scoped to exactly the four seasonal looks;
every other look dispatches through its own untouched table entry. Each patched
word is B 0x408a4a60: imm = (0x8a4a60 - (off + 8)) / 4, encoded 0xEA000000 | imm.

Verified on the unmodified QEMU pentax-k1ii board: the four looks appear in the
Custom Image selector with their names and develop with their own parameters and
colour curves.

Covers the selector + develop (the user-facing surfaces). The status-screen
seasonal widget row (FUN_40938734/7a0/0c/78) is a separate surface, left stock.
"""

NAME = "seasonal-custom-image"
MODEL = b"PENTAX K-1 Mark II"
DESCRIPTION = "Enable the hidden HARUBENI/KATEN/KYUSHU/FUYUNO Custom Image looks"

# Decompressed-image file offset -> (original u32 LE, patched u32 LE).
EDITS = {
    0x8a4994: (0xEA000003, 0xEA000031),   # spring / HARUBENI
    0x8a4998: (0xEA00000D, 0xEA000030),   # summer / KATEN
    0x8a499C: (0xEA000017, 0xEA00002F),   # autumn / KYUSHU
    0x8a49A0: (0xEA000024, 0xEA00002E),   # winter / FUYUNO
}
