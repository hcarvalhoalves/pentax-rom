#!/bin/sh
# Build a raw SD-card image (MBR + FAT32) for `-drive if=sd,format=raw,file=IMG`
# and copy files (none for an empty card) to DCIM/<folder>/ (macOS: hdiutil +
# diskutil, no root; elsewhere it runs mksd.py, a FAT32 writer in python).
#   prime-iv/emulator/mksd.sh sd.img 256 101_0707 ~/Desktop/101_0707/IMK12675.DNG [...]
# SIZE_MB must be a power of two (QEMU's SD card model requires it).
# diskutil picks the FAT32 geometry (512-byte clusters at 256 MiB); mksd.py
# writes the same layout.
set -e
[ "$(uname)" = Darwin ] || exec python3 -I "$(dirname "$0")/mksd.py" "$@"
[ $# -ge 3 ] || { sed -n '2,5p' "$0"; exit 2; }
IMG=$1 MB=$2 DIR=$3; shift 3
[ $((MB & (MB - 1))) -eq 0 ] || { echo "size $MB MiB is not a power of two"; exit 2; }
rm -f "$IMG"; mkfile -n "${MB}m" "$IMG"
DEV=$(hdiutil attach -nomount -imagekey diskimage-class=CRawDiskImage "$IMG" | awk 'NR==1{print $1}')
trap 'hdiutil detach -quiet "$DEV"' EXIT
diskutil eraseDisk FAT32 K1II MBRFormat "$DEV" >/dev/null
VOL=$(diskutil info "${DEV}s1" | sed -n 's/^ *Mount Point: *//p')
mkdir -p "$VOL/DCIM/$DIR"
[ $# -eq 0 ] || cp -X "$@" "$VOL/DCIM/$DIR/"
rm -rf "$VOL/.fseventsd" "$VOL/.Spotlight-V100" "$VOL/.Trashes"; find "$VOL" -name "._*" -delete
# check: the copies are byte-identical and the FAT is clean
for f in "$@"; do cmp "$f" "$VOL/DCIM/$DIR/$(basename "$f")"; done
diskutil unmount "${DEV}s1" >/dev/null
fsck_msdos -n "${DEV}s1" >/dev/null
echo "$IMG: $MB MiB, $# file(s) in DCIM/$DIR/, copies match, fsck clean"
