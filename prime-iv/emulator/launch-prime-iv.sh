#!/bin/sh
# PRIME IV part of the repository's launch.sh (K-1 Mark II, KP); run by it,
# not by hand (use ../../launch.sh FIRMWARE.zip [SAMPLE.DNG]).
#   launch-prime-iv.sh UPDATE.BIN [SAMPLE.DNG]
# UPDATE.BIN: the zip's update file, in its own cache directory (fw-*/), where
# the flat image (plain.bin) and the A: drive (drives/) are cached next to it.
# SAMPLE.DNG: absolute path, optional. env (set by launch.sh):
#   PENTAX_CACHE  cache directory (per-body k1/ kp/, per-DNG dng-*/)
#   QEMU          qemu-system-arm with the pentax-k1ii / pentax-kp machines
#   PLUGIN        the k1hle plugin
#   DISPLAY_OPT   QEMU display options
#   ICOUNT        the clock: off, on or -icount options (see launch.sh)
#   SD2           a second card image for slot 2 (K-1 II only; mksd.sh)
#   SERIAL        a QEMU chardev for the console UART (see launch.sh)
# Decompresses the firmware, picks the body, prepares the DNG as the sensor,
# makes the NAND and SD images, and execs QEMU.
set -e
[ $# -eq 1 ] || [ $# -eq 2 ] || { sed -n '2,14p' "$0"; exit 2; }
F=$(dirname "$1"); DNG=$2
R=$(cd "$(dirname "$0")/.." && pwd)
C=$PENTAX_CACHE

# ---- firmware: flat image, A: drive, which body ---------------------------
if [ ! -f "$F/plain.bin" ]; then
    python3 -I "$R/firmware/pdecomp.py" "$1" "$F/plain.bin" >/dev/null
    python3 -I "$R/firmware/respkg.py" "$1" "$F/drives" >/dev/null
fi
if grep -aq 'PENTAX KP' "$F/plain.bin"; then
    BODY=kp; MACH=pentax-kp; NAME="PENTAX KP"
elif grep -aq 'PENTAX K-1 Mark II' "$F/plain.bin"; then
    BODY=k1; MACH=pentax-k1ii; NAME="PENTAX K-1 Mark II"
    ALSO="PENTAX K-1"   # the original K-1: same 36 MP sensor and raw frame
else
    echo "launch: not a K-1 Mark II or KP firmware (PRIME IV, other body?)"; exit 1
fi

# ---- the DNG (optional): same body, raw frame, exposure ------------------
SENS=; DESC="colour bars"
if [ -n "$DNG" ]; then
MODEL=$(exiftool -s3 -Model "$DNG")
case $MODEL in
"$NAME"|"${ALSO:-$NAME}") ;;
*) echo "launch: $DNG is from a $MODEL, the firmware is a $NAME"; exit 1 ;;
esac
D=$C/dng-$(shasum "$DNG" | cut -c1-12)
if [ ! -f "$D/sensor.raw" ]; then
    mkdir -p "$D"
    # dcraw -E: the stored frame untouched (masked pixels kept, no black
    # subtraction or scaling), as a big-endian PGM; the board wants u16 LE.
    dcraw -E -4 -t 0 -c "$DNG" | python3 -I -c '
import sys, array
d = sys.stdin.buffer.read()
f = d.split(None, 4)                 # P5, width, height, maxval, pixels
w, h = int(f[1]), int(f[2])
a = array.array("H", d[-w * h * 2:]); a.byteswap()
open(sys.argv[1], "wb").write(a.tobytes())' "$D/sensor.raw"
    set -- $(exiftool -n -s3 -ExifIFD:ExposureTime -ExifIFD:ISO -ExifIFD:FNumber "$DNG")
    echo "$1:$2:${3:-8}" > "$D/exposure"
fi
# the file's black (128..1024 above ISO 800): the board rebases it to 64
# Read it from the raw (CFA) image's IFD, the first SubIFD: some DNGs (an
# original K-1's, for one) carry extra SubIFDs whose own BlackLevel a plain
# lookup would return instead (10003 there, which blacked out the frame).
BLACK=$(exiftool -n -s3 -SubIFD:BlackLevel "$DNG" | cut -d' ' -f1)
[ -n "$BLACK" ] || BLACK=$(exiftool -n -s3 -BlackLevel "$DNG" | cut -d' ' -f1)
SENS=",sensor-raw=$D/sensor.raw,sensor-raw-exposure=$(cat "$D/exposure"),sensor-raw-black=${BLACK:-64}"
DESC="$(basename "$DNG") ($(cat "$D/exposure"))"
fi

# ---- per-body state: NAND (settings) and SD card -------------------------
B=$C/$BODY
mkdir -p "$B"
# nand-a: the image has drive A: (older ones relied on the plugin's A: hooks)
if [ -f "$B/nand.img" ] && [ ! -f "$B/nand-a" ]; then
    echo "launch: remaking $B/nand.img with drive A: (resets the body's settings)"
    rm -f "$B/nand.img"
fi
[ -f "$B/nand.img" ] || { python3 -I "$R/emulator/mknand.py" "$B/nand.img" "$F/drives" >/dev/null && touch "$B/nand-a"; }
[ -f "$B/sd.img" ] || sh "$R/emulator/mksd.sh" "$B/sd.img" 256 100_0101 ${DNG:+"$DNG"} >/dev/null
# nand-setup: the first-boot setup has run on the NAND (language, date, LCD,
# then Auto Power Off = Off), as a new camera's owner would; the firmware
# saves it at the main-switch-off and then starts in mode 1 and stays on.
if [ ! -f "$B/nand-setup" ]; then
    echo "launch: first-boot setup on $B/nand.img (once)"
    if "$QEMU" -icount shift=3,sleep=off -display none -monitor none \
        -M "$MACH,nand-image=$B/nand.img,keys=$R/emulator/keys/$BODY-first-boot.keys" \
        -bios "$F/plain.bin" -serial "file:$B/setup.txt" \
        -plugin "$PLUGIN,model=$BODY" -drive if=sd,format=raw,file="$B/sd.img" \
        >"$B/setup.log" 2>&1; then
        touch "$B/nand-setup"
    else
        echo "launch: first-boot setup failed ($B/setup.log, $B/setup.txt): the camera may start in its language screen"
    fi
fi

# the clock: host time, or instructions counted (-icount; see launch.sh)
case ${ICOUNT:-on} in off) IC= ;; on) IC="-icount shift=3,align=on" ;; *) IC="-icount $ICOUNT" ;; esac

echo "launch: $NAME, sensor $DESC; console: $B/console.txt${QMP:+; QMP: $QMP}"
exec "$QEMU" $IC -M "$MACH$SENS,nand-image=$B/nand.img${MACHINE_OPTS:+,$MACHINE_OPTS}" \
    -bios "$F/plain.bin" $DISPLAY_OPT -monitor none \
    -chardev "${SERIAL:-file,path=$B/console.txt}${SERIAL:+,logfile=$B/console.txt},id=con" -serial chardev:con \
    ${QMP:+-qmp unix:$QMP,server=on,wait=off} \
    -plugin "$PLUGIN,model=$BODY" -drive if=sd,format=raw,file="$B/sd.img" \
    ${SD2:+-drive if=sd,index=1,format=raw,file="$SD2"}
