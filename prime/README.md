# PRIME: K10D

The K10D (2006) is from the first generation. Its chip is a Fujitsu Milbeaut M-4 (MB91680 per the Pentax Hacking Community, MB91683 per Penth4x; not confirmed in the firmware). Its main CPU is a Fujitsu FR (big-endian), not an ARM, with a second FR CPU for body control on its own 256 KiB image. The update file is plain: not compressed, not obfuscated. It shares the header magic and the A55A5AA5 marker with the later generations, but the PRIME III deobfuscator does not apply to it. Emulating it needs an FR CPU target in QEMU.

The commands below run from the repository root.

## Tools

Nothing here is emulated yet. The update file (`FWDC162B.BIN` in `K10E131M.zip`) is plain, so there is no decrypt step: [`pcrypt.py`](../prime-iii/firmware/pcrypt.py) refuses it. One tool checks it as the updater does (model, markers, word-sum checksum) and cuts it into its segments:

```sh
unzip -p K10E131M.zip K10E131M/FWDC162B.BIN > fw.bin
python3 prime/firmware/split.py fw.bin parts                 # checks, segments + manifest.json
```

[ARCHITECTURE.md](firmware/ARCHITECTURE.md) has the format, the segment map, the two CPUs, the boot RAM copies, the debug files and script interpreter, and how it compares with PRIME III and PRIME IV. Each fact is marked as checked on our copy, taken from Penth4x or pentax-hack, or inference.

## Prior work

Most of what is known about the K10D comes from [Penth4x](https://github.com/Penth4x): the [k10d-firmware-c](https://github.com/Penth4x/k10d-firmware-c) reconstruction and its notes, and a QEMU fork with a Fujitsu FR target and a `k10d` machine ([qemu, `frn-publish` branch](https://github.com/Penth4x/qemu/tree/frn-publish)) that boots the stock 1.31 firmware to its menus. The [Pentax Hacking Community](https://web.archive.org/web/20260214081501/http://pentax-hack.info/documents/hardware.html) (pentax-hack.info, 2009, now on the Wayback Machine) documented the chips per body, the MODSET debug mode, the AUTORUN script interpreter and the boot RAM copies; the links to all their pages are in [Prior work](firmware/ARCHITECTURE.md#prior-work). Our tool and notes are a clean-room implementation: written from what that work says, re-checked on the file, with no code, tables or text copied.

## Layout

[`prime/`](./): K10D.

- [ARCHITECTURE.md](firmware/ARCHITECTURE.md): first notes on the 1.31 update file, the header and checks, the segment map, the two FR CPUs, with facts and inferences labelled and Penth4x's and pentax-hack's findings marked as such.
- `firmware/`: [`split.py`](firmware/split.py) runs the updater's checks on the plain update file and cuts it into its segments.

Firmware files, decrypted images, extracted parts and raw files are not in the repository. Use the update files from Ricoh's site.
