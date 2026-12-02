#!/usr/bin/env python3
"""Compress a flat image into the newer PENTAX LZ77 stream (inverse of pdecomp.py).

compress(data) returns a full stream body -- a run of blocks followed by the
u16be 0 end-marker -- that pdecomp.decompress() turns back into `data`. Place it
right after the 0x200 header. See pdecomp.py for the format.

Block body: a u16be copymap whose 16 bits are consumed MSB-first (0 = one
literal byte, 1 = a 2-byte back-reference), repeated, then a u16be 0 terminator;
the block is prefixed by its u16be length (payload, < 0x8000). Back-reference:
length = (s0 & 7) + 3, or, when that is 10, keep adding extension bytes until one
is != 0xFF; offset = ((s0 & 0xF8) << 5) | s1 (a 13-bit, max 8191-byte window over
the decompressed output so far, which may cross block boundaries).

Every factory block ends its terminator as a flagged token (map bit 1, an
offset-0 back-reference, in a new map word if the last is full), and no factory
extension byte is 0 (no length 10, no 0xFF chain ending in 0); pcomp does the
same (a match of length 10 + 255k is cut by one byte) and vendor_tokens() checks
both, since a boot decoder may stop a block on that token rather than its length.

Blocks are cut where the vendor's are: by decoded size, 0x8000 bytes for the
first and 0x6000 for each later one (every factory stream, K-1 II 2.51 and KP
1.31, has this shape; its stored 0xE000 blocks hold 0x6000 bytes too), and no
back-reference runs across a cut. The camera's boot loader that decodes this
stream from NAND is not in the image, so the stream copies the vendor's block
structure rather than relying on any decoder freedom. A back-reference may
still reach into earlier blocks, as the vendor's do.

Greedy hash-chain matcher. The hot loop is in pcomp.c, compiled on demand with
cc (a whole 32 MB image in a few seconds); if cc is unavailable it falls back to
the pure-Python _compress_py (identical output, minutes). ponytail: greedy, no
lazy matching -- a touch larger than the stock encoder, well within the slack
before the trailing sections.
"""
import ctypes
import hashlib
import os
import subprocess
import sys
import tempfile
from array import array

WINMAX = 0x1FFF          # 13-bit offset window (8191)
MINMATCH = 3
MAXMATCH = 0x800         # cap a match (bounds token size -> block size)
FIRSTOUT = 0x8000        # the vendor's blocks: the first decodes to 0x8000
BLOCKOUT = 0x6000        # bytes, every later one to 0x6000 (see compress())
CHAIN = 128              # hash-chain walk depth

_HERE = os.path.dirname(os.path.abspath(__file__))
_native = None
_native_tried = False


def _load_native():
    """Compile pcomp.c (cached by source hash) and return its function, or None."""
    global _native, _native_tried
    if _native_tried:
        return _native
    _native_tried = True
    src = os.path.join(_HERE, "pcomp.c")
    try:
        code = open(src, "rb").read()
    except OSError:
        return None
    tag = hashlib.sha1(code).hexdigest()[:12]
    ext = "dylib" if sys.platform == "darwin" else "so"
    lib = os.path.join(tempfile.gettempdir(), "pentax_pcomp_%s.%s" % (tag, ext))
    if not os.path.exists(lib):
        cc = os.environ.get("CC", "cc")
        try:
            subprocess.run([cc, "-O2", "-shared", "-fPIC", "-o", lib, src],
                           check=True, capture_output=True)
        except Exception:
            return None
    try:
        fn = ctypes.CDLL(lib).pentax_compress
        fn.argtypes = [ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_int]
        fn.restype = ctypes.c_int
        _native = fn
    except Exception:
        _native = None
    return _native


def compress(data):
    if not isinstance(data, bytes):
        data = bytes(data)
    fn = _load_native()
    if fn is not None:
        for cap in (len(data) + len(data) // 8 + 1024, len(data) * 2 + 4096):
            buf = ctypes.create_string_buffer(cap)
            rc = fn(data, len(data), buf, cap)
            if rc > 0:
                return buf.raw[:rc]
            if rc != -1:          # OOM or other; stop retrying bigger caps
                break
    return _compress_py(data)


def _emit_ref(toks, length, off):
    if length < 10:
        toks.append(((off >> 8) & 0x1F) << 3 | (length - 3))
        toks.append(off & 0xFF)
        return
    toks.append(((off >> 8) & 0x1F) << 3 | 7)      # 7 -> base length 10
    toks.append(off & 0xFF)
    rem = length - 10
    while True:
        b = min(rem, 0xFF)
        toks.append(b)
        rem -= b
        if b != 0xFF:
            break


def _compress_py(data):
    n = len(data)
    mv = data
    out = bytearray()
    head = {}
    prev = array('i', bytes(4 * n)) if n else array('i')
    for i in range(n):
        prev[i] = -1

    block = bytearray()
    flags = []
    toks = bytearray()

    def flush_group():
        if not flags:
            return
        cm = 0
        for i, f in enumerate(flags):
            if f:
                cm |= 0x8000 >> i
        block.append(cm >> 8)
        block.append(cm & 0xFF)
        block.extend(toks)
        flags.clear()
        toks.clear()

    def end_block():
        if len(flags) == 16:
            flush_group()
        flags.append(1)                         # terminator: a flagged
        toks.extend(b"\x00\x00")                # offset-0 token, as the vendor's
        flush_group()
        if len(block) >= 0x8000:
            raise ValueError("block payload 0x%x does not fit" % len(block))
        out.append(len(block) >> 8)
        out.append(len(block) & 0xFF)
        out.extend(block)
        block.clear()

    def insert(i):
        if i + 2 < n:
            k = (mv[i] << 16) | (mv[i + 1] << 8) | mv[i + 2]
            prev[i] = head.get(k, -1)
            head[k] = i

    pos, lim = 0, FIRSTOUT
    while pos < n:
        best_len = 0
        best_off = 0
        if pos + MINMATCH <= n:
            key = (mv[pos] << 16) | (mv[pos + 1] << 8) | mv[pos + 2]
            cand = head.get(key, -1)
            lo = pos - WINMAX
            if lo < 0:
                lo = 0
            hi = min(pos + MAXMATCH, n, lim)      # no match across a cut
            depth = 0
            while cand >= lo and depth < CHAIN:
                a = cand
                b = pos
                while b < hi and mv[a] == mv[b]:
                    a += 1
                    b += 1
                length = a - cand
                if length > best_len:
                    best_len = length
                    best_off = pos - cand
                cand = prev[cand]
                depth += 1
        if best_len >= 10 and (best_len - 10) % 0xFF == 0:
            best_len -= 1                         # no extension byte 0
        if best_len >= MINMATCH:
            _emit_ref(toks, best_len, best_off)
            flags.append(1)
            end = pos + best_len
            while pos < end:
                insert(pos)
                pos += 1
        else:
            toks.append(mv[pos])
            flags.append(0)
            insert(pos)
            pos += 1
        if pos == lim:                            # block cut
            end_block()
            lim += BLOCKOUT
        elif len(flags) == 16:
            flush_group()
    if flags or block:
        end_block()
    out.extend(b"\x00\x00")                      # end-of-stream marker
    return bytes(out)


def block_outputs(stream):
    """Decoded size of each block of a stream body (pdecomp format)."""
    import pdecomp
    p, out, sizes = 0, bytearray(), []
    while True:
        n = stream[p] << 8 | stream[p + 1]
        p += 2
        if n == 0:
            return sizes
        a = len(out)
        if n == 0xE000:
            out += stream[p:p + 0x6000]
            p += 0x6000
        else:
            pdecomp.decompress_block(out, stream, p, n)
            p += n
        sizes.append(len(out) - a)


def vendor_shape(stream):
    """True if every block but the last decodes to 0x8000 (the first) or
    0x6000 bytes, as in the factory streams."""
    s = block_outputs(stream)
    return all(n == (FIRSTOUT if i == 0 else BLOCKOUT) for i, n in enumerate(s[:-1]))


def vendor_tokens(stream):
    """True if, as in every factory stream, each block's terminator sits under
    a map bit of 1 and no back-reference has an extension byte 0."""
    p = 0
    while True:
        n = stream[p] << 8 | stream[p + 1]
        p += 2
        if n == 0:
            return True
        if n == 0xE000:
            p += 0x6000
            continue
        end, q, mask, cmap = p + n - 2, p, 0, 0
        while q < end:
            if mask == 0:
                cmap, mask = stream[q] << 8 | stream[q + 1], 0x8000
                q += 2
                continue
            if cmap & mask:
                s0 = stream[q]
                q += 2
                if s0 & 7 == 7:
                    while True:
                        b = stream[q]
                        q += 1
                        if b == 0:
                            return False
                        if b != 0xFF:
                            break
            else:
                q += 1
            mask >>= 1
        if q != end or not cmap & mask:  # the 00 00 at end needs a 1 bit
            return False
        p += n


if __name__ == "__main__":
    import time
    sys.path.insert(0, _HERE)
    import pdecomp
    data = open(sys.argv[1], "rb").read() if len(sys.argv) > 1 else bytes(
        (i * 37 + (i >> 3)) & 0xFF for i in range(0x20000))
    native = _load_native() is not None
    t = time.time()
    stream = compress(data)
    dt = time.time() - t
    out, *_ = pdecomp.decompress(bytes(0x200) + stream, start=0x200)
    assert bytes(out) == data, "round-trip mismatch"
    assert vendor_shape(stream), "blocks not cut like the vendor's"
    assert vendor_tokens(stream), "terminator or extension byte unlike the vendor's"
    # cross-check the two backends agree
    assert compress(data) == _compress_py(data), "native != python"
    print("ok (%s): 0x%x bytes -> 0x%x stream (%.2fx) in %.2fs" %
          ("native" if native else "python",
           len(data), len(stream), len(data) / len(stream), dt))
