#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check and split a PENTAX K10D update file (PRIME, first generation).

The update file is not obfuscated or compressed. FWDC162B.BIN holds two
images back to back:
  * main CPU image   file 0x000000-0x7FFFFF, mapped at 0x10000000
  * second CPU image file 0x800000-0x83FFFF, mapped at 0x000C0000
FWDC162D.BIN (main only) and FWDC162C.BIN (second only) are told apart
by size.

Names: the labels here are neutral ('main' and 'sub' = second CPU)
because the sources disagree. pentax-hack.info calls the 8 MiB image
"DSP" (KB421DSP) and the 256 KiB image "CPU" (KB421CPU); Penth4x
calls the 256 KiB one the "DSP". The addresses agree.

For each image this prints the header and checks what the updater
checks: the model word, the three marker pairs (model twice, then
A55A5AA5) and the checksum (32-bit big-endian word sum, wrapping, is 0;
a compensation word of FFFFFFFF skips the check).

The split is lossless: the segments put back together give the input
byte for byte, which this script checks.

Usage: split.py <FWDC162B.BIN> [parts]

  unzip -p K10E131M.zip K10E131M/FWDC162B.BIN > fw.bin
  python3 split.py fw.bin parts

The segment map is for K10D firmware 1.31; other versions may move the
boundaries (the checks and the reassembly still hold, the names may not).
See ARCHITECTURE.md. The format facts come from Penth4x's public notes,
re-checked on our copy, and from the Pentax Hacking Community pages
(pentax-hack.info); this code is our own.
"""
import hashlib
import json
import os
import struct
import sys

MAGIC_MAIN = b'HOKKTKIYHTNTMU \0'
MAGIC_SUB = b'ONIOOt' + b' ' * 9 + b'\0'
MODEL = 0x1A5          # K10D, as found in both headers
MARK = 0xA55A5AA5
MAIN_VA = 0x10000000
SUB_VA = 0x000C0000

# image: (file offset, size, magic, model word, compensation word, markers)
IMAGES = {
    'main': (0x000000, 0x800000, MAGIC_MAIN, 0x10, 0xFC,
             (0x1F8, 0xFFFF0, 0x7FFFF8)),
    'sub': (0x800000, 0x40000, MAGIC_SUB, 0x60, 0x7C,
            (0x70, 0x37FF8, 0x3FBF0)),
}

# name, start, end, image, description (offsets in FWDC162B.BIN)
SEGMENTS = [
    ('00_header',     0x000000, 0x002000, 'main',
     'Header @0 (magic, model, version, cksum word @0xFC, marker @0x1F8), '
     'rest 0xFF. First 8 KiB flash sector. Main image (pentax-hack: '
     '"DSP", KB421DSP)'),
    ('01_vectors',    0x002000, 0x004000, 'main',
     'Trap vector table at TBR 0x10003C00 (256 slots); reset slot 0x10003FFC '
     '-> 0x100F0000'),
    ('02_settings',   0x004000, 0x006000, 'main',
     'User settings sector (0x10004000, 0x10005000); A55A5AA5 @+0'),
    ('03_unitdata',   0x006000, 0x008000, 'main',
     'Per-unit data sector 0x10006000, not written by an update'),
    ('04_lowcode',    0x008000, 0x011FE4, 'main',
     'Init entry 0x10008000, REALOS kernel and low code'),
    ('05_initdata',   0x011FE4, 0x022814, 'main',
     'Initialised data, 0x10830 bytes copied to RAM 0x800042EC by the '
     'init code at 0x10008062'),
    ('06_pad',        0x022814, 0x0F0000, 'main', 'Padding (all 0xFF)'),
    ('07_bootblock',  0x0F0000, 0x100000, 'main',
     'Boot block: reset code (sets SP, TBR=0x10003C00), SD recovery loader, '
     'flasher; marker @0xFFFF0'),
    ('08_resources',  0x100000, 0x363178, 'main',
     'Resources: fonts, bitmaps, tables; no code'),
    ('09_app',        0x363178, 0x5473A0, 'main',
     'Application code, FR big-endian. Starts with the marker check '
     '(reads 0x100001F8, 0x100FFFF0, 0x107FFFF8)'),
    ('10_rodata',     0x5473A0, 0x6223B9, 'main',
     'Read-only data and strings (update file names first)'),
    ('11_pad',        0x6223B9, 0x7D0000, 'main', 'Padding (all 0xFF)'),
    ('12_data_7d',    0x7D0000, 0x7E0000, 'main',
     '64 KiB data sector, byte-identical to 13'),
    ('13_unitdata_7e', 0x7E0000, 0x7F0000, 'main',
     'Per-unit data sector 0x107E0000, not written by an update'),
    ('14_tail',       0x7F0000, 0x800000, 'main',
     'Last sector: 0xFF, end marker @0x7FFFF8'),
    ('15_sub_header', 0x800000, 0x800080, 'sub',
     'Second CPU header: magic ONIOOt, copyright, model, cksum word @+0x7C. '
     'Second image (pentax-hack: "CPU", KB421CPU; Penth4x: "DSP")'),
    ('16_sub_code_a', 0x800080, 0x838000, 'sub',
     'Second CPU code (FR), marker @0x837FF8'),
    ('17_sub_code_b', 0x838000, 0x83FA00, 'sub',
     'Second CPU code and tables'),
    ('18_sub_tables', 0x83FA00, 0x83FC00, 'sub',
     'Tables; marker @0x83FBF0, version word 011F0013 @0x83FBF8'),
    ('19_sub_vectors', 0x83FC00, 0x840000, 'sub',
     'Vector table at TBR 0xFFC00; reset slot 0xFFFFC -> 0xD55BA'),
]


def u32(b, o):
    return struct.unpack_from('>I', b, o)[0]


def sum32(b):
    return sum(struct.unpack('>%dI' % (len(b) // 4), b)) & 0xFFFFFFFF


def strings(b):
    return [s.decode('latin-1') for s in b.split(b'\0')
            if len(s) >= 4 and all(32 <= c < 127 for c in s)]


def check_image(name, img):
    _, size, magic, o_model, o_comp, marks = IMAGES[name]
    ok = True

    def check(cond, what):
        nonlocal ok
        ok &= cond
        print('  %-4s %s' % ('ok' if cond else 'FAIL', what))

    comp = u32(img, o_comp)
    rest = sum32(img[:o_comp] + b'\0' * 4 + img[o_comp + 4:])
    check(img[:16] == magic, 'magic %r' % img[:16])
    check(u32(img, o_model) == MODEL,
          'model @0x%x = 0x%x' % (o_model, u32(img, o_model)))
    for m in marks:
        pair = (u32(img, m), u32(img, m + 4))
        check(pair == (MODEL << 16 | MODEL, MARK),
              'marker @0x%x = %08x %08x' % (m, *pair))
    if comp == 0xFFFFFFFF:
        print('  skip checksum (compensation word is FFFFFFFF)')
    else:
        check(sum32(img) == 0,
              'word sum 0x%08x, compensation @0x%x = 0x%08x (recomputed 0x%08x)'
              % (sum32(img), o_comp, comp, -rest & 0xFFFFFFFF))
    return ok


def print_header(name, img):
    if name == 'main':
        v = u32(img, 0x1C)
        print('main header')
        print('  0x10 model    0x%x (%d)' % (u32(img, 0x10), u32(img, 0x10)))
        print('  0x14 unknown  0x%08x' % u32(img, 0x14))
        print('  0x18          0x%08x' % u32(img, 0x18))
        print('  0x1C version  0x%08x -> %d.%02d (low half 0x%x unknown)'
              % (v, v >> 24, v >> 16 & 0xFF, v & 0xFFFF))
        print('  0x24 strings ', strings(img[0x24:0xFC]))
        print('  vectors: reset 0x%08x (@0x10003FFC), vec31 0x%08x'
              % (u32(img, 0x3FFC), u32(img, 0x3FFC - 31 * 4)))
    else:
        print('second CPU header')
        print('  +0x10 strings', strings(img[0x10:0x60]))
        print('  +0x60 model   0x%x' % u32(img, 0x60))
        print('  +0x64 unknown 0x%08x  +0x68 0x%x  +0x6C 0x%x'
              % (u32(img, 0x64), u32(img, 0x68), u32(img, 0x6C)))
        print('  +0x3FBF8 version 0x%08x' % u32(img, 0x3FBF8))
        print('  reset vector (0xFFFFC) 0x%05x' % u32(img, 0x3FFFC))


def main(inp, outdir='parts'):
    d = open(inp, 'rb').read()
    # The updater tells the three file kinds apart by size.
    kinds = {0x840000: ('main', 'sub'), 0x800000: ('main',), 0x40000: ('sub',)}
    if len(d) not in kinds:
        sys.exit('unexpected size 0x%x (want 0x840000, 0x800000 or 0x40000)'
                 % len(d))
    names = kinds[len(d)]
    base = {'main': 0, 'sub': 0 if names == ('sub',) else 0x800000}

    ok = True
    for n in names:
        img = d[base[n]:base[n] + IMAGES[n][1]]
        print_header(n, img)
        ok &= check_image(n, img)
        print()

    # Segment offsets are for the full file; shift them for a single image.
    shift = {'main': 0, 'sub': 0x800000 - base['sub']}
    os.makedirs(outdir, exist_ok=True)
    manifest = []
    rebuilt = b''
    for name, a, b, img, desc in SEGMENTS:
        if img not in names:
            continue
        a, b = a - shift[img], b - shift[img]
        blob = d[a:b]
        rebuilt += blob
        path = os.path.join(outdir, name + '.bin')
        with open(path, 'wb') as f:
            f.write(blob)
        va = (MAIN_VA + a) if img == 'main' else (SUB_VA + a - base['sub'])
        manifest.append({
            'name': name,
            'file': path,
            'offset': '0x%06x' % a,
            'end': '0x%06x' % b,
            'size': len(blob),
            'va': '0x%08x' % va,
            'cpu': img,
            'sum32': '0x%08x' % sum32(blob[:len(blob) // 4 * 4]),
            'sha256': hashlib.sha256(blob).hexdigest()[:16],
            'description': desc,
        })
        print('%-15s 0x%06x +0x%-6x va=0x%08x  %s'
              % (name, a, len(blob), va, desc.split('.')[0][:52]))

    if rebuilt != d:
        sys.exit('ERROR: segments do not reassemble to the input')
    print('\nreassembly verified: %d bytes, identical to %s' % (len(rebuilt), inp))
    with open(os.path.join(outdir, 'manifest.json'), 'w') as f:
        json.dump(manifest, f, indent=2)
    print('wrote', os.path.join(outdir, 'manifest.json'))
    if not ok:
        sys.exit('ERROR: integrity checks failed')


if __name__ == '__main__':
    if len(sys.argv) < 2:
        sys.exit('Usage: split.py <FWDC162B.BIN> [parts]')
    main(*sys.argv[1:])
