#!/usr/bin/env python3
"""Decrypt, check and split a PENTAX K-5 II update file (PRIME II).

FWDC216B.BIN (0xAC0000 bytes) holds three images back to back:
  * main CPU image    file 0x000000-0x9FFFFF, FR big-endian, at 0x10000000
  * second CPU image  file 0xA00000-0xA7FFFF, FR big-endian, at 0x00080000
  * SR MCU image      file 0xA80000-0xABFFFF, ARM Cortex-M (Thumb), at 0x0

Each image is obfuscated with the keyed XOR of the K-3 II update file
(../../prime-iii/firmware/pcrypt.py, whose mangle() this reuses), but on
big-endian words. Where each image keeps its 16-byte IV and what it covers:
  main    IV @0x0 (header magic)    XOR 0x100-end     (header 0x0-0xFF clear)
  second  IV @+0x0 ("OIOSMUO")      XOR 0x80-end      (header clear)
  SR MCU  IV @+0x3FF80 trailer      XOR 0x0-0x3FF7F   (trailer clear)

For each image this checks the model word, the <model><model> A55A5AA5
markers and the checksum (32-bit big-endian word sum, wrapping, is 0;
one compensation word per image). It checks that re-obfuscating gives
the input byte for byte, and that the segments put back together give
the decrypted image byte for byte.

Usage: split.py <fwdc216b.bin> [parts]

  unzip -p k5_2_107.zip fwdc216b.bin > fw.bin
  python3 split.py fw.bin parts      # parts/plain.bin = decrypted image

The map is for K-5 II firmware 1.07; other versions may move the
boundaries (the checks and the reassembly still hold, the names may not).
See ARCHITECTURE.md. Needs numpy.
"""
import hashlib
import json
import os
import struct
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                '..', '..', 'prime-iii', 'firmware'))
import pcrypt  # noqa: E402  (mangle: the keyed XOR, word order of the view)

SIZE = 0xAC0000
MODEL = 0x218  # K-5 II (KB536 = 0x218)
MARK = 0xA55A5AA5

# name: (file offset, size, load address, magic, model word, checksum word,
#        markers, (IV, XOR start, XOR length) relative to the image)
IMAGES = {
    'main': (0x000000, 0xA00000, 0x10000000, b'HOKKTKIYHTNTMU \0', 0x10, 0xFC,
             (0x1F8, 0xFFFF0, 0x7FFFF8, 0x800008, 0x9FFFF8),
             (0x0, 0x100, 0x9FFF00)),
    'sub': (0xA00000, 0x80000, 0x00080000, b'OIOSMUO' + b' ' * 8 + b'\0',
            0x60, 0x7C, (0x70, 0x77FF8, 0x7FBF0),
            (0x0, 0x80, 0x7FF80)),
    'sr': (0xA80000, 0x40000, 0x00000000, b'SWaaTKouHI' + b'\0' * 6,
           None, 0x3FFFC, (0x3FFF0,),
           (0x3FF80, 0x0, 0x3FF80)),
}

# name, start, end, image, description (offsets in FWDC216B.BIN)
SEGMENTS = [
    ('00_header',      0x000000, 0x001C00, 'main',
     'Header @0 (magic, model, version, cksum word @0xFC, marker @0x1F8), '
     'then 0xFF'),
    ('01_vectors',     0x001C00, 0x002000, 'main',
     'Trap vector table at TBR 0x10001C00; reset slot 0x10001FFC -> '
     '0x100F04AE; 206 slots hold 0x100FA348'),
    ('02_settings',    0x002000, 0x004000, 'main',
     'A55A5AA5 @0x2000 and @0x3000 ("PENTAX" @0x3008), zeros'),
    ('03_sector_4000', 0x004000, 0x008000, 'main',
     'A55A5AA5 @0x4000 and @0x5990, records 0x4100-0x598F, then 0xFF'),
    ('04_tables',      0x008000, 0x030000, 'main',
     'Tables; menu text @0x10000 stored with every byte minus 9; '
     'a pointer table (mostly 0x1097xxxx-0x109Dxxxx) ends @0x2B9A8'),
    ('05_datasectors', 0x030000, 0x0F0000, 'main',
     '64 KiB sectors, each starting FFFFFFFF + a word, mostly zeros'),
    ('06_bootblock',   0x0F0000, 0x100000, 'main',
     'Boot block and kernel: reset 0x100F04AE, INT #0x40 handler 0x100F9442 '
     'and all its r12 targets; marker @0xFFFF0'),
    ('07_resources',   0x100000, 0x1F3000, 'main',
     'Resources and tables, no RET opcode'),
    ('08_app',         0x1F3000, 0x6F16B0, 'main',
     'Application code, FR. First RET @0x1F357A, last @0x6F16AE'),
    ('09_rodata',      0x6F16B0, 0x7CCF7A, 'main',
     'Data and strings: update and service file names @0x6F2449, '
     'SYSPARAM.TXT, MODSET-style tokens, AUTORUN.%03d'),
    ('10_tail_8m',     0x7CCF7A, 0x800000, 'main',
     '0xFF, marker @0x7FFFF8 (where the K10D image ends)'),
    ('11_ext_header',  0x800000, 0x800040, 'main',
     'Words 0x00012F70, version 0x01071810, marker, then a small table'),
    ('12_ext_blob',    0x800040, 0x846100, 'main',
     'High-entropy data (entropy 7.8 bits/byte), not code'),
    ('13_facedetect',  0x846100, 0x860000, 'main',
     'Tables, FotoNation "Face Detection Library v.1.2.118.4" @0x847130, '
     'FR code 0x84716A-0x85A5E4'),
    ('14_ext_data',    0x860000, 0x9E5F40, 'main',
     'Data, with a little FR code at 0x931FC2-0x9366C2 and 0x953670'),
    ('15_tail_10m',    0x9E5F40, 0xA00000, 'main',
     '0xFF, marker @0x9FFFF8'),
    ('16_sub_header',  0xA00000, 0xA00080, 'sub',
     'Second CPU header: magic OIOSMUO, copyright, "PENTAX K-5II", model, '
     'cksum word @+0x7C'),
    ('17_sub_code',    0xA00080, 0xA78000, 'sub',
     'Second CPU code (FR); marker @0xA77FF8'),
    ('18_sub_tables',  0xA78000, 0xA7FC00, 'sub',
     'Tables; marker @0xA7FBF0, version word 01071810 @0xA7FBF8'),
    ('19_sub_vectors', 0xA7FC00, 0xA80000, 'sub',
     'Vector table at TBR 0xFFC00; reset slot 0xFFFFC -> 0x8B55C'),
    ('20_sr_code',     0xA80000, 0xABFF80, 'sr',
     'Cortex-M image: vectors @0 (SP 0x200037B8, reset 0x231), Thumb code; '
     'shake-reduction strings (gyro, hall, SR-ADJUST, accelerometer)'),
    ('21_sr_trailer',  0xABFF80, 0xAC0000, 'sr',
     'Clear trailer: IV "SWaaTKouHI", copyright, "PENTAX K-5 II", marker '
     '@0xABFFF0, 0x00012F70, cksum word @0xABFFFC'),
]


def u32(b, o):
    return struct.unpack_from('>I', b, o)[0]


def sum32(b):
    return sum(struct.unpack('>%dI' % (len(b) // 4), b)) & 0xFFFFFFFF


def xor(data):
    """Apply (or remove) the keyed XOR of all three images, in place."""
    words = np.frombuffer(memoryview(data), dtype='>u4')
    for base, _, _, _, _, _, _, (iv, start, length) in IMAGES.values():
        pcrypt.mangle(words, base, iv, start, length)


def check_image(name, img):
    _, _, _, magic, o_model, o_comp, marks, (o_iv, _, _) = IMAGES[name]
    ok = True

    def check(cond, what):
        nonlocal ok
        ok &= cond
        print('  %-4s %s' % ('ok' if cond else 'FAIL', what))

    print(name)
    check(img[o_iv:o_iv + 16] == magic, 'IV/magic @0x%x %r' % (o_iv, magic))
    if o_model is not None:
        check(u32(img, o_model) == MODEL,
              'model @0x%x = 0x%x' % (o_model, u32(img, o_model)))
    for m in marks:
        pair = (u32(img, m), u32(img, m + 4))
        check(pair == (MODEL << 16 | MODEL, MARK),
              'marker @0x%x = %08x %08x' % (m, *pair))
    rest = sum32(img[:o_comp] + b'\0' * 4 + img[o_comp + 4:])
    check(sum32(img) == 0,
          'word sum 0x%08x, compensation @0x%x = 0x%08x (recomputed 0x%08x)'
          % (sum32(img), o_comp, u32(img, o_comp), -rest & 0xFFFFFFFF))
    return ok


def main(inp, outdir='parts'):
    raw = open(inp, 'rb').read()
    if len(raw) != SIZE:
        sys.exit('unexpected size 0x%x (want 0x%x, FWDC216B.BIN)'
                 % (len(raw), SIZE))
    d = bytearray(raw)
    xor(d)
    again = bytearray(d)
    xor(again)
    if again != raw:
        sys.exit('ERROR: re-obfuscating does not give the input')
    print('re-obfuscation verified: identical to %s' % inp)
    v = u32(d, 0x1C)
    print('main header: model 0x%x, 0x14 = 0x%08x, version 0x%08x -> %d.%02d, %r'
          % (u32(d, 0x10), u32(d, 0x14), v, v >> 24, v >> 16 & 0xFF,
             bytes(d[0x24:0x76]).split(b'\0')[:3]))

    ok = True
    for name, (base, size, *_) in IMAGES.items():
        ok &= check_image(name, bytes(d[base:base + size]))
    print()

    os.makedirs(outdir, exist_ok=True)
    with open(os.path.join(outdir, 'plain.bin'), 'wb') as f:
        f.write(d)
    manifest = []
    rebuilt = b''
    for name, a, b, img, desc in SEGMENTS:
        blob = bytes(d[a:b])
        rebuilt += blob
        path = os.path.join(outdir, name + '.bin')
        with open(path, 'wb') as f:
            f.write(blob)
        va = IMAGES[img][2] + a - IMAGES[img][0]
        manifest.append({
            'name': name, 'file': path,
            'offset': '0x%06x' % a, 'end': '0x%06x' % b, 'size': len(blob),
            'va': '0x%08x' % va, 'image': img,
            'sha256': hashlib.sha256(blob).hexdigest()[:16],
            'description': desc,
        })
        print('%-15s 0x%06x +0x%-6x va=0x%08x  %s'
              % (name, a, len(blob), va, desc.split(';')[0][:52]))

    if rebuilt != d:
        sys.exit('ERROR: segments do not reassemble to the decrypted image')
    print('\nreassembly verified: %d bytes, identical to %s'
          % (len(rebuilt), os.path.join(outdir, 'plain.bin')))
    with open(os.path.join(outdir, 'manifest.json'), 'w') as f:
        json.dump(manifest, f, indent=2)
    print('wrote', os.path.join(outdir, 'manifest.json'))
    if not ok:
        sys.exit('ERROR: integrity checks failed')


if __name__ == '__main__':
    if len(sys.argv) < 2:
        sys.exit('Usage: split.py <fwdc216b.bin> [parts]')
    main(*sys.argv[1:])
