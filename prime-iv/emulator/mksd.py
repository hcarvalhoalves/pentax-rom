#!/usr/bin/env python3
"""Build a raw SD-card image (MBR + FAT32) without root or OS tools; mksd.sh
runs it where there is no hdiutil/diskutil (Linux). Same arguments and layout
as mksd.sh on macOS: partition at LBA 63 (type 0x0C), 512-byte clusters,
32 reserved sectors, 2 FATs, label K1II, files in DCIM/<folder>/.
  mksd.py sd.img 256 101_0707 IMK12675.DNG [...]
ponytail: 8.3 names only (no long-name entries), one cluster size; the
camera's own files are all 8.3.
"""
import os, struct, sys, time

SEC, START, RSV = 512, 63, 32
EOC = 0x0FFFFFFF


def name83(n):
    base, _, ext = n.upper().rpartition('.') if '.' in n else (n.upper(), '', '')
    if not base or len(base) > 8 or len(ext) > 3:
        sys.exit(f'{n}: not an 8.3 name')
    return (base.ljust(8) + ext.ljust(3)).encode('ascii')


def stamp(t):
    lt = time.localtime(t)
    return (lt.tm_hour << 11 | lt.tm_min << 5 | lt.tm_sec // 2,
            (lt.tm_year - 1980) << 9 | lt.tm_mon << 5 | lt.tm_mday)


def entry(name, attr, clus, size, t):
    tm, dt = stamp(t)
    return struct.pack('<11sBBBHHHHHHHI', name, attr, 0, 0, tm, dt, dt,
                       clus >> 16, tm, dt, clus & 0xFFFF, size)


def build(img, mb, folder, files):
    if mb & (mb - 1):
        sys.exit(f'size {mb} MiB is not a power of two')
    tot = mb * 2048 - START
    fsz = 1
    while True:  # FAT size: smallest that covers every cluster
        n = tot - RSV - 2 * fsz
        need = -(-(n + 2) * 4 // SEC)
        if need <= fsz:
            break
        fsz = need
    nclus = tot - RSV - 2 * fsz
    data0 = START + RSV + 2 * fsz       # absolute LBA of cluster 2
    fat = [0x0FFFFFF8, EOC] + [0] * nclus
    nxt = [2]

    def alloc(nbytes):
        k = max(1, -(-nbytes // SEC))
        c = nxt[0]
        if c + k > nclus + 2:
            sys.exit('card full')
        for i in range(c, c + k - 1):
            fat[i] = i + 1
        fat[c + k - 1] = EOC
        nxt[0] += k
        return c

    now = time.time()
    out = open(img, 'wb')
    out.truncate(mb << 20)

    def put(c, data):
        out.seek((data0 + c - 2) * SEC)
        out.write(data)

    root, dcim = alloc(SEC), alloc(SEC)
    sub = alloc((len(files) + 2) * 32)
    ents = [entry(b'.          ', 0x10, sub, 0, now),
            entry(b'..         ', 0x10, dcim, 0, now)]
    for f in files:
        st = os.stat(f)
        c = alloc(st.st_size) if st.st_size else 0
        if c:
            put(c, open(f, 'rb').read())
        ents.append(entry(name83(os.path.basename(f)), 0x20, c, st.st_size,
                          st.st_mtime))
    put(sub, b''.join(ents))
    put(dcim, entry(b'.          ', 0x10, dcim, 0, now) +
        entry(b'..         ', 0x10, 0, 0, now) +
        entry(name83(folder), 0x10, sub, 0, now))
    put(root, entry(b'K1II       ', 0x08, 0, 0, now) +
        entry(b'DCIM       ', 0x10, dcim, 0, now))

    fatb = struct.pack(f'<{len(fat)}I', *fat)
    for i in range(2):
        out.seek((START + RSV + i * fsz) * SEC)
        out.write(fatb)

    bs = bytearray(SEC)
    bs[0:11] = b'\xEB\x58\x90MSDOS5.0'
    bs[11:36] = struct.pack('<HBHBHHBHHHII', SEC, 1, RSV, 2, 0, 0, 0xF8, 0,
                            32, 255, START, tot)
    bs[36:90] = struct.pack('<IHHIHH12sBBBI11s8s', fsz, 0, 0, 2, 1, 6,
                            bytes(12), 0x80, 0, 0x29, int(now) & 0xFFFFFFFF,
                            b'K1II       ', b'FAT32   ')
    bs[510:] = b'\x55\xAA'
    fi = bytearray(SEC)
    fi[0:4] = struct.pack('<I', 0x41615252)
    fi[484:496] = struct.pack('<III', 0x61417272, nclus + 2 - nxt[0], nxt[0])
    fi[508:] = struct.pack('<I', 0xAA550000)
    for base in (START, START + 6):     # boot sector + FSInfo, and backup
        out.seek(base * SEC)
        out.write(bs + fi)

    mbr = bytearray(SEC)
    mbr[446:462] = struct.pack('<B3sB3sII', 0, b'\x01\x01\x00', 0x0C,
                               b'\xFE\xFF\xFF', START, tot)
    mbr[510:] = b'\x55\xAA'
    out.seek(0)
    out.write(mbr)
    out.close()
    print(f'{img}: {mb} MiB, {len(files)} file(s) in DCIM/{folder}/')


if __name__ == '__main__':
    if len(sys.argv) < 4:
        sys.exit(__doc__)
    build(sys.argv[1], int(sys.argv[2]), sys.argv[3], sys.argv[4:])
