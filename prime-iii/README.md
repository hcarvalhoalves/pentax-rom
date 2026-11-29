# PRIME III: K-3 II

Ricoh calls the K-3 / K-3 II image engine "PRIME III". That is a marketing name: which Milbeaut part is behind it is not yet confirmed in the firmware. Its firmware is a different design from PRIME IV: the update file is XOR-obfuscated, not compressed, the main image is linked at 0x02000000, and it runs T-Kernel instead of REALOS. It needs a new machine, not a new body file.

The commands below run from the repository root.

## Tools

Nothing here is emulated yet. The tools turn the 1.12 update file (`fwdc230b.bin` in `k3ll_v112.zip`) into a plain image and cut it into its segments:

```sh
unzip -p k3ll_v112.zip fwdc230b.bin > fw.bin
python3 prime-iii/firmware/pcrypt.py fw.bin fw_plain.bin     # needs numpy
python3 prime-iii/firmware/split.py fw_plain.bin parts       # segments + manifest.json
```

[ARCHITECTURE.md](firmware/ARCHITECTURE.md) has what is known so far, how it compares with PRIME IV, and the next steps.

## Layout

[`prime-iii/`](./): K-3 II.

- [ARCHITECTURE.md](firmware/ARCHITECTURE.md): first notes on the 1.12 update file, the segment map, the CPU set-up and the OS, with facts and inferences labelled.
- `firmware/`: [`pcrypt.py`](firmware/pcrypt.py) removes (or puts back) the update file's XOR obfuscation, and [`split.py`](firmware/split.py) cuts the decrypted image into its segments.

Firmware files, decrypted images and extracted parts are not in the repository. Use the update files from Ricoh's site.
