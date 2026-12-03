#!/usr/bin/env python3
"""Vet a PENTAX firmware update file by its whole update cycle on the
emulated camera.

    fwtest.py --update-fw FIRMWARE [--boot-fw ZIP] [--display] [--manual] [--keep]

--update-fw FIRMWARE, the file under test, is an update zip (patch.py's output, or a factory one) or a bare
update .bin. Recognises its generation and body (detect.py) and hands the run
to that generation's update-test backend (PRIME IV:
prime-iv/emulator/fwupdate_test.py). The emulated camera boots only from its
NAND, so the cycle is a body's: the NAND is programmed with --boot-fw (any
firmware zip for that body, patched or not; default: the factory zip for
that body in the repo root, recognised by its update file's sha256 in the
backend's FACTORY list) and the camera boots it (boot_before); the file goes
on a fresh card and the camera's own update flashes it (update); the camera
restarts from the NAND as the update left it and must boot the new image
and take a still (boot_after).
  --display  show the QEMU window (default: headless)
  --manual   only hold the update key at power-on; drive the update yourself
             and close the window when done (the boots before and after stay
             scripted)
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
    sys.exit("no factory zip for the PENTAX %s in %s; give --boot-fw" % (body, ROOT))


def main():
    ap = argparse.ArgumentParser(usage=__doc__.split("\n\n")[1].strip())
    ap.add_argument("--update-fw", required=True, metavar="FIRMWARE",
                    help="the update file to flash (zip or bare .bin)")
    ap.add_argument("--boot-fw", metavar="ZIP",
                    help="the firmware the camera boots (default: the factory zip)")
    ap.add_argument("--display", action="store_true")
    ap.add_argument("--manual", action="store_true")
    ap.add_argument("--keep", action="store_true")
    a = ap.parse_args()
    a.display |= a.manual
    sys.stdout.reconfigure(line_buffering=True)   # in order with launch.sh's lines

    name, fw, arch, body = detect.identify(a.update_fw)
    be = detect.backend(arch, "fwtest", body)
    boot = os.path.abspath(a.boot_fw or factory_zip(be, body))
    if detect.identify(boot)[2:] != (arch, body):
        sys.exit("--boot-fw %s is not a PENTAX %s firmware" % (boot, body))
    print("fwtest: PENTAX %s (%s), %s; booting %s"
          % (body, detect.GENERATIONS[arch], name, os.path.basename(boot)))

    t0 = time.time()
    r = be.vet(fw, body, boot, os.path.join(ROOT, "launch.sh"), a.display, a.manual)
    wall = time.time() - t0
    fails = r["fails"]

    now = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    dirty = " (dirty)" if git("status", "--porcelain", "--untracked-files=no") != "?" else ""
    head = [
        ("result", "FAIL" if fails else "PASS"),
        ("tested_at", now),
        ("update_fw", os.path.basename(a.update_fw)),
        ("update_fw_sha256", sha(open(a.update_fw, "rb").read())),
        ("generation", detect.GENERATIONS[arch]),
        ("update_file_size", len(fw)),
        ("update_file_sha256", sha(fw)),
        ("boot_fw", "%s sha256 %s (%s)" % (
            os.path.basename(boot), sha(open(boot, "rb").read()),
            be.FACTORY.get(sha(detect.update_file(boot)[1]), "not a factory file"))),
        ("repo_commit", git("rev-parse", "HEAD") + dirty),
        ("qemu_commit", (git("-C", "qemu", "rev-parse", "HEAD")
                         if os.path.exists(os.path.join(ROOT, "qemu", ".git"))
                         else git("rev-parse", "HEAD:qemu") + " (submodule pointer)") + (
            " (QEMU_DIR %s)" % os.environ["QEMU_DIR"] if os.environ.get("QEMU_DIR") else "")),
        ("mode", ("manual" if a.manual else "scripted") + (", display" if a.display else ", headless")),
        ("wall_seconds", "%.0f" % wall),
    ]
    rep = a.update_fw + ".tested.txt"
    with open(rep, "w") as f:
        f.write("# PENTAX firmware update test (fwtest.py)\n")
        f.writelines("%s: %s\n" % kv for kv in head + r["facts"])
        f.writelines("fail: %s\n" % x for x in fails)
        f.write("\n## What this proves\n%s\n\n## Updater console (key lines)\n%s\n"
                % (r["proves"] if not fails else "Nothing: the test failed.",
                   "\n".join(r["log"])))
    if fails:
        print("fwtest: FAIL\n  " + "\n  ".join(fails))
        if r["workdir"]:
            print("fwtest: kept %s" % r["workdir"])
        print("fwtest: report %s" % rep)
        return 1
    print("fwtest: PASS; report %s" % rep)
    if not a.keep:
        shutil.rmtree(r["workdir"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
