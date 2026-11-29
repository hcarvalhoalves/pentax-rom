# PRIME II: K-5 II

Ricoh calls the K-5 / K-5 II image engine "PRIME II" (a marketing name, not in the firmware); it is likely a Fujitsu Milbeaut M-5 (inference from the Pentax Hacking Community's K-7 entry). The firmware is the K10D design one generation on: Fujitsu FR big-endian, the same header and checks, a second FR CPU, plus a new Cortex-M shake-reduction MCU. The update file is obfuscated with the PRIME III keyed XOR, on big-endian words.

The commands below run from the repository root.

## Tools

Nothing here is emulated yet. One tool removes the XOR obfuscation of the 1.07 update file (`fwdc216b.bin` in `k5_2_107.zip`), checks its three images (model, markers, word-sum checksum) and cuts it into its segments:

```sh
unzip -p k5_2_107.zip fwdc216b.bin > fw.bin
python3 prime-ii/firmware/split.py fw.bin parts               # needs numpy; parts/plain.bin + segments + manifest.json
```

It reuses the keyed XOR of [`pcrypt.py`](../prime-iii/firmware/pcrypt.py), which itself refuses the file. [ARCHITECTURE.md](firmware/ARCHITECTURE.md) has the format, the three IVs, the segment map, the three processors, and how it compares with the other generations.

## Layout

[`prime-ii/`](./): K-5 II.

- [ARCHITECTURE.md](firmware/ARCHITECTURE.md): first notes on the 1.07 update file, its obfuscation and checks, the segment map, the two FR CPUs and the SR MCU, with facts and inferences labelled.
- `firmware/`: [`split.py`](firmware/split.py) decrypts the update file, runs the checks and cuts it into its segments.

Firmware files, decrypted images and extracted parts are not in the repository. Use the update files from Ricoh's site.
