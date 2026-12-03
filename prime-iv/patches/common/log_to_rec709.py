"""A Rec.709 conversion LUT (.cube) for the V. LOG look (k1/ and
kp/log_custom_image), from the curve's own formula (common/log_curve.py).

    python3 common/log_to_rec709.py [OUT.cube] [--3d N]

Per channel: code y (0..1 of full-range 8 bit) -> linear x = 2^((y - A) / B)
- o (the inverse of the curve, 1 = the 12-bit clip), x scaled so the
curve's grey (EV -2) lands on 0.18, then the Rec.709 OETF, clipped at 1.0
(2.47 stops over grey; the log's 2.5 stops above that are cut, grade them
before the LUT to keep them). The look matrix is the identity, so the
gamut is the camera's standard rendering (INF: Rec.709 primaries): a 1D LUT
is the whole conversion. Default: a 1024-entry LUT_1D next to this script;
--3d N writes an N^3 LUT_3D instead, for editors without 1D .cube support.
Input full range (the camera's YCbCr is full range; if an editor reads the
clip as limited range, set it to full / data levels first).
"""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from common.log_curve import X_GREY_STOCK, STOPS_UNDER, log_params, curve  # noqa: E402

XG = X_GREY_STOCK / 2 ** STOPS_UNDER
A, B, O = log_params(XG)


def to709(y):
    x = max(0.0, 2 ** ((y - A) / B) - O) * 0.18 / XG
    v = 4.5 * x if x < 0.018 else 1.099 * x ** 0.45 - 0.099
    return min(1.0, v)


def cube(n3=0):
    head = ['TITLE "PENTAX V. LOG to Rec.709"',
            "# python3 prime-iv/patches/common/log_to_rec709.py; grey (EV -2) -> 0.18, clip at 2.47 stops over grey"]
    if not n3:
        t = [to709(i / 1023) for i in range(1024)]
        return "\n".join(head + ["LUT_1D_SIZE 1024"] + ["%.6f %.6f %.6f" % (v, v, v) for v in t]) + "\n"
    t = [to709(i / (n3 - 1)) for i in range(n3)]
    return "\n".join(head + ["LUT_3D_SIZE %d" % n3] +   # red fastest
                     ["%.6f %.6f %.6f" % (t[r], t[g], t[b])
                      for b in range(n3) for g in range(n3) for r in range(n3)]) + "\n"


if __name__ == "__main__":
    # self-check: black -> 0, grey -> Rec.709 of 0.18, monotonic, and the
    # patch's own table (code of entry i) maps back to its input 16 i
    assert to709(16 / 255) == 0
    assert abs(to709(0.40) - (1.099 * 0.18 ** 0.45 - 0.099)) < 1e-9
    lut = [to709(i / 1023) for i in range(1024)]
    assert all(a <= b for a, b in zip(lut, lut[1:]))
    for i, v in enumerate(curve()):
        code = min(v >> 6, 255) / 255
        x = max(0.0, 2 ** ((code - A) / B) - O)
        assert abs(x * 4095 - 16 * i) <= max(1.5, 0.03 * 16 * i), (i, x * 4095)
    a, n3 = sys.argv[1:], 0
    if "--3d" in a:
        k = a.index("--3d")
        n3 = int(a[k + 1])
        del a[k:k + 2]
    out = Path(a[0]) if a else Path(__file__).with_name("vlog_to_rec709.cube")
    out.write_text(cube(n3))
    print("ok; %s: grey 102 -> %.3f, 90 %% white 170 -> %.3f, clip at code %d"
          % (out, to709(102 / 255), to709(170 / 255),
             next(c for c in range(256) if to709(c / 255) >= 1.0)))
