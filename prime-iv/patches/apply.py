#!/usr/bin/env python3
"""Apply firmware patches to a factory PENTAX firmware .zip (PRIME IV).

    ./patch.py FACTORY.zip PATCH [PATCH...] [-o OUT.zip]     (repository root)
    ./patch.py FACTORY.zip --list

This is the PRIME IV patch backend of the root patch.py (interface:
PATCHING.md, "Adding a generation": available() and apply() below); run
directly, `apply.py FACTORY.zip PATCH... [-o OUT.zip]` does the same.

Each PATCH is a module of the body's folder: k1/ (K-1 Mark II) or kp/ (KP),
e.g. seasonal_custom_image (k1/seasonal_custom_image.py). Only the folder of
the firmware's body is searched, so a patch cannot be applied to the other
camera; common/ holds code both bodies' patches import (not patches).
Several make a patch set, applied in the order given: each patch's original
bytes are checked against the image as the earlier ones left it, and its
build() sees that image and their resource files. Patches of a set must not
overlap: two that change the same image byte (EDITS, BLOBS, cave data) or the
same resource-package file are refused before anything is written. The
pipeline: uncompress the zip, patch the flat image, and package again, keeping
every factory stream block the patches do not reach byte for byte:

  1. read the update file (fwdc*.bin) from the zip
  2. decompress its LZ77 stream to the flat image (pdecomp)
  3. apply each patch's EDITS (u32 words) and BLOBS (byte runs) to the flat
     image, asserting the original bytes. A patch whose data depends on the
     factory image (tables it copies and extends, the resource package)
     defines build(factory), which returns (BLOBS, RESOURCES) computed from the
     factory's update file and image (.fw, .flat). RESOURCES = {package file
     name: new bytes}.
  4. splice the stream: each factory block that still decodes to the patched
     image is copied verbatim; the others (their bytes changed, or they
     back-reference changed bytes in the 0x1FFF before them) are redone as
     stored 0xE000 blocks (the factory's own raw form, 0x6000 bytes) while
     the slack before the trailing sections lasts, else re-encoded by pcomp.
     No patch: the factory stream, so noop_repack writes the factory file
  5. reassemble the update file: original 0x200 header (the KP summary words
     +0x38, +0xA0..+0xB0 recomputed, header_words), the new stream, zero
     padding, then the trailing sections (a 2nd image + the resource package,
     which are stored uncompressed after the stream) copied unchanged, except
     the package files a patch replaces (RESOURCES; respkg.rebuild moves the
     later files up, within the padding before the trailer)
  6. restore the whole-file 32-bit LE checksum to 0 (the file's last word,
     the factory's own correction word)
  7. VERIFY the stream is inside the factory envelope (envelope.py, rules
     E1-E8: block sizes, LZ block lengths, terminators, extension bytes, the
     body's image length, zeros after the stream), naming the rule it breaks;
     VERIFY the camera's own update checks pass (camera_checks: size, type,
     project marks, whole-file sum, the sub-MCU image, the 16 MiB flashed);
     VERIFY the final update file decompresses back to exactly the patched
     flat image, and fwdiff it against factory: every changed byte must lie
     inside a declared EDIT or BLOB of one of the patches (prints the
     effective change)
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
import envelope  # noqa: E402
import fwdiff    # noqa: E402
import respkg    # noqa: E402
sys.path.insert(0, str(HERE.parents[1]))
from detect import find_update, generation   # noqa: E402
sys.path.insert(0, str(HERE))      # the patches: k1.NAME, kp.NAME, common.*

FOLDERS = {"K-1 Mark II": "k1", "KP": "kp"}   # body (detect.py) -> patch folder
RENAMED = {"kp_custom_image_k1": "kp/seasonal_custom_image",   # earlier names
           "custom_image_k1": "kp/seasonal_custom_image",
           "log_custom_image_kp": "kp/log_custom_image"}
REMOVED = dict.fromkeys(("serial_shell", "serial_shell_kp"), "removed: enable the "
                        "shell with Development Menu page 6, SERIAL INPUT EN (see "
                        "prime-iv/emulator/EMULATION.md, Serial console shell)")

HDR = 0x200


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


FLASHED = 0x200 + 128 * 0x20000   # the updater writes file[0x200:FLASHED] to NAND
# Logical blocks 0x3C..0x3F (file 0x780200..) are what block 0's page 1, the
# boot block's sram-code LUT, names (FACT: the updater and the KP's SD Writer);
# every factory stream ends far below, so the stream stays out (INF).
SRAM_AREA = 0x200 + 0x3C * 0x20000
SIZE = 0x1201610   # the loader's literal file size, KP and K-1 II alike


def splice(fw, cuts, stream_end, factory, flat, room):
    """The new stream: the factory's blocks (CUTS, from pdecomp) copied
    verbatim, except those that no longer decode to FLAT. A block's decode
    depends on its own bytes and the 0x1FFF bytes before it (its
    back-references reach into earlier blocks, as ~100k of the factory's do),
    so a block is redone when its range changed, or when it reads changed
    bytes behind it. A redone block of 0x6000 bytes is stored (the factory's
    own 0xE000 form) while ROOM, the slack before the trailing sections,
    lasts; otherwise it is re-encoded by pcomp with the patched image behind
    it. Returns (stream, [(block, image offset, form)])."""
    cuts = cuts + [(stream_end - 2, len(factory))]
    pieces, touched = [], []
    for i, ((p, a), (q, b)) in enumerate(zip(cuts, cuts[1:])):
        lo = max(0, a - pcomp.WINMAX)
        if factory[lo:b] == flat[lo:b]:
            pieces.append(fw[p:q])
            continue
        if factory[a:b] == flat[a:b]:      # same bytes, changed history
            out, n = bytearray(flat[lo:a]), fw[p] << 8 | fw[p + 1]
            if n == pdecomp.RAW_MARKER:
                out += fw[p + 2:q]
            else:
                pdecomp.decompress_block(out, fw, p + 2, n)
            if out[a - lo:] == flat[a:b]:
                pieces.append(fw[p:q])
                continue
        if b - a == 0x6000 and room >= 0x6002 - (q - p):
            new, form = b"\xe0\x00" + flat[a:b], "stored"
        else:   # ponytail: compresses the whole prefix (seconds) to get its last block
            s, k = pcomp.compress(flat[:b]), 0
            while s[k] << 8 | s[k + 1]:
                last, k = k, k + 2 + (s[k] << 8 | s[k + 1])
            new, form = s[last:k], "lz"
        room -= len(new) - (q - p)
        pieces.append(new)
        touched.append((i, a, form))
    pieces.append(b"\0\0")
    redone = {t[0] for t in touched}
    keep = [k for k in range(len(cuts) - 1) if k not in redone]
    assert (b"".join(pieces[k] for k in keep) ==
            b"".join(fw[cuts[k][0]:cuts[k + 1][0]] for k in keep)), "splice"
    return b"".join(pieces), touched


def header_words(f, flat, end):
    """KP header words that summarise the stream and image, as the factory
    computes them (prime-iv/firmware/ARCHITECTURE.md, "The user update"):
    {offset: value} for update file F, its image FLAT, stream end END (incl.
    the end marker). FACT on KP 1.11/1.30/1.31; the +0x38 constant is fitted
    on those three (INF). The K-1 II's words do not follow them (0 at
    +0xA0..+0xB0), so apply() rewrites a word only where the stock file's
    value already matches. Nothing in the camera reads them."""
    s = lambda b: sum(b) & 0xFFFFFFFF   # noqa: E731
    return {0x38: (s(flat[0x300000:]) + 0xFF * 0x2FFFF8) & 0xFFFFFFFF,
            0xA0: end - HDR, 0xA4: s(f[HDR:end]),
            0xA8: HDR, 0xAC: 0x100B8, 0xB0: s(flat[:0x100B8])}


def camera_checks(f):
    """The checks the camera's own updater makes on the file before it
    flashes (KP 1.31 LoadFirmwareForUser 0x405F8158 and the validity check
    0x405F6AE4 called by UpdateFirmwareForUser 0x405F840C; the K-1 II's
    FUN_40517228 / FUN_40515C1C; prime-iv/firmware/ARCHITECTURE.md,
    "The user update"). Returns what fails."""
    u16 = lambda o: struct.unpack_from("<H", f, o)[0]   # noqa: E731
    u32 = lambda o: struct.unpack_from("<I", f, o)[0]   # noqa: E731
    proj, bad = u32(0x18), []
    marks = struct.pack("<II", proj * 0x10001, 0xA55A5AA5)
    if len(f) != SIZE:
        bad.append("size 0x%x, the camera wants 0x%x" % (len(f), SIZE))
    if u16(0x24) != 2:
        bad.append("firmware type %d, the user update wants 2" % u16(0x24))
    if not u16(0x1F6):
        bad.append("not marked compressed (+0x1F6)")
    if f[0x1F8:0x200] != marks or f[len(f) - 0x10:len(f) - 8] != marks:
        bad.append("project marks at 0x1F8 / end-0x10")
    if f[-4:] != b"\xff" * 4 and checksum(f):
        bad.append("whole-file sum 0x%08x" % checksum(f))
    cpu = f[u32(0x3C):u32(0x3C) + u32(0x40)]            # sub-MCU image
    if u16(0x1F4):
        cpu = bytes(pdecomp.decompress(cpu, start=0)[0])
    if (len(cpu) != 0x20000 or cpu[0x80:0x84] != f[0x18:0x1C]
            or any(cpu[o:o + 8] != marks for o in (0x70, 0x10000, 0x1FFC0))):
        bad.append("sub-MCU image: size, project or marks")
    elif cpu[0x7C:0x80] != b"\xff" * 4 and sum(
            struct.unpack(">%dI" % (len(cpu) // 4), cpu)) & 0xFFFFFFFF:
        bad.append("sub-MCU image: big-endian sum not 0")
    if pdecomp.decompress(f)[3] > FLASHED:
        bad.append("stream ends past the 16 MiB the updater flashes")
    return bad


class Firmware:
    """An update file (.fw) and its decompressed image (.flat); `resources`
    holds the package files earlier patches of a set replaced."""
    def __init__(self, fw, flat, resources=None):
        self.fw, self.flat, self.resources = fw, flat, resources or {}

    def file(self, name):
        """A file of the resource package, e.g. A:\\Icon\\Icon.bin."""
        if name in self.resources:
            return self.resources[name]
        b = respkg.locate(self.fw)
        o, n = next((o, n) for f, o, n in respkg.parse(self.fw) if f == name)
        return self.fw[b + o:b + o + n]


def spans(patch, blobs):
    """The image byte ranges a patch changes: its EDITS words and BLOBS."""
    return ([(o, o + 4) for o in patch.EDITS] +
            [(o, o + len(n)) for o, (_, n) in blobs.items()])


def overlap(a, b):
    """First pair of overlapping ranges between two span lists, or None."""
    a, b = sorted(a), sorted(b)
    i = j = 0
    while i < len(a) and j < len(b):
        if a[i][0] < b[j][1] and b[j][0] < a[i][1]:
            return a[i], b[j]
        if a[i][1] <= b[j][1]:
            i += 1
        else:
            j += 1
    return None


def folder(fw):
    """(body, patch folder) of an update file."""
    body = generation(fw[:HDR])[1]
    if body not in FOLDERS:
        sys.exit("no patches for the PENTAX %s" % body)
    return body, FOLDERS[body]


def load(fw, name):
    """The patch module NAME (`log_custom_image`, `kp/log_custom_image` or a
    .py path) from the folder of FW's body; exits naming the camera a patch
    of the other body belongs to."""
    body, mine = folder(fw)
    stem, d = Path(name).stem, Path(name).parent.name
    if stem in REMOVED:
        sys.exit("%s: %s" % (name, REMOVED[stem]))
    if d in ("", mine) and (HERE / mine / (stem + ".py")).is_file():
        return importlib.import_module("%s.%s" % (mine, stem))
    owners = [b for b, f in FOLDERS.items() if (HERE / f / (stem + ".py")).is_file()
              and d in ("", f)]
    if owners:
        sys.exit("%s is a PENTAX %s patch (prime-iv/patches/%s/); this firmware "
                 "is a PENTAX %s -- see patch.py FIRMWARE --list"
                 % (name, owners[0], FOLDERS[owners[0]], body))
    sys.exit("no patch %s for the PENTAX %s (prime-iv/patches/%s/)%s -- see "
             "patch.py FIRMWARE --list" % (name, body, mine, (
                 "; renamed %s" % RENAMED[stem]) if stem in RENAMED else ""))


def available(fw):
    """Backend interface: [(name, description)] of the patch modules in the
    body's folder that apply to this update file (MODEL in its image, every
    EDITS word the original or already patched)."""
    flat = bytes(pdecomp.decompress(fw)[0])
    out = []
    for p in sorted((HERE / folder(fw)[1]).glob("*.py")):
        m = load(fw, p.stem)
        if not hasattr(m, "EDITS") or m.MODEL not in flat:
            continue
        if all(struct.unpack_from("<I", flat, o)[0] in w
               for o, w in m.EDITS.items()):
            out.append((p.stem, m.DESCRIPTION))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("zip")
    ap.add_argument("patch", nargs="+", help="patch modules, applied in order")
    ap.add_argument("-o", "--out")
    args = ap.parse_args()
    apply(args.zip, args.patch, args.out)


def apply(zip_path, names, out_path=None):
    """Backend interface: write ZIP with the patch modules NAMES applied, in
    order, to OUT_PATH (default ZIP_<names>.zip); returns the path. Exits
    with a message on any refusal, writing nothing."""
    with zipfile.ZipFile(zip_path) as zf:
        name = find_update(zf)
        fw = bytes(zf.read(name))
        others = [(i, zf.read(i.filename)) for i in zf.infolist()
                  if i.filename != name]
    patches = [load(fw, p) for p in names]
    if len({p.NAME for p in patches}) != len(patches):
        sys.exit("a patch is listed twice")

    cuts = []
    factory, _, _, stream_end = pdecomp.decompress(fw, cuts=cuts)
    factory = bytes(factory)
    flat = bytearray(factory)
    blobs, resources, done = {}, {}, []   # done: (patch, spans, files)
    for patch in patches:
        if patch.MODEL not in flat:
            sys.exit("%s: firmware is not a %s image"
                     % (patch.NAME, patch.MODEL.decode()))
        pblobs, pres = dict(getattr(patch, "BLOBS", {})), {}
        if hasattr(patch, "build"):     # sees the earlier patches' image and files
            b, pres = patch.build(Firmware(fw, bytes(flat), dict(resources)))
            pblobs.update(b)
        mine = spans(patch, pblobs)
        for other, theirs, files in done:   # a set must not overlap
            hit = overlap(mine, theirs)
            if hit:
                sys.exit("%s and %s both change 0x%06x..0x%06x (VA 0x%08x)"
                         % (other.NAME, patch.NAME, max(hit[0][0], hit[1][0]),
                            min(hit[0][1], hit[1][1]),
                            fwdiff.VA_BASE + max(hit[0][0], hit[1][0])))
            both = files & set(pres)
            if both:
                sys.exit("%s and %s both replace %s"
                         % (other.NAME, patch.NAME, ", ".join(sorted(both))))
        done.append((patch, mine, set(pres)))

        for off, (orig, new) in patch.EDITS.items():
            have = struct.unpack_from("<I", flat, off)[0]
            if have == new:
                continue
            if have != orig:
                sys.exit("%s: 0x%06x: expected %08x, found %08x -- wrong "
                         "firmware/version" % (patch.NAME, off, orig, have))
            struct.pack_into("<I", flat, off, new)
        for off, (orig, new) in pblobs.items():
            have = bytes(flat[off:off + len(new)])
            if have != new and have != orig:
                sys.exit("%s: 0x%06x: %d bytes not as expected -- wrong "
                         "firmware/version" % (patch.NAME, off, len(new)))
            flat[off:off + len(new)] = new
        blobs.update(pblobs)
        resources.update(pres)

    tail = trailing_offset(fw, stream_end)
    stream, touched = splice(fw, cuts, stream_end, factory, bytes(flat),
                             min(tail, SRAM_AREA) - stream_end)
    if HDR + len(stream) > SRAM_AREA:
        sys.exit("recompressed stream (0x%x) runs into logical block 0x3C (file "
                 "0x%x), the area block 0's page 1 names" % (len(stream), SRAM_AREA))
    pad = tail - HDR - len(stream)
    if pad < 0:
        sys.exit("recompressed stream (0x%x) overruns the trailing sections at "
                 "0x%x" % (len(stream), tail))
    out = bytearray(fw[:HDR]) + stream + bytearray(pad) + bytearray(fw[tail:])
    if resources:
        out = bytearray(respkg.rebuild(bytes(out), resources))
    assert len(out) == len(fw), (len(out), len(fw))
    # keep the KP's summary header words consistent (reported by a user of
    # the project); a word the stock file does not follow is left as it is
    words = header_words(out, flat, HDR + len(stream))
    for o, v in header_words(fw, factory, stream_end).items():
        if struct.unpack_from("<I", fw, o)[0] == v:
            struct.pack_into("<I", out, o, words[o])

    # restore the whole-file 32-bit LE sum to 0 in the last word, where the
    # factory's own correction sits (the camera skips the sum when it is
    # 0xFFFFFFFF); the padding after the stream stays zero (envelope E8)
    last = struct.unpack_from("<I", out, len(out) - 4)[0]
    struct.pack_into("<I", out, len(out) - 4, (last - checksum(out)) & 0xFFFFFFFF)
    assert checksum(out) == 0, "checksum fixup failed"
    rule = envelope.check(bytes(out[HDR:]), folder(fw)[0])
    if rule:        # the boot loader's decoder is unseen: stay in the factory's
        sys.exit("VERIFY failed: the stream is outside the factory envelope "
                 "(prime-iv/firmware/envelope.py): " + rule)
    bad = camera_checks(bytes(out))
    if bad:
        sys.exit("VERIFY failed: the camera's update checks: " + "; ".join(bad))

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
    if out[tail:pb] != fw[tail:pb] or out[lim:-4] != fw[lim:-4]:
        sys.exit("VERIFY failed: image A or the trailer changed")
    if list(new) != list(old) or any(new[n] != resources.get(n, old[n]) for n in old):
        sys.exit("VERIFY failed: resource package files differ from the intended")
    for n in resources:
        print("  %s: %d -> %d bytes, sha1 %s" % (n, len(old[n]), len(new[n]),
              hashlib.sha1(new[n]).hexdigest()[:12]))
    ranges = fwdiff.diff_ranges(factory, bytes(check))
    declared = [s for _, sp, _ in done for s in sp]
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

    tag = "+".join(p.NAME.replace("-", "_") for p in patches)
    outzip = out_path or zip_path.rsplit(".", 1)[0] + "_%s.zip" % tag
    with zipfile.ZipFile(outzip, "w", zipfile.ZIP_DEFLATED) as zf:
        for info, data in others:
            zf.writestr(info, data)
        zf.writestr(name, bytes(out))
    for i, a, form in touched:
        print("  block %d (image 0x%06x): %s" % (i, a, form))
    print("%s: stream 0x%x (pad 0x%x), %d of %d factory blocks redone, the "
          "rest verbatim; checksum 0 -> %s"
          % (" + ".join(p.NAME for p in patches), len(stream), pad,
             len(touched), len(cuts), outzip))
    return outzip


if __name__ == "__main__":
    main()
