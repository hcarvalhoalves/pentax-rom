# PENTAX K10D firmware 1.31: first look

This is the start of work on the K10D. It belongs to the first generation of PENTAX's image engine, sold as **"PRIME"** (2006). It is older than the K-3 II ([PRIME III notes](../../prime-iii/firmware/ARCHITECTURE.md)) and the K-1 Mark II / KP ([PRIME IV notes](../../prime-iv/firmware/ARCHITECTURE.md)). Nothing here is emulated yet.

Most of what is known about this firmware comes from Penth4x's public work and from the Pentax Hacking Community pages of 2009 (pentax-hack.info; see [Prior work](#prior-work)). Our tool and these notes were written clean-room from fact sheets about that work. No code, tables or text were copied.

Tags used below:
- **Checked**: we confirmed it in our copy of `FWDC162B.BIN` (hex dump, word sums, opcode counts).
- **Per Penth4x (not re-checked)**: from their notes or emulator. We have not confirmed it.
- **Per pentax-hack (not re-checked)**: from the pentax-hack.info pages. We have not confirmed it. Those pages were made from an older firmware build than 1.31: their handler-stub addresses are 0x3A lower and their data-table offsets 0x1C lower than ours (see [Main vector table](#main-vector-table-and-version-drift)). Their code addresses do not apply to 1.31 as they stand.
- **Inference**: our reading. Not proved.

**Names.** These notes say "main CPU" (the 8 MiB image) and "second CPU" (the 256 KiB image). The sources use opposite names: pentax-hack calls the 8 MiB image "DSP" (`KB421DSP`) and the 256 KiB image "CPU" (`KB421CPU`); Penth4x calls the 256 KiB one the "DSP". The addresses agree; only the labels differ.

## Tools

| Tool | What it does |
|------|--------------|
| [prime/firmware/split.py](split.py) | Prints both headers and runs the updater's checks (model, markers, checksum). Cuts the file into the 20 segments below and writes `manifest.json` (offset, size, load address, CPU, word sum, sha256). Checks that the segments put back together give the input byte for byte. Also takes `FWDC162D.BIN` (main only) and `FWDC162C.BIN` (second CPU only). Pure Python 3. |

```
unzip -p K10E131M.zip K10E131M/FWDC162B.BIN > fw.bin
python3 prime/firmware/split.py fw.bin parts
```

The K-3 II tools do not fit this format. [`pcrypt.py`](../../prime-iii/firmware/pcrypt.py) refuses the file ("not the little-endian 'Copyright @ 0x124' variant"): the K10D copyright string sits at 0x24, and the file is not obfuscated at all. The K-3 II [`split.py`](../../prime-iii/firmware/split.py) map and its little-endian word sums do not apply either.

The firmware and the parts are not in the repository.

## Update file

`K10E131M.zip` holds `FWDC162B.BIN` (8,650,752 bytes, 0x840000) and `README.TXT` (K10D firmware 1.31). **Checked.**

It is not compressed or obfuscated. Code and strings read in clear. **Checked.** pentax-hack says the same of the K10D files (checksummed, not encrypted); it reports that K20D and GX20 files are encrypted (see [Other bodies](#other-bodies)).

It holds two images back to back. **Checked.**

| File range | Size | Image | Mapped at |
|------------|------|-------|-----------|
| 0x000000-0x7FFFFF | 8 MiB | Main CPU (pentax-hack: "DSP") | 0x10000000 (external flash) |
| 0x800000-0x83FFFF | 256 KiB | Second CPU (pentax-hack: "CPU"; Penth4x: "DSP") | 0x000C0000-0x000FFFFF |

The load addresses are checked by where the vector tables point (see CPU). The updater also accepts `FWDC162D.BIN` (0x800000, main only) and `FWDC162C.BIN` (0x40000, second only), told apart by size. **Per Penth4x (not re-checked)**; the three names are in the main image at 0x5473A0-0x5473FF as `C:\FWDC162x.BIN` (**checked**).

### Main header (0x000-0x1FF, big-endian)

| Offset | Value | Meaning |
|--------|-------|---------|
| 0x00 | `HOKKTKIYHTNTMU \0` | Family magic. Same string as the K-3 II and PRIME IV headers. **Checked.** |
| 0x10 | u32 0x000001A5 (421) | Model number. The service files are named `KB421*`, and the card files use it as their extension (`AUTORUN.%03d`, `CHKDAT.%03d`; see [Model numbers](#model-numbers)). **Checked.** |
| 0x14 | u32 0x00012C1E | Unknown. Also at +0x64 in the second CPU header. **Checked.** A build or product id (inference). |
| 0x18 | u32 0 | Unknown. |
| 0x1C | u32 0x011F0013 | Version. 0x01 / 0x1F = 1.31 (**checked** against the string). The low half 0x13 is unknown. The updater refuses a lower version than the camera's (**per Penth4x, not re-checked**). |
| 0x24 | strings | `Copyright (C) PENTAX Corporation`, `PENTAX K10D`, `Version 1.31`, then `PENTAX Corporation`, `PENTAX`, `K10D`, `DIGITAL_CAMERA`, `PENTX`, `IMGP`, `_IGP`, `PENTAX K10D`. **Checked.** |
| 0xFC | u32 0x18747D1C | Checksum compensation word. **Checked.** |
| 0x1F8 | `01A501A5 A55A5AA5` | Marker: model twice, then A55A5AA5. **Checked.** |

### Second CPU header (0x800000-0x80007F)

| Offset | Value | Meaning |
|--------|-------|---------|
| +0x00 | `ONIOOt` + 9 spaces + NUL | Magic. Different from the main one. **Checked.** |
| +0x10 | strings | `Copyright (C) PENTAX Corporation`, `PENTAX K10D`. **Checked.** |
| +0x60 | u32 0x1A5 | Model. **Checked.** |
| +0x64 | u32 0x00012C1E | Same as main 0x14. **Checked.** |
| +0x68 | u32 1 | Unknown. |
| +0x70 | `01A501A5 A55A5AA5` | Marker. **Checked.** |
| +0x7C | u32 0xD2F77DEC | Checksum compensation word. **Checked.** |

The second image also carries the main version word 0x011F0013 at +0x3FBF8, right after its last marker. **Checked.** Its meaning there is not known.

### Integrity checks

These are the updater's checks as Penth4x describes them. [`split.py`](split.py) runs them and all pass on our file. **Checked.**

- **Model.** Main 0x10 and second +0x60 equal 0x1A5.
- **Markers.** Three per image, each `01A501A5 A55A5AA5`. Main: 0x1F8, 0xFFFF0, 0x7FFFF8. Second: +0x70, +0x37FF8, +0x3FBF0.
- **Checksum.** The 32-bit big-endian word sum of each image, wrapping, is 0. The compensation word balances it: the tool sets it to zero, sums, and gets back the stored value for both images. A compensation word of 0xFFFFFFFF skips the check (**per Penth4x, not re-checked**: our file never has it).
- **Version.** Main image only, no downgrade (per Penth4x, not re-checked).

The application's first function (0x10363178) loads 0x100001F8, 0x100FFFF0 and 0x107FFFF8 and compares what it finds: that is the marker check in the firmware itself. **Checked** by reading the `LDI:32` operands; the compare is inference.

A one-byte change in the second image makes the tool report `FAIL word sum` and exit 1. **Checked.**

## Segment map

Offsets are in `FWDC162B.BIN`. Main load address = offset + 0x10000000. Second CPU load address = offset - 0x800000 + 0xC0000.

| # | Offset | Size | Load address | What it is |
|---|--------|------|--------------|------------|
| 00_header | 0x000000 | 0x2000 | 0x10000000 | Header, then 0xFF. First 8 KiB flash sector. |
| 01_vectors | 0x002000 | 0x2000 | 0x10002000 | 0xFF up to the trap vector table at 0x10003C00-0x10003FFF (256 slots, 48 distinct targets). **Checked.** |
| 02_settings | 0x004000 | 0x2000 | 0x10004000 | User settings: 0x344 bytes at 0x10004000 and 0x108 bytes at 0x10005000 (per Penth4x, not re-checked). Starts with A55A5AA5 (checked). |
| 03_unitdata | 0x006000 | 0x2000 | 0x10006000 | Per-unit data, not written by an update (per Penth4x). Ours is mostly 0xFF and zeros, with FFFFFFFF record headers and about 309 bytes of other values, e.g. a table from 0x6144 (checked); whether these are factory defaults is not known (inference). |
| 04_lowcode | 0x008000 | 0x9FE4 | 0x10008000 | Init entry 0x10008000 and the REALOS kernel (per Penth4x, not re-checked). 147 `RET` opcodes; the `INT #0x40` handler 0x1000D268 and every address the firmware passes in r12 to `INT #0x40` are here (checked, see [Operating system](#operating-system)). Three blocks of it are copied to SDRAM at boot (checked, see [Boot RAM copies](#boot-ram-copies)). |
| 05_initdata | 0x011FE4 | 0x10830 | 0x10011FE4 | Initialised data, 0x10830 bytes copied to RAM 0x800042EC by the init code at 0x10008062 (checked). Ends where the 0xFF padding starts (checked). |
| 06_pad | 0x022814 | 0xCD7EC | | All 0xFF. |
| 07_bootblock | 0x0F0000 | 0x10000 | 0x100F0000 | Boot block: reset code, SD recovery loader, its own flasher (per Penth4x). The user update does not write it (per Penth4x). 95 `RET`; marker at 0xFFFF0; last word 0x100F0000 (checked). |
| 08_resources | 0x100000 | 0x263178 | 0x10100000 | Resources: no `RET` opcode at all, not 0xFF (checked). Bitmaps and tables (inference). Ends with a 16-bit code table (0x362F00..) and a pointer table. |
| 09_app | 0x363178 | 0x1E4228 | 0x10363178 | Application code, FR. First `RET` at 0x3631BA, last at 0x54736E (checked). Vector 31 points here, to 0x1049109E (checked); per Penth4x (not re-checked) it is the companion-link handler. |
| 10_rodata | 0x5473A0 | 0xDB019 | 0x105473A0 | Strings and tables, starting with the three update file names. The service names `C:\\KB000.BIN`, `KB000C.BIN`, `KB000B.BIN` (XOR 0xB4 from 0x5A7FD8; the firmware fills in the model) and `MODSET.TXT` (XOR 0x29, 0x5B2FC8) are here, and so are the MODSET tokens, the script interpreter's keywords and the SYSPARAM tokens ([Debug mode and card files](#debug-mode-and-card-files)). **Checked.** |
| 11_pad | 0x6223B9 | 0x1ADC47 | | All 0xFF. **Checked.** |
| 12_data_7d | 0x7D0000 | 0x10000 | 0x107D0000 | Data sector, byte-identical to 13 (checked). A backup copy (inference). |
| 13_unitdata_7e | 0x7E0000 | 0x10000 | 0x107E0000 | Per-unit data, not written by an update (per Penth4x). |
| 14_tail | 0x7F0000 | 0x10000 | 0x107F0000 | 0xFF and the end marker at 0x7FFFF8. |
| 15_sub_header | 0x800000 | 0x80 | 0x000C0000 | Second CPU header. |
| 16_sub_code_a | 0x800080 | 0x37F80 | 0x000C0080 | Second CPU code; marker at 0xF7FF8. |
| 17_sub_code_b | 0x838000 | 0x7A00 | 0x000F8000 | Second CPU code and tables. |
| 18_sub_tables | 0x83FA00 | 0x200 | 0x000FFA00 | Tables; marker at 0xFFBF0, version word at 0xFFBF8. |
| 19_sub_vectors | 0x83FC00 | 0x400 | 0x000FFC00 | Vector table (80 used slots); reset slot 0xFFFFC holds 0xD55BA. **Checked.** |

Boundaries are ours: flash sector edges, 0xFF runs and the first / last `RET`. 05's start comes from Penth4x's copy size. Flash is eight 8 KiB sectors then 64 KiB sectors (per Penth4x), which is why 00-03 are 8 KiB.

## CPU

| What | Evidence |
|------|----------|
| Fujitsu FR, big-endian | `RET` (0x9720) occurs 13,060 times in the main image (12,817 in 09) and `LDI:32` (0x9F8x) 87,260 times in 0x100000-0x580000. `RET` occurs only in 04, 05 (once), 07 and 09, never in 08. **Checked.** |
| Chip | Fujitsu **Milbeaut M-4, MB91680** per pentax-hack (not re-checked). Penth4x name it **MB91683**, core FR60Lite (not re-checked). The pentax-hack hardware page itself pointed to Fujitsu documents for the MB91680, the MB91683 and the MB91683/MB91686, so these are related parts of one Milbeaut M-4 family (inference); which exact part is in the K10D is community-reported only. Neither number is in the binary. PENTAX's "PRIME" and Fujitsu's "Milbeaut M-4" name the same generation (inference). |
| Analog front end | NuCore **NDX-2240** ADC (K10D and K20D), per pentax-hack (not re-checked). |
| Main vector table at TBR 0x10003C00 | Slot n is at TBR + 0x3FC - 4n. The reset slot holds 0x100F0000 (the boot block); vector 31 holds 0x1049109E. **Checked.** The main init code sets the same TBR again at 0x1000808E, after `LDI:32 #0x8800, r15` (checked). |
| Boot block sets TBR | The first instructions at 0x100F0000 are `LDI:32 #0xA000, r15` (9F8F 0000A000), an 0x8710 halfword (probably `STILM #0x10`, inference), `LDI:32 #0x10003C00, r0` (9F80 10003C00) and `B300` (`MOV r0, TBR`). **Checked** by hand decode. SP 0xA000 points at on-chip RAM (inference). |
| Second CPU is FR too | Vector table at 0xFFC00 and reset at 0xFFFFC are the FR defaults; of the 80 used slots, all but one point into 0xCBxxx-0xEDxxx. The odd one is vector 1 (0xFFFF8), holding 0x07000000; on FR that slot is the mode vector, not a handler (inference); 2,063 `RET` in the 256 KiB image. **Checked.** Penth4x decompile it as 32-bit code. |
| Calling convention, ISA quirks | Args r4-r7, result r4, callee-saved r8-r11 and r14; delayed branches; `INT #0x40` is the OS call with the service number in r12. Per Penth4x, not re-checked. |

The original compiler is not Softune `fcc911s` (per Penth4x, not re-checked).

## The two processors

- **Main CPU** (FR, 8 MiB external flash at 0x10000000): UI, image pipeline, card, display.
- **Second CPU** (FR, 256 KiB at 0xC0000-0xFFFFF): AE, AF, shake reduction, strobe, EEPROM, buttons, mirror and shutter timing. Per Penth4x, not re-checked. Penth4x call it the "DSP" or the "companion CPU"; pentax-hack calls it the "CPU" and the main one the "DSP". It is a CPU, not a DSP (checked: FR code).
- **Second CPU memory** (per pentax-hack, not re-checked): it runs at 0xC0000, and parts of the image may also be present at 0x0, where the FR direct-address area (0x000-0x3FF, used by the `DMOV` instructions) overlaps it. Its vector table is the full 0x400 bytes at 0xFFC00 (file 0x83FC00), reset 0xD55BA (checked).
- **Link** (per Penth4x, not re-checked): full-duplex serial at 0x5C004040 (status) / 0x5C004043 (data). The main CPU sends command, length, data and gets a reply byte, length, data back. ASCII reply letters are status messages from the second CPU: `A` is the 9-byte button record (active low), `H` and `B` mode control, `C` and `I` the release sequence. Main commands include 0x01 status poll, 0x04 power-on handshake, 0x05 settings block, 0xF0 firmware block. Vector 31 = link attention, vector 30 = release pulse.
- **Update path** (per Penth4x, not re-checked): the second image goes over the link first (32 blocks of 8 KiB, command 0xF0, read back and compared), then the main flash is written sector by sector, only where it differs. The flasher that runs is the one already in the camera.

## Operating system

Fujitsu **REALOS/FR 4.0** from the Softune toolchain, per pentax-hack (not re-checked); "REALOS (µITRON style)" per Penth4x (not re-checked). pentax-hack lists the same OS for every FR body from the *ist D to the K-7. Current-task word at 0x6A003758 (per Penth4x, not re-checked).

What we can confirm in 1.31 (**checked**):
- The strings `REALOS`, `ITRON` and `Softune` are not in the file. There is no version string to settle the OS name.
- Vector 0x40 holds 0x1000D268, inside 04_lowcode. pentax-hack marks it as a REALOS entry; Penth4x call `INT #0x40` the OS call.
- `INT #0x40` (halfword 0x1F40) occurs 77 times in the code segments: 2 in 04, 75 in 09, none in the boot block.
- 67 of them are directly preceded by `LDI:32 #addr, r12`. The 42 distinct addresses lie between 0x1000D100 and 0x100114B0, all in 04. So r12 carries the address of a routine in the low code, not a small service number.

Inference: 04 is the kernel, and `INT #0x40` runs the 04 routine named in r12 in the OS's context. That fits an OS-call trap, but it is not yet the µITRON service-call convention that would identify REALOS. The next step is to decode 0x1000D268 and a few of the 42 targets.

## Boot RAM copies

Code is copied from flash into SDRAM at 0x80000000 at boot. Four copies have a size; all use the same copy loop (`LDI:32` destination into r0, source into r1, size into r13, then the same seven-halfword loop). **Checked** by reading the `LDI:32` operands:

| Copy site | Source (file) | Size | Destination | Notes |
|-----------|---------------|------|-------------|-------|
| 0x100F0066 (boot block) | 0x0F03C0 | 0x448 | 0x80000000 | Starts with `RET`, code from +2. The boot block calls it, then a second copy at 0x100F0086 (source 0x0F0808, destination 0x80000448, size 0: nothing in 1.31), then `CALL @r12` with r12 = 0x80000002 (at 0x100F0894). |
| 0x100080F4 (main init) | 0x008154 | 0x234 | 0x80000448 | Starts with `RET`. |
| 0x10008114 (main init) | 0x008388 | 0x137E | 0x8000067C | Starts with `RET`; Penth4x's entry 0x8000067E is +2 (the firmware loads 0x8000067E into r12 four times, checked). Together with the previous copy it is file 0x8154-0x9705 to RAM 0x80000448. |
| 0x10008134 (main init) | 0x009708 | 0x28C3 | 0x800019FC | Starts with a run of 0x0C bytes and holds no `RET`: data, not code (inference). Last byte written: RAM 0x800042BE. |
| 0x10008062 (main init) | 0x011FE4 | 0x10830 | 0x800042EC | 05_initdata. |

The three 0x8154 / 0x8388 / 0x9708 copies, with these sizes and destinations, are also on pentax-hack (credited there to "Klak", the third marked unconfirmed); the boot-block copy and its jump to 0x80000002 too. The page calls all of them code; our read says the third is data.

Order (checked for the steps we decoded; the order between them is inference): reset at 0x100F0000 sets SP 0xA000 and TBR; the boot block copies its stub and calls 0x80000002; the main init at 0x10008060 copies 05 and sets SP 0x8800 and TBR 0x10003C00, then the three blocks.

## Main vector table and version drift

pentax-hack lists all 256 main vector slots from an older build. Against 1.31 (**checked** against the values the fact sheet gives):
- 214 slots are the same: 209 hold the shared default handler 0x1000E55C (vector 0x41 too, which the page marks as REALOS), and the others are vector 0x00 = 0x100F0000 (reset), 0x0E = 0x1000D51C (undefined instruction), 0x18 = 0x100080D2 (timer, vector 24), 0x3F = 0x1000CD98 (delayed interrupt) and 0x40 = 0x1000D268 (OS call).
- The other 42 slots (vectors 0x10-0x17, 0x19-0x2C, 0x30-0x3D) point to a run of handler stubs, 0x28 apart except one 0x50 gap where vector 0x18's stub would be. The page gives 0x10490E0C-0x1049149C; ours run 0x10490E46-0x104914D6, every one **+0x3A**. Example: vector 31 is 0x10491064 on the page and 0x1049109E in 1.31.
- Data tables the page lists are **+0x1C** in 1.31: full-stop shutter speeds at 0x5A39EC and half-stop at 0x5A3C14 (pairs of 16-bit numerator, denominator, both starting 30/1), the third-stop ISO list at 0x5A3E3C (6, 0, 0, 8, ...) and the full-stop ISO table at 0x5A3EDE (6, 6, 6, ...). **Checked.** The colour-temperature string `9800K` is at 0x5C3214 (checked); the other string and routine addresses on the page were not re-found.

So the page was made from a build before 1.31 (inference; 1.10 to 1.30). Its standard FR labels for vectors 0x00-0x0F (reset, mode vector, emulator and break exceptions, undefined instruction, NMI) and 0x10-0x2F as IR00-IR31 are per pentax-hack (not re-checked).

## Model numbers

The debug file `MODSET.<ext>` takes the body's model number as a three-digit decimal extension on early firmware (per pentax-hack). For the K10D that is 421 = 0x1A5, the header model word (**checked**), which suggests the rule for the other bodies (inference). None of the other numbers was checked against a file.

| Body | Model | Hex | Source |
|------|-------|-----|--------|
| K10D | 421 | 0x1A5 | Header 0x10 and +0x60. **Checked.** |
| GX10 | 429 | 0x1AD | `MODSET.429` on 1.10, per pentax-hack |
| K20D | 442 | 0x1BA | `MODSET.442` on 1.03, per pentax-hack |
| K200D | 445 | 0x1BD | `MODSET.445`, per pentax-hack |
| GX20 | 454 | 0x1C6 | `MODSET.454`, per pentax-hack |
| K-m | 464 | 0x1D0 | `MODSET.464`, per pentax-hack |
| K-7 | 474 | 0x1DA | `MODSET.474`, per pentax-hack |
| K2000 | 482 | 0x1E2 | `MODSET.482`, per pentax-hack |

## Debug mode and card files

**MODSET.** A text file on the card's root, read when the camera is powered on with MENU held (pentax-hack also says DELETE; Penth4x MENU). Each line is one token in square brackets. The name was `MODSET.421` on K10D 1.10 and `MODSET.TXT` from 1.20 (per pentax-hack). In 1.31 the name is `MODSET.TXT`, stored XOR 0x29 at 0x5B2FC8 (**checked**).

MODSET tokens in 1.31 (**checked**):
- Stored XOR 0x29 at 0x5B3040-0x5B3083: `OPEN_DEBUG_MENU` (0x5B3040), `SW_DEBUG_MENU EN` (0x5B3050), `SW_DEBUG_MENU DIS` (0x5B3061), `LENS_CPU_FIRMUP` (0x5B3073).
- Plain from 0x5B3084 to `VLENS_CTRL` at 0x5B3208: `DEBUG_MODE EN`/`DIS`, `CFDOOR_OPEN EN`/`DIS`, `WRITE_CF_VNDR EN`/`DIS`, `SCRIPT_EN_MODE EN`/`DIS`, `USR_DAT_CLEAR`, `SWITCH_TEST`, `RELEASE_AGING`, `LENS_COMUNICATION_CHECK` (spelled so), `CPU_ADJ_FLG_CLEAR`, `EEPROM_LOAD`, `EEPROM_STORE`, `CPU_ROM_STORE`, `DSP_ROM_STORE`, `AF_PINT_DISP`, `ICCD_PINT_OFF_CLEAR`, `SI_ALL_ON`, `DSP_ADJ_DAT_READ`, `DSP_ADJ_DAT_WRITE`, `SR_BULB`, `VLENS_CTRL`; then `COMPLETE...`.

What pentax-hack says some of them do (not re-checked): `DEBUG_MODE` turns debug mode on or off; `OPEN_DEBUG_MENU` opens a large debug menu at start-up, and `SW_DEBUG_MENU EN` enables it; `SCRIPT_EN_MODE` turns the script interpreter on; `RELEASE_AGING` is a shutter endurance run; `CPU_ROM_STORE` and `DSP_ROM_STORE` each dump one firmware image to the card, one per power cycle; `VLENS_CTRL` shows a screen that did not react to keys. By pentax-hack's names, `CPU_ROM_STORE` would dump the 256 KiB second image and `DSP_ROM_STORE` the 8 MiB main image (inference, not checked). The tokens from `CFDOOR_OPEN` on, other than those named, are not on the page.

**SYSPARAM.TXT.** A one-line file of `[TOKEN] value@` entries (1 on, 0 off) that sets internal parameters, read when debug mode is on; the page lists the GX20's tokens, among them `STORE*` tokens that save intermediate data (pre-Bayer, Bayer, AE, AF, the defect-pixel map) and noise-reduction and black-level switches (per pentax-hack, not re-checked). In 1.31 `C:\SYSPARAM.TXT` is at 0x62113C and again at 0x62114C, and a token table starts at 0x6211DC: `STOREPREBAYER`, `STOREGEN`, `STORECPU`, `STOREAE`, `STOREAF`, `STOREWD`, `STOREDP`, `STOREDEFECTPIXELDATA`, `FORCENR`, `VVDC`, `GRAYCODE`, `AFECDS`, ... (**checked**). So the K10D has the mechanism, with a token set close to the GX20's.

### AUTORUN script interpreter

With `[SCRIPT_EN_MODE EN]` in MODSET, the camera runs `AUTORUN.<ext>` from the card at every power-on, in its own task (per pentax-hack, not re-checked). The language has integer variables (`%A`, `%B`, ...), `=` and `+=`, `WHILE` with a `{ }` block, and `PRINT` with a printf-style format. `FILEOUT "text"` appends text to `CHKDAT.<ext>` on the card. A syntax error can hang the camera; `WAIT` with an argument waits for ever.

In 1.31 (**checked**):
- Keyword table at 0x5B85AC-0x5B868C (25 entries of 9 bytes): `END`, `EXIT`, `PAUSE`, `WAIT`, `GOTO`, `IFGOTO`, `ALLCLR`, `CLS`, `PRINT`, `LANGUAGE`, `COLOR`, `$`, `%`, `GOSUB`, `IFGOSUB`, `RETURN`, `IF`, `ELSE`, `WHILE`, `INTERVAL`, `CYCLE`, `FILEOUT`, `FSEARCH`, `TIMERON`, `TIMEROFF`. These are the 23 keywords of the page plus the two sigils.
- Error messages from 0x5B8704 (`Command Error` ... `Script is Finished` at 0x5B8780), followed by a table of pointers into 0x104B54xx (inference: one per message or per state).
- File templates `C:\AUTORUN.%03d` at 0x5B87DC and `C:\CHKDAT.%03d` at 0x5B87EC: the extension is the model number (421).

Inference: once SD-card emulation works, an `AUTORUN.421` that uses `PRINT` and `FILEOUT` gives a trace channel out of the running firmware for free: variables and states written into `CHKDAT.421` on the emulated card, without a UART. It needs `[SCRIPT_EN_MODE EN]` in `MODSET.TXT` and a MENU-held boot.

## Other bodies

Per pentax-hack (not re-checked):

| Body | Milbeaut | ADC | Notes |
|------|----------|-----|-------|
| K10D / GX10 | M-4, MB91680 | NDX-2240 | Plain update file (checked for K10D 1.31) |
| K20D / GX20 | M-4, MB91680 | NDX-2240 | Update file encrypted, see below |
| K200D | M-4, MB91680 | | |
| K-7, K-m / K2000 | M-5 | | K-m / K2000: hold DELETE for MODSET |
| K100D / K110D, *ist D / *ist DS, GX-1S | M-3, MB91380 | | |

All run REALOS/FR 4.0 per the same table.

**K20D / GX20 encryption** (per pentax-hack, not re-checked; we have no file): the body of the update file is XORed with a 256-byte key that changes along the file, from offset 0x100, so the 0x100-byte header stays plain. A second part, encrypted the same way, starts at 0x800000 on the GX20, which suggests the same main + second image layout as the K10D (inference). The key derivation is not given. Other ways to a plain image the page names: the debug-menu or MODSET dump tokens, and a Windows control library for those bodies. A format tool for these bodies would need that key first.

## Contradictions between the sources

1. **Image names.** pentax-hack: 8 MiB = "DSP" (`KB421DSP`), 256 KiB = "CPU" (`KB421CPU`). Penth4x: 256 KiB = "DSP". We say main and second CPU.
2. **Chip number.** MB91680 (pentax-hack) or MB91683 (Penth4x); related Milbeaut M-4 parts. Not settled.
3. **Mapping.** pentax-hack's memory page maps the whole 0x840000-byte file at 0x10000000, with a question mark. The vector tables show only the first 8 MiB there and the second image at 0xC0000 (checked).
4. **"Second image starts at 0x10400000".** A pentax-hack note says one routine treats 0x10400000 as its start. File 0x400000 is inside 09_app, the main application code (checked), so the note is unreliable.
5. **Second-image vector table extent.** One pentax-hack page gives 0x83FEF4-0x83FFFF (vectors 0-66), another 0x83FC00 + 0x400. The full 0x400 is right; 0x83FEE0-0x83FEFF all hold 0x000D589E, likely a default handler (checked, the role is inference).
6. **`VLENS_CONTROL`** in one pentax-hack table versus `VLENS_CTRL` in its notes and in our binary (checked).
7. **Third RAM copy.** pentax-hack treats file 0x9708 as code; it holds no `RET` and starts with 0x0C fill bytes (checked), so it is data (inference).
8. **`INT #0x40` argument.** Penth4x: a service number in r12. In 1.31 the firmware loads a routine address into r12 before most calls (checked). It may be the same thing described loosely.
9. **Addresses.** All pentax-hack code and table addresses are from an older build: stubs +0x3A, tables +0x1C in 1.31.

Nothing else on the pentax-hack pages contradicts what we found (they give no header fields or checksum algorithm): the header, the checksum, the markers, the boot-block copy, the reset vector, and the second image's reset 0xD55BA.

## Memory map (per Penth4x's emulator, not re-checked)

| Address | What |
|---------|------|
| 0x00000000-0x00FFFFFF | On-chip RAM and control registers (ICRs at 0x440+, DICR 0x44, timers, UART) |
| 0x10000000 | Flash, 16 MiB window, firmware at the base |
| 0x40000000-0x4005FFFF | Display controller |
| 0x40040000 | Rear LCD: two 640x480 YCbCr 4:2:0 layers plus a 4-bit alpha plane |
| 0x40060000, 0x400D0000, 0x40100000 | Image-processor engines (pre-process, develop) |
| 0x40090000 | RTC / watch counter (vector 41) |
| 0x50000000 | GPIO ports |
| 0x5C000000 | Peripherals: reload timers 0x5C002000, link serial 0x5C004040 |
| 0x67000000 | SD host (SDHCI layout) |
| 0x6A000000 | 1 MiB work RAM |
| 0x80000000 | SDRAM (128 or 256 MiB, not settled) |

Penth4x's own sources disagree on 0x40060000 and 0x40070000.

## Compared with PRIME III and PRIME IV

| | PRIME (K10D) | PRIME III (K-3 II) | PRIME IV (K-1 II, KP) |
|-|--------------|--------------------|-----------------------|
| Update file | Plain, two images back to back | Keyed XOR, not compressed | LZ77 stream |
| Header | Magic at 0, copyright at 0x24, big-endian | Magic at 0x100, copyright at 0x124, little-endian | Same magic |
| Checksum | BE word sum 0 per image, word at 0xFC | LE word sum 0, word at 0x1F0 | |
| Marker | `<model><model> A55A5AA5` | `3A023A02 A55A5AA5` | |
| Main CPU | Fujitsu FR, big-endian | Cortex-A9, ARM A32, VFP | Two Cortex-A5/A9-class cores, soft-float |
| Runs from | NOR flash at 0x10000000 | Flash in place at 0x02000000 (inference) | NAND, decompressed to RAM 0x40000000 |
| Second processor | FR, own 256 KiB image at 0xC0000, serial link | Body-control sub-image on a second core; HC08-like sub-MCU | Image A on core 1; sub-MCU image |
| OS | REALOS/FR 4.0 (per pentax-hack and Penth4x) | T-Kernel + T-Monitor | REALOS µITRON 4.0 |

Shared over all three: the header magic `HOKKTKIYHTNTMU `, the A55A5AA5 marker word, a word-sum checksum, and the `KB<model>*.BIN` service file names.

## Prior work

Thanks to Penth4x. Before their work, none of the following was public:

- **[k10d-firmware-c](https://github.com/Penth4x/k10d-firmware-c)**: a C reconstruction of the 1.31 firmware (main and second CPU), decompiled with Ghidra and recompiled with Softune. Its notes give the update-file layout and the updater checks (model, markers, checksum, version), the boot block and SD recovery, MODSET and the debug menu, the button record, the main / second CPU link, the capture pipeline, the image tables, and an FR primer.
- **[qemu, frn-publish branch](https://github.com/Penth4x/qemu/tree/frn-publish)**: a QEMU fork with a Fujitsu FR target (`target/frn`) and a `k10d` machine. It models the memory map, SD host, flash, rear LCD layers, timers, RTC, image engines and the second CPU link. It runs the stock 1.31 firmware to the first-boot date screen, the language menu and the MODSET debug menu. The second CPU is not emulated: a behavioural model answers the link.

Thanks also to the **Pentax Hacking Community** (pentax-hack.info, 2009), whose pages are now only on the Wayback Machine. They documented the chips per body, the debug mode and its files, the AUTORUN interpreter, the K20D/GX20 encryption, the memory layout, the boot RAM copies (credited there to Klak) and the vector table:

- [Hardware info](https://web.archive.org/web/20260214081501/http://pentax-hack.info/documents/hardware.html)
- [Debug mode](https://web.archive.org/web/20251206001449/http://pentax-hack.info/documents/debug.html)
- [Interpreter](https://web.archive.org/web/20250716043555/http://pentax-hack.info/documents/interp.html)
- [Encryption](https://web.archive.org/web/20250506004503/https://www.pentax-hack.info/documents/encrypt.html)
- [Firmware details](https://web.archive.org/web/20260520170927/http://www.pentax-hack.info/documents/firmware.html)
- [Memory layout](https://web.archive.org/web/20251205230138/http://pentax-hack.info/documents/memory.html) (the page says it came from a scratchpad.wikia.com "Memory layout" page)

What we re-checked on our copy is marked **checked** above. Everything marked "per Penth4x" or "per pentax-hack" is theirs.

## Open questions and next steps

1. **Use their emulator first.** Penth4x's QEMU already boots this firmware to menus. Our options: build on it, or write our own FR target. Decide before writing any CPU code.
2. **FR CPU core.** QEMU upstream has no Fujitsu FR target. Nothing from the PRIME III / PRIME IV ARM work carries over: this needs a new target, not a new machine.
3. **Second CPU.** Nobody emulates it yet. Two images of the same ISA means one FR core could run both; the link is a byte-level serial port, easy to connect between two cores.
4. **Header words.** 0x14 (0x00012C1E), the low half of the version (0x13), the second header's +0x68, and why the second image carries the version word.
5. **Sectors 0x7D0000 / 0x7E0000.** They are identical in the update file. Find what writes them.
6. **Confirm the OS from code.** The `INT #0x40` handler is 0x1000D268 and its 42 r12 targets are in 04 (checked). Decode them and match them against REALOS/FR 4.0 (µITRON 4.0) service calls; nothing in the strings names the OS.
7. **AUTORUN as a trace channel.** Once the card is emulated, boot with `MODSET.TXT` = `[SCRIPT_EN_MODE EN]` and an `AUTORUN.421` that `FILEOUT`s to `CHKDAT.421`: a cheap way to see the firmware's state from inside.
8. **Second CPU ISA.** It is FR-like (vector layout, `RET` counts), but which FR core and whether the main CPU's decoder covers it is not checked.
9. **Chip part.** MB91680 or MB91683; look for a part-specific register or ID read.
10. **K20D / GX20.** Encrypted update files (pentax-hack): a decryptor, and how much of this map carries over, needs one of those files.
11. **Ghidra.** Load 0x0-0x7FFFFF at 0x10000000 and 0x800000-0x83FFFF at 0xC0000, both as big-endian FR (needs an FR processor module).
