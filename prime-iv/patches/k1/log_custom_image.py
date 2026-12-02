"""Turn the K-1 Mark II's Flat Custom Image into a Log look (stills, live view, movie).

Firmware: K-1 Mark II v2.51 (fwdc240b.bin). The KP twin is
kp/log_custom_image.py (same curve, KP addresses).

    ./patch.py k1II_v251.zip log_custom_image

The look keeps Flat's name, icon, place and maker note (ImageTone 11); select
Flat. Gold and every other look stay stock. Design, evidence and limits:
ARCHITECTURE.md, "Log encoding".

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

The curve: common/log_curve.py (`python3 common/log_curve.py` prints its
code values).

Flat's controls (FACT, K-1 II decompile; EMU screens below)
------------------------------------------------------------
The curve ignores contrast, high/low key and the highlight / shadow
contrast, so the patch hides those controls for Flat, the way the firmware
already hides parameters a look does not use (Reversal Film keeps only
sharpness, Monochrome trades hue for filter effect and toning). Each screen
decides per look which parameter items exist:
- Custom Image parameter screen (CustomImageParameterMode): FUN_4073CE54
  ("RestrictionArrangeParameter") sets one byte per item from the look's
  code (+0x46; Flat is code 10, as in the label list): +0x52 saturation,
  +0x53 filter effect, +0x54 hue, +0x55..+0x58 toning, +0x59 high/low key,
  +0x5A contrast, +0x5B contrast highlight and shadow, +0x5C sharpness,
  +0x5E Cross Processing's type. The item builders FUN_4073C1E4 (key),
  FUN_4073BFB0 (contrast), FUN_4073BD64 / FUN_4073BB18 (highlight /
  shadow) hide their item when the byte is 0, and the cursor skips it.
  Flat's `beq 0x4073D020` (the plain looks' set) at 0x4073CEEC goes to a
  stub that sets saturation, hue and sharpness only.
- Custom Image look screen (CustomImageMode), the summary under the grid:
  FUN_407394D8 computes the items' visibility inline (key and contrast off
  for codes 12, 9 and 6); `mov r1, r10` at 0x407395B8 becomes a bl to a
  stub that clears key, contrast and highlight / shadow (r10, r9, r5) for
  code 10.
- RAW development's Parameter Adj. (RawDevelopmentCustomImageParameter-
  SetMode): FUN_40857FC4, keyed by CI type (+0x4C), one byte per item
  (+0x62 saturation, +0x63 hue, +0x64 key, +0x65 contrast with its
  highlight / shadow, +0x66 sharpness; Reversal Film clears +0x62..+0x65);
  `cmp r2, #10` at 0x40858020 becomes a branch to a stub that gives Flat
  saturation, hue and sharpness.
- RAW development's look screen (RawDevelopmentCustomImageSetMode):
  FUN_4085D754, the twin of FUN_407394D8 keyed by CI type; `mov r1, r9` at
  0x4085D83C becomes a bl to a stub clearing r9 / r8 / r5 (key, contrast,
  highlight / shadow) for type 10.
The stored values are kept (the tone ignores them anyway); every other look
is unchanged.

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
TABLE = CAVE + 0x100         # the Log curve, 256 u16
FLAT_MATRIX = 0x40B1BA7A     # 3x3 s16 Q13 (Flat's descriptor +4)
EDIT_SCREEN = 0x4073CEEC     # FUN_4073CE54: cmp r2, #10; >beq 0x4073D020<
SUMMARY = 0x407395B8         # FUN_407394D8: >mov r1, r10<; bl (key item)
RAW_DEV = 0x40858020         # FUN_40857FC4: >cmp r2, #10<; cmpne r2, #11
RAW_SUMMARY = 0x4085D83C     # FUN_4085D754: >mov r1, r9<; bl (key item)
EDITS = {                    # each to the .s entry table at CAVE + 4 * i
    SITE - VA: (0xE3510012, b_(SITE, CAVE)),
    EDIT_SCREEN - VA: (0x0A00004B, b_(EDIT_SCREEN, CAVE + 4, cond=0)),
    SUMMARY - VA: (0xE1A0100A, b_(SUMMARY, CAVE + 8, link=1)),
    RAW_DEV - VA: (0xE352000A, b_(RAW_DEV, CAVE + 12)),
    RAW_SUMMARY - VA: (0xE1A01009, b_(RAW_SUMMARY, CAVE + 16, link=1)),
}

# the assembled stub (armasm.py k1/log_custom_image.s > k1/log_custom_image.hex)
CODE_HEX = Path(__file__).with_suffix(".hex").read_text().strip()


def build(factory):
    return blobs(factory, CODE_HEX, CAVE, TABLE, FLAT_MATRIX), {}
