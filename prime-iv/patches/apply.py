#!/usr/bin/env python3
"""Apply a firmware patch to a factory PENTAX firmware .zip (PRIME IV).

    apply.py FACTORY.zip PATCH [-o OUT.zip]

PATCH is a module name in this directory (e.g. seasonal_custom_image). The
pipeline is the obvious one -- uncompress, patch the flat image, compress and
package again -- done per block so unchanged blocks are copied verbatim and the
second image / resource package / overall file size stay byte-exact:

  1. read the update file (fwdc*.bin) from the zip
  2. decompress it to the 32 MB flat image (pdecomp)
  3. apply the patch's EDITS to the flat image (asserting the original bytes)
  4. re-emit the LZ77 stream, re-compressing only the blocks whose output the
     edits touch (pcomp) and copying the rest
  5. reassemble the update file: original header, new stream, zero padding up to
     the trailing sections, then the original second image + resource package
     unchanged
  6. VERIFY the rebuilt update file decompresses back to exactly the patched
     flat image
  7. fix the whole-file 32-bit LE checksum back to 0 (adjust one padding word)
  8. write the patched zip (all other entries copied unchanged)

The trailing-section offset is taken from the firmware itself (the second
"PENTAX" image's a55a5aa5 header), not hard-coded, so the same tool fits other
PRIME IV bodies whose layout differs.

ponytail: pcomp is a plain greedy matcher (slow, a few seconds per changed
block); fine for localized patches. If VERIFY ever fails -- a patched byte is
read by a later back-reference -- it raises rather than ship a wrong image.
"""
import argparse
import importlib
import io
import struct
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "firmware"))
import pdecomp   # noqa: E402
import pcomp     # noqa: E402

HDR = 0x200
RAW_MARKER = pdecomp.RAW_MARKER
RAWLEN = 0x6000
WINDOW = 0x2000   # >= the 8191-byte back-ref window, for the re-encode prefix


def find_update(zf):
    for n in zf.namelist():
        base = n.rsplit("/", 1)[-1].lower()
        if base.startswith("fwdc") and base.endswith(".bin"):
            return n
    sys.exit("no fwdc*.bin in the zip")


def parse_blocks(src):
    """Decompress, recording (cstart, cend, ostart, oend, is_raw) per block."""
    out = bytearray()
    blocks = []
    p = HDR
    while p + 2 <= len(src):
        bl = (src[p] << 8) | src[p + 1]
        if bl == 0:
            break
        cstart = p
        ostart = len(out)
        p += 2
        if bl == RAW_MARKER:
            out += src[p:p + RAWLEN]
            p += RAWLEN
            blocks.append((cstart, p, ostart, len(out), True))
        else:
            p = pdecomp.decompress_block(out, src, p, bl)
            blocks.append((cstart, p, ostart, len(out), False))
    return bytes(out), blocks, p + 2   # p+2 = past the 0 end-marker


def trailing_offset(src, stream_end):
    """Start of the sections after the LZ77 stream (2nd image, resources).

    The stream is followed by zero padding, then the trailing sections on a
    0x200 boundary. Find the first non-zero byte and align down, so everything
    from there (and its section alignment) is preserved byte-for-byte.
    """
    i = stream_end
    while i < len(src) and src[i] == 0:
        i += 1
    if i >= len(src):
        return len(src)
    return i & ~0x1FF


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
    edits = patch.EDITS

    with zipfile.ZipFile(args.zip) as zf:
        name = find_update(zf)
        fw = bytearray(zf.read(name))
        others = [(i, zf.read(i.filename)) for i in zf.infolist()
                  if i.filename != name]

    flat_orig, blocks, stream_end = parse_blocks(fw)
    flat = bytearray(flat_orig)
    if patch.MODEL not in flat:
        sys.exit("firmware is not a %s image" % patch.MODEL.decode())

    for off, (orig, new) in edits.items():
        have = struct.unpack_from("<I", flat, off)[0]
        if have == new:
            continue
        if have != orig:
            sys.exit("0x%06x: expected %08x, found %08x -- wrong firmware/version"
                     % (off, orig, have))
        struct.pack_into("<I", flat, off, new)

    tail = trailing_offset(fw, stream_end)
    touched = sorted(off for off in edits)

    def block_touched(ostart, oend):
        return any(ostart <= off < oend for off in touched)

    # re-emit the stream, re-compressing only blocks the edits land in
    stream = bytearray()
    reenc = 0
    for cstart, cend, ostart, oend, is_raw in blocks:
        if not block_touched(ostart, oend):
            stream += fw[cstart:cend]
            continue
        reenc += 1
        data = bytes(flat[ostart:oend])
        if is_raw:
            stream += bytes([RAW_MARKER >> 8, RAW_MARKER & 0xFF]) + data
        else:
            prefix = bytes(flat[max(0, ostart - WINDOW):ostart])
            body = pcomp.compress_block(prefix, data)
            stream += struct.pack(">H", len(body)) + body
    stream += b"\x00\x00"   # end-of-stream marker
    print("re-encoded %d of %d blocks; new stream 0x%x (was 0x%x)"
          % (reenc, len(blocks), len(stream), stream_end - HDR))

    pad = tail - HDR - len(stream)
    if pad < 0:
        sys.exit("patched stream (0x%x) overruns the trailing section at 0x%x"
                 % (len(stream), tail))
    out = bytearray(fw[:HDR]) + stream + bytearray(pad) + bytearray(fw[tail:])
    assert len(out) == len(fw), (len(out), len(fw))

    # VERIFY: the rebuilt update file must decompress to exactly the patched flat
    check, _, _ = parse_blocks(out)
    if check != bytes(flat):
        sys.exit("VERIFY failed: a patched byte is read by a later back-reference"
                 " -- widen the re-encode set")

    # restore the whole-file 32-bit LE sum to 0 via one padding word
    corr = HDR + len(stream)                      # first byte of the zero pad
    corr += (-corr) & 3                           # align to 4
    assert corr + 4 <= tail and not any(out[corr:corr + 4]), "no free pad word"
    delta = checksum(out)
    struct.pack_into("<I", out, corr, (-delta) & 0xFFFFFFFF)
    assert checksum(out) == 0, "checksum fixup failed"

    outzip = args.out or args.zip.rsplit(".", 1)[0] + "_%s.zip" % (
        patch.NAME.replace("-", "_"))
    with zipfile.ZipFile(outzip, "w", zipfile.ZIP_DEFLATED) as zf:
        for info, data in others:
            zf.writestr(info, data)
        zf.writestr(name, bytes(out))
    print("wrote %s  (%s)" % (outzip, patch.DESCRIPTION))


if __name__ == "__main__":
    main()
