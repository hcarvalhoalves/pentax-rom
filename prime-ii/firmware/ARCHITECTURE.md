# PENTAX K-5 II firmware 1.07: first look

This is the start of work on the K-5 II. Nothing here is emulated yet.

Ricoh sells the K-5 / K-5 II image engine as **"PRIME II"** ([Ricoh's K-5 II feature page](https://www.ricoh-imaging.co.jp/english/products/k-5-2/feature/)). That is a marketing name, and it is not in the binary: no "PRIME", "Milbeaut", "Fujitsu" or "MB9x" string appears. DPReview's K-5 review lists the K-7 and K-r as PRIME II too (not checked here), and the Pentax Hacking Community lists the K-7 as a Fujitsu **Milbeaut M-5** (see the [PRIME notes](../../prime/firmware/ARCHITECTURE.md#other-bodies)). So PRIME II is likely Milbeaut M-5 (inference).

The firmware is the K10D design, one generation on: Fujitsu FR big-endian, the same header and checks, a second FR CPU. It is not the K-3 II design ([PRIME III notes](../../prime-iii/firmware/ARCHITECTURE.md)), which is ARM and T-Kernel. What it takes from the K-3 II is the obfuscation: the same keyed XOR, on big-endian words.

Tags used below:
- **Checked**: confirmed in our copy of `fwdc216b.bin` (hex dump, word sums, opcode counts).
- **Inference**: our reading. Not proved.

## Tools

| Tool | What it does |
|------|--------------|
| [prime-ii/firmware/split.py](split.py) | Removes the XOR obfuscation from the three images and checks that putting it back gives the input byte for byte. Runs the updater-style checks (magic, model, markers, word-sum checksum) on each image. Writes the decrypted image (`plain.bin`), the 22 segments below and `manifest.json` (offset, size, load address, image, sha256), and checks that the segments give back the decrypted image byte for byte. Reuses `mangle()` from the K-3 II [`pcrypt.py`](../../prime-iii/firmware/pcrypt.py). Needs numpy. |

```
unzip -p k5_2_107.zip fwdc216b.bin > fw.bin
python3 prime-ii/firmware/split.py fw.bin parts
```

The K-3 II [`pcrypt.py`](../../prime-iii/firmware/pcrypt.py) refuses the file ("not the little-endian 'Copyright @ 0x124' variant"): the copyright string is at 0x24, as on the K10D. **Checked.** Its XOR scheme is right, but its word order (little-endian), IV place (0x100) and region list are not. The K10D [`split.py`](../../prime/firmware/split.py) refuses the size (0xAC0000).

The firmware, the decrypted image and the parts are not in the repository.

## Update file

`fwdc216b.bin`, 11,272,192 bytes (0xAC0000), the only file in `k5_2_107.zip`. **Checked.**

The firmware knows four update files and four service files (at 0x6F2449-0x6F24BF, **checked**): `FWDC216B.BIN`, `FWDC216D.BIN`, `FWDC216C.BIN`, `FWDC216S.BIN`, and `KB536.BIN`, `KB536B.BIN`, `KB536C.BIN`, `KB536S.BIN`. 536 is 0x218, the model word in the headers. By the K10D naming, D is the main image, C the second CPU, B all of them, and S the third image, the shake-reduction MCU (inference).

It holds three images back to back. **Checked.**

| File range | Size | Image | Load address |
|------------|------|-------|--------------|
| 0x000000-0x9FFFFF | 10 MiB | Main CPU, FR | 0x10000000 |
| 0xA00000-0xA7FFFF | 512 KiB | Second CPU, FR | 0x00080000 |
| 0xA80000-0xABFFFF | 256 KiB | SR MCU, ARM Cortex-M | 0x00000000 |

Load addresses come from where the vector tables point (see CPU). **Checked.**

**Obfuscation, not compression.** Each image is XOR-ed with the K-3 II keystream: a 32-word key made from a 16-byte IV, minus the offset of each 0x80-byte block. The words are big-endian here (little-endian on the K-3 II). **Checked:** after decryption, each image's word sum is 0 and its markers are in place, and re-encryption gives the file back.

| Image | IV | IV at | XOR-ed | Clear |
|-------|----|-------|--------|-------|
| Main | `HOKKTKIYHTNTMU \0` (header magic) | 0x0 | 0x100-0x9FFFFF | Header 0x0-0xFF |
| Second CPU | `OIOSMUO` + 8 spaces + NUL (header magic) | +0x0 | +0x80-+0x7FFFF | Header +0x0-+0x7F |
| SR MCU | `SWaaTKouHI` + 6 NUL | +0x3FF80 (trailer) | +0x0-+0x3FF7F | Trailer +0x3FF80-+0x3FFFF |

Block offsets count from the start of each image. The SR MCU key was found from the ciphertext: 1,329 of its 2,047 blocks (0x0-0x3FF7F, 0x80 each) decrypt to all 0xFF with one key, and that key solves to the IV in the trailer. **Checked.**

The K10D notes quote pentax-hack on the K20D / GX20: XOR from 0x100 with "a 256-byte key that changes along the file". That fits this scheme (header clear up to 0x100, a key that drifts with the block offset), but the block here is 0x80 bytes. The K20D files may use the same scheme (inference, no file checked).

### Main header (0x000-0x1FF, big-endian)

| Offset | Value | Meaning |
|--------|-------|---------|
| 0x00 | `HOKKTKIYHTNTMU \0` | Family magic, also the XOR IV. **Checked.** |
| 0x10 | u32 0x00000218 (536) | Model number, as in `KB536*.BIN`. **Checked.** |
| 0x14 | u32 0x00012F70 | Unknown. Also at +0x64 in the second CPU header, at 0x800000, at 0x9FFFF0 and in the SR trailer at +0x3FFF8. **Checked.** |
| 0x1C | u32 0x01071810 | Version: 0x01 / 0x07 = 1.07 (**checked** against the string). The low half 0x1810 is unknown. |
| 0x24 | strings | `Copyright (C) PENTAX RICOH IMAGING COMPANY, LTD.`, `PENTAX K-5 II`, `Version 1.07`, then `PENTAX`, `PENTAX`, `K-5 II`, `DSC_K-5_II`, `PENTX`, `IMGP`, `_IGP`, `PENTAX K-5 II`. **Checked.** |
| 0xFC | u32 0xE0CFE6F7 | Checksum compensation word. **Checked.** |
| 0x1F8 | `02180218 A55A5AA5` | Marker: model twice, then A55A5AA5. **Checked.** |

### Second CPU header (0xA00000-0xA0007F)

| Offset | Value | Meaning |
|--------|-------|---------|
| +0x00 | `OIOSMUO` + 8 spaces + NUL | Magic, also the XOR IV. The K10D has `ONIOOt`, the K-3 II sub-MCU `OIOSMUON`. **Checked.** |
| +0x10 | strings | `Copyright (C) PENTAX RICOH IMAGING COMPANY, LTD`, `PENTAX K-5II`. **Checked.** |
| +0x60 | u32 0x218 | Model. **Checked.** |
| +0x64 | u32 0x00012F70 | Same as main 0x14. **Checked.** |
| +0x68 | u32 1 | Unknown (also 1 on the K10D). |
| +0x70 | `02180218 A55A5AA5` | Marker. **Checked.** |
| +0x7C | u32 0x7C40420A | Checksum compensation word. **Checked.** |

### SR MCU trailer (0xABFF80-0xABFFFF)

| Offset | Value | Meaning |
|--------|-------|---------|
| +0x3FF80 | `SWaaTKouHI` + 6 NUL | XOR IV. **Checked.** |
| +0x3FF90 | strings | `Copyright (C) PENTAX RICOH IMAGING COMPANY,LTD.`, `PENTAX K-5 II`. **Checked.** |
| +0x3FFF0 | `02180218 A55A5AA5` | Marker. **Checked.** |
| +0x3FFF8 | u32 0x00012F70 | Same as main 0x14. **Checked.** |
| +0x3FFFC | u32 0x27E2C0B8 | Checksum compensation word. **Checked.** |

The header is at the end because the Cortex-M vector table must sit at offset 0 (inference).

### Integrity checks

[`split.py`](split.py) runs these and all pass on our file. **Checked.**

- **Model.** Main 0x10 and second CPU +0x60 equal 0x218.
- **Markers.** Each `02180218 A55A5AA5`. Main: 0x1F8, 0xFFFF0, 0x7FFFF8, 0x800008, 0x9FFFF8. Second CPU: +0x70, +0x77FF8, +0x7FBF0. SR MCU: +0x3FFF0.
- **Checksum.** The 32-bit big-endian word sum of each decrypted image, wrapping, is 0 (the SR MCU too, although its code is little-endian). The compensation word balances it: the tool sets it to zero, sums, and gets back the stored value for all three images.

These are the K10D checks with two more main markers; that the updater checks the same way is inference.

## Segment map

Offsets are in `fwdc216b.bin`. Main load address = offset + 0x10000000. Second CPU = offset - 0xA00000 + 0x80000. SR MCU = offset - 0xA80000.

| # | Offset | Size | Load address | What it is |
|---|--------|------|--------------|------------|
| 00_header | 0x000000 | 0x1C00 | 0x10000000 | Header, then 0xFF. |
| 01_vectors | 0x001C00 | 0x400 | 0x10001C00 | Trap vector table (256 slots, 51 distinct values). Reset slot 0x10001FFC holds 0x100F04AE; 206 slots hold 0x100FA348 (a default handler, inference); vector 0x40 holds 0x100F9442. **Checked.** |
| 02_settings | 0x002000 | 0x2000 | 0x10002000 | A55A5AA5 at 0x2000 and 0x3000, `PENTAX` at 0x3008, zeros. Settings (inference). |
| 03_sector_4000 | 0x004000 | 0x4000 | 0x10004000 | A55A5AA5 at 0x4000 and 0x5990, records between them, then 0xFF. **Checked.** |
| 04_tables | 0x008000 | 0x28000 | 0x10008000 | Tables. From 0x10000 a tab-separated menu text (`... File Format`, `JPEG Recorded Pixels` ...) stored with every byte minus 9 (**checked**). A pointer table, mostly to 0x1097xxxx-0x109Dxxxx, ends at 0x2B9A8. |
| 05_datasectors | 0x030000 | 0xC0000 | 0x10030000 | 64 KiB sectors, each starting with FFFFFFFF and a word (0x3FFC, 0x3FFE, ...), mostly zeros. A flash data store (inference). |
| 06_bootblock | 0x0F0000 | 0x10000 | 0x100F0000 | Boot block and kernel: the reset entry, the default handler, the `INT #0x40` handler and all its r12 targets (see [Operating system](#operating-system)). Marker at 0xFFFF0; last word 0x100F04AE, the reset address. **Checked.** |
| 07_resources | 0x100000 | 0xF3000 | 0x10100000 | Resources and tables, no `RET` opcode (checked). Ends with runs of ASCII `0`. |
| 08_app | 0x1F3000 | 0x4FE6B0 | 0x101F3000 | Application code, FR. First `RET` at 0x1F357A, last at 0x6F16AE (checked). |
| 09_rodata | 0x6F16B0 | 0xDB8CA | 0x106F16B0 | Data and strings: the update and service file names (0x6F2449), `SYSPARAM.TXT` (0x780723), the debug tokens (0x79FF4C), `AUTORUN.%03d` (0x79F263). **Checked.** |
| 10_tail_8m | 0x7CCF7A | 0x33086 | 0x107CCF7A | 0xFF and the marker at 0x7FFFF8, where an 8 MiB K10D image ends. **Checked.** |
| 11_ext_header | 0x800000 | 0x40 | 0x10800000 | 0x00012F70, the version word, a marker, then a small table. **Checked.** |
| 12_ext_blob | 0x800040 | 0x460C0 | 0x10800040 | About 7.8 bits per byte, no code (checked). Compressed data (inference). |
| 13_facedetect | 0x846100 | 0x19F00 | 0x10846100 | Tables, then `Copyright (c) 2005-2009 by FotoNation` at 0x8470F4 and `Face Detection Library v.1.2.118.4` at 0x847130, then FR code with `RET` from 0x84716A to 0x85A5E4. **Checked.** |
| 14_ext_data | 0x860000 | 0x185F40 | 0x10860000 | Data, with a little FR code: 33 `RET` in 0x931FC2-0x9366C2, one at 0x953670. **Checked.** |
| 15_tail_10m | 0x9E5F40 | 0x1A0C0 | 0x109E5F40 | 0xFF, then at 0x9FFFF0 the words 00012F70 01071810 (as in the header at 0x800000) and the end marker at 0x9FFFF8. **Checked.** |
| 16_sub_header | 0xA00000 | 0x80 | 0x00080000 | Second CPU header. |
| 17_sub_code | 0xA00080 | 0x77F80 | 0x00080080 | Second CPU code, FR; marker at 0xA77FF8. |
| 18_sub_tables | 0xA78000 | 0x7C00 | 0x000F8000 | Tables; marker at 0xA7FBF0, the main version word 0x01071810 at 0xA7FBF8 (as on the K10D). **Checked.** |
| 19_sub_vectors | 0xA7FC00 | 0x400 | 0x000FFC00 | Vector table, 66 used slots, 52 of them 0xC7DE8. Reset slot 0xFFFFC holds 0x8B55C. **Checked.** |
| 20_sr_code | 0xA80000 | 0x3FF80 | 0x00000000 | Cortex-M image: vector table at 0, Thumb code in +0x0-+0x1614F (file 0xA80000-0xA9614F) and +0x30000-+0x3050B (last non-0xFF bytes), the rest 0xFF. **Checked.** |
| 21_sr_trailer | 0xABFF80 | 0x80 | 0x0003FF80 | SR MCU trailer. |

Boundaries are ours: markers, sector edges, 0xFF runs and the first / last `RET`. 07/08 and 12/13 are cut on 4 KiB / 256-byte edges near the change, not on a known structure.

The main image is one 10 MiB checksum unit (**checked**), but it reads as a K10D-style 8 MiB image (marker at 0x7FFFF8) with a 2 MiB extension that has its own small header at 0x800000 (inference). Its pointers stay in the same 0x10000000 window: 0x847154 holds 0x108493B8, and 04_tables points into 0x1097xxxx. **Checked.**

## CPU

| What | Evidence |
|------|----------|
| Main CPU is Fujitsu FR, big-endian | Over the whole main image (0x0-0x9FFFFF), `RET` (0x9720) occurs 26,656 times and `LDI:32` (0x9F8x) 258,101 times after decryption; 52 and 875 times in the encrypted file. The ARM condition field AL (0xE) is in 2.2% of the decrypted words (2.5% without 0x00000000/0xFFFFFFFF words), against 3.4% in the encrypted file and 6.25% (1/16) for uniform random data; ARM code would be far higher; there is no A32 `bx lr` (0xE12FFF1E) and no little-endian Thumb `bx lr` (bytes 70 47; the big-endian halfword 0x4770 occurs 5 times, as FR data or code). **Checked.** |
| Not ARM, not T-Kernel | So it is not the K-3 II design. |
| Main vector table at TBR 0x10001C00 | Slot n is at TBR + 0x3FC - 4n. The K10D's is at 0x10003C00. **Checked.** |
| Reset code | 0x100F04AE: `LDI:32 #0x6A017000, r15` (9F8F 6A017000), 0x8710 (probably `STILM #0x10`, inference), `LDI:32 #0x10001C00, r0`, `MOV r0, TBR` (B300), then `LDI:32 #0x100F0000, r12` and 0x971C (`CALL @r12`, inference). **Checked** by hand decode. On the K10D, SP starts at 0xA000; here it is 0x6A017000, inside what Penth4x's K10D map calls work RAM at 0x6A000000 (inference). |
| Chip | Milbeaut M-5 by the K-7 entry of pentax-hack and the shared PRIME II name (inference). No part number in the binary. **Checked.** |

## The three processors

- **Main CPU** (FR, 10 MiB at 0x10000000): UI, imaging, card. It carries the FotoNation face-detection library (inference from the strings).
- **Second CPU** (FR, 512 KiB at 0x80000-0xFFFFF): the K10D's second CPU, doubled in size, with the same header layout, the same marker places scaled up (+0x70, end - 0x8008, end - 0x410) and the vector table in the last 1 KiB. Reset 0x8B55C. 4,439 `RET`. **Checked.** Its job (AE, AF, SR, release on the K10D, per Penth4x) is not checked here.
- **SR MCU** (ARM Cortex-M, 256 KiB at 0x0): new with this generation. **Checked:** the vector table at 0 holds the initial SP 0x200037B8 and odd (Thumb) handler addresses (reset 0x231); there are 482 Thumb `bx lr`. Its strings are about shake reduction: `ee_gyro_adofs`, `ee_hall0`, `ee_pid_k`, `SR-PWM Test.`, `Illeagal param SR-ADJUST`, `SR Centering ON.`, `GYRO TOP`, and an accelerometer (`Acc init OK.(DeviceID %2X)`, `OUT_X`, `SLANT`, `LEVEL`). So it drives the SR unit and the level sensor (inference). Its `S` letter in `FWDC216S.BIN` fits (inference). On PRIME IV the plugin stands in for a shake-reduction chip; that the two are the same part is not known.

## Operating system

REALOS/FR is what pentax-hack lists for every FR body up to the K-7 (see the [PRIME notes](../../prime/firmware/ARCHITECTURE.md#operating-system)). In 1.07 (**checked**):
- The strings `REALOS`, `ITRON`, `T-Kernel`, `Softune` and `eSOL` are not in the file.
- Vector 0x40 holds 0x100F9442, in the boot block.
- `INT #0x40` (0x1F40) occurs 163 times in the main image (some of them in data). 102 are directly preceded by `LDI:32 #addr, r12`, with 44 distinct addresses, all between 0x100F924E and 0x100FDD0C, in the boot block.

That is the K10D pattern (r12 = a routine in the kernel, then `INT #0x40`), with the kernel moved from the low code into the boot block. So the same OS as the K10D (inference), REALOS/FR per pentax-hack's table (not checked).

## Debug files

The K10D mechanism is here (**checked**):
- Plain MODSET-style tokens from 0x79FF4C: `DEBUG_MODE EN`/`DIS`, `CFDOOR_OPEN`, `WRITE_CF_VNDR`, `SCRIPT_EN_MODE EN`/`DIS`, `USR_DAT_CLEAR`, `SWITCH_TEST`, `DISPLAY_TEST`, `MEMORY_TEST`, `RELEASE_AGING`, `LENS_COMUNICATION_CHECK`, `CPU_ADJ_FLG_CLEAR`, `CPU_ADJ_CSV_WRITE`, ..., `CPU_ROM_STORE` (0x7A00A0), `DSP_ROM_STORE` (0x7A00B0). `DISPLAY_TEST`, `MEMORY_TEST` and `CPU_ADJ_CSV_WRITE` are not in the K10D list.
- `SYSPARAM.TXT` at 0x780723 and `AUTORUN.%03d` at 0x79F263. By the K10D rule, the script would be `AUTORUN.536` (inference).
- The name `MODSET.TXT` is not in the file in clear or under any single-byte XOR. It may be stored another way, as on the K10D (XOR 0x29 there).

## Compared with PRIME, PRIME III and PRIME IV

| | PRIME (K10D) | PRIME II (K-5 II) | PRIME III (K-3 II) | PRIME IV (K-1 II, KP) |
|-|--------------|-------------------|--------------------|-----------------------|
| Update file | Plain | Keyed XOR, big-endian words, three IVs | Keyed XOR, little-endian words | LZ77 stream |
| Header | Magic at 0, copyright at 0x24, BE | Same as K10D | Magic at 0x100, copyright at 0x124, LE | Same magic |
| Checksum | BE word sum 0 per image | Same, three images | LE word sum 0 | |
| Marker | `01A501A5 A55A5AA5` | `02180218 A55A5AA5` | `3A023A02 A55A5AA5` | |
| Main CPU | FR, 8 MiB at 0x10000000 | FR, 10 MiB at 0x10000000 | Cortex-A9, VFP | Two Cortex-A9-class cores |
| Second processor | FR, 256 KiB at 0xC0000 | FR, 512 KiB at 0x80000 | Body-control sub-image on a second core | Image A on core 1 |
| Third processor | | Cortex-M SR MCU, 256 KiB | HC08-like sub-MCU | Sub-MCU image |
| OS | REALOS/FR (per pentax-hack) | Same `INT #0x40` pattern | T-Kernel + T-Monitor | REALOS µITRON 4.0 |

The model words follow the body codes: 0x1A5 (KB421), 0x218 (KB536), 0x23A (KB570). **Checked** in each header.

## Open questions and next steps

1. **FR emulation.** Same as the K10D: an FR target in QEMU, or Penth4x's fork. A K10D machine would be the base for a K-5 II machine (new memory map, 10 MiB flash, TBR 0x10001C00).
2. **Extension at 0x800000.** What reads the header at 0x800000 and the blob after it, and whether the blob is compressed.
3. **SR MCU.** Which Cortex-M, how it talks to the main or second CPU, and whether it is the same part as the PRIME IV shake-reduction chip.
4. **Header words.** 0x14 (0x00012F70, in all three images), the version's low half 0x1810, the second header's +0x68.
5. **Confirm the OS.** Decode 0x100F9442 and the 44 r12 targets against REALOS/FR service calls.
6. **MODSET.TXT.** Find how the file name is stored.
7. **K-5, K-7, K-r.** Check whether their update files use the same three-IV scheme; the tool's map is for 1.07.
8. **Ghidra.** Load 0x0-0x9FFFFF at 0x10000000 and 0xA00000-0xA7FFFF at 0x80000 as big-endian FR, and 0xA80000-0xABFFFF at 0 as Cortex-M Thumb.
