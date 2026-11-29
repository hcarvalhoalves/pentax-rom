#!/usr/bin/env python3
"""Reference for the board's 8-bit RAW-codec decode (pentax_raw_decode8, hw/arm/pentax/codec.c).
   python3 prime-iv/emulator/rawdec_check.py k1ii_plain.bin Adrive/A/Icon/Icon.bin
Decodes every A:/Icon/Icon.bin entry the way IconDecoder feeds the codec and
asserts each yields exactly DSIZE bytes using the whole stream. The CRC pins
the predictor: per-line reset or above-pixel seeding also fit the sizes but
draw stripes (checked by eye on icons 28, 124, 1211)."""
import struct, sys, zlib

fw, ic = open(sys.argv[1], 'rb').read(), open(sys.argv[2], 'rb').read()
# IconDecoder's table (FUN_409b8f54): 12-bit codes 0x40D16CD8, lengths 0x40D16CEA
CODE = struct.unpack_from('<9H', fw, 0xD16CD8)
LEN = struct.unpack_from('<9H', fw, 0xD16CEA)
assert CODE == (0, 0x800, 0x880, 0x900, 0xA00, 0xB00, 0xC00, 0xD00, 0xE00)
TAB = {(LEN[c], CODE[c] >> (12 - LEN[c])): c for c in range(9)}


def unrle(off, n):          # FUN_409b95b4: 00 nn = nn zero bytes
    o = bytearray()
    while len(o) < n:
        if ic[off]: o.append(ic[off]); off += 1
        else: o += bytes(ic[off + 1]); off += 2
    return bytes(o)


def decode(src, n, pred=0):  # MSB first; category code, c raw bits; previous-byte predictor
    bits = ''.join(f'{b:08b}' for b in src) + '0' * 32
    p, out = 0, bytearray()
    for _ in range(n):
        l = 1
        while (l, int(bits[p:p + l], 2)) not in TAB: l += 1; assert l <= 12
        c = TAB[l, int(bits[p:p + l], 2)]; p += l
        d = int(bits[p:p + c] or '0', 2); p += c
        if c and d < 1 << (c - 1): d -= (1 << c) - 1
        pred = (pred + d) & 0xFF; out.append(pred)
    return bytes(out), p


crc = 0
for i in range(1, 1369):    # directory 0x40D101E4: src off, RLE len, DSIZE, dst off, w, h
    so, sl, n, do, w, h = struct.unpack_from('<4I2H', fw, 0xD101E4 + i * 20)
    src = unrle(so, sl)
    out, used = decode(src, n)
    assert n == (w * h + 31) & ~31 and len(src) * 8 - 32 < used <= len(src) * 8, (i, used)
    crc = zlib.crc32(out, crc)
assert crc == 0x8c4cfed4, hex(crc)
print('ok: 1368 icons decode to DSIZE bytes')
