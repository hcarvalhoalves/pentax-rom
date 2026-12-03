"""MOVIE BIT RATE: raise the movie bit rate (both PRIME IV bodies).

The module k1/movie_bitrate.py and kp/movie_bitrate.py import; each passes its
own sites. Design and evidence: prime-iv/firmware/ARCHITECTURE.md, "Movie
encoder: bit rate, 4:2:2, H.265".

The ARM computes the rates the codec gets, in kb/s, in H264BitRateTranslator
(K-1 II FUN_406fc540, KP 0x409aa9fc) from (class, resolution, fps). Class 0
(the one recording uses) starts from `movw Rd, #21000`; 1080 scales it by
fps / 30 with fps halved above 30 (so 30p and 60i get the base), 720 by
fps / 60 above 30 fps (720p60 gets the base), else by fps x 571 / 30000. The
peak (FUN_406fc5cc, KP 0x409aaad0) is avg x 10 / `mov r1, #9`. Both go to the
codec as u16 (encode words W+0x2006 peak, W+0x2008 average); nothing on the
ARM clamps them, and the unit buffers, the remaining-time figure and the
card-full stop all scale from the same numbers. Class 1 (14000) and class 2
(8000) are left stock.

The step: BASE = 30000 (stock 21000, x1.43; peak 33333 at the stock /9).
- Inside Level 4.1 for both High (62.5 Mb/s) and Main (50 Mb/s) with margin:
  which profile the camera writes is unknown (no camera clip was examined).
  The codec's own level select moves the SPS to level_idc 41 once the peak
  passes 25 Mb/s (it does at 30000), and raises no error at any rate.
- Two "(Movie)" units stay small (a 1080p30 unit is peak x 1.36 x GOP x 1001
  / (fps x 8) + audio, about 2.8 MB at this peak; doubled on 60i).
- 4.2 MB/s sustained: any U1 / Class 10 card.
- The 4 GB file stop comes at about 18 min (the 25 min cap no longer binds).
40000 / 50000 are the next steps to try on a body only if 30000 really raises
the measured rate (the encrypted rate control may clamp it; see the manual
test in README.md); 50000 is above Main's Level 4.1 limit.

PEAK_DIV stays 9 (peak = avg x 10/9): a smaller peak margin raises the risk
that EditEncodeStream, which copies a GOP into its unit with no bounds check,
overruns. The codec rejects avg > peak, so PEAK_DIV must stay <= 10.
"""

BASE = 30000            # kb/s, class 0 base (stock 21000)
PEAK_DIV = 9            # peak = avg x 10 / PEAK_DIV (stock 9)

NAME = "movie-bitrate"
DESCRIPTION = "Movie bit rate x1.43 (1080p30/60i/720p60 21 -> 30 Mb/s avg, peak 33.3)"


def movw(rd, imm, cond=0xE):
    """ARM `movw Rd, #imm` (A1 encoding)."""
    return cond << 28 | 0x03000000 | (imm >> 12) << 16 | rd << 12 | imm & 0xFFF


def edits(base_off, rd, peak_off):
    """EDITS for one body: the class-0 base movw and the peak divisor mov r1."""
    peak = BASE * 10 // PEAK_DIV
    assert 1 <= PEAK_DIV <= 10, "the codec rejects avg > peak"
    assert BASE <= peak <= 0xFFFF, "the rates are u16"
    e = {base_off: (movw(rd, 21000), movw(rd, BASE))}
    if PEAK_DIV != 9:
        e[peak_off] = (0xE3A01009, 0xE3A01000 | PEAK_DIV)   # mov r1, #PEAK_DIV
    return e


if __name__ == "__main__":
    assert movw(0, 21000) == 0xE3050208 and movw(4, 21000) == 0xE3054208
    assert movw(0, 0x36B0, 0) == 0x030306B0          # the class-1 movweq
    print("ok", {hex(k): tuple(map(hex, v)) for k, v in edits(0x6FC568, 0, 0x6FC618).items()})
