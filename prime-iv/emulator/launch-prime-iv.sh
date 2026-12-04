#!/bin/sh
# PRIME IV part of the repository's launch.sh (K-1 Mark II, KP); run by it,
# not by hand (use ../../launch.sh FIRMWARE.zip [SAMPLE.DNG]).
#   launch-prime-iv.sh UPDATE.BIN [SAMPLE.DNG]
# UPDATE.BIN: the zip's update file, in its own cache directory (fw-*/).
# SAMPLE.DNG: absolute path, optional. env (set by launch.sh):
#   PENTAX_CACHE  cache directory (per-body k1/ kp/, per-DNG dng-*/)
#   QEMU          qemu-system-arm with the pentax-k1ii / pentax-kp machines
#   PLUGIN        the k1hle plugin
#   DISPLAY_OPT   QEMU display options
#   ICOUNT        the clock: off, on or -icount options (see launch.sh)
#   SD2           a second card image for slot 2 (K-1 II only; mksd.sh)
#   SERIAL        a QEMU chardev for the console UART (see launch.sh)
#   NAND_KEEP     1: boot the body's NAND as it is (see launch.sh)
#   FIRST_BOOT    skip: no first-boot setup; k1hle sets the first-boot flags
#                 and skips auto power off instead (see launch.sh)
# Picks the body, prepares the DNG as the sensor, programs the body's NAND
# with UPDATE.BIN (nandfw.py write: only when it holds other firmware;
# settings kept) and the SD image, and execs QEMU, which boots from the NAND.
set -e
[ $# -eq 1 ] || [ $# -eq 2 ] || { sed -n '2,17p' "$0"; exit 2; }
DNG=$2
R=$(cd "$(dirname "$0")/.." && pwd)
C=$PENTAX_CACHE

# ---- which body: the project number at +0x18 (detect.py) -----------------
case $(od -An -tx4 -j24 -N4 "$1" | tr -d ' ') in
00000245) BODY=kp; MACH=pentax-kp; NAME="PENTAX KP" ;;
00000255) BODY=k1; MACH=pentax-k1ii; NAME="PENTAX K-1 Mark II"
    ALSO="PENTAX K-1" ;;  # the original K-1: same 36 MP sensor and raw frame
*) echo "launch: not a K-1 Mark II or KP firmware (PRIME IV, other body?)"; exit 1 ;;
esac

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
fi
# the raw's own exposure T:ISO:F, ISO = the gain the sensor was read at. With
# D-Range Expansion applied (MakerNote 0x69, first value 1: "On; Enabled" or
# "On; Auto") the camera reads it 1 EV under the EXIF ISO, so ISO / 2 (the
# DNG's BaselineExposure is +0.5 then, -0.5 without it). Read at every launch:
# no stale value in an old cache.
EXPO=$(exiftool -n -s3 -f -ExifIFD:ExposureTime -ExifIFD:ISO -ExifIFD:FNumber \
    -MakerNotes:DynamicRangeExpansion "$DNG" | awk 'NR == 1 { t = $1 }
    NR == 2 { i = $1 } NR == 3 { f = $1 == "-" ? 8 : $1 } NR == 4 && $1 == 1 { i /= 2 }
    END { print t ":" i ":" f }')
# the file's black (128..1024 above ISO 800): the board rebases it to 64
# Read it from the raw (CFA) image's IFD, the first SubIFD: some DNGs (an
# original K-1's, for one) carry extra SubIFDs whose own BlackLevel a plain
# lookup would return instead (10003 there, which blacked out the frame).
BLACK=$(exiftool -n -s3 -SubIFD:BlackLevel "$DNG" | cut -d' ' -f1)
[ -n "$BLACK" ] || BLACK=$(exiftool -n -s3 -BlackLevel "$DNG" | cut -d' ' -f1)
SENS=",sensor-raw=$D/sensor.raw,sensor-raw-exposure=$EXPO,sensor-raw-black=${BLACK:-64}"
DESC="$(basename "$DNG") ($EXPO)"
fi

# ---- per-body state: NAND (firmware, settings) and SD card ---------------
# The board boots from the NAND alone. It is programmed with UPDATE.BIN as
# the camera's own update would (nandfw.py write: a new image, or the
# firmware blocks and drive A: of one that holds other firmware; settings
# kept), unless NAND_KEEP=1: then it boots as it is (e.g. after an update).
B=$C/$BODY
mkdir -p "$B"
if [ "$NAND_KEEP" = 1 ]; then
    [ -f "$B/nand.img" ] || { echo "launch: NAND_KEEP=1, but $B/nand.img does not exist"; exit 1; }
    echo "launch: booting $B/nand.img as it is (NAND_KEEP=1)"
else
    case $(python3 -I "$R/emulator/nandfw.py" write "$B/nand.img" "$1") in
    *new) rm -f "$B/nand-setup" "$B/mcu-flash.bin" ;;     # a factory body
    *reprogrammed) echo "launch: programmed $B/nand.img with this firmware (settings kept)" ;;
    *unchanged) ;;
    *) exit 1 ;;
    esac
fi
[ -f "$B/sd.img" ] || sh "$R/emulator/mksd.sh" "$B/sd.img" 256 100_0101 ${DNG:+"$DNG"} >/dev/null
# nand-setup: the first-boot setup has run on the NAND (language, date, LCD,
# then Auto Power Off = Off), as a new camera's owner would; the firmware
# saves it at the main-switch-off and then starts in mode 1 and stays on.
# FIRST_BOOT=skip: no setup; the plugin's first-boot=skip sets the flags in
# RAM at every start instead (nothing is saved, so the NAND stays un-set-up).
FB=; [ "$FIRST_BOOT" = skip ] && FB=,first-boot=skip
if [ -z "$FB" ] && [ ! -f "$B/nand-setup" ]; then
    echo "launch: first-boot setup on $B/nand.img (once)"
    if "$QEMU" -icount shift=3,sleep=off -display none -monitor none \
        -M "$MACH,nand-image=$B/nand.img,keys=$R/emulator/keys/$BODY-first-boot.keys" \
        -serial "file:$B/setup.txt" \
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
    $DISPLAY_OPT -monitor none \
    -chardev "${SERIAL:-file,path=$B/console.txt}${SERIAL:+,logfile=$B/console.txt},id=con" -serial chardev:con \
    ${QMP:+-qmp unix:$QMP,server=on,wait=off} \
    -plugin "$PLUGIN,model=$BODY$FB" -drive if=sd,format=raw,file="$B/sd.img" \
    ${SD2:+-drive if=sd,index=1,format=raw,file="$SD2"}
