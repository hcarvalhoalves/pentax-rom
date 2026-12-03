#!/usr/bin/env python3
"""Decompress newer PENTAX firmware (the LZ77 container, e.g. K-1 II).

This is a different format from the K-3 II's XOR obfuscation. Recognisable by:
  * a plaintext "PENTAX ..." header at offset 0
  * the 32-bit little-endian sum over the WHOLE RAW FILE being 0
  * a non-zero u16 at 0x1F6, and the a55a5aa5 magic at 0x1F8

Stream layout, starting at 0x200: a series of blocks, each
    u16be blockLength      (0 = end of stream)
    <blockLength bytes>    (LZ77 payload, ending with a u16be 0 terminator)

Within a block, a u16be copymap is read, then its 16 bits are consumed MSB
first: 0 = emit one literal byte, 1 = a 2-byte back-reference
    length = (s0 & 0x07) + 3          (10 means "extended", keep adding)
    offset = ((s0 & 0xF8) << 5) | s1  (13-bit window)
Back-references may overlap the write cursor, so the copy is byte-by-byte.

Port of the decompressor in twang2218/pentax-firmware-tool (GPL-2.0).

Usage: prime-iv/firmware/pdecomp.py <in.bin> <out.bin>
"""
import struct
import sys

BLOCK_START = 0x200


def decompress_block(dest, src, p, blocklen):
    end = p + blocklen - 2
    copymask, copymap = 0, 0
    while p < end:
        if copymask == 0:
            copymap = (src[p] << 8) | src[p + 1]
            p += 2
            copymask = 0x8000
            continue
        if copymap & copymask:
            s0, s1 = src[p], src[p + 1]
            p += 2
            length = (s0 & 0x07) + 3
            if length == 10:
                while True:
                    b = src[p]
                    length += b
                    p += 1
                    if b != 0xFF:
                        break
            off = ((s0 & 0xF8) << 5) | s1
            if off == 0:
                raise ValueError('zero back-reference offset at 0x%x' % p)
            start = len(dest) - off
            if start < 0:
                raise ValueError('back-reference before start at 0x%x' % p)
            for i in range(length):          # may overlap; must be byte-wise
                dest.append(dest[start + i])
        else:
            dest.append(src[p])
            p += 1
        copymask >>= 1
    if (src[p] << 8) | src[p + 1] != 0:
        raise ValueError('missing block terminator at 0x%x' % p)
    return p + 2


# A blockLength of 0xE000 means "a raw, uncompressed block follows", whose
# size is model-dependent and not stored in the stream. pfwtool knows 0xC002
# (K-S1) and 0x6000 (K-S2). The K-1 II uses 0x6000, established by decoding
# the whole stream with each candidate: only 0x6000 reaches the end-of-stream
# marker, and it lands on exactly 0x02000000 bytes.
RAW_MARKER = 0xE000
RAW_SIZES = (0x6000, 0xC002, 0x8000, 0x4000, 0x2000, 0xFFFE)


def decompress(src, start=BLOCK_START, rawlen=0x6000, cuts=None):
    """(image, LZ blocks, stored blocks, stream end). CUTS, a list, gets
    (stream offset, image offset) of each block's start."""
    out = bytearray()
    p = start
    blocks = raws = 0
    while p + 2 <= len(src):
        blocklen = (src[p] << 8) | src[p + 1]
        p += 2
        if blocklen == 0:
            break
        if cuts is not None:
            cuts.append((p - 2, len(out)))
        if blocklen == RAW_MARKER:
            out += src[p:p + rawlen]
            p += rawlen
            raws += 1
            continue
        if blocklen > 0x8000:
            raise ValueError('implausible block length 0x%x at 0x%x' % (blocklen, p - 2))
        if p + blocklen > len(src):
            raise ValueError('truncated block at 0x%x' % (p - 2))
        decompress_block(out, src, p, blocklen)
        p += blocklen
        blocks += 1
    return out, blocks, raws, p


def autodetect(src):
    """Return the raw-block size that decodes the whole stream, or None."""
    for n in RAW_SIZES:
        try:
            out, blocks, raws, p = decompress(src, rawlen=n)
            if blocks:
                return n, out, blocks, raws, p
        except Exception:
            continue
    return None


def main(inp, outp):
    d = open(inp, 'rb').read()
    n = len(d) // 4
    chk = sum(struct.unpack('<%dI' % n, d[:n * 4])) & 0xFFFFFFFF
    print('input  : %s  size=0x%x  sum32=0x%08x %s'
          % (inp, len(d), chk, '(ok)' if chk == 0 else '(UNEXPECTED - not this format?)'))
    got = autodetect(d)
    if not got:
        sys.exit('could not find a raw-block size that decodes the whole stream')
    rawlen, out, blocks, raws, consumed = got
    print('output : %d lz blocks + %d raw blocks (raw size 0x%x), 0x%x bytes '
          '(%.2fx expansion), input consumed to 0x%x'
          % (blocks, raws, rawlen, len(out), len(out) / max(len(d), 1), consumed))
    open(outp, 'wb').write(out)
    print('wrote', outp)


if __name__ == '__main__':
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
