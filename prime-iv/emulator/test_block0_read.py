#!/usr/bin/env python3
"""Prove the block0_read vendor command returns real NAND block 0 on the emulator.

    prime-iv/emulator/test_block0_read.py [FIRMWARE.zip]

Builds FIRMWARE.zip with the block0_read + block0_read_selftest patches, boots it
through launch.sh (headless, FIRST_BOOT=skip, ICOUNT=shift=3,sleep=off, a keys
script that quits at the status screen), and checks the `B0SELFTEST` lines the
self-test prints against block 0 of the NAND the board actually booted from.

The self-test drives the real vendor dispatcher (there is no USB device model,
TODO.md) for pages 0/1/2 of group 0x06 and prints, per page: the status, the
result word count, an additive sum of the 512 result words and the first 8 words.
This checks each page came back with status 0x01 and 512 words, and that its sum
and head words equal block 0 page N read straight from nand.img. Page 0 must begin
"FUJITSU!".

Env: QEMU_DIR (a prebuilt qemu-build dir; else launch.sh builds the submodule),
PENTAX_CACHE (default a temp dir). FIRMWARE.zip defaults to k1II_v251.zip or
kp_v131.zip at the repo root.
"""
import os
import re
import struct
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
PAGE, MAIN = 2112, 2048                 # NAND page: 2048 main + 64 spare


def block0_page(nand, p):
    """Main area of block 0 page p, de-inverted (the board image is bit-flipped)."""
    off = p * PAGE
    return bytes(x ^ 0xFF for x in nand[off:off + MAIN])


def page_sum_head(buf):
    words = struct.unpack("<512I", buf)
    return sum(words) & 0xFFFFFFFF, words[:8]


def parse_console(text):
    """{page: {status, words, sum, head[]}} from the B0SELFTEST lines (first run)."""
    pages, cur = {}, None
    for line in text.splitlines():
        m = re.search(r"B0SELFTEST (\w+) (.+)$", line)
        if not m:
            continue
        key, val = m.group(1), m.group(2).strip()
        if key == "page":
            p = int(val)
            if p in pages:              # second mode change: stop at the first full run
                break
            cur = pages.setdefault(p, {"head": []})
        elif key == "status":
            cur["status"] = int(val, 0)
        elif key == "words":
            cur["words"] = int(val, 0)
        elif key == "sum":
            cur["sum"] = int(val, 0)
        elif key == "w":
            cur["head"].append(int(val, 0))
    return pages


def main(zip_path):
    body = "kp" if "kp" in os.path.basename(zip_path).lower() else "k1"
    cache = os.environ.get("PENTAX_CACHE") or tempfile.mkdtemp(prefix="b0test-")
    os.makedirs(cache, exist_ok=True)
    out = os.path.join(cache, body)
    patched = os.path.join(cache, "patched.zip")

    subprocess.run([os.path.join(ROOT, "patch.py"), zip_path,
                    "block0_read", "block0_read_selftest", "-o", patched],
                   check=True, cwd=ROOT)

    keys = os.path.join(cache, "b0.keys")
    with open(keys, "w") as f:
        f.write("wait 20000 New Mode Id 1\n+1500 quit\n")
    env = dict(os.environ, ICOUNT="shift=3,sleep=off", DISPLAY_OPT="-display none",
               FIRST_BOOT="skip", PENTAX_CACHE=cache,
               MACHINE_OPTS="keys=" + keys)
    subprocess.run([os.path.join(ROOT, "launch.sh"), patched],
                   check=True, cwd=ROOT, env=env)

    with open(os.path.join(out, "console.txt"), "rb") as f:
        console = f.read().decode("latin-1")
    assert "Exception detected" not in console, "firmware raised an exception"
    assert "Assertion failed" not in console, "firmware assertion failed"
    pages = parse_console(console)
    assert set(pages) == {0, 1, 2}, "missing B0SELFTEST pages: %s" % sorted(pages)

    with open(os.path.join(out, "nand.img"), "rb") as f:
        nand = f.read()
    for p in (0, 1, 2):
        got = pages[p]
        want_sum, want_head = page_sum_head(block0_page(nand, p))
        assert got["status"] == 0x01, "page %d status 0x%x != 0x01" % (p, got["status"])
        assert got["words"] == 0x200, "page %d word count %d != 512" % (p, got["words"])
        assert got["sum"] == want_sum, \
            "page %d sum 0x%08x != 0x%08x" % (p, got["sum"], want_sum)
        assert got["head"] == list(want_head), \
            "page %d head %s != %s" % (p, [hex(x) for x in got["head"]],
                                       [hex(x) for x in want_head])
    assert pages[0]["head"][0] == 0x494A5546, "page 0 does not begin FUJITSU!"
    print("ok: block 0 pages 0/1/2 returned by the 0xF0 group-0x06 command match nand.img (%s)" % body)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        fw = sys.argv[1]
    else:
        for name in ("k1II_v251.zip", "kp_v131.zip"):
            if os.path.exists(os.path.join(ROOT, name)):
                fw = os.path.join(ROOT, name)
                break
        else:
            sys.exit("no firmware zip given and none found at the repo root")
    main(fw)
