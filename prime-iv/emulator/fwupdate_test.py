#!/usr/bin/env python3
"""Vet a KP update file by letting the emulated camera flash it.

    fwupdate_test.py FIRMWARE [--base ZIP] [--display] [--manual] [--keep]

FIRMWARE is an update zip (apply.py's output, or a factory one) or a bare
fwdc232b.bin. The camera boots the stock firmware in --base (default
kp_v131.zip in the repo), finds the file at the root of a fresh card, runs its
own user update (MENU held at power-on, Start, OK) and flashes the NAND.

Everything runs in a private cache (a fresh NAND and card; the user's camera
state in ~/.cache/pentax-rom is not touched); only the QEMU build is shared.
  --display  show the QEMU window (default: headless)
  --manual   only hold MENU at power-on; drive the update yourself (Up, Return)
             and close the window when done
  --keep     keep the private cache (it is kept anyway on a failure)
env: ICOUNT (default shift=3,sleep=off), QEMU_DIR, PENTAX_CACHE (for the build)

PASS = the file passes the camera's checks (apply.camera_checks), the updater
logs "user fw update complete!" with no refusal and no sub-MCU "com err", the
board logged no sub-MCU block retry (B prints "complete!" even when its result
is ERROR, and any retry makes that result ERROR without a log line of its own),
the board's sub-MCU flash (its `pentax-mcu:` line) equals the file's decoded
sub-MCU image, and the NAND holds exactly file[0x200:0x1000200]. On PASS it writes FIRMWARE.tested.txt (metadata and
report) next to FIRMWARE. Exit 0 on PASS, 1 otherwise. macOS only (hdiutil).
"""
import argparse
import datetime
import hashlib
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import zipfile

R = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(R, "..", ".."))
sys.path[:0] = [R, os.path.join(R, "..", "firmware"), os.path.join(R, "..", "patches")]
import apply  # noqa: E402
import nandfw  # noqa: E402
import pcomp  # noqa: E402

KP_PROJECT, CARD_NAME = 0x245, "FWDC232B.BIN"
FLASHED = apply.FLASHED
HOLD_MENU = "0 m down\nwait 30000 New Mode Id 168\n+1000 m up\n"


def sha(b):
    return hashlib.sha256(b).hexdigest()


def git(*a):
    r = subprocess.run(["git", "-C", ROOT, *a], capture_output=True, text=True)
    return r.stdout.strip() or "?"


def load(path):
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as z:
            return z.read(apply.find_update(z))
    return open(path, "rb").read()


def nand_stream(img):
    """The bytes the updater wrote, in logical order (nandfw.py's map walk)."""
    with open(img, "rb") as f:
        m128 = struct.unpack_from("<128H", nandfw.block(f, 0), 0x1000)
        if 0xFFFF in m128:
            return None
        return b"".join(nandfw.block(f, b) for b in m128)


def card(img, fw):
    subprocess.run(["sh", os.path.join(R, "mksd.sh"), img, "256", "100_0101"],
                   check=True, stdout=subprocess.DEVNULL)
    out = subprocess.run(["hdiutil", "attach", "-nobrowse", "-imagekey",
                          "diskimage-class=CRawDiskImage", img],
                         check=True, capture_output=True, text=True).stdout
    dev = out.split()[0]
    try:
        info = subprocess.run(["diskutil", "info", dev + "s1"], check=True,
                              capture_output=True, text=True).stdout
        vol = re.search(r"Mount Point:\s*(.+)", info).group(1).strip()
        with open(os.path.join(vol, CARD_NAME), "wb") as f:
            f.write(fw)
        subprocess.run(["diskutil", "unmount", dev + "s1"], check=True,
                       stdout=subprocess.DEVNULL)
    finally:
        subprocess.run(["hdiutil", "detach", "-quiet", dev])


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("firmware")
    ap.add_argument("--base", default=os.path.join(ROOT, "kp_v131.zip"))
    ap.add_argument("--display", action="store_true")
    ap.add_argument("--manual", action="store_true")
    ap.add_argument("--keep", action="store_true")
    a = ap.parse_args()
    if a.manual:
        a.display = True

    fw = load(a.firmware)
    proj = struct.unpack_from("<I", fw, 0x18)[0]
    if proj != KP_PROJECT:
        sys.exit("%s: project 0x%x; only the KP's (0x245) update runs in the "
                 "emulator" % (a.firmware, proj))
    pre = apply.camera_checks(fw)
    if pre:
        sys.exit("FAIL before the run, the camera would refuse the file:\n  "
                 + "\n  ".join(pre))
    shape = pcomp.vendor_shape(fw[0x200:]) and pcomp.vendor_tokens(fw[0x200:])

    main_cache = os.environ.get("PENTAX_CACHE",
                                os.path.expanduser("~/.cache/pentax-rom"))
    os.makedirs(os.path.join(main_cache, "qemu-build"), exist_ok=True)
    w = tempfile.mkdtemp(prefix="pentax-fwtest-")
    os.symlink(os.path.join(main_cache, "qemu-build"), os.path.join(w, "qemu-build"))
    os.makedirs(os.path.join(w, "kp"))
    print("fwtest: private cache %s; making the card" % w)
    card(os.path.join(w, "kp", "sd.img"), fw)

    if a.manual:
        keys = os.path.join(w, "hold-menu.keys")
        open(keys, "w").write(HOLD_MENU)
    else:
        keys = os.path.join(R, "keys", "kp-fw-update.keys")
    env = dict(os.environ, PENTAX_CACHE=w,
               ICOUNT=os.environ.get("ICOUNT", "shift=3,sleep=off"),
               MACHINE_OPTS="keys=" + keys)
    if not a.display:
        env["DISPLAY_OPT"] = "-display none"
    print("fwtest: running the update (fresh NAND: first-boot setup, then the "
          "update; under a minute)%s" % ("; drive it in the window" if a.manual else ""))
    t0 = time.time()
    run = subprocess.run([os.path.join(ROOT, "launch.sh"), a.base], env=env,
                         stderr=subprocess.PIPE, text=True, errors="replace")
    rc = run.returncode
    sys.stderr.write(run.stderr)
    wall = time.time() - t0

    con = open(os.path.join(w, "kp", "console.txt"), errors="replace").read()
    con = re.sub(r"\x1b\[[0-9;]*m", "", con)
    lines = con.splitlines()
    grab = lambda pat: [ln for ln in lines if re.search(pat, ln)]  # noqa: E731
    done = grab(r"user fw update complete!")
    refused = grab(r"problem with the firmware update file")
    comerr = grab(r"cpu fwup .*com err")
    mcu = re.findall(r"pentax-mcu: .* flash sha256 ([0-9a-f]{64})", run.stderr)
    retry = re.findall(r"pentax-mcu: .* retry \(Mtos2\)", run.stderr)
    u32 = lambda o: struct.unpack_from("<I", fw, o)[0]  # noqa: E731
    cpu = fw[u32(0x3C):u32(0x3C) + u32(0x40)]           # the sub-MCU image
    if struct.unpack_from("<H", fw, 0x1F4)[0]:
        cpu = bytes(apply.pdecomp.decompress(cpu, start=0)[0])
    stream = nand_stream(os.path.join(w, "kp", "nand.img"))
    nand_ok = stream is not None and stream == fw[0x200:FLASHED]
    vt = re.search(r"\]\s+(\d+)\s+\[", done[-1]) if done else None

    fails = []
    if not done:
        fails.append('no "user fw update complete!" (launcher exit %d)' % rc)
    if refused:
        fails.append("refused: " + refused[0].strip())
    if not nand_ok:
        fails.append("NAND: " + ("nothing flashed" if stream is None else
                                 "does not equal file[0x200:0x1000200]"))
    if comerr:
        fails.append("sub-MCU: %d com err lines, first: %s" %
                     (len(comerr), comerr[0].strip()))
    if retry:
        fails.append("sub-MCU: %d block retries (the camera ends in ERROR), "
                     "first: %s" % (len(retry), retry[0]))
    if mcu != [sha(cpu)]:
        fails.append("sub-MCU: flash %s, the file's decoded image %s" %
                     (mcu or "not written", sha(cpu)))
    sub = ("accepted, no com err, no retry; the board's sub-MCU flash equals the "
           "file's decoded sub-MCU image (sha256 %s)" % sha(cpu))

    if fails:
        print("fwtest: FAIL\n  " + "\n  ".join(fails))
        print("fwtest: kept %s (console: kp/console.txt)" % w)
        return 1

    flat = apply.pdecomp.decompress(fw)[0]
    zipsha = sha(open(a.firmware, "rb").read())
    keyl = grab(r"cpu fw is compressed|validity|updating|Update success|"
                r"update complete")
    now = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    rep = a.firmware + ".tested.txt"
    with open(rep, "w") as f:
        f.write(f"""# PENTAX firmware update test (prime-iv/emulator/fwupdate_test.py)
result: PASS
tested_at: {now}
firmware: {os.path.basename(a.firmware)}
firmware_sha256: {zipsha}
update_file: {CARD_NAME}
update_file_size: {len(fw)}
update_file_sha256: {sha(fw)}
decoded_image_size: {len(flat)}
decoded_image_sha256: {sha(bytes(flat))}
header_model: {fw[:0x18].split(b'\\0')[0].decode('ascii', 'replace').strip()}
header_project: 0x{proj:x}
camera_checks: pass (size, type 2, compressed, project marks, whole-file sum, sub-MCU image)
factory_stream_shape: {'pass' if shape else 'FAIL (block sizes / token rules differ from the factory streams)'}
flash: user fw update complete! at {int(vt.group(1)) / 1000 if vt else '?'} s virtual
nand: file[0x200:0x1000200] written byte-exact ({FLASHED - 0x200} bytes)
sub_mcu: {sub}
boot_firmware: {os.path.basename(a.base)} sha256 {sha(open(a.base, 'rb').read())}
repo_commit: {git('rev-parse', 'HEAD')}{' (dirty)' if git('status', '--porcelain', '--untracked-files=no') != '?' else ''}
qemu_commit: {os.environ.get('QEMU_DIR') or git('-C', 'qemu', 'rev-parse', 'HEAD')}
icount: {env['ICOUNT']}
mode: {'manual (keys driven by hand)' if a.manual else 'scripted (keys/kp-fw-update.keys)'}{', display' if a.display else ', headless'}
wall_seconds: {wall:.0f}

## What this proves
The emulated KP 1.31 accepted this file through its own update path and wrote
it to its NAND byte for byte. It does not prove the real body's boot loader
decodes the flashed stream (not in the image, not emulated), nor the real
sub-MCU's boot loader (also not in the image; the board's follows the protocol
the DSP side expects). See prime-iv/patches/README.md,
"Flashing a real body".

## Updater console (key lines)
""")
        f.write("\n".join(ln.strip() for ln in keyl) + "\n")
    print("fwtest: PASS; report %s" % rep)
    if not a.keep:
        shutil.rmtree(w)
    return 0


if __name__ == "__main__":
    sys.exit(main())
