#!/usr/bin/env python3
"""Pentax firmware (de)obfuscator, little-endian "Copyright @ 0x124" variant.

The scheme is a keyed XOR, so it is its own inverse: running this on an
encrypted image decrypts it, running it on a plain image re-encrypts it
byte-for-byte.  The 16-byte IV lives at 0x100 (and at partSize+0) and is
never itself transformed, so the same key is recoverable from either form.

Port of twang2218/pentax-firmware-tool (GPL-2.0), itself based on
MooseV2's and svenpeter42's work for the PHDK project.

Usage: pcrypt.py <in.bin> <out.bin>

  unzip -p k3ll_v112.zip fwdc230b.bin > fw.bin
  python3 pcrypt.py fw.bin fw_plain.bin
"""
import sys
import numpy as np

M = 0xFFFFFFFF
BLOCK = 0x80
KEYN = 0x20


def calc_key(iv):
    tmp = [0] * 4
    tmp[0] = (iv[0] + (~iv[2] & M)) & M
    tmp[1] = (iv[1] + (~iv[3] & M)) & M
    tmp[2] = ~tmp[0] & M
    tmp[3] = ~tmp[1] & M
    key = [0] * KEYN
    for i in range(4):
        for j in range(4):
            key[i + 8 * j + 0] = (tmp[i] + iv[j] - 1) & M
            key[i + 8 * j + 4] = (tmp[i] - iv[j] - 1) & M
    return key


def mangle(words, base, off_iv, off_start, length):
    """XOR one region in place. words: uint32 view. Offsets/lengths in bytes."""
    if off_start % BLOCK or length % BLOCK:
        sys.exit('region must be 0x80-aligned')
    iv = [int(words[(base + off_iv) // 4 + k]) for k in range(4)]
    key = np.array(calc_key(iv), dtype=np.uint32)

    nblk = length // BLOCK
    blk_off = (np.arange(nblk, dtype=np.uint32) * BLOCK) + np.uint32(off_start)
    keystream = key[None, :] - blk_off[:, None]

    start = (base + off_start) // 4
    region = words[start:start + nblk * KEYN].reshape(nblk, KEYN)
    region ^= keystream


def transform(data):
    size = len(data)
    words = np.frombuffer(memoryview(data), dtype='<u4')

    if bytes(data[0x124:0x124 + 9]) != b'Copyright':
        sys.exit('not the little-endian "Copyright @ 0x124" variant')

    part = 0x02000000 if (size > 0x02000000 + 20 and
                          bytes(data[0x02000000 + 10:0x02000000 + 19]) == b'Copyright') \
        else 0x01000000

    mangle(words, 0, 0x100, 0x000, 0x100)
    mangle(words, 0, 0x100, 0x200, part - 0x200)
    mangle(words, part, 0x000, 0x080, size - part - 0x80)
    return part


def main(inp, outp):
    data = bytearray(open(inp, 'rb').read())
    part = transform(data)
    open(outp, 'wb').write(data)
    print(f'{inp} -> {outp}  size=0x{len(data):x} partSize=0x{part:x}')


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
