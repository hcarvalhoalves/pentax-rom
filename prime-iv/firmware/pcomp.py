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
MAXBLOCK = 0x7C00        # cut a block near here (payload must stay < 0x8000)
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
        flush_group()
        block.extend(b"\x00\x00")               # block terminator
        out.append(len(block) >> 8)
        out.append(len(block) & 0xFF)
        out.extend(block)
        block.clear()

    def insert(i):
        if i + 2 < n:
            k = (mv[i] << 16) | (mv[i + 1] << 8) | mv[i + 2]
            prev[i] = head.get(k, -1)
            head[k] = i

    pos = 0
    while pos < n:
        best_len = 0
        best_off = 0
        if pos + MINMATCH <= n:
            key = (mv[pos] << 16) | (mv[pos + 1] << 8) | mv[pos + 2]
            cand = head.get(key, -1)
            lo = pos - WINMAX
            if lo < 0:
                lo = 0
            hi = pos + MAXMATCH
            if hi > n:
                hi = n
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
        if len(flags) == 16:
            flush_group()
            if len(block) >= MAXBLOCK:
                end_block()
    end_block()
    out.extend(b"\x00\x00")                      # end-of-stream marker
    return bytes(out)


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
    # cross-check the two backends agree
    assert compress(data) == _compress_py(data), "native != python"
    print("ok (%s): 0x%x bytes -> 0x%x stream (%.2fx) in %.2fs" %
          ("native" if native else "python",
           len(data), len(stream), len(data) / len(stream), dt))
