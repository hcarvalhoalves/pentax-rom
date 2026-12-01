"""Extract (or rebuild) the A: drive resource package of a PRIME IV update file.

    python3 prime-iv/firmware/respkg.py fwdc240b.bin [OUTDIR]     # list; with OUTDIR, write OUTDIR/A/...

The package offset is the header's u32 at 0x48 (0x800200 on the K-1 II 2.51
and KP 1.31; FUN_4051450c). Layout (from
the bytes): u32 count, then from +0x10 count entries of {char name[24]; u32
off; u32 size}, off relative to the package. Names are drive paths such as
A:\\Icon\\Icon.bin. Files follow in directory order, each at (end of the
previous + 16) & ~15. emulator/mknand.py writes OUTDIR's A/, B/ and E/ into
the NAND image as FAT drives. As a module: locate(), parse(), rebuild().
"""
import os
import struct
import sys


def locate(fw):
    return struct.unpack_from('<I', fw, 0x48)[0]


def parse(fw):
    """-> [(name, off, size)], off relative to the package."""
    b = locate(fw)
    ents = []
    for i in range(struct.unpack_from('<I', fw, b)[0]):
        e = b + 0x10 + i * 0x20
        name = fw[e:e + 24].split(b'\0')[0].decode('latin1')
        off, size = struct.unpack_from('<II', fw, e + 24)
        assert name[1:3] == ':\\' and b + off + size <= len(fw), (name, off, size)
        ents.append((name, off, size))
    return ents


def rebuild(fw, replace):
    """The update file with the files named in REPLACE ({name: bytes})
    swapped in and every later file moved up, same total length. The package
    must still end before the next data after it (the trailer)."""
    b, ents = locate(fw), parse(fw)
    end = b + max(o + s for _, o, s in ents)
    limit = end
    while limit < len(fw) and fw[limit] == 0:
        limit += 1
    out = bytearray(fw[:b + ents[0][1]])          # directory up to the 1st file
    for i, (name, _, _) in enumerate(ents):
        data = replace.get(name, fw[b + ents[i][1]:b + ents[i][1] + ents[i][2]])
        if i:
            out += bytes(16 - (len(out) - b) % 16)    # >= 1 zero, 16-aligned
        struct.pack_into('<II', out, b + 0x10 + i * 0x20 + 24, len(out) - b, len(data))
        out += data
    assert set(replace) <= {n for n, _, _ in ents}, 'unknown package file'
    if len(out) > limit:
        sys.exit('package grows past the trailer (0x%x > 0x%x)' % (len(out), limit))
    return bytes(out) + bytes(limit - len(out)) + fw[limit:]


def main():
    d = open(sys.argv[1], 'rb').read()
    b = locate(d)
    ents = parse(d)
    for name, off, size in ents:
        print('%-28s off=%08x size=%8d' % (name, b + off, size))
    if len(sys.argv) > 2:
        for name, off, size in ents:
            rel = name.replace(':', '').replace('\\', '/')
            assert '..' not in rel.split('/'), name
            p = os.path.join(sys.argv[2], rel)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, 'wb') as f:
                f.write(d[b + off:b + off + size])


if __name__ == '__main__':
    main()
