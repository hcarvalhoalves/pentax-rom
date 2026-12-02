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
- `cmp r1, #18` at 0x40232F00 becomes a branch to a stub in the zero run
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

Log curve (normalised code y in 0..1 of 8-bit full range, x = linear curve
input in 0..1 of the 12-bit range, 1 = the 12-bit clip):
    y = A + B * log2(x + o)
with A, B, o solved so that y(0) = BLACK, y(X_GREY) = GREY, y(1) = CLIP.
X_GREY is the stock Bright curve's 18 % grey input moved down STOPS_UNDER
stops: expose with EV compensation -STOPS_UNDER. Code values:
python3 log_custom_image.py.

Use: Highlight Correction Off, Shadow Correction Off, sharpness at minimum,
EV -2.0, a fixed white balance. The LCD shows the flat picture (no assist).
"""
import math
import struct

NAME = "log-custom-image"
MODEL = b"PENTAX K-1 Mark II"
DESCRIPTION = "Flat Custom Image -> a Log tone curve with a neutral matrix (K-1 II)"

VA = 0x40000000

# design (see the docstring); X_GREY_STOCK from the stock Bright curve
X_GREY_STOCK = 504 / 4095    # FACT: the stock Bright still curve reaches 8-bit 118 (sRGB 18 %) at 504
STOPS_UNDER = 2.0
BLACK, GREY, CLIP = 16 / 255, 0.40, 1.0


def log_params(xg):
    """A, B, o with y(0) = BLACK, y(xg) = GREY, y(1) = CLIP."""
    def f(o):  # GREY - BLACK over CLIP - BLACK, for this offset
        return (math.log2(xg + o) - math.log2(o)) / (math.log2(1 + o) - math.log2(o))
    lo, hi, want = 1e-7, 1.0, (GREY - BLACK) / (CLIP - BLACK)
    for _ in range(200):     # f falls as o grows
        mid = math.sqrt(lo * hi)
        lo, hi = (mid, hi) if f(mid) > want else (lo, mid)
    o = lo
    b = (CLIP - BLACK) / (math.log2(1 + o) - math.log2(o))
    return BLACK - b * math.log2(o), b, o


def curve(xg=X_GREY_STOCK / 2 ** STOPS_UNDER):
    a, b, o = log_params(xg)
    # 14-bit output, read back as v >> 6 (FUN_40232068): +32 rounds the 8-bit code
    return [min(0x4000, round((a + b * math.log2(16 * i / 4095 + o)) * 255) * 64 + 32)
            for i in range(256)]


IDENTITY = struct.pack("<9h", 8192, 0, 0, 0, 8192, 0, 0, 0, 8192)


def b_(site, target, cond=0xE, link=0):
    """ARM b/bl at SITE to TARGET."""
    return (cond << 28) | ((0xA | link) << 24) | (((target - site - 8) >> 2) & 0xFFFFFF)


def mov16(op, rd, v):        # movw (op 0) / movt (op 4) rd, #v
    return 0xE3000000 | op << 20 | (v >> 12) << 16 | rd << 12 | (v & 0xFFF)


def copies(cave, at, regs, memcpy, table):
    """memcpy(reg, table, 0x200) for each table register, from cave + at."""
    w = []
    for r in regs:
        w += [0xE1A00000 | r,                       # mov r0, rN
              mov16(0, 1, table & 0xFFFF),          # movw r1, #lo(table)
              mov16(4, 1, table >> 16),             # movt r1, #hi(table)
              0xE3A02C02]                           # mov r2, #0x200
        w.append(b_(cave + at + 4 * len(w), memcpy, link=1))   # bl memcpy
    return w


SITE = 0x40232F00            # FUN_40232D10: ldr r1, [r1, #0x44]; >cmp r1, #18<; beq Gold
CAVE = 0x40F40000            # zero run 0x40F3BED5..0x40FFFFFF, before the .data load image
TABLE = CAVE + 0x80          # the Log curve, 256 u16
FLAT_MATRIX = 0x40B1BA7A     # 3x3 s16 Q13 (Flat's descriptor +4)
EDITS = {SITE - VA: (0xE3510012, b_(SITE, CAVE))}


def stub():
    w = [0xE351000A,                     # cmp r1, #10   (Flat)
         0x0A000001,                     # beq flat
         0xE3510012,                     # cmp r1, #18   (the replaced word)
         b_(CAVE + 12, SITE + 4)]        # b   back to the Gold beq
    w += copies(CAVE, 16, (10, 9, 8, 6), 0x40683FF4, TABLE)   # flat: R G B Y = Log
    w.append(b_(CAVE + 4 * len(w), 0x40232EE8))   # b   the Gold branch's exit
    assert 4 * len(w) <= TABLE - CAVE
    return struct.pack("<%dI" % len(w), *w)


def blobs(factory, parts):
    out = {}
    for va, new in parts:
        o = va - VA
        out[o] = (bytes(factory.flat[o:o + len(new)]), new)
    return out


def build(factory):
    code = stub()
    return blobs(factory, ((CAVE, code + bytes(TABLE - CAVE - len(code))
                            + struct.pack("<256H", *curve())),
                           (FLAT_MATRIX, IDENTITY))), {}


if __name__ == "__main__":
    # self-check and the code-value table: python3 log_custom_image.py
    xg = X_GREY_STOCK / 2 ** STOPS_UNDER
    a, b, o = log_params(xg)
    c = curve(xg)
    lut = [min(v >> 6, 255) for v in c]
    assert all(x <= y for x, y in zip(lut, lut[1:])), "not monotonic"
    # FUN_40232068 clamps a segment's step to 49 (the fine-step table's last row)
    assert max(y - x for x, y in zip(lut, lut[1:])) <= 49, "steeper than the fine-step table"
    assert lut[0] == 16 and lut[-1] == 255
    print("A %.4f  B %.4f (%.1f codes a stop)  o %.6f (12-bit %.1f)" % (a, b, b * 255, o, o * 4095))
    print("grey 12-bit %.0f, %.2f stops under clip" % (xg * 4095, math.log2(1 / xg)))
    for name, x in (("black", 0), ("1 % (grey -4.2 stops)", xg / 18), ("18 % grey", xg),
                    ("90 % white", 5 * xg), ("clip", 1)):
        v = x * 4095 / 16           # the hardware interpolates between entries
        i = min(int(v), 254)
        code = lut[i] + (lut[i + 1] - lut[i]) * (v - i)
        print("%-22s x %.4f  12-bit %4.0f  code %5.1f" % (name, x, x * 4095, code))
    print("steepest segment", max(y - x for x, y in zip(lut, lut[1:])), "codes / 16 inputs")
