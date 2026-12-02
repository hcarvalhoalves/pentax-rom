#!/usr/bin/env python3
"""PRIME IV backend of fwtest.py: vet an update file by letting the emulated
camera (K-1 Mark II or KP) flash it. Run it through the frontend:

    ./fwtest.py --update-fw FIRMWARE [--boot-fw ZIP] [--display] [--manual] [--keep]

(this file run directly does the same). The camera boots the firmware in
the --boot-fw zip (stock or patched), finds the file at the root of a fresh card (KP
FWDC232B.BIN, K-1 II FWDC240B.BIN), runs its own user update (MENU held at
power-on, Start, OK; keys/<body>-fw-update.keys) and flashes the NAND.
Before that the NAND is pre-flashed with the booted firmware: the camera
first runs its own update with the --boot-fw zip's update file (scripted,
headless), so the NAND holds that image as on a body, and the test's update
overwrites it. Everything runs in a private cache (a fresh NAND and card);
only the QEMU build is shared. env: ICOUNT (default shift=3,sleep=off), QEMU_DIR,
PENTAX_CACHE (for the build). macOS only (hdiutil).

PASS = the file passes the camera's checks (apply.camera_checks), the updater
logs "user fw update complete!" with no refusal, the NAND holds exactly
file[0x200:0x1000200] (the map in block 0, as nandfw.py walks it), and the
sub-MCU step is accepted: the run must log the board's `pentax-mcu: ...
firmware update request` and its done line, with a flash equal to the file's
decoded sub-MCU image, no "cpu fwup ... com err" and no block retry (B prints
"complete!" even when a retry made its result ERROR, and logs no retry
itself; the board does). A run with no request line fails: the step was
skipped.
"""
import hashlib
import os
import re
import struct
import subprocess
import sys
import tempfile
import zipfile

R = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [R, os.path.join(R, "..", "firmware"), os.path.join(R, "..", "patches")]
import apply  # noqa: E402
import nandfw  # noqa: E402
import pcomp  # noqa: E402

# body: (cache and keys name, card file name, update screen mode id); FACT,
# ARCHITECTURE.md "The user update" (the C:\ names) and the runs' New Mode Id
BODIES = {"KP": ("kp", "FWDC232B.BIN", 168),
          "K-1 Mark II": ("k1", "FWDC240B.BIN", 182)}
FLASHED = apply.FLASHED
# The factory update files (sha256 of fwdc*.bin) a default --boot-fw may boot.
FACTORY = {
    "6c3cb0301b4d06b315f39c934d7b0b1dd963e1960861bb3a628008fb69734bb3": "KP 1.31",
    "f76874f40f236049c0d53c9bd448846ea325313c43f0f75507d7d62fdbcf0809": "K-1 Mark II 2.51",
}


def sha(b):
    return hashlib.sha256(b).hexdigest()


def nand_stream(img):
    """The bytes the updater wrote, in logical order (nandfw.py's map walk)."""
    with open(img, "rb") as f:
        m128 = struct.unpack_from("<128H", nandfw.block(f, 0), 0x1000)
        if 0xFFFF in m128:
            return None
        return b"".join(nandfw.block(f, b) for b in m128)


def card(img, fw, name):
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
        with open(os.path.join(vol, name), "wb") as f:
            f.write(fw)
        subprocess.run(["diskutil", "unmount", dev + "s1"], check=True,
                       stdout=subprocess.DEVNULL)
    finally:
        subprocess.run(["hdiutil", "detach", "-quiet", dev])


def vet(fw, body, boot, launch, display=False, manual=False):
    """Backend interface: flash FW (update file bytes) on the emulated BODY
    booted from the BOOT zip (--boot-fw), through LAUNCH (the root launch.sh). Returns a
    dict: fails (list, empty = PASS), facts [(key, value)] for the report,
    proves (text), log (console lines), workdir (the private cache)."""
    if body not in BODIES:
        sys.exit("PRIME IV %s: no update test for this body yet (KP, K-1 Mark II)" % body)
    sub, name, mode = BODIES[body]
    fails = ["camera_checks: " + b for b in apply.camera_checks(fw)]
    shape = pcomp.vendor_shape(fw[0x200:]) and pcomp.vendor_tokens(fw[0x200:])

    main_cache = os.environ.get("PENTAX_CACHE",
                                os.path.expanduser("~/.cache/pentax-rom"))
    os.makedirs(os.path.join(main_cache, "qemu-build"), exist_ok=True)
    w = tempfile.mkdtemp(prefix="pentax-fwtest-")
    os.symlink(os.path.join(main_cache, "qemu-build"), os.path.join(w, "qemu-build"))
    os.makedirs(os.path.join(w, sub))
    icount = os.environ.get("ICOUNT", "shift=3,sleep=off")
    scripted = os.path.join(R, "keys", "%s-fw-update.keys" % sub)

    def update(f, keys, show):
        """Card with update file F, boot BOOT, run KEYS: (console lines, stderr, rc)."""
        card(os.path.join(w, sub, "sd.img"), f, name)
        con = os.path.join(w, sub, "console.txt")
        if os.path.exists(con):
            os.remove(con)
        env = dict(os.environ, PENTAX_CACHE=w, ICOUNT=icount, MACHINE_OPTS="keys=" + keys)
        if not show:
            env["DISPLAY_OPT"] = "-display none"
        r = subprocess.run([launch, boot], env=env, stderr=subprocess.PIPE,
                           text=True, errors="replace")
        sys.stderr.write(r.stderr)
        text = open(con, errors="replace").read() if os.path.exists(con) else ""
        return re.sub(r"\x1b\[[0-9;]*m", "", text).splitlines(), r.stderr, r.returncode

    # Pre-flash: the camera's NAND holds the boot firmware, as after an update
    # to it: the booted firmware flashes its own update file first (scripted,
    # headless), so the test's update overwrites a real image.
    with zipfile.ZipFile(boot) as z:
        bootfw = z.read(apply.find_update(z))
    print("fwtest: private cache %s; pre-flashing the NAND with %s (the booted "
          "firmware's own update)" % (w, os.path.basename(boot)))
    plines, perr, prc = update(bootfw, scripted, False)
    pre = nand_stream(os.path.join(w, sub, "nand.img"))
    if pre != bootfw[0x200:FLASHED] or not any(
            "user fw update complete!" in ln for ln in plines):
        fails.append("pre-flash: the booted firmware did not flash its own update "
                     "file (launcher exit %d)" % prc)
        return dict(fails=fails, facts=[("body", "PENTAX " + body)],
                    proves="", log=[ln.strip() for ln in plines[-20:]], workdir=w)

    if manual:
        keys = os.path.join(w, "hold-menu.keys")
        open(keys, "w").write("0 m down\nwait 30000 New Mode Id %d\n+1000 m up\n" % mode)
    else:
        keys = scripted
    print("fwtest: card with %s; running the update%s"
          % (name, "; drive it in the window" if manual else ""))
    lines, stderr, rc = update(fw, keys, display)
    grab = lambda pat: [ln for ln in lines if re.search(pat, ln)]  # noqa: E731
    done = grab(r"user fw update complete!")
    refused = grab(r"problem with the firmware update file|FirmwareData Invalid")
    comerr = grab(r"cpu fwup .*com err")
    mcu_req = re.findall(r"pentax-mcu: .* firmware update request", stderr)
    mcu = re.findall(r"pentax-mcu: .* flash sha256 ([0-9a-f]{64})", stderr)
    retry = re.findall(r"pentax-mcu: .* retry \(Mtos2\)", stderr)
    u32 = lambda o: struct.unpack_from("<I", fw, o)[0]  # noqa: E731
    cpu = fw[u32(0x3C):u32(0x3C) + u32(0x40)]           # the sub-MCU image
    if struct.unpack_from("<H", fw, 0x1F4)[0]:
        cpu = bytes(apply.pdecomp.decompress(cpu, start=0)[0])
    stream = nand_stream(os.path.join(w, sub, "nand.img"))
    nand_ok = stream is not None and stream == fw[0x200:FLASHED]
    vt = re.search(r"\]\s+(\d+)\s+\[", done[-1]) if done else None

    if not done:
        fails.append('no "user fw update complete!" (launcher exit %d)' % rc)
    if refused:
        fails.append("refused by the camera: " + refused[0].strip())
    if not nand_ok:
        fails.append("NAND: " + ("nothing flashed" if stream is None else
                                 "does not equal file[0x200:0x1000200]"))
    if not mcu_req:
        fails.append("sub-MCU: no update request in the run (step skipped; "
                     "%d com err lines)" % len(comerr))
    if comerr:
        fails.append("sub-MCU: %d com err lines, first: %s" %
                     (len(comerr), comerr[0].strip()))
    if retry:
        fails.append("sub-MCU: %d block retries (the camera ends in ERROR), "
                     "first: %s" % (len(retry), retry[0]))
    if mcu_req and mcu != [sha(cpu)]:
        fails.append("sub-MCU: flash %s, the file's decoded image %s" %
                     (mcu or "not written", sha(cpu)))
    submcu = ("FAIL (see the fail: lines)" if any(f.startswith("sub-MCU")
                                                for f in fails) else
              "accepted, no com err, no retry; the board's sub-MCU flash equals "
              "the file's decoded sub-MCU image (sha256 %s)" % sha(cpu))

    flat = apply.pdecomp.decompress(fw)[0]
    facts = [
        ("body", "PENTAX " + body),
        ("update_file", name),
        ("decoded_image_size", len(flat)),
        ("decoded_image_sha256", sha(bytes(flat))),
        ("header_project", "0x%x" % u32(0x18)),
        ("camera_checks", "FAIL" if apply.camera_checks(fw) else
         "pass (size, type 2, compressed, project marks, whole-file sum, sub-MCU image)"),
        ("factory_stream_shape", "pass" if shape else
         "FAIL (block sizes / token rules differ from the factory streams)"),
        ("flash", "user fw update complete! at %s s virtual" %
         (int(vt.group(1)) / 1000 if vt else "?") if done else "not completed"),
        ("nand_before", "the booted firmware's own update file[0x200:0x1000200], "
         "flashed by its updater (sha256 %s)" % sha(bootfw[0x200:FLASHED])),
        ("nand", ("file[0x200:0x1000200] written byte-exact over it (%d bytes%s)"
                  % (FLASHED - 0x200, "; the same bytes as before" if
                     bootfw[0x200:FLASHED] == fw[0x200:FLASHED] else ""))
         if nand_ok else "FAIL"),
        ("sub_mcu", submcu),
        ("icount", icount),
        ("keys", os.path.relpath(keys, os.path.join(R, "..", "..")) if not manual
         else "hold MENU only, driven by hand"),
    ]
    proves = """The emulated PENTAX %s accepted this file through its own update path and
wrote it to its NAND byte for byte. It does not prove the real body's boot
loader decodes the flashed stream (not in the image, not emulated), nor the
real sub-MCU's boot loader (also not in the image; the board's follows the
protocol the DSP side expects). See prime-iv/patches/README.md, "Flashing a
real body".""" % body
    keyl = grab(r"cpu fw is compressed|validity|updating|udpating|Update success|"
                r"update complete|Invalid|problem with")
    return dict(fails=fails, facts=facts, proves=proves,
                log=[ln.strip() for ln in keyl], workdir=w)


if __name__ == "__main__":
    sys.path.insert(0, os.path.join(R, "..", ".."))
    import fwtest
    sys.exit(fwtest.main())
