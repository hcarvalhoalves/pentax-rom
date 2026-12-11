#!/usr/bin/env python3
"""nandfw.program writes a factory page 0 on an erased one, keeps any other."""
import struct
import nandfw as n

fw = bytearray(n.FLASHED)
struct.pack_into("<I", fw, 0x18, 0x245)                 # KP
img = bytearray(b"\xff" * 0xC0 * n.BLK)
good = n.program(img, fw)
p0 = img[:n.MAIN]
assert p0[:8] == b"FUJITSU!" and img[n.MAIN:n.PAGE] == b"\xff" * 64
assert struct.unpack_from("<6I", p0, 8) == (0, 0x40000000, 0x80, 3, 0x40300000, 4)
assert struct.unpack_from("<4I", p0, 0x108) == (1, 4, 1, 0) and p0[0x118:] == bytes(0x6E8)
assert struct.unpack_from("<128H", img, n.PAGE * 2) == tuple(good)    # maps kept
assert struct.unpack_from("<4H", img, n.PAGE) == tuple(good[0x3C:0x40])
img[8] = 0x5A                                          # a real factory page 0 wins
struct.pack_into("<I", fw, 0x18, 0x255)
n.program(img, fw)
assert img[8] == 0x5A and img[:8] == b"FUJITSU!"
assert struct.unpack_from("<I", n.page0(fw), 0x18)[0] == 0x40200000   # K-1 II entry
print("ok")
