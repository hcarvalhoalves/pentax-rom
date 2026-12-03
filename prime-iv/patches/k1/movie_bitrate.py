"""MOVIE BIT RATE, K-1 Mark II 2.51: common/movie_bitrate.py (the design).

Sites: class-0 base `movw r0, #21000` at 0x406fc568 (FUN_406fc540); peak
divisor `mov r1, #9` at 0x406fc618 (FUN_406fc5cc).
"""
from common.movie_bitrate import DESCRIPTION, NAME, edits

MODEL = b"PENTAX K-1 Mark II"
EDITS = edits(0x6FC568, 0, 0x6FC618)
