"""The Log curve of the Flat -> Log patches (k1/log_custom_image.py and
kp/log_custom_image.py), and their cave layout. Not a patch.

Log curve (normalised code y in 0..1 of 8-bit full range, x = linear curve
input in 0..1 of the 12-bit range, 1 = the 12-bit clip):
    y = A + B * log2(x + o)
with A, B, o solved so that y(0) = BLACK, y(X_GREY) = GREY, y(1) = CLIP.
X_GREY is the stock Bright curve's 18 % grey input moved down STOPS_UNDER
stops: expose with EV compensation -STOPS_UNDER. Self-check and code values:
python3 common/log_curve.py.
"""
import math
import struct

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
    """ARM b/bl at SITE to TARGET (the patches' branch into the cave)."""
    return (cond << 28) | ((0xA | link) << 24) | (((target - site - 8) >> 2) & 0xFFFFFF)


NAME = "V. LOG"    # Flat's new label, every language (romaji, as the seasonal looks)
WIDE = (9, 10, 11, 12)    # the label languages stored as u16


def blobs(factory, code_hex, cave, table, matrix, label):
    """BLOBS: the stub (CODE_HEX) at CAVE padded to TABLE, the Log curve at
    TABLE, the label strings right after it, the identity at the look matrix
    MATRIX, and Flat's 20-language label block LABEL ({u32 0x100 | length;
    u32 string}, strings stored as char - 0x1E) pointed at NAME."""
    code = bytes.fromhex(code_hex)
    assert len(code) <= table - cave
    narrow = bytes(ord(c) - 0x1E for c in NAME) + b"\0"
    wide = b"".join(struct.pack("<H", ord(c) - 0x1E) for c in NAME) + b"\0\0"
    sn = table + 512                     # after the curve's 256 u16
    sw = sn + (len(narrow) + 1 & ~1)
    out = {}
    for va, new in ((cave, code + bytes(table - cave - len(code))
                     + struct.pack("<256H", *curve()) + narrow
                     + bytes(sw - sn - len(narrow)) + wide),
                    (matrix, IDENTITY),
                    (label, b"".join(struct.pack("<II", 0x100 | len(NAME) + 1,
                                                 sw if lang in WIDE else sn)
                                     for lang in range(20)))):
        o = va - VA
        out[o] = (bytes(factory.flat[o:o + len(new)]), new)
    return out


if __name__ == "__main__":
    # self-check and the code-value table: python3 common/log_curve.py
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
