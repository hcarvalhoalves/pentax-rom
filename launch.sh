#!/bin/sh
# One-line launcher, for every emulated body: a PENTAX body with the firmware
# of this update zip installed, with an optional sample DNG from the same body
# as the image sensor (without one, the sensor shows colour bars).
#   ./launch.sh FIRMWARE.zip [SAMPLE.DNG]
# e.g. ./launch.sh k1II_v251.zip IMGP0001.DNG
#
# It finds the update file in the zip (fwdc*.bin), recognises its architecture
# from the header, builds QEMU and the plugin from the qemu/ submodule (the
# PENTAX fork of QEMU 11.0.0; cached, later runs rebuild only what changed),
# then hands over to that architecture's launcher, which prepares the NAND and
# SD images and the DNG, and execs QEMU. The emulated camera boots from its
# NAND only: the launcher first programs the body's NAND with the zip's update
# file, as the camera's own update would, when it holds other firmware
# (settings and card kept; PRIME IV: prime-iv/emulator/nandfw.py write).
# Emulated today: PRIME IV (K-1 Mark II, KP: prime-iv/emulator/launch-prime-iv.sh).
# Cache: $PENTAX_CACHE (default ~/.cache/pentax-rom): qemu-build/, fw-*/ per
# zip, dng-*/ per DNG, and per-body state (k1/, kp/: the NAND with the firmware
# and settings, the SD card).
# Needs python3, unzip, cc, pkg-config + glib, git, ninja, and exiftool and
# dcraw for a DNG; the SD card is made with prime-iv/emulator/mksd.sh.
# env: QEMU_DIR  an already built tree of the fork (or its build dir) to use instead of building
#      DISPLAY_OPT  display (default: -display cocoa on macOS, -vnc :0 elsewhere)
#      PENTAX_CACHE  cache directory
#      MACHINE_OPTS  extra machine options, e.g. scene-ev=2,scene-focus=600
#      QMP  a QMP socket path to open (short: macOS caps it at 104 bytes), for prime-iv/emulator/qmp.py
#      NAND_KEEP  1 = boot the body's NAND as it is, without programming it
#              (after a firmware update on the emulated camera, e.g. by fwtest.py);
#              FIRMWARE.zip then only picks the body
#      FIRST_BOOT  skip = no first-boot setup on a new NAND (for tests): the plugin
#              sets the first-boot flags and skips auto power off at every start
#              instead; nothing of it is saved to the NAND
#      SD2  a second card image (mksd.sh) for the K-1 II's slot 2
#      SERIAL  the console UART as a QEMU chardev, to type into it (still logged to
#              console.txt), e.g. stdio, pty, or socket,path=/tmp/k1.sock,server=on,wait=off
#              (then: nc -U /tmp/k1.sock); default: console.txt only
#      ICOUNT  the clock: on (default) = -icount shift=3,align=on: 8 ns of virtual time per
#              guest instruction, held to the host clock's pace (about 0.85-0.9
#              of it here); any other value goes to -icount as is, e.g.
#              shift=3,sleep=off for runs that repeat exactly; off = host time,
#              both cores in parallel threads
# Exit status: QEMU's (launch.sh execs it). A run ends itself with a keys= script's
# "MS quit [STATUS]" (default 0), a wait that times out (3) or stop-on=TEXT (0); see
# prime-iv/emulator/EMULATION.md, "Scripted runs".
set -e
[ $# -eq 1 ] || [ $# -eq 2 ] || { sed -n '2,6p' "$0"; exit 2; }
for f in "$@"; do [ -f "$f" ] || { echo "launch: $f: no such file"; exit 1; }; done
ZIP=$(cd "$(dirname "$1")" && pwd)/$(basename "$1")
DNG=; [ -n "$2" ] && DNG=$(cd "$(dirname "$2")" && pwd)/$(basename "$2")
R=$(cd "$(dirname "$0")" && pwd)
C=${PENTAX_CACHE:-$HOME/.cache/pentax-rom}
mkdir -p "$C"

# ---- firmware: the update file and its architecture ----------------------
set -- $(python3 -I "$R/detect.py" "$ZIP")   # UPDATE ARCH BODY GENERATION (detect.py)
[ -n "$1" ] || exit 1
BIN=$1; shift
ARCH=$1; BODY=$(echo "$2" | tr _ ' '); shift 2; ANAME=$*
if [ "$ARCH" != prime-iv ]; then
    echo "launch: $(basename "$BIN") is a PENTAX $BODY firmware ($ANAME); $ANAME is not emulated yet, see $R/$ARCH/README.md"
    exit 1
fi

# ---- QEMU with the board, and the plugin --------------------------------
case $(uname) in Darwin) SO=dylib ;; *) SO=so ;; esac
if [ -n "$QEMU_DIR" ]; then
    Q=$QEMU_DIR; [ -x "$Q/build/qemu-system-arm" ] && Q=$Q/build
else
    S=$R/qemu
    [ -f "$S/configure" ] || git -C "$R" submodule update --init --depth 1 qemu
    Q=$C/qemu-build      # out of tree, so the submodule stays clean
    [ -f "$Q/build.ninja" ] || echo "launch: configuring and building QEMU from qemu/ (first run: a few minutes)"
    # incremental: rebuilds only what changed in qemu/ since the last run
    "$R/prime-iv/emulator/qemu-build.sh" "$S" "$Q" >/dev/null || exit 1
fi
case $(uname) in Darwin) DEF="-display cocoa" ;; *) DEF="-vnc :0" ;; esac

# ---- hand over: the update file in its per-zip cache directory -----------
F=$C/fw-$(shasum "$ZIP" | cut -c1-12)
[ -f "$F/update.bin" ] || { mkdir -p "$F"; unzip -p "$ZIP" "$BIN" > "$F/update.bin"; }
echo "launch: $ANAME, $(basename "$BIN")"
# the interface of launch-<arch>.sh: UPDATE.BIN [SAMPLE.DNG], plus this env
export PENTAX_CACHE=$C QEMU=$Q/qemu-system-arm PLUGIN=$Q/contrib/plugins/libk1hle.$SO
export DISPLAY_OPT=${DISPLAY_OPT:-$DEF}
exec sh "$R/$ARCH/emulator/launch-$ARCH.sh" "$F/update.bin" ${DNG:+"$DNG"}
