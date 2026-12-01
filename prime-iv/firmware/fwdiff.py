#!/usr/bin/env python3
"""Diff two PENTAX firmwares at the DECOMPRESSED image level.

    fwdiff.py A B        # A, B each a firmware .zip or an fwdc*.bin

Decompresses each and reports the byte ranges that differ in the flat image --
the *effective* change, independent of how each was compressed. This is the
reproducible way to see what a patch actually did: decompression is
deterministic, so the same inputs always give the same ranges, and a no-op
repack (same image, a different-but-valid LZ77 encoding) shows zero differences
here even though the packed bytes differ.

Exit status is the number of changed regions (0 = images identical), so it
doubles as a check in scripts.
"""
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pdecomp   # noqa: E402

VA_BASE = 0x40000000   # the flat image loads here; file offset = VA - this


def flat(path):
    data = Path(path).read_bytes()
    if data[:2] == b"PK":                       # a zip
        zf = zipfile.ZipFile(path)
        name = next(n for n in zf.namelist()
                    if "fwdc" in n.lower() and n.lower().endswith(".bin"))
        data = zf.read(name)
    if data[:7] == b"PENTAX ":                   # a compressed update file
        out, *_ = pdecomp.decompress(data)
        return bytes(out)
    return bytes(data)                           # already a flat image


def diff_ranges(a, b):
    n = min(len(a), len(b))
    ranges = []
    i = 0
    while i < n:
        if a[i] != b[i]:
            j = i
            while j < n and a[j] != b[j]:
                j += 1
            ranges.append((i, j))
            i = j
        else:
            i += 1
    return ranges


def main():
    if len(sys.argv) != 3:
        sys.exit("usage: fwdiff.py A B   (each a firmware .zip or fwdc*.bin)")
    a, b = flat(sys.argv[1]), flat(sys.argv[2])
    if len(a) != len(b):
        print("image sizes differ: 0x%x vs 0x%x" % (len(a), len(b)))
    ranges = diff_ranges(a, b)
    for s, e in ranges:
        print("0x%06x  VA 0x%08x  %2d B  %s -> %s"
              % (s, VA_BASE + s, e - s, a[s:e].hex(), b[s:e].hex()))
    total = sum(e - s for s, e in ranges)
    print("%d changed region(s), %d byte(s)" % (len(ranges), total))
    sys.exit(min(len(ranges), 255))


if __name__ == "__main__":
    main()
