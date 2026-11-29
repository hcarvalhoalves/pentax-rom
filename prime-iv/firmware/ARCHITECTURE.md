# PENTAX K-1 Mark II firmware 2.51: architecture

Static analysis of the decompressed image (`prime-iv/firmware/pdecomp.py` on `fwdc240b.bin` from `k1II_v251.zip`, 32 MB, loaded at VA 0x40000000), using Ghidra 12.1 (44,629 functions) and capstone. Everything here is cross-checked against code or data at the cited addresses. An independent verification pass re-checked 144 claims: 81 confirmed, 11 uncertain, 48 not checked, and 4 refuted, with the corrections folded in below. Inferences are labelled. To run the firmware, see [EMULATION.md](../emulator/EMULATION.md).

An earlier emulation plan assumed a Milbeaut M10V (quad Cortex-A7 plus a Cortex-M0 supervisor), and that is **not** this camera. The firmware itself shows a dual-core Cortex-A5/A9-class MPCore with a PL310 L2, and no M0.

## At a glance

|             |                                                                                                                                                                                                                                                                                                                                                                                                                                                                               |
|-------------|-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| SoC         | Called **"M7M"** in its SDK build paths (`D:/dev/KR712/KB551DC/System/M7M/M7M_API/...`). This is taken to be the Socionext/Fujitsu **Milbeaut M-7M** ("PRIME IV"); that name is inference, because neither "Milbeaut" nor "Socionext" appears in the binary.                                                                                                                                                                                                                  |
| CPU         | 2 cores. They are Arm **Cortex-A5 MPCore** (likely; at reset the code clears ACTLR[14:13], the A5's L1PCTL bits, which are reserved on the A9). The MPCore private region is at **0xF8100000**: SCU +0, GIC CPU interface +0x100, global timer +0x200, private timer +0x600, private watchdog +0x620, GIC distributor +0x1000. The **PL310 L2C** is at 0xF8102000. The firmware never reads MIDR and uses no VFP/NEON (soft-float), so QEMU's `cortex-a9` runs it unmodified. |
| SMP         | **None: AMP.** SMP bit off, SCU disabled. Core 0 runs **image B** and core 1 runs **image A**. Each core runs its own copy of the RTOS, and the two meet only through shared memory and the IPCU mailbox.                                                                                                                                                                                                                                                                     |
| RTOS        | **Fujitsu SOFTUNE REALOS/ARM**, with the µITRON 4.0 API, one complete copy per image. Tasks run in USR mode under the MMU. The 1 ms tick is each core's MPCore private watchdog in timer mode (PPI 30).                                                                                                                                                                                                                                                                       |
| Application | armcc-built C++ with "BuildPackage" factories (System, BasicDriver, Driver, Service, Application). The root task builds them in phases. Image B (core 0) creates about 130 tasks dynamically.                                                                                                                                                                                                                                                                                 |
| Names       | The firmware calls core 0 / image B **"DspCore"** (log prefix `[Dx]`, factory tag `[DC]`) and core 1 / image A **"CpuCore"** (`[Cx]`, `[CC]`).                                                                                                                                                                                                                                                                                                                                |

## Image layout

| File offset / VA       | Contents                                                                                                                                                                                                                                                                                                                                                                                                                                                                  |
|------------------------|---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| 0x000000 / 0x40000000  | **Image A** (2 MB, core 1, CpuCore, body control): ARM code with Thumb SDK drivers mixed in from about 0x400E6000; REALOS at 0x400E0000-0x400F5DDC (banner 0x400F58F0); data from 0x40100000; trailer "HOKKTKIYHTNTMU" at 0x401FFEE0 (built 2025/10/24 14:51:42)                                                                                                                                                                                                          |
| 0x200000 / 0x40200000  | **Image B** (20 MB, core 0, DspCore, main application): reset and Thumb C runtime 0x40200000-0x4021FFFF; ARM application 0x40220000-0x409FFFFF (REALOS core after the banner at 0x4067A560); rodata 0x40A00000-0x40FFFFFF, including the L1 page table at 0x40E48000 and the H.264 codec-CPU microcode at 0x40E4C460.. / 0x40E70B9C..; Marvell SD8801 WLAN firmware at 0x40D7EEF7 (0x3DFB0 bytes); .data load image at 0x41000000; trailer at 0x415FFEE0 (built 14:55:33) |
| 0x1600000 / 0x41600000 | 0xFF padding up to 32 MB. At run time this VA range is the shared IPC section.                                                                                                                                                                                                                                                                                                                                                                                            |

## Physical memory map (from the L1 page table at 0x40E48000; flat VA = PA)

| Range                                                                               | Type                                                | What it is                                                                                                                                                                                                                                                                                              |
|-------------------------------------------------------------------------------------|-----------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| 0x01000000 (1 MB; aliases at 0x01100000 and 0x01200000 with other cache attributes) | Normal                                              | On-chip SRAM: page table at 0x01000000, B vectors and stacks at 0x01004000, A vectors and stacks at 0x01007000, shared words at 0x0120FC00                                                                                                                                                              |
| 0x20000000-0x27FFFFFF                                                               | Strongly-ordered                                    | Imaging pipeline and the image-bus/DDR interface (see the peripheral sections)                                                                                                                                                                                                                          |
| 0x2C000000-0x2FFFFFFF                                                               | Strongly-ordered                                    | General peripherals: reload timers 0x2C011000, PWM 0x2C012000, I²C 0x2C013000, up/down counters 0x2C014000, HDMI TX 0x2C018000, HDMAC 0x2C020000/0x2C030000, USIO/MFS serial 0x2C090000 (console = ch5, 0x2C090050, 115200 baud)                                                                        |
| 0x30000000 (16 MB)                                                                  | Normal, non-cacheable                               | On-chip RAM used for DMA descriptors and NAND buffers                                                                                                                                                                                                                                                   |
| 0x31000000                                                                          | Strongly-ordered                                    | AXI interconnect GPV                                                                                                                                                                                                                                                                                    |
| 0x32000000-0x33FFFFFF                                                               | Strongly-ordered                                    | NAND controller (Denali-style) at 0x32800000, data window at 0x32000000; XDMAC at 0x33000000                                                                                                                                                                                                            |
| 0x34000000 (16 MB)                                                                  | Normal, non-cacheable                               | Mapped; no use found                                                                                                                                                                                                                                                                                    |
| 0x36000000-0x38FFFFFF                                                               | Strongly-ordered                                    | SDHCI for the SD card at 0x36000000 (IRQ 0x60); SDHCI for WLAN SDIO at 0x37000000; USB 2.0 device at 0x38000000                                                                                                                                                                                         |
| 0x3A000000-0x3BFFFFFF                                                               | Strongly-ordered                                    | RELC register-list engine at 0x3A000000; HDMAC at 0x3B000000                                                                                                                                                                                                                                            |
| 0x3F000000                                                                          | Strongly-ordered                                    | System control (power/bus handshake at 0x3F000000, 0x3F000040)                                                                                                                                                                                                                                          |
| 0x40000000-0xBFFFFFFF                                                               | Normal                                              | DDR. 0x40200000-0x411FFFFF (B code and rodata) is mapped read-only. B .data is at 0x41200000, bss to 0x41438DE0, heap 0x41438DE0-0x414B8DE0, a further zero-initialised region 0x41700000-0x41EACA44. Image A's memory pools are at the top of DDR, 0xBFFA0000-0xBFFFFFFF.                              |
| 0x41600000-0x416FFFFF                                                               | Strongly-ordered at boot, then Normal non-cacheable | **Inter-core shared section**: release word 0x416FFFF0, a 119-entry shared-variable table, AdjustMemory calibration blocks (0x41660000/0x41663800), boot/build-info blocks (0x416A0000 A, 0x416A3000 B), console rings (0x416A0100, 0x416A3300, 0x416A4000) and the log ring (0x416B0000, 0x8100 bytes) |
| 0xC0000000 (256 MB)                                                                 | Normal, non-cacheable                               | Inside the PL310's DDR address-filter range (0x40000000-0xCFFFFFFF), so it is likely DRAM. No use was established.                                                                                                                                                                                      |
| 0xD0000000 (1 MB)                                                                   | Strongly-ordered                                    | System block: clocks 0xD0001000 (PLLs 1512/1188/1608 MHz), GPIO 0xD0002000, RTC 0xD0003000, power-on/wake sources 0xD0004000, AFE serial 0xD0005000, H.264 codec 0xD0010000-0xD003FFFF                                                                                                                  |
| 0xF8000000-0xF81FFFFF                                                               | Strongly-ordered                                    | MPCore private region at 0xF8100000; PL310 at 0xF8102000                                                                                                                                                                                                                                                |
| 0xFFE00000-0xFFFFFFFF                                                               | Strongly-ordered                                    | IPCU mailbox/semaphore at 0xFFF50000; XDMAC at 0xFFF51000; external interrupt unit at 0xFFF6F000. The boot ROM is presumably also here, but the image never references it.                                                                                                                              |

## How it boots, in one paragraph

A pre-loader outside this image (boot ROM or IPL) reads NAND block 0, which holds the logical-to-physical map that the updater writes. It LZ77-decompresses the image to 0x40000000 and starts both cores at **0x40200000**. Core 0 then:
- sets up the PL310 and SCU;
- turns on the MMU with the table copied to SRAM;
- runs armcc `__scatterload`;
- in `main` (0x4021AB98), initialises clocks, GPIO and the GIC distributor;
- writes 1 to **0x416FFFF0** and executes SEV;
- starts REALOS.

Core 1 waits in `wfe` until that word is 1, then jumps to image A at 0x40000000, which starts its own REALOS. Each kernel's root task runs the factory phases. Core 0 logs `System is started`, `BasicFactory is started`, `FileSystem is started`, `Service is initialized` and `RootFactory is started`; core 1 logs `System is started` and then `MAIN TASK.`.

The same sequence as a diagram (K-1 II addresses; on the KP the shared section is at 0x41300000 and B's reset vector 0x40300000, see [KP v1.31 differences](#kp-v131-differences)):

```mermaid
%%{init: {'theme': 'base', 'themeVariables': {'primaryTextColor': '#000000', 'textColor': '#000000', 'actorBkg': '#ffffff', 'actorBorder': '#000000', 'actorTextColor': '#000000', 'actorLineColor': '#555555', 'signalColor': '#000000', 'signalTextColor': '#000000', 'noteBkgColor': '#fff3c4', 'noteTextColor': '#000000', 'noteBorderColor': '#8a6d00', 'labelBoxBkgColor': '#ffffff', 'labelBoxBorderColor': '#000000', 'labelTextColor': '#000000', 'loopTextColor': '#000000', 'activationBkgColor': '#dbe9f7', 'activationBorderColor': '#000000', 'fontSize': '15px'}}}%%
sequenceDiagram
  participant PL as Pre-loader (boot ROM / IPL)
  participant B as CPU0, image B
  participant SH as Shared section 0x416xxxxx
  participant A as CPU1, image A
  rect rgb(255, 255, 255)
  Note over PL: reads NAND block 0 (the map),<br/>LZ77-decompresses the image to 0x40000000<br/>(inferred, not visible in this image)
  PL->>B: start at 0x40200000
  PL->>A: start at 0x40200000
  B->>SH: 0x416FFFF0 = 0
  Note over B: PL310 on, SCU left disabled,<br/>L1 table to SRAM 0x01000000, MMU on,<br/>__scatterload
  Note over A: same reset code<br/>minus PL310 and SCU, MMU on
  loop until 0x416FFFF0 reads 1
    A->>SH: wfe, read 0x416FFFF0
  end
  Note over B: main 0x4021AB98 - board ID,<br/>zero IPC area 0x41600000-0x41602FFF,<br/>clocks, GIC distributor, pins
  B->>SH: 0x416FFFF0 = 1, DSB
  B->>A: SEV
  Note over A: bx 0x40000000 (A_reset), __scatterload,<br/>main 0x400F4F10 (GIC CPU interface,<br/>IRQs to CPU1)
  Note over B: REALOS 0x4026822C, factory phases
  Note over A: REALOS 0x400E0FB8, factory phases
  A-->>SH: boot stage at 0x416A0000 advances<br/>(writer not traced)
  SH-->>B: B waits for stage 2 or more<br/>(WaitCpuCoreBasicFactoryStarted, 700 x 1 ms)
  B-->>SH: boot stage at 0x416A3000 advances<br/>(writer not traced)
  SH-->>A: A waits for stage 5 or more<br/>(WaitDspCoreRootFactoryStarted)
  end
```

## Other processors in the camera

| Processor                                                          | Firmware                                                                                     | Link                                                                                                                                                                                                                                                                                                                                                                                                                                                                                         |
|--------------------------------------------------------------------|----------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| Body sub-microcontroller ("cpu" in Pentax's naming; always on)     | 128 KB at offset 0x7E0200 of the update file (not in the decompressed image)                 | CpuCommunication link, owned by image B. CSIO on MFS ch2 (0x2C090020), framed `[cmd][seg][13][sum]`. The handshake is Mtos/Stom (GPIO 0xD000202C bit 6 / 0xD0002018 bit 3) plus Mshs/Sshs (0xD000202C bit 5 / 0xD000203C bit 0, the latter on EXIU ch 0x11 -> GIC 0xBD). It reports power-on info (0x58), version (0x4E) and switches (0x41): byte 0 bit 7 is the **card door**, and SD detect is in byte 1. If it is silent the door reads open and the firmware calls `TriggerShutDown(3)` |
| H.264 codec's embedded CPU ("RB_Cpu")                              | Microcode in image B rodata (0x40E4C460.., 0x40E70B9C..), apparently encrypted or compressed | Uploaded through 0xD0020010 (address) and 0xD0030000 (byte-swapped data); start-up polls 0xD0020000[1:0] == 3                                                                                                                                                                                                                                                                                                                                                                                |
| "Accelerator unit" PPU (an external chip: PPU_ISP / PDSP / SYSTEM) | Not embedded                                                                                 | SPI over MFS ch4 with HDMAC; the sensor data path is probably sensor -> PPU -> LVDS -> PRO                                                                                                                                                                                                                                                                                                                                                                                                   |
| Shake-reduction IC ("SRIC", own CPU and DSP)                       | Loaded at boot from the internal file `A:\kb597s.bin` (shipped in the update file's package at 0x800200) | Serial                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       |
| Marvell SD8801 WLAN                                                | Embedded in B at 0x40D7EEF7                                                                  | SDIO (SDHCI 0x37000000)                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |
| Lens CPU                                                           | Updated from a file (0x1C80 or 0x4080 bytes); none embedded                                  | Lens mount serial                                                                                                                                                                                                                                                                                                                                                                                                                                                                            |

## Where the colour and tone data meets the hardware

This is where the Custom Image colour and tone settings reach the hardware, from the pipeline section below:
- The still-image colour matrix (ROM Q13 matrices composed, then scaled by gain) is written to the B2Y colour-correction registers **CC1-CC5 at 0x200600A0-0x200600B0** as nine signed 12-bit coefficients.
- RGB->YCbCr goes to **YC1-YC5 at 0x20060840-0x20060850**.
- GammaService copies the tone curve built by `FUN_402320FC` into the B2Y gamma RAM: four 0x100-byte tables at **0x24123500-0x24123800** and four 0x400-byte tables at 0x24122400-0x24123000.
- ToneControlService writes the TGCTL/TCTBLCTL/TCYC/TCEP/GAMLV registers at 0x20060800-0x2006081C and a u16 table at 0x24120800.

The QEMU board's `mmio-log` option records exactly these writes.

---


## Boot flow and CPU cores (images A and B)

### Summary
- **CPU: a dual-core Arm Cortex-A5 MPCore, run as AMP.** The two cores do not share coherency: the SMP bit is off and the SCU is left disabled. Each core runs its own copy of Fujitsu REALOS. Core 0 runs image B, the main application. Core 1 runs image A, which handles body and mechanism control.
- The firmware never reads MIDR. The identification comes from two observations:
  1. ACTLR bits [14:13] (mask 0x6000) are cleared at reset, and SVC 0x14/0x15 toggle them. On the Cortex-A5 these bits are L1PCTL (L1 data prefetch control). On the Cortex-A9 they are reserved.
  2. The private-peripheral layout is the classic A5/A9 MPCore one, with an external PL310 L2 controller. This rules out the Cortex-A7, which has a GIC-400 and an integrated L2.
- The build paths say `D:/dev/KR712/KB551DC/System/M7M/...`, i.e. an SoC its SDK calls **M7M**. Reading that as Socionext Milbeaut M-7M is inference: neither "Milbeaut" nor "Socionext" appears in the binary. Wikipedia lists the M-7M generation as Cortex-A5 based.
- **No VFP or NEON.** CPACR and FPEXC are never written, and no real VFP or NEON instructions appear in either image. The code is armcc soft-float.
- **Pre-loader assumptions.** The pre-loader (boot ROM plus IPL, not part of this image) must already have initialised DDR. It must have decompressed the whole 22 MB image (A, B, the .data load image and the SRAM blobs) to 0x40000000 and cleaned it to DDR. It then sends **both** cores to 0x40000000+0x200000 = **0x40200000**.

### Core 0 (image B) boot path, in order
| #  | Address                              | Mode/ISA | What it does                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                           |
|----|--------------------------------------|----------|------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| 1  | 0x40200000 `B_reset`                 | ARM      | SCTLR &= ~(M,C,I); TLBIALL, BPIALL, ICIALLU; `bl 0x402194A8` (L1 D-cache **invalidate** by set/way, c7,c6,2, so no clean happens); MPIDR & 0xF                                                                                                                                                                                                                                                                                                                                                                                                                         |
| 2  | 0x40200038 (CPU0 only)               |          | `[0x416FFFF0]=0`; PL310 @0xF8102000: AUX(0x104) \|= 0x30400000 (I and D prefetch, shared override), bit0 cleared; TAG/DATA latency (0x108/0x10C) written back unchanged; PREFETCH(0xF60) \|= 0; POWER(0xF80) \|= 3; INV_WAY(0x77C)=0xFF, then **poll until 0** (8 ways); lockdown D0/I0 (0x900/0x904) \|= 0, **D1/I1 (0x908/0x90C) \|= 0xFF** (master 1 = CPU1 cannot allocate in L2); INT_CLR(0x220)=0x1FF, INT_MASK(0x214)=0x1FF; CTRL(0x100) \|= 1. SCU @0xF8100000: +0xC = 0xFFFFFFFF; CTRL \|= 0x60 (SCU/IC standby), **bit0 cleared, so the SCU stays disabled** |
| 3  | 0x4020010C (all cores)               |          | ACTLR &= ~0x6041 (FW, SMP, L1PCTL); DSB/ISB; copies 16 KB L1 table 0x40E48000 to SRAM 0x01000000; TTBR0=0x01000000, TTBCR=0, DACR=0x55555555; SCTLR \|= I(0x1000), **SW(0x400)**, C, M; clears A                                                                                                                                                                                                                                                                                                                                                                       |
| 4  | 0x40200190 (CPU0)                    |          | VBAR=0x01004000. Stacks: UND and ABT = 0x41296F30 (0x41295F30+0x1000), SVC=0x010047A0, FIQ=0x01004BE0, IRQ=0x01004BA0, SYS=0x010065A0. Ends in SYS mode with I and F masked; `b 0x402194A0`                                                                                                                                                                                                                                                                                                                                                                            |
| 5  | 0x402194A0                           | ARM      | `blx 0x40214A98`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       |
| 6  | 0x40214A98 `__scatterload`           | Thumb    | Table 0x40E8E2A4..0x40E8E324. Handlers: 0x40214ACC copy, 0x40214AE8 zero-init (table below)                                                                                                                                                                                                                                                                                                                                                                                                                                                                            |
| 7  | 0x4021948C `__rt_entry`              | Thumb    | `bl 0x402002A2` → `bl 0x40200240` → `blx 0x4021AB98` (main) → `bl 0x402002EC` (exit)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                   |
| 7a | 0x402002A2 `__user_setup_stackheap`  | Thumb    | `__user_libspace` 0x40200300 returns 0x412F8FA4; calls 0x4021AB4C `__user_initial_stackheap` = L1 clean (0x4021952C) + L2 clean-by-way (0x4021966C, 0x7BC, way mask 0x80 down to 0x01); heap 0x41438DE0..0x414B8DE0                                                                                                                                                                                                                                                                                                                                                    |
| 7b | 0x40200240 `__rt_lib_init`           | Thumb    | Library init; ends with 0x40214D18 and 0x40214B04 (C++ constructors: relative-offset table 0x40F3A440..0x40F3A6D8, 166 entries)                                                                                                                                                                                                                                                                                                                                                                                                                                        |
| 8  | **0x4021AB98 main**                  | ARM      | See the next table                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                     |
| 9  | 0x4021AC34 → 0x402196D8 → 0x40200204 | ARM      | 0x402196D8 sets kernel globals (0x41297210, 0x41211C10..2C); 0x40200204 runs `cps #0x12` (IRQ mode) and `b 0x4026822C`                                                                                                                                                                                                                                                                                                                                                                                                                                                 |
| 10 | **0x4026822C**                       | ARM      | REALOS kernel init/start. Validates the configuration table at 0x40D2027C..0x40D202AE (FUN_402681D0 is the config-error routine), then FUN_402EEBD8... Does not return                                                                                                                                                                                                                                                                                                                                                                                                 |

main (FUN_4021AB98), in order:
| Address        | Callee                                   | Effect                                                                                                                                                                                                                                                                    |
|----------------|------------------------------------------|---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| 0x4021AB9C     | FUN_4021952C                             | L1 D-cache clean by set/way                                                                                                                                                                                                                                               |
| 0x4021ABA0     | FUN_403A29B4                             | PL310 clean by way (0x7BC, one way at a time, polled), then CACHE_SYNC 0x730. Guarded by svc 7 and the inter-core HW semaphore (0x40683DA8 → FUN_4022C538)                                                                                                                |
| 0x4021ABAC     | 0x406038C4 → SRAM **0x010041DC**         | PL310 address filtering: END(0xC04)=0xD0000000, START(0xC00)=0x40000000\|1. Runs from SRAM                                                                                                                                                                                |
| 0x4021ABB0     | FUN_40396B64                             | Board/variant ID from GPIO 0xD0002024/0xD000202C (cached in 0x41211859). Value 10 selects alternate paths                                                                                                                                                                 |
| 0x4021ABB4     | FUN_4021975C                             | Zeroes the IPC area 0x41600000..0x41602FFF (0xC00 words) and 0x0120FC00 (64 words); [0x41600026]=board ID; 0x416A4000=0xA5; 0x41602020 \|= 0x20                                                                                                                           |
| 0x4021ABB8     | FUN_4021AA1C                             | 0xD0001xxx / 0xD0000xxx system registers, delays via the private timer (FUN_4021BE68/BE9C), **GIC distributor init** (FUN_4021A4C8 → FUN_40206902, then 66 IRQs enabled with target CPU0: 65 calls to 0x4021AA14 plus 0xDC by tail-call; the board ID picks 0xA6 or 0xAA) |
| 0x4021ABC8     | FUN_4021B278 (or FUN_4021ACD0 if ID==10) | Pin configuration tables 0xD0002000..0xD0002444                                                                                                                                                                                                                           |
| 0x4021ABD4     | FUN_40211652(0xDB,1)                     | GPV register 0x31000000 (dd_gpv.c)                                                                                                                                                                                                                                        |
| 0x4021ABD8     | svc 7; 0x3F000040 \|= 0x80; svc 6        |                                                                                                                                                                                                                                                                           |
| 0x4021ABF4     | FUN_4021AB70                             | FUN_4067F7B8, then FUN_40680364: MXIC 0x20010000 slave area 0 = {0x80000000, 0x40000000}, 0x20010080 \|= 1                                                                                                                                                                |
| 0x4021ABF8     | FUN_4095BA28                             | [0x4121432C]=0                                                                                                                                                                                                                                                            |
| **0x4021ABFC** |                                          | **`[0x416FFFF0]=1; DSB`** (core-1 release)                                                                                                                                                                                                                                |
| 0x4021AC10     | FUN_4021AC88(0x416FFFF0, 0x41604C22)     | Rewrites L1 entry 0x01000000+(0x416>>0)*4 = 0x01001058 for section 0x41600000: Strongly-Ordered/XN (0x41600C12) becomes Normal non-cacheable (TEX=4, CB=00, domain 1). Then DCCMVAC, PL310 CACHE_SYNC (0xF8102730), TLBIMVA, BPIALL                                       |
| 0x4021AC14     | `sev`                                    | Wakes core 1                                                                                                                                                                                                                                                              |
| 0x4021AC1C     | b 0x4021AC34                             | → RTOS start (step 9)                                                                                                                                                                                                                                                     |

### Core 1 (image A) boot path
| # | Address                                         | What it does                                                                                                                                                                                                                                                                                                                                                                                             |
|---|-------------------------------------------------|----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| 1 | 0x40200000..0x4020017C                          | Same reset code as core 0, minus the CPU0-only PL310/SCU block: invalidate, ACTLR, copies the L1 table to 0x01000000 (again), MMU/caches on                                                                                                                                                                                                                                                              |
| 2 | 0x402001D4                                      | Loop `wfe; ldr [0x416FFFF0]; until ==1`. Then TLBIMVA, BPIALL, DSB, ISB; `bx 0x40000000`                                                                                                                                                                                                                                                                                                                 |
| 3 | 0x40000000 `A_reset`                            | VBAR=0x01007000. Stacks: UND and ABT = 0x40189070, SVC=0x01007780, FIQ=0x01007BC0, IRQ=0x01007B80, SYS=0x01009580. No MMU code of its own (it inherits B's)                                                                                                                                                                                                                                              |
| 4 | 0x40000064 → `__scatterload` 0x4000006C (Thumb) | Table 0x401187C4..0x40118824, handlers 0x400000A0 copy / 0x400000BC zero                                                                                                                                                                                                                                                                                                                                 |
| 5 | 0x4000019E `__rt_entry`                         | 0x400F3DD8 stackheap (0x400F4EEC: L1 clean + L2 clean-by-way 0x400F5104; heap 0x40189E60..0x401A9E60) → 0x40000168 rt_lib_init → **0x400F4F10 main** → 0x400F3F7C exit                                                                                                                                                                                                                                   |
| 6 | 0x400F4F10 main                                 | FUN_400F4FC4 (L1 clean) → FUN_400F4DA8: its own GIC banked registers and CPU interface (0x400E6E02, 0x400E6DB8), then IRQs 0x1B, 0x1D, 0x1E, 0x32, 0x3D, 0x5D, 0x5F, 0x81, 0x82, 0x85, 0x99, 0xBC, 0xC8, 0xD0 enabled with **target 2 (CPU1)**; IRQ 0xD1 gets pending cleared (0xF8101198), priority 0xF0, target 2, enable (0xF8101118) → FUN_400D8398 (empty) → 0x40000044 (`cps #0x12; b 0x400E0FB8`) |
| 7 | **0x400E0FB8**                                  | REALOS kernel init/start for image A (same structure as B's 0x4026822C; config table at 0x40113670...)                                                                                                                                                                                                                                                                                                   |

### Scatter tables
| Image | Load       | Exec                    | Size           | Kind                                           |
|-------|------------|-------------------------|----------------|------------------------------------------------|
| A     | 0x40180C20 | **0x01007000**          | 0x574          | copy (vectors and handlers)                    |
| A     | 0x40181194 | 0x01009F80              | 0x38           | copy (short ASCII table "AEFI2K2MNOS2TU2W...") |
| A     | –          | 0x40180C1C              | 0x923C         | zero (bss)                                     |
| A     | –          | 0x01007574              | 0x200C         | zero (SRAM stacks)                             |
| A     | –          | 0x41660000 / 0x41663800 | 0x2CD0 / 0x210 | zero (**same shared ranges B also zeroes**)    |
| B     | 0x41000000 | 0x41200000              | 0x145D8        | copy (.data)                                   |
| B     | 0x410145E0 | **0x01004000**          | 0x594          | copy (vectors and handlers)                    |
| B     | –          | 0x412145D8              | 0x224808       | zero (bss)                                     |
| B     | –          | 0x01004594              | 0x200C         | zero (SRAM stacks)                             |
| B     | –          | 0x01009FC0              | 0x50           | zero                                           |
| B     | –          | 0x41660000 / 0x41663800 | 0x2CD0 / 0x210 | zero                                           |
| B     | –          | 0x41700000              | 0x7ACA44       | zero                                           |

### SRAM exception vector tables
Both tables use the form `ldr pc,[pc,#0x18]`, followed by a literal table.
| Vector         | B (VBAR 0x01004000)                  | A (VBAR 0x01007000)    |
|----------------|--------------------------------------|------------------------|
| Reset          | 0x40200000                           | 0x40000000             |
| Undef          | 0x01004138 (code 4)                  | 0x01007138 (code 4)    |
| SVC            | 0x01004200                           | 0x010071E0             |
| Prefetch abort | 0x01004144 (code 0xC)                | 0x01007144 (code 0xC)  |
| Data abort     | 0x01004150 (code 0x10)               | 0x01007150 (code 0x10) |
| (reserved)     | nop                                  | nop                    |
| IRQ            | 0x01004040                           | 0x01007040             |
| FIQ            | 0x01004134 `subs pc,lr,#4` (ignored) | 0x01007134 (ignored)   |

**IRQ handler (same in both images).**
1. Increments a nesting byte: B 0x4133A022 / A 0x40189E52. The "first-entry" flag is B 0x4133A021 / A 0x40189E51.
2. Saves SPSR and reads GICC_IAR **0xF810010C**; ID = IAR & 0x3FF.
3. If ID ≤ 0xDF, it looks up the handler table (B **0x41211880**, A **0x40180728**; 224 words). If the entry is non-zero it switches to SYS mode, moves to the first-level IRQ stack (B 0x010065A0, A 0x01009580) only when not nested, enables IRQs and calls the handler.
4. Writes GICC_EOIR **0xF8100110**. A spurious ID (0x3FF) skips the EOI.
5. On the outermost exit with the flag set, it jumps to the REALOS delayed dispatcher: B 0x0100458C → **0x4067A7A8**, A 0x01007564 → **0x400F5B38**.

**Abort/undef common path** (B 0x01004168, A 0x01007168). It pushes r0-r14, SPSR, DFSR, IFSR, DFAR and IFAR, switches through SYS and ABT modes, and jumps to the common handler: B **0x4049D6A8**, which calls the hook at [0x41211878] and then spins; A **0x400D811C**, hook at [0x40180720].

**SVC handler (identical in both images).** It takes the SVC number from `[lr-4]&0xFFFFFF` (ARM) or `[lr-2]&0xFF` (Thumb), then subtracts 6.
- svc 0-5 go to REALOS: B 0x0100457C → **0x4067A728** (table 0x4067A740); A 0x0100755C → **0x400F5AB8**.
- svc ≥ 0x16 go to the common exception path with code 8.
- svc 6..0x15 are a custom table:

| SVC  | B address  | Function                                       |
|------|------------|------------------------------------------------|
| 6    | 0x01004270 | Restore the I bit from r0 (`unlock`)           |
| 7    | 0x0100428C | Disable IRQ; return the old PSR in r0 (`lock`) |
| 8    | 0x010042A4 | L1 D invalidate all (set/way)                  |
| 9    | 0x01004334 | L1 D clean all                                 |
| 0xA  | 0x010043C4 | L1 D clean+invalidate all                      |
| 0xB  | 0x01004454 | D invalidate range (r0, r1), 32-byte lines     |
| 0xC  | 0x0100447C | D clean range                                  |
| 0xD  | 0x010044A4 | D clean+invalidate range                       |
| 0xE  | 0x010044CC | DSB+DMB                                        |
| 0xF  | 0x010044DC | Return MPIDR & 3 (CPU number)                  |
| 0x10 | 0x010044F0 | Return TTBR0                                   |
| 0x11 | 0x01004500 | SCTLR &= ~(M\|C)                               |
| 0x12 | 0x0100451C | SCTLR \|= (M\|C)                               |
| 0x13 | 0x01004538 | VBAR = caller r0                               |
| 0x14 | 0x0100454C | ACTLR &= ~0x6000 (L1PCTL off)                  |
| 0x15 | 0x01004564 | ACTLR \|= 0x6000                               |

Image A has the same table, shifted: SVC entry at 0x010071E0, entries from 0x01007250 up to 0x01007544. B's blob also holds SRAM-resident helpers, e.g. 0x010041DC (PL310 address filter).

### Inter-core mechanisms
- **Release flag 0x416FFFF0.** It sits in the 0x41600000 1 MB section, which is Strongly-Ordered at boot. The only code references are B_reset 0x40200040 (writes 0), B_reset 0x402001E0 (core-1 poll) and main 0x4021AC04 (writes 1). The literal 0x416FFFF0 occurs only in the pools at 0x4020020C and 0x4021AC7C. Ghidra xrefs agree.
- **HW semaphore block 0xFFF50000.** Channel registers are at 0xFFF50100 + n·0x80, and the status bits are at 0xFFF50900 (bit n = taken). The global lock uses channel 2 (0xFFF50200, status bit 2). B acquires with ID **0x4000** (0x402460C4, via FUN_4022C538 = svc 7 + lock) and releases at 0x402460F0 (write 0 + SEV). A uses ID **0x8000** (0x400D8364 lock, 0x400D8298 release). Acquiring means: wait until the status bit is clear, write the ID, and read it back equal; otherwise WFE and retry.
- **LDREX/STREX spinlocks** with WFE/SEV: B lock 0x402462D0 / unlock 0x402462F0; A 0x400F4048 / 0x400F4068. Ghidra finds no static callers.
- GIC IRQ 0xD1 (209) is enabled for CPU1 only. Its role is not established. The inter-core doorbells are IPCU lines (IRQ 0x30/0x32 and 0x3C/0x3D, see the IPC section), not this ID.

### Number of cores: two
- MPIDR is tested only for ==0. Every non-zero core goes to image A, so cores 2 and 3 would collide.
- The GIC target argument is range-checked to -1..3 (2-bit CPU mask) in FUN_40206A80 and FUN_400F4EE4.
- PL310 lockdown is programmed for masters 0 and 1 only.
- The SCU CONFIG register (+0x4) and CPU power status (+0x8) are never read. There is no loop over a CPU count.

### Memory and the pre-loader contract
- **What the pre-loader must have done.**
  - Initialised DDR, clocks and PLLs. None of this happens before main, and main touches only 0xD000xxxx, 0x31000000, 0x3F000040 and the MXIC.
  - Placed the decompressed image at 0x40000000..0x415FFFFF and **cleaned it to memory**: the reset code invalidates L1 without cleaning and invalidates all L2 ways.
  - Left L2 disabled, because AUX is written before CTRL is enabled.
  - Entered at 0x40200000 on both cores, or held core 1 and sent it there later. The image has no code that powers up or redirects core 1.
  - Left SRAM 0x01000000..0x0100A010 free.
- Nothing in the image references the boot ROM. 0xFFE00000 (2 MB, device) is only mapped; the 0xFFE00000/0xFFE00001 literals found are halves of double constants.

### Firmware at rest and the update path
**Storage.** The firmware lives on **raw NAND**, behind a Denali/Cadence-style controller. Registers are at **0x32800000** (INTR_STATUS0 0x410, with bit 13 RST_COMP and bit 3 TIMEOUT; DMA_ENABLE 0x700; DMA_INTR 0x720; timing registers 0x130 ACC_CLKS, 0x1F0/0x200 RDWR_EN_LO/HI, 0x210 MAX_RD_DELAY). Indexed data access goes through 0x32000000 (+0 = MODE_10 address 0x08000000\|x, +0x10 = data); see FUN_4054955C, FUN_405495C4 and FUN_405496B4. Error strings say "MWNF : Nand Flash Controller ...". The FAT partitions on NAND are drives A, B, E and J; the SD card is drive C.

**Update file.** C:\FWDC240B.BIN (string 0x40AD3C98). Alternative factory files: KB597.BIN, KB597CPU.BIN, KB597B.BIN, KB597FLD.BIN, KB597FLL.BIN and KBCHG.BIN (0x40AD3C4D..). The service is FirmwareUpdateService (0x40514xxx..0x40517xxx).

File layout:
- A 0x200-byte header. Validity marks are at the header's 0x1F8/0x1FC (version·0x10001, 0xA55A5AA5); "compressed" flags are at 0x1F4/0x1F6.
- An LZ77 stream from 0x200 (ends at 0x678CEA in v2.51).
- The sub-microcontroller ("cpu") firmware at file offset 0x7E0200, size 0x20000. FUN_4051644C copies it; it is sent to the MCU over m_pcCpuCom ("cpu fwup blockdata com err").
- The **drive resource package** at file offset 0x800200 (FUN_4051450C: header + u16[0x48] + u16[0x4A]·0x10000). It holds every file of NAND drive A: (`Icon\Icon.bin`, `Jpeg\*.jpg`, fonts `RT\*`, `LE\*`, `Sound\*.bin`, `cmd_dc.txt`, `cmd_cc.txt` and the SRIC firmware `KB597s.bin`) plus initial B: and E: files. Layout: u32 count, then from +0x10 entries of {char name[24]; u32 off (from 0x800200); u32 size}. File sizes match the firmware's own buffers (RT_CN_S 0x1AA4C4, LE_Latin 0x5130). `prime-iv/firmware/respkg.py` extracts it.

**How the main ("dsp") firmware is flashed** (FUN_40514E08 → FUN_40514C98 → FUN_40514BB4):
- The *still-compressed* stream (file+0x200) is copied 128 KB (0x10000 halfwords) at a time.
- It is written to NAND physical blocks 1..0xBE until 128 good blocks (16 MB) are written, each with erase/program/verify. Bad blocks are skipped.
- The logical→physical map (128 u16) goes to 0x4124A7B8, and a 4-entry map for logical blocks 0x3C..0x3F goes to 0x41201A58.
- FUN_40898674 then writes these into **block 0**: 0x46 words of parameters (from header+0xC0 when present) at offset 0, the 4-entry map at +0x800 and the 128-entry map at +0x1000.
- The whole sequence is retried up to 3 times (DAT_40AD3CD8=3). The camera then says "Good-bye" and powers off (FUN_40514354).
- So the IPL/boot ROM most likely reads block 0, follows the map, and LZ-decompresses to 0x40000000. That last step is not visible in this image.

No "REBUILD F/W" string exists. B also contains an unused-looking legacy helper, FUN_404A9CF0 (I-cache, MMU and D-cache off, ARMv5 MPU c6 registers cleared; jump at 0x404A9D4C `msr cpsr_c,#0xdf; bx r0`), with a twin at A 0x400F6070. Neither has static callers.


## RTOS: SOFTUNE REALOS/ARM (uITRON 4.0 API), one copy per image

Each image links its **own complete copy** of REALOS. Image B runs on CPU0 and image A on CPU1. The kernels are independent, there is no SMP, and they talk only through shared memory at 0x416xxxxx and the IPCU mailbox at 0xFFF50000. Service-call function codes (TFN) and error codes follow **uITRON 4.0**: sta_tsk passes TFN -0x09, ext_tsk -0x0A, and E_ID/E_OBJ/E_NOEXS are -18/-41/-42. The configuration also has uITRON-4 object types (mutex, data queue, message buffer, cyclic, alarm). Tasks run in **ARM USR mode**. Kernel scheduling and dispatch run in IRQ mode with I and F masked.

### 1. Kernel location and key symbols

| Item                                                     | Image A (CPU1)                                                         | Image B (CPU0)                                               |
|----------------------------------------------------------|------------------------------------------------------------------------|--------------------------------------------------------------|------------|
| Banner string                                            | 0x400F58F0                                                             | 0x4067A560                                                   |
| Assembly kernel core (follows banner)                    | 0x400F594C-0x400F5DDC                                                  | 0x4067A5BC-0x4067AA4C                                        |
| C service calls                                          | contiguous, 0x400E0000-0x400E9700                                      | scattered, 0x4021B8CC-0x409F5340 (see 4)                     |
| Kernel init / start (never returns)                      | 0x400E0FB8 (via 0x40000044: `cps #0x12; b`)                            | 0x4026822C (via 0x40200204)                                  |
| Caller of kernel start                                   | 0x4000019E -> 0x400F4F10 -> (GIC 0x400F4DA8, 0x400D8398) -> 0x40000044 | main 0x4021AB98 (releases CPU1, then kernel)                 |
| Empty trace hooks (enter/exit, `bx lr`; exit returns r2) | 0x400E8408-0x400E8424                                                  | 0x4067A530-0x4067A558                                        |
| Context-switch hook (empty)                              | 0x400E8428                                                             | 0x4067A550                                                   |
| Task-entry trampoline `blx r1; b ext_tsk`                | 0x400F594C                                                             | 0x4067A5BC                                                   |
| ext_tsk                                                  | 0x400E68D8                                                             | 0x4021CE24                                                   |
| Interrupt disable (SVC 4 from USR, else CPSR             | = 0xC0)                                                                | 0x400F5954                                                   | 0x4067A5C4 |
| Interrupt enable (SVC 3 / CPSR &= 0x3F)                  | 0x400F5988                                                             | 0x4067A5F8                                                   |
| Request dispatch (SVC 0 if in USR)                       | 0x400F59F0                                                             | 0x4067A660                                                   |
| Build initial task frame                                 | 0x400F5A08                                                             | 0x4067A678                                                   |
| Kernel SVC entry (`ldr r2,[lr,#-4]`, ARM only, imm 0-5)  | 0x400F5AB8, table 0x400F5AD0                                           | 0x4067A728, table 0x4067A740                                 |
| Delayed dispatch on IRQ exit                             | 0x400F5B38                                                             | 0x4067A7A8                                                   |
| Scheduler (bitmap scan + context switch)                 | 0x400F5C10-0x400F5D54                                                  | same offsets, +0x584C70                                      |
| Idle task (static task 0)                                | 0x400E1EE4: loop `svc #5`                                              | 0x40269158: loop `svc #5`                                    |
| SVC 5 target = idle hook                                 | 0x400F5B08 -> 0x400D8160 `wfi`                                         | 0x4067A778 -> 0x4041C680 `wfi`                               |
| isig_tim (kernel tick)                                   | 0x400E5B3C                                                             | 0x4021CC44                                                   |
| Fault handler (Undef/PAbt/DAbt)                          | 0x400D811C                                                             | 0x4049D6A8: calls hook *(0x41211878) if non-zero, then `b .` |

**Kernel SVC 0-5** (table at 0x4067A740 in B; A is the same):

| SVC | Function                           | Address in B |
|-----|------------------------------------|--------------|
| 0   | dispatch from task                 | 0x4067A828   |
| 1   | start first task                   | 0x4067A7E0   |
| 2   | return from task-exception routine | 0x4067A9D8   |
| 3   | enable interrupts in SPSR          | 0x4067A758   |
| 4   | disable interrupts in SPSR         | 0x4067A768   |
| 5   | idle / WFI                         | 0x4067A778   |

**Privileged helper SVCs 6-21** are handled in the SRAM vector code. Handler tables: A 0x01007210 (load 0x40180E30), B 0x01004230 (load 0x41014810).

| SVC | Function                                       |
|-----|------------------------------------------------|----------|
| 6   | restore SPSR I bit from r0                     |
| 7   | mask I bit in SPSR, return old SPSR            |
| 8   | invalidate D-cache, all (set/way)              |
| 9   | clean D-cache, all                             |
| 10  | clean and invalidate D-cache, all              |
| 11  | invalidate D range (r0 = address, r1 = length) |
| 12  | clean D range                                  |
| 13  | clean and invalidate D range                   |
| 14  | DSB + DMB                                      |
| 15  | MPIDR & 3 (CPU id)                             |
| 16  | read TTBR0                                     |
| 17  | SCTLR &= ~5 (MMU and D-cache off)              |
| 18  | SCTLR                                          | = 5      |
| 19  | write VBAR                                     |
| 20  | ACTLR &= ~0x6000                               |
| 21  | ACTLR                                          | = 0x6000 |

B also has 0x010041DC, which programs the PL310 address filter (0xF8102C00/0xC04). main calls it with (0x40000000, 0xD0000000).

**Kernel data:**

| Variable                                                    | A              | B              |
|-------------------------------------------------------------|----------------|----------------|
| IRQ nest count (u8)                                         | 0x40189E52     | 0x4133A022     |
| Dispatch-pending flag (u8)                                  | 0x40189E51     | 0x4133A021     |
| Kernel running / dispatch enabled (u8)                      | 0x40189E50     | 0x4133A020     |
| Saved IRQ-mode SP                                           | 0x40189E54     | 0x4133A024     |
| Current task id (u16)                                       | 0x40180BD4     | 0x41211DAC     |
| Ready bitmap, top word                                      | 0x40180BD8     | 0x41211DB0     |
| Ready bitmap, words                                         | 0x40180BDC     | 0x41211DB4     |
| Ready-queue heads/tails (u16 pairs per priority)            | 0x401891E0     | 0x4129C9E0     |
| Saved context SP per task                                   | 0x401893FC[id] | 0x4129F280[id] |
| TCB = base + 0x44*id                                        | 0x40189264     | 0x4129CA64     |
| Task-exception state (u8: 0 enabled, 1 running, 3 disabled) | 0x40180BFC[id] | 0x412A232C[id] |
| System time (u64)                                           | 0x40180BE8     | 0x41211DC0     |
| Timeout queue head (u16)                                    | 0x40180BF0     | 0x41211DC8     |
| Cyclic/alarm list head                                      | 0x40180BF4     | 0x41211DCC     |
| loc_cpu nesting counter                                     | -              | 0x41211DD4     |

TCB fields seen:

| Offset | Meaning                                       |
|--------|-----------------------------------------------|
| +0x00  | u16, 0xFFFE = not created                     |
| +0x1E  | u8 state (0x10 DORMANT, 2 READY, 8 SUSPENDED) |
| +0x1F  | u8                                            |
| +0x2C  | u16 activation/wakeup count                   |
| +0x34  | timeout ticks                                 |
| +0x38  | texrtn                                        |
| +0x3C  | pending texptn                                |
| +0x40  | exinf                                         |

**Context frame** (built at 0x4067A678) holds r0-r12, the SVC trampoline, sp/lr, task CPSR = **0x10 (USR)** and kernel CPSR = 0xD2. It has no VFP state. I found no VFP instructions (vpush, vmsr fpexc or VFP data-processing) anywhere in B's ARM code at 0x40220000-0x409FFFFF, so the build is very likely soft-float.

**Scheduler.** The scheduler walks a 2-level bitmap MSB-first: the group index comes from the top word and the bit from word[group], so priority = 32*group + bit. It reads the head task id of that priority. If the id differs from curtsk, it calls the hook, stores the SP in ctx[old] and loads ctx[new]. Before returning, if the new task's exception state is 0, it pushes a frame that runs the task-exception routine (0x400E0758 / B equivalent) and then SVC 2. It returns with `ldm {sp}^ / ldm {lr}^ / subs pc,lr,#4`.

### 2. Kernel configuration tables (configurator output)

Both images use the same layout; only the base differs. A's config starts at 0x40113610. B's task table starts at 0x40D200CC and its counts at 0x40D2027C.

| Field                                                                                                                     | A address  | B address  |
|---------------------------------------------------------------------------------------------------------------------------|------------|------------|
| Static task table (stride 0x1C: s16 id, then T_CTSK {tskatr, exinf, task, itskpri, stksz, stk}); entry 0 is the idle task | 0x40113610 | 0x40D200CC |
| Max counts (s16 ×12: TMAX_TPRI, tsk, sem, flg, dtq, mbx, mtx, mbf, mpf, mpl, cyc, alm)                                    | 0x40113670 | 0x40D2027C |
| Static counts (s16 ×12: tsk, inh, sem, flg, dtq, mbx, mtx, mbf, mpf, mpl, cyc, alm), then n_ini, n_errhook                | 0x40113688 | 0x40D20294 |
| Static object table pointers (inh, sem, flg, ...), then ini table, errhook table                                          | 0x401136A4 | 0x40D202B0 |
| cre_xxx function pointers (tsk, inh, sem, ...)                                                                            | 0x401136D8 | 0x40D202E4 |

Init validates each field. Negative values call 0x400E0F5C/0x402681D0 with mask 1, 2, 4 ... 0x4000, and the idle stack must be ≥0x54 bytes and 4-aligned. Control blocks are set to 0xFFFE ("not created"); cyclic and alarm blocks are set to 0. Every static object is created through its cre_ function. A failed creation calls the error hook (2, ercd, id, exinf) and the kernel then hangs.

| Object                                                  | CB stride | A max/static                         | B max/static                         |
|---------------------------------------------------------|-----------|--------------------------------------|--------------------------------------|
| TMAX_TPRI                                               | -         | 32                                   | 32 (idle task priority 33)           |
| Tasks                                                   | 0x44      | 5 / 1                                | **150** / 13                         |
| Interrupt handlers (DEF_INH)                            | -         | - / 0                                | - / 0                                |
| Semaphores                                              | 10        | 10 / 0                               | 120 / 15                             |
| Event flags                                             | 0xC       | 20 / 2                               | 255 / 6                              |
| Data queues                                             | 0x1C      | 0 / 0                                | 0 / 0                                |
| Mailboxes                                               | 0x10      | 0 / 0                                | 80 / 3                               |
| Mutexes (T_C = {u16 atr=2 (TA_INHERIT), u16 ceilpri=1}) | 0x10      | 15 / 3                               | 180 / 3                              |
| Message buffers                                         | 0x24      | 0 / 0                                | 5 / 5                                |
| Fixed memory pools                                      | 0x18      | 0 / 0                                | 5 / 2                                |
| Variable memory pools                                   | 0x20      | 5 / 0                                | 15 / 1                               |
| Cyclic handlers                                         | 0x1C      | 5 / 0                                | 50 / 11                              |
| Alarm handlers                                          | 0x18      | 5 / 0                                | 50 / 0                               |
| ATT_INI routine                                         | -         | 0x400D8254 -> 0x400D81B8 (tick init) | 0x4041C774 -> 0x4041C6D8 (tick init) |
| Error hook                                              | -         | 0x400D8258 (`b .`)                   | 0x4041C778 (`b .`)                   |

Static tasks:

| Image | id | Entry      | Priority | Stack size | Stack      | Note                                |
|-------|----|------------|----------|------------|------------|-------------------------------------|
| A     | 0  | 0x400E1EE4 | 33       | 0x100      | 0x401A9E60 | idle                                |
| A     | 1  | 0x40021000 | 1        | 0x2000     | 0x401A9F60 | TA_ACT (atr 2), root/boot task      |
| B     | 0  | 0x40269158 | 33       | 0x100      | 0x414B8DE0 | idle                                |
| B     | 1  | 0x409DDB20 | 1        | 0x2000     | 0x414B8EE0 | TA_ACT, root/boot task              |
| B     | 2  | 0x409F73B4 | 18       | 0x200      |            | Marvell WLAN event task ("MrvlEvt") |
| B     | 3  | 0x409F7868 | 18       | 0x400      |            |                                     |
| B     | 4  | 0x40424088 | 18       | 0x2000     |            | "SDIO_Ctrl_Task"                    |
| B     | 5  | 0x404243B8 | 18       | 0x800      |            |                                     |
| B     | 6  | 0x40398F1C | 19       | 0x400      |            |                                     |
| B     | 7  | 0x40398E78 | 19       | 0x800      |            |                                     |
| B     | 8  | 0x40398EA8 | 20       | 0x200      |            |                                     |
| B     | 9  | 0x409F7754 | 20       | 0x800      |            |                                     |
| B     | 10 | 0x40352028 | 21       | 0x400      |            |                                     |
| B     | 11 | 0x409EB254 | 23       | 0x1000     |            |                                     |
| B     | 12 | 0x409EB594 | 24       | 0x1000     |            |                                     |
| B     | 13 | 0x409EB540 | 25       | 0x1000     |            | ends at 0x414C26E0                  |

B's tasks 2-13 have atr 0: they are not auto-started, and stacks are contiguous from 0x414BAEE0. Tasks 2-13 and B's static mailbox, message buffer and memory pool objects appear to belong to the Marvell iTRON WLAN driver (strings in tasks 2 and 4).

B's 11 static cyclic handlers:
- 1-10: handler 0x4049F564, exinf 1-10, cyctim 10 / cycphs 10.
- 11: handler 0x4049F440, cyctim 60000.

### 3. System tick

The tick is the **Cortex-A9/A5 MPCore private watchdog in timer mode** at 0xF8100620, banked per core, on PPI **ID 30**. Each core runs its own tick.

**Init** (ATT_INI; A 0x400D81B8, B 0x4041C6D8):
- WDT_LOAD (0xF8100620) = 0x18893 (100499).
- WDT_CTRL (0xF8100628): |= 2 (auto-reload), |= 4 (IRQ enable), &= ~8 (timer mode, not watchdog), prescaler (bits 15:8) = 0, |= 1 (enable).

**ISR** (A 0x400D8204, B 0x4041C724):
- WDT_INTSTAT (0xF810062C) |= 1.
- If profiling is on (0x41211C00 == 1), increments a per-task tick counter at 0x41296F30[get_tid].
- Tail-calls isig_tim, which does systime++, then the timeout queue, then the cyclic/alarm list.

**IRQ binding.** The handler table entry for ID 30 branches straight to the ISR (B 0x40219878 -> 0x4041C724; A 0x400F4118 -> 0x400D8204). ID 30 is enabled at priority **0x08**, the highest priority used. B targets 1 (CPU0) and A targets 2 (CPU1).

**Period.** The period is 100500 PERIPHCLK cycles. Boot delays use the private timer (0xF8100600) as a one-shot busy-wait: 0x4021BE68 loads the counter and 0x4021BE9C polls it to 0 and then stops it. Those delays use counts 0x5E4 and 0x2741. A 100.5 MHz PERIPHCLK fits all three numbers (15 µs, 100 µs, 1 ms), so **the tick is likely 1 ms** (cyclic period 60000 = 60 s). The PPI 29 private timer and PPI 27 global timer are wrapped by TimerDriverFactory 0x409D5A14 for application use. TimerDriverFactory also maps the SoC reload timers at 0x2C011000 + n*0x10 (n = 0-7) to IRQ 128-135.

### 4. Service-call addresses (named from the TFN passed to the trace hooks)

| Image | Service calls                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              |
|-------|------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| A     | cre_tsk 0x400E6698, acre_tsk 0x400E6270, sta_tsk 0x400E6CF0, ext_tsk 0x400E68D8, del_tsk 0x400E6808, chg_pri 0x400E6404, ter_tsk 0x400E95E4, sus_tsk 0x400E9484, slp_tsk 0x400E5368, tslp_tsk 0x400E5438, wup_tsk 0x400E5590, dly_tsk 0x400E5188, get_tid 0x400E4DD8, loc_cpu 0x400E4E1C, unl_cpu 0x400E5040, cre_sem 0x400E37DC, wai_sem 0x400E4BE8, sig_sem 0x400E41B0, cre_flg 0x400E372C, set_flg 0x400E4014, wai_flg 0x400E4A18, snd_mbx 0x400E42E0, rcv_mbx 0x400E3CD0, cre_mtx 0x400E2114, tloc_mtx 0x400E23FC, unl_mtx 0x400E2648, get_mpf 0x400E277C, get_mpl 0x400E2EA4, cre_cyc 0x400E58B0, sta_cyc 0x400E601C, set_tim 0x400E5EF4, get_tim 0x400E5AF0, ref_cfg 0x400E0A10; 79 in total, listed in `prime-iv/firmware/notes/svc_A.txt`                                                                                                                                                                                                                                                                                                                   |
| B     | cre_tsk 0x4021BCF8, acre_tsk 0x4022CE6C, sta_tsk 0x4035652C, ext_tsk 0x4021CE24, ter_tsk 0x4021C704, sus_tsk 0x4021C5A4, rsm_tsk 0x403D1A54, chg_pri 0x4022D000, slp_tsk 0x4031184C, tslp_tsk 0x4022CD14, wup_tsk 0x403563EC, dly_tsk 0x403D196C, get_tid 0x4021CB60, loc_cpu 0x4021CBA4, unl_cpu 0x4021CBE0, dis_dsp 0x40398B98, ena_dsp 0x40398BF8, cre_sem 0x40253810, wai_sem 0x4041D2A8, twai_sem 0x40279284, sig_sem 0x403D1768, cre_flg 0x4021BBFC, set_flg 0x403D15CC, clr_flg 0x402C0300, wai_flg 0x40311678, twai_flg 0x40273304, cre_mbx 0x40255510, snd_mbx 0x4041D0F0, rcv_mbx 0x4022C9D8, trcv_mbx 0x40356234, cre_mtx 0x4021B9C8, tloc_mtx 0x402204DC, unl_mtx 0x40220728, cre_mbf 0x409F50E0, psnd_mbf 0x4039880C, trcv_mbf 0x40398994, cre_mpf 0x409F520C, get_mpf 0x4022C56C, cre_mpl 0x409F5340, get_mpl 0x4022C6AC, rel_mpl 0x403D11D4, cre_cyc 0x40265214, sta_cyc 0x402EF10C, acre_alm 0x4025568C, set_tim 0x4021BCAC, get_tim 0x403D1B48, ref_sys 0x4022CB20, ref_cfg 0x403D0F88; 91 in total, listed in `prime-iv/firmware/notes/svc_B.txt` |

Both images also contain an unknown REALOS extension with TFN -0xE8: A 0x400E93D8, B 0x4021C4F8.

### 5. Exceptions, interrupt entry and exit

**Vectors.** Vectors are copied to SRAM at boot: A copies from load 0x40180C20 to VBAR 0x01007000, and B from 0x410145E0 to VBAR 0x01004000. Reset points to the image start, and FIQ just does `subs pc,lr,#4` (FIQ unused). Undef, PAbt and DAbt save r0-r12/lr, SPSR, DFSR/IFSR/DFAR/IFAR (CP15 c5/c6) and jump to the fault handler with code 4, 0xC or 0x10.

**IRQ entry** (A 0x01007040, B 0x01004040):
1. Increments the nest counter. On the first level it clears the dispatch-pending flag.
2. Reads **GICC_IAR (0xF810010C)**.
3. If ID ≤ 0xDF, loads the handler from the table (A 0x40180728, B 0x41211880; B's is initialised from .data at 0x41011880). ID 0x3FF is spurious and skips the EOI. IDs 0xE0-0x3FE are EOI'd without a handler.
4. Switches to SYS mode. On the first nesting level it switches SP to the interrupt stack (A 0x01009580, B 0x010065A0).
5. Re-enables IRQs (`cpsie i`), so nesting is limited by GIC priority, and calls the handler with no arguments.
6. Writes **GICC_EOIR (0xF8100110)**.
7. Decrements the nest counter. If it reaches 0 and a dispatch is pending, jumps to the delayed dispatcher.

**Handler table contents** (identical layout in A and B):

| IDs                                                             | Handler                                                                                                                                                                                                                                                                           |
|-----------------------------------------------------------------|-----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| 0-26, 28, 31, 39-47                                             | `bx lr`                                                                                                                                                                                                                                                                           |
| 32-38, 73, 82, 85, 87, 89, 91, 104, 107, 112-117, 122, 127, 223 | NULL (EOI only)                                                                                                                                                                                                                                                                   |
| 30                                                              | tick ISR                                                                                                                                                                                                                                                                          |
| B 60 / A 61                                                     | IPCU mailbox: 0x4049D598(0xC) / 0x400D7F50(0xD)                                                                                                                                                                                                                                   |
| 206 / 207                                                       | UART ch5 RX/TX ISRs (B Thumb 0x40201279 / 0x4020122D)                                                                                                                                                                                                                             |
| B 99, 100, 101, 105                                             | direct                                                                                                                                                                                                                                                                            |
| all other IDs                                                   | stub (B 0x4021984C...) calling `CInterruptServer::IntHandler` (B 0x40677D7C, A 0x400077D8). It calls virtual +8 of the object in B's table 0x41228ECC[224]. Objects are registered with AttachInterrupt (0x40677DD8), e.g. ImageInterruptService uses IDs 0x40-0x5A and 0xC2/0xC3 |

### 6. GIC (ARM GICv1 in the MPCore; driver dd_gic.c from "M7M_API")

**Distributor init** (B only, 0x40206902; CPU0 initialises the distributor for both cores):
1. Disable the distributor (GICD_CTLR 0xF8101000).
2. Clear-enable and clear-pending for all IDs (0xF8101180/0x1280 ×8).
3. Set priority 0 (0xF8101400+) and target 0 (0xF8101800+) for IDs 32-255.
4. Set ICFGR words 1-15 (0xF8101C04-0xF8101C3C) to 0x55555555, i.e. all SPIs level-sensitive.
5. Run the CPU-interface init and set GICD_CTLR bit 0.

**Per-CPU init:**
- Banked part (A 0x400E6E02, B 0x402068DA): ICENABLER0/ICPENDR0 = 0xFFFFFFFF and priorities 0-31 = 0.
- CPU interface (A 0x400E6DB8, B 0x40206890): PMR (0xF8100104) = 0xF8, BPR (0x108) = 2, drain IAR/EOIR until 0x3FF, then CTLR (0x100) |= 1.

**Driver functions:**
- `Dd_GIC_Ctrl(id, enable, prio, cpu_target)`, A 0x400E6FA8 / B 0x40206A80: id < 0xE0, priority a multiple of 8 up to 0xF8, target -1 to 3. It first clear-enables the ID, then writes the priority byte (0xF8101400+id) and target byte (0xF8101800+id), then ISENABLER (0xF8101100).
- Send SGI, B 0x40206B5C: GICD_SGIR 0xF8101F00, id < 16, filter < 3, CPU mask < 4, i.e. 2 CPUs.

**IRQs enabled at boot:**

| Core | Init function | Target   | IDs (priority)                                                                                                                                                                                                                                                                                                                                                           |
|------|---------------|----------|--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| B    | 0x4021A4C8    | 1 = CPU0 | 27 (0x38), 29 (0xF0), 30 (0x08), 48, 60, 64-66 (0x50), 67-72, 74-81, 83, 84, 86, 88, 90, 96, 99, 100, 101, 103, 105, 118, 119, 123, 128 (0x38), 131 (0x50), 132 (0x38), 137, 138, 144, 145, 147, 151, 152, 159-161, 170 or 166 (depends on board version 0x40396B64), 172, 189 (0x40), 190, 191, 194-196, 201, 203, 206, 207, 212, 217-220. Unlisted priorities are 0xF0 |
| A    | 0x400F4DA8    | 2 = CPU1 | 27, 29, 30 (0x08), 50 (0xE0), 61, 93, 95, 129, 130, 133, 153, 188, 200, 208, 209. Unlisted priorities are 0xF0                                                                                                                                                                                                                                                           |

### 7. Startup layering (C++ "BuildPackage" factories)

**B main (0x4021AB98):**
1. Program the PL310 filter via SVC.
2. Clock/reset setup at 0xD0000000/0xD0001000, plus GIC init, in 0x4021AA1C.
3. Board setup.
4. Write 1 to 0x416FFFF0, then DSB.
5. Remap the 0x41600000 section to 0x41604C22 (0x4021AC88).
6. SEV.
7. Start the kernel (0x4026822C).

**Root task (B 0x409DDB20):** gets the RootFactory singleton (0x409DDB98, a guarded static) and, for phase 0-4, calls vtbl+8(phase), vtbl+0xC(phase) and 0x409DF44C(phase). It then calls ext_tsk.

| Phase | Action                                                                  | Log message                |
|-------|-------------------------------------------------------------------------|----------------------------|
| 0     | System factory                                                          | "System is started"        |
| 1     | 5 BasicDriver factories                                                 | "BasicFactory is started"  |
| 2     | FileSystem                                                              | "FileSystem is started"    |
| 3     | (0x409DF2C0)                                                            |                            |
| 4     | Service and Application factories (each `->BuildPackage()` = vtbl+0x14) | "[PMC] Root Factory[DC]<-" |

**Image A root task (0x40021000):** the same pattern with 3 phases (0x4002238C), ending with "[PMC] Root Factory[CC]<-". The names are SystemBuildPackage, BasicDriverBuildPackage, DriverBuildPackage, ServiceBuildPackage and ApplicationBuildPackage. "DC" and "CC" are the tags each image uses for itself.

**Application tasks are created dynamically** through C++ `CTask::CreateTask(this, prio, stksz, mempool)` (B 0x4067AE00, A 0x400DB98C):
- The stack comes from a mempool and is filled with 0xFF, with sentinel 0x5AA55AA5 at its base.
- It calls acre_tsk with T_CTSK {atr 0, exinf = CTask*, task = 0x4067B23C (common trampoline)} and records the task in 0x41297ECC[id].
- StartTask (0x4067AF28) calls sta_tsk.

B has 132 creation sites (`prime-iv/firmware/notes/tasks_B.txt`). Examples (priority, stack):

| Service                         | Priority        | Stack         |
|---------------------------------|-----------------|---------------|
| ReleaseDriveService             | 2               | 0x2000        |
| CoreCommunicationService        | 3               |               |
| ReleaseCheckService             | 4               |               |
| CpuLedControlInformationService | 4               |               |
| CaptureBayerService             | 6               |               |
| CpuSendMessageService           | 6               |               |
| SricSendMessageService          | 7               |               |
| CpuCommunicationService         | 7               |               |
| DspCoreInstructionService       | 7               |               |
| FocusService                    | 8               |               |
| ContrastAf                      | 8               |               |
| LiveViewService                 | 9               |               |
| Scheduler                       | 9               |               |
| CaptureProcessService           | 10              |               |
| SwitchService                   | 11              |               |
| AeSensorService                 | 11              |               |
| MovieService                    | 11              |               |
| PlaybackService                 | 16              | 0x4000        |
| WlanService                     | 17 / 9 / 26     |               |
| image-pipe services (about 25)  | caller-supplied | mostly 0x1000 |

### 8. Debug console, shell and log

There is a printf-style console at **UART channel 5, 115200 baud**, owned by B. B sets it up in 0x40896460 by calling 0x4068A564(5, 0x1C200, ...).

**UART hardware.** It is a Fujitsu MFS-style UART at **0x2C090000 + ch*0x10** (dd_uart.c):

| Offset | Register            |
|--------|---------------------|
| +1     | SCR                 |
| +3     | SSR (bit 1 = TDRE)  |
| +4     | RDR/TDR             |
| +0xC   | FCR0                |
| +0xD   | FCR1 (bit 2 = FDRQ) |
| +0xE   | FIFO byte count     |

The UART IRQ table at 0x40DBCFD8 maps ch0-5 RX to 0xA2, 0xA4, 0xA6, 0xA8, 0xAA and 0xCE; TX is RX+1. putc is 0x40200DD4 and drains an 8 KB software FIFO at 0x41293CF8.

**Console output.**
- `FUN_4067CD44` (printf) vsprintfs into a 4 KB buffer and, when the flag at 0x41229302 is set, writes it through 0x408A5510 -> 0x408A544C, which holds a mutex and pushes to the UART.
- A's console (0x400D7950, ch 5) writes through shared rings and IPCU line 0xD, and B forwards it. A does touch the UART itself: FUN_400D7B20 reads, clears and restores ch5's SCR bit 3 (TIE, 0x2C090051) around each ring write. B's console init 0x4068A564 receives rings 0x416A3300 (0xC00) and 0x416A0100 (0x2000); A's receives 0x416A4000 and 0x416A0100. Only 0x416A0100 is shared.
- The dd_* assert printf (0x40683DA0) is an empty stub in this build.

**Log ring buffer** (Log.cpp, init 0x4067BB10):
- Located at **0x416B0000, size 0x8100**, in the strongly-ordered shared section.
- Header {rd, wr, size = 0x80EC, ovf u8, mode u8, disable u8, buf = 0x416B0014}.
- `Log(level, module, fmt, ...)` is 0x4067C0F4 and stores records via 0x4067BD9C. Records carry a timestamp, task id and level. Records can be stored to NAND ("Log Store is enabled!").

**Debug shell "[DC]"** (Shell.cpp):
- Up to 0x200 commands, as 0x24-byte {fn, name[32]} entries (register 0x406788D8; execute 0x40679144, which prints "[DC] result: 0x%08X"). Executing a command calls the address with argc/argv.
- Input comes from the serial port when it is enabled ("Serial Input is disabled!").
- The command list is loaded from file **"A:\cmd_dc.txt"** as "name address" records (0x408BC588 -> 0x40678BE4).
- **"A:\cmd_cc.txt"** is copied to a shared buffer for core A, with flag 0x5A at 0x416A31B0.
- "?" (help, 0x408BA5C4) is built in.

### 9. Inter-core IPCU (outline only)

- Mailboxes live at 0xFFF50100 + mb*0x80. Per-IRQ status words are at 0xFFF50080 + ch*4: B uses ch 0xC (IRQ 60) and A uses ch 0xD (IRQ 61). Those are the console/log lines (mailbox 3). The data/command traffic uses lines 0 (B, IRQ 0x30) and 2 (A, IRQ 0x32); see the IPC section. Line n appears to map to GIC ID 0x30+n.
- Status bit 0x1000 = message (data at mb+0x40/0x44...) and bit 0x2000 = ack. Writing 1<<ch to mb+0x14 acknowledges.
- Each channel has 4 handler slots: B 0x41295D2C/0x41295E2C, A 0x40187E64.


## AMP split and inter-core communication (K-1 II fw 2.51)

How the two images talk, from sections 2-5 below: IPCU mailboxes for messages (each mailbox's ACK interrupt goes back to its sender) and the shared section for state. Firmware code is purple, SoC hardware green, memory light blue.

```mermaid
%%{init: {'theme': 'base', 'themeVariables': {'primaryTextColor': '#000000', 'textColor': '#000000', 'lineColor': '#333333', 'clusterBkg': '#ffffff', 'clusterBorder': '#333333', 'titleColor': '#000000', 'edgeLabelBackground': '#ffffff', 'fontSize': '15px'}}}%%
flowchart TB
  subgraph ampf["AMP split (K-1 II 2.51)"]
    direction TB
    subgraph c0["CPU0: image B, DspCore"]
      bcc["CoreCommunicationService<br/>send FUN_4032a534 / FUN_4032a3d4 / FUN_4032a348,<br/>ISR FUN_40329f20"]
      bdrv["IPCU driver id 0x129, IRQ 0x30"]
    end
    subgraph ipcu["IPCU 0xFFF50000"]
      mba["Mailboxes 0, 4, 6 (B to A):<br/>SendData, SendCommand 0x60-0x9F,<br/>SendCommandReply"]
      mbb["Mailboxes 1, 5, 7 (A to B):<br/>data, commands 0xA0-0xBF,<br/>replies to B's commands"]
      oth["Also: mailbox 3 console / log (B ch 0xC IRQ 60, A ch 0xD IRQ 61),<br/>HW semaphore channel 2, the global lock (B id 0x4000, A id 0x8000)"]
    end
    subgraph c1["CPU1: image A, CpuCore"]
      acc["CoreCommunicationService<br/>send FUN_40091df8, ISR FUN_4009240c"]
      adrv["IPCU driver id 0x128, IRQ 0x32"]
    end
    shm["Shared section 0x41600000-0x416FFFFF (KP 0x41300000):<br/>119-entry variable table (same in both images),<br/>AdjustMemory blocks 0x41660000 / 0x41663800,<br/>boot stage and build info 0x416A0000 (A) / 0x416A3000 (B),<br/>console rings 0x416A0100 / 0x416A3300 / 0x416A4000, log ring 0x416B0000,<br/>release word 0x416FFFF0"]
  end
  bcc --> mba -->|"line 2, GIC 0x32"| adrv --> acc
  acc --> mbb -->|"line 0, GIC 0x30"| bdrv --> bcc
  bcc <-->|"read / write"| shm
  acc <-->|"read / write"| shm

  classDef qemu fill:#1f4e8c,stroke:#0b2545,stroke-width:2px,color:#ffffff
  classDef board fill:#2e7d32,stroke:#1b4d1f,stroke-width:2px,color:#ffffff
  classDef mock fill:#fff3c4,stroke:#8a6d00,stroke-width:2px,stroke-dasharray:5 3,color:#000000
  classDef io fill:#ffffff,stroke:#000000,stroke-width:2px,color:#000000
  classDef fw fill:#5b2a86,stroke:#2e1445,stroke-width:2px,color:#ffffff
  classDef mem fill:#dbe9f7,stroke:#1f4e8c,stroke-width:2px,color:#000000
  classDef real fill:#e6e6e6,stroke:#555555,stroke-width:2px,stroke-dasharray:5 3,color:#000000
  class bcc,bdrv,acc,adrv fw
  class mba,mbb,oth board
  class shm mem
  style ampf fill:#f2f2f2,stroke:#000000,stroke-width:2px,color:#000000
  style c0 fill:#ffffff,stroke:#000000,stroke-width:2px,color:#000000
  style ipcu fill:#ffffff,stroke:#000000,stroke-width:2px,color:#000000
  style c1 fill:#ffffff,stroke:#000000,stroke-width:2px,color:#000000
```

### 0. What the firmware calls its cores
The firmware names its two cores itself:

| Image                            | Runs on       | Self-name     | Evidence                                                                                                                             |
|----------------------------------|---------------|---------------|--------------------------------------------------------------------------------------------------------------------------------------|
| B (0x40200000-0x415FFFFF, 20 MB) | core 0 (CPU0) | **"DspCore"** | `Assertion failed : ' %s ' on DspCore` @0x4067cc6f, `Exception detected ... on DspCore` @0x40467b8c, `%s Status DspCore` @0x4068ae0c |
| A (0x40000000-0x401FFFFF, 2 MB)  | core 1        | **"CpuCore"** | `Assertion failed : ' %s ' on CpuCore` @0x4000a103, `Exception detected ... on CpuCore` @0x40009403, `%s Status CpuCore` @0x400dc088 |

So "Dsp" in `DspVersionInfoToCpuService` / `DspStateToCpuService` / `DspTemperatureToCpuService` means **image B on core 0**, and "Cpu" means **image A on core 1**. These are not separate DSP chips. They are B-side services that send image B's state, version and temperature to image A. All three live in image B:
- class strings @0x4025453b / 0x40254570 / 0x4025d33b / 0x4046ee27
- Create function `FUN_40254368`, built by `CpuCommunicationDataServiceFactory.cpp`
- payload is 6 bytes: build-date bytes plus board version (`FUN_40396b64() & 0xf`); it is sent with message code 0x10b0001 in `FUN_402545a0`.

The naming follows the older Pentax design, where the body-control MCU was the "CPU" and the image processor was the "DSP". On this SoC both run on one Cortex-A MPCore.

Source paths name the SoC as **"M7M"**: `D:/dev/KR712/KB551DC/System/M7M/M7M_API/Project/DeviceDriver/ARM/src/dd_gic.c` @0x40117cb4 (A) and @0x40dfd9dc (B). Other paths of the same form name dd_uart, dd_csio, dd_hdmac1, dd_top, dd_relc, dd_gpv and im_mxic.

### 1. What image A (CpuCore) does
Image A is the camera-body and mechanism controller. In older Pentax bodies this was a separate sub-CPU. The class and file names (`*.cpp` strings in A) give the subsystems:

| Area                           | A classes/files (string VAs)                                                                                                                                                                                                                                                                                                                                              |
|--------------------------------|---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| Phase-detect AF (SAFOX module) | ~45 `Af*.cpp`: AfSensor, AfSensorCommunication(Base) (serial "SIO" to the AF sensor), AfSensorReadout (DMAC), AfIntegral, AfCorrelation, AfPredictor, AfMotor (DC/PWM drive, `DC_DRIVE_ERROR` @0x4005291b), AfPulse, AfDustAlert, AfLensAberrationF28 (0x40028f8b-0x4008a778)                                                                                             |
| Lens communication             | LensService, LensKaf2 (`m_pcPortLfSioIn`), LensSdm, LensLrom3rd, LensDataBuilder, LensFmmCalc, LensPowerControl (0x40047da3, 0x4009bc87-0x400a4403)                                                                                                                                                                                                                       |
| Metering / exposure            | AeService, AeControlService, BvAdService, ColorAdService, BvdInformationService, LvInformationService                                                                                                                                                                                                                                                                     |
| Shake reduction (high-level)   | SrService with AstroTracer (`Call AstroTracer->Orbit_calc()` @0x400bb9c4)                                                                                                                                                                                                                                                                                                 |
| Switches, dials, remote        | SwitchService (ports SwMain/S/R/X/Mrup/Mrdn/Af, key emulation), ElectronicDialService(ByUdc), RemoconService                                                                                                                                                                                                                                                              |
| Sensors on I2C                 | ElectronicLevelService (accelerometer, I2C errors @0x400999c7), ElectronicCompassService (@0x400ce67f), ThermistorAdService                                                                                                                                                                                                                                               |
| Power                          | PowerControlDriver (I2C DC-DC PMIC, `all ch of DC-DC is enabled.` @0x4001f084), PowerHoldService, PowerManager, BatteryCheckDriveService                                                                                                                                                                                                                                  |
| Other                          | HotshoeCommunicationFactory / FlashCommunication (`WaitFlashCom` @0x40001c34), `WaitGpsCom` @0x4000664f, DpuDriver (an external chip on a serial bus, registers 0..0x1B, `INIT_DPU.` / `DPU Reset-Low.` @0x4000c7cc), "M100" link (`M100 Communication OK. 1ms Timer Start.` @0x40002b4c, `AFSENSOR_SP_PULL_UP_CHECK_ERROR M100 No Connect` @0x4003ff6f), StatusLcdDriver |
| OS and drivers                 | Own REALOS kernel @0x400f58f0, Shell, GIC/UART/CSIO/HDMAC1 drivers (DDIM), GPIO, 32-bit reload timer, GP timer, PWM, UDC, external interrupts, XDMAC, `CoreTimerService` (global timer)                                                                                                                                                                                   |

Mirror and shutter: image B has `PermitMirrorUp` / `PermitMirrorDown` / `PermitShutterOpen` / `PermitShutterClose` @0x40ae8ab2.. and `CpuApertureControlInformationService` @0x40251977. This suggests image A sequences mirror, shutter and aperture and asks B for permission. Image A contains no "Shutter" strings, so the actuator path (DPU, PWM or GPIO) is not confirmed.

### 2. Core-1 release and boot handshake
- **Release.** B's `FUN_4021ab98` writes `0x416FFFF0 = 1`, then DSB, cache maintenance (`FUN_4021ac88`) and SEV. Core 1 waits in `wfe` until the word reads 1, then branches to 0x40000000.
- **Shared-area init.** Just before that, `FUN_4021975c` zeroes 0x41600000-0x41602FFF (0xC00 words) and SRAM 0x0120FC00-0x0120FCFF. It also sets:
  - `0x41600026 = r0` (board/model id from `FUN_40396b64`, likely)
  - `0x416A0000 = 0`, `0x416A3000 = 0`
  - `0x416A4000 = 0xA5`
  - `0x41602020 |= 0x20`
- **Boot-stage words.** Each core publishes its own boot stage and build info:

| Block             | Owner       | Layout                                                                                   | Who waits on it                                                                                                                                                                                                                |
|-------------------|-------------|------------------------------------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| 0x416A0000        | CpuCore (A) | +0x00 stage counter; +0x20 BE32 git revision; +0x24 BE16 length; +0x26 build-time string | A writes info in `FUN_40021e44` (RootFactory SystemInitialize) via `FUN_400d8a74`. B waits until stage >= 2 (`FUN_409df574` "WaitCpuCoreBasicFactoryStarted", poll `FUN_403d012c`, 700 x 1 ms). B prints it in `FUN_40466e80`. |
| 0x416A3000        | DspCore (B) | same layout                                                                              | B writes info in `FUN_409def0c` via `FUN_403cff68`. A waits until stage >= 5 (`FUN_40021f8c` "WaitDspCoreRootFactoryStarted", poll `FUN_400d8b34`). B waits for >= 4 itself (`FUN_408bc088`).                                  |
| 0x416A4000 (byte) | —           | B sets 0xA5 at init                                                                      | A waits up to 1400 ms for `'Z'` (0x5A) or 0xFF (`FUN_400d8bbc`, called from `FUN_4000b44c` "WaitRegisterCommands"). Purpose: shell-command registration (likely).                                                              |

### 3. Shared-memory layout (0x41600000-0x416FFFFF, strongly-ordered)

**(a) SharedMemory variable table.** Both images carry the same 119-entry table of `{addr,size}` pairs: A @0x40112f88, B @0x40d1d6d8 (byte-compared equal). Indexed accessors:
- A: `FUN_400d883c` (write u16), `FUN_400d88a0` (write u8), `FUN_400d88f8` (read u16), `FUN_400d895c` (read u8)
- B: `FUN_403cfdf0`, `FUN_403cfe54`, `FUN_403cfeac`, `FUN_403cff10`
- every accessor checks idx <= 0x76 and len <= size

Main entries:

| idx     | addr               | size      | idx     | addr                    | size                      |
|---------|--------------------|-----------|---------|-------------------------|---------------------------|
| 0       | 41600000           | 0x20      | 26-32   | 41602000..416022c0      | 0x20/0x1c0/0x40           |
| 1       | 41600020           | 0x20      | 33      | 41603000                | 4                         |
| 2-3     | 41600080/90        | 0x10/0x30 | 34-41   | 41603004+n*0x200        | 0x1fc each (8 slots)      |
| 4       | 416000c0           | 0x800     | 42-47   | 41602d80..41602e20      | 0x20/0x1e0                |
| 5-13    | 416008c0..41600ac0 | small     | 48      | 41604000                | 0xbff0                    |
| 14      | 41600ad0           | 0x400     | 49      | 41600026                | 1 (board id)              |
| 15-18   | 41600ef0..41600fe0 | 0x50 each | 51-68   | 41601280..41601376      | 1-2 byte fields           |
| 19      | 41601030           | 0x100     | 69      | 41610058                | 0x10                      |
| 20      | 416022e0           | 0x100     | 71-76   | 41678000..4167b800      | 0x3000/0x800/0xc00/0x1800 |
| 21-25   | 41601280..41601370 | 0x20-0x50 | 77      | 41680000                | 0xd00                     |
| 78/79   | 416a0000/416a0020  | 0x20/0x20 | 80      | 416a0100                | 0x2000                    |
| 81/82   | 416a3000/416a3020  | 0x20/0x20 | 83-101  | 416a3040..              | 0x200/0xc00/0x10..        |
| 85      | 416a4000           | 0x3100    | 102/103 | 416a4000/416a4002       | 2/0x30e0                  |
| 86      | 416b0000           | 0x8100    | 104     | 416e0000                | 0x20000                   |
| 105-118 | 0120fc01..0120fc5f | 1-0x20    |         | (SRAM 0x01200000 alias) |                           |

The full table is in `prime-iv/firmware/notes/shared_vars.txt`. I saw the following uses directly in code; most other uses are probably through object pointers and were not traced:
- A writes idx 0x18 (0x41601330) 49 times, and idx 1, 0xd, 0x3a-0x40.
- B reads and writes idx 0x1b (0x41602020, bit 5) in `FUN_40329e8c`.

**(b) AdjustMemory blocks (calibration / adjust data).** These are the two areas both images zero:
- 0x41660000+0x2CD0: ids 0..0x2a and 0x2d, registered in A `FUN_40025afc` via `FUN_40025920`
- 0x41663800+0x210: ids 0..0x19, registered via `FUN_4002597c`

Each block is a small C++ object with its own vtable:
- A ctor table `FUN_40026174`, e.g. vtable 0x40114d94
- methods: IsValid (word0 == 0xA55A5AA5, e.g. 0x40023d04), SetValid (writes 0xA55A5AA5 or 0xFFFFFFFF, 0x40023d20 / B 0x40256fa0), GetAddr, GetSize
- B also has Init, which copies defaults from rodata (e.g. `memcpy(0x41660000, 0x40e017ac, 0x40)` @0x40256fd4) and copies to and from a shadow at 0x412170a0
- the 0x41660000 block is AdjustMemoryService (`AdjustMemoryServiceFactory.cpp` @0x40025ec3)

70 block bases and sizes match in both images: 0x41660000/0x20, 0x41660040/0x18, 0x41660070/0x60, 0x41660130/0x10, 0x41662270.. 0x41662be0/0x78, 0x41663800.. 0x41663a00/8. There are two differences: 0x41662a80 is 0x10 in A and 0x30 in B, and 0x41662ae0 is 0x10 in A and 0x38 in B. B owns the writer side (`SetCpuCoreAdjustData`, `SetWriteTargetCpuCore` @0x40ad3d9c, and the file `#@E:\CpuAdj.bin` @0x4022167e, likely the source).

### 4. Doorbells: an SoC IPCU mailbox at 0xFFF50000, not GIC SGIs
- Both images contain a DDIM GIC SGI-send routine that writes GICD_SGIR 0xF8101F00: A `FUN_400e7084` (Thumb), B `FUN_40206b5c`.
- Neither routine has a direct caller (ARM+Thumb bl/blx scan) or any pointer to it. **SGIs are unused.**
- Inter-core messaging uses an IPCU-style mailbox block at **0xFFF50000** (inside the 0xFFE00000 2 MB device mapping). Driver objects:
  - A: id 0x128, ctor `FUN_4000b69c`, vtable 0x401160e0, attached to IRQ 0x32
  - B: id 0x129, ctor `FUN_40468ab4`, vtable 0x40de00c4, attached to IRQ 0x30
  - register helpers: A 0x4000b708-0x4000babc, B 0x40468b40-0x40468ed4 (identical code)

Register map, from the code. Names marked (?) are inferred from behaviour.

| Offset                | Access | Meaning                                                                                                                                                                                                                   |
|-----------------------|--------|---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| 0x000+4*L             | R      | per-line register, read by `FUN_4000b708`; use unknown                                                                                                                                                                    |
| 0x080+4*L             | R      | per-interrupt-line status: bits[11:0] = offset of the pending mailbox (0x100..0x480, mapped to mailbox 0..7 by `FUN_4000b728`/`FUN_40468b40`); bit12 = message pending (receiver side); bit13 = ACK pending (sender side) |
| 0x100+0x80*n +0x00    | RW     | SOURCE: write 1<<cpu to claim, read back to check; write 0 to release                                                                                                                                                     |
| +0x04                 | RW     | MODE bits[2:0] (always 0)                                                                                                                                                                                                 |
| +0x08                 | RW     | SEND: bit0 = 1 sends, sender clears it after ACK                                                                                                                                                                          |
| +0x10                 | W      | DSET: destination mask (1<<cpu)                                                                                                                                                                                           |
| +0x14                 | W      | DCLR: receiver clears its own bit after reading                                                                                                                                                                           |
| +0x18                 | R      | DSTAT (?)                                                                                                                                                                                                                 |
| +0x20 / +0x24 / +0x28 | W/W/R  | mask set / clear / status (?). Sender writes +0x24 = 1<<dest                                                                                                                                                              |
| +0x30                 | W      | ACK set: receiver writes 1<<self                                                                                                                                                                                          |
| +0x34                 | W      | ACK clear: sender writes 1<<line                                                                                                                                                                                          |
| +0x38                 | R      | (?)                                                                                                                                                                                                                       |
| +0x3C                 | R      | ACK source (1<<line), checked by the sender                                                                                                                                                                               |
| +0x40..+0x60          | RW     | DATA0..DATA8 (9 words)                                                                                                                                                                                                    |

IPCU CPU numbers and interrupt lines:
- core 0 / image B = IPCU cpu/line **0** → GIC **0x30 (ID 48)**. B enables it in `FUN_4021a4c8`.
- core 1 / image A = IPCU cpu/line **2** → GIC **0x32 (ID 50)**. A enables it in `FUN_400f4da8` and `FUN_400abd28` (priority 0xE0, ITARGETSR = 2).
- lines 1 and 3 (GIC 49 and 51) are unused by either image.

### 5. Protocol (CoreCommunicationService in both images)
Mailbox use:

| Mailbox | Direction | Purpose                                           | Sender fn        | Receiver fn                                              |
|---------|-----------|---------------------------------------------------|------------------|----------------------------------------------------------|
| 0       | B→A       | SendData (periodic info)                          | B `FUN_4032a534` | A ISR `FUN_4009240c` case 0 → `FUN_40092388`             |
| 1       | A→B       | data (cmd < 0x40)                                 | A `FUN_40091df8` | B ISR `FUN_40329f20` → flag 0x02 → `FUN_4032a98c`        |
| 4       | B→A       | SendCommand (B-initiated, ids 0x60-0x9F)          | B `FUN_4032a3d4` | A case 4 → `FUN_40092044`                                |
| 5       | A→B       | command (A-initiated, ids 0xA0-0xBF)              | A `FUN_40091df8` | B flag 0x08 → `FUN_4032a328` → DspCoreInstructionService |
| 6       | B→A       | SendCommandReply (reply to 0xA0-0xBF)             | B `FUN_4032a348` | A case 6 → `FUN_40091c84` (accepts 0xA0xx/0xB0xx)        |
| 7       | A→B       | reply to B commands (ids 0x60-0x9F and 0xC0-0xFF) | A `FUN_40091df8` | B flag 0x20 → `FUN_4032a2f8`                             |

The ACK interrupt for each mailbox goes back to its sender:
- A: case 1/5/7 → `FUN_40091c20` clears ACK and SEND and releases SOURCE
- B: mailbox 0/4/6 → flags 0x40 / 0x80 / 0x100 in `FUN_40329f20`

Message format:
- 9 words. word0 = `(id << 8) | sub` (A builds it in `FUN_40091f40` / `FUN_400924e4`).
- words 1-8 are payload, unpacked as big-endian bytes (`FUN_40092044`).

Send sequence (identical on both sides):
1. Write SOURCE = 1<<self and read it back.
2. DSET = 1<<dest, +0x24 = 1<<dest, MODE = 0.
3. Write DATA0..8.
4. SEND |= 1.

The receiver reads DATA, writes DCLR = 1<<self and ACK-set = 1<<self. The sender, on the bit13 interrupt, checks +0x3C, clears ACK, clears SEND and releases SOURCE. Before each new send, A waits for the previous ACK (`FUN_40091e50`, OS flag; or, in one power state, polling line 2 with the GP timer, 100 ticks).

Data IDs from A (the "C to D command status" table @0x40a5025c, printed by B `FUN_4032a81c`):

| id   | name          | id   | name           |
|------|---------------|------|----------------|
| 0x01 | CpuCoreState  | 0x0C | GpsInfo        |
| 0x02 | SwitchInfo    | 0x0D | OrbitTimerInfo |
| 0x04 | AeInfo        | 0x0E | FocusInfo      |
| 0x05 | AfInfo        | 0x10 | LvInfo         |
| 0x06 | PintShiftInfo | 0x11 | PreAchLvInfo   |
| 0x07 | LensInfo      | 0x12 | PreBchLvInfo   |
| 0x08 | StrobeInfo    | 0x13 | BvadDiffInfo   |
| 0x09 | SrInfo        | 0x14 | BvadInfo       |
| 0x0A | AhInfo        | 0x15 | BvdInfo        |
| 0x0B | BatteryInfo   | 0x18 | PreInLvInfo    |
|      |               | 0x19 | SiDisplayInfo  |

B's data IDs (word bits[15:8] in `FUN_4032a534`) run 0x20-0x2F and map to these B services: 0x20 DspStateInfo, 0x21 CameraControl, 0x22 Strobe, 0x23 UserData, 0x26 AeInfo, 0x27 ModeInfo, 0x28 SR, 0x29 RemainCounter, 0x2B Bvd, 0x2D (cycles 8 sub-records), 0x2E BuiltInGps, 0x2F Astro. The service-to-offset map is in B's Create function `FUN_4032943c` and the code that follows it.

Commands B sends to A that A handles in `FUN_40092044`:
- 0x70 and 0x74
- 0x71 "Sequence request" (A replies 0x71, `FUN_40092004`)
- 0x7B (32-byte block)
- 0x7C

IDs A passes to its send function: 0x71, 0x75, 0x76, 0x7B, 0x7E, 0x85-0x9E, 0xA0 (15 sites), 0xA1, 0xF1.

### 6. Interrupt and peripheral ownership
**GIC setup.**
- B initialises the GIC distributor; A does not. A's full distributor-init routine `FUN_400e6e2a` is never called.
- A's `FUN_400f4da8` only resets its banked SGI/PPI state (`FUN_400e6e02`) and initialises its CPU interface (`FUN_400e6db8`: PMR = 0xF8, BPR = 2, drain IAR, enable).
- A's IRQ entry (vector 0x01007040, code @0x40180c60) reads GICC_IAR at 0xF810010C, accepts IDs <= 0xDF, dispatches through the table at 0x40180728, and writes EOIR at 0xF8100110.

**IRQs enabled by A at boot** (all targeted to CPU1, mask 2): 0x1B, 0x1D, 0x1E (PPIs), 0x32 (IPCU), 0x3D, 0x5D, 0x5F, 0x81, 0x82, 0x85, 0x99, 0xBC, 0xC8, 0xD0. Later A also enables 0x5C and 0xD1 (`FUN_400abd28` / `FUN_400ac1c0`), and UART/CSIO IRQs from the table @0x40113718 (0xA2, 0xA4, 0xA6, 0xA8, 0xAA, 0xCE).

**IRQs enabled by B** (`FUN_4021a4c8`): 0x1B, 0x1D, 0x1E, 0x30, 0x3C, 0x40-0x48, 0x4A-0x51, 0x53, 0x54, 0x56, 0x58, 0x5A, 0x60, 0x63-0x65, 0x67, 0x69, 0x76, 0x77, 0x7B, 0x80, 0x83, 0x84, 0x89, 0x8A, 0x90, 0x91, 0x93, 0x97, 0x98, 0x9F-0xA1, 0xAC, 0xBD-0xBF, 0xC2-0xC4, 0xC9, 0xCB, 0xCE, 0xCF, 0xD4, 0xD9-0xDC.

**Peripherals passed between the cores.** Image B has `PeripheralExclusiveAccess.cpp` (@0x4024c4d3). It lists the peripherals the two cores pass back and forth:
- ExtInt16, 32BitTimer2, 32BitTimer5, Udc3, Pwm0, Pwm1
- GPIO AfMdIn1/2 and AfPiA/B (AF motor drive and AF pulse inputs)

Their IRQs 0x5F, 0x82, 0x85 and 0xBC are re-enabled and retargeted at run time:
- B: `FUN_4024c2b4` / `FUN_4024cc64`, cpu target 1
- A: `FUN_4003fd74` in AfDriver, cpu target 2

The B-side request function is `CPeripheralExclusiveAccess::SendAfAccessReq()` (@0x4024ccd0). In practice, A owns the AF motor by default and B borrows it, likely for live-view or movie AF.

**MMIO.** Both images contain the same generic driver library for 0x2C010000-0x2C07xxxx, 0x2C090000, 0xD0000000-0xD0004xxx, 0xFFF51000 and 0xFFF50000; the reference counts in mmio.json are near-identical (B copies around 0x409cxxxx-0x409dxxxx). Pages A never references but B uses heavily: 0x2C018000, 0x2C080000, 0x20010000 (1 ref in A), 0xD0001000/0xD0003000/0xD0014000, 0x200xxxxx (image pipeline), 0x24xxxxxx, 0x3xxxxxxx. Which UART/CSIO, timer or DMA channel each core actually uses is set by config tables passed to the driver factories (A `FUN_4000f304`, `FUN_400120d4`, `FUN_40015114`, ...) and has not been decoded.

Caveat: mmio.json treats 0x40000000-0x400EFFFF as ARM, but Thumb code is interleaved. Ghidra has non-4-aligned function entries from 0x4000019e, and the GIC driver at 0x400e6db8-0x400e7084 is Thumb. Constants in Thumb functions below 0x400F0000 are missing from that sweep.

### 7. Other processors and their firmware
| Device                                                            | Firmware                                                                                                                                                                                        | Where / how                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      | Evidence                                                                                                                                             |
|-------------------------------------------------------------------|-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|------------------------------------------------------------------------------------------------------------------------------------------------------|
| Marvell **SD8801** WLAN (SDIO)                                    | **Embedded in image B**: VA 0x40d7eef7, size 0x3DFB0 (to 0x40dbcea7), followed by version `-M2614C066-GPL-(FP66)` @0x40dbcea7                                                                   | `FUN_40420c28` (WLD probe) sets FirmAddr = 0x40d7eef7 and FirmSize = 0x3dfb0. `FUN_4045a020` "download_firmware" pushes it in 256-byte blocks over SDIO CMD53 (reads card regs 0x40/0x41 for block size). Driver banner `MARVELL iTRON AP DRIVER VER.0101` @0x40420bee, `SD8801-` @0x40d7eeef                                                                                                                                                                                                    | verified                                                                                                                                             |
| **SRIC** (shake-reduction IC with its own CPU and DSP)            | **Not embedded.** Loaded from the internal file `A:\kb597s.bin` (@0x40267504), up to 0xC000 bytes                                                                                               | `FUN_402672b8` (SricBootService): CPU SRAM 0x9CC0 bytes at 0x200, "mtd dsp sram data" 0x1000 bytes at 0xFFFFD000, "dsp sram program" 0x1000 bytes at 0xFFFFE000, over the SricCommunication serial link (ports Scs/SioClock/Mrhs/Rshs/Srdyo @0x40265707..). Git info printed (`===== SRIC Git Infomation =====` @0x402fc218)                                                                                                                                                                     | verified                                                                                                                                             |
| On-chip co-processor behind 0xD0020000/0xD0030000 ("RB_Cpu")      | **Embedded in image B rodata**, two variants. Variant 0: 6 segments 0x40e4c460..0x40e5d730 plus blocks 0x40e5d730 (0x11B98) and 0x40e6f2c8 (0x18D4). Variant 1: 0x40e70b9c..0x40e85cf4 (0x85B0) | `FUN_40312b58` (called from `FUN_402c7958`, error `RB_Cpu_Firm_Download Error %x` @0x402c7c18). Per segment: write target address to 0xD0020010, then the words, byte-swapped with `rev`, into 0xD0030000+. Segment target/size tables @0x40e04494 / 0x40e044d4 (e.g. 0x01480000/0xBBF4, 0x01080000/0x4D84). The two large blocks are copied to runtime base `[0x412145c8]` +0xA80000/+0xAC0000. Control register 0xD0020000 bits 31/24/16; status bits[1:0] polled until == 3 in `FUN_4045a2d0` | code verified. It is the **H.264 codec's embedded CPU**: H264CodecDriver is what calls the `RB_Cpu_Firm_Download` library (see the pipeline section) |
| Lens CPU                                                          | **Not embedded.** Lens firmware update reads a file of size 0x1C80 or 0x4080 (`LoadFirmwareForLens`, `FUN_405179f8`); `LensCpuFirmwareUpdate.cpp` @0x4095cdfb                                   | verified                                                                                                                                                                                                                                                                                                                                                                                                                                                                                         |
| DPU, M100, hotshoe flash, GPS, accelerometer, compass, DC-DC PMIC | No firmware blobs or upload routines found. Image A talks to them as plain peripherals (serial DPU registers, I2C)                                                                              | verified that no upload code exists only by string search                                                                                                                                                                                                                                                                                                                                                                                                                                        |

The decompressed file holds only images A and B; everything above 0x41600000 is 0xFF. Image B also reads other files from internal storage (`#@E:\AeSensor.bin`, `BlockCtl.bin`, `CpuAdj.bin`, `ManuProc.bin`, `TestAdj.bin`, `A:\Sound\*.bin`); these are adjust and data files, not code.


## Device window 0x20000000-0x27FFFFFF: image-pipeline (IMG bus) peripherals

**Summary.** None of the general-purpose peripherals (UART, timer, GPIO, I2C, SPI, SD, USB, watchdog, clock/reset) sit in this window. Every block with real references belongs to the Milbeaut image-processing macros ("IO_PRO", "IO_B2Y", "IO_ELA", "IO_JMILIMG", "IO_MPO", and so on), plus the image-bus interconnect (MXIC) and the DDR/SDRAM-interface interrupt and monitor blocks. Image A only touches 0x20010000-0x2001001C, and only to read them in its exception dump. Everything else is used by image B alone.

The SoC is what its SDK calls **M7M** (taken to be Milbeaut M-7M; that name is inference, as neither "Milbeaut" nor "Socionext" appears in the binary). The source path string at file offset 0x117d04 (image A) reads `D:/dev/KR712/KB551DC/System/M7M/M7M_API/Project/DeviceDriver/Peripheral/src/dd_uart.c`, and the GIC asserts use the same M7M path. Mainline Linux has no M7M support; only the USIO UART layout (see the box below) carries over from the M10V drivers.

Register names below come from the firmware's own register-dump printf strings, matched to the address each one prints (output: `prime-iv/firmware/notes/mmio_regnames.txt`). IRQ numbers come from `ImageInterruptService` (FUN_4060e22c attaches the IDs; FUN_4060f4f0 dispatches on them). For each IRQ, the MMIO its handler reads was checked in the decompile and spot-checked in the disassembly.

### Console UART (outside this window, but you need it for emulator console output)

| Item                        | Value                                                                                                                                                                                                                                                      | Evidence                                                                                                                                                                   |
|-----------------------------|------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| Base                        | **0x2C090000 + ch*0x10**, 6 channels (ch 0-5)                                                                                                                                                                                                              | dd_uart init FUN_400e7342 (image A) and its image B twin near 0x402007xx: `iVar1 = ch*0x10; base = iVar1 + 0x2c090000`                                                     |
| Console channel             | **ch 5 = 0x2C090050**, 115200 baud, in both images                                                                                                                                                                                                         | image B FUN_4068a564(5,0x1c200,...) called at decompile line ~1285893; image A FUN_400d7950(5,0x1c200,...)                                                                 |
| Layout                      | Matches Linux `milbeaut_usio` exactly: SMR +0, SCR +1, ESCR +2, SSR +3, DR +4 (8-bit, or 16-bit in 9-bit mode), BGR +6 (16-bit, bit 15 = EXT), FCR +0xC/+0xD (16-bit), FBYTE +0xE                                                                          | Init writes SCR=0x00 then 0x80 (UPCL), SMR=1 (SOE), ESCR=0, SSR=0x80 (REC), FCR=0, later FCR=0x0C (FCL1/FCL2), BGR = 201000000/baud - 1; enable writes SCR \|= 3 (TXE/RXE) |
| TX poll (putc FUN_40200dd4) | FIFO off: spin until **SSR bit 1 (TDRE) = 1**, then write DR. FIFO on: spin until **FCR byte +0xD bit 2 (FDRQ, FCR bit 10) = 1**. In interrupt mode (flag at 0x412a23dc+ch*0x2c) it also spins *while* TDRE = 1 after the write, then sets SCR bit 3 (TIE) | decompile lines 198768-198800                                                                                                                                              |
| RX                          | SSR bit 2 = RDRF, bits 3-5 = ORE/FRE/PE (mask 0x38), DR at +4; FBYTE at +0xE is the RX FIFO count                                                                                                                                                          | lines 198945-198968, 199373                                                                                                                                                |
| IRQs (GIC ID)               | Per-channel RX table at 0x40DBCFD8: a2 a4 a6 a8 aa ce. TX = RX+1. So **ch5 RX = 0xCE, TX = 0xCF**                                                                                                                                                          | FUN_40206a80((&DAT_40dbcfd8)[ch] (+1), ...) at lines 199393 and 199478                                                                                                     |

Other non-window blocks found along the way, all verified, for the other topic owners:
- EXIU external interrupts at 0xFFF6F000, registers +0..+0x1C, IRQ 0xAC + n (the layout matches the Linux irq-sni-exiu driver).
- PWM groups at 0x2C012000 + n*0x400 (PwmDriver; interrupt-chain status at 0x2C01201C/0x2C01241C/0x2C01281C, IRQs 0x88, 0x89, 0x8A, 0xC0). The 32-bit reload timers are at 0x2C011000 + n*0x10 (ch0 IRQ 0x80).
- SD/SDIO controller at 0x36000000, IRQ 0x60 (MediaDriverFactory, FUN_4035f7b4).
- Clock gating CLKSTOP_C at 0xD000102C/0xD0001008.
- AttachInterrupt is FUN_40677dd8; its table is at 0x41228ECC[intid]. The GIC accepts IDs below 0xE0. The IRQ entry reads IAR 0xF810010C and dispatches through 0x41211880 (.data load image 0x41011880).

### Block table

| Base                  | Size (observed)        | Identity                                                                                                                                                                  | Confidence                                               | Key registers (offsets)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                         | GIC IRQ                                                                                                              | Image                                    |
|-----------------------|------------------------|---------------------------------------------------------------------------------------------------------------------------------------------------------------------------|----------------------------------------------------------|-----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------|------------------------------------------|
| 0x20000000            | 0x108                  | IO_JMILIMG: image-macro common control                                                                                                                                    | verified name, purpose speculative                       | +0x004 bit0 (FUN_40636158), +0x100 bit0 (FUN_4028d98c), +0x104 four 2-bit fields at bits 0/8/16/24 (FUN_4028d9b8..da24). All three are dumped as "IO_JMILIMG.IMGSRMRBSZ"                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                        | -                                                                                                                    | B                                        |
| 0x20010000            | 0x1200                 | **MXIC** image-bus AXI interconnect / arbiter ("CDmaManagementDriver", `im_mxic_*` strings)                                                                               | verified                                                 | TMIRST +0, TCKEN +4, TMIE +8, TMIF +0xC, TDESTW +0x10/14, TDESTR +0x18/1C (64-bit fault address), TCFTRG +0x20, **TCFMD +0x24**, TDECLR +0x28, TRVSW +0x2C, TAEN +0x40 (ref-counted enable), TTASSERT +0x44, TSMTRG +0x80, TREGION[4] +0xA0, TPORTMW/R +0x180.., TGACPTCW/R +0x1E0.., per-master tables +0x400/+0x600 (127 entries), +0x1100/+0x1180                                                                                                                                                                                                                                                                                                                                                            | **0x53** (reads TMIE/TMIF)                                                                                           | A (exception dump FUN_400095e8 only) + B |
| 0x20011000            | 0x18                   | MXIC traffic monitor                                                                                                                                                      | verified name                                            | TMTRG +0, TMMD +4, TMONTRG +8, TMUPTRG +0xC, TMLIMSEL +0x10, TMLIMIT +0x14                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      | -                                                                                                                    | B                                        |
| 0x20020000-0x2002A3FF | 11 x 4 KB              | **SDRAM/DDR interface (SDI) status, interrupt and monitor blocks**                                                                                                        | verified names, function likely                          | each block has an enable bit0 at +0 (FUN_4028bd94..4028be9c). 0x20021000: +0x10, +0x28 bit0. SDIPHY 0x20022000 (INTE1 +0x200 / INTF1 +0x300). SDIDDR 0x20023000 (DDRKDE/ACUDE/RCUDE/ZCUDE/SDIDDRINTE5 +0x200..0x210, matching F at +0x300..). ARB 0x20024000 (ARBKDE/ARBUDE +0x200/204, F +0x300/304, +0x104, +0x400/404). SDIMON 0x20025000 (+0x200..208 / +0x300..308, AMUPE/F). SDIAXI_0 0x20028000 / SDIAXI_1 0x20029000 (INTE1/2 +0x200/204, INTF1/2 +0x300/304). SDIRBR 0x2002A000 (+0x100, +0x200/+0x300)                                                                                                                                                                                                | **0x48** (handler FUN_4060e9ac reads all the INTE/INTF pairs)                                                        | B                                        |
| 0x20040000-0x200461FF | ~0x6200                | **IO_PRO: pre-processing / sensor front end** (sensor sync, LVDS receiver, OB clamp, defect, shading, ELF NR, FSHD, AE/AWB, AF, PW/PR DMA channels)                       | verified                                                 | SR +0, CLKSTP +4, PROTOPCTL1 +8, VHDINTENB +0x2C / VHDINTFLG +0x30, SGVHDINTENB/FLG +0x74/78. LVDS +0x200: LVDSTRG, LVDSINTENB +0x204, LVDSINTFLG +0x208, LVDSCTL1/2, SAV/EAV +0x240... OBL +0x500/0x600, OBD +0x700/0x800, OBT +0x900/0xA00, XY shading +0xB00/0xC00, SDC +0xD00/0xE00/0x5F00/0x6000, gain +0xF00/0x1300/0x1C00, HRB +0x1100, PG (input DRAM sync) +0x1200, frame filter +0x1400.., ELF +0x1800-0x1998, FSHD +0x1B00, CAG +0x1D00, AF 0x20042000 (AFINTENB +0x10 / AFINTFLG +0x14), AE/AWB 0x20044000, LINE INTENB/FLG +0x40A0/A4, write units +0x4100.., NRD +0x4700/0x4800, PWCH[7] +0x4900+n*0x100 (INTENB +0x10 / FLG +0x14), PR units +0x5000.., PRCH[0-8] +0x5600.. and [9-10] +0x6100.. | **0x40** (OB/SDC/AF/AE/NRD/PW/PR), **0x41** (VHDINTFLG & 0x1111), **0x42** (VHDINTFLG & 0x11110000), **0x47** (LVDS) | B                                        |
| 0x20060000            | 0x1000                 | **IO_B2Y** Bayer-to-YCC core (CColorProcessCoreUnit)                                                                                                                      | verified                                                 | F_B2Y.CNTL +0, B2YFLAG +4, B2YINTE +8, B2YINTF +0xC, +0x800 control bits                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                        | **0x51**                                                                                                             | B                                        |
| 0x20061000            | 0x400                  | IO_B2Y AXI read/write DMA (ColorProcessRead/WriteUnit)                                                                                                                    | verified                                                 | YRAXCTL/YWnAXCTL +0..+0xC, AXSTS +0x10.., YINTE +0x80, YINTF +0x84 (mask 0xFEF1), YRTRG +0x100.., YWTRG +0x200.., YW0A00.. addresses, DRC +0x380..                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              | **0x51**                                                                                                             | B                                        |
| 0x20062000            | 0x300                  | **IO_ELA** noise-extraction engine (NoiseExtractDriver)                                                                                                                   | verified                                                 | ELAINTE +0x100, ELAINTF +0x104, ELATRG +0x110, ELACTL +0x114, EIRA/ENWA/ENRA address registers (64-byte aligned, asserted in code)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              | **0x43**                                                                                                             | B                                        |
| 0x20080000            | ~0x900                 | "MPI" multiple-image-process unit (MultipleImageProcessDriverFactory / UnitInformationTableDriver: Affine, Spf, Csc, Lut, Gpc, Blend, Store, CacheFlow)                   | verified name                                            | INTEN0 +0xC, INTEN1 +0x10, INTIZ0 +0x14, INTIZ1 +0x18, +0x200, +0x800/880                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       | **0x56**                                                                                                             | B                                        |
| 0x200A0000            | 0x300                  | "SPR" suppress unit (CSuppreDriver; Y/C suppression with MC/LC sub-blocks)                                                                                                | verified name                                            | SPRSR +0, SPRTRG +4, SPRICE +8, SPRICF +0xC, VDIV +0x10, SPRAXISET +0x20, SPRMOD +0x80, HSIZE/VSIZE +0x84/88, R*/W* addresses +0xA0-0xE0                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                        | **0x4F**                                                                                                             | B                                        |
| 0x200C0000-0x200C2FFF | 3 x 4 KB               | **Display channel 0 (HDMI path)**: +0x0000 display DMA/input (DiplayDmaDriverBase), +0x1000 output/timing controller, +0x2000 second layer DMA                            | name verified; layer split likely                        | 0x200C1110 HDMI_INTE, 0x200C1114 HDMI_INTF                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      | **0x4D** (HDMI)                                                                                                      | B                                        |
| 0x200C4000-0x200C7FFF | 4 x 4 KB               | **Display channel 1 (LCD path)**, same layout as channel 0 (+0x0000 DMA, +0x1000 output, +0x2000 layer, +0x3000 one register)                                             | likely                                                   | 0x200C5110 LCD_INTE, 0x200C5114 LCD_INTF. FUN_4026befc clears bit0 of c4000/c5000/c6000/c7000, then programs 0x2D0 (720) / 0x1E0 (480) geometry                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                 | **0x4C** (LCD)                                                                                                       | B                                        |
| 0x200D0000            | 0x90                   | "XCH" CTransRectDriver: rectangle-transfer 2D DMA, 2 channels                                                                                                             | verified                                                 | SR +0, XCHICE +4, XCHICF +8; ch0 XTRG +0xC..XDA +0x40; ch1 XTRG +0x50..XDA +0x84                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                | **0x5A**                                                                                                             | B                                        |
| 0x200E0000            | 0xC0                   | **RAW codec** (CRawCodecDriver: Huffman CODE0-E / LEN0-E tables; RAW file compression)                                                                                    | verified                                                 | RCTL0 +0, RCTL1 +4, COND +8, RINTF +0xC, RINTE +0x40, HSIZE/VSIZE/DSIZE +0x44-4C, MSA/MDA +0x50/54, CODE* +0x80.., LEN* +0xA0..                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                 | **0x54**                                                                                                             | B                                        |
| 0x20120000            | 0x1000                 | **IO_MPO: MIPI D-PHY/CSI-type link** ("SetEnableInterruptMipi"; fields DPEN, MPOTRG, ULPSTRG, FSE/FEE, HENE/HEXE, UENE/UEXE)                                              | verified name; TX vs RX direction unknown                | SR +0, interrupt enables +0x200/204/208 (mask 0x10001), +0x20C bit0; flags/clear +0x300/304/308, +0x30C bit0                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                    | **0x58**                                                                                                             | B                                        |
| 0x24000000-0x2400FFFF | 4 x 16 KB              | PRO XY-shading correction table RAM                                                                                                                                       | verified (pointers assigned in FUN_403e7984)             | 0x24000000/0x24004000 (unit 0), 0x24008000/0x2400C000 (unit 1)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                  | -                                                                                                                    | B                                        |
| 0x24011800-0x24012DFF | 0x200 strides          | PRO write-unit (6 x 0x200 from 0x24011800) and read-unit (6 x 0x200 from 0x24012400) RAM windows                                                                          | verified (FUN_403e7984)                                  | -                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                               | -                                                                                                                    | B                                        |
| 0x24100000            | ?                      | MPI unit-information-table RAM (second base of the MPI driver)                                                                                                            | verified (FUN_409d87b8 stores 0x20080000 and 0x24100000) | -                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                               | -                                                                                                                    | B                                        |
| 0x24110000-0x24110BFF | 3 x 256 x u32          | MPI histogram RAM A/B/C of the IZA Monitor unit (slot 9); the LV histogram copies A after the LV IZA job (FUN_402e17a8, 0x402E1F18)                                       | verified (bins planted there are drawn; expo/hist)       | CPU access ACESEN0 0x200800D4 bits 16-18, busy 0x200800D0 bit 8                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                 | -                                                                                                                    | B                                        |
| 0x24120000-0x24125FFF | 0x400-0x800 sub-blocks | B2Y / colour-process table RAM (LUT/gamma windows)                                                                                                                        | likely                                                   | getters return 0x24120800, 0x24122400/2800/2C00, 0x24123000..3800, 0x24124800/4C00, 0x24125000/5400/5800 (FUN_404ffaec, FUN_404ffbd8...)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                        | -                                                                                                                    | B                                        |
| 0x24128000            | 128 x u16              | B2Y YW histogram RAM (YWHSTMD 0x200613A8); copied in the LV IRQ path FUN_405a877c -> FUN_406ffa08, but that path is disabled: its enable FUN_405aa5cc(svc, 0) always returns 0 | verified (expo/hist)                                     | -                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                               | -                                                                                                                    | B                                        |
| 0x24130000            | 0x200                  | second MXIC register set (TSLW/TSLR slot-assignment tables, DmaManagementDriver.cpp)                                                                                      | likely                                                   | +0, +0x100                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      | -                                                                                                                    | B                                        |
| 0x24138000            | 0x504                  | **JPEG codec** (CJpegCodecDriver)                                                                                                                                         | verified                                                 | JPMODE +0, JPCMD +4, JPSTATUS +8, JPQTABLE/JPHTABLE +0xC/10, JPHEIGHT/WIDTH +0x18/1C, JPBYTCNT +0x20, JPINTSET +0x28, JPINTSTA +0x2C (mask 0xC000071F), JICTL +0x400.., JINT +0x480, JINTEN +0x484, JSTATE +0x488, SLP +0x500. Sub-windows +0x100/+0x140.. are returned as pointers                                                                                                                                                                                                                                                                                                                                                                                                                             | **0x44** (JPEG), also read by the 0x51 handler                                                                       | B                                        |
| 0x24140000-0x24148FFF | ~36 KB                 | **AHIP face-detection engine** (AhipDriver, "WaitAndGetFaceDetectResult") plus its table RAM (0x24141000-0x24148000, loaded by word-copy loops at 0x402F0EE4..0x402F1044) | verified                                                 | +0 / +4 / +0xC / +0x10 control, +0x200, **+0x40C = version/ID, must read 0x221**, +0x410/414, +0x46C/470/478, +0x500-50C                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                        | - (not found)                                                                                                        | B                                        |

Outliers with one reference each (0x2074EBFF, 0x21130F09, 0x20202020, 0x206C7275, 0x21520FFF = -0xDEADF001, and so on) are ASCII text, magic numbers or floats, not device addresses.

### Image-interrupt IRQ map (GIC interrupt IDs)

The IDs below are attached in FUN_4060e22c and dispatched by FUN_4060f4f0. They are enabled in the boot-time list FUN_4021a4c8.

| ID                     | Handler                     | Source registers                                                                                   |
|------------------------|-----------------------------|----------------------------------------------------------------------------------------------------|
| 0x40                   | FUN_4060ef60                | PRO sub-unit flags (OB/SDC/AF/AE/NRD/PWCH/PRCH)                                                    |
| 0x41                   | FUN_4060ef10                | 0x2004002C/0x20040030 & 0x00001111                                                                 |
| 0x42                   | FUN_4060eec0                | 0x2004002C/0x20040030 & 0x11110000                                                                 |
| 0x43                   | FUN_4060ee74                | ELA 0x20062100/104                                                                                 |
| 0x44                   | FUN_4060ede4                | JPEG 0x24138028/2C, 0x24138480/484                                                                 |
| 0x45, 0x49, 0x52       | none                        | ignored                                                                                            |
| 0x46, 0x4A, 0x4B, 0x4E | assert                      | treated as unexpected                                                                              |
| 0x47                   | FUN_4060ed98                | LVDS 0x20040204/208                                                                                |
| 0x48                   | FUN_4060e9ac                | SDI/DDR error blocks                                                                               |
| 0x4C                   | FUN_4060e960                | LCD 0x200C5110/114                                                                                 |
| 0x4D                   | FUN_4060e914                | HDMI 0x200C1110/114                                                                                |
| 0x4F                   | FUN_4060e8c8                | SPR 0x200A0008/0C                                                                                  |
| 0x50                   | FUN_4060e8bc                | posts event 0x80000049, reads no register                                                          |
| 0x51                   | FUN_4060e838                | 0x20061080/84 (mask 0xFEF1), then JPINTSTA 0x2413802C, then writes 0x2006000C and reads 0x20060008 |
| 0x53                   | FUN_4060e7ec                | MXIC 0x20010008/0C                                                                                 |
| 0x54                   | FUN_4060e7a0                | RAW 0x200E0040/0C                                                                                  |
| 0x56                   | FUN_4060e754 + FUN_4060e708 | MPI 0x20080000                                                                                     |
| 0x58                   | FUN_4060e5d4                | MIPI 0x20120200-0x2012030C                                                                         |
| 0x5A                   | FUN_4060e6bc                | XCH 0x200D0004/08                                                                                  |
| 0xC2                   | FUN_4060e588 / FUN_4060e538 | 0xD0010034/38 (outside window)                                                                     |
| 0xC3                   | FUN_4060e52c                | posts event 0x8000004C, reads no register                                                          |

### Polled status registers in this window

A capstone scan for tight polling loops whose base comes from a 0x20000000-0x27FFFFFF literal, plus a grep of the decompile, found:
- **0x20010024 (MXIC TCFMD) bit 0**: Thumb function FUN_4067ea4c (`ldr r1,[r0,#0x24]; lsls r1,r1,#31; beq` at 0x4067EA58). It spins until bit 0 = 1. Every MXIC arbiter/slot setter calls it (FUN_4067eab4, FUN_4067ebd2, FUN_4067f2fa, FUN_4067f5d6, FUN_4067f658, FUN_4067f7b8, FUN_4067fc4a).
- **0x2414040C (AHIP) == 0x221** is a single check, not a loop. FUN_402ef2bc returns -6 when it fails, so face detection gets disabled.
- The 0x200C0000/0x200C5000 loops at 0x4056C3AC, 0x4056D2EC and 0x4056D370 are 10-iteration software delays after writes, not register polls.

No other busy-wait on window registers turned up. The pipeline drivers are interrupt-driven.


## Peripheral windows outside 0x20000000-0x27FFFFFF (and outside the MPCore private block)

How this was found: register addresses come from the Ghidra whole-program decompile (`k1ii_all.c`, grepped for `_DAT_xxxxxxxx`) and from a new capstone sweep of ldr-literal and movw/movt constants in both images. Each loaded constant was classified by checking whether the register it lands in is later used as a load/store base. Block names come from four sources:
- the **driver factories**, which build parameter structs holding register addresses, a DriverObjectsServer ID and an IRQ number;
- the source-file and member-name strings around them (`DmaControlDriverFactory.cpp`, `"HDMACPeri0"`, `m_pcI2CDriver`, …);
- register-bit semantics;
- layout matches with the public Socionext Milbeaut (M10V) Linux drivers.

The decompile is **not always right**. `FUN_403a29b4` is shown as an endless loop, but its disassembly is a normal PL310 clean-by-way that returns. Check anything boot-critical against the disassembly (`d`).

### IRQ numbering
`InterruptServer::AttachInterrupt` (`FUN_40007834`, A) asserts `iIrqNumber < ID_IRQ_MAX (0xE0)` and indexes the table at `0x40181AF8`. `dd_gic` set-config (`FUN_40206a80`, B) also rejects IDs above 0xDF. So the IRQ numbers in the factory tables are raw GIC interrupt IDs: 0-31 are SGIs/PPIs and SPIs start at 32. Each factory struct passes one ID to `FUN_40006c94`/`FUN_40006d68`, which registers a DriverObjectsServer ID (range 0..0x13D), and one to `FUN_40006cd0`/`FUN_40006da4`, which attaches the IRQ. The two are kept apart below.

### Block map

| Base                           | Size / instances                                                                                                                                                                              | Identity                                                                                                                                             | Conf.                                                       | Image         | Key evidence                                                                                                                                                                                                                                                                                                                                                                               |
|--------------------------------|-----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|------------------------------------------------------------------------------------------------------------------------------------------------------|-------------------------------------------------------------|---------------|--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| 0x2C010000                     | 2 × 0x400 (regs +0,4,8,C,10,30,34)                                                                                                                                                            | unknown; possibly a 10-bit ADC (init writes 0x3FF to +0x34)                                                                                          | speculative                                                 | A (dup. in B) | `FUN_4000f114` builds class `FUN_4000f304`: IRQ 0x7D / 0x7E, objID 0xE9/0xEA. Init `FUN_4000f4c0`: +0=0x200 (0x4200 for unit 1), +4=0x2000, +8=0, +C=0, +30=0, +34=0x3FF. ISR `FUN_4000f40c` tests +8 bits 12/11/10 against +C bits 3/2/1                                                                                                                                                  |
| 0x2C011000                     | 10 ch × 0x10                                                                                                                                                                                  | 32-bit reload timer (TMCSR +0, TMR +4, TMRLR1 +8, TMRLR2 +C)                                                                                         | likely                                                      | A+B           | `TimerDriverFactory` `FUN_4001aecc`/`FUN_409d5a14`, class `FUN_4001c050` (`32bitReloadTimerDriver.cpp`). IRQ ch0-7 = 0x80-0x87, ch8 = 0xC8, ch9 = 0xC9; objIDs 0xAC-0xB5. `FUN_4001c320`: TMCSR=0x1002, TMRLR=us*432/16-1 (27 ticks/µs)                                                                                                                                                    |
| 0x2C012000                     | 4 groups × 0x400, 4 ch each                                                                                                                                                                   | PWM / PPG                                                                                                                                            | likely                                                      | A+B           | `FUN_40017e74` → class `FUN_40018fd8`; `PwmDriver.cpp` AttachInterrupt at `FUN_400191b8` follows that class. Per channel: +0x10+0x10n…+0x1C+0x10n and +0x80/+0xA0 arrays; group regs +0,+4,+0x50-0x5C,+0xC0-0xD4,+0x100-0x108,+0x180-0x188; an extra per-group window at 0x2C040000/0x2C050000/0x2C060000/0x2C070000. PWM objIDs 0xB6-0xC5 (0xC5 = `m_pcMasterClock`, 0xBC = `m_pcHdSync`) |
| 0x2C01201C/2C/3C/4C (+0x400·g) | 4 status regs per group                                                                                                                                                                       | PWM group interrupt demux (InterruptMultipleChain)                                                                                                   | likely                                                      | A             | `InterruptDriverFactory` `FUN_400159dc`, class `FUN_40017b80`: group IRQ 0x88, 0x89, 0x8A, 0xC0; virtual sub-IDs 0xE1-0xF0. Firmware bug: the 4th group's chain object reuses the 0x2C01281C.. registers                                                                                                                                                                                   |
| 0x2C013000                     | 4 × 0x400 (regs +0..+0x1C)                                                                                                                                                                    | I2C (Synquacer/Milbeaut F_I2C layout: BSR, BCR, CCR, ADR, DAR, CSR, FSR, BC2R)                                                                       | likely                                                      | A             | `FUN_40014d68` → class `FUN_40015114`. IRQ 0x7B, 0x7C, 0xCA, 0xCB; objIDs 0xEE-0xF1. ID 0xEF is fetched as `m_pcI2CDriver`                                                                                                                                                                                                                                                                 |
| 0x2C014000                     | 6 ch × 0x20 (regs +0,+4,+C,+14)                                                                                                                                                               | Up/down counter ("UDC", encoder input)                                                                                                               | likely                                                      | A             | `FUN_4001ca6c` → class `FUN_4001d0ec`; `UdcDriver.cpp` AttachInterrupt at `FUN_4001d3ac` follows that class. IRQ 0x5C, 0x5D, 0x5E, 0x5F, 0xCC, 0xCD; objIDs 0xFA-0xFF                                                                                                                                                                                                                      |
| 0x2C015000                     | 8 bytes                                                                                                                                                                                       | small converter used by the AF driver: +0 bit0 enable, bit1 status, bits 8-15 field; +4 bits 0-9 value. Possibly a DAC                               | speculative                                                 | A (+B copy)   | `FUN_40010adc`..`FUN_40010b5c`; `FUN_40041738` (AF) sets +0 bit0 and TOP 0xD0000010 bit16                                                                                                                                                                                                                                                                                                  |
| 0x2C018000                     | ~0x190 byte-wide regs                                                                                                                                                                         | HDMI transmitter                                                                                                                                     | verified                                                    | B             | `HdmiControl.cpp` `m_pcHdmiTxDriver` (`0x402710d0`). `FUN_40271760` programs infoframes 0x82/2/13 (AVI) and 0x84/1/10 (audio), then writes 0x2C018122=0x22. Accessors `FUN_4027a460`..                                                                                                                                                                                                     |
| 0x2C020000                     | DMACR + 8 ch × 0x10 (DMACA/B/SA/DA at +0x10+0x10n)                                                                                                                                            | HDMAC0 ("HDMACPeri0")                                                                                                                                | verified (name), likely (layout)                            | A+B           | `DmaControlDriverFactory` `FUN_40010e84`/`FUN_409cf7fc`, class `FUN_400120d4`. IRQ 0x8F-0x96, objIDs 0xC6-0xCD                                                                                                                                                                                                                                                                             |
| 0x2C030000                     | same                                                                                                                                                                                          | HDMAC1 ("HDMACPeri1")                                                                                                                                | verified                                                    | A+B           | IRQ 0x97-0x9E, objIDs 0xCE-0xD5 (0xD3/0xD4 = `m_pcDmaControlDriver1_5/1_6`)                                                                                                                                                                                                                                                                                                                |
| 0x2C080000                     | ctrl +0/+4, per-channel 0x100 blocks (+0x108,+0x114,+0x11C,+0x120)                                                                                                                            | audio interface ("AudioMacro")                                                                                                                       | likely                                                      | B             | `FUN_404ad7e8`..`FUN_404adc74` next to the string "AudioMacro" (`0x404ad75c`)                                                                                                                                                                                                                                                                                                              |
| 0x2C090000                     | 6 ch × 0x10, byte regs                                                                                                                                                                        | Milbeaut USIO/MFS serial (UART/CSIO): SMR 0, SCR 1, ESCR 2, SSR 3, DR 4, BGR 6, FCR0/1 0xC/0xD, FBYTE 0xE/F                                          | likely (layout)                                             | A+B           | `FUN_400e752c` (ch<6, base+ch*0x10); the FCR1 bit0 selects FBYTE1/2 (`FUN_400e7814`); used by `AfSensorCommunicationBase`                                                                                                                                                                                                                                                                  |
| 0x31000000                     | remap @+0, ports @+0x8044, +0x43040, +0x45024                                                                                                                                                 | ARM NIC-301/400 AXI interconnect GPV (`dd_gpv.c`)                                                                                                    | likely                                                      | B             | `FUN_40211652` writes the 8-bit write-only remap reg via a shadow copy at 0x41211DE4 (`"GPV: input param error"`). Boot `FUN_4021ab98` sets remap bits 0xDB; the shutdown path `FUN_40210a34` sets bit 0x10                                                                                                                                                                                |
| 0x32000000                     | +0 index, +0x10 data                                                                                                                                                                          | Denali NAND controller indexed (MAP) data window                                                                                                     | likely                                                      | B             | `FUN_405496b4`, `FUN_4054a224`                                                                                                                                                                                                                                                                                                                                                             |
| 0x32800000                     | ~0x800                                                                                                                                                                                        | Denali-style NAND controller registers (INTR_STATUS0 +0x410, INTR_EN0 +0x420, ECC +0xE0, IDs +0x300/0x310, DMA_ENABLE +0x700, DMA_INTR +0x720/0x730) | likely                                                      | B             | the nearby "MWNF : Nand Flash Controller BLOCK ERASE" strings (`0x4054c2a4`); polls of 0x32800410 for 0x2000 (RST_COMP), 0x80C, 0x100 (ERASE_COMP)                                                                                                                                                                                                                                         |
| 0x33000000                     | XDACS + 4 ch × 0x30 (XDTBC/XDSSA/XDDSA/XDSAC/XDDAC/XDDCC/XDDES/XDDPC/XDDSD)                                                                                                                   | XDMAC0 ("XDMACPeri")                                                                                                                                 | verified (name), likely (layout)                            | A+B           | class `FUN_40012fc8`. IRQ 0x6C-0x6F, objIDs 0xDE-0xE1 (0xDE = `m_pcXdmaControlDriver`)                                                                                                                                                                                                                                                                                                     |
| 0x36000000                     | SDHCI std                                                                                                                                                                                     | SD-card host controller ("SdDriver", `m_pcSdioReg`); `SdBusSwitch.cpp` suggests 2 slots on one host                                                  | likely                                                      | B             | `MediaDriverFactory` `FUN_4035f7b4` → `FUN_4026e56c(obj,0x36000000)`. Accessor `0x4026e6c4` packs the transfer-mode and command regs at +0xC (SDHCI layout)                                                                                                                                                                                                                                |
| 0x37000000                     | SDHCI std (+0x20 buffer, +0x24 present state, +0x28 host/block-gap, +0x2C clock/timeout/reset, +0x30 int status W1C, +0x34/+0x38 int enable, +0x54/+0x58 ADMA err/addr, +0x100/+0x118 vendor) | SDHCI host used for SDIO to the Marvell WLAN module (CMD52/53)                                                                                       | verified (SDHCI semantics)                                  | B             | `FUN_4024a634`..`FUN_4024bcd8`, `FUN_405d9b70`.. Polls: +0x24&3==0 (cmd inhibit), +0x2C bit1 (internal clock stable), +0x2C bits 24-26 self-clear (sw reset). ADMA2 descriptors at 0x30004E00 (attr 0x21/0x23)                                                                                                                                                                             |
| 0x38000000                     | +0x004 ctrl, +0x200/+0x204, +0x400.. (EP regs, 0x20 stride), 0x38008000 (EP buffer), 0x38010000-08 (PHY/link reset), 0x38012008/0C                                                            | USB 2.0 device controller                                                                                                                            | likely                                                      | B             | `FUN_4090e2c4` is called from the `mwusb_initialize` path (`FUN_408bf5b0`). `FUN_4090e260`: if !(0x38010004&1): 0x38010008=1, 0x38010000=3, 25 dummy reads, then 0x38010004=1                                                                                                                                                                                                              |
| 0x3A000000                     | +0x04 start, +0x0C/+0x10 int status/enable, +0x18-0x30 config, +0x28 descriptor ptr, +0x3C-0x4C results                                                                                       | RELC register-list / descriptor engine (`dd_relc.c`)                                                                                                 | verified (name)                                             | B             | `FUN_40210b22` (`"RELC_Start_Sync()"`), `FUN_40210ca2` (`"RELC: input param error"`), ISR `FUN_4021103a`                                                                                                                                                                                                                                                                                   |
| 0x3B000000                     | DMACR + 4 ch × 0x10                                                                                                                                                                           | third HDMAC (unnamed in factory)                                                                                                                     | likely                                                      | A+B           | `FUN_40010e84`, class `FUN_400120d4`. IRQ 0x76-0x79, objIDs 0xD6-0xD9                                                                                                                                                                                                                                                                                                                      |
| 0x3F000000                     | +0x00 (bit0 request, bits 8/16 acks), +0x04 bit0 busy, +0x0C, +0x30, +0x40 (enable bits 0,1,4,6,7)                                                                                            | system/power-domain control with request/ack handshake                                                                                               | speculative (name), verified (bits)                         | B             | `FUN_4023d268`/`FUN_4023d4f8` (with CRG 0xD0001028 bits 1, 0xF0), `FUN_4027045c` (SD), `FUN_4025bd70` (NAND, bit7), `FUN_404af770` (USB, bit6). Boot sets +0x40 bit7                                                                                                                                                                                                                       |
| 0xD0000000                     | +0x04..+0x24 bitfields                                                                                                                                                                        | chip TOP control (`dd_top.c` "Port*_Config", pin/function/mode fields; `ChipSelectControlDriver` class adjacent)                                     | likely                                                      | A+B           | `FUN_4000feac`.., `FUN_4025f438`..`FUN_40260484`. Boot `FUN_4021aa1c`: +4=0xC, +C=0xD4600000, +10=0, +18=0, +20 bits 26-27=1                                                                                                                                                                                                                                                               |
| 0xD0001000                     | +0x00..+0x40                                                                                                                                                                                  | clock/reset generator (CRG/CCU): PLL and divider selects, clock gates                                                                                | verified (clock semantics)                                  | A+B           | `FUN_400ed102`/`FUN_40207096` (1512 MHz/table[+0 bits16-18]), `FUN_400ed25a`/`FUN_402071ee` (+0xC: ≥0x80 → 1512 MHz, else 1188 MHz, /(v&0x7F)+1), `FUN_400ed512` (+0x18 → 1608 MHz). Gates +0x24..+0x34 (bit set = clock off: e.g. "MCLK Supply" clears +0x30 bit21, `FUN_40022190`). Boot values in `FUN_4021aa1c`                                                                        |
| 0xD0002000                     | 5 banks × 0x100, ports 0..0x11 at 4-byte steps                                                                                                                                                | GPIO: PDR +0x000, DDR +0x100, EPCR +0x200, PUD(E/C)R +0x300/+0x400                                                                                   | verified (factory, DDR/PDR use), likely (0x300/0x400 roles) | A+B           | `GPIODriverFactory` `FUN_40013af8`/`FUN_409d0c00`. Board-ID read `FUN_40396b64`                                                                                                                                                                                                                                                                                                            |
| 0xD0003000                     | +0x00..+0x28                                                                                                                                                                                  | RTC (RTCCR at +0)                                                                                                                                    | verified                                                    | B             | `FUN_40222890` ("RTC OSC NG!!", "reg RTCCR = 0x%x"); polls +0 bit7 ==1 and bits 3/4 ==0                                                                                                                                                                                                                                                                                                    |
| 0xD0004000                     | +0x00..+0x24                                                                                                                                                                                  | power-on / wake-source controller (RTC + SW0-SW3 status at +0x08 bits 0-4; counters +0x0C-+0x1C)                                                     | likely                                                      | A+B           | the nearby strings "PowerOnSwitchCount", "SW0..SW3", "SwitchOnStatus" (`0x403608c0`); `FUN_4001fdd8`                                                                                                                                                                                                                                                                                       |
| 0xD0005000                     | +0x00 ctrl, +0x04-0x14 packed TX bytes, +0x18 length, +0x1C bit31 busy                                                                                                                        | serial command packet shifter for the AFE/sensor (KP: the CIS link, +0 bit 30 selects it, frames `81 regHi regLo val`; K-1 II: another device, its CIS is bit-banged on GPIO 0xD0002028/0xD000203C; expo/exp)                                                                                                     | likely                                                      | B             | `FUN_40898c0c`; `FUN_4090d9a4` in the `AfeSerialPacketTransfer.cpp` area busy-waits on 0xD000501C<0                                                                                                                                                                                                                                                                                        |
| 0xD0010000 / 0xD0014000        | 16-bit regs, +0x100.. address regs                                                                                                                                                            | H.264 codec ("RB" IP with its own CPU) core register windows                                                                                         | verified                                                    | B             | `FUN_4035a1f8`.., `FUN_403149ec` (buffer addresses written as DDR−0x40000000), `FUN_402c7880` (`H264CodecDriver.cpp`)                                                                                                                                                                                                                                                                      |
| 0xD0020000                     | +0x00, +0x10                                                                                                                                                                                  | H.264 codec boot/bridge control                                                                                                                      | verified                                                    | B             | `FUN_40312ac0` writes 0x20120910, 7, 0x599EC728, 0x6C677F70, start, then polls (0xD0020000 & 3) == 3. Codec clock gate in CRG +0x40 (`FUN_402c771c`)                                                                                                                                                                                                                                       |
| 0xFFF50000                     | 8 channels × 0x80 at +0x100; per-CPU status +0x80+4·cpu; busy +0x900                                                                                                                          | inter-processor communication unit (IPCU, mailbox + HW semaphore)                                                                                    | verified (behaviour), likely (name)                         | A+B           | see below                                                                                                                                                                                                                                                                                                                                                                                  |
| 0xFFF51000                     | same as XDMAC                                                                                                                                                                                 | XDMAC1                                                                                                                                               | verified (factory)                                          | A+B           | `FUN_40010e84`: IRQ 0xC4-0xC7, objIDs 0xDA-0xDD (0xDA = `m_pcDma`)                                                                                                                                                                                                                                                                                                                         |
| 0xFFF6F000                     | 8 regs (EIMASK, EISRCSEL, EIREQSTA, EIRAWREQSTA, EIREQCLR, EILVL, EIEDG, EISIR)                                                                                                               | external interrupt unit (EXIU), 32 channels                                                                                                          | verified (factory), likely (layout)                         | A             | `InterruptDriverFactory` `FUN_400159dc`, class `FUN_40017580` (`ExternalInterruptDriver.cpp`). ch0-19 → IRQ 0xAC-0xBF, ch20-31 → 0xD0-0xDB; objID = channel number. Each channel is bound to a GPIO driver object                                                                                                                                                                          |

### IPCU / mailbox (0xFFF50000): the inter-processor hardware
- Channel base CB = 0xFFF50100 + ch·0x80, ch = 0..7:
  - CB+0x00 **SRC**: claim by writing `1<<cpu` and reading it back; 0 means free.
  - CB+0x04 MODE (bits 0-2).
  - CB+0x08 SEND (bit0).
  - CB+0x10 DSET (`1<<dest`).
  - CB+0x14 ACK (the receiver writes `1<<cpu`).
  - CB+0x34/0x38 ack status/clear.
  - CB+0x40 data[0]: firmware puts the word count here (max 7); CB+0x44.. carry up to 7 payload words.
- 0xFFF50080 + 4·cpu: per-CPU interrupt status. Low 12 bits = offset of the channel that fired (0x100..0x480 → ch0-7), bit12 = message received, bit13 = ack.
- 0xFFF50900: bit `ch` = channel busy.
- Who uses it:
  - Image A messages as IPCU CPU 13 to CPU 12: `FUN_400d7e54(0xd,0xc,…)` from `FUN_40009280`.
  - Image B messages as CPU 12 to CPU 13: `FUN_4049d49c(0xc,0xd,…)` from `FUN_40467a28`.
  - Receive ISRs are `FUN_400d7f50` (A) and `FUN_4049d598` (B).
  - Each side claims its channel at init (`FUN_4000b80c` scans for SRC==0).
- **Channel 2 (0xFFF50200) is a cross-image spinlock**:
  - Acquire: wait until 0xFFF50900 bit2 == 0, then write SRC = 0x8000 (A, `FUN_400d8364`) or 0x4000 (B, `FUN_4022c538`), with WFE between tries.
  - Release: write 0, then SEV (`FUN_400d8298`, `FUN_402460f0`).
- Shared-memory IPC also uses the strongly-ordered 0x41600000 window: B clears 0x41600000-0x41602FFF in `FUN_4021975c` and the mailbox word 0x416FFFF0 releases the other core.

### Boot-time hardware sequence (image B, `FUN_4021ab98`, verified by disassembly at `0x4021ab98`)
1. Clean D-cache (`FUN_4021952c`), then PL310 clean-by-way (`FUN_403a29b4`).
2. SRAM routine 0x010041DC (load address 0x410147BC) programs **PL310 address filtering**: 0xF8102C04 = 0xD0000000, 0xF8102C00 = 0x40000001. So 0x40000000-0xCFFFFFFF goes to the DDR master port.
3. `FUN_40396b64` reads the board ID from GPIO: port 9 bits 0-1 and port 11 (0xD000202C) bits 3-4, after setting DDR to input and pulls via +0x300/+0x400.
4. `FUN_4021975c` clears the IPC SRAM.
5. `FUN_4021aa1c` sets up CRG and TOP:
   - CRG +0x24 |= 0x700000; +0x1C low byte = 0xEF.
   - Private-timer delay 0x5E4 (`FUN_4021be68`/`FUN_4021be9c` busy-wait on 0xF8100604 == 0).
   - TOP init.
   - +0x1C = 0xAA, delay 0x2741, then GIC setup `FUN_4021a4c8`.
   - +0x1C = 0x20.
   - Gates 0x1024 = 0xFFF4F00, 0x1028 = 0x177FF7, 0x102C = 0xBBDBE7FF, 0x1030 = 0xBF3DDFBA.
   - 0x1000 = 0x4410E0, 0x1004 = 0x2000000, 0x1008 = 0xD000A, 0x100C = 7.
   - Final gates: 0x1024 = 0x300 (board 10) or 0x400300, 0x1028 = 0x37000, 0x102C = 0, 0x1030 = 0x2000B0.
6. GPIO EPCR/pin init: `FUN_4021acd0` if board ID == 10, else `FUN_4021b278`.
7. GPV remap |= 0xDB; 0x3F000040 |= 0x80.
8. 0x416FFFF0 = 1, then SEV (releases the other cores).

GIC SPIs whose priority B sets in `FUN_4021a4c8`:

0x1B,0x1D,0x1E, 0x30,0x3C,0x40-0x48,0x4A-0x51,0x53,0x54,0x56,0x58,0x5A,0x60,0x63-0x65,0x67,0x69,0x76,0x77,0x7B,0x80,0x83,0x84,0x89,0x8A,0x90,0x91,0x93,0x97,0x98,0x9F-0xA1,0xA6|0xAA,0xAC,0xBD-0xBF,0xC2-0xC4,0xC9,0xCB,0xCE,0xCF,0xD4,0xD9-0xDB,0xDC

These match the factory IRQs above, for example 0x76/0x77 HDMAC2, 0x80/0x83/0x84 timers, 0x97/0x98 HDMAC1, 0xC4 XDMAC1, 0xD9-0xDB EXIU.

### Normal-memory windows
- **0x30000000 (16 MB, Normal NC, outside the PL310 DDR filter)**: on-chip SRAM, likely.
  - 0x30004E00 is the SDHCI (0x37000000) ADMA2 descriptor table (`FUN_405dedbc`, `FUN_405ded00` writes 0x37000058 = 0x30004E00).
  - The NAND driver uses 0x30004800-0x30004C20 (`FUN_40549710`, `FUN_4054ac38`) and passes 0x30000000 as a buffer (`FUN_4025bd48`).
  - No use found above about 0x30005000; the other 0x30xxxxxx constants are data.
- **0x34000000 (16 MB, Normal NC)**: no verified pointer use. Every 0x34xxxxxx constant checked is data; 0x341A0000/0x341A0010 are SDIO CMD52 argument templates passed to `FUN_4044ddb0`. Purpose unknown.
- **0xC0000000 (256 MB, Normal NC)**: inside the PL310 DDR filter range (0x40000000-0xCFFFFFFF), so it is almost certainly DRAM, likely the top 256 MB used uncached. No direct code pointer use found: the 0xCxxxxxxx constants are floats (0xC0490FDB = −π) or "−0x40000000" bus-address offsets (`FUN_403149ec`).

### False positives in mmio.json (filtered, with evidence)
- **0xF805F000 (A)**: not an address. The literal at 0x400F5694 is the Thumb-2 instruction `bl #0x400f56a2` (bytes 00 F0 05 F8); the "ldr" hits at 0x400F556A.. come from misaligned disassembly.
- **0x3Fxxxxxx**: everything except page 0x3F000000 (+0,4,8,C,30,40) is float/double constants. Examples: 0x3F800000 = 1.0f, 0x3FF00000/0x3FE00000 = high words of 1.0/0.5, 0x3FC90FDB = π/2, 0x3FE62E42 = ln2. They are never used as a load/store base (`use.json`).
- **0xFFExxxxx/0xFFFxxxxx**: masks and negative ints (0xFFFF0000, 0xFFE00000 = 2 MB mask, 0xFFFFFFF8, …), never a base. The only real devices are 0xFFF50000 (IPCU), 0xFFF51000 (XDMAC1) and 0xFFF6F000 (EXIU); the last appears only as struct fields in `FUN_400159dc`.
- **0x2C0xxxxx beyond 0x2C090000** (0x2C346000, 0x2D…, 0x2E…, 0x2FC90FDB, …): data.
- **Other data constants**: 0x33333333, 0x36363636, 0x3A393837 (ASCII), 0x3B9ACA00 (= 1 000 000 000), and the random 0x31454000/0x324E0000/0x37CE0AC3-style values.


## Imaging pipeline hardware (image B, main application)

Sources and method. Most register maps come from the firmware's own debug dump functions. Each one is a `printf(5|0, 0, "<REGNAME> --- 0x%08x\n", *(u32*)ADDR)` (printf = `FUN_4067ce58` / `FUN_4067c0f4`), so the string gives the name and the load gives the address. Coverage:
- Pairs visible in the Ghidra whole-program decompile were extracted by script.
- Dump code that Ghidra had not split into functions (the F_B2Y sub-dumps and the second half of the IZA dump) was recovered with a linear ARM sweep that tracks register constants; it found 675 IO_ calls (register map in `prime-iv/firmware/notes/pipeline_regs.txt`).
- Base addresses that are not absolute were taken from the driver factories (`BuildPackage`) and the `Create()` functions.

### 1. Block map

| Block (firmware name)                          | Physical base                                                                                                                                                                                                                                                                                                      | Observed extent                                                                                                                                                                                                               | Purpose                                                                                 | Key evidence                                                                                      |
|------------------------------------------------|--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------------------|---------------------------------------------------------------------------------------------------|
| IO_JMILIMG (image-SRAM top)                    | 0x20000000                                                                                                                                                                                                                                                                                                         | +0x004, +0x100, +0x104                                                                                                                                                                                                        | IMGSRMRBSZ (image SRAM ring-buffer size) bits                                           | printed in FUN_40637c00; setters FUN_40636158 (+0x004 bit0) and code at 0x20000104 (2-bit fields) |
| T / DMA-management ("CDmaManagementDriver")    | 0x20010000-0x2001101C                                                                                                                                                                                                                                                                                              | TMIRST, TCKEN, TCFTRG(+0x20), TCFMD(+0x24), TPORTMW/MR, TGACPTC*, TM* (0x20011000..)                                                                                                                                          | imaging-bus DMA and arbiter control; TMIE/TMIF at 0x20010008/0C                         | dump FUN_4028ae70                                                                                 |
| Bus error / monitor interrupts                 | 0x20022000-0x2002A3FF                                                                                                                                                                                                                                                                                              | SDIPHYINTE1 0x20022200 / F 0x20022300; DDRKDE..SDIDDRINTE5 0x20023200-10 / F 0x20023300-10; ARBKDE/ARBUDE 0x20024200/04; SDIMONINTE1/2, AMUPE 0x20025200-08; SDIAXIINTE1/2_0/1 0x20028200, 0x20029200; SDIRBRINTE1 0x2002A200 | DDR/AXI/arbiter error interrupt enable (+0x200) and flag (+0x300) pairs                 | CImageInterruptDriver::Dump FUN_40512bbc                                                          |
| IO_PRO.PROTOP (pre-processing top)             | 0x20040000                                                                                                                                                                                                                                                                                                         | SR, CLKSTP(+4), PROTOPCTL1(+8), FRFMT0-3(+0x10/14), INTCTL(+0x28), VHDINTENB(+0x2C), VHDINTFLG(+0x30), VHSET0-3(+0x34..0x40), VMIVADR/VMIHADR/HMIHADR(+0x48..0x5C), SGVHDINTENB/FLG(+0x74/78), VHDSGCTL(+0x7C)                | Bayer front end: frame format and VD/HD interrupts                                      | CPreProcessDriver dump FUN_402c26ec; FUN_405f1170                                                 |
| IO_PRO LVDS (CProLvdsUnit)                     | 0x20040200                                                                                                                                                                                                                                                                                                         | LVDSTRG, LVDSINTENB(+4), LVDSINTFLG(+8), LVDSCTL1/2(+0x14/18), LVDSCLKS(+0x1C), DATS*(+0x20/24), LHSADD, LHSIZE, SYNCSEL, SEL A-P(+0x38/3C), SAV/EAV/SAB/EAB and M* sync codes (+0x40..0x7C)                                  | LVDS pixel receiver (input from the PPU / Accelerator chip, see sec. 4)                 | dump FUN_4027d548                                                                                 |
| IO_PRO OB / SDC units                          | 0x20040500-0x20040E0C, 0x20045F00, 0x20046000                                                                                                                                                                                                                                                                      | OBL/OBD/OBT INTENB/FLG (+4/+8 in each 0x100 sub-block), SDCINTENB/FLG_0-3                                                                                                                                                     | optical-black clamp and detect units                                                    | FUN_40512bbc                                                                                      |
| IO_PRO InputDramSync                           | 0x20041200                                                                                                                                                                                                                                                                                                         | +0..+0x18                                                                                                                                                                                                                     |                                                                                         | dump FUN_4027e4fc                                                                                 |
| IO_PRO OpticalLevelShift 1st / 2nd             | 0x20041600 / 0x20041A00                                                                                                                                                                                                                                                                                            | 2 regs each                                                                                                                                                                                                                   |                                                                                         | FUN_4027e224 / FUN_4027e334                                                                       |
| IO_PRO.ELF (CProElfFilterUnit)                 | 0x20041800                                                                                                                                                                                                                                                                                                         | ELFTRG, NSLTRG, ELFPAEN, ELFGV(+0xC)..+0x198                                                                                                                                                                                  | ELF filter                                                                              | FUN_4031cb2c (180 fields)                                                                         |
| IO_PRO.FSHD (CProPlaneShadingCorrectUnit)      | 0x20041B00                                                                                                                                                                                                                                                                                                         | FSHDTRG..FSWRIC(+0x88); CS* colour-shading sub-registers +0x50..+0x70                                                                                                                                                         | plane / colour shading correction                                                       | FUN_402c582c                                                                                      |
| IO_PRO ChromaticCorrect                        | 0x20041D00                                                                                                                                                                                                                                                                                                         | +0..+0x44                                                                                                                                                                                                                     |                                                                                         | FUN_402c3420                                                                                      |
| IO_PRO AF detect                               | 0x20042000                                                                                                                                                                                                                                                                                                         | AFINTENB/FLG 0x20042010/14                                                                                                                                                                                                    | AF evaluation                                                                           | FUN_403e546c, FUN_40512bbc                                                                        |
| IO_PRO line / NR-detect                        | 0x20044000                                                                                                                                                                                                                                                                                                         | LINEINTENB/FLG 0x200440A0/A4; NRDINTENB/FLG 0x20044704/08, 0x20044804/08                                                                                                                                                      |                                                                                         | FUN_40512bbc                                                                                      |
| PRO table RAMs                                 | 0x24000000, 0x24004000 (XyShading[0]); 0x24008000, 0x2400C000 (XyShading[1]); 0x24011800, 0x24011A00, 0x24011C00, 0x24011E00, 0x24012000, 0x24012200 (WriteUnit[0..5]); 0x24012400 + i*stride (ReadUnit[i])                                                                                                        |                                                                                                                                                                                                                               | shading-gain and unit tables                                                            | PreProcessDriverFactory FUN_403e7984                                                              |
| **IO_B2Y.F_B2Y** (CColorProcessCoreUnit)       | **0x20060000**                                                                                                                                                                                                                                                                                                     | 0x000-0xBDC                                                                                                                                                                                                                   | Bayer-to-YCbCr core: develop, colour, tone, YC, NR, edge                                | sec. 2                                                                                            |
| IO_B2Y bus / IO                                | 0x20061000                                                                                                                                                                                                                                                                                                         | AXI ctl/sts/md 0x00-0x2C, REQMSK 0x30-0x48, YINTE/YINTF 0x80/0x84, LINTLV1/2, LINTSEL, DINSEL, B2YMODE(0x98), EXCLKS                                                                                                          | B2Y DMA ports and interrupts                                                            | CColorProcessDriver::Dump FUN_4027fc2c                                                            |
| IO_B2Y.YR (CColorProcessReadUnit)              | 0x20061100                                                                                                                                                                                                                                                                                                         | YRTRG..YREXBKE(+0x4C), incl. PDICTL/PDIHSTA/PDIVSTA/PDIHSIZ/PDIVSIZ                                                                                                                                                           | Bayer read DMA from DRAM                                                                | FUN_404492a0 and dump at 0x4027eab0                                                               |
| IO_B2Y.YW (CColorProcessWriteUnit)             | 0x20061200                                                                                                                                                                                                                                                                                                         | YWTRG..YWRBREN(+0x1CC); YW0/1/2 addresses A00..A23, HRSZ/VRSZ resize, TRM trim, DRC 0x20061380-0x2006139C, histogram YWHST*                                                                                                   | 3 YCbCr write DMA channels with resize/trim                                             | FUN_40274d1c                                                                                      |
| IO_ELA (CNoiseExtractDriver)                   | 0x20062100                                                                                                                                                                                                                                                                                                         | ELAINTE/F +0/+4, ELATRG +0x10..LCOMEN +0x1CC                                                                                                                                                                                  | noise extract                                                                           | FUN_40301ff4                                                                                      |
| B2Y table RAMs                                 | 0x24120800 (tone-control table); 0x24122400/2800/2C00/3000 (4 x 0x400 gamma); 0x24123500/3600/3700/3800 (4 x 0x100 gamma); 0x24124800 (0x400), 0x24124C00 (0x200), 0x24125000 (0x400), 0x24125400 (0x200) (edge); 0x24125800 (0x1BA bytes, coordinate scale); 0x24128000 (read by an LV IRQ path, purpose unknown) |                                                                                                                                                                                                                               | LUT SRAMs loaded with memcpy                                                            | sec. 3                                                                                            |
| **IO_IZA / IIP** ("MultipleImageProcess", MPI) | **0x20080000**                                                                                                                                                                                                                                                                                                     | IZACTL0-2 +0..8, INTEN0/1 +0xC/+0x10, INTIZ0/1 +0x14/+0x18, PFTREWT*, PDC*, LKSL_CTL +0x90, LINE_VAL_INT_SL2-6, AXICTL +0xB0..0xC4, AXR/AXW/AHB STS, ACESEN0 +0xD4, HISTMAX +0x100, MAX/MIN/ADDMON +0x120..0x180              | descriptor-driven multi-unit image processor (affine, CSC, LUT, blend, store, ...)      | FUN_409d87b8 stores 0x20080000 at drv+0x10; dump FUN_40637c00                                     |
| IO_IIP.PIXFMTTBL                               | 0x20080200                                                                                                                                                                                                                                                                                                         | 16 entries x 0x40                                                                                                                                                                                                             | pixel-format table                                                                      | FUN_40639fd4 (`&IO_IIP.PIXFMTTBL[i]` = i*0x40 + 0x20080200)                                       |
| IIP unit-information table                     | 0x20080800-0x20080BBF                                                                                                                                                                                                                                                                                              | 28 slots of 0x20                                                                                                                                                                                                              | per-unit slot, see list below                                                           | FUN_402f4c20                                                                                      |
| IIP second window                              | 0x24100000                                                                                                                                                                                                                                                                                                         |                                                                                                                                                                                                                               | stored at drv+0x14; probably IIP SRAM                                                   | FUN_409d87b8                                                                                      |
| CSuppreDriver                                  | 0x200A0000                                                                                                                                                                                                                                                                                                         | +0..+0x2FC; SPRICE/SPRICF +8/+0xC                                                                                                                                                                                             | "Suppre" unit (purpose not established)                                                 | FUN_4040ddb4                                                                                      |
| Display                                        | 0x200C0000-0x200C7FFF                                                                                                                                                                                                                                                                                              | HDMI_INTE/F 0x200C1110/14; LCD_INTE/F 0x200C5110/14                                                                                                                                                                           | LCD and HDMI output controllers plus display DMA (0x200C2000: DiplayDmaDriverBase.cpp)  | FUN_40512bbc; cppmmio                                                                             |
| CTransRectDriver ("XCH")                       | 0x200D0000                                                                                                                                                                                                                                                                                                         | SR, XCHICE +4, XCHICF +8, two channels of XTRG/XDTYPE/XMD/.../XSA/XDA at +0x0C and +0x50                                                                                                                                      | rectangle transform / resize engine used by Resize/FrontResize/BackResize pipe services | FUN_402ff9d8                                                                                      |
| CRawCodecDriver                                | 0x200E0000                                                                                                                                                                                                                                                                                                         | RCTL0/1, COND, RINTF +0xC, RINTE +0x40, H/V/DSIZE, MSA/MDA, CODE0-E +0x80.., LEN0-E +0xA0..                                                                                                                                   | RAW (PEF/DNG) compression codec, Huffman-like code/length tables                        | FUN_4030014c                                                                                      |
| IO_MPO                                         | 0x20120000                                                                                                                                                                                                                                                                                                         | SR, DPEN, MPOTRG, ULPSTRG, int enable +0x200..0x20C, flags +0x300..0x30C, IDFMT/HSIZE/VSIZE/YSA/CSA +0x400.., NLANE +0x800, VC/DT +0xA00, frame/line timing +0xB00..                                                          | MIPI CSI-2 style output port                                                            | dump FUN_4028e658                                                                                 |
| JPEG codec (CJpegCodecDriver)                  | 0x24138000                                                                                                                                                                                                                                                                                                         | core JPMODE..JPDNLSET 0x000-0x03C (JPINTSET +0x28, JPINTSTA +0x2C); 0x100 and 0x140 table windows; wrapper JICTL..JCSCCC2_2 0x400-0x4D4 (JINT +0x480, JINTEN +0x484); SLP +0x500                                              | JPEG encoder and decoder                                                                | FUN_40301540                                                                                      |
| AhipDriver                                     | 0x24140000-0x24141FFF                                                                                                                                                                                                                                                                                              |                                                                                                                                                                                                                               | unknown ("AHIP")                                                                        | cppmmio                                                                                           |
| H.264 codec subsystem                          | 0xD0010000-0xD003FFFF                                                                                                                                                                                                                                                                                              | control 0xD0010000-0x134 (int regs 0xD0010034/38/44/48); 0xD0014000-0x108; CPU control 0xD0020000; load address 0xD0020010; download window 0xD0030000                                                                        | H.264 encode/decode engine with its own embedded CPU (sec. 5)                           | FUN_40312b58, FUN_40312ac0, FUN_4035a1xx-4xx                                                      |
| Clock / reset control                          | 0xD0001000                                                                                                                                                                                                                                                                                                         | JPGCLK 0xD0001004, CLKSEL_C 0xD0001008, CLKSTOP_C 0xD000102C, XCHAX 0xD0001030, 0xD0001034 bit5                                                                                                                               | per-block clock select and gating                                                       | FUN_4027fc2c, FUN_40301540, FUN_4067e4c0                                                          |

IIP unit-information slots (FUN_402f4c20; IDs in enum order):

| ID    | Unit             | Slot address                                   |
|-------|------------------|------------------------------------------------|
| 0-2   | 1DLoader0-2      | 0x20080800, 0x20080820, 0x20080840             |
| 3     | Spf              | 0x20080880                                     |
| 4-6   | Affine0-2        | 0x200808A0, 0x200808C0, 0x200808E0             |
| 7     | FreeRect0        | 0x20080900                                     |
| 8     | FreeRect1        | 0x20080AC0                                     |
| 9     | Monitor          | 0x20080920 (histograms A/B/C into 0x24110000)  |
| 10-11 | Store0/1 (Cache) | 0x20080940, 0x20080960                         |
| 12-15 | Store2-5 (Sdram) | 0x20080980, 0x200809A0, 0x200809C0, 0x200809E0 |
| 16    | Store6_Sdram     | 0x20080BA0                                     |
| 17-18 | Csc0/1           | 0x20080A00, 0x20080A20                         |
| 19-20 | Csc2/3           | 0x20080B60, 0x20080B80                         |
| 21    | Lut              | 0x20080A40                                     |
| 22    | Gpc              | 0x20080A60                                     |
| 23    | Blend            | 0x20080A80                                     |
| 24-27 | CacheFlow0-3     | 0x20080AE0, 0x20080B00, 0x20080B20, 0x20080B40 |

The per-unit parameter objects (CColorSpaceConversionUnit, CAffineUnit and so on) are not MMIO. Their dumps print "header 0" and "header 1" followed by fields through `*(obj+4)+off`, and the setters (e.g. FUN_402cc0b0..) write through that pointer. They are parameter blocks in memory that the IIP fetches. Where they live is not pinned.

### 2. F_B2Y (0x20060000) layout, by dump sub-section

| Offset      | Section (dump function header) | Registers                                                                                                                                                  |
|-------------|--------------------------------|------------------------------------------------------------------------------------------------------------------------------------------------------------|
| 0x000-0x00C | DumpGeneral                    | CNTL, B2YFLAG, B2YINTE(+8), B2YINTF(+0xC)                                                                                                                  |
| 0x020       | DumpDeknee                     | DKNCTL                                                                                                                                                     |
| 0x040-0x058 | DumpDekneeBayerOperation       | OFSTRR/BB(+0x40), OFSTGR/GB(+0x44), BLSFT(+0x48), WBGARR/BB(+0x4C), WBGAGR/GB(+0x50), WBLVRR/BB(+0x54), WBLVGR/GB(+0x58) (black offset, WB gain, WB level) |
| 0x060-0x068 | DumpColorInterpolation         | ADIP1-3                                                                                                                                                    |
| 0x080-0x0D4 | DumpColorMatrixUnit0           | CCCTL(+0x80), **CC1-CC5 (+0xA0..+0xB0) = 3x3 colour matrix**, CCYBOF1/2, CCYBGA1/2, CCYBBD, CCYC1(+0xD4)                                                   |
| 0x400-0x768 | DumpMultiaxialColorCorrect     | MCYC1-5, MCB1AB..MCB4CD, MCID1-4, MCKA..MCKL / MCLA..MCLL, MCYCBALP/OF/GA/BD                                                                               |
| 0x800-0x81C | DumpToneGamma                  | TGCTL(+0x800), GAMLVRG(+0x804), GAMLVB(+0x808), TCTBLCTL(+0x80C), TCYC(+0x810), TCEP1/2(+0x818/81C)                                                        |
| 0x840-0x860 | DumpYcConversion               | **YC1-YC5 (+0x840..+0x850) = RGB->YCbCr matrix**, YBLEND(+0x860)                                                                                           |
| 0x880-0x888 | DumpLuminanceNr                | NRCTL, NROF, NRBD                                                                                                                                          |
| 0x900-0xB24 | DumpEdgeEnhancement            | EGHW* 0x900-0x940, EGLW* 0x980-0x9C0, EGMP* 0xA00-0xA14, EGCMP* 0xA20-0xA30, CRVA/CRVB 0xA80/84, YBCRV* 0xAC0-0xAE0, EGCRV* 0xB00-0xB24                    |
| 0xBA0-0xBB8 | DumpColorLpf                   | CLPFCTL, CLPFK01/23, CLPFOF/GA/BD                                                                                                                          |
| 0xBC0-0xBD0 | DumpChromaSuppress             | CSYCTL, CSYOF, CSYGA1/2, CSYBD                                                                                                                             |
| 0xBD8-0xBDC | DumpYCbCrOperation             | CFIX, COF                                                                                                                                                  |

The full name-to-address list (219 F_B2Y fields plus YR, YW, DRC, PRO, ELA and IZA) is in `prime-iv/firmware/notes/pipeline_regs.txt`.

### 3. Where the tone curves and colour matrices go

All three services below write to the B2Y core, CColorProcessCoreUnit at 0x20060000. Capturing them needs only an MMIO and SRAM write log.

**Colour matrix: ColorMatrixService, FUN_40229818 (UpdateParameter)**
- FUN_404fd944 packs 9 values into twelve-bit fields. These go to CC1 (0x200600A0) = m0 | m1<<16, CC2 (0x200600A4) = m2 | m3<<16, CC3 (0x200600A8), CC4 (0x200600AC), and CC5 (0x200600B0) = m8. The values come from an int32[9] at service+0xC.
- FUN_404fda74, FUN_404fdae4 and FUN_404fdb54 program CCYBOF, CCYBGA and CCYBBD (0x200600C0-0x200600D0). A direct write sets CCYC1 (0x200600D4).
- The matrix is composed in FUN_402295ec:
  1. ROM Q13 3x3 matrices are multiplied with rounding (FUN_40229564, `(x+0x1000)>>13`). One operand is the ROM matrix at 0x40B1BD62, which sits just after the filter-effect pool (nine luma-only 3x3 Q13 matrices at 0x40B1BCC0).
  2. The product is scaled by g = (u16 gain at service+0x3C * k) >> 8, with k from {0x40, 0x5B, 0x80, 0xB5, 0x100} (half-stop steps), then `>>12`.
  3. The diagonal is recomputed so that every row sums to 2g, which keeps white neutral.
  4. Each value is clamped to signed 12 bits [-0x800, 0x7FF].
- So the hardware takes signed 12-bit coefficients whose unity is 2g; with full gain that is 512. A log of writes to 0x200600A0-B0 gives the final per-shot matrix directly.

**RGB to YCbCr matrix: YCbCrMatrixService, FUN_40234e24**
- FUN_404ffe18 writes nine-bit fields to YC1-YC5 (0x20060840-0x20060850) in the same packing.
- YBLEND (0x20060860) is also written.

**Tone curve (FUN_402320FC): GammaService**
- FUN_402326f8 (Initialize) runs FUN_402320FC into pwBufferGammaTemp.
- FUN_40232068 converts the 256 x 14-bit curve to 8-bit (`v>>6`, clamped to 255). It can optionally remap through the 16385-entry curve at 0x40B346D4 first. It also builds a 0x400-byte companion table derived from the differences between neighbouring entries.
- FUN_4023341c (UpdateParameter) does three things:
  - sets TGCTL bits through FUN_404ffaf4, b20, b4c, b78 and ba4;
  - memcpys four 0x100-byte tables to **0x24123500, 0x24123600, 0x24123700, 0x24123800**;
  - copies four 0x400-byte tables to **0x24122400, 0x24122800, 0x24122C00, 0x24123000** (FUN_406833b0).

**Tone control (a separate curve): ToneControlService, FUN_40231d9c**
- Writes TGCTL bits 0, 1 and 4 (0x20060800) and TCTBLCTL (0x2006080C).
- Writes TCYC (0x20060810), TCEP1/2 (0x20060818/1C), and GAMLVRG/GAMLVB (0x20060804/08).
- Copies `*(u16*)(svc+0x826)` x 2 bytes from svc+0x10 to **0x24120800** (address returned by FUN_404ffaec).

**Edge and coordinate tables**
- EdgeEnhancementService FUN_402302b0 fills 0x24124800 (0x400 bytes), 0x24124C00 (0x200), 0x24125000 (0x400) and 0x24125400 (0x200).
- CoordinateScaleService FUN_4022edec writes 0x1BA bytes to 0x24125800.

**IIP CSC (`CColorSpaceConversionUnit::Dump`, string 0x402CBD18, function FUN_402cbb50)**
- This is the IIP colour-space-conversion unit (CSCTOPCNF, CSCK[4][2], MDSEL, ALPSEL, ALPVAL).
- It is programmed through an in-memory parameter block, not through MMIO, so an MMIO log alone will not capture it.
- It belongs to the multi-image, resize and playback paths. The still-image colour matrix is the B2Y CC matrix above.

### 4. Sensor path and the Accelerator unit (PPU)

- Sensor data does not enter this SoC directly. A set of PPU drivers exists: PPUSlvsEcImageInputDriver, PPUMipiInputDriver, PPULvdsImageInputDriver, PPULvdsAeInputDriver, PPULvdsOutputDriver, PPUCaptureIsp/Pdsp/SystemDriver, PPUControl*RegDriver, PPUNRTuningService. Their register blocks (PPU_ISP_REG, PPU_PDSP_REG, PPU_SYSTEM_REG, ...) are reached through PPUControlSpiDriver over SIO/SPI with DMA. The receive and send DMA drivers have IDs 0xCF and 0xD0. A handshake external interrupt, attach id 0xDA, is wired in Create FUN_405cce80.
- This is the external "Accelerator unit" chip. It probably receives SLVS-EC from the sensor and sends pixels to PRIME IV over LVDS, which lands in CProLvdsUnit at 0x20040200 and then the PRO chain.
- No PPU firmware download was found. Its registers are written over SPI, and each access waits on an event flag with a 1000 ms timeout (e.g. the "PPU_SYSTEM_REG TIMEOUT" print at FUN near line 734477; FUN_4067ba20(..., 1000)). A timeout only prints and continues.
- One SPI frame (verified statically and in the emulator): FUN_405CD318 arms HDMAC1 ch1 (receive, CONFA 0x2C030020) and ch2 (send), drops the chip select, marks the queue entry in flight (status 4), and only then FUN_405D8410 sets MFS ch4 SCR TXE|RXE (0x405D8418). The receive completion is GIC 0x98 (B table 0x41011880[0x98] = 0x40219F54 -> FUN_405CD77C: CONFB SS = 5 -> status 8 -> event 0x1200001 to the waiter FUN_4051A43C). A completion before status 4 leaves the entry stuck, which is what the 1 s timeout reports. The 0xDA interrupt only dispatches queued type-8 entries; boot and live view did not need it.
- Live view needs, besides the PPU: VD on GIC 0x41 (PRO VHDINTFLG 0x20040030, event 0x80000001), the YW end on GIC 0x51 (YINTF 0x20061084 bit 7, LV flag 0x8000000), the IZA LV job's port 1 (the Vram the GUI flips right after the job starts, FUN_4066CC68; the LV job has IZACTL1 bit 15 set, FUN_40636740, and loads the same unit slots 5 and 12 as playback's rotate), the ReleaseService shutter-open event 0x400007 (FUN_4026232C -> listener FUN_40261A68), the aperture ack GPIO 0xD0002038 bit 7 (FUN_4057FB8C: in the release-drive task FUN_4057FE10, flag 0x800 via FUN_4057FD08, it sends CpuCom cmd 7, raises port 0x7d 0xD000202C bit 6 and waits for 0x53 0xD0002018 bit 3, raises port 0x7e 0xD000202C bit 7, then polls 0x96 high then low with no timeout; port 0x7e is cleared again by the shutter-close flag 0x100 (FUN_4057C140) and mirror-down flag 0x10 branches, static; the aperture drive ends with event 0x40000B, which clears ReleaseService +0x3B that PermitShutterOpen waits on), SRIC ready 0xD0002028 bit 7 and an M100 decision (0xD0002044 bit 2, A FUN_4003FCC4). The board's mocks for each are listed in [EMULATION.md](../emulator/EMULATION.md).
- Live view image processing (MMIO logs of LV sessions; FACT unless marked). Every frame (about 4 fps in emulation) the chain is restarted: LVDS 0x20040200 = 1, B2Y YRTRG 0x20061100 = 1 (FUN_405b28ec / FUN_405b82c4), PWCH6 0x20044F00 = 1 (AE/AWB statistics to 0xA639B800), 0x20040300 = 1, then the IZA job 0x48005 (FUN_40303714). B2Y develops sensor-direct (PRCH not started, DINSEL 0x20061094 = 1, YRIMGSEL 0x31400), window PDIHSTA/VSTA 10/9, 2444x978 (KP 2000x800 at 23,9; INF: a 1/3 H x 1/5 V readout), into the YW0 ring (4 banks, pitch 0x9C0); the IZA job resizes YW0 bank 0 into the 720x480 Vram. Before each YRTRG the firmware writes WBGARR/WBGAGR 0x2006004C/50 (FUN_405ad810 from FUN_405ad984) and memcpys the tone (0x24120800) and gamma (0x24123500-0x24123800) tables; the colour matrix CC1-5 0x200600A0-B0, CCCTL 0x20060080 and 0x20060BD4 are written at LV start and on each Custom Image change (ColorMatrixService FUN_40229818, YCbCrOperationService FUN_40233d14). K-1 II LV white balance: FUN_405ad810 copies LiveViewService +0x8508 (gains; +0x8510 offsets, +0x8518 clips, set to 0x100 / 0 / 0xFFF by the constructor FUN_4044a43c) to the B2Y driver (FUN_40447e18 etc.). FUN_405b2324, called at each LV start, sets +0x8508 = AWB adjust gains (+0x73C, chosen by readout mode) x the u16[4] at FUN_4038dbdc()+0x44 (0x40AE983C, in the firmware image) >> 18, only while 0x412040B8 is 0, then sets that flag; nothing clears it (store watch from boot; the 33 functions that use the 0x41204038 global). That is only the LV-start value (0x218 / 0x100 / 0x100 / 0x1A7): once LV runs its 3A, the AWB result goes to +0x8508 too (FUN_4062e8a4, see 4c), so the K-1 II LV white balance does follow AWB and the WB setting [EMU]. The per-frame restart above (FUN_405b28ec) was an emulator artefact: FUN_405ad5c0 asks for it when the PPU's optical-black levels are abnormal (`AbnormalObB2`), and the board's PPU answered zeros (4c). The KP's matching FUN_40673b1c reads its three sets through a pointer at +0x9438 (a 3A result), and its WBGARR follows the presets with a ramp (FUN_40956344).
- A still (viewfinder) additionally needs, in order (dynamic in the emulator): ReleaseCheck FUN_402BD9B8's gate (+0xF0/+0xF1 from A's shared state; in live view +0xF1 = 1 sends it to wait for +0xE8 at 0x402BDC38), the drive events 0x400001/0x400004/0x400005/0x400018/0x400002 to listener FUN_40261A68, VD bit 4 (CaptureBayer FUN_40384604), the readout end (OBD0 event 0x80000007 + PRO PWCH0 0x80000013 on GIC 0x40) after the PPU OB read (CaptureWorkerService event 0x30C0006, 30 ms sleep, else CaptureBayerService.cpp:2795 m_PpuObReadComp), ProPipe's PWCH6 pass (0x80000019), B2Y development (YINTF, ColorProcessPipe flag 0xC000), three JPEG encodes per picture (two counting rate passes with JCODSV = 0, then the final into the buffer; quant tables at JPEG +0x100/+0x140), and the Exif writer ImageContentsWriteService, whose MakerNote tag 0x404 (FUN_404E6E10) dereferences a ShootingInformation that stayed NULL in the emulator. The instant review (mode 4) shows B2Y's second output YW1 (720x480 4:2:2 preview, YW1A00 0x200612C0 / YW1A10 0x200612D0, pitch YW1DEF 0x20061300, written as two 360-px strips), copied by XCH mode 6 into the buffer the JPEG preview pass also reads; ViewLastImage FUN_408D35A4 (same size: FUN_408D33FC) turns it into 4:2:0 with XCH mode 6 (Y) and mode 1 (CbCr, line mask +0x24 = 0xAAAAAAAA, inferred), and FUN_402EC568 / FUN_402ECF34 copy it to the Vram. B also sends image A a "Sequence request" (CC-comm 0x71, byte 0x40; A's FUN_40092044 keeps it at +0xF6); until A's release sequence ends it, A's 24 Hz tick (FUN_40001AEC, test FUN_40001A54) skips the key scan.
- Sensor and AFE control: ImageSensorDriver uses a serial port at 0xD0005000. FUN_4046a030 spins on `while ((int)[0xD000501C] < 0)`.
- HD/VD timing: SynchronousSignalDriver FUN_404694dc uses PWM/timer objects with driver IDs 0xBC and 0xAF and attaches an interrupt listener with id 0x83 (likely the VD interrupt).

### 4a. The raw Bayer buffer and the RAW codec (K-1 II and KP stills)

Labels: [FACT] = MMIO log of a still or a disassembly; [EMU] = shown in the emulator with a DNG's raw data as the sensor (`sensor-raw`); [INF] = inference.
- The readout writes the frame with PRO write channel PWCH0 (TRG 0x20044900, PWS +4 = 0 = write unit 0) to PWSA 0x2004491C = 0xA9BC5440 at pitch PWLSIZE 0x20044920 = 14784, PTRMVW 0x20044158 = 4950 lines of PTRMHW 0x2004415C = 7392 u16 samples, 14-bit (P2MCTL bits 21:20 = 3), black 64 (P2MOFS 0x2004410C). That is the DNG's stored raw frame (7392x4950, BlackLevel 64, CFA RGGB at (0,0)) [FACT for the geometry; EMU: copying a DNG's raw there gives PEF and DNG files that decode back to it]. The development passes read the same buffer from 106 lines earlier (0xA9A46AC0); the B2Y crop then starts at DNG raw (14, 28) = DefaultCrop origin [FACT, arithmetic].
- KP still: two write channels. PWS +4 names the trim unit (0x20044100 + s·0x100: PTRMVS +0x50 first sensor line, PTRMVW +0x58, PTRMHW +0x5C) [FACT values; INF meaning of PWS and PTRMVS]. PWCH0 (s 0, line 119) writes to 0x6FAA4400 and PWCH1 (s 1, line 118) to 0x6FAA1440, each 2030 lines of 6112 samples at PWLSIZE 24448 = two lines: together one 6112x4060 frame at 0x6FAA1440, the even lines from PWCH1 [FACT]. That is the KP DNG's stored frame (6112x4060, BlackLevel 64 at ISO 200, RGGB) and the DNG encode reads it there: HSIZE 6112, VSIZE 4060, MSA 0x6FAA1440 [FACT; EMU: with the frame copied that way the emulated DNG's raw strip is byte-identical to the camera's own `IKP13537.DNG`, and the PEF decodes back to it]. The development is one strip, PRCH0/PRCH1 = even/odd lines from the frame's line 0 (PRSA 0x6FAA1440 / 0x6FAA4400, PRLSIZE 24448, PRVSIZE 2030, PRHSIZE 12224), B2Y window 6022x4016 at (60, 44) in the frame; the camera's own full-size JPEG lines up with the raw at (60, 44), not at the DNG's DefaultCropOrigin (6, 16) [FACT, MMIO and image correlation at 4-pixel steps]. The KP writes no YW1TRMH (0x20061368) [FACT].
- RAW codec 0x200E0000: RCTL1 +4 bit 0 starts it and only FUN_402853A4(1) (called at 0x40300048) sets it; the stop call at 0x40300080 is dead because FUN_402853C0 always returns 0, and every other field setter of +4 is a read-modify-write, so the hardware must clear the bit itself [FACT disassembly; INF self-clear]. CCNT +0x60 bits [28:0] is the output byte count (FUN_40285BD0, read by FUN_403000AC) [FACT].
- Encode (RCTL1 bit 10 = 0) for a RAW file, from RawCodecPipeService EncodeRaw FUN_402A3A6C via FUN_402FFC1C: HSIZE +0x44 = 7392, VSIZE +0x48 = 4950, MSA +0x50 = the readout buffer (samples contiguous: pitch = HSIZE x 2), MDA +0x54, CLMT +0x5C = 73,180,800 (the uncompressed size), 15 CODE/LEN pairs (12-bit code << 4) [FACT]. PEF: RCTL1 0x01, DEFINIT +0x58 = 0; DNG: RCTL1 0xC1 (bit 7 from cfg+0x1C via FUN_40285454, bit 6 from cfg+0x1F via FUN_40285428), DEFINIT 0x2000 [FACT]. The stream is Huffman DPCM with JPEG-style magnitude bits: PEF predicts from the same-colour sample two columns left and columns 0/1 from two rows up (dcraw's `pentax_load_raw`); DNG is lossless JPEG predictor 1 with two components (columns 0/1 from the row above, first row from 2^13) with 0xFF00 stuffing, and the firmware writes the SOF3/DHT/SOS header and EOI around it [EMU: the emulated DNG's raw strip, header included, is byte-identical to the camera's own DNG of the same frame; which of bits 7/6 selects which part is INF]. The PEF MakerNote tag 0x220 (HuffmanTable) holds the same table [FACT].
- Console: `[RawCodec] ## RAW ENCODE OK ( N MB) P percent ##`: N follows CCNT (0 when the codec wrote nothing, 45 / 46 for the PEF / DNG of a real frame) [EMU]; P (003 / 005) is not understood.

### 4b. Development of a still: PRO read and B2Y (K-1 II)

Labels as in 4a. Driver: ColorProcessPipeService FUN_4029DAC4 message 0x600002 runs one B2Y pass per vertical strip (two for a full-size still) and waits for the YW done flags (0x4000 YW0, 0x8000 YW1) before it programs the next strip [FACT].
- Input: PRO read DMA PRCH0 (0x20045600, even lines) and PRCH1 (0x20045700, odd lines), started 1 ms after B2Y YRTRG: PRSA +0x1C = buffer line 0 / 1 of the strip's first column, PRLSIZE +0x20 = 2 lines, PRVSIZE +0x24 = 2528 line pairs, PRHSIZE +0x28 = 7616 / 7488 bytes (3808 / 3744 px; strip 2 starts at column 3648). Read unit 0 M2PBSFT 0x20045018 = 0x102, optical level shift PZSFTA2 0x20041A04 = 0x7F0, B2Y DINSEL 0x20061094 = 1 (direct from PRO) [FACT]. INF: 14 -> 12 bit (>> 2) and black -16 at 12 bits (= 64 >> 2) [EMU: with these the development matches the camera's colours].
- Window: PDIHSTA/PDIVSTA 14 / 134, PDIHSIZ 3776 / 3720, PDIVSIZ 4922 [FACT]; = DNG crop origin (14, 28) to the ActiveArea's right and bottom edges [FACT, arithmetic]. YW0 strip 2 skips 64 columns (YW0HTRM 0x0E800040), YW1 strip 2 starts 3 columns in (YW1TRMH 0x01680003), so the strips join at output column 3712 / 360 [FACT; EMU: no seam].
- Core: WBGARR 0x2006004C = B << 16 | R, WBGAGR = Gb << 16 | Gr, 256 = 1.0; CC1-CC5 a 3x3 matrix of 12-bit signed /256 (rows sum to 256); YC1-YC5 = BT.601 full range; 8-bit gamma LUTs at 0x24123500/3600/3700/3800 (four identical copies); tone-control gain table 0x24120800 (u16, 0x1000 = 1.0) [FACT values; EMU: a host model with exactly these gives the camera's colours, about 0.5 EV darker].
- What the settings change [FACT, MMIO logs]: white balance only WBGARR/WBGAGR (AWB with no statistics = the Daylight gains 0x01A8021A); Custom Image the CC matrix, 0x20060BD4 (0x100 for Monochrome) and the gamma/edge tables; Shadow Correction the tone table (Low: 0x17D4 at index 0 falling to 0x1000 at index 130; Auto: flat on this frame); ISO 400 with Highlight Correction a gamma LUT that rises faster (first steps 0, 8, 15, 23 against 0, 6, 11, 15 at ISO 100 Bright).
- Outputs: YW0 = the main JPEG input (7424 pitch, the encoder takes 7360x4912), YW1 = the 720x480 preview, which XCH copies to the JPEG preview input and IZA resizes (one format-0 job, both planes) into the 160x120 thumbnail. The WB and Custom Image screens re-run both strips on the last raw at every cursor move [FACT].

### 4c. AE/AWB statistics: unit 0x20044000 and PWCH6 (both bodies)

Labels as in 4a. Evidence and scripts: the stats notes (`static/STATS.md`, `rt/TRACE.md`).
- Output [FACT, the firmware's only reader, converter FUN_403c2884 (KP FUN_4057e72c, same code), 6 loads per block]: at PWCH6 PWSA 0x20044F1C (PWLSIZE 0), per block row `u32 Ysum[W]`, then W records `{u32 N, Rsum, Gsum, Bsum}`, 20 bytes per block. Sums over 2x2 RGGB quads of 12-bit samples, G = (Gr + Gb + 1) >> 1, Y = (0x4D R + 0x4B Gr + 0x4B Gb + 0x1D B + 128) >> 8 (weights AEYK* +0x28..+0x34). The converter makes 12-bit block means (sum - N x black) / N x gain (0x2000 = 1.0), clipped at 0xFFF, into u16 planes Y/R/G/G/B plus a u32 copy of N.
- Proof [FACT]: these formulas over the raw frame of `IMK12675.DNG`, with the capture grid below, reproduce the camera's own converted statistics in that DNG's MakerNote tag 0x0405 in 4096/4096 blocks (Y, R, G, B) [EMU: the board's model of this unit gives a DNG whose tag 0x0405 is byte-identical to the camera's].
- Registers [FACT, setters FUN_4027abcc..af14 from SetupAeAwb FUN_405f34bc / UpdateAeAwb FUN_405f3664]: +4 AEAWBCTL = 2; +8 / +0xC origin V (lines) / H (pixels); +0x10 / +0x14 block height / width; +0x18 / +0x1C block counts V / H (7 bits); +0x20 / +0x24 AE / AWB valid window (V low half, H high half; always = the block); +0x38..+0x50 seven 8-bit lo/hi limits (0 / 0xFF), +0x60..+0x70 an RGB->YCbCr matrix (names by order only). PWCH6 +4 bit 0 = source (1 = memory via PRCH0/PRCH1 in a still, 0 = the sensor in LV).
- Grids [FACT, MMIO]: K-1 II still 64 x 64 blocks of 114 px x 38 lines from (46, 78), input = PRCH0/1 every 4th row pair of the readout buffer (PRSA 106 lines above the frame), black included (the firmware subtracts 16); KP still 64 x 62 blocks of 94 px x 32 lines from (60, 30), PRCH0/1 at the frame's lines 0/1 with PRLSIZE 4 lines [EMU: the board's KP DNG has tag 0x0405 equal to the camera's own `IKP13537.DNG`, 3968/3968 blocks]; K-1 II LV 32 x 32 of 76 x 30 from (16, 18), 5-buffer ring from 0xA6391000 (0x5400 apart, rotated by FUN_405b38fc); KP LV 32 x 32 of 62 x 24 from (30, 24), 4 buffers from 0x6F771C00. LV sums are black-free [INF: the KP's LV descriptor offsets are 0].
- When [FACT]: a still runs one pass (ProPipe, event 0x80000019) whose result WhiteBalanceCalcPipeService FUN_402aa490 (message 0x608001) converts for the still's AWB and MakerNote 0x0405. In LV the unit is started once and runs free; the KP's WB calc reads it every 6 frames (FUN_40375918 -> FUN_403bb7bc); the K-1 II's LV 3A state machine OperateAeAwb FUN_4062fa1c (LiveViewServiceAeAfAwb.cpp, state at LiveViewService+0xDBF1) runs WB calc (state 1/3, result to +0x8508 by FUN_4062e8a4) and AE (state 2, Bv into camera info +0x58 / +0xC4).
- K-1 II LV prerequisites [FACT, emulator runs]: (1) the PPU `PPU_ISP_REG` read of register 0x50 (FUN_403242c8, header `01 01 50 00`, 32-byte data phase) must return the OB levels R, Gr, Gb, B as u32 x 0x100 at data +0/+4/+8/+12 (FUN_404f2770 indices 8-14, divided by 0x100 in FUN_405ad50c); expected level 0x205 each (LiveViewService+0xF568..F56E); abnormal if B <= 10/17 of it (`AbnormalObB2`) or Gr and B >= 2x, which restarts LV every frame and resets the 3A to state 0. (2) After each 3A cycle FUN_40631630 sets a hold (LiveViewService+0xEAC4, setter FUN_409fbc44, vtable +0x70); the 3A only continues after event 0x0401000d clears it (FUN_405a831c), which follows the aperture drive's completion (FUN_4057fb8c -> 0x0040000b -> 0x8000d -> 0x00d0000d -> 0x0401000d). The drive leaves its request line 0xD000202C bit 7 high, so the sub-MCU must ack the next drive (cmd 07) without a fresh edge.

### 4d. High-ISO noise reduction: IO_ELA and SPR (K-1 II stills)

Labels as in 4a. Evidence: MMIO logs of ISO 400 / 1600 / 3200 / 6400 / 12800 / 25600 stills and Ghidra (scratchpad k1hang/iso).
- At ISO 3200 and up a still runs two on-chip NR engines; ISO 1600 runs neither [FACT; 1/3-stop values 2000/2500 not measured]. Both waits use timeout 0xFFFFFFFF (from [0x40D1DB50]) [FACT].
- **IO_ELA** (0x20062000, NoiseExtractDriver), after the readout and PRCH0/PWCH6 pass, before B2Y, only when High-ISO NR is not Off [FACT]: FUN_403017D4 writes 0x20062114-0x200622CC, ELAINTE 0x20062100 = 0x32 (lr 0x4060FDC0), ELATRG 0x20062110 = 1 (lr 0x40301FAC; 0 again at 0x40301FD8) and ends with FUN_4060F84C(..., 0x80000031, 0x32); its caller FUN_402AB064 waits with FUN_4067BA20(obj+0x3C, 1, ...). ISR FUN_4060EE74 (GIC 0x43) reads ELAINTF 0x20062104 & 0x32, clears it (W1C, written at lr 0x4060EE98) and posts 0x80000031 if INTF & INTE. ISO 3200 / 6400: one pass; 12800 and up: six (ELACTL 0x20062114 = 0x10, 0x21 x4, 0xA1) [FACT]. Which ELAINTF bit (0x02 / 0x10 / 0x20) means done [INF: unknown; any passes the ISR].
- **SPR "Suppre"** (0x200A0000, CSuppreDriver), after B2Y, whatever the High-ISO NR setting [FACT: NR Off removes ELA, not SPR]: FUN_402AA0E8 (CYCbCrOperationPipeService) programs MOD +0x80, HSIZE +0x84, VSIZE +0x88 and addresses up to +0x2FC (read address = write address: in place), SPRICE +8 = 1 (lr 0x4060FDA8), SPRTRG +4 = 1 (lr 0x402AA194; 0 at 0x4040DD98) and waits FUN_4067B8F0(obj+0x44, 0x200, ...). ISR FUN_4060E8C8 (GIC 0x4F) clears SPRICF +0xC (lr 0x4060E8EC) and posts 0x80000030. ISO 6400: mode 2 at 7360x4912; ISO 25600: mode 0 at 1840x2464 [FACT].
- The PPU ("Accelerator unit") takes no part: its traffic at ISO 400 and 6400 differs only in the gain payload [FACT].

### 5. H.264 codec: the only firmware-loaded co-processor found

- H264CodecDriver calls an "RB_" library: RB_Cpu_Firm_Download, RB_Bridge_Set_MemoryMap, RB_InfoTable_*, RB_Fifo_*.
- The download (FUN_40312b58, mode 0 = encode, 1 = decode) repeats 6 times:
  1. write the codec-side load address to 0xD0020010 (FUN_4035a1dc);
  2. copy a chunk word by word into the 0xD0030000 window, byte-swapping each word (`rev`, FUN_4035a144).
- Chunk tables (codec address, size):

| Mode | Tables (in ROM) | Source pointers (.data) | Chunks |
|---|---|---|---|
| Encode | 0x40E04494 / 0x40E04498 | 0x41214574 (ROM 0x40E4C460...) | (0x14413FC, 0xC), (0x1480000, 0xBBF4), (0x148BC00, 0x400), (0x1040000, 0x14C), (0x1080000, 0x4D84), (0x1085C00, 0x400) |
| Decode | 0x40E044D4 / 0x40E044D8 | 0x41214594 (ROM 0x40E70B9C...) | (0x1440200, 0x60), (0x1480000, 0xB2A0), (0x148BC00, 0x400), (0x1040000, 0x528), (0x1080000, 0x2488), (0x1085C00, 0x400) |

- Two more data chunks go to DRAM at [0x412145C8] + 0xA80000 / 0xAC0000 (encode) or + 0x517000 / 0x597000 (decode).
- The code chunks do not compress (zlib ratio 1.00), so they are probably encrypted or obfuscated. The DRAM tables do compress (0.36-0.44).
- Start-up (FUN_40312ac0):
  1. write 0xD0010100 = 0x20120910, 0xD0010120 = 7, 0xD0010130 = 0x599EC728, 0xD0010134 = 0x6C677F70;
  2. set bits 24, 31 and 16 of 0xD0020000;
  3. **spin at 0x40312B08 until `([0xD0020000] & 3) == 3`**.
- No other firmware download was found for the pipeline. "Dsp*Service" (DspStateToCpuService etc.) name this SoC talking to a separate "CPU". It is not a separate imaging DSP (speculative).

### 6. Interrupts

- **IRQ entry (copy of image B vectors at 0x01004040)**
  - Reads GICC_IAR (0xF810010C) and masks it with 0x3FF.
  - If ID <= 0xDF, it calls the handler from the table at 0x41211880 + 4*ID.
  - It writes GICC_EOIR (0xF8100110) afterwards.
- **Image interrupt service (FUN_4060e22c)**
  - Attaches IDs 0x40-0x48, 0x4A-0x51, 0x53, 0x54, 0x56, 0x58, 0x5A, 0xC2 and 0xC3.
  - It dispatches through FUN_4060f4xx (switch at decompile line ~902360).
  - Each handler does the following: read INTF, write the same value back (write-1-to-clear), read INTE, and if (INTE & INTF) post an event 0x800000xx to the listeners.

| GIC ID                             | Source                 | Enable / flag registers                                            |
|------------------------------------|------------------------|--------------------------------------------------------------------|
| 0x40                               | PRO top / AF / line    | 0x20040018-24, 0x20040074/78, 0x20042010/14, 0x200440A0/A4         |
| 0x41, 0x42                         | PRO VHD                | VHDINTENB / VHDINTFLG 0x2004002C / 0x20040030                      |
| 0x43                               | ELA                    | 0x20062100 / 0x20062104 (mask 0x32)                                |
| 0x44                               | JPEG                   | JPINTSET / JPINTSTA 0x24138028 / 2C; JINT / JINTEN 0x24138480 / 84 |
| 0x47                               | PRO LVDS               | 0x20040204 / 0x20040208                                            |
| 0x48                               | DDR/AXI/arbiter errors | 0x20022200 .. 0x2002A300                                           |
| 0x4C                               | LCD                    | 0x200C5110 / 14                                                    |
| 0x4D                               | HDMI                   | 0x200C1110 / 14                                                    |
| 0x4F                               | Suppre                 | 0x200A0008 / 0C                                                    |
| 0x51                               | B2Y                    | B2YINTE / F 0x20060008 / 0C; YINTE / F 0x20061080 / 84             |
| 0x53                               | T (DMA management)     | TMIE / TMIF 0x20010008 / 0C                                        |
| 0x54                               | RAW codec              | RINTE 0x200E0040 / RINTF 0x200E000C (mask 0x31)                    |
| 0x56                               | IIP / IZA              | INTEN0/1 0x2008000C / 10; INTIZ0/1 0x20080014 / 18                 |
| 0x58                               | MPO                    | enable 0x20120200-0C; flag 0x20120300-0C                           |
| 0x5A                               | TransRect              | XCHICE / F 0x200D0004 / 08                                         |
| 0xC2                               | H.264                  | 0xD0010034 / 44 and 0xD0010038 / 48                                |
| 0xC3                               | (no register)          | posts event 0x8000004C only                                        |
| 0x45, 0x46, 0x49, 0x4A, 0x4B, 0x4E |                        | assert or ignore                                                   |


## KP v1.31 differences

The PENTAX KP 1.31 update file (`fwdc232b.bin`, decompressed by `prime-iv/firmware/pdecomp.py` to 19 MB at VA 0x40000000) is the same SoC SDK (`D:/dev/KR712/KB551DC/System/M7M/...`), the same REALOS and the same DspCore/CpuCore split, rebuilt; most functions match the K-1 II's byte for byte once branch and literal-pool offsets are masked. `prime-iv/firmware/respkg.py` unpacks its A:/B:/E: packages unchanged. Facts below are from the image and from running it on the `pentax` board ([EMULATION.md](../emulator/EMULATION.md)); inferences are labelled.

| | K-1 II 2.51 | KP 1.31 |
|---|---|---|
| Image A | 0x40000000, 2 MB, trailer 0x401FFEE0 | 0x40000000, 3 MB, trailer 0x402FFF00 (built 2021/06/09 18:11:30) |
| Image B | 0x40200000-0x415FFFFF, reset vector 0x40200000 | 0x40300000-0x412FFFFF, reset vector 0x40300000, trailer 0x412FFF00 (18:11:48) |
| REALOS banner A / B | 0x400F58F8 / 0x4067A568 | 0x400FF708 / 0x4073FD48 |
| L1 page table (copied to SRAM 0x01000000 by B's reset code) | 0x40E48000 | 0x40E84000 (ldr at 0x40300128) |
| Shared IPC section (strongly-ordered 1 MB) | 0x41600000 | 0x41300000 |
| DRAM sections | 0x40000000-0xBFFFFFFF read/write (descriptor 0x4C26), except read-only (0xD826) 0x40200000-0x411FFFFF | 0x40000000-0x7FFFFFFF read/write, except read-only 0x40000000-0x400FFFFF and 0x40300000-0x40FFFFFF; 0x80000000-0xBFFFFFFF descriptor 0x4022 = AP 00, no access (inferred: less DRAM than the K-1 II) |
| SRIC firmware on A: | `kb597s.bin` | `KB581s.bin` |
| CFileSystemService vtable; Open/Close/Read/Seek/GetSize | 0x40DD08AC; 0x40635008/0FC/188/2E4/3FC | 0x40E0F230; 0x40702BF4/CE8/D74/ED0/FE8 |
| Startup listener (SRIC events 0x11002/0x11003) | 0x406D9824 | 0x404E0088 |
| GUI start-mode select; LanguageSetMode | FUN_40460BF0; 159 | FUN_404998EC; 148 |
| SwitchService TriggerShutDown | 0x404B41B0 | 0x404A8290 |
| A key scan (live) | FUN_400BE97C | FUN_400D2D3C (FUN_400D2600 if board revision `[0x40200824] & 0xF` >= 2; dispatcher FUN_400D33C8) |
| Switch names / bitmap locations / B translator table | FUN_4041ADA8 / 0x40A51D44 / 0x40D1772C | FUN_4037486C / 0x40106994 / 0x40D976C4 |

Peripheral differences seen at run time (each body is a machine, `pentax-k1ii` / `pentax-kp`, over one shared core; these are the fields of its body description, [`hw/arm/pentax/kp.c`](https://github.com/hcarvalhoalves/qemu/blob/pentax/hw/arm/pentax/kp.c)):
- **Body sub-MCU (CpuCom) reply lengths.** B's tables 0x40AA83FC / 0x40AA80A8 (item list 0x40AA8478): CpuSwitchInformation 0x41 is 5 bytes (K-1 II 4; byte 4 is item 16, meaning unknown), 0x4E is 10 (K-1 II 11), and there are commands 0x53 (2 bytes) and 0x75 (0). Bytes 0-1 of 0x41 carry the same switch items as on the K-1 II (door, playback, power source). With K-1 II lengths the KP drops the frames, logs `cpu startup step 1 error!!!` and shuts down for an open card door.
- **SRIC chip select** (0xD000201C bit 6). The K-1 II's port init (lr 0x4021ABCC) sets it high before any MFS ch2 traffic; the KP's (lr 0x40313ACC) writes 0 and the SRIC driver raises it (lr 0x4036596C) only after the sub-MCU start-up frames. The sub-MCU answers only while it is high, so on the KP it must be high from reset (inferred: a pull-up, or a different wiring of the sub-MCU select).
- **Keys and dials** (A, FUN_400D2D3C; verified by tracing the bitmap at 0x400D3398 and on screen). The switch ids are renumbered: the KP's id 9 is `sw_erase` (the K-1 II's is `sw_raw`), `sw_door` is 0x34 (K-1 II 0x32), and there is no `sw_aelock`. DPU rows: row 0 bit 0 OK, bit 1 INFO, bit 2 MENU; row 1 bits 0-3 left/right/up/down, bit 4 `sw_afmdsel`, bit 5 `sw_afmode`; row 2 bits 0-2 function dial (code 6 reads as 7), bit 3 `sw_raw` (Fx1), bit 4 `sw_flpop`, bit 5 `sw_live`, bit 6 `sw_movie`, bit 7 `sw_erase` (Fx2 when shooting); row 3 bits 4-7 mode dial (13 reads as 12), bits 0-3 setting dial. Every row idles 0xFF (the K-1 II has one active-high bit in row 1). DPU reg 1: bit 3 `sw_xvavset`, bit 5 green, as on the K-1 II; bit 2 is the USB cable (debounced; it is ISO on the K-1 II); bits 0 and 1 are ids 0x15 and 0x19, which are not in B's translator table. E-dials, shutter, AF start and the power block use the K-1 II's wires.
- **Dial codes** (Gray codes, names read off the screen): mode dial 3 AUTO, 1 P, 5 Sv, 7 Tv, 6 Av, 14 TAv, 15 M, 12 B, 8 USER5, 9 USER4, 11 USER3, 10 USER2, 2 USER1; function dial 4 C1, 5 C2, 1 C3, 0 CH/CL, 2 HDR, 3 AE, 7 `--`; setting dial (FUN_400D252C) 14 detents 0xF, 0xD, 9, 0xB, 3, 1, 5, 7, 6, 2, 0xA, 8, 0xC, 0xE, whose step goes to bitmap byte 10. Each list is in one-bit-step order, so it is probably the physical order (inference).
- **Live view** (verified on the board; walked with plugin traces). The KP's LV GUI modes are 2 (mode guide over the picture) and then 3 (the live-view screen, about 3 s later); mode 1 is the status screen. The GUI keeps LV only while `sw_live` (row 2 bit 5) reads pressed: a held key gives modes 2 then 3, the release gives mode 1 and FUN_4049E924 stops LV through FUN_406CD348 (event 0x1110011 to LiveViewService). Inferred: the firmware treats the line as a level, so the board models L as a toggle (flipped on each key release, since a held host key autorepeats its key-downs). The LV start differs from the K-1 II's in five places:
  - **LiveViewService** (event handler FUN_4063B514, request word +0x1E8: 0x8001 start, 4 stop, 0x4000) skips the shutter when `[[this+0x44]+0x17E]` is set. FUN_4092EA7C sets +0x17E when the board ID FUN_408F66DC (cached at 0x41011B61; bits from 0xD000202C b4/b3 and 0xD0002028 b1/b0 after reprogramming their pulls) is 0. The board reads 0, so LV runs without shutter drives (inferred: ID 0 is a body without the mechanism, such as a test board). With a forced non-zero ID (1 or 3) LV also works and PermitShutterOpen is used (see ReleaseService), but the exposure values blank on the status screen after LV.
  - **ReleaseService**: PermitShutterOpen FUN_40355690 waits for state +0x38 = 0, sets +0x38 = 4, clears flag 0x100 and tail-calls the drive request (`b 0x4035B2F4` at 0x40355718; Ghidra inlines it), which fills the drive object [this+0x20] and posts 0x10000000 to the drive task FUN_4035AE4C (event group 0x4104A69C). The caller then waits for flag 0x100 (FUN_4035571C). The listener FUN_40354E1C (vtable 0x40E07D60) maps 0x400007 to flag 0x100 like the K-1 II's FUN_40261A68, but its other cases are renumbered: 0x40000B needs state 5 and sets flag 0x2000, 0x40000D state 6 and 0x8000, 0x40000E state 7 and 0x10000; there is no 0x400008 (shutter close) case. The KP's shutter close FUN_40355838 calls the close request FUN_4035B3EC (event 0x2000000) without a state and without a wait. The K-1 II-shaped matches 0x403558A0 / 0x40355950 are states 6 / 7.
  - **Sensor link (SLVS-EC through the PPU).** FUN_40673C10 (LV start, called from FUN_4067B4EC at 0x4067BB44) loads reload-timer ch3 (0x2C011030) with a 120 us one-shot through FUN_409FB8D4 -> FUN_40534B84 (ctrl 0x1002, reload +8, RELD 0x10 off, INTE 0x08, TRG 0x01) and waits, with no timeout, for flag 2 at +0x28 (FUN_409FB8E4). The listener FUN_409FABC8 sets that flag for IRQ 0x83 (the timer object's IRQ field +0x2C; the ISR, vtable +0x3C FUN_4053496C, needs UF and INTE set and then clears UF). It then polls PPU register 0x1108 (FUN_405C2E48): bit 1 is training complete (FUN_4098ABC0, 20 tries of 1 ms, `TRAINING COMPLETE NG`), bit 0 standby-in complete (FUN_4098AC4C), and it writes the value back with bits 2-3 cleared. After 11 failed tries it prints `[LVS] SLVS-EC Training Retry NG`. PPU register reads are a header frame `01 01 <addr LE32> 00 00` followed by a 2- or 4-byte data phase that re-arms only the HDMAC counts; the completion FUN_405C1D74 copies the value from rxbuf + 8 into the register cache at +0x7C + 2 x index.
  - **Per-frame "process done"**: the LV frame step FUN_406773C8 waits up to 1 s for flag 8 (FUN_40672208, `[LVS] WaitForProcess() NG PATTERN:0x00000008`, then `RestartImageSensor`). The flag comes from event 0x5025001 (dispatcher FUN_406708EC, 0x40670C50), which FUN_40989710 posts for GIC 0xDA (EXIU ch 30, inferred from the EXIU mapping). The K-1 II's LV has no such wait.
  - **Aperture in LV**: the drive task's event 0x800 runs FUN_40358CB0. It sends sub-MCU command 7, raises port 0x7E (0xD000202C b7, descriptor at +0x44) only if it is low, then waits for port 0x96 (0xD0002038 b7, +0x4C) to go high (100 polls, FUN_40358BC8) and then low (2000 polls, FUN_40358B54). Error bits 2 / 4 give `LiveviewApertureControl Error %d`. Port 0x7E is cleared only by FUN_40358E00, from FUN_40358EB0 (if +0xAF), FUN_40358F98 and FUN_4035A240, none of which runs in shutter-less LV. So from the second drive on there is no rising edge, and the ack must follow command 7 (inferred).
- **Still capture** (verified on the board with plugin traces; addresses from the image). Space and S use the K-1 II's wires (A's bitmap byte 5 bits 1 and 4). The capture GUI mode is 259 (K-1 II 281), the review 4, then 1 (or 3 in LV).
  - **CaptureBayer** is FUN_40932CA8 (K-1 II FUN_40389180). With board ID 0 its object's +0x17E is set (FUN_4092EA7C, as in LV) and it skips the mechanics: FUN_4092EFE8 (K-1 II FUN_403858C0) does not call PermitMirrorUp, PermitExposure is not called, and at 0x40934AD8 it calls FUN_4035564C (sets byte [[0x4035B7A8]+0x2C8] = 6, sleeps 12 ms, FUN_406D0070, sleeps 3 ms, clears it) where the K-1 II runs PermitMirrorDown. The readout waits up to 1000 ms for flag 1 at +0xD0 (FUN_4092F118, the VD). Inferred: ID 0 means a body without mechanics, or the ID is read from GPIOs the board does not model.
  - **Still exposure** (both bodies, FACT: recipe dumps and decompiles, expo/fix): CaptureBayer's recipe (r1) holds the shot's APEX codes, code = 8 x APEX + 68 (Tv 0x7C = 1/125, Av 0x74 = F8): K-1 II Tv +0x0C (passed to PermitExposure FUN_4057BEB8 as r1 via FUN_40262040), Av +0x10, dwExpTimeInMs +0x30; KP Tv +0x44, Av +0x48, dwExpTimeInMs +0x50 (with +0x17E set the KP sleeps that long in place of the mechanics). The LV AE (K-1 II FUN_40235DFC, KP FUN_408EC7F4, called from the AE handler FUN_40237BF4) keeps the aperture it believes the lens is at in its cfg (K-1 II [this+8] +0x88, KP [this+0xC] +0x84; u16, 8 x Av) and, when the planned aperture ring differs, stores the new value and adds the difference x 0x20 to the six exposure slots.
  - **ReleaseService permits** (state +0x38, flags at +0x2C, as for the shutter): PermitMirrorUp FUN_403552E8 (state 1, flag 8, request FUN_4035B108), PermitExposure FUN_403554F8 (state 2, flag 0x10, FUN_4035B274), PermitMirrorDown FUN_403555B0 (state 3, flag 0x40, FUN_4035B378), FUN_40355734 (state 5, flag 0x2000, waits up to 5000 ms), FUN_403558A0 / FUN_40355950 (states 6 / 7). The listener's events keep the K-1 II's numbers from 0x400001 (literal 0x403553EC): 0x400001 state 1 -> flag 8, 0x400002 state 3 -> 0x40, 0x400003 -> 4, 0x400004 state 2 -> 0x10, 0x400007 -> 0x100, 0x40000B state 5 -> 0x2000, 0x40000D state 6 -> 0x8000, 0x40000E state 7 -> 0x10000.
  - **DspState wait**: 0x406354E4-0x40635514 clears flag 0x1000 at +0x2C8 and waits for it with no timeout (lr 0x40635518 in FUN_40741154; the K-1 II's is 0x4055C56C-0x4055C59C at +0x2BC). Unanswered, the capture stays in mode 259 and `Fx1 Check` in the Custom Image screen hangs at the same wait (verified both ways).
  - **SRIC information date in the Exif**: the tag writer FUN_405D79AC (switch on the tag's +4 index; K-1 II FUN_404EB298) handles index 0x241 with FUN_406FE87C, which stores four values; the third comes from FUN_405EE970, which formats SricInformationService's date with `%04d:%02d:%02d %02d:%02d:%02d` into the caller's 20-byte stack buffer. The record (0x17 bytes, double-buffered at object +0x40/+0x44, copied by FUN_404495A0; getter FUN_40449CA8, `SricInformationService.cpp`) holds the year as four ASCII digits at +0xC..+0xF and the other fields as two ASCII digits at +0x11..+0x1A. With no SRIC the record is zeros, so every field is -48 or less (year 0xFFFF2FB0), the string is 36 characters, it overwrote the caller's saved registers, and the next store faulted (data abort at 0x406ACCB8, DFAR 0x5A17, ImageContentsWriteService).
  - **JPEG rate control** (JpegPipe FUN_403B2A9C): for a picture wider than the codec limit FUN_40507720 returns (720x480), the two estimation passes ask the codec for an output size of 1/8 and then 1/4 of the input (+0x1C width, +0x18 height; the input stays at +0x418/+0x41C) and multiply the byte count by 64 and 16; the first pass uses Q 0x3B6, the next Q comes from FUN_403DA58C. Main picture: 6016x3968 -> 752x496, 6016x4000 -> 1504x1000, then the final 6016x4000. The K-1 II's FUN_402A170C also asks for 1/8 sizes and multiplies by 64 (when FUN_403C259C's limit is below the width), but with full-size counts it still reached a good Q (observed on the board; the KP fell to the all-255 tables).
  - **Image A's release flag**: A's tick tests bit 6 of CC-comm byte +0xE7 at 0x400219DC (K-1 II +0xF6 at 0x40001A6C). On the KP it is set at the release and cleared again (traced in two runs), so A resumes its key scan without help.
  - **LCD off after a viewfinder shot** is the firmware's own: StatusDisplayMode StartMode FUN_405c03fc arms status object +0x4e (0x405c047c: start message +0x24 == 0x6d, true when entered from the post-shot review, false at boot or after S alone); the mode's event handler FUN_405c10a4, on event 0x3fd (with A's `PH ON->OFF`; inferred: metering timer expired), then mutes the display through FUN_4072c178 -> FUN_406c32d4 -> FUN_406c3248 -> FUN_406c2f58 (0x200C5410 = 1, OSD area enables off) and thunk_FUN_40429ce0 (inferred: PMC backlight off). The first key only wakes it (FUN_4072c040 -> FUN_406c2e7c). The K-1 II has the same code (0x40715d74, flag +0x51; handler 0x407164c0, event 0x3f7).
- **Movie** (`sw_movie`, row 2 bit 6) also entered mode 2 before these fixes; it was not tried after them.
- **User data:** the first-boot marker object is at 0x430ABCBC at run time (K-1 II 0x429AE0C0), same offsets +0x20/+0x24/+0x38.

## Open questions

**boot-cores**

- What wakes core 1 at reset on real hardware? Does the boot ROM hold it and jump it to 0x40200000, or do both cores leave reset together? The image has no SCU power or boot-address write, so this cannot be decided from the image.
- The IPL/boot ROM code is absent from this image. Where does it live (NAND block 0 boot area, or mask ROM at 0xFFE00000?), and does it really LZ-decompress the 16 MB stream from blocks 1..0xBE? The layout is inferred from what the update code writes.
- What is IRQ 0xD1 (209), routed only to CPU1? Probably the B->A doorbell; the sender was not traced.
- Both images zero-init 0x41660000+0x2CD0 and 0x41663800+0x210. After core 1 is released, A's zeroing may overwrite anything B already put there. Is B guaranteed not to use these ranges before A's handshake?
- Are 0x01100000 and 0x01200000 aliases of the SRAM at 0x01000000 (with different cache attributes), or separate memories? The 1 MB section entries alone cannot tell.
- Callers of the LDREX spinlocks (B 0x402462D0/0x402462F0, A 0x400F4048/0x400F4068) were not found statically; they are probably reached through function pointers or veneers.
- The update-file header fields at 0x18..0x4C are only partly decoded: 0x30=0x200 stream offset, 0x3C/0x40 = cpu-fw offset/size, 0x48 = resource offset? This needs confirmation against FUN_40515F9C and FUN_40961AE8.

**rtos**

- Cortex-A9 or A5 is still undecided. Both cores use ACTLR bits 0x6000 (SVC 20/21); they are not defined on A9, which might point to A5 (or an A7-like core). This needs checking against MIDR use, if any.
- The PERIPHCLK frequency (and so the exact tick) is inferred as 100.5 MHz from delay constants; no clock-tree code was decoded to confirm it.
- The exact ATR width in REALOS T_Cxxx structures is unclear: the mailbox entry 0x00400002 suggests 16-bit ATR + 16-bit PRI. The meaning of the mbx static entries {0x0002, maxmpri 0x40/0x20, mprihd} is not confirmed.
- Identities of B static tasks 3 and 5-13 are not confirmed; tasks 2 and 4 contain Marvell WLAN driver strings ('MrvlEvt', 'SDIO_Ctrl_Task').
- The IPCU register semantics (0xFFF50000) are only partly decoded: send path, mailbox ownership, and why both cores call init with argument 3 (B 0x4049D304(3), A 0x400D7CBC(3)).
- Which drive 'A:' is for cmd_dc.txt / cmd_cc.txt (SD card or internal flash FS), and which shell commands are compiled in besides '?' (0x408BA5C4)?
- I did not find what drains the log ring at 0x416B0000 to the UART or to NAND, or whether core A writes there too.
- The REALOS extension service call with TFN -0xE8 (A 0x400E93D8, B 0x4021C4F8) is unidentified.
- The Thumb regions (A 0x400F0000-0x400FFFFF, B 0x40200000-0x4021FFFF) were not scanned for VFP instructions or for further service calls.

**ipc-imageA**

- Exact IPCU register names and semantics for +0x18, +0x20/+0x24/+0x28, +0x38, the per-line register at 0xFFF50000+4*L, and the +0x80 status bits; in particular, which mailbox is reported when several are pending. A real Milbeaut M7M/IPCU datasheet or a hardware trace would settle it.
- Which UART/CSIO/timer/DMA channels and pages each core uses at run time: the driver factories in A (FUN_4000f304, FUN_400120d4, FUN_40015114, FUN_40019ff0, ...) take config tables that were not decoded, and both images contain the same driver library for 0x2C01xxxx-0x2C09xxxx, 0xD000xxxx and 0xFFF51000.
- Which GIC IDs map to which peripherals (A-only: 0x3D, 0x5C, 0x5D, 0x81, 0x99, 0xC8, 0xD0, 0xD1; the hand-off set: 0x5F, 0x82, 0x85, 0xBC).
- The meaning of most entries in the 119-entry shared-memory table (e.g. idx 4 = 0x416000C0/0x800, idx 48 = 0x41604000/0xBFF0, idx 104 = 0x416E0000/0x20000, idx 86 = 0x416B0000/0x8100); only the 0x416A0000/0x416A3000/0x416A4000 blocks were traced.
- Who advances the boot-stage words at 0x416A0000/0x416A3000 (probably SharedMemory idx 78/81 through an object call); no direct store was found.
- The purpose of 0x416A4000 ('Z' marker) and the 0x416A4002+0x30E0 area; WaitRegisterCommands suggests shell-command registration across cores.
- Identity of the 'RB_Cpu' co-processor loaded through 0xD0020000/0xD0030000 (PPU/PDSP?) and of the runtime base pointer [0x412145c8] for its two large blocks.
- What the 'M100' device (A strings @0x40002aeb, 0x4003ff6f) and the 'DPU' chip are; and which core and actuator actually drive the mirror and shutter motors.
- The AdjustMemory size mismatches (0x41662a80: A 0x10 vs B 0x30; 0x41662ae0: A 0x10 vs B 0x38): which getter is the data size?
- (Resolved) kb597s.bin and the other A: files are in fwdc240b.bin's resource package at 0x800200, outside the compressed image; see "Update file".

**periph-20**

- Which IRQ, if any, does AHIP (0x24140000) use? It is not in the ImageInterruptService list, and no AttachInterrupt site was traced to it.
- IRQ 0x51 reads JPEG JPINTSTA (0x2413802C) inside a B2Y handler. Do JPEG and B2Y really share that line, or is this an unusual code path? IRQ 0x44 also handles JPEG.
- What do 0x20000000 (IO_JMILIMG +4/+0x100/+0x104) and 0x20020000/0x20021000 (+0x10, +0x28 bit0) do? Only enable bits are seen, with no names beyond IMGSRMRBSZ.
- Is IO_MPO (0x20120000) a MIPI receiver or transmitter (sensor link vs. EVF/LCD link)? The bit names (ULPS, HS enter/exit, frame start/end) fit either.
- How is each display channel split internally (0x200C0000 / +0x1000 / +0x2000 / +0x3000)? Where is the HDMI TX PHY (m_pcHdmiTxDriver)? It is probably outside the window.
- Does 0x24130000 duplicate MXIC or hold a separate slot-assignment table? Only TSLW/TSLR dumps were seen.
- The window appears to have no boot-time-critical registers beyond MXIC TCFMD. This was not confirmed by running the boot path, because no emulator run exists yet.
- Image A also uses console ch5. How do the two cores share the UART? Is there a lock or IPC, or does image A only print on fatal errors?
- UART ch5's RX IRQ 0xCE is also enabled by FUN_405144dc / FUN_4051450c in DSP-notify code. Is that a shared use or a different meaning?

**periph-other**

- IPCU (0xFFF50000) GIC interrupt number(s): the receive ISRs FUN_400d7f50 (A) and FUN_4049d598 (B) are reached only indirectly; their AttachInterrupt site was not found.
- IRQ numbers for SDHCI 0x36000000/0x37000000, NAND 0x32800000, USB 0x38000000, HDMI 0x2C018000, H.264 codec, RELC, USIO channels and IPCU were not extracted. They should be in the respective driver Initialize/AttachInterrupt paths (e.g. search MediaDriverFactory/UsbDeviceDriverFactory for FUN_40006cd0/FUN_40677xxx IRQ attach calls).
- Identity of 0x2C010000 (2 units, IRQ 0x7D/0x7E, init +0x34=0x3FF: 10-bit ADC?) and 0x2C015000 (AF-driver converter, 10-bit value at +4: DAC?).
- Exact role split of GPIO banks +0x300 vs +0x400 (pull enable vs pull select) is inferred from the M10V layout, not proven.
- 0x3F000000 block name (power-domain/bus-quiesce controller?) and the meaning of +0x40 enable bits 0,1,4,6,7.
- Purpose of the 0x34000000 16 MB NC window: no pointer use found. Is it the 'ImageSram' (configured via 0x20000100/0x20000104 by ImageSramDriver FUN_4028d928)? Its runtime users may compute addresses.

**pipeline-dsp**

- Exact semantics of the second gamma table set (4 x 0x400 bytes at 0x24122400-0x24123000) and why there are four copies of each (R/G/B/Y channels?); FUN_40232068 second loop not fully traced.
- Answered (expo/hist): 0x24128000 is the B2Y YW histogram RAM (YWHST*, 128 u16), copied in the LV IRQ path FUN_405a877c only when FUN_405aa5cc(svc, 0) is true, which it never is; the LV histogram comes from the IZA Monitor (slot 9) RAM at 0x24110000.
- Where do the IIP unit parameter blocks (obj+4 of CColorSpaceConversionUnit etc.) live: DRAM, or the 0x24100000 IIP SRAM? Their allocation was not traced.
- Base addresses of the PWM/timer objects used for HD/VD sync (driver IDs 0xBC/0xAF) and of the SPI/SIO used for the PPU and DPU; these are object-based and were not resolved. (The sensor's link is resolved: KP SPI unit 0xD0005000, K-1 II GPIO bit-bang; see the 0xD0005000 row.)
- Whether IDs passed to AttachInterrupt (0x83 VD, 0x98, 0xDA) are GIC IDs or REALOS logical numbers (the image-IRQ IDs 0x40-0xC3 are consistent with GIC IDs given the IAR-indexed dispatch, but the mapping layer was not traced end to end).
- Purpose of AhipDriver (0x24140000). CSuppreDriver (0x200A0000) is the high-ISO Y/C suppression pass after B2Y (section 4d); what it computes is not known.
- Meaning of the H.264 boot values (0xD0010100=0x20120910, 0xD0010130/34 magic words) and whether the codec firmware chunks are encrypted (high entropy) or just compressed.
- Fixed-point unity of the YC matrix (9-bit fields) and of the CCYB* offsets/gains; CC matrix unity is 2g, where g depends on the gain at ColorMatrixService+0x3C (value at runtime not determined).
- IRQ handler 0x50 (FUN_4060e8bc) and 0xC3 touch no registers found by the depth-3 closure; their sources are unknown.
- Whether any boot-time task blocks waiting on a pipeline interrupt without a timeout. None was found, but the search covered only direct `while(_DAT_...)` polls, not event-flag waits on imaging events.

## Internal NAND and adjust data

- Internal NAND (B side, CNandFlashDriver `FUN_4054be08` read / `FUN_4054bf0c` write):
  - Denali controller with CDMA descriptors, plus DMA channel 0 for partial-page copies.
  - Page-level FTL with a u16 logical-to-physical table (0x412A25FC), rebuilt at every mount from the
    page-0 spare metadata.
  - Partitions: 0 = raw records ("drive J"), 1 = ?, 2 = B:, 3 = E:.
- Adjust data:
  - 0x90 adjust-item slots, 74 used. Each item is a RAM record with a raw-sector store in
    partition 0, plus a backup file `E:\*.bin`.
  - Boot sequence `FUN_40672758`: user data, camera log, ..., adjust restore `FUN_40672150`, then
    load-and-validate `FUN_406718a0`. An item that fails validation (magic 0xA55A5AA5 in word 0)
    gets its template default.
  - A read error in partition 0 triggers `RestoreFlashMemoryDriveJ`, which erases and reformats the
    whole partition.
- Warning code: `FUN_405119c8` (KP `FUN_405F0994`), shown on the status screen by `FUN_4070E038`.
  `E000` means ADJUST_GENERAL is not adjusted; it is the only code.
