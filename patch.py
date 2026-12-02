#!/usr/bin/env python3
"""Apply firmware patches to a factory PENTAX firmware update zip, any body.

    patch.py FACTORY.zip PATCH [PATCH...] [-o OUT.zip]
    patch.py FACTORY.zip --list

Recognises the generation and body from the update file (detect.py) and hands
the work to that generation's patch backend (PRIME IV: prime-iv/patches/apply.py).
Several PATCHes make a set, applied in order. --list names the patches that
apply to this firmware. Then vet the output with fwtest.py; see PATCHING.md.
"""
import argparse
import hashlib
import sys

import detect


def main():
    ap = argparse.ArgumentParser(usage=__doc__.split("\n\n")[1].strip())
    ap.add_argument("zip")
    ap.add_argument("patch", nargs="*", help="patch modules, applied in order")
    ap.add_argument("-o", "--out")
    ap.add_argument("--list", action="store_true",
                    help="list the patches that apply to this firmware")
    a = ap.parse_args()
    if bool(a.patch) == a.list:
        ap.error("give PATCH names or --list")
    name, fw, arch, body = detect.identify(a.zip)
    be = detect.backend(arch, "patch", body)
    print("patch: PENTAX %s, %s (%s)" % (body, name, detect.GENERATIONS[arch]))
    if a.list:
        for n, d in be.available(fw):
            print("  %-24s %s" % (n, d))
        return
    out = be.apply(a.zip, a.patch, a.out)
    _, new = detect.update_file(out)
    print("patch: %s update file sha256 %s" % (out, hashlib.sha256(new).hexdigest()))


if __name__ == "__main__":
    sys.exit(main())
