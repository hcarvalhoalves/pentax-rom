#!/usr/bin/env python3
"""Vet a PENTAX firmware update file by letting the emulated camera flash it.

    fwtest.py FIRMWARE [--base ZIP] [--display] [--manual] [--keep]

FIRMWARE is an update zip (patch.py's output, or a factory one) or a bare
update .bin. Recognises its generation and body (detect.py) and hands the run
to that generation's update-test backend (PRIME IV:
prime-iv/emulator/fwupdate_test.py), which boots the stock firmware in --base
(default: the factory zip for that body in the repo root, recognised by
its update file's sha256 in the backend's FACTORY list), puts the file on a fresh card and runs the camera's own update.
  --display  show the QEMU window (default: headless)
  --manual   only hold the update key at power-on; drive the update yourself
             and close the window when done
  --keep     keep the private cache (it is kept anyway on a failure)
Writes FIRMWARE.tested.txt (result, metadata, the backend's report) next to
FIRMWARE. Exit 0 on PASS, 1 otherwise. See PATCHING.md.
"""
import argparse
import datetime
import glob
import hashlib
import os
import shutil
import subprocess
import sys
import time

import detect

ROOT = detect.ROOT


def sha(b):
    return hashlib.sha256(b).hexdigest()


def git(*a):
    r = subprocess.run(["git", "-C", ROOT, *a], capture_output=True, text=True)
    return r.stdout.strip() or "?"


def factory_zip(be, body):
    """The factory zip for this body in the repo root: a zip whose update file
    is one the backend lists as factory (be.FACTORY, sha256 -> name)."""
    for z in sorted(glob.glob(os.path.join(ROOT, "*.zip"))):
        try:
            name = be.FACTORY.get(sha(detect.update_file(z)[1]), "")
        except (SystemExit, OSError):
            continue
        if name.startswith(body + " "):
            return z
    sys.exit("no factory zip for the PENTAX %s in %s; give --base" % (body, ROOT))


def main():
    ap = argparse.ArgumentParser(usage=__doc__.split("\n\n")[1].strip())
    ap.add_argument("firmware")
    ap.add_argument("--base")
    ap.add_argument("--display", action="store_true")
    ap.add_argument("--manual", action="store_true")
    ap.add_argument("--keep", action="store_true")
    a = ap.parse_args()
    a.display |= a.manual
    sys.stdout.reconfigure(line_buffering=True)   # in order with launch.sh's lines

    name, fw, arch, body = detect.identify(a.firmware)
    be = detect.backend(arch, "fwtest", body)
    base = os.path.abspath(a.base or factory_zip(be, body))
    if detect.identify(base)[2:] != (arch, body):
        sys.exit("--base %s is not a PENTAX %s firmware" % (base, body))
    print("fwtest: PENTAX %s (%s), %s; booting %s"
          % (body, detect.GENERATIONS[arch], name, os.path.basename(base)))

    t0 = time.time()
    r = be.vet(fw, body, base, os.path.join(ROOT, "launch.sh"), a.display, a.manual)
    wall = time.time() - t0
    fails = r["fails"]

    now = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    dirty = " (dirty)" if git("status", "--porcelain", "--untracked-files=no") != "?" else ""
    head = [
        ("result", "FAIL" if fails else "PASS"),
        ("tested_at", now),
        ("firmware", os.path.basename(a.firmware)),
        ("firmware_sha256", sha(open(a.firmware, "rb").read())),
        ("generation", detect.GENERATIONS[arch]),
        ("update_file_size", len(fw)),
        ("update_file_sha256", sha(fw)),
        ("boot_firmware", "%s sha256 %s (%s)" % (
            os.path.basename(base), sha(open(base, "rb").read()),
            be.FACTORY.get(sha(detect.update_file(base)[1]), "not a known factory file"))),
        ("repo_commit", git("rev-parse", "HEAD") + dirty),
        ("qemu_commit", git("-C", "qemu", "rev-parse", "HEAD") + (
            " (QEMU_DIR %s)" % os.environ["QEMU_DIR"] if os.environ.get("QEMU_DIR") else "")),
        ("mode", ("manual" if a.manual else "scripted") + (", display" if a.display else ", headless")),
        ("wall_seconds", "%.0f" % wall),
    ]
    rep = a.firmware + ".tested.txt"
    with open(rep, "w") as f:
        f.write("# PENTAX firmware update test (fwtest.py)\n")
        f.writelines("%s: %s\n" % kv for kv in head + r["facts"])
        f.writelines("fail: %s\n" % x for x in fails)
        f.write("\n## What this proves\n%s\n\n## Updater console (key lines)\n%s\n"
                % (r["proves"] if not fails else "Nothing: the test failed.",
                   "\n".join(r["log"])))
    if fails:
        print("fwtest: FAIL\n  " + "\n  ".join(fails))
        print("fwtest: kept %s; report %s" % (r["workdir"], rep))
        return 1
    print("fwtest: PASS; report %s" % rep)
    if not a.keep:
        shutil.rmtree(r["workdir"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
