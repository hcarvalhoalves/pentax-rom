#!/usr/bin/env python3
"""Recognise a PENTAX firmware update file: its generation, its body, and
that generation's backends. The one place the header rules live; launch.sh,
patch.py and fwtest.py all use it.

    detect.py FIRMWARE        (an update zip, or a bare update .bin)

prints `UPDATE_NAME ARCH BODY GENERATION` (BODY with _ for spaces), e.g.
`fwdc232b.bin prime-iv KP PRIME IV`; exit 1 with a message on stderr when the
file is not a firmware this project recognises.
"""
import importlib
import os
import sys
import zipfile

ROOT = os.path.dirname(os.path.abspath(__file__))

# Header checks on the first 0x200 bytes (all four end in the A55A5AA5 marker
# at 0x1FC; details in each tree's firmware/ARCHITECTURE.md):
#   PRIME IV   "PENTAX " at 0, plain little-endian header, compressed body;
#              the body from the project number at +0x18 (the updater's P)
#   PRIME III  "Copyright" at 0x124 (XOR-obfuscated LE header around it), model u16 LE at 0x110
#   PRIME II   "Copyright" at 0x24, big-endian, model u16 BE at 0x12 = 0x218 (obfuscated body)
#   PRIME      "Copyright" at 0x24, big-endian, model u16 BE at 0x12 = 0x1A5 (plain)
PRIME_IV_BODIES = {0x245: "KP", 0x255: "K-1 Mark II"}
GENERATIONS = {"prime-iv": "PRIME IV", "prime-iii": "PRIME III",
               "prime-ii": "PRIME II", "prime": "PRIME"}
KNOWN = "K-1 Mark II, KP, K-3 II, K-5 II, K10D"

# A generation's backends: <arch>/<path>, a Python module (interface in
# PATCHING.md, "Adding a generation").
BACKENDS = {"patch": "patches/apply.py", "fwtest": "emulator/fwupdate_test.py"}


def generation(h):
    """(arch, body) from an update file's first 0x200 bytes, or None."""
    le = int.from_bytes(h[0x110:0x112], "little")
    be = int.from_bytes(h[0x12:0x14], "big")
    if h[:7] == b"PENTAX ":
        p = int.from_bytes(h[0x18:0x1C], "little")
        return "prime-iv", PRIME_IV_BODIES.get(p, "project 0x%x" % p)
    if h[0x124:0x12D] == b"Copyright" and le == 0x23A:
        return "prime-iii", "K-3 II"
    if h[0x24:0x2D] == b"Copyright" and be == 0x218:
        return "prime-ii", "K-5 II"
    if h[0x24:0x2D] == b"Copyright" and be == 0x1A5:
        return "prime", "K10D"
    return None


def find_update(zf):
    """The update file's name in an open zip (fwdc*.bin, any directory)."""
    for n in zf.namelist():
        base = n.rsplit("/", 1)[-1].lower()
        if base.startswith("fwdc") and base.endswith(".bin"):
            return n
    sys.exit("no fwdc*.bin in the zip")


def update_file(path):
    """(name, bytes) of the update file in a zip, or of a bare .bin."""
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as z:
            n = find_update(z)
            return n, z.read(n)
    return os.path.basename(path), open(path, "rb").read()


def identify(path):
    """(update name, update bytes, arch, body), or exit with a message."""
    name, fw = update_file(path)
    g = generation(fw[:0x200])
    if not g:
        sys.exit("%s: %s is not a firmware this project recognises (%s)"
                 % (path, os.path.basename(name), KNOWN))
    return (name, fw) + g


def backend(arch, kind, body):
    """Import <arch>'s backend module of KIND, or exit saying it has none."""
    p = os.path.join(ROOT, arch, BACKENDS[kind])
    if not os.path.isfile(p):
        g = GENERATIONS[arch]
        sys.exit("This is a PENTAX %s firmware (%s); %s has no %s backend yet, "
                 "see %s/README.md" % (body, g, g, kind, arch))
    sys.path.insert(0, os.path.dirname(p))
    return importlib.import_module(os.path.basename(p)[:-3])


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    name, _, arch, body = identify(sys.argv[1])
    print(name, arch, body.replace(" ", "_"), GENERATIONS[arch])
