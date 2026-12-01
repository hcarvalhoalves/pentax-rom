"""Extract the A: drive resource package from the K-1 II update file.

    python3 prime-iv/firmware/respkg.py fwdc240b.bin [OUTDIR]     # list; with OUTDIR, write OUTDIR/A/...

The package sits at 0x800200 in fwdc240b.bin (FUN_4051450c: header + u16[0x48]
+ u16[0x4A] * 0x10000). Layout (from the bytes): u32 count, then from +0x10
count entries of {char name[24]; u32 off; u32 size}, off relative to the
package. Names are drive paths such as A:\\Icon\\Icon.bin. emulator/mknand.py
writes OUTDIR's A/, B/ and E/ into the NAND image as FAT drives.
"""
import os
import struct
import sys

B = 0x800200
d = open(sys.argv[1], 'rb').read()
n = struct.unpack_from('<I', d, B)[0]
ents = []
for i in range(n):
    e = B + 0x10 + i * 0x20
    name = d[e:e + 24].split(b'\0')[0].decode('latin1')
    off, size = struct.unpack_from('<II', d, e + 24)
    assert name[1:3] == ':\\' and B + off + size <= len(d), (name, off, size)
    ents.append((name, off, size))
for name, off, size in ents:
    print('%-28s off=%08x size=%8d' % (name, B + off, size))
if len(sys.argv) > 2:
    for name, off, size in ents:
        rel = name.replace(':', '').replace('\\', '/')
        assert '..' not in rel.split('/'), name
        p = os.path.join(sys.argv[2], rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, 'wb') as f:
            f.write(d[B + off:B + off + size])
