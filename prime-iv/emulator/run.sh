#!/bin/sh
# Boot the K-1 II or KP firmware on its pentax QEMU machine (see prime-iv/emulator/EMULATION.md).
#   prime-iv/emulator/run.sh [seconds] [extra qemu args...]     e.g. prime-iv/emulator/run.sh 60 -s   (gdbstub on :1234)
# env: QEMU    qemu-system-arm built from the qemu/ submodule (default: qemu-system-arm on PATH)
#      MODEL   camera body: k1 (default, K-1 Mark II: -M pentax-k1ii) or kp (KP: -M pentax-kp)
#      FW      decompressed firmware, `prime-iv/firmware/pdecomp.py fwdc240b.bin k1ii_plain.bin` (default: ./k1ii_plain.bin)
#      OUT     output dir (default: ./out): console.txt = UART ch5, log.txt = QEMU -d log
#      D       QEMU -d flags (default: -d guest_errors; add unimp to trace every device-window access)
#      MMIOLOG file to log every write to the imaging/system windows (cpu addr size value lr)
#      NAND    NAND image from mknand.py (drives A:, B:, E:; without it A: is empty)
#      SENSOR  raw frame for the mock image sensor, u16 LE as launch.sh makes from a DNG (default: colour bars)
#      DISPLAY_OPT  rear-LCD output (default: -display none; e.g. "-display cocoa" or "-vnc :0")
#      QMP     unix socket path for QMP (screendump, input-send-event)
T=${1:-10}; [ $# -gt 0 ] && shift
QEMU=${QEMU:-qemu-system-arm}; FW=${FW:-k1ii_plain.bin}; OUT=${OUT:-out}; mkdir -p "$OUT"
M=pentax-k1ii; [ "$MODEL" = kp ] && M=pentax-kp; [ -n "$MMIOLOG" ] && M="$M,mmio-log=$MMIOLOG"
[ -n "$SENSOR" ] && M="$M,sensor-raw=$SENSOR"; [ -n "$NAND" ] && M="$M,nand-image=$NAND"
TO=$(command -v gtimeout || command -v timeout)   # coreutils; macOS: port install coreutils
exec $TO "$T" "$QEMU" -M "$M" -bios "$FW" ${DISPLAY_OPT:--display none} -monitor none \
  ${QMP:+-qmp unix:$QMP,server,wait=off} \
  -serial file:"$OUT/console.txt" ${D:--d guest_errors} -D "$OUT/log.txt" "$@"
