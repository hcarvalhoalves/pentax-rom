"""MOVIE BIT RATE, KP 1.31: common/movie_bitrate.py (the design).

Sites: class-0 base `movw r4, #21000` at 0x409aaa2c (0x409aa9fc; the KP's
DebugService low-rate override at 0x409aaa68 still wins when set); peak
divisor `mov r1, #9` at 0x409aab1c (0x409aaad0).
"""
from common.movie_bitrate import DESCRIPTION, NAME, edits

MODEL = b"PENTAX KP"
EDITS = edits(0x9AAA2C, 4, 0x9AAB1C)
