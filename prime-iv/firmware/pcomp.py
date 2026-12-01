#!/usr/bin/env python3
"""Compress a block for the newer PENTAX LZ77 container (inverse of pdecomp.py).

Not a full-file packer: it re-encodes a single run of output bytes into one
LZ77 block, so a firmware patch can replace exactly one block and leave the
rest of the stream (and the resource package offset, and the file checksum
base) byte-for-byte intact. See pdecomp.py for the stream/block format.

Block body: a u16be copymap whose 16 bits are consumed MSB-first (0 = one
literal byte, 1 = a 2-byte back-reference), repeated, then a u16be 0
terminator. Back-reference: length = (s0 & 7) + 3, or, when that is 10, keep
adding extension bytes until one is != 0xFF; offset = ((s0 & 0xF8) << 5) | s1
(a 13-bit, max 8191-byte window over the whole decompressed output so far).

compress_block(prefix, data) greedily matches `data` against the trailing
window of prefix+data and returns the block body (without the u16be
blockLength, which the caller prepends). Greedy longest-match; good enough to
match the stock encoder on near-identical code blocks.
"""
WINMAX = 0x1FFF        # 13-bit offset window (8191)
MINMATCH = 3


def _emit_len_off(length, off):
    """Encode one back-reference (s0, s1[, extension...])."""
    if length < 10:
        s0 = ((off >> 8) & 0x1F) << 3 | (length - 3)
        return bytes([s0, off & 0xFF])
    s0 = ((off >> 8) & 0x1F) << 3 | 7            # 7 -> base length 10
    out = bytearray([s0, off & 0xFF])
    rem = length - 10
    while True:
        b = min(rem, 0xFF)
        out.append(b)
        rem -= b
        if b != 0xFF:
            break
    return bytes(out)


def _best_match(buf, pos, end):
    """Longest match for buf[pos:] starting within the window; (length, off)."""
    best_len, best_off = 0, 0
    lo = max(0, pos - WINMAX)
    # scan candidate start positions; prefer the smallest offset on ties
    for start in range(pos - 1, lo - 1, -1):
        off = pos - start
        length = 0
        while pos + length < end and buf[start + length] == buf[pos + length]:
            length += 1
            if length >= 0xFFFF:
                break
        if length > best_len:
            best_len, best_off = length, off
    return best_len, best_off


def compress_block(prefix, data):
    buf = prefix + data
    pos = len(prefix)
    end = len(buf)
    body = bytearray()
    flags = []            # pending token flags for the current copymap
    tokens = bytearray()  # pending token bytes for the current copymap

    def flush():
        if not flags:
            return
        cm = 0
        for i, f in enumerate(flags):
            if f:
                cm |= 0x8000 >> i
        body.extend(bytes([cm >> 8, cm & 0xFF]))
        body.extend(tokens)
        flags.clear()
        tokens.clear()

    while pos < end:
        length, off = _best_match(buf, pos, end)
        if length >= MINMATCH:
            flags.append(1)
            tokens.extend(_emit_len_off(length, off))
            pos += length
        else:
            flags.append(0)
            tokens.append(buf[pos])
            pos += 1
        if len(flags) == 16:
            flush()
    flush()
    body.extend(b"\x00\x00")   # block terminator
    return bytes(body)


if __name__ == "__main__":
    import sys
    # self-check: round-trip a chunk of a decompressed image through
    # compress_block + pdecomp's block decoder.
    import pdecomp
    data = open(sys.argv[1], "rb").read() if len(sys.argv) > 1 else bytes(
        (i * 37 + (i >> 3)) & 0xFF for i in range(0x6000))
    prefix = data[:0x2000]
    block = compress_block(prefix, data)
    # blockLength is the payload length (the block body, terminator included);
    # the u16be length word sits before it in the stream.
    blocklen = len(block)
    src = bytes([blocklen >> 8, blocklen & 0xFF]) + block
    out = bytearray(prefix)
    pdecomp.decompress_block(out, src, 2, blocklen)
    assert bytes(out[len(prefix):]) == data, "round-trip mismatch"
    print("ok: %d bytes -> %d block bytes (%.2fx)" %
          (len(data), len(block), len(data) / len(block)))
