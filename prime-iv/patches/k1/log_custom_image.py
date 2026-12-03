"""Turn the K-1 Mark II's Flat Custom Image into a Log look (stills, live view, movie).

Firmware: K-1 Mark II v2.51 (fwdc240b.bin). The KP twin is
kp/log_custom_image.py (same curve, KP addresses).

    ./patch.py k1II_v251.zip log_custom_image

The look takes Flat's place, reads "V. LOG" in every language and draws the
firmware's own "LOG" icon (the GPS log's, Icon.bin id 539) where Flat's was;
the maker note stays Flat's (ImageTone 11). Gold and every other look stay
stock. Design, evidence and limits: ARCHITECTURE.md, "Log encoding".

How Flat gets its tone (FACT, K-1 II decompile and a run-time dump)
-------------------------------------------------------------------
Flat is CI type 10 (develop struct +0x44; FUN_40627DC0 writes it as
ImageTone 11). It has no curve of its own: GammaService runs FUN_40233260 ->
FUN_402320FC, the base curve shared by every look but Reversal Film (type 6,
FUN_402330C8), from the look's contrast / high-low key / highlight / shadow
parameters and the ISO knee; Flat's flatness is its default record (contrast
-4; FUN_40612B64 record 10, the Custom Image screen shows -4). FUN_40232D10
then copies the base curve to the R, G, B and Y tables (this + 0x1410 /
0x1610 / 0x1810 / 0x1A10); only Gold (type 18) takes its own branch there
(`cmp r1, #18` at 0x40232F00). Flat's look matrix is 0x40B1BA7A (8224 67 -99
/ 620 7664 -92 / 268 194 7730, Q13), its descriptor's +4 (0x4125B3FC, built
at run time; no other descriptor points there).

The patch
---------
- `cmp r1, #18` at 0x40232F00 becomes a branch to a stub
  (log_custom_image.s, assembled into log_custom_image.hex) in the zero run
  before the .data load image (CAVE): type 10 copies the Log curve (256 u16,
  14-bit, entry i at 12-bit input 16 i) into the four tables with the
  function's own memcpy (FUN_40683FF4) and leaves through the Gold branch's
  exit (0x40232EE8: tables changed, rebuild next time too); any other type
  re-executes the compare and returns to the beq, so Gold and the plain
  looks run stock code. The curve therefore ignores contrast, high/low key,
  highlight/shadow correction's curve part, the ISO knee and D-Range.
- Flat's look matrix becomes the identity: the colour is the camera's base
  and white-balance matrices. Saturation, hue and sharpness still act (Flat's
  defaults are 0, 0 and 0).

- The label (FACT): Flat's name is one 20-language block at 0x40F12C14, 20 x
  {u32 0x100 | length; u32 string}, strings stored as char - 0x1E (u16 for
  languages 9..12); the {key, block} entries 0x40A0B050 (Custom Image
  screen) and 0x40A2D0F0 (RAW development), key 10, point at it, and no
  other string holds "Flat". Its 160 bytes are pointed at "V. LOG" (narrow and u16
  copies in the cave after the curve), as kp/seasonal_custom_image labels its
  looks: romaji in every language.

- The icon (FACT): Flat's icon is Icon.bin id 399 (64x48, "FLAT"); the
  directory (0x40D101E4, 20-byte entries {src, rlen, dsize, dst, w, h}) entry
  399 takes id 539's src and rlen (the GPS log's "LOG", also 64x48), so every
  place that shows Flat's icon decodes LOG's bytes into Flat's own cache slot
  (dsize, dst kept); Icon.bin is not changed. The KP has no LOG icon (no GPS
  log screens) and adding one would replace Icon.bin, which
  kp/seasonal_custom_image also replaces (apply.py refuses the pair), so the
  KP keeps FLAT.
- The maker note keeps ImageTone 11 (Flat), on purpose: the read-back
  switches (KP: ExtractImageTouchup 0x404F816C, the extractors 0x4031FA58 /
  0x405780A0, RAW development's file look 0x40337140) know only the stock
  values, exiftool 13.59 names 0..11 but not 12..17, and the RAW data the tag goes
  with is linear, so a RAW converter's Flat is the right fallback.

The curve: common/log_curve.py (`python3 common/log_curve.py` prints its
code values).

Use: Highlight Correction Off, Shadow Correction Off, sharpness at minimum,
EV -2.0, a fixed white balance. The LCD shows the flat picture (no assist).
"""
from pathlib import Path

from common.log_curve import VA, b_, blobs

NAME = "log-custom-image"
MODEL = b"PENTAX K-1 Mark II"
DESCRIPTION = "Flat Custom Image -> a Log tone curve with a neutral matrix (K-1 II)"

SITE = 0x40232F00            # FUN_40232D10: ldr r1, [r1, #0x44]; >cmp r1, #18<; beq Gold
CAVE = 0x40F40000            # zero run 0x40F3BED5..0x40FFFFFF, before the .data load image
TABLE = CAVE + 0x80          # the Log curve, 256 u16
LABEL = 0x40F12C14          # Flat's 20-language label block ("Flat", "Flad", ...)
FLAT_MATRIX = 0x40B1BA7A     # 3x3 s16 Q13 (Flat's descriptor +4)
ICON_DIR = 0x40D101E4        # Icon.bin directory, 20-byte entries by id
FLAT_ICON, LOG_ICON = 399, 539   # "FLAT" -> the GPS log's "LOG" (both 64x48)
EDITS = {SITE - VA: (0xE3510012, b_(SITE, CAVE))}

# the assembled stub (armasm.py k1/log_custom_image.s > k1/log_custom_image.hex)
CODE_HEX = Path(__file__).with_suffix(".hex").read_text().strip()


def build(factory):
    out = blobs(factory, CODE_HEX, CAVE, TABLE, FLAT_MATRIX, LABEL)
    o = ICON_DIR - VA + 20 * FLAT_ICON           # src, rlen of LOG's entry
    src = ICON_DIR - VA + 20 * LOG_ICON
    assert factory.flat[o + 16:o + 20] == factory.flat[src + 16:src + 20]   # same w, h
    out[o] = (bytes(factory.flat[o:o + 8]), bytes(factory.flat[src:src + 8]))
    return out, {}
