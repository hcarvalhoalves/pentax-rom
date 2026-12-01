#!/bin/sh
# One-line launcher, for every emulated body: boot a PENTAX body from its
# firmware update zip, with an optional sample DNG from the same body as the
# image sensor (without one, the sensor shows colour bars).
#   ./launch.sh FIRMWARE.zip [SAMPLE.DNG]
# e.g. ./launch.sh k1II_v251.zip IMGP0001.DNG
#
# It finds the update file in the zip (fwdc*.bin), recognises its architecture
# from the header, builds QEMU and the plugin from the qemu/ submodule (the
# PENTAX fork of QEMU 11.0.0; cached, later runs rebuild only what changed),
# then hands over to that architecture's launcher, which prepares the firmware,
# the NAND and SD images and the DNG, and execs QEMU. Emulated today: PRIME IV
# (K-1 Mark II, KP: prime-iv/emulator/launch-prime-iv.sh).
# Cache: $PENTAX_CACHE (default ~/.cache/pentax-rom): qemu-build/, fw-*/ per
# zip, dng-*/ per DNG, and per-body state (k1/, kp/: NAND settings, SD card).
# Needs python3, unzip, cc, pkg-config + glib, git, ninja, and exiftool and
# dcraw for a DNG; the SD card is made with prime-iv/emulator/mksd.sh.
# env: QEMU_DIR  an already built tree of the fork (or its build dir) to use instead of building
#      DISPLAY_OPT  display (default: -display cocoa on macOS, -vnc :0 elsewhere)
#      PENTAX_CACHE  cache directory
#      MACHINE_OPTS  extra machine options, e.g. af=0,scene-ev=2
#      QMP  a QMP socket path to open (short: macOS caps it at 104 bytes), for prime-iv/emulator/qmp.py
#      SD2  a second card image (mksd.sh) for the K-1 II's slot 2
#      SERIAL  the console UART as a QEMU chardev, to type into it (still logged to
#              console.txt), e.g. stdio, pty, or socket,path=/tmp/k1.sock,server=on,wait=off
#              (then: nc -U /tmp/k1.sock); default: console.txt only
#      ICOUNT  the clock: on (default) = -icount shift=3,align=on: 8 ns of virtual time per
#              guest instruction, held to the host clock's pace (about 0.85-0.9
#              of it here); any other value goes to -icount as is, e.g.
#              shift=3,sleep=off for runs that repeat exactly; off = host time,
#              both cores in parallel threads
set -e
[ $# -eq 1 ] || [ $# -eq 2 ] || { sed -n '2,6p' "$0"; exit 2; }
for f in "$@"; do [ -f "$f" ] || { echo "launch: $f: no such file"; exit 1; }; done
ZIP=$(cd "$(dirname "$1")" && pwd)/$(basename "$1")
DNG=; [ -n "$2" ] && DNG=$(cd "$(dirname "$2")" && pwd)/$(basename "$2")
R=$(cd "$(dirname "$0")" && pwd)
C=${PENTAX_CACHE:-$HOME/.cache/pentax-rom}
mkdir -p "$C"

# ---- firmware: the update file and its architecture ----------------------
BIN=$(unzip -Z1 "$ZIP" | grep -i '^\(.*/\)\{0,1\}fwdc[0-9a-z]*\.bin$' | head -1)
[ -n "$BIN" ] || { echo "launch: no fwdc*.bin in $ZIP"; exit 1; }
# Header checks on the first 0x200 bytes (all four end in the A55A5AA5 marker
# at 0x1FC; details in each tree's firmware/ARCHITECTURE.md):
#   PRIME IV   "PENTAX " at 0, plain little-endian header, compressed body;
#              the body (K-1 Mark II / KP) is found after decompression
#   PRIME III  "Copyright" at 0x124 (XOR-obfuscated LE header around it), model u16 LE at 0x110
#   PRIME II   "Copyright" at 0x24, big-endian, model u16 BE at 0x12 = 0x218 (obfuscated body)
#   PRIME      "Copyright" at 0x24, big-endian, model u16 BE at 0x12 = 0x1A5 (plain)
set -- $(unzip -p "$ZIP" "$BIN" | head -c 512 | python3 -I -c '
import sys
h = sys.stdin.buffer.read()
le = int.from_bytes(h[0x110:0x112], "little")
be = int.from_bytes(h[0x12:0x14], "big")
if h[:7] == b"PENTAX ":                                print("prime-iv - PRIME IV")
elif h[0x124:0x12D] == b"Copyright" and le == 0x23A:   print("prime-iii K-3_II PRIME III")
elif h[0x24:0x2D] == b"Copyright" and be == 0x218:     print("prime-ii K-5_II PRIME II")
elif h[0x24:0x2D] == b"Copyright" and be == 0x1A5:     print("prime K10D PRIME")')
[ -n "$1" ] || { echo "launch: $(basename "$BIN") in $ZIP is not a firmware this project recognises (K-1 Mark II, KP, K-3 II, K-5 II, K10D)"; exit 1; }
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
    if [ ! -f "$Q/build.ninja" ]; then
        echo "launch: configuring QEMU from qemu/ (first run: a minute or two)"
        mkdir -p "$Q" && (cd "$Q" && "$S/configure" \
            --target-list=arm-softmmu --disable-werror --disable-docs \
            --disable-gtk --disable-sdl --disable-tools --disable-guest-agent \
            --disable-spice --disable-opengl --disable-curl --disable-libusb \
            --disable-slirp >configure.log 2>&1) \
            || { tail -20 "$Q/configure.log"; rm -f "$Q/build.ninja"; exit 1; }
    fi
    # incremental: rebuilds only what changed in qemu/ since the last run
    ninja -C "$Q" qemu-system-arm contrib/plugins/libk1hle.$SO >/dev/null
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
