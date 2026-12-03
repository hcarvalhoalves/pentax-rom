#!/usr/bin/env python3
"""The factory envelope of a PRIME IV firmware stream: the shape every
factory update file's LZ77 stream has (FACT, walking KP 1.11, 1.30, 1.31 and
K-1 II 2.51), which the emulator's NAND boot (hw/arm/pentax/nand.c),
apply.py and fwtest.py all hold a stream to.

    envelope.py FIRMWARE...          (update zips or bare update .bin files)

prints each file's stream figures and the first rule it breaks (offsets
+N are from the stream start, file 0x200: the NAND's logical offsets); exit 1 if
any file breaks one. `envelope.py --self-test FIRMWARE...` also checks that
one mutated stream per rule fails with that rule.

The rules (the stream starts at file 0x200, NAND logical block 0):
  E1 blocks of a u16be length: 0xE000 = a stored block of exactly 0x6000
     bytes, 0 ends the stream; an LZ block's tokens decode (no offset 0, no
     reference before the image start) and end on its 00 00 terminator
  E2 block sizes, decoded: the first 0x8000, every later one 0x6000, the
     last at most that and not empty (KP 0x1FE8, K-1 II 0x6000); the first
     and the last block are LZ blocks (stored ones sit between: factory
     indices 478..627)
  E3 an LZ block's length is < 0x6000 (factory 0x67..0x55F1)
  E4 an LZ block's 00 00 terminator sits under a copy-map bit of 1 and every
     map bit after it is 0
  E5 no length-extension byte is 0 (no length 10, no 0xFF chain ending in 0)
  E7 the decoded image length of the body (BODY_IMAGE)
  E8 the file is zero from the stream end to 0x7E0200 (logical block 0x3F)
No rule (factory streams do both): matches up to 0x6000 long, offsets up to
8191 reaching into earlier blocks (E6); unaligned block starts (E9).
INF: the camera's pre-loader accepts at least this envelope; what else it
accepts is unknown, so the tools and the board refuse anything outside it.
"""
import os
import sys

BODY_IMAGE = {"KP": 0x12FFFE8, "K-1 Mark II": 0x2000000}   # E7
STORED, STORED_LEN = 0xE000, 0x6000
FIRST, LATER = 0x8000, 0x6000                               # E2
LZ_MAX = 0x6000                                             # E3: payload < this
ZERO_TO = 0x7E0200 - 0x200                                  # E8, stream offset


def walk(s):
    """Yield (stream offset, length field, decoded size, rule or None) per
    block, then (end offset, 0, 0, None) after the end marker; stops after
    the first block that breaks E1/E3/E4/E5."""
    p = out = 0
    while True:
        if p + 2 > len(s):
            yield p, None, 0, "E1: no end marker (the stream runs off at +0x%x)" % p
            return
        n = s[p] << 8 | s[p + 1]
        if n == 0:
            yield p + 2, 0, 0, None
            return
        if n == STORED:
            if p + 2 + STORED_LEN > len(s):
                yield p, n, 0, "E1: stored block at +0x%x runs off the stream" % p
                return
            out += STORED_LEN
            yield p, n, STORED_LEN, None
            p += 2 + STORED_LEN
            continue
        if n > 0x8000:
            yield p, n, 0, "E1: 0x%x at +0x%x is not a block length" % (n, p)
            return
        if n >= LZ_MAX:
            yield p, n, 0, ("E3: block at +0x%x is 0x%x long (an LZ block is "
                            "< 0x6000)" % (p, n))
            return
        q, end, mask, cmap, a, bad = p + 2, p + n, 0, 0, out, None   # end: 00 00
        if end + 2 > len(s):
            yield p, n, 0, "E1: block at +0x%x runs off the stream" % p
            return
        while q < end:
            if mask == 0:
                cmap, mask = s[q] << 8 | s[q + 1], 0x8000
                q += 2
                continue
            if cmap & mask:
                s0, s1 = s[q], s[q + 1]
                q += 2
                ln = (s0 & 7) + 3
                if ln == 10:
                    while True:
                        b = s[q]
                        q += 1
                        ln += b
                        if b == 0 and not bad:
                            bad = "E5: extension byte 0 at +0x%x" % (q - 1)
                        if b != 0xFF:
                            break
                off = (s0 & 0xF8) << 5 | s1
                if not off or off > out:
                    yield p, n, 0, "E1: bad back-reference at +0x%x" % (q - 2)
                    return
                out += ln
            else:
                q += 1
                out += 1
            mask >>= 1
        if q != end or s[q] or s[q + 1]:
            yield p, n, 0, "E1: block at +0x%x has no 00 00 terminator in place" % p
            return
        if not bad and not (mask and cmap & mask):
            bad = "E4: block at +0x%x: its terminator's map bit is 0" % p
        if not bad and cmap & (mask - 1):
            bad = "E4: block at +0x%x: map bits set after its terminator" % p
        yield p, n, out - a, bad
        if bad:
            return
        p = end + 2


def check(s, body=None):
    """The first envelope rule the stream S (file bytes from 0x200 on, as far
    as known) breaks, as "En: detail", or None. BODY (detect.py's name) adds
    E7; without it the image length is not checked."""
    sizes, kinds = [], []
    for p, n, size, bad in walk(s):
        if bad:
            return bad
        if n == 0:
            break
        i = len(sizes)
        want = FIRST if i == 0 else LATER
        if i and sizes[-1] != (FIRST if i == 1 else LATER):
            return "E2: block %d decodes to 0x%x bytes, not 0x%x" % (
                i - 1, sizes[-1], FIRST if i == 1 else LATER)
        if size > want:
            return "E2: block %d decodes to 0x%x bytes, over 0x%x" % (i, size, want)
        sizes.append(size)
        kinds.append(n == STORED)
    if sizes and not sizes[-1]:
        return "E2: the last block (%d) decodes to 0 bytes" % (len(sizes) - 1)
    if kinds and (kinds[0] or kinds[-1]):
        return "E2: block %d is stored; the first and last are LZ blocks" % (
            0 if kinds[0] else len(kinds) - 1)
    if body is not None and sum(sizes) != BODY_IMAGE[body]:
        return "E7: image 0x%x bytes, the %s's is 0x%x" % (
            sum(sizes), body, BODY_IMAGE[body])
    tail = s[p:ZERO_TO]
    if any(tail):
        z = next(i for i, b in enumerate(tail) if b)
        return "E8: byte 0x%02x at +0x%x, between the stream end +0x%x and " \
               "+0x7E0000 (all zero)" % (tail[z], p + z, p)
    return None


def figures(s):
    """The survey row of a stream (no checks)."""
    blocks = [b for b in walk(s)]
    end = blocks[-1][0]
    body = blocks[:-1]
    lz = [n for _, n, _, _ in body if n != STORED]
    return dict(end=0x200 + end, blocks=len(body), stored=len(body) - len(lz),
                image=sum(z for _, _, z, _ in body), first=body[0][2],
                last=body[-1][2], lz=(min(lz), max(lz)),
                odd=sum(p & 1 for p, _, _, _ in body))


def mutations(s):
    """[(rule, stream)]: S (a factory stream, file bytes from 0x200 on) with
    one rule broken each, decoding to the same image where the rule allows;
    for the self-test and the board's negative tests."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import pcomp
    import pdecomp
    blocks = list(walk(s))[:-1]
    cut = [p for p, _, _, _ in blocks] + [blocks[-1][0] + 2 + (
        STORED_LEN if blocks[-1][1] == STORED else blocks[-1][1])]
    end = cut[-1] + 2
    pad = lambda t: t + bytes(max(0, ZERO_TO - len(t))) + s[max(ZERO_TO, len(t)):]  # noqa: E731

    def tokens(p, n):
        """(flag, bytes) tokens of the LZ block at P, terminator excluded."""
        q, e, mask, toks = p + 2, p + n, 0, []
        while q < e:
            if mask == 0:
                cmap, mask = s[q] << 8 | s[q + 1], 0x8000
                q += 2
                continue
            a = q
            if cmap & mask:
                q += 2
                if s[a] & 7 == 7:
                    while s[q] == 0xFF:
                        q += 1
                    q += 1
            else:
                q += 1
            toks.append((bool(cmap & mask), s[a:q]))
            mask >>= 1
        return toks

    def block(toks, term=1, tail=0):
        out = bytearray()
        toks = toks + [(term, b"\0\0")]
        for i in range(0, len(toks), 16):
            g = toks[i:i + 16]
            m = sum(0x8000 >> j for j, (f, _) in enumerate(g) if f)
            if i + 16 >= len(toks):
                m |= tail << (16 - len(g)) - 1 if len(g) < 16 else 0
            out += bytes((m >> 8, m & 0xFF)) + b"".join(t for _, t in g)
        return bytes((len(out) >> 8, len(out) & 0xFF)) + out

    def swap(i, new):
        return pad(s[:cut[i]] + new + s[cut[i + 1]:end])

    lzi = next(i for i, b in enumerate(blocks) if b[1] != STORED and i)
    p, n = blocks[lzi][0], blocks[lzi][1]
    toks = tokens(p, n)
    longi = next(j for j, (f, t) in enumerate(toks)      # one ext byte, 13..264
                 if f and t[0] & 7 == 7 and len(t) == 3 and 3 <= t[2] != 10)
    t = toks[longi][1]
    rest = t[2]          # split 10 + rest into 10 (ext 0) + rest, same offset
    second = bytes((t[0] & 0xF8 | (rest - 3 if rest < 10 else 7), t[1])) + (
        bytes((rest - 10,)) if rest > 10 else b"")
    split = toks[:longi] + [(1, bytes((t[0], t[1], 0))), (1, second)] + toks[longi + 1:]
    flat = bytes(pdecomp.decompress(bytes(0x200) + s[:end], start=0x200)[0][:FIRST])
    halves = (pcomp.compress(flat[:0x4000])[:-2] + pcomp.compress(flat[0x4000:])[:-2])
    sti = next(i for i, b in enumerate(blocks) if b[1] == STORED)
    raw = s[cut[sti] + 2:cut[sti + 1]]
    lits = [(0, raw[k:k + 1]) for k in range(len(raw))]
    cases = [
        ("E1", swap(lzi, b"\x90\x00" + s[cut[lzi] + 2:cut[lzi + 1]])),
        ("E2", swap(0, halves)),
        ("E3", swap(sti, block(lits))),
        ("E4", swap(lzi, block(toks, term=0))),
        ("E4", swap(lzi, block(toks, tail=1))),
        ("E5", swap(lzi, block(split))),
        ("E2", pad(s[:cut[-1]] + b"\x00\x04\x80\x00\x00\x00\0\0")),
        ("E2", pad(s[:cut[-1]] + b"\xe0\x00" + raw + b"\0\0")),
        ("E7", pad(s[:cut[-2]] + b"\0\0")),
        ("E8", pad(s[:end] + b"\0\0\x12\x34")),
    ]
    return [("ok", swap(lzi, block(toks)))] + cases


def _self_test(s, body):
    """Each mutation fails with its rule; re-encoding a block unchanged passes."""
    for rule, m in mutations(s):
        if rule == "ok":
            assert check(m, body) is None, "re-encoding is not neutral"
            continue
        got = check(m, body)
        assert got and got.startswith(rule + ":"), (rule, got)
        print("  self-test %s -> %s" % (rule, got))


def main(argv):
    here = os.path.dirname(os.path.abspath(__file__))
    sys.path.insert(0, os.path.join(here, "..", ".."))
    import detect
    selftest = "--self-test" in argv
    bad = 0
    print("%-16s %-12s %9s %6s %6s %9s %6s %6s %13s %5s  %s" % (
        "file", "body", "end", "blocks", "stored", "image", "first", "last",
        "LZ length", "odd", "envelope"))
    for f in [a for a in argv if a != "--self-test"]:
        name, fw, _, body = detect.identify(f)
        s = fw[0x200:]
        rule = check(s, body)
        try:
            g = figures(s)
            row = "0x%07x %6d %6d %#9x %#6x %#6x %6s..%-5s %5d" % (
                g["end"], g["blocks"], g["stored"], g["image"], g["first"],
                g["last"], hex(g["lz"][0]), hex(g["lz"][1]), g["odd"])
        except Exception:                   # noqa: BLE001 (a broken stream)
            row = "%-72s" % "?"
        print("%-16s %-12s %s  %s" % (os.path.basename(f)[:16], body, row, rule or "pass"))
        bad += rule is not None
        if selftest and rule is None:
            _self_test(s, body)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
