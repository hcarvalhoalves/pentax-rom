#!/usr/bin/env python3
"""PENTAX PRIME IV A:\\Icon\\Icon.bin decoder / encoder (K-1 Mark II 2.51, KP 1.31).

    icontool.py check  K1FLAT K1ICON KPFLAT KPICON        # self-check (round trip)
    icontool.py png    FLAT ICON OUTDIR [ID ...]           # icons -> OUTDIR/<body>_<id>.png
    icontool.py sheet  FLAT ICON OUT.png [FIRST LAST]      # numbered contact sheet
    icontool.py add    FLAT ICON OUTICON PNG [PNG ...]     # append PNGs (exact palette colours)
    icontool.py port   SRCFLAT SRCICON FLAT ICON OUTICON ID [ID ...]
                       # append another body's icons verbatim; prints the new
                       # directory entries (id count+1 is a sentinel dummy)

FLAT is image B decompressed (pdecomp.py, VA 0x40000000 = offset 0). ICON is
the A:\\Icon\\Icon.bin from respkg.py.

Format (IconDecoder.cpp; K-1 II FUN_409b95b4 / FUN_409b93c4 / FUN_409b8f54):
  * Icon.bin is a bare concatenation of compressed icons, no header, no gaps.
  * Directory in image B rodata, 20-byte entries, id 1..N (entry 0 zero):
      u32 src   offset of the icon in Icon.bin
      u32 rlen  length AFTER zero-run expansion (= Huffman stream bytes)
      u32 dsize decoded bytes = (w*h + 31) & ~31
      u32 dst   offset in the decoded-icon cache (running sum of dsize)
      u16 w, u16 h
  * Layer 1, zero-run RLE: byte b != 0 -> b; 00 n -> n zero bytes (n 1..255).
  * Layer 2, the RAW codec's 8-bit Huffman-DPCM decode (hardware, 0x200E0000):
    MSB-first; prefix code = diff category c (0..8), table
    codes 0,10000,10001,1001,1010,1011,1100,1101,111; then c raw bits, JPEG
    sign (top bit 0 = negative: d -= 2^c - 1); predictor = previous output
    byte across lines, seeded 0; output wraps mod 256. The encoder used plain
    differences (|d| <= 255), pads the last byte with 1 bits, nothing more.
  * Pixels are 8-bit indices into the GUI palette: 256 x {u32 index, R,G,B,A}
    in image B (index 0 = transparent, alpha 1); the colour theme overwrites
    entries 0x8C..0xCC (25 x 8 bytes per theme right after the base table).
"""
import struct
import sys
import zlib

VA = 0x40000000
# body: (directory VA, icon count, palette VA). The IconDecoder sites that
# depend on the count: patches/kp/seasonal_custom_image.py (_MOVW).
BODIES = {
    'k1ii': (0x40D101E4, 0x558, 0x40D179B8),
    'kp': (0x40D90970, 0x4D7, 0x40D97954),
}
CODE = ('0', '10000', '10001', '1001', '1010', '1011', '1100', '1101', '111')
DEC = {c: i for i, c in enumerate(CODE)}


def body_of(flat):
    for name, (d, n, p) in BODIES.items():
        e = struct.unpack_from('<4I2H', flat, d - VA + 20)
        if e[0] == 0 and e[3] == 0 and e[2] == (e[4] * e[5] + 31) & ~31 and \
                struct.unpack_from('<I', flat, p - VA + 8 * 255)[0] == 255:
            return name
    raise SystemExit('unknown image B (not K-1 II 2.51 / KP 1.31)')


def directory(flat):
    d, n, _ = BODIES[body_of(flat)]
    return [None] + [struct.unpack_from('<4I2H', flat, d - VA + 20 * i)
                     for i in range(1, n + 1)]


def palette(flat):
    p = BODIES[body_of(flat)][2] - VA
    return [tuple(flat[p + 8 * i + 4:p + 8 * i + 8]) for i in range(256)]


def unrle(ic, off, n):
    o = bytearray()
    while len(o) < n:
        if ic[off]:
            o.append(ic[off])
            off += 1
        else:
            o += bytes(ic[off + 1])
            off += 2
    assert len(o) == n
    return bytes(o), off


def rle(stream):
    o, i = bytearray(), 0
    while i < len(stream):
        if stream[i]:
            o.append(stream[i])
            i += 1
        else:
            j = i
            while j < len(stream) and stream[j] == 0 and j - i < 255:
                j += 1
            o += bytes((0, j - i))
            i = j
    return bytes(o)


def huff_decode(src, n):
    bits = ''.join(f'{b:08b}' for b in src)
    p, pred, out = 0, 0, bytearray()
    for _ in range(n):
        l = 1
        while bits[p:p + l] not in DEC:
            l += 1
            assert l <= 5, 'bad code'
        c = DEC[bits[p:p + l]]
        p += l
        d = int(bits[p:p + c] or '0', 2)
        p += c
        if c and d < 1 << (c - 1):
            d -= (1 << c) - 1
        pred = (pred + d) & 0xFF
        out.append(pred)
    return bytes(out)


def huff_encode(pix):
    bits, pred = [], 0
    for v in pix:
        d = v - pred                                # plain difference, |d| <= 255
        c = abs(d).bit_length()
        bits.append(CODE[c])
        if c:
            bits.append(format(d if d > 0 else d + (1 << c) - 1, f'0{c}b'))
        pred = v
    s = ''.join(bits)
    s += '1' * (-len(s) % 8)                        # pad the last byte with 1s
    return int(s, 2).to_bytes(len(s) // 8, 'big') if s else b''


def decode(flat, ic, i):
    so, rl, n, _, w, h = directory(flat)[i]
    return w, h, huff_decode(unrle(ic, so, rl)[0], n)[:w * h]


def encode(w, h, pix):
    """-> (Icon.bin bytes, rlen, dsize) for a w x h 8-bit index image."""
    n = (w * h + 31) & ~31
    s = huff_encode(bytes(pix) + bytes(n - len(pix)))   # new icons: zero pad
    return rle(s), len(s), n


def to_png(w, h, pix, pal, path):
    from PIL import Image
    im = Image.new('RGBA', (w, h))
    im.putdata([pal[v][:3] + ((0,) if v == 0 else (pal[v][3],)) for v in pix])
    im.save(path)


def from_png(path, pal):
    """PNG -> (w, h, indices). Every pixel must be an exact palette colour;
    alpha 0 -> index 0."""
    from PIL import Image
    im = Image.open(path).convert('RGBA')
    look = {}
    for i, c in enumerate(pal):
        if i:
            look.setdefault(c[:3], i)
    pix = []
    for r, g, b, a in zip(*[iter(im.tobytes())] * 4):
        if a == 0:
            pix.append(0)
            continue
        assert (r, g, b) in look, f'{path}: colour {(r, g, b)} not in palette'
        pix.append(look[(r, g, b)])
    return im.width, im.height, bytes(pix)


def check(flat, ic):
    dr, out, crc = directory(flat), bytearray(), 0
    for i in range(1, len(dr)):
        so, rl, n, dst, w, h = dr[i]
        raw, end = unrle(ic, so, rl)
        pix = huff_decode(raw, n)
        crc = zlib.crc32(pix, crc)
        enc, rl2, n2 = encode(w, h, pix)           # pad bytes kept (not always 0)
        assert (enc, rl2, n2) == (ic[so:end], rl, n), f'icon {i} not byte-identical'
        assert so == len(out) and dst == (dr[i - 1][3] + dr[i - 1][2] if i > 1 else 0)
        out += enc
    assert bytes(out) == ic, 'Icon.bin rebuild differs'
    return len(dr) - 1, crc


def append(flat, ic, items):
    """Append (w, h, blob, rlen, dsize) icons after the last id. The id right
    after the old last one is the GUI's table sentinel (count + 1, compared
    literally all over the GUI), so it gets an 8x4 transparent dummy and the
    real icons start one later. -> (new Icon.bin, [(id, entry)])."""
    dr = directory(flat)
    dst, out, ents = dr[-1][3] + dr[-1][2], bytearray(ic), []
    for k, (w, h, blob, rl, n) in enumerate([(8, 4) + encode(8, 4, bytes(32))] + items):
        e = (len(out), rl, n, dst, w, h)
        out += blob
        dst += n
        ents.append((len(dr) + k, e))
    for i, e in ents:                                # decodes back
        assert len(huff_decode(unrle(out, e[0], e[1])[0], e[2])) == e[2]
    return bytes(out), ents


def main(a):
    if a[0] == 'check':
        for fl, icp in ((a[1], a[2]), (a[3], a[4])):
            flat, ic = open(fl, 'rb').read(), open(icp, 'rb').read()
            n, crc = check(flat, ic)
            print(f'{body_of(flat)}: {n} icons, Icon.bin rebuilt byte-identical '
                  f'({len(ic)} bytes), pixel crc {crc:08x}')
        assert huff_decode(huff_encode(bytes(range(256))[::-1] * 2), 512) == \
            bytes(range(256))[::-1] * 2
        print('ok')
    elif a[0] in ('png', 'sheet'):
        import os
        flat, ic = open(a[1], 'rb').read(), open(a[2], 'rb').read()
        dr, pal, b = directory(flat), palette(flat), body_of(flat)
        if a[0] == 'png':
            os.makedirs(a[3], exist_ok=True)
            for i in (map(int, a[4:]) if a[4:] else range(1, len(dr))):
                w, h, pix = decode(flat, ic, i)
                to_png(w, h, pix, pal, os.path.join(a[3], f'{b}_{i:04d}.png'))
        else:
            from PIL import Image, ImageDraw
            lo, hi = (int(a[4]), int(a[5])) if a[4:] else (1, len(dr) - 1)
            ids = range(lo, hi + 1)
            cell, cols = 110, 16
            sh = Image.new('RGBA', (cols * cell, -(-len(ids) // cols) * cell), (40, 40, 40, 255))
            dw = ImageDraw.Draw(sh)
            for k, i in enumerate(ids):
                w, h, pix = decode(flat, ic, i)
                im = Image.new('RGBA', (w, h))
                im.putdata([pal[v][:3] + ((0,) if v == 0 else (255,)) for v in pix])
                im.thumbnail((cell - 4, cell - 16))
                x, y = k % cols * cell, k // cols * cell
                sh.paste(im, (x + 2, y + 14), im)
                dw.text((x + 2, y), f'{i} {w}x{h}', fill=(255, 255, 0, 255))
            sh.save(a[3])
    elif a[0] in ('add', 'port'):
        if a[0] == 'add':
            flat, ic = open(a[1], 'rb').read(), open(a[2], 'rb').read()
            out, pal = a[3], palette(flat)
            items = [(w, h) + encode(w, h, pix)
                     for w, h, pix in (from_png(x, pal) for x in a[4:])]
        else:
            sf, si = open(a[1], 'rb').read(), open(a[2], 'rb').read()
            flat, ic, out = open(a[3], 'rb').read(), open(a[4], 'rb').read(), a[5]
            sd, items = directory(sf), []
            for i in map(int, a[6:]):                # same codec: copy the bytes
                so, rl, n, _, w, h = sd[i]
                items.append((w, h, si[so:unrle(si, so, rl)[1]], rl, n))
        new, entries = append(flat, ic, items)
        open(out, 'wb').write(new)
        for i, e in entries:
            print(f'id {i}: ' + ' '.join(f'{x:#x}' for x in e) +
                  f'  entry {struct.pack("<4I2H", *e).hex()}')
        last = entries[-1][1]
        print(f'count {entries[-1][0]:#x} (was {len(directory(flat)) - 1:#x}); '
              f'Icon.bin {len(new):#x}; decoded total {last[3] + last[2]:#x}')
    else:
        sys.exit(__doc__)


if __name__ == '__main__':
    main(sys.argv[1:] or ['help'])
