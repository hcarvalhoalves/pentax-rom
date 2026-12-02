"""Turn the K-1 Mark II's Gold Custom Image into a flat Log look (stills, live view, movie).

Firmware: K-1 Mark II v2.51 (fwdc240b.bin).

    ./patch.py k1II_v251.zip log_custom_image

The look keeps Gold's name, icon and place in every selector; select Gold.
Design, evidence and limits: ARCHITECTURE.md, "Log encoding".

How the firmware builds a look's tone curve (FACT, K-1 II decompile)
-------------------------------------------------------------------
GammaService FUN_402333dc (UpdateParameter, stills, live view and movie)
runs FUN_40233260 -> FUN_402320fc, the base curve: 256 u16 (14-bit output,
entry i = 12-bit input 16 i) blended from ROM curve families by the look's
contrast / highlight / shadow parameters. FUN_40232d10 then copies it to the
R, G, B and Y tables, except for Gold (CI type 0x12, develop struct +0x44):
there each channel is Gold's own curve applied to the base value,
out[i] = FUN_40232a64(gold_c, base[i]) (interpolation at index v >> 6), the
curves at 0x40AEAB5C / 0x40AEAD5C / 0x40AEAF5C (FUN_4023f100). FUN_40232068
then makes the hardware tables (v >> 6 -> 8 bit, and a 16 x 2-bit fine-step
pattern per segment from the 50-word table 0x40B3460C) that GammaService
copies to the B2Y gamma RAM 0x24123500.. and 0x24122400.. every frame.

The patch
---------
- The six `ldrh r2, [r0]` that load base[i] in Gold's two loops (the Y-table
  loop and the R/G/B loop) become `mov r2, r3, lsl #6` (r3 = i): Gold's curves
  are then indexed by the curve input itself, out[i] = gold_c[i], so the
  three ROM curves ARE the look's tone curve and the contrast / highlight /
  shadow sliders no longer move it (by design: a Log curve should not change
  with them).
- Gold's three curves are replaced by one Log curve (the same on R, G, B):
  curve() below, our own formula, not a vendor table.
- Gold's look matrix (0x40B1BB2E, the sixth of the K-1 II's six extra look
  matrices at 0x40B1BAD4, Q13) becomes the identity: the colour is the
  camera's own base and white-balance matrices, without Gold's tint.
  Saturation, hue and sharpness still act as on any look.

Log curve (normalised code y in 0..1 of 8-bit full range, x = linear curve
input in 0..1 of the 12-bit range, 1 = sensor clip):
    y = A + B * log2(x + o)
with A, B, o solved so that y(0) = BLACK, y(X_GREY) = GREY, y(1) = CLIP.
X_GREY is the stock Bright curve's 18 % grey input moved down STOPS_UNDER
stops: expose with EV compensation -STOPS_UNDER (that much more highlight
headroom); at 0 EV the image is STOPS_UNDER stops brighter and clips where
the stock look clips. Code values: python3 log_custom_image.py.

Use: Highlight Correction Off, Shadow Correction Off, sharpness at minimum,
EV -2.0, a fixed white balance. The LCD shows the flat picture (no assist).

Verified (emulator, launcher, ICOUNT=shift=3,sleep=off, keys= script: Right,
Down, Right x5, OK selects Gold; V, Space, 5 s, Space, V; a viewfinder still;
colour bars; mmio-log): fwtest.py --update-fw PASS; the four gamma LUTs and
the fine-step tables written for movie live view, held through the recording
and written for the still equal this module's curve bit for bit (one curve
throughout; stock Gold's changes with the ISO knee); the CC matrix loses
Gold's tint; the bars: black 0 -> 29, the darkest blue 28 -> 88, the white
bar 229 213 180 -> 226 226 226 in the still, the movie frame the same way.
Not tested on a body: see README.md (manual test).
"""
import math
import struct

NAME = "log-custom-image"
MODEL = b"PENTAX K-1 Mark II"
DESCRIPTION = "Gold Custom Image -> a flat Log tone curve with a neutral matrix (K-1 II)"

VA = 0x40000000
LDRH = 0xE1D020B0            # ldrh r2, [r0]
MOVI = 0xE1A02303            # mov r2, r3, lsl #6
GOLD_LOADS = (0x40232F5C, 0x40232F7C, 0x40232FA0,      # Y-table loop
              0x40233000, 0x40233024, 0x40233044)      # R, G, B loop
GOLD_CURVES = 0x40AEAB5C     # 3 x 256 u16, R G B (FUN_4023f100)
GOLD_MATRIX = 0x40B1BB2E     # 3x3 s16 Q13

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


def curve(xg):
    a, b, o = log_params(xg)
    # 14-bit output, read back as v >> 6 (FUN_40232068): +32 rounds the 8-bit code
    return [min(0x4000, round((a + b * math.log2(16 * i / 4095 + o)) * 255) * 64 + 32)
            for i in range(256)]


EDITS = {va - VA: (LDRH, MOVI) for va in GOLD_LOADS}


def build(factory):
    flat = factory.flat
    c = struct.pack("<256H", *curve(X_GREY_STOCK / 2 ** STOPS_UNDER)) * 3
    ident = struct.pack("<9h", 8192, 0, 0, 0, 8192, 0, 0, 0, 8192)
    blobs = {}
    for va, new in ((GOLD_CURVES, c), (GOLD_MATRIX, ident)):
        o = va - VA
        blobs[o] = (bytes(flat[o:o + len(new)]), new)
    return blobs, {}


if __name__ == "__main__":
    # self-check and the code-value table: python3 log_custom_image.py
    xg = X_GREY_STOCK / 2 ** STOPS_UNDER
    a, b, o = log_params(xg)
    c = curve(xg)
    lut = [min(v >> 6, 255) for v in c]
    assert all(x <= y for x, y in zip(lut, lut[1:])), "not monotonic"
    assert max(y - x for x, y in zip(lut, lut[1:])) <= 45, "steeper than the fine-step table"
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
