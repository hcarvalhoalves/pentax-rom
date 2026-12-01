#!/usr/bin/env python3
"""Apply a firmware patch to a factory PENTAX firmware .zip (PRIME IV).

    apply.py FACTORY.zip PATCH [-o OUT.zip]

PATCH is a module name in this directory (e.g. seasonal_custom_image). The
pipeline is the obvious one -- uncompress the zip, patch the flat image, and
package again:

  1. read the update file (fwdc*.bin) from the zip
  2. decompress its LZ77 stream to the flat image (pdecomp)
  3. apply the patch's EDITS to the flat image (asserting the original bytes)
  4. recompress the whole flat image (pcomp)
  5. reassemble the update file: original 0x200 header, the new stream, zero
     padding, then the trailing sections (a 2nd image + the resource package,
     which are stored uncompressed after the stream) copied unchanged
  6. restore the whole-file 32-bit LE checksum to 0 (one padding word)
  7. VERIFY the final update file decompresses back to exactly the patched
     flat image, and fwdiff it against factory: every changed byte must lie
     inside a declared EDIT (prints the effective change)
  8. write the patched zip (all other entries copied unchanged)

The trailing-section offset is read from the firmware (the first non-zero byte
after the stream, on its 0x200 boundary), so the same tool fits other PRIME IV
bodies. Patch the decompressed-image offsets; VERIFY guarantees the repackaged
firmware decompresses to exactly that.
"""
import argparse
import importlib
import struct
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "firmware"))
import pdecomp   # noqa: E402
import pcomp     # noqa: E402
import fwdiff    # noqa: E402

HDR = 0x200


def find_update(zf):
    for n in zf.namelist():
        base = n.rsplit("/", 1)[-1].lower()
        if base.startswith("fwdc") and base.endswith(".bin"):
            return n
    sys.exit("no fwdc*.bin in the zip")


def trailing_offset(src, stream_end):
    """Start of the uncompressed sections after the stream, on a 0x200 line."""
    i = stream_end
    while i < len(src) and src[i] == 0:
        i += 1
    return len(src) if i >= len(src) else i & ~0x1FF


def checksum(buf):
    s = 0
    for i in range(0, len(buf), 4):
        s = (s + struct.unpack_from("<I", buf, i)[0]) & 0xFFFFFFFF
    return s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("zip")
    ap.add_argument("patch")
    ap.add_argument("-o", "--out")
    args = ap.parse_args()

    patch = importlib.import_module(args.patch.replace(".py", ""))

    with zipfile.ZipFile(args.zip) as zf:
        name = find_update(zf)
        fw = bytes(zf.read(name))
        others = [(i, zf.read(i.filename)) for i in zf.infolist()
                  if i.filename != name]

    factory, _, _, stream_end = pdecomp.decompress(fw)
    factory = bytes(factory)
    flat = bytearray(factory)
    if patch.MODEL not in flat:
        sys.exit("firmware is not a %s image" % patch.MODEL.decode())

    for off, (orig, new) in patch.EDITS.items():
        have = struct.unpack_from("<I", flat, off)[0]
        if have == new:
            continue
        if have != orig:
            sys.exit("0x%06x: expected %08x, found %08x -- wrong firmware/version"
                     % (off, orig, have))
        struct.pack_into("<I", flat, off, new)

    tail = trailing_offset(fw, stream_end)
    stream = pcomp.compress(bytes(flat))
    pad = tail - HDR - len(stream)
    if pad < 0:
        sys.exit("recompressed stream (0x%x) overruns the trailing sections at "
                 "0x%x" % (len(stream), tail))
    out = bytearray(fw[:HDR]) + stream + bytearray(pad) + bytearray(fw[tail:])
    assert len(out) == len(fw), (len(out), len(fw))

    # restore the whole-file 32-bit LE sum to 0 via one word of the zero padding
    corr = HDR + len(stream)
    corr += (-corr) & 3
    assert corr + 4 <= tail and not any(out[corr:corr + 4]), "no free pad word"
    struct.pack_into("<I", out, corr, (-checksum(out)) & 0xFFFFFFFF)
    assert checksum(out) == 0, "checksum fixup failed"

    # VERIFY the final update file: it must decompress to exactly the patched
    # image, and (fwdiff) differ from factory only inside the declared EDITS.
    check, _, _, _ = pdecomp.decompress(bytes(out))
    if bytes(check) != bytes(flat):
        sys.exit("VERIFY failed: rebuilt image does not match the patched image")
    ranges = fwdiff.diff_ranges(factory, bytes(check))
    stray = [(s, e) for s, e in ranges
             if not all(any(o <= i < o + 4 for o in patch.EDITS)
                        for i in range(s, e))]
    if stray:
        sys.exit("VERIFY failed: changes outside EDITS at %s"
                 % ", ".join("0x%06x" % s for s, _ in stray))
    for s, e in ranges:
        print("  0x%06x  VA 0x%08x  %s -> %s" % (s, fwdiff.VA_BASE + s,
              factory[s:e].hex(), check[s:e].hex()))

    outzip = args.out or args.zip.rsplit(".", 1)[0] + "_%s.zip" % (
        patch.NAME.replace("-", "_"))
    with zipfile.ZipFile(outzip, "w", zipfile.ZIP_DEFLATED) as zf:
        for info, data in others:
            zf.writestr(info, data)
        zf.writestr(name, bytes(out))
    print("%s: stream 0x%x (pad 0x%x), checksum 0 -> %s"
          % (patch.NAME, len(stream), pad, outzip))


if __name__ == "__main__":
    main()
