#!/usr/bin/env python3
"""PRIME IV backend of fwtest.py: the whole update cycle of a file on the
emulated camera (K-1 Mark II or KP). Run it through the frontend:

    ./fwtest.py --update-fw FIRMWARE [--boot-fw ZIP] [--display] [--manual] [--keep]

(this file run directly does the same). The board boots from its NAND only
(EMULATION.md, "Boot from the NAND"), so the cycle is a body's:
 a. boot_before: a fresh NAND is programmed with the --boot-fw zip's update
    file (nandfw.py write, as the camera's own updater lays it down) and the
    camera boots it: the board's decoded image must be --boot-fw's and the
    first-boot setup (launch.sh) must reach the status screen (mode 1);
 b. update: the file on the root of a fresh card (KP FWDC232B.BIN, K-1 II
    FWDC240B.BIN), MENU held at power-on, Start, OK
    (keys/<body>-fw-update.keys): the camera's own user update flashes it;
 c. boot_after: the camera restarts from the NAND as the update left it
    (launch.sh with NAND_KEEP=1, no programming): the board's decoded image
    must be the file's, the camera reaches mode 1 and takes a viewfinder
    still (keys/<body>-vf-still.keys) with no assertion, ERROR line or
    E000 warning.
Everything runs in a private cache (a fresh NAND and card); only the QEMU
build is shared. env: ICOUNT (default shift=3,sleep=off), QEMU_DIR,
PENTAX_CACHE (for the build). macOS only (hdiutil).

First the file's stream must be inside the factory envelope
(prime-iv/firmware/envelope.py, the rules the board's NAND boot holds it to):
a file outside fails at once, naming the rule, before any emulator stage.
PASS = all three stages: the file passes the camera's checks
(apply.camera_checks), the updater logs "user fw update complete!" with no
refusal, the NAND holds exactly file[0x200:0x1000200] (the map in block 0,
as nandfw.py walks it), the sub-MCU step is accepted (the board's
`pentax-mcu: ... firmware update request` and done lines, a flash equal to
the file's decoded sub-MCU image, no "cpu fwup ... com err", no block
retry: B prints "complete!" even when a retry made its result ERROR), and
the updated NAND boots the file's image, without E000, and takes a still,
with the sub-MCU flash the update wrote (mcu-flash.bin, kept next to the NAND).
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
import envelope  # noqa: E402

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


def vtime(lines, pat):
    """Virtual seconds of the first console line matching PAT, or None."""
    for ln in lines:
        if re.search(pat, ln):
            m = re.search(r"\]\s+(\d+)\s+\[", ln)
            return int(m.group(1)) / 1000 if m else None
    return None


def booted(stderr):
    """The image sha256 the board's NAND boot logged, or None."""
    m = re.search(r"NAND boot: .* sha256 ([0-9a-f]{64})", stderr)
    return m and m.group(1)


def image_sha(fw):
    try:
        return sha(bytes(apply.pdecomp.decompress(fw)[0]))
    except (ValueError, IndexError):
        return None


BAD = r"(?i:assert)|\bERROR\b"


def vet(fw, body, boot, launch, display=False, manual=False):
    """Backend interface: run the update cycle of FW (update file bytes) on
    the emulated BODY, whose NAND first holds the BOOT zip (--boot-fw),
    through LAUNCH (the root launch.sh). Returns a dict: fails (list, empty =
    PASS), facts [(key, value)] for the report, proves (text), log (console
    lines), workdir (the private cache)."""
    if body not in BODIES:
        sys.exit("PRIME IV %s: no update test for this body yet (KP, K-1 Mark II)" % body)
    sub, name, mode = BODIES[body]
    rule = envelope.check(fw[0x200:], body)
    print("fwtest: factory envelope (envelope.py): %s" % (rule or "pass"))
    if rule:        # the board's NAND boot refuses it too: no emulator stages
        return dict(fails=["envelope: " + rule], facts=[("factory_envelope", rule)],
                    proves="", log=[], workdir=None)
    fails = ["camera_checks: " + b for b in apply.camera_checks(fw)]

    main_cache = os.environ.get("PENTAX_CACHE",
                                os.path.expanduser("~/.cache/pentax-rom"))
    os.makedirs(os.path.join(main_cache, "qemu-build"), exist_ok=True)
    w = tempfile.mkdtemp(prefix="pentax-fwtest-")
    os.symlink(os.path.join(main_cache, "qemu-build"), os.path.join(w, "qemu-build"))
    os.makedirs(os.path.join(w, sub))
    nand = os.path.join(w, sub, "nand.img")
    icount = os.environ.get("ICOUNT", "shift=3,sleep=off")
    scripted = os.path.join(R, "keys", "%s-fw-update.keys" % sub)

    def run(keys, show, keep):
        """Boot BOOT's body through the launcher with KEYS: (console lines,
        stderr, rc). keep: boot the NAND as it is (NAND_KEEP=1)."""
        con = os.path.join(w, sub, "console.txt")
        if os.path.exists(con):
            os.remove(con)
        env = dict(os.environ, PENTAX_CACHE=w, ICOUNT=icount, MACHINE_OPTS="keys=" + keys)
        env.pop("NAND_KEEP", None)
        if keep:
            env["NAND_KEEP"] = "1"
        if not show:
            env["DISPLAY_OPT"] = "-display none"
        r = subprocess.run([launch, boot], env=env, stderr=subprocess.PIPE,
                           text=True, errors="replace")
        sys.stderr.write(r.stderr)
        text = open(con, errors="replace").read() if os.path.exists(con) else ""
        return re.sub(r"\x1b\[[0-9;]*m", "", text).splitlines(), r.stderr, r.returncode

    # a. boot_before: the NAND programmed with --boot-fw, the camera boots it
    with zipfile.ZipFile(boot) as z:
        bootfw = z.read(apply.find_update(z))
    boot_img = image_sha(bootfw)
    print("fwtest: private cache %s; programming the NAND with %s (nandfw.py write)"
          % (w, os.path.basename(boot)))
    nandfw.write(nand, bootfw)
    card(os.path.join(w, sub, "sd.img"), fw, name)

    # b. update: the launcher's first-boot setup boots the NAND to mode 1
    # first (setup.txt / setup.log), then the update run
    if manual:
        keys = os.path.join(w, "hold-menu.keys")
        open(keys, "w").write("0 m down\nwait 30000 New Mode Id %d\n+1000 m up\n" % mode)
    else:
        keys = scripted
    print("fwtest: card with %s; booting the NAND and running the update%s"
          % (name, "; drive it in the window" if manual else ""))
    lines, stderr, rc = run(keys, display, False)
    setup = os.path.join(w, sub, "setup.txt")
    slines = open(setup, errors="replace").read().splitlines() if os.path.exists(setup) else []
    slog = os.path.join(w, sub, "setup.log")
    serr = open(slog, errors="replace").read() if os.path.exists(slog) else ""
    if os.environ.get("FIRST_BOOT") == "skip":
        # no setup ran: the update run's own boot is the evidence, up to the
        # update screen (MENU is held from power-on, so no mode 1 first)
        before_sha, before_t = booted(stderr), vtime(lines, r"New Mode Id %d$" % mode)
        before_what = "update screen, FIRST_BOOT=skip"
    else:
        before_sha, before_t = booted(serr), vtime(slines, r"New Mode Id 1$")
        before_what = "status screen, first-boot setup"
    if before_sha != boot_img or booted(stderr) != boot_img:
        fails.append("boot_before: the board booted %s, --boot-fw's image is %s"
                     % (before_sha or booted(stderr) or "nothing", boot_img))
    if before_t is None:
        fails.append("boot_before: the booted firmware did not reach its %s (%s)"
                     % (before_what, setup))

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
    stream = nandfw.stream(nand)
    nand_ok = stream is not None and stream == fw[0x200:FLASHED]
    updated = bool(done) and not refused and nand_ok
    vt = vtime(done, ".")

    if not done:
        fails.append('update: no "user fw update complete!" (launcher exit %d)' % rc)
    if refused:
        fails.append("update: refused by the camera: " + refused[0].strip())
    if not nand_ok:
        fails.append("update: NAND " + ("nothing flashed" if stream is None else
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

    # c. boot_after: restart from the NAND as the update left it, take a still
    want = image_sha(fw) if updated else boot_img
    print("fwtest: restarting from the NAND as it is; expecting %s's image"
          % ("the updated file" if updated else "--boot-fw (no update)"))
    alines, aerr, arc = run(os.path.join(R, "keys", "%s-vf-still.keys" % sub), False, True)
    after_sha, after_t = booted(aerr), vtime(alines, r"New Mode Id 1$")
    bad = [ln.strip() for ln in alines if re.search(BAD, ln)]
    e000 = any("Warning code : E000" in ln for ln in alines)
    if after_sha != want:
        fails.append("boot_after: the board booted %s, expected %s"
                     % (after_sha or "nothing (%s)" % aerr.strip().splitlines()[-1:],
                        want))
    if after_t is None:
        fails.append("boot_after: no mode 1 (status screen)")
    if arc or not any("New Mode Id 4" in ln for ln in alines):
        fails.append("boot_after: no viewfinder still (launcher exit %d)" % arc)
    if bad:
        fails.append("boot_after: %d assert/ERROR lines, first: %s" % (len(bad), bad[0]))
    if e000:
        fails.append("boot_after: E000 (ADJUST_GENERAL not adjusted after the update)")
    # the board keeps the sub-MCU flash next to the NAND (mcu-flash.bin)
    kept = re.findall(r"pentax-mcu: flash from .* sha256 ([0-9a-f]{64})", aerr)
    if mcu_req and kept != [sha(cpu)]:
        fails.append("boot_after: sub-MCU flash %s at power-on, the file's decoded "
                     "image %s" % (kept or "not kept", sha(cpu)))

    flat = apply.pdecomp.decompress(fw)[0] if image_sha(fw) else b""
    facts = [
        ("body", "PENTAX " + body),
        ("update_file", name),
        ("decoded_image_size", len(flat)),
        ("decoded_image_sha256", image_sha(fw)),
        ("header_project", "0x%x" % u32(0x18)),
        ("camera_checks", "FAIL" if apply.camera_checks(fw) else
         "pass (size, type 2, compressed, project marks, whole-file sum, sub-MCU image)"),
        ("factory_envelope", "pass (E1-E8, prime-iv/firmware/envelope.py)"),
        ("boot_before", "NAND programmed with %s (nandfw.py write); booted image sha256 %s "
         "(--boot-fw's: %s); %s at %s s virtual"
         % (os.path.basename(boot), before_sha, "yes" if before_sha == boot_img else "NO",
            before_what.split(",")[0] + " (" + before_what.split(", ")[1] + ")", before_t)),
        ("update", ("user fw update complete! at %s s virtual; " % vt if done
                    else "not completed; ") + ("accepted" if updated else "FAIL")),
        ("nand", ("file[0x200:0x1000200] written byte-exact (%d bytes%s)"
                  % (FLASHED - 0x200, "; the same bytes as before" if
                     bootfw[0x200:FLASHED] == fw[0x200:FLASHED] else ""))
         if nand_ok else "FAIL" + (" (unchanged: still --boot-fw's bytes)"
                                   if stream == bootfw[0x200:FLASHED] else "")),
        ("sub_mcu", submcu),
        ("sub_mcu_kept", "the restart's sub-MCU flash (mcu-flash.bin) sha256 %s (%s)"
         % (kept[0] if kept else "none", "the file's" if kept == [sha(cpu)] else "NOT the file's")),
        ("boot_after", "NAND as the update left it; booted image sha256 %s (%s); status "
         "screen at %s s virtual; still: %s; %d assert/ERROR lines; %s"
         % (after_sha, "the file's" if after_sha == image_sha(fw) else
            "--boot-fw's" if after_sha == boot_img else "NOT the expected image",
            after_t, "taken (mode 4)" if not arc and any(
                "New Mode Id 4" in ln for ln in alines) else "FAIL", len(bad),
            "E000" if e000 else "no E000")),
        ("icount", icount),
        ("keys", os.path.relpath(keys, os.path.join(R, "..", "..")) if not manual
         else "hold MENU only, driven by hand"),
    ]
    proves = """The emulated PENTAX %s, booted from its NAND with the --boot-fw firmware,
accepted this file through its own update path, wrote it to its NAND byte for
byte, and then booted the flashed image from the NAND and took a still. The
boot from the NAND is a model of the camera's pre-loader (boot ROM / IPL,
not in any image): it follows the map the updater writes and decodes the
stream as pdecomp.py does, and only inside the factory envelope
(envelope.py). It does not prove the real pre-loader decodes the
flashed stream, nor the real sub-MCU's boot loader (also not in the image;
the board's follows the protocol the DSP side expects). See
prime-iv/patches/README.md, "Flashing a real body".""" % body
    keyl = grab(r"cpu fw is compressed|validity|updating|udpating|Update success|"
                r"update complete|Invalid|problem with")
    return dict(fails=fails, facts=facts, proves=proves,
                log=[ln.strip() for ln in keyl], workdir=w)


if __name__ == "__main__":
    sys.path.insert(0, os.path.join(R, "..", ".."))
    import fwtest
    sys.exit(fwtest.main())
