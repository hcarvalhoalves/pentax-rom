#!/usr/bin/env python3
"""Split the decrypted PENTAX K-3 II ROM into its sub-components.

The map below is derived from the image's own structure:
  * header magic  "HOKKTKIYHTNTMU\\x20\\x00"  (also the obfuscation IV)
  * header footer <cksum> ff*4 3a023a02 a55a5aa5
  * region END    ff*12       3a023a02 a55a5aa5
  * zero-sum regions (32-bit LE sum == 0), found exhaustively
  * pointer-locality: each program block is ~90% self-referential

The split is lossless: concatenating the segments in order reproduces
the input byte for byte, which this script verifies.

Usage: split.py [fw_plain.bin] [parts]

  unzip -p k3ll_v112.zip fwdc230b.bin > fw.bin
  python3 pcrypt.py fw.bin fw_plain.bin
  python3 split.py fw_plain.bin parts

The map is for K-3 II firmware 1.12; other versions may move the
boundaries (the reassembly check still holds, the names may not).
See ../ARCHITECTURE.md.
"""
import hashlib
import json
import os
import struct
import sys

VA = 0x02000000  # main image is linked here; the sub-MCU image at 0x1000

# name, start, end, description
SEGMENTS = [
    ('00_boot',           0x0000000, 0x0020000,
     'ARM vector table @0, top-level header @0x100 (cksum @0x1f0), reset code '
     '@0x200; bytes 20 15 04 16 @0x1fff8 (a BCD date, inferred)'),
    ('01_bodycontrol',    0x0020000, 0x0120000,
     'Nested sub-image: own header @0x20000, own cksum @0x200f0, zero-sum, '
     'ARM A32, mostly self-referential pointers. Mechanism/sensor strings '
     '(AF, lens, dust alert, electronic compass)'),
    ('02_tkernel',        0x0120000, 0x01a0000,
     'T-Kernel and T-Monitor code (inferred from strings), ARM A32, pointers '
     'into its own range at VA 0x02120000; no header of its own. SYSCONF key '
     'lookups (TMaxTskId, TSysStkSz), T-Monitor keys (DEBUGMODE, TmBaudRate). '
     'END magic @0x19fff0'),
    ('03_settings_a',     0x01a0000, 0x01a8000,
     'Default settings / NVRAM image (FluCard SSIDs, owner strings, DCIM '
     'prefixes). Data ends at +0x67f4'),
    ('04_paramtables',    0x01a8000, 0x01e0000,
     'Sparse tables (about 60% 0xFF, 39% zero); content not analysed'),
    ('05_reserved',       0x01e0000, 0x02c0000,
     'Flash area of 64KB blocks, each with a 2-byte marker at +6 (fe3f/fc3f/fc37)'),
    ('06_settings_b',     0x02c0000, 0x02c8000,
     'Byte-identical backup copy of 03_settings_a'),
    ('07_pad',            0x02c8000, 0x02e0000, 'Padding (all 0xFF)'),
    ('08_rtlib_t32',      0x02e0000, 0x02e6814,
     'Thumb-2 C runtime / floating-point library (~26KB). IEEE754 exception '
     'names (Invalid Operation, Divide By Zero, ...), SIGFPE. Ends with a '
     'Thumb "bx lr" (7047) @0x2e6810 + 2 bytes of alignment'),
    ('09_mainapp_a32',    0x02e6814, 0x1000000,
     'Main application, ARM A32, starting with an A32 "bx lr" (e12fff1e); '
     'the reset code calls 0x022e6818 (PL310/SCU address filtering, ACTLR). '
     'Holds the exception handlers the vector table points to '
     '(0x022ec154..0x022ec2c0) and the T-Kernel SYSCONF key names. '
     'END magic @0xfffff0'),
    ('10_k3mc',           0x1000000, 0x100f000,
     '"PENTAX K-3MC" sub-MCU firmware, own header "OIOSMUON". Not ARM: 16-bit '
     'big-endian vector table @0xffc0 (if mapped at 0x1000), reset @0xfffe '
     '-> 0x1080. Role unknown (no GPS strings)'),
]


def sum32(b):
    n = len(b) // 4
    return sum(struct.unpack('<%dI' % n, b[:n * 4])) & 0xFFFFFFFF


def main(inp='fw_plain.bin', outdir='parts'):
    d = open(inp, 'rb').read()
    os.makedirs(outdir, exist_ok=True)

    manifest = []
    rebuilt = b''
    for name, a, b, desc in SEGMENTS:
        blob = d[a:b]
        rebuilt += blob
        path = os.path.join(outdir, name + '.bin')
        with open(path, 'wb') as f:
            f.write(blob)
        manifest.append({
            'name': name,
            'file': path,
            'offset': '0x%07x' % a,
            'end': '0x%07x' % b,
            'size': len(blob),
            'va': '0x%08x' % (VA + a) if a < 0x1000000 else '0x00001000',
            'sum32': '0x%08x' % sum32(blob),
            'sha256': hashlib.sha256(blob).hexdigest()[:16],
            'description': desc,
        })
        print('%-16s 0x%07x +0x%-7x  sum32=0x%08x  %s'
              % (name, a, len(blob), sum32(blob), desc.split('.')[0][:52]))

    if rebuilt != d:
        sys.exit('ERROR: segments do not reassemble to the input')
    print('\nreassembly verified: %d bytes, identical to %s' % (len(rebuilt), inp))

    with open(os.path.join(outdir, 'manifest.json'), 'w') as f:
        json.dump(manifest, f, indent=2)
    print('wrote', os.path.join(outdir, 'manifest.json'))


if __name__ == '__main__':
    main(*sys.argv[1:])
