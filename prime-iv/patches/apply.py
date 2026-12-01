#!/usr/bin/env python3
"""Apply a firmware patch to a factory PENTAX firmware .zip (PRIME IV).

    apply.py FACTORY.zip PATCH [-o OUT.zip] [--donor DONOR.zip]

PATCH is a module name in this directory (e.g. seasonal_custom_image). The
pipeline is the obvious one -- uncompress the zip, patch the flat image, and
package again:

  1. read the update file (fwdc*.bin) from the zip
  2. decompress its LZ77 stream to the flat image (pdecomp)
  3. apply the patch's EDITS (u32 words) and BLOBS (byte runs) to the flat
     image, asserting the original bytes. A patch that ports data from another
     body declares DONOR = (model, sha1 of the donor's fwdc file) and a
     build(donor, factory) that returns (BLOBS, RESOURCES) computed from the
     donor's and the factory's update files (.fw, .flat), so firmware bytes
     come from the user's own zips at build time instead of the repo; --donor
     names that zip. RESOURCES = {package file name: new bytes}.
  4. recompress the whole flat image (pcomp)
  5. reassemble the update file: original 0x200 header, the new stream, zero
     padding, then the trailing sections (a 2nd image + the resource package,
     which are stored uncompressed after the stream) copied unchanged, except
     the package files a patch replaces (RESOURCES; respkg.rebuild moves the
     later files up, within the padding before the trailer)
  6. restore the whole-file 32-bit LE checksum to 0 (one padding word)
  7. VERIFY the final update file decompresses back to exactly the patched
     flat image, and fwdiff it against factory: every changed byte must lie
     inside a declared EDIT or BLOB (prints the effective change)
  8. write the patched zip (all other entries copied unchanged)

The trailing-section offset is read from the firmware (the first non-zero byte
after the stream, on its 0x200 boundary), so the same tool fits other PRIME IV
bodies. Patch the decompressed-image offsets; VERIFY guarantees the repackaged
firmware decompresses to exactly that.
"""
import argparse
import hashlib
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
import respkg    # noqa: E402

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


class Firmware:
    """An update file (.fw) and its decompressed image (.flat)."""
    def __init__(self, fw, flat):
        self.fw, self.flat = fw, flat

    def file(self, name):
        """A file of the resource package, e.g. A:\\Icon\\Icon.bin."""
        b = respkg.locate(self.fw)
        o, n = next((o, n) for f, o, n in respkg.parse(self.fw) if f == name)
        return self.fw[b + o:b + o + n]


def donor(path, model, sha1):
    with zipfile.ZipFile(path) as zf:
        fw = bytes(zf.read(find_update(zf)))
    if hashlib.sha1(fw).hexdigest() != sha1:
        sys.exit("donor %s: not the firmware this patch was written for" % path)
    flat = bytes(pdecomp.decompress(fw)[0])
    if model not in flat:
        sys.exit("donor is not a %s image" % model.decode())
    return Firmware(fw, flat)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("zip")
    ap.add_argument("patch")
    ap.add_argument("-o", "--out")
    ap.add_argument("--donor")
    args = ap.parse_args()

    patch = importlib.import_module(args.patch.replace(".py", ""))
    blobs, resources = dict(getattr(patch, "BLOBS", {})), {}
    if hasattr(patch, "DONOR") and not args.donor:
        sys.exit("%s needs --donor (a %s firmware zip)"
                 % (args.patch, patch.DONOR[0].decode()))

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
    if hasattr(patch, "DONOR"):
        b, resources = patch.build(donor(args.donor, *patch.DONOR),
                                   Firmware(fw, factory))
        blobs.update(b)

    for off, (orig, new) in patch.EDITS.items():
        have = struct.unpack_from("<I", flat, off)[0]
        if have == new:
            continue
        if have != orig:
            sys.exit("0x%06x: expected %08x, found %08x -- wrong firmware/version"
                     % (off, orig, have))
        struct.pack_into("<I", flat, off, new)
    for off, (orig, new) in blobs.items():
        have = bytes(flat[off:off + len(new)])
        if have != new and have != orig:
            sys.exit("0x%06x: %d bytes not as expected -- wrong firmware/version"
                     % (off, len(new)))
        flat[off:off + len(new)] = new

    tail = trailing_offset(fw, stream_end)
    stream = pcomp.compress(bytes(flat))
    pad = tail - HDR - len(stream)
    if pad < 0:
        sys.exit("recompressed stream (0x%x) overruns the trailing sections at "
                 "0x%x" % (len(stream), tail))
    out = bytearray(fw[:HDR]) + stream + bytearray(pad) + bytearray(fw[tail:])
    if resources:
        out = bytearray(respkg.rebuild(bytes(out), resources))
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
    # ... and its trailing sections: image A and the trailer unchanged, every
    # package file the factory's but the ones RESOURCES replaces
    pb = respkg.locate(fw)
    old = {n: fw[pb + o:pb + o + z] for n, o, z in respkg.parse(fw)}
    new = {n: bytes(out[pb + o:pb + o + z]) for n, o, z in respkg.parse(bytes(out))}
    lim = pb + max(o + z for _, o, z in respkg.parse(fw))
    while fw[lim] == 0:
        lim += 1
    if out[tail:pb] != fw[tail:pb] or out[lim:] != fw[lim:]:
        sys.exit("VERIFY failed: image A or the trailer changed")
    if list(new) != list(old) or any(new[n] != resources.get(n, old[n]) for n in old):
        sys.exit("VERIFY failed: resource package files differ from the intended")
    for n in resources:
        print("  %s: %d -> %d bytes, sha1 %s" % (n, len(old[n]), len(new[n]),
              hashlib.sha1(new[n]).hexdigest()[:12]))
    ranges = fwdiff.diff_ranges(factory, bytes(check))
    declared = [(o, o + 4) for o in patch.EDITS] + [
        (o, o + len(n)) for o, (_, n) in blobs.items()]
    stray = [(s, e) for s, e in ranges
             if not all(any(o <= i < n for o, n in declared)
                        for i in range(s, e))]
    if stray:
        sys.exit("VERIFY failed: changes outside EDITS/BLOBS at %s"
                 % ", ".join("0x%06x" % s for s, _ in stray))
    for o, (_, n) in sorted(blobs.items()):     # a blob: size and hash only
        print("  0x%06x  VA 0x%08x  blob, %d bytes, sha1 %s" % (
            o, fwdiff.VA_BASE + o, len(n), hashlib.sha1(n).hexdigest()[:12]))
    for s, e in ranges:
        if any(o <= s and e <= o + len(n) for o, (_, n) in blobs.items()):
            continue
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
