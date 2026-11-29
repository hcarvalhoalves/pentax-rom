# PENTAX K-3 II firmware 1.12: first look

This is the start of work on the K-3 II. It is a different generation from the K-1 Mark II and KP (see the [PRIME IV notes](../../prime-iv/firmware/ARCHITECTURE.md)), and nothing here is emulated yet.

Ricoh sells the K-3 / K-3 II image engine as **"PRIME III"**. That is a marketing name. Which Milbeaut part sits behind it is not known: no "Milbeaut", "Socionext", "MB8x" or "Mx" part number appears in the firmware.

Everything below was checked on the decrypted 1.12 image with a hex dump, string search and capstone. **Inference** marks what is not yet proved.

## Tools

| Tool | What it does |
|------|--------------|
| [prime-iii/firmware/pcrypt.py](pcrypt.py) | Removes (or puts back) the keyed-XOR obfuscation of the update file. The scheme is its own inverse. Port of twang2218/pentax-firmware-tool (GPL-2.0), which builds on the PHDK work. Needs numpy. |
| [prime-iii/firmware/split.py](split.py) | Cuts the decrypted image into the 11 segments below and writes `manifest.json` (offset, size, link address, word sum, sha256). It checks that the segments put back together give the input byte for byte. |

```
unzip -p k3ll_v112.zip fwdc230b.bin > fw.bin
python3 prime-iii/firmware/pcrypt.py fw.bin fw_plain.bin
python3 prime-iii/firmware/split.py fw_plain.bin parts
```

Checked: decrypting and then re-encrypting gives back `fwdc230b.bin` exactly, and the split reassembles to the decrypted image.

The firmware, the decrypted image and the parts are not in the repository.

## Update file

`fwdc230b.bin`, 16,838,656 bytes (0x100F000), the only file in `k3ll_v112.zip`. The firmware names it `C:\FWDC230B.BIN`. It also knows the factory files `KB570.BIN`, `KB570B.BIN`, `KB570C.BIN`, `KB570CC.BIN` and `KB570DC.BIN`, so the body's internal code is likely KB570 (the K-1 II is KB597).

It holds two parts: the main ARM image (16 MB, 0x0-0xFFFFFF) and a sub-MCU image (60 KB, from 0x1000000).

**Obfuscation, not compression.** The main image is XOR-ed with a keystream made from a 16-byte IV, in 0x80-byte blocks. The IV is the header magic at 0x100. Offsets 0x000-0x0FF and 0x200-0xFFFFFF are XOR-ed, and the header (0x100-0x1FF) is left in clear. The sub-MCU part has its own IV at 0x1000000 and is XOR-ed from 0x1000080. Once decrypted, the image is the flash content as is: there is no compression layer. On PRIME IV, the update file is an LZ77 stream instead.

**Header (0x100-0x1FF, in clear):**

| Offset | Bytes | Meaning |
|--------|-------|---------|
| 0x100 | `HOKKTKIYHTNTMU \0` | Magic, also the XOR IV. PRIME IV images carry the same string. |
| 0x110 | u32 0x0000023A | Unknown. 0x023A also appears in the end marker. |
| 0x114 | u32 0x0001309C | Unknown. |
| 0x11C | `0c 01 0b 14` | Unknown. |
| 0x124 | `Copyright (C) RICOH IMAGING COMPANY, LTD.` | pcrypt.py uses it to recognise this variant. |
| 0x14E | `PENTAX K-3 II`, `Version 1.12` | Model and version. Model strings follow: `RICOHIMG`, `DSC_K-3_II`, `K-3 II`, `PENTX`, `IMGP`, `_IMG`. |
| 0x1F0 | u32 0x9BA2E395 | Checksum word. |
| 0x1F4 | `ff ff ff ff 3a 02 3a 02 a5 5a 5a a5` | End marker. |

**Checksum.** The 32-bit little-endian sum of all words in 0x0-0xFFFFFF is 0, so the word at 0x1F0 balances it (inference: nothing else in the region looks like a balancing word). The body-control sub-image (0x20000-0x11FFFF) is zero-sum on its own, with its own checksum word at 0x200F0. The sub-MCU part does not sum to zero. Its check, if any, is not known.

The end marker `3a023a02 a55a5aa5` is at 0x1F8, 0x200F8, 0x11FFF8, 0x19FFF8 and 0xFFFFF8, so it closes the header, the sub-image header, the sub-image, the kernel segment and the main image.

## Segment map

The main image is linked at **0x02000000**: the vector table at offset 0 points to 0x02000200 (reset) and 0x022EC154-0x022EC2C0 (handlers), and the reset code calls 0x022E6818. Link addresses for the other segments come from where their absolute pointers land.

| # | Offset | Size | Link address | What it is |
|---|--------|------|--------------|------------|
| 00_boot | 0x0000000 | 0x20000 | 0x02000000 | Vector table, header, reset code at 0x200. The last bytes, `20 15 04 16` at 0x1FFF8, read as a BCD date 2015-04-16 (inference). |
| 01_bodycontrol | 0x0020000 | 0x100000 | 0x02020000 | Nested sub-image with its own header (same magic, model and version) and checksum. ARM A32. Most of its pointers land inside itself (4,864 against 377 into the main application). Strings about AF, lens drive, dust alert and electronic compass, plus a small OS status dump (Task, Semaphore, Mutex, EventFlag, MailBox, Cyclic, Alarm). |
| 02_tkernel | 0x0120000 | 0x80000 | 0x02120000 | T-Kernel and T-Monitor code (inference from the strings it uses). No header. It looks up SYSCONF keys (`TMaxTskId`, `TSysStkSz`, `TSVCLimit`) and T-Monitor keys (`DEBUGMODE`, `TmConsEnable`, `TmDebugPort`, `TmBaudRate`). The word 115200 (0x1C200) sits next to `TmDebugPort` (likely the default baud rate, inference). |
| 03_settings_a | 0x01A0000 | 0x8000 | | Default settings: FluCard SSID `FLUCARD_for_PENTAX`, owner strings (`PENTAX_Itabashi JP`, `PENTAX_USA`, ...). |
| 04_paramtables | 0x01A8000 | 0x38000 | | Sparse tables, about 60% 0xFF and 39% zero. Not analysed. |
| 05_reserved | 0x01E0000 | 0xE0000 | | Fourteen 64 KB blocks, each with a 2-byte marker at +6 (`fe3f`, `fc3f`, `fc37`). |
| 06_settings_b | 0x02C0000 | 0x8000 | | Byte-identical copy of 03. |
| 07_pad | 0x02C8000 | 0x18000 | | All 0xFF. |
| 08_rtlib_t32 | 0x02E0000 | 0x6814 | 0x022E0000 | Thumb-2 C runtime and floating-point library: IEEE 754 exception names, `SIGFPE`. Ends with a Thumb `bx lr` at 0x2E6810. |
| 09_mainapp_a32 | 0x02E6814 | 0xD197EC | 0x022E6814 | Main application, ARM A32. Starts with an A32 `bx lr`, then the CPU set-up the reset code calls. Holds the exception handlers, the T-Kernel SYSCONF key names (0xA7A3C0..) and the SWI names. |
| 10_k3mc | 0x1000000 | 0xF000 | 0x1000 (inference) | Sub-MCU firmware, see below. |

Segments 03-07 are flash data. Nothing was checked about how the firmware reaches them.

## CPU

| What | Evidence |
|------|----------|
| ARMv7-A, ARM state | Vectors are `ldr pc, [pc, #0x18]`, except the reserved slot (a `nop`) and IRQ, which branches to an inline GIC handler at 0x02000044. The reset code uses `isb`, `vmsr fpexc` and CP15 c9 (PMU). |
| A Cortex-A9 runs the main image | Reset (0x0200020C) reads MIDR, masks it with 0xFFF0 and compares it with 0xC090: part number 0xC09 is the Cortex-A9. Only a core that matches goes on. PRIME IV firmware never reads MIDR. |
| A second, non-A9 core for body control (inference) | A core that fails the MIDR check spins on the word at **0xC0001FFC** until it reads 0xA55A5AA5, then jumps to **0x02020100**, the entry of the body-control sub-image. The reset code writes 0xFFFFFFFF there before the check. The sub-image's entry clears SCTLR bit 7 (the ARMv5/v6 big-endian bit), so that core may be an older ARM (inference). |
| No SMP | The main application's start (0x022E6818) clears ACTLR.SMP (bit 6) and sets the prefetch bits 1 and 2. |
| MPCore private region at 0xF8100000, PL310 at 0xF8102000 | Same addresses as PRIME IV. The IRQ entry at 0x02000044 reads GICC_IAR at 0xF810010C, returns on ID 0x3FF and writes IDs 0-15 back to GICC_EOIR at 0xF8100110. The main application first sets PL310 address filtering (0xF8102C00/C04: 0x40000000-0xC0000000) and the matching SCU filter (0xF8100040/44). |
| Hardware floating point | Reset sets FPEXC.EN. A rough opcode count finds about 5,000 VFP instructions in the main application and almost none in the body-control image. PRIME IV is soft-float. |
| MMU | Reset copies 16 KB from flash 0x02A80000 to RAM 0x40300000 and uses it as TTBR0 and TTBR1, with TTBCR 6, DACR 5, then sets SCTLR to 0x1C05 (M, C, SW, I, Z). |
| RAM at 0x40000000 (inference) | The page tables, the copied data (0x404094B0..) and the PL310 filter all point there. |
| Flash executed in place at 0x02000000 (inference) | The reset code runs from its link address and copies data out of 0x02A80000 itself. Nothing loads the image into RAM first. |

The main application also has a CPU-ID dump (0x022F75B8 reads the CP15 c0 ID registers, MIDR to MPIDR) and strings to decode it ("Implementor", "Primary Part Number", "MPCore").

## Operating system

The main image runs **T-Kernel** with **T-Monitor**, not Fujitsu REALOS as on PRIME IV. The evidence is strings:

- SYSCONF key names: `TSysName`, `T-Kernel`, `TMaxTskId` ... `TMaxSsyPri`, `TKernelStkSz`, `TKernelHeapSz`, `AbtStkSz`, `UndStkSz`, `IrqStkSz`, `FiqStkSz`, `SMP_SPMCoreNum`, `SMP_LgclID`, `POSIX_Max*`.
- SWI names: `#4 (T-Monitor)`, `#6 (T-Kernel/OS & Extended SVC)`, `#7 (tk_ret_int)`, `#9 (T-Kernel/DS)`.
- Status text: `T-Kernel/OS SVC in execution`.

There is no "REALOS", "ITRON" or "eSOL" string. `SMP_SPMCoreNum` is only a key name: the ACTLR set-up says the A9 runs without SMP.

The body-control image does not contain these strings. It has its own small OS status dump, so it runs some kernel of its own, which one is not known.

## Sub-MCU image (10_k3mc)

- Header `OIOSMUON` at 0x1000000, then the Ricoh copyright and `PENTAX K-3MC`.
- Not ARM. A table of 16-bit big-endian words fills its last 64 bytes. If the 60 KB part maps at 0x1000-0xFFFF, that table is at 0xFFC0-0xFFFF and the reset vector at 0xFFFE points to 0x1080. Reset at 0xFFFE is the layout of Freescale HC08/S08-family parts (inference).
- Its role is not known. Older notes in this repository called it the GPS controller, but it has no "GPS" string. The PRIME IV update file also carries an always-on body sub-microcontroller image, so it may be the same kind of part (inference).

## Other strings

- `Video Image Stabilisation Filtering Library M7 for Fujitsu v.1.2.4.2` (FotoNation, (c) 2010-2011, built Oct 19 2012). This names a library, not the SoC.
- Debug file names such as `C:\AE%02d.raw`, `C:\%08ld.jpg`.

## Compared with PRIME IV (K-1 II, KP)

| | PRIME III (K-3 II) | PRIME IV (K-1 II, KP) |
|-|-------------------|-----------------------|
| Update file | Keyed XOR, not compressed | LZ77 stream |
| Runs from | Flash in place at 0x02000000 (inference) | NAND, decompressed to RAM at 0x40000000 |
| Main CPU | Cortex-A9 (MIDR check) | Two Cortex-A5/A9-class cores, both running ARM images |
| Body control | Sub-image at 0x02020000, on a second core picked by MIDR (inference) | Image A on core 1 |
| OS | T-Kernel + T-Monitor (main image) | REALOS µITRON 4.0, one copy per image |
| Floating point | VFP | Soft-float |
| Shared | Header magic, Ricoh header, MPCore region 0xF8100000, PL310 0xF8102000, GIC IAR use, 0xD000xxxx system registers, RAM at 0x40000000 | |

## Open questions and next steps

1. **SoC.** Find a part number or an SDK path. Compare the 0xF80xxxxx-0xF81xxxxx peripheral addresses (the busiest page is 0xF8151000, 188 pointers) with the PRIME IV map.
2. **Second core.** What CPU reads 0xC0001FFC and runs 0x02020100, and who writes 0xA55A5AA5 there (0x022EC478 holds the address in the main application). What 0xC0000000 is (SRAM?).
3. **Memory map.** Decode the L1 table copied from 0x02A80000. That gives RAM, SRAM and the peripheral windows.
4. **Interrupts.** The GIC is at the PRIME IV address. Map the IRQ numbers from the GIC distributor set-up.
5. **Console.** T-Monitor reads `TmDebugPort` and `TmBaudRate`. Find the UART behind the debug port: a live console would help most.
6. **Ghidra.** Load 0x0-0xFFFFFF at 0x02000000 (A32, Thumb for 08) and the sub-image at the same base.
7. **Reuse from the PRIME IV emulator.** The MPCore, GIC and PL310 models fit as they are. The flash-at-0x02000000 boot, the second core and the T-Kernel boot path are new. Expect a new machine, not a new body file.
