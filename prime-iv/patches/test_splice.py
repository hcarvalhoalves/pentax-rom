#!/usr/bin/env python3
"""Self-check of apply.splice on a synthetic stream: patched blocks (the first,
a middle one, the short last one) are redone stored or, with no room, by
pcomp; a block that only reads a patched byte behind it is redone too; every
other block is the factory's byte for byte. Run: prime-iv/patches/test_splice.py"""
import random
import apply
from apply import envelope, pcomp, pdecomp

rnd = random.Random(1)
words = [bytes(rnd.randrange(256) for _ in range(8)) for _ in range(64)]
factory = b"".join(rnd.choice(words) for _ in range(0x8000 + 0x6000 * 6 + 0x1234 >> 3))
fw = bytes(0x200) + pcomp.compress(factory)
cuts = []
dec, _, _, end = pdecomp.decompress(fw, cuts=cuts)
assert bytes(dec) == factory and len(cuts) == 8
flat = bytearray(factory)
for o in (0x10, 0x8000 + 0x6000 * 2 + 0x5FF0, len(flat) - 1):
    flat[o] ^= 0xFF
flat = bytes(flat)
for room, form in ((1 << 20, "stored"), (0, "lz")):
    stream, touched = apply.splice(fw, cuts, end, factory, flat, room)
    assert bytes(pdecomp.decompress(stream, start=0)[0]) == flat
    assert envelope.check(stream) is None, envelope.check(stream)
    got = {i: f for i, _, f in touched}
    assert got[0] == "lz" and got[7] == "lz" and got[3] == form, got
    assert 4 in got, "block 4 reads the patched end of block 3"
    assert not {1, 2, 5} & set(got), got
print("ok:", touched)
