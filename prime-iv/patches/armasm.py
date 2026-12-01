#!/usr/bin/env python3
"""Assemble a patch's ARM stub source (.s) into the bytes the patch commits.

    armasm.py FILE.s            print the .text bytes as hex
    armasm.py --check MODULE    reassemble MODULE.s, compare with MODULE.CODE_HEX

Needs the host clang (`--target=armv7-none-eabi`); apply.py does not, it uses
the committed hex. The source must assemble without relocations: branch to a
firmware address through `.set X, cave + (VA - BASE)` (a label offset, which
the assembler resolves), and load cave data addresses as plain numbers or as
`BASE + (label - cave)`. Any relocation section is an error.
"""
import importlib
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent


def assemble(src):
    with tempfile.TemporaryDirectory() as t:
        obj = Path(t) / "a.o"
        subprocess.run(["clang", "--target=armv7-none-eabi", "-c", "-o", str(obj),
                        str(src)], check=True)
        e = obj.read_bytes()
    shoff, = struct.unpack_from("<I", e, 0x20)
    shentsize, shnum, shstrndx = struct.unpack_from("<HHH", e, 0x2E)
    sh = [struct.unpack_from("<10I", e, shoff + i * shentsize) for i in range(shnum)]
    strtab = sh[shstrndx][4]
    secs = {}
    for name, _, _, _, off, size, *_ in sh:
        n = e[strtab + name:e.index(b"\0", strtab + name)].decode()
        secs[n] = e[off:off + size]
    rel = [n for n in secs if n.startswith(".rel")]
    if rel:
        sys.exit("%s: relocations %s -- use cave-relative targets" % (src, rel))
    return secs[".text"]


def main():
    if sys.argv[1] == "--check":
        name = sys.argv[2].replace(".py", "")
        sys.path.insert(0, str(HERE))
        mod = importlib.import_module(name)
        got = assemble(HERE / (name + ".s")).hex()
        if got != mod.CODE_HEX:
            sys.exit("%s.s does not match %s.CODE_HEX" % (name, name))
        print("%s: CODE_HEX matches (%d bytes)" % (name, len(got) // 2))
    else:
        print(assemble(sys.argv[1]).hex())


if __name__ == "__main__":
    main()
