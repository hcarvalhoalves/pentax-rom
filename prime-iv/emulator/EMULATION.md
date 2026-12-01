# Emulating PENTAX firmware in QEMU

The project's goal is to document and emulate the firmware of every PENTAX camera ([README](../../README.md)). The emulator runs a camera's own, unmodified firmware, so custom firmware patches can be tested on it without risking a camera, and its board model is a reference for other cameras built on Fujitsu/Socionext Milbeaut image processors. This file is the emulator's documentation: how to build and run it, what the board models and how, and what was verified on each body. The quick start is in the [PRIME IV README](../README.md#quick-start); the firmware architecture the board relies on is in [ARCHITECTURE.md](../firmware/ARCHITECTURE.md).

The firmware runs on **QEMU 11.0.0** with two added machines on one shared core (the project's fork, the `qemu/` submodule: [`hw/arm/pentax/`](https://github.com/hcarvalhoalves/qemu/tree/pentax/hw/arm/pentax)): `-M pentax-k1ii` for the K-1 Mark II 2.51 and `-M pentax-kp` for the KP 1.31. [`prime-iv/emulator/run.sh`](run.sh) picks the machine from `MODEL` (`k1`, the default, or `kp`), and `k1hle` takes `model=k1|kp` (default `k1`) to match it. Both cores boot their RTOS, the firmware's own console log comes out of the emulated UART, and the **rear LCD** (the main video layer and the firmware's OSD planes) is scanned out to a QEMU display: with the `k1hle` plugin the camera starts in `Normal` mode and draws its status screen, and MENU opens the menus. The host keyboard drives the body buttons, dials and shutter, so the menus can be navigated. The menus show their background image. An SD card image given with `-drive if=sd` is mounted by the firmware (slot 1), and Playback (host key P) shows a DNG on it: the photo, upright, under the camera's info overlay. LV (host key L) enters live view: a mock image sensor feeds a body's raw frame (`sensor-raw`, from a DNG; without one, colour bars made as a raw frame), developed with the firmware's own settings, under the live-view OSD. Space takes a picture: the firmware runs its own release, development and Exif pipeline and writes an `IMGP0001.JPG` (7360x4912 on the K-1 II, 6016x4000 on the KP), and a PEF or DNG if asked, of that frame to the card, which Playback then shows.

How this file is organised: [Common to every body](#common-to-every-body) covers what the shared core does for any body (build, run, options, each modelled subsystem, the register table, debugging, common open problems); [PENTAX K-1 Mark II 2.51](#pentax-k-1-mark-ii-251) and [PENTAX KP 1.31](#pentax-kp-131) hold each body's data, verified results, history and open problems. Where a mechanism is the same and the values differ, the mechanism is in Common and the values are per body. Firmware addresses (FUN_..., lr, tables) in the Common part are the K-1 II 2.51's unless marked KP: the board was first written against the K-1 II. FACT (F) marks what an MMIO log, a trace or the static analysis shows, INF (I) an inference.

## Contents

- [Status](#status)
- [Common to every body](#common-to-every-body)
  - [Why QEMU needs a custom board](#why-qemu-needs-a-custom-board) · [Build](#build) · [Machines and adding a body](#machines-and-adding-a-body) · [Run](#run) · [Serial console shell](#serial-console-shell) · [Clock (`ICOUNT`)](#clock-icount) · [Board options](#board-options) · [The k1hle plugin](#the-k1hle-plugin)
  - [Rear LCD](#rear-lcd) · [Buttons (host keyboard)](#buttons-host-keyboard) · [Power-off and the main switch](#power-off-and-the-main-switch) · [SD card](#sd-card) · [Playback](#playback) · [Live view](#live-view) · [Capture (shutter)](#capture-shutter) · [Live view development](#live-view-development) · [AE/AWB statistics](#aeawb-statistics) · [AE metering sensor (K-1 II)](#ae-metering-sensor-k-1-ii) · [AE metering sensor (KP)](#ae-metering-sensor-kp) · [Exposure](#exposure) · [Histograms](#histograms) · [Live-view zoom](#live-view-zoom) · [Face detection (AHIP)](#face-detection-ahip) · [Movie](#movie) · [Autofocus (`af=1`, in progress)](#autofocus-af1-in-progress) · [NAND (`nand-image=`)](#nand-nand-image) · [E000](#e000) · [What the adjust data covers](#what-the-adjust-data-covers-and-whether-defaults-are-adequate)
  - [What the board models](#what-the-board-models) · [Debugging](#debugging) · [Capturing what the firmware programs](#capturing-what-the-firmware-programs-into-the-imaging-pipeline) · [Performance](#performance) · [Open problems (common)](#open-problems-common)
- [PENTAX K-1 Mark II 2.51](#pentax-k-1-mark-ii-251): [Status (K-1 II)](#status-k-1-ii) · [Boot (K-1 II)](#boot-k-1-ii) · [SRIC (K-1 II)](#sric-k-1-ii) · [Buttons (K-1 II)](#buttons-k-1-ii) · [SD card and playback (K-1 II)](#sd-card-and-playback-k-1-ii) · [Live view (K-1 II)](#live-view-k-1-ii) · [Capture (K-1 II)](#capture-k-1-ii) · [Development and statistics (K-1 II)](#development-and-statistics-k-1-ii) · [Exposure (K-1 II)](#exposure-k-1-ii) · [E000 (K-1 II)](#e000-k-1-ii) · [Resolved: the self-shutdown at 19.5 s](#resolved-the-self-shutdown-at-195-s) · [Open problems (K-1 II)](#open-problems-k-1-ii)
- [PENTAX KP 1.31](#pentax-kp-131): [Boot and screens (KP)](#boot-and-screens-kp) · [Buttons (KP)](#buttons-kp) · [Live view (KP)](#live-view-kp) · [Capture (KP)](#capture-kp) · [KP with `sensor-raw`](#kp-with-sensor-raw) · [Exposure (KP)](#exposure-kp) · [What differs from the K-1 II](#what-differs-from-the-k-1-ii-and-the-fix-for-each) · [LCD off after a viewfinder shot](#lcd-off-after-a-viewfinder-shot) · [Open problems (KP)](#open-problems-kp)

## Status

What runs today on each body. Evidence and numbers are in each body's section; the K-1 II's full status table is [Status (K-1 II)](#status-k-1-ii).

| Area | K-1 Mark II 2.51 (`pentax-k1ii`) | KP 1.31 (`pentax-kp`) |
|---|---|---|
| Boot, both cores and their RTOS | done; `StartupMode : Normal` with `k1hle`, `New Mode Id 1` at about 0.37 s | done; `StartupMode : Normal`, `New Mode Id 259`, `New Mode Id 1` at about 0.4 s |
| Status screen (rear LCD) | done | done |
| Menus | done (mode 81, background, sub-menus) | done (mode 74, tabs, sub-menus) |
| Buttons and dials | done (keys, e-dials, mode dial, still/movie lever) | done (keys, e-dials, mode, function and setting dials, `sw_movie`) |
| SD card | mounted (slots 1 and 2), writable | mounted (slot 1), writable |
| Playback | done (modes 209 / 211, [`pbcheck.py`](pbcheck.py) OK) | done (mode 190, delete dialog) |
| Live view | done (mock sensor; L enters, L again leaves) | done (mock sensor; L made a toggle by the board) |
| Capture (JPEG) | done, viewfinder and LV | done, viewfinder and LV |
| Development from `sensor-raw` | the firmware's own development, about 0.5 EV darker than the camera's | the firmware's own development, about 1.5-2 EV darker (INF: the source shot used D-Range Expansion) |
| RAW (PEF, DNG) | DNG raw strip byte-identical to the camera's | DNG raw strip byte-identical to the camera's |
| AE/AWB statistics | MakerNote 0x0405 equal in 4096/4096 blocks | equal in 3968/3968 blocks |
| Exposure (`sensor-raw`) | LV and stills follow Tv, Av, ISO and EV compensation; LV AE settles ([Exposure (K-1 II)](#exposure-k-1-ii)) | the same ([Exposure (KP)](#exposure-kp)) |
| Viewfinder AE metering | the AE sensor meters the scene: P / Av / Tv / Sv follow `scene-ev` about 1:1 ([AE metering sensor (K-1 II)](#ae-metering-sensor-k-1-ii)) | the same, through the PPU's wave detection and `k1hle`'s BID hook ([AE metering sensor (KP)](#ae-metering-sensor-kp)) |
| Histograms | LV histogram, playback Y and RGB histograms drawn | the same |
| Live-view zoom | OK, rear dial: x2, x4, x8, x10, x16, the 4-way pad pans ([Live-view zoom](#live-view-zoom)) | OK, rear dial: x2, x4, x8, x16 |
| Movie | V: movie live view (the 16:9 band, OSD, remaining time); Space records and stops: the board models the H.264 codec's CPU, and the firmware writes a MOV (H.264 1920 x 1080 30p, a 4 x 4-pixel mosaic of the picture; silent LPCM) that macOS plays; P plays it back with a grey picture (the decode is stubbed) ([Movie](#movie)) | the same |
| Face detection | faces found on the picture: the board's search runs the firmware's own classifiers (stage 0: frontal upright and turned +-30 degrees, yaw +-45) over the captured Y, the firmware verifies the candidates and, with `af=1`, draws the face frame in live view (7 of 8 test raws with faces in one set, 4 of 7 upright faces in a second); `scene-faces` overrides the search ([Face detection (AHIP)](#face-detection-ahip)) | the same |
| Autofocus | `af=1` (the default; `af=0` = MF only): M100 link and line-sensor readout, body AF motor, K-AF lens, `scene-focus`; the AF motor runs AfControl's whole drives; AF-S settles on the subject (within 2-10 pulses, centre point, from 150 to 1100, through `launch.sh` with its NAND, one QEMU on the host) and A confirms focus: B plays the AF beep (`pentax-audio:` line); focus-priority release waits for focus; AF-C follows `scene-focus` changes; AF/MF lever (J) works; the VF in-focus indicator is logged (`pentax-vf:` line), not drawn ([Autofocus](#autofocus-af1-in-progress)) | `af=1`: link, lens and lever as on the K-1 II; the readout fails (`WaitAdEnd`, a different AD-end path) |
| NAND (`nand-image=`) | `E000` gone; settings saved at shutdown and restored | `E000` gone; settings saved and restored |
| Main switch (Q), power-off | done | done |
| Auto power off | skipped by `k1hle` | skipped by `k1hle` |

## Common to every body

### Why QEMU needs a custom board

- The SoC's CPU side is a standard Arm MPCore: two Cortex-A5/A9-class cores, a GICv1 (224 IDs), private and global timers, and a PL310 L2C. QEMU already models all of it (`a9mpcore_priv`, `l2x0`). The firmware never reads MIDR and uses no VFP, so `cortex-a9` runs it unmodified.
- What no stock board provides is the address map. The firmware hardcodes PERIPHBASE 0xF8100000 and expects DDR at 0x40000000; Zynq has PERIPHBASE at 0xF8F00000 and vexpress-a9 puts RAM at 0x60000000. The `-M none` machine cannot instantiate these devices, and a MacPorts binary cannot carry an extra board, so QEMU has to be built from source.
- The build needs nothing beyond what this machine already has: glib, pixman, libjpeg and ninja from MacPorts, and QEMU vendors meson.

### Build

QEMU is the submodule `qemu/`, the project's [fork](https://github.com/hcarvalhoalves/qemu/tree/pentax/) (branch `pentax`). [`launch.sh`](../../launch.sh) builds it out of tree in `$PENTAX_CACHE/qemu-build`; by hand:

```sh
git submodule update --init --depth 1 qemu    # not --recursive (QEMU's nested submodules), keep --depth 1 (full history otherwise)
mkdir qemu/build && cd qemu/build
../configure --target-list=arm-softmmu --disable-werror --disable-docs --disable-gtk --disable-sdl \
  --disable-tools --disable-guest-agent --disable-spice --disable-opengl \
  --disable-curl --disable-libusb --disable-slirp
ninja qemu-system-arm      # on macOS this target gives the signed binary; plain `ninja` leaves only -unsigned
```

Cocoa (`-display cocoa`), VNC (`-vnc :0`) and PNG screendumps come with no extra dependencies on macOS (configure reports `Cocoa support: YES`, `VNC support: YES`, `PNG support: YES`). SDL and GTK would need more MacPorts libraries and are not needed. The board decodes JPEGs with the libjpeg that QEMU already links for VNC (configure: `VNC JPEG support: YES`, MacPorts `jpeg` or `libjpeg-turbo`). Without it the board still builds, but JPEG decodes only complete, so the menu background and playback photos stay black, and stills are not encoded.

The `k1hle` plugin (needed for the GUI, see Run) is part of the same build:

```sh
ninja contrib/plugins/libk1hle.dylib     # libk1hle.so on Linux; the commands below call it ./libk1hle.dylib
```

The fork's `pentax` branch is five commits on v11.0.0. Three fix QEMU itself, one each, so they can go upstream on their own: [`util/qemu-timer.c`](https://github.com/hcarvalhoalves/qemu/blob/pentax/util/qemu-timer.c) (precise main-loop timeouts on macOS; see Performance), [`hw/sd/sd.c`](https://github.com/hcarvalhoalves/qemu/blob/pentax/hw/sd/sd.c) (card presence checked once per block, not per byte) and [`hw/sd/sdhci.c`](https://github.com/hcarvalhoalves/qemu/blob/pentax/hw/sd/sdhci.c) (ADMA2 descriptor addresses are no longer masked to 4 bytes; see SD card). The fourth adds [`hw/arm/pentax/`](https://github.com/hcarvalhoalves/qemu/tree/pentax/hw/arm/pentax) (the shared core and one file per body, with its own `meson.build` that also pulls in the `jpeg` dependency), a `PENTAX` Kconfig entry (selects A9MPCORE, PL310, SDHCI) and one `subdir('pentax')` line in [`hw/arm/meson.build`](https://github.com/hcarvalhoalves/qemu/blob/pentax/hw/arm/meson.build). The fifth adds the plugins, [`k1hle.c`](https://github.com/hcarvalhoalves/qemu/blob/pentax/contrib/plugins/k1hle.c) and [`k1iitrace.c`](https://github.com/hcarvalhoalves/qemu/blob/pentax/contrib/plugins/k1iitrace.c), to `contrib/plugins/meson.build`.

To change the board or a plugin, edit in `qemu/` (a normal QEMU tree), commit on the fork's `pentax` branch and push it, then commit the submodule bump in this repository (`git add qemu`). A fix to QEMU proper goes in its own commit, not the board's. ninja rebuilds only what changed.

### Machines and adding a body

[`hw/arm/pentax/`](https://github.com/hcarvalhoalves/qemu/tree/pentax/hw/arm/pentax) is one core for the Milbeaut PRIME IV bodies and one small file per body:

| File | Contents |
|---|---|
| [`pentax.h`](https://github.com/hcarvalhoalves/qemu/blob/pentax/hw/arm/pentax/pentax.h) | `PentaxBody` (the body description) and the core's internal interface |
| [`machine.c`](https://github.com/hcarvalhoalves/qemu/blob/pentax/hw/arm/pentax/machine.c) | abstract machine type `pentax-common` (its properties), `pentax_init` (RAM, CPUs, GIC, L2, SDHCI), register-file windows and their override table |
| [`soc.c`](https://github.com/hcarvalhoalves/qemu/blob/pentax/hw/arm/pentax/soc.c) | reload timers, IPCU, MFS UART, F_I2C, audio DMA (record silence, play logged as `pentax-audio:`) |
| [`io.c`](https://github.com/hcarvalhoalves/qemu/blob/pentax/hw/arm/pentax/io.c) | body sub-MCU link, EXIU, GPIO inputs, A's DPU IO expander, host keyboard |
| [`nand.c`](https://github.com/hcarvalhoalves/qemu/blob/pentax/hw/arm/pentax/nand.c) | Denali NAND controller and chip, DMA ch0 |
| [`display.c`](https://github.com/hcarvalhoalves/qemu/blob/pentax/hw/arm/pentax/display.c) | XCH, LCD controller and scan-out, power-off screen, IZA |
| [`codec.c`](https://github.com/hcarvalhoalves/qemu/blob/pentax/hw/arm/pentax/codec.c) | RAW codec, JPEG codec |
| [`sensor.c`](https://github.com/hcarvalhoalves/qemu/blob/pentax/hw/arm/pentax/sensor.c) | scene, sensor mock, sensor-raw readout, B2Y development, LV picture, AE/AWB statistics, PPU link |
| [`af.c`](https://github.com/hcarvalhoalves/qemu/blob/pentax/hw/arm/pentax/af.c) | with `af=1`: the M100 line-sensor readout (UDC1, ADC to HDMAC1), the body AF motor (PWM H-bridge, pulse counters), `scene-focus` |
| [`k1ii.c`](https://github.com/hcarvalhoalves/qemu/blob/pentax/hw/arm/pentax/k1ii.c), [`kp.c`](https://github.com/hcarvalhoalves/qemu/blob/pentax/hw/arm/pentax/kp.c) | the `PentaxBody` of each body and its machine type (`pentax-k1ii`, `pentax-kp`) |

Each machine takes the same properties (`mmio-log`, `osd-top`, `honor-force`, `sensor-raw`, `sensor-raw-exposure`, `scene-ev`, `nand-image`, `af`, `scene-focus`, `scene-faces`, `jack`; `-M pentax-kp,help` lists them). What differs between bodies is data in the `PentaxBody`, never a body test in the core: image B entry, DPU key rows at reset, the body's keys on top of the common ones (`PentaxKey`: qcode, row/register, mask, toggle) and its rotary dials (`PentaxDial`: row, bit field, Gray codes, digit keys or two stepping keys), the sub-MCU CpuInformation commands it answers and their lengths, PPU register replies, flags for the KP's timer ch3 IRQ, SRIC chip-select pull-up, LV EXIU ch30 pulse and JPEG rate-pass sizes, and the image sensor's register link and exposure registers (`PentaxCis`: GPIO bit-bang pins or the SPI unit's select bit, the write frame's opcode and address width, the shutter / frames / gain register fields, the shutter's unit and offset, and the LV mode's lines per frame and line time; see [Exposure](#exposure)).

#### Machine diagram

What `-M pentax-k1ii` and `-M pentax-kp` build. QEMU's own devices are dark blue and the board's models are green. Mocks of chips outside the SoC are yellow with a dashed border. Host-side inputs and outputs are white, on the left.

```mermaid
%%{init: {'theme': 'base', 'themeVariables': {'primaryTextColor': '#000000', 'textColor': '#000000', 'lineColor': '#333333', 'clusterBkg': '#ffffff', 'clusterBorder': '#333333', 'titleColor': '#000000', 'edgeLabelBackground': '#ffffff', 'fontSize': '15px'}}}%%
flowchart LR
  subgraph host["Host"]
    kbd["Keyboard / QMP sendkey"]
    win["Display: cocoa, VNC, screendump"]
    sdimg["-drive if=sd image"]
    nandimg["nand-image (sparse)"]
    rawf["sensor-raw (or the colour bars)"]
    plug["k1hle TCG plugin<br/>(A: drive files, firmware hooks,<br/>Tv/Av report to 0x1F000000)"]
  end

  subgraph soc["Milbeaut PRIME IV SoC (hw/arm/pentax)"]
    direction TB
    subgraph cpus["Cortex-A9 MPCore"]
      cpu0["CPU0: image B (GUI, imaging)"]
      cpu1["CPU1: image A (body control)"]
      priv["SCU, GIC (256 IRQs), private timers<br/>0xF8100000"]
    end
    ram["RAM: SRAM 0x01000000, DDR 0x40000000 (2 GB)<br/>firmware loaded at 0x40000000 by -bios"]
    ipcu["IPCU mailboxes 0xFFF50000 (soc.c)"]
    tmr["Reload timers 0x2C011000 (soc.c)"]
    mfs["MFS UART / CSIO 0x2C090000 (soc.c)<br/>ch5 = console"]
    gpio["GPIO, EXIU, power block 0xD000xxxx (io.c)"]
    sdhci["SDHCI 0x36000000"]
    nand["Denali NAND + DMA 0x32800000 / 0x33000000 (nand.c)"]
    subgraph img["Imaging units (sensor.c, display.c, codec.c)"]
      pro["PRO: readout, PWCH writes, AE/AWB stats 0x2004xxxx"]
      b2y["B2Y development 0x2006xxxx"]
      iza["IZA resize 0x2008xxxx"]
      xch["XCH copy/fill 0x200D0000"]
      lcd["LCD controller 0x200C5000"]
      jpeg["JPEG codec 0x24138000"]
      rawc["RAW codec 0x200E0000"]
    end
  end

  subgraph ext["Chips outside the SoC (mocks)"]
    mcu["Body sub-MCU<br/>(MFS ch2 + handshake GPIOs; io.c)"]
    dpu["DPU expander: keys, dials<br/>(MFS ch1; io.c)"]
    ppu["PPU accelerator<br/>(MFS ch4 SPI + HDMAC; sensor.c)"]
    sensor["Image sensor mock: VD clock, CIS registers<br/>(K-1 II GPIO / KP SPI link), frame from sensor-raw<br/>scaled by the exposure, or scene (sensor.c)"]
  end

  cpu0 & cpu1 --- priv
  cpu0 & cpu1 --- ram
  cpu0 <--> ipcu <--> cpu1
  priv --- tmr & mfs & gpio & sdhci & nand & img
  mfs --- mcu & dpu & ppu
  gpio --- mcu
  gpio -->|"CIS link (K-1 II GPIO, KP SPI 0xD0005000)"| sensor
  sensor --> pro --> b2y --> iza --> lcd
  b2y --> jpeg
  pro --> rawc
  xch --- lcd
  kbd --> dpu & gpio & mcu
  lcd --> win
  mfs -->|console.txt| host
  sdimg --- sdhci
  nandimg --- nand
  rawf --> sensor
  plug -.-> cpu0 & cpu1
  plug -.->|"still Tv/Av, LV lens Av"| sensor

  classDef qemu fill:#1f4e8c,stroke:#0b2545,stroke-width:2px,color:#ffffff
  classDef board fill:#2e7d32,stroke:#1b4d1f,stroke-width:2px,color:#ffffff
  classDef mock fill:#fff3c4,stroke:#8a6d00,stroke-width:2px,stroke-dasharray:5 3,color:#000000
  classDef io fill:#ffffff,stroke:#000000,stroke-width:2px,color:#000000
  class priv,sdhci,cpu0,cpu1,ram qemu
  class ipcu,tmr,mfs,gpio,nand,pro,b2y,iza,xch,lcd,jpeg,rawc board
  class mcu,dpu,ppu,sensor mock
  class kbd,win,sdimg,nandimg,rawf,plug io
  style host fill:#f2f2f2,stroke:#000000,stroke-width:2px,color:#000000
  style soc fill:#f2f2f2,stroke:#000000,stroke-width:2px,color:#000000
  style cpus fill:#ffffff,stroke:#0b2545,stroke-width:2px,color:#000000
  style img fill:#ffffff,stroke:#1b4d1f,stroke-width:2px,color:#000000
  style ext fill:#f2f2f2,stroke:#000000,stroke-width:2px,color:#000000
```

- **CPUs:** both start at the body's entry, `PentaxBody.entry` (K-1 II 0x40200000, KP 0x40300000). CPU1 parks until image B releases it to run image A.
- **Device windows:** every device window is a register file, so reads return what was last written unless a model overrides them. `mmio-log` logs the writes.
- **Interrupts:** the imaging units, NAND, SD and timers raise their GIC lines (for example JPEG 0x44, LCD 0x4C, B2Y 0x51, SD 0x60, NAND 0x66, PPU 0x98).

The body descriptions as they stand ([`k1ii.c`](https://github.com/hcarvalhoalves/qemu/blob/pentax/hw/arm/pentax/k1ii.c), [`kp.c`](https://github.com/hcarvalhoalves/qemu/blob/pentax/hw/arm/pentax/kp.c); FACT from the source):

| `PentaxBody` field | K-1 Mark II 2.51 | KP 1.31 |
|---|---|---|
| `entry` (image B reset vector) | 0x40200000 | 0x40300000 (image A is 3 MB) |
| `keys_idle` (DPU rows 0-3 at reset) | FF FB FF FF (row 1 bit 2, afmode, is active-high) | FF FF FF FF |
| `keys` (on top of the common ones) | see [Buttons (K-1 II)](#buttons-k-1-ii) | see [Buttons (KP)](#buttons-kp); L is a toggle |
| `dials` | mode dial: row 2 bits 0-3, digit keys | mode dial row 3 bits 4-7 (digit keys), function dial row 2 bits 0-2 (`;` `'`), setting dial row 3 bits 0-3 (`-` `=`) |
| `mcu` (CpuInformation command: reply length) | 0x40: 3, 0x41: 4, 0x47: 4, 0x4E: 11, 0x51: 39, 0x58: 2, 0x5E: 39, 0x5F: 26, 0x72/0x73/0x74/0x7F: 1, 0x7E: 5 | as the K-1 II, except 0x41: 5, 0x4E: 10, and 0x53: 2 added |
| `ppu` (PPU register replies) | 0x50 (optical black): 32-byte reply, R, Gr, Gb, B = 0x205 x 0x100 | 0x1108 (SLVS-EC training): reads 3 |
| `tmr_irqs` | none (its verified runs depend on that) | bit 3 (reload timer ch3) |
| `sric_cs_pullup` | no (its port init drives the line high first) | yes |
| `lv_exiu_pulse` | no | yes (EXIU ch 30) |
| `jpeg_rate_size` | no (its rate passes also ask for 1/8 sizes, but its rate control was verified with full-size counts) | yes |
| `cis` (image sensor link and exposure registers, see [Exposure](#exposure)) | GPIO bit-bang, frames `02 reg val` | SPI unit 0xD0005000, frames `81 regHi regLo val` |
| `ae_afe_spi` (viewfinder AE sensor, see [AE metering sensor (K-1 II)](#ae-metering-sensor-k-1-ii)) | yes: its AFE on the SPI unit 0xD0005000, frames `regLo regHi v0 v1 v2 v3` | yes, the same AFE |
| `ae_ppu_wd`, `aewd_k` (AE wave detection in the PPU, see [AE metering sensor (KP)](#ae-metering-sensor-kp)) | no (wave detection in software on the PWCH0/1 frames) | yes; scale 8.5 (fitted) |


A new body on the same SoC (K-70, KF, ...) is a new file next to [`kp.c`](https://github.com/hcarvalhoalves/qemu/blob/pentax/hw/arm/pentax/kp.c): a `static const PentaxBody` filled from its firmware (entry, key matrix, dial codes, sub-MCU table lengths), a machine type with `.parent = TYPE_PENTAX_MACHINE` whose `init` calls `pentax_init(machine, &body)`, and its name in [`hw/arm/pentax/meson.build`](https://github.com/hcarvalhoalves/qemu/blob/pentax/hw/arm/pentax/meson.build); its raw's stored frame and picture area go in `pentax_raw_geos` ([`sensor.c`](https://github.com/hcarvalhoalves/qemu/blob/pentax/hw/arm/pentax/sensor.c)), a table of raw file formats that any machine accepts. Its `.cis` comes from a trace of its sensor register writes (hook the firmware's CIS write function and step Tv and ISO in M-mode LV, as expo/exp did); left 0 (`PENTAX_CIS_NONE`), the `sensor-raw` picture ignores the exposure (only `scene-ev`). Its `raw_w` / `raw_h` name its stored raw frame, the size of the colour bars the board makes without `sensor-raw`. Copy [`kp.c`](https://github.com/hcarvalhoalves/qemu/blob/pentax/hw/arm/pentax/kp.c) and change the data. When a body needs behaviour the core does not have, add a field to `PentaxBody` (data first; a callback only where the code itself differs), default 0 = today's behaviour, so the other bodies are unchanged. `k1hle` hooks firmware addresses, so it needs that firmware's table too (job 7's CaptureBayer and LV AE entries, recipe Tv/Av offsets and the AE cfg's lens Av: without them stills follow only the ISO and LV ignores the lens).

### Run

[`launch.sh`](../../launch.sh), the repository's single entrypoint, does all of this in one line: `./launch.sh FIRMWARE.zip [SAMPLE.DNG]`. It recognises the architecture from the update file's header and runs [`launch-prime-iv.sh`](launch-prime-iv.sh) for PRIME IV. Without a DNG, the sensor shows the board's colour bars and the card starts empty. It detects the body from the firmware and checks the DNG's model against it. It builds QEMU and the plugin, decompresses the firmware and extracts its drives, and creates the NAND image and an SD card holding the DNG. It turns the DNG into `sensor-raw` (dcraw) and `sensor-raw-exposure` (its Exif), caches everything in `$PENTAX_CACHE` (default `~/.cache/pentax-rom`), and opens the LCD window. The manual steps follow.

The K-1 II:

```sh
python3 prime-iv/firmware/pdecomp.py k1II_v251/fwdc240b.bin k1ii_plain.bin  # the 32 MB image, VA 0x40000000
QEMU=/path/to/qemu/build/qemu-system-arm prime-iv/emulator/run.sh 40     # -> out/console.txt, out/log.txt
LC_ALL=C perl -pe 's/\e\[[0-9;]*m//g; s/\r//g' out/console.txt  # strip the firmware's ANSI colours
```

The KP (as for the K-1 II, with its own image, A: drive and plugin model):

```sh
python3 prime-iv/firmware/pdecomp.py fwdc232b.bin kp_plain.bin          # "PENTAX KP" 1.31, 19 MB, VA 0x40000000
python3 prime-iv/firmware/respkg.py ...                                  # as for the K-1 II: A/ holds Icon, Jpeg, LE, RT, Sound, KB581s.bin
MODEL=kp FW=kp_plain.bin NAND=kp_nand.img QEMU=... prime-iv/emulator/run.sh 60 -plugin libk1hle.dylib,model=kp [-drive if=sd,format=raw,file=sd.img]
```

- [`run.sh`](run.sh) loads the image with `-bios` at 0x40000000 and starts both CPUs at the body's image B entry (`PentaxBody.entry`: K-1 II 0x40200000, KP 0x40300000). Core 1 parks itself, exactly as on the camera.
- UART ch5, the console, goes to `out/console.txt`. Use `-serial stdio` instead for live output. RX is modelled (the serial reaches the firmware's shell); B's shell still ignores input unless DebugService's factory-only "serial input" flag is set, which the `serial-shell` debug patch forces. See [Serial console shell](#serial-console-shell).
- Console prefixes: `[Cx]` is core 1 (image A, "CpuCore"); `[Dx]` is core 0 (image B, "DspCore"). The number is the firmware's millisecond tick, and the bracketed name is the task.
- `DISPLAY_OPT` picks the LCD output (default `-display none`): `DISPLAY_OPT="-display cocoa"` opens a 720x480 window, `DISPLAY_OPT="-vnc :0"` serves it over VNC. `QMP=sock` adds a QMP socket (`-qmp unix:sock,server,wait=off`; macOS limits the path to 103 bytes, so use a short relative one).

### Serial console shell

Image B runs a debug command shell (task `Shell`) on the console UART (ch5). Its
RX path is modelled faithfully ([`soc.c`](https://github.com/hcarvalhoalves/qemu/blob/pentax/hw/arm/pentax/soc.c) `pentax_uart_rx`: a byte typed into QEMU's serial lands in
the RX FIFO, sets SSR.RDRF (+3 bit 2), reports in FBYTE, and raises the ch5 RX
interrupt), so typed bytes reach the firmware exactly as on hardware. Two things
gate using it:

1. **Attach the serial so you can type.** The launcher's `SERIAL` env var hands
   QEMU a chardev for ch5 while still logging every byte to `console.txt` (via
   the chardev's `logfile`). Without it the console is `-serial file:` as before.
   - `SERIAL=stdio` — type in the terminal that ran the launcher.
   - `SERIAL="socket,path=/tmp/con.sock,server=on,wait=off"` — then `nc -U /tmp/con.sock` (or a script) connects; keeps the LCD/QMP free.
   - `SERIAL=pty` — QEMU prints the pty path to open with a terminal.

2. **The firmware only reads input in a factory mode.** B's shell (0x406788A4)
   reads the UART only when DebugService's "serial input" flag is set
   (FUN_4050785C). That flag is set only by the factory mode-set service
   (`SERIAL INPUT : %s`, 0x409050A8), which reads an authenticated factory file
   from the card; the emulator does not forge or bypass that file. Without it the
   console prints `Serial Input is disabled!` and stays output only. To use the
   shell, flash the `serial-shell` debug patch (see
   [`prime-iv/patches`](../patches/README.md)), which flips the one instruction
   in the flag getter so it always reports enabled. The patch is debug-only; it
   skips the gate and should not ship in a real firmware.

Full launch (K-1 II; same for the KP with `serial_shell_kp` and `kp_v131.zip`):

```sh
python3 prime-iv/patches/apply.py k1II_v251.zip serial_shell -o k1_serial.zip
SERIAL="socket,path=/tmp/con.sock,server=on,wait=off" DISPLAY_OPT="-display none" \
  ICOUNT=off ./launch.sh k1_serial.zip &
nc -U /tmp/con.sock                 # type a command, Enter; prompt is "->"
```

The prompt is `->`. Commands come from three tables (built-ins, plus
`A:\cmd_cc.txt` core-1 and `A:\cmd_dc.txt` core-0 names extracted from the
firmware's drives); `SYS_help` lists them (347 on the K-1 II 2.51). `SYS_help`
is the only name for the listing — plain `help` answers `'help' is not a valid
command.`. A sampler, by prefix: `SYS_` (`SYS_help`, `SYS_log`, `SYS_mm` memory
read, `SYS_reboot`, `SYS_rtc`, `SYS_Gitinfo`, `SYS_lenscpuinfo`), `SW_` inject a
button press (`SW_ok`, `SW_left`/`right`/`up`/`down`, `SW_info`, `SW_live`,
`SW_movie`, `SW_erase`, `SW_afmode`), `GUI_` (`GUI_disptest`, `GUI_dispgrid`,
`GUI_lcdreg`), `CAP_` imaging-pipeline tests (`CAP_JpgEnc`, `CAP_JpgDec`,
`CAP_Rotate`, `CAP_Affine`, `CAP_stilltest`), `CAF_` AF drive tests, `ppu_`
PPU register peek/poke, `sdbus`/`sdio_read`/`sdreg` card access, `AUD_` audio.
Most hardware-poking commands (`ppu_*`, `CAP_*`, `sdio_*`) exercise real board
models; the sensor/codec/card internals that are stubbed answer as the stub.

### Clock (`ICOUNT`)

With `ICOUNT=off` the board runs on QEMU's host-paced virtual clock: virtual time follows the host clock while the VM runs, and the two cores run in parallel host threads (MTTCG, the default for this Cortex-A9 machine). Every board device runs on that clock (`QEMU_CLOCK_VIRTUAL`: the reload timers and PWM, the UARTs, the AF model, the sensor frame clocks, the codecs, the LCD frame, audio); nothing in the board or in `k1hle` reads host time, and QMP `sendkey` holds a key for virtual milliseconds. So host latency between two guest instructions is virtual time too: tens of microseconds can pass inside a window of a few instructions (the AF count runs on, see [Autofocus](#autofocus-af1-in-progress)), and a busy host (several QEMUs at once) slows the guest relative to its own timers.

By default (`ICOUNT=on`, or unset) `launch.sh` runs on a deterministic clock instead: QEMU `-icount shift=3,align=on`, virtual time = 8 ns per guest instruction (both cores counted together), the cores in turns on one host thread. Any other `ICOUNT` value goes to `-icount` as it is (`ICOUNT=off` is the host clock).
- `shift=3` (125 M instructions per virtual second for both cores) is chosen for the host, not the SoC: on this host (arm64, 8 cores) it gives 0.85-0.9 of real time at the status screen and in LV, and catches up towards 1.0 in busier phases (F, drift over 20 s windows with `info jit`, both bodies with a DNG). `shift=2` gave 0.6-0.75, `shift=1` about 0.5. `align=on` keeps a fast host from running the guest ahead of real time; a slow one leaves it behind (QEMU prints `The guest is now late by ...`).
- `sleep=on` (QEMU's default) lets virtual time follow the host clock while both cores wait, so the camera keeps real-time pace when driven live. `sleep=off` jumps to the next timer instead: two runs without input printed byte-identical consoles (F), but idle time then runs about twice as fast as the wall clock here. With `sleep=on`, two such runs differed in a few console lines (the idle jumps follow the host).
- Keys: a QMP or window key lands at a host-dependent instruction, so runs driven that way differ after the first key (F: the same keys at the same virtual-time schedule gave different AF lines and JPEG bytes), and QEMU's record / replay (`rr=record`) refuses machines with more than one CPU. The board's `keys=FILE` script fires keys from a virtual-clock timer instead, at the same instruction every run: with `ICOUNT=shift=3,sleep=off`, two runs of the K-1 II with `15000 spc` (a still at 15 s) from the same NAND and card gave byte-identical consoles and SD images (F). `keys-log=FILE` writes every key the board gets in the script's format, so a live run's log replays it (the replay is the same every time; it differs from the live run, whose keys came between timer ticks). Start each replay from copies of the same `nand.img` and `sd.img`: the run writes back to both.
- The board adds a 100 us virtual timer under icount: without it a core's turn ran to the next timer deadline, core 1 first ran after about 1.5 M blocks of core 0, and the KP did not boot at shift 0-3 (A's log writer faulted at address 0; [`machine.c`](https://github.com/hcarvalhoalves/qemu/blob/pentax/hw/arm/pentax/machine.c), `pentax_quantum`).
- The occasional KP boot with an empty console is the same fault on the host clock (F, `ICOUNT=off`, KP through `launch.sh`: 3 of 21 boots, 0 of 3 under icount). With the cores in two host threads, core 1 (A) can run ahead of core 0 (B): A's log writer (0x40029FE4, `strb r3, [r7, r2]`) stores a record into the KP log ring at 0x413B0000 while its buffer pointer (+0x10) is still 0, a data abort at address 0 (DFSR 0x80D, from user mode). A's abort handler then spins on IPCU mailbox 3 with interrupts off, and B prints nothing (INF: it waits for A). The default clock (`ICOUNT=on`) runs the cores in turns and does not lose this race; with `ICOUNT=off` a KP boot with an empty `console.txt` is this race, so start it again.

What it gives (F, through `launch.sh`, one QEMU unless said; `ICOUNT=on` against the host clock):
- Boot, status, VF and LV stills (JPEG; PEF with File Format RAW on the KP), LV zoom and pan, movie (a 1920x1080 MOV), P mode following `scene-ev` in the viewfinder (colour bars) and in LV (each body's DNG), faces in LV (K-1 II DNG: the frame on the first screendump), settings kept across Q (KP: WB; K-1 II: EV +1.0 set with E and the rear dial from a `keys=` script, Q, and the next boot's still has Exposure Compensation +1.0 in its EXIF): the same results on both clocks.
- AF (K-1 II): AF-S 150-1100 beep within 1-9 pulses, AF-C 400 -> 900 -> 250, focus priority, MF -> capture -> AF, three stills with AF between: as on the host clock. Error lines in two 8-half-press runs each: host clock 0-3 `AF_SENSOR_READ_ERROR` (with `AF_DMAC_TRANSFER_ERROR`), 1-2 `SKIP_READ_UDC_COUNT_OVER`, 0-3 `VMS_CHANGE_TIME_OVER_ERROR`; icount none of them, also with the compare hold and the stall cap of [Autofocus](#autofocus-af1-in-progress) turned off (two runs each, 16 half-presses). Three QEMUs at once with keys on a virtual-time schedule: 7 of 8 half-presses beep in each, none ends short (no AfMotor stall).
- K-1 II viewfinder P with a night DNG (IMK14109) at `scene-ev` -2, 0, +3, +5: 4 of 4 stills with the host clock's exposures (1/80 F2.4 ISO 6400 to 1/125 F3.5 ISO 200), 3 `CANCEL ExcuteWaveDetectExposure` lines (host clock 2). This used to cancel every other frame and take 1 of 3 stills: the AE VSYNC and the VD were two timers re-armed from their callbacks, which drift by their own lateness (about 10 us a frame under icount), so the VSYNC walked to 1.2 ms after the frame end, inside B's exposure computation (FUN_40585694 cancels when a VSYNC comes during it, FACT), and stayed there for about a hundred frames; host jitter moved it on. Both now fire on the VD's grid ([AE metering sensor (K-1 II)](#ae-metering-sensor-k-1-ii)).
- Speed: 0.85-0.9 of real time (above) against about 1.0 on the host clock; boot to the status screen takes 1-2 s of host time on both.

### Board options

Each machine takes the same properties (`-M pentax-k1ii,PROP=VALUE` or `-M pentax-kp,PROP=VALUE`; `-M pentax-kp,help` lists them):

- **`osd-top=0`** draws OSD0 over OSD1 (default: OSD1 on top; unverified). **`honor-force=1`** blanks the LCD while 0x200C5410 bit 0 (forced black) is set (default off: the bit stays set while the status panel is drawn).
- **`sensor-raw=FILE`** (or `SENSOR=FILE` for [`run.sh`](run.sh)) is the image sensor's only input, for live view and stills on both bodies: the Bayer frame, u16 little-endian samples, row-major, the body's full stored raw frame, exactly the DNG's raw data. A file of another size is refused at start. Without it the board makes the body's frame itself: still 75% colour bars across the picture area (white, yellow, cyan, green, magenta, red, blue, black), 0.75^2.2 of white in linear light, R / 2.1 and B / 1.5 so that Daylight WB shows them neutral, black 64, "off" at 0.23% of white (with an exact 0 the KP's AE-sensor metering did not follow `scene-ev`; INF: its log grid):

  | | K-1 Mark II | KP |
  |---|---|---|
  | Stored raw frame (the file) | 7392x4950, 73,180,800 bytes, black 64 | 6112x4060, 49,629,440 bytes, black 64 at ISO 200 |
  | Picture area in it (`pentax_raw_geos`, [`sensor.c`](https://github.com/hcarvalhoalves/qemu/blob/pentax/hw/arm/pentax/sensor.c)) | 14,28, 7360x4912 (the DNG crop) | 60,44, 6016x4000 (the still's B2Y window and JPEG size) |

  The DNGs store black 64 up to ISO 800 and 128-1024 above it (KP ISO 1600: 512); give that black as `sensor-raw-black` and any of them works. [`launch.sh`](../../launch.sh) makes the file from its DNG argument; by hand, from one of the body's own DNGs (W x H as above): `dcraw -E -4 -t 0 -c X.DNG | python3 -c "import sys,numpy as n; W,H=6112,4060; d=sys.stdin.buffer.read(); n.frombuffer(d[-W*H*2:],'>u2').astype('<u2').tofile('X.raw')"` (dcraw writes a big-endian PGM of the untouched frame; checked equal to a pure-Python decode of the DNG strip). RAW codec starts self-clear (see the 0x200E0000 row), and the IZA format-0 resize (the capture thumbnail job) writes Y and CbCr (see Thumbnail). Each capture unit ends 100 ms after its own start (see the 0x20044900 row). The still readout puts the frame in guest memory, the RAW codec encodes it, so RAW (PEF and DNG) captures carry real raw data, and the board's B2Y model develops it with the registers and tables the firmware programmed: the JPEG (main, preview, thumbnail), the instant review, the PEF/DNG previews and the WB / Custom Image screens' backgrounds are the firmware's own development, so Custom Image, white balance and D-Range settings change them (see Capture). Live view is developed from the same frame (see Live view development).
- `scene-ev=EV` (default 0, -12..12) scales the scene's brightness by 2^EV for the live-view picture developed from `sensor-raw` and for the AE/AWB statistics (see AE/AWB statistics). It can be changed while the camera runs: `python3 prime-iv/emulator/qmp.py qmp.sock qom-set '{"path": "/machine", "property": "scene-ev", "value": "2"}'`. It is the light on the scene: the LV picture and statistics are also scaled by the exposure the firmware programs (see [Exposure](#exposure)), so in P LV AE brings the picture back. The still readout is scaled by it too, through the still's k (see Exposure).
- **`sensor-raw-black=N`** (default 64) is the `sensor-raw` frame's black, its DNG's BlackLevel; [`launch.sh`](../../launch.sh) passes it. The board rebases the frame to black 64 at load, and the readout then adds the black the firmware programs in the trim unit (+0x0C: 0x40 at ISO 400, 0x400 at ISO 6400 on the K-1 II, FACT). Left at 64 for a high-ISO frame, the extra black reached development as signal and the WB gains made it magenta (KP black 512: R/G 1.10, B/G 1.04; with the option 0.95 / 0.87; the camera's preview 1.01 / 0.93).
- **`sensor-raw-exposure=T:ISO[:F]`** (default `1/125:100:8`) is the `sensor-raw` frame's own exposure, its DNG's ExposureTime, ISO and FNumber (`exiftool -ExposureTime -ISO -FNumber X.DNG`; `1/160:400:8` for IMK12675, `1/2000:200:6.3` for IKP13537). The frame is scaled by the exposure the firmware sets over this one (see [Exposure](#exposure)); with the default a 1/125 F8 ISO 100 still is not scaled (x 1.000). ISO stands for the sensor gain the raw was read at: on the K-1 II ISO 100 is 1x and ISO 400 4x (FACT); ISO 200 reads at gain 1 on both bodies, its x2 applied in development (FACT on the KP, INF on the K-1 II; see Exposure), so for a raw at ISO 200 `:100` may be the closer value (INF; the KP tests use `1/2000:200`). The colour bars are taken at the default: P meters them at about EV 13 on both bodies (1/250-1/320 F7.1 ISO 200), and an M still at 1/125 F8 ISO 100 is not scaled (k = 1).
- `nand-image=FILE` gives the NAND controller a chip; `python3 prime-iv/emulator/mknand.py nand.img [DRIVES]` makes an image (one for both bodies, apart from the B:/E: files) holding the record that clears `E000` and the B: and E: FAT drives, with DRIVES (`respkg.py`'s output) the package's B/ and E/ files on them (see NAND and E000).
- **`af=1`** (the default; `af=0` turns it off) turns on the AF hardware modelled so far: the M100 AF sensor link and its line-sensor readout, image A's 1 ms AF tick, the body AF motor and a K-AF lens, so the firmware shows AF.S, reads the AF sensor and drives the lens. Work in progress: AF-S and AF-C focus, the AF beep plays and focus-priority release waits for focus (K-1 II; see [Autofocus (`af=1`, in progress)](#autofocus-af1-in-progress)). With 0 the board has no AF sensor and an A lens (MF only).
- **`scene-focus=PULSES`** (with `af=1`; default 400) is where the subject is sharp: the lens position in AF motor pulses from the infinity end (0-1200; the lens starts at 600). The AF sensor's phase difference follows the lens position minus this value. It can be changed while the camera runs: **Machine > Subject Distance...** in the QEMU window (macOS) asks for the value, showing the current one; or, with the launcher started as `QMP=/tmp/k1.sock ./launch.sh ...`, `python3 prime-iv/emulator/qmp.py /tmp/k1.sock qom-set '{"path": "/machine", "property": "scene-focus", "value": 800}'`.
- **`scene-faces=X:Y:W:H[/X:Y:W:H...]`** (default none, at most 8) lists the faces in the scene, as rectangles in 0..1 of the raw's picture area (the table above; the LV picture shows that area): the live-view face detector reports each one instead of the faces it finds itself (see [Face detection (AHIP)](#face-detection-ahip)). Make the rectangle the inner face, cheek to cheek, centred between the eyes and the mouth; the firmware then checks it on the picture itself, so it must hold a real face. The check is sensitive to the placement: on one test raw 1 of 8 rectangles drew the frame, and the same-size rectangle centred on the frame the detector itself drew (about 0.01 of the width away) did not; on a raw whose face the library rejects no rectangle draws it. It can be changed while the camera runs (`qom-set` as for `scene-ev`, `"value": ""` for none). For the test portrait below (`arm720.jpg`, from before the board went raw-only): `scene-faces=0.54:0.348:0.12:0.185`.
- **`jack=0|1|2|3`** (KP only; default 0) is the plug in the cable switch / microphone jack, sent as byte 4 of the sub-MCU's CpuSwitch (0x41) reply: 0 none, 1 a plug (no icon), 2 a cable switch, 3 a microphone (F: one KP boot each through `launch.sh`, the status screen shows a cable-switch or microphone icon at the bottom right with 2 or 3, nothing with 0 or 1). The plug is read at start; a cable switch's release signals are not modelled. See the sub-MCU row in [What differs from the K-1 II](#what-differs-from-the-k-1-ii-and-the-fix-for-each).
- **`keys=FILE`** is a key script on the virtual clock, one event a line: `MS KEY [down|up]`, MS virtual milliseconds from power-on (fractions allowed), KEY a QKeyCode name as for QMP `send-key` (`spc`, `p`, `ret`, ...); without `down`/`up` the key is held 100 ms; `#` starts a comment. **`keys-log=FILE`** writes every key the board gets (window, QMP, script) in that format. See [Clock](#clock-icount) for exact replay.
- **`mmio-log=FILE`** logs the writes the firmware programs (see [Capturing what the firmware programs](#capturing-what-the-firmware-programs-into-the-imaging-pipeline)).

### The k1hle plugin

```sh
python3 prime-iv/firmware/respkg.py k1II_v251/fwdc240b.bin Adrive  # A:, B:, E: files from the update package -> Adrive/A/...
python3 prime-iv/emulator/mknand.py nand.img Adrive                 # the NAND with those drives (KP: kp_nand.img from its package)
QMP=qmp.sock D="-d guest_errors,plugin" NAND=nand.img QEMU=... prime-iv/emulator/run.sh 55 \
  -plugin ./libk1hle.dylib                        # add DISPLAY_OPT="-display cocoa" for a window
python3 prime-iv/emulator/qmp.py qmp.sock screendump '{"filename": "/abs/path/lcd.png", "format": "png"}'
```

- `k1hle` does six high-level jobs (numbered as before; job 1, the A: drive, is gone: A: is a FAT volume in the NAND image, see [NAND](#nand-nand-image)), each marked `ponytail:` in [`contrib/plugins/k1hle.c`](https://github.com/hcarvalhoalves/qemu/blob/pentax/contrib/plugins/k1hle.c): on the KP rewrites the startup listener's SRIC result from NG (0x11003) to OK (0x11002) so the camera starts in `Normal` instead of `DspOnly` (the K-1 II's SRIC boots on the board's model), writes the first-boot markers 0xA55A5AA5 at 0x429AE0E0/E4/F8 so the GUI starts in mode 1 rather than the language-select mode 159 (with `markers=0` it draws the Language/言語 grid, and Down moves its highlight), opens/closes the shutter instantly for live view (see Live view), plays the mirror/shutter drive and the release gate for a still (see Capture), and skips auto power off: SwitchService's `TriggerShutDown` (0x404B41B0) returns at once for cause 1, which comes about a minute after the last key (that cause 1 is auto power off is inferred), so long tests don't end with the camera off. Other causes (card door, battery) still shut down. Seventh, it reports each still's Tv and Av (the ISO only to its own log) and the aperture the live-view AE believes the lens is at to the board (see [Exposure](#exposure)). `sric=0` and `markers=0` turn the second and third off, `apo=1` keeps auto power off; its log lines (`k1hle: drive event 400007 (shutter open)`) go to `log.txt` with `-d plugin`.
- Hook guard: `k1hle` keeps an FNV-1a sum of the 16 stock bytes at every PC it hooks (both bodies) and checks it when the PC is first translated. A firmware or patch that changes those bytes gets `k1hle: WARNING: firmware differs at hooked PC 0x... (NAME, sum ..., stock ...): the hook may bypass the change` on stderr; the hook still runs. Bytes deeper in a function a hook replaces whole (the A: file calls, APO, SRDT) are not checked.

How a boot on the board reaches the status screen, and where the NAND's A: drive and `k1hle`'s jobs 2-3 decide the path. QEMU's CPUs are dark blue, firmware steps purple, `k1hle`'s decisions white.

```mermaid
%%{init: {'theme': 'base', 'themeVariables': {'primaryTextColor': '#000000', 'textColor': '#000000', 'lineColor': '#333333', 'clusterBkg': '#ffffff', 'clusterBorder': '#333333', 'titleColor': '#000000', 'edgeLabelBackground': '#ffffff', 'fontSize': '15px'}}}%%
flowchart TB
  subgraph bootf["Boot on the board"]
    direction TB
    bios["-bios: the flat image at 0x40000000"]
    cpu0["CPU0 at PentaxBody.entry: image B<br/>(K-1 II 0x40200000, KP 0x40300000)"]
    cpu1["CPU1 at the same entry: parks until B releases it,<br/>then image A at 0x40000000"]
    rtos["Each image starts its REALOS,<br/>factories run (BasicFactory ... RootFactory)"]
    adrv{{"A: in the NAND image?<br/>(mknand.py)"}}
    aempty["A: empty: B asserts on every missing file<br/>(icons, sounds, SRIC firmware)"]
    sric{{"SRIC result at the<br/>startup listener (job 2)"}}
    dsp["NG 0x11003:<br/>StartupMode : DspOnly"]
    nrm["Rewritten to OK 0x11002:<br/>StartupMode : Normal"]
    mk{{"First-boot markers 0xA55A5AA5<br/>written? (job 3)"}}
    lang["Language select:<br/>mode 159 (KP 148)"]
    stat["Status screen: mode 1<br/>(after 281 on the K-1 II, 259 on the KP)"]
  end
  bios --> cpu0 & cpu1
  cpu0 -->|"release word = 1, SEV"| cpu1
  cpu0 & cpu1 --> rtos --> adrv
  adrv -->|"no plugin"| aempty --> sric
  adrv -->|"yes"| sric
  sric -->|"no plugin, or sric=0"| dsp
  sric -->|"k1hle"| nrm
  dsp -->|"no plugin (sric=0 alone: not documented)"| lang
  nrm --> mk
  mk -->|"yes (default)"| stat
  mk -->|"markers=0"| lang

  classDef qemu fill:#1f4e8c,stroke:#0b2545,stroke-width:2px,color:#ffffff
  classDef board fill:#2e7d32,stroke:#1b4d1f,stroke-width:2px,color:#ffffff
  classDef mock fill:#fff3c4,stroke:#8a6d00,stroke-width:2px,stroke-dasharray:5 3,color:#000000
  classDef io fill:#ffffff,stroke:#000000,stroke-width:2px,color:#000000
  classDef fw fill:#5b2a86,stroke:#2e1445,stroke-width:2px,color:#ffffff
  classDef mem fill:#dbe9f7,stroke:#1f4e8c,stroke-width:2px,color:#000000
  classDef real fill:#e6e6e6,stroke:#555555,stroke-width:2px,stroke-dasharray:5 3,color:#000000
  class bios io
  class cpu0,cpu1 qemu
  class rtos,aempty,dsp,nrm,lang,stat fw
  class adrv,sric,mk io
  style bootf fill:#f2f2f2,stroke:#000000,stroke-width:2px,color:#000000
```

`k1hle` needs `model=kp` too: its hook addresses are per firmware (no auto-detect).

The plugin's hooks per firmware (FACT, [`contrib/plugins/k1hle.c`](https://github.com/hcarvalhoalves/qemu/blob/pentax/contrib/plugins/k1hle.c), tables `fnpcs` and `mdls`; KP addresses found by matching the K-1 II code):

| Job | K-1 Mark II 2.51 | KP 1.31 |
|---|---|---|
| 1. A: drive (CFileSystemService): removed, A: is in the NAND image | was vtable 0x40DD08AC; Open 0x40635008, Close 0x406350FC, Read 0x40635188, Seek 0x406352E4, GetSize 0x406353FC | was vtable 0x40E0F230; 0x40702BF4, 0x40702CE8, 0x40702D74, 0x40702ED0, 0x40702FE8 |
| 2. SRIC result OK (startup listener) | - (board SRIC model) | 0x404E0088 |
| 3. First-boot markers | written on entry to FUN_40460BF0, at 0x429AE0E0/E4/F8 | mode select 0x404998EC, language mode 148, markers at 0x430ABCDC/E0/F4 |
| 4. Shutter open / close (LV) | PermitShutterOpen FUN_4026232C / PermitShutterClose FUN_402623D0, branches at 0x402623B4 / 0x40262448, listener FUN_40261A68 (state +0x3B) | open only: PermitShutterOpen 0x40355690, branch 0x40355718, listener 0x40354E1C (state +0x38); the LV still's shutter close FUN_40355838 gets its power hold (FUN_4070C868 returns 1 there) |
| 5. Still capture | drive events, release gate (0x402BDB14), CaptureBayer waits (lr 0x4038A82C / 0x4038A8EC) | PermitMirrorUp 0x403552E8 / FUN_4035B108, PermitExposure 0x403554F8 / FUN_4035B274, PermitMirrorDown's request FUN_4035B378 (its drive post, 0x4035B3E8), CaptureBayer waits (lr 0x40934938 / 0x40934A2C), sequence end FUN_4035564C, release gate (0x4045F68C, `af=0` only), DspState wait (lr 0x40635518) and the SRIC date (FUN_405EE970); see [Capture (KP)](#capture-kp) |
| 6. No auto power off (TriggerShutDown) | 0x404B41B0 | 0x404A8290 |
| 7. Exposure report (mechanism mock 0x1F000000, see [Exposure](#exposure)) | CaptureBayer FUN_40389180 (recipe Tv +0x0C, Av +0x10); LV AE FUN_40235DFC, cfg +0x88, stores 0x402369F8 / 0x40236B44 | CaptureBayer FUN_40932CA8 (recipe Tv +0x44, Av +0x48); LV AE FUN_408EC7F4, cfg +0x84, stores 0x408ED488 / 0x408ED5D4 |

### Rear LCD

The rear LCD is scanned out to a QEMU display (`DISPLAY_OPT`, see Run) and to QMP screendumps. With the `k1hle` plugin the camera draws its status screen; each body's screens are in its own section.

**LCD scan-out.** The board registers a 720x480 graphic console. Each update clears it to black and draws the main (Vram) layer 0x200C4200 while its trigger 0x200C4100 reads running and its format (+0) is 4 (NV12). The layer's size is +4 (H<<16 \| W), Y +0x10, CbCr +0x20 (Cb first, as the board's decoder writes it; the hardware's order is not verified, but colours match the previews), with pitches +0x40 / +0x50, re-read every update (double buffered). It is converted as BT.601 full range (JFIF): the decoded `Menu.jpg` matches Pillow's decode within 2 levels, and the firmware's own black is Y 0, CbCr 0x80 (FUN_402ECD1C). The firmware stops the layer (0x200C4100 = 2) for the status screen; after leaving playback the screendump is byte-identical to the status screen before it. Then, for OSD0 (0x200C6000) then OSD1 (0x200C7000) (`osd-top`), while its trigger (+0x100) reads running, draws every area i whose bit is set in +0x540: size +0x400+4i (W [15:0], H [29:16]), address +0x440+4i, stride +0x4C0+4i, 32 bpp in memory order R,G,B,A, alpha-blended. The addresses are re-read every update because the firmware double-buffers both OSDs. Not modelled (marked `ponytail:`): other main-layer formats, area and layer positions (all at 0,0), HDMI output.

### Buttons (host keyboard)

The board registers a QEMU keyboard handler, so the keys below work in a `-display cocoa` window, over VNC, and from QMP (`input-send-event`, or HMP `sendkey` through `human-monitor-command`). A scans the keys about every 42 ms, and B's GUI makes the key repeat and long press itself. Key events go through a queue on the board: each is applied once that key's last change has stood 150 ms and the last key-down of any key 500 ms, in virtual time, so a short host tap is held long enough and a burst of taps is played out one by one instead of lost (B's GUI, slower on the emulated core than on the camera, drops a press that comes while it still draws the previous one: 7 menu taps at 200 ms down / 200 ms up moved 6 tabs). Host autorepeat downs are dropped. A fast burst therefore lags, about 2 taps a second.

```sh
python3 prime-iv/emulator/qmp.py qmp.sock human-monitor-command '{"command-line": "sendkey m 300"}'  # MENU, held 300 ms
```

The core has one set of keys for every body (`PentaxKey` entries in [`io.c`](https://github.com/hcarvalhoalves/qemu/blob/pentax/hw/arm/pentax/io.c)); each body adds its own on top (`PentaxBody.keys`) and its rotary dials (`PentaxBody.dials`). The body tables are [Buttons (K-1 II)](#buttons-k-1-ii) and [Buttons (KP)](#buttons-kp). The common keys:

| Host key | Camera input | Wire (0 = pressed) |
|---|---|---|
| Return | OK | DPU row 0 bit 0 |
| E / G | EV / Green (KP: `sw_xvavset` / green) | DPU reg 1 bit 3 / 5 |
| S | Shutter half press | power block 0xD0004008 bit 1 |
| Space | Shutter full press (also half) | GPIO 0xD0002000 bit 5 (SwR) + 0xD0004008 bit 1 |
| A | AF button | GPIO 0xD0002034 bit 1 |
| `[` / `]` | Front e-dial one detent (fd -1 / +1) | UDC count 0x2C014040 +2 / -2 |
| `,` / `.` | Rear e-dial one detent (rd -1 / +1) | UDC count 0x2C014080 +2 / -2 |
| P | Playback | sub-MCU CpuSwitch (0x41) byte 0 bit 2 (`sw_disp`, switch 0x2F); every press and release pushes a 0x41 frame |
| Q | main switch, a toggle: each release flips it (starts on); both bodies | power block 0xD0004008 bit 0 (`sw_main`); see [Power-off and the main switch](#power-off-and-the-main-switch) |

- Playback is switch 0x2F, which the firmware's name table calls `sw_disp` (the switch-test screen FUN_40942E78 labels it `DISP`). It is GUI key 26 in the UiSwitchTranslator table 0x40D1772C. It is not on A's key matrix but on the body sub-MCU: CpuSwitch byte 0 bit 2, which B stores at 0x416022C0 (FUN_405F710C) and A copies to SwitchInfo byte 12 (FUN_400BF2DC; location table 0x40A51D44). The K-1 II's GPS button (H) is bit 6 of the same byte. Not wired: the light switch (`sw_light` 0x30, bit 5); the door stays closed. SD1 detect and write-protect follow `-drive if=sd` (see SD card).

How a host key reaches the GUI, as the board and the firmware pass it on. Addresses tagged K-1 II are that body's only (the KP's shared section is at 0x41300000). Board models are green, firmware code is purple, shared memory is light blue; the dashed edge is inferred.

```mermaid
%%{init: {'theme': 'base', 'themeVariables': {'primaryTextColor': '#000000', 'textColor': '#000000', 'lineColor': '#333333', 'clusterBkg': '#ffffff', 'clusterBorder': '#333333', 'titleColor': '#000000', 'edgeLabelBackground': '#ffffff', 'fontSize': '15px'}}}%%
flowchart TB
  subgraph inpath["Input path"]
    direction TB
    subgraph hst["Host"]
      hk["Keyboard, VNC,<br/>QMP sendkey"]
    end
    subgraph brd["Board (io.c)"]
      kmap["Key tables: common PentaxKey list<br/>+ PentaxBody.keys, PentaxBody.dials"]
      dpu["DPU expander mock (MFS ch1):<br/>key rows 0-3, reg 1"]
      pwr["Power block 0xD0004008:<br/>bit 0 sw_main, bit 1 half press"]
      gp["GPIO 0xD0002000 bit 5 (SwR),<br/>0xD0002034 bit 1 (AF)"]
      udc["UDC counts 0x2C014040 / 0x2C014080<br/>(front / rear e-dial)"]
      mcu["Sub-MCU mock: CpuSwitch 0x41 frame<br/>(byte 0 bit 2 = Playback)"]
    end
    subgraph imgb["Image B (CPU0)"]
      cpucom["CpuCommunication: CpuSwitch<br/>to 0x416022C0 (FUN_405F710C; K-1 II)"]
      gui["Key handler FUN_40687094 (K-1 II), UiSwitchTranslator<br/>(K-1 II 0x40D1772C, KP 0x40D976C4): GUI modes"]
    end
    subgraph imga["Image A (CPU1)"]
      scan["Image A key and switch reads: key scan about every 42 ms<br/>(K-1 II FUN_400BE97C, KP FUN_400D2D3C), and on the K-1 II: power block FUN_4001FE44,<br/>SwR/AF GPIOs (SwitchService FUN_400149EC), dial counters FUN_4001D5E0"]
    end
    shm["Shared section:<br/>key bitmap 0x41600020 (K-1 II)"]
  end
  hk --> kmap
  kmap --> dpu & pwr & gp & udc & mcu
  dpu & pwr & gp & udc --> scan
  mcu -->|"MFS ch2"| cpucom
  cpucom -->|"A copies it to SwitchInfo byte 12 (FUN_400BF2DC; K-1 II)"| scan
  scan --> shm
  shm -.->|"to B's key handler (inferred)"| gui

  classDef qemu fill:#1f4e8c,stroke:#0b2545,stroke-width:2px,color:#ffffff
  classDef board fill:#2e7d32,stroke:#1b4d1f,stroke-width:2px,color:#ffffff
  classDef mock fill:#fff3c4,stroke:#8a6d00,stroke-width:2px,stroke-dasharray:5 3,color:#000000
  classDef io fill:#ffffff,stroke:#000000,stroke-width:2px,color:#000000
  classDef fw fill:#5b2a86,stroke:#2e1445,stroke-width:2px,color:#ffffff
  classDef mem fill:#dbe9f7,stroke:#1f4e8c,stroke-width:2px,color:#000000
  classDef real fill:#e6e6e6,stroke:#555555,stroke-width:2px,stroke-dasharray:5 3,color:#000000
  class kmap,dpu,pwr,gp,udc,mcu board
  class cpucom,gui,scan fw
  class shm mem
  class hk io
  style inpath fill:#f2f2f2,stroke:#000000,stroke-width:2px,color:#000000
  style hst fill:#ffffff,stroke:#000000,stroke-width:2px,color:#000000
  style brd fill:#ffffff,stroke:#000000,stroke-width:2px,color:#000000
  style imgb fill:#ffffff,stroke:#000000,stroke-width:2px,color:#000000
  style imga fill:#ffffff,stroke:#000000,stroke-width:2px,color:#000000
```

### Power-off and the main switch

Q is the main switch, a toggle: each release flips it (starts on), on both bodies; it drives power block 0xD0004008 bit 0 (`sw_main`). Off runs the firmware's shutdown (`ShutDown process...`, settings saved to NAND, `Good-bye...`); when the firmware then cuts power (it writes 8 to power block 0xD0004000, only ever at that point), the board blanks the LCD to `Camera off` / `Close the window` and logs `pentax: camera powered off`. QEMU keeps running, and switching on again does not restart the camera (no power-on model): quit and boot again. The camera saves its settings only at this shutdown (see NAND). Auto power off is skipped by `k1hle` (job 6); `apo=1` keeps it.

### SD card

```sh
prime-iv/emulator/mksd.sh sd.img 256 101_0707 ~/Desktop/101_0707/IMK12675.DNG  # MBR + FAT32, files in DCIM/101_0707/
QMP=qmp.sock NAND=nand.img QEMU=... prime-iv/emulator/run.sh 60 -plugin ./libk1hle.dylib \
  -drive if=sd,format=raw,file=sd.img
```

- [`mksd.sh`](mksd.sh) (macOS: `hdiutil` + `diskutil`, no root) builds a raw image whose size must be a power of two (QEMU's SD model requires it). It lets `diskutil` format the card as FAT32 (512-byte clusters at 256 MiB), copies the files with `cp -X`, then checks them with `cmp` and the FAT with `fsck_msdos -n`. Elsewhere (Linux) it runs [`mksd.py`](mksd.py), which writes the same layout itself (MBR partition at LBA 63, 512-byte clusters, 32 reserved sectors, 2 FATs, label K1II; 8.3 names only); its card passes `fsck_msdos`, and both bodies mount it and write a JPEG to it. Never commit the image.
- The card is slot 1, always writable (QEMU refuses `readonly=on` for SD: `Cannot use read-only drive as SD card`). Without `-drive` the board is as before: no card, slot-1 detect high.
- **Slot 2 (K-1 II).** `-drive if=sd,index=1,...` is the second slot (the launcher: `SD2=card2.img`; the KP has one slot and refuses it). Both slots share the one card host: B's SdBusSwitch (FUN_40291748, `SdBusSwitch.cpp`) picks the slot with GPIO 0xD0002028 bit 1 (0 = SD1, 1 = SD2; its `m_pcSwitchPort`, GPIO device 0x47 = driver 112) and enables the switch with bit 0 (active low, `m_pcEnablePort`, device 0x46 = driver 111; F, the driver objects read from RAM), saving and restoring the host's clock, bus width and interrupt settings per slot around it. The board moves the selected slot's card onto the host's bus and parks the other (`pentax_sd_switch` in [`machine.c`](https://github.com/hcarvalhoalves/qemu/blob/pentax/hw/arm/pentax/machine.c)) without an eject or insert: through QEMU's `sdbus_reparent_card` (which powers the host off and re-inserts after 1 s) slot 2 fell back to MMC CMD1 and slot 1 to "no card or mount error". Detect and write-protect come from the sub-MCU, CpuSwitch byte 1 bits 6/7. Verified (F, launcher, K-1 II, two 256 MB cards): the status screen shows both slots with 11 shots each; the firmware initialises each card once (CMD0 ... CMD6 per slot) and reads both FATs. Writing to slot 2 (Rec menu card-slot options) is a manual test.
- What the firmware does at boot (`-trace sdcard_*`): CMD0, CMD8, ACMD41 (arg 0x51FF8000, asks for 1.8 V; QEMU's card does not grant it, so no CMD11), CMD2/3/9/7, ACMD42, ACMD51, ACMD13, ACMD6 (4-bit bus), CMD6 in query mode only (no high-speed switch), then ADMA2 reads: CMD17 for the MBR and boot sector, and CMD18 + auto-CMD12 in 32 KB chunks over the whole FAT (free-space count), then the root and `DCIM` directories. About 4,000 blocks read, none written, at boot. No register outside the standard SDHCI block (0x36000000-0x360000FF) is touched.
- **ADMA2 byte addresses (a change to QEMU proper).** The firmware's FAT layer reads an unaligned file range as a cached head sector plus a direct ADMA2 transfer of the rest to `buf + head` (e.g. `buf + 0x1FE`). Stock QEMU masks descriptor addresses to 4 bytes, so the data landed 2 bytes early. The DNG reader (buffered, 4 KB window from file offset 2, FUN_4047CE3C) then read the SubIFD offset from 648 instead of 646, sought to 0x7B2C0002 and gave up with "This image cannot be displayed". [`hw/sd/sdhci.c`](https://github.com/hcarvalhoalves/qemu/blob/pentax/hw/sd/sdhci.c) now keeps the address byte-exact (marked `ponytail:`; its own commit in the fork, and it applies to every board).

Verified results: [SD card and playback (K-1 II)](#sd-card-and-playback-k-1-ii); the KP mounts the same card (shots remaining 13 in its control panel) and plays its DNG (see [Boot and screens (KP)](#boot-and-screens-kp)).

### Playback

```sh
QMP=qmp.sock NAND=nand.img QEMU=... prime-iv/emulator/run.sh 75 -plugin ./libk1hle.dylib -drive if=sd,format=raw,file=sd.img
python3 prime-iv/emulator/qmp.py qmp.sock human-monitor-command '{"command-line": "sendkey p 300"}'  # Playback
python3 prime-iv/emulator/qmp.py qmp.sock screendump '{"filename": "/abs/path/pb.png", "format": "png"}'  # 7 s later
python3 prime-iv/emulator/pbcheck.py /abs/path/pb.png ~/Desktop/101_0707/IMK12675.DNG  # the check: prints OK
```

[`prime-iv/emulator/pbcheck.py`](pbcheck.py) (needs exiftool and Pillow) compares the image area of a playback screendump with the DNG's own preview (`exiftool -PreviewImage`, turned by its Orientation). It asserts that the per-channel median of the pixel difference is at most 24 levels (the median ignores the OSD over part of the picture) and that the upright preview matches better than the preview turned 180 degrees. It also takes a plain JPEG as the reference, e.g. a card JPEG against its playback.

- What the firmware does on P (MMIO log, CPU store watch on the Vram):
  1. It reads the `101_0707` directory, the DNG header and IFD0, then the EXIF IFD and the Pentax MakerNote.
  2. It decodes the 720x480 4:2:2 MakerNote preview on the JPEG codec (JPMODE 0x39) into a semi-planar buffer.
  3. XCH mode 6 copies the Y and CbCr planes.
  4. The IZA runs four passes: an affine rotate to 480x720, a black fill of a 736x480 4:2:0 buffer, then a Y resize and a CbCr resize into a 320x480 window at x = 200.
  5. The CPU copies that buffer into the back Vram (FUN_402ECF34 → FUN_402EC568), flips the main layer to it (0x200C4210) and starts the layer (0x200C4100 = 1).
  6. It then decodes the full 7360x4912 SubIFD1 JPEG (4.8 MB) and repeats the pipeline. Four halving resizes bring it to 864x576, then XCH copies, rotate, fill and resize run as above, and the CPU copies into the other Vram buffer, which becomes the shown image about 2 s after P.

The trace above is the K-1 II's; the verified results are in [SD card and playback (K-1 II)](#sd-card-and-playback-k-1-ii) and [Buttons (KP)](#buttons-kp).

### Raw-only sensor

Board, both bodies. `sensor-raw` is the image sensor's only input: every live-view, metering and still path reads the raw frame, a DNG's through [`launch.sh`](../../launch.sh) or, without one, colour bars the board makes in the body's raw format (see Board options). Before, a host JPEG (`sensor-image`) and the bars took a separate path for each feature (scaled in linear light, statistics approximated, stills encoded from the JPEG by the board), and raw files from it held no picture. Removed: `sensor-image`, `scene-exposure`, the scene code and the mechanism mock's ISO word (+0xC). A capture unit now always ends 100 ms after its own start (it used to join a pending end without a raw).

Verified (both bodies, real launches through `launch.sh` with a fresh NAND and SD card, QMP keys and screendumps looked at; "bars" = no DNG, "DNG" = the K-1 II's IMK12675 (1/160 F8 ISO 400) and the KP's IKP13537 (1/2000 F6.3 ISO 200)):

| Feature | K-1 II bars | K-1 II DNG | KP bars | KP DNG |
|---|---|---|---|---|
| Boot to the status screen, no E000 | OK | OK | OK | OK |
| LV picture | OK | OK | OK | OK |
| M: Tv changes LV brightness (centre luma) | 1/60: 141 -> 147 (bars near clip) | 1/60: 29 -> 46 | 1/200: 139 -> 123 | 1/200: 113 -> 89 |
| M: ISO changes LV brightness | ISO 800: brighter | ISO 200: 29 -> 39 | not exercised (no KP ISO key, as before) | not exercised |
| P: LV AE settles | 1/250 F7.1 ISO 200, k 1.24 steady | 1/160 F4 ISO 200 | 1/320 F7.1 ISO 200, k 1.18 steady | 1/320 F7.1 ISO 200 |
| EV compensation (E held, rear dial) | +2.0: 1/100 F2.5, k 6.7 steady | +0.7 -> +1.3: 103 -> 117 | +2: 1/80 F2.4 | -1: 123 -> 81, +1: 169 |
| LV histogram (Rec menu 5 > Live View) | OK (the bars' spikes) | not run | OK | not run |
| AWB / statistics | white bar neutral (232, 232, 232) | natural colours | white bar neutral | natural colours |
| WB Tungsten in LV | blue shift (bars mostly clipped) | blue | blue shift | blue |
| Custom Image in LV | Monochrome: grey bars | Monochrome | Natural: hues change | Natural |
| Viewfinder AE metering follows `scene-ev` (P stills at 0 / +2 / +4 / -2) | 2323 / 1381 / 488 / 3906 us, as the old host-scene bars within 1/8 EV | (unchanged path) | 2323 / 1381 / 488 / 3906 us, identical to the old bars | identical to the old build |
| LV zoom | x2, pan | x2, pan | x2-x16 | x2-x16, pan, x16 |
| Still JPEG, developed | OK (Mono + Tungsten applied) | OK (Monochrome applied) | OK | OK |
| RAW+ DNG file | OK: 38 MB, dcraw decodes the bars | (unchanged path) | OK: 26 MB, dcraw decodes the bars | (unchanged path) |
| Capture review, playback | OK | OK, `pbcheck` card vs playback OK | OK | OK |
| Movie LV (V), record (Space, 2-3 s, Space), V back; MOV checked with `avmediainfo` and decoded (`movframes.swift`) | OK: bars | OK: the scene | OK: bars | OK: the scene |
| Face detection (`af=1`, `scene-faces=0.54:0.348:0.12:0.185`) | candidate in the AHIP list (score 0x80000, centre 192, 91 of 320 x 208), no FD error, no frame (no face) | same | same | same |
| `af=1` boot and half-press | OK | OK | `AfSensorReadout.cpp:1138` asserts, as before (open, AF) | same |

- Face frame drawing was not shown end-to-end on raw: no freely licensed K-1 II or KP DNG with a face was found (raw.pixls.us, CC0, has none with a person for these bodies), so the library's own verification of a face had nothing to pass.
- With the bars, EV +2 in P on a scene already near clipping used to run LV AE to its limit (ISO 6400, 0.6 s): with a black bar of exactly 0 the statistics could not reach the target (INF: that run also had zoom, Tungsten and Monochrome set). With off at 0.23% the same EV +2 settles (k 6.7), and the KP's AE sensor follows `scene-ev` (above).
- `reg.sh` (K-1 II, bars, fresh NAND) got a new baseline: status, playback and MENU screens differ from the old one by design (no E000 with the NAND image, still bars). Two runs: byte-identical to it; LV centre luma 140.7 in both; viewfinder still 1/125 F8 ISO 100, JPEG written. The playback card was then rebuilt with [`mksd.sh`](mksd.sh) holding one bars JPEG from that capture (the old card's files are gone), so the status and playback baselines were made again from it (MENU and no-card status unchanged); with that card `reg.sh` is IDENT and the LV screendumps byte-identical to the previous build's. KP `cap.sh` from LV: card JPEG 6016x4000 4:2:2, playback `pbcheck` OK, no assertions.

### Live view

```sh
QMP=qmp.sock NAND=nand.img QEMU=... prime-iv/emulator/run.sh 60 -plugin ./libk1hle.dylib [-drive if=sd,format=raw,file=sd.img]
python3 prime-iv/emulator/qmp.py qmp.sock human-monitor-command '{"command-line": "sendkey l 300"}'  # LV (again: back)
python3 prime-iv/emulator/qmp.py qmp.sock screendump '{"filename": "/abs/path/lv.png", "format": "png"}'  # 10 s later
SENSOR=$PWD/X.raw QMP=... prime-iv/emulator/run.sh 60 ...      # a body's raw frame (Board options), = -M pentax-k1ii,sensor-raw=...
```

Mocks, from the highest level that works (each marked `ponytail:` in the source, rows in the table below):
- **Image sensor:** no sensor, AFE, PRO or B2Y. One virtual-clock timer (about 15 fps) raises VD and end-of-frame while the firmware has VD enabled. When the IZA live-view job starts (IZACTL1 bit 15 set, which playback's jobs never set) the board writes the current frame as NV12 into the job's output port, which is the Vram the firmware flips right after, so the firmware's OSD lands on top. The picture is developed from the `sensor-raw` frame (a file of a known size, K-1 II 7392x4950 or KP 6112x4060, on either body, or the board's colour bars) every frame with the B2Y registers the firmware programmed for it (see Live view development below), so Custom Image and, where the firmware changes the LV gains, white balance show at once; and it follows the shutter and gain the firmware writes to the image sensor (see [Exposure](#exposure)), so LV AE settles and EV compensation and M-mode Tv / Av / ISO change the picture, the meter and the histogram.
- **PPU:** a register file. Each SPI transfer completes when MFS ch4 starts it, after the firmware has marked it in flight. Writes are stored and reads return them, except the body's replies (the K-1 II's optical-black read, register 0x50, returns the level the firmware expects, see AE/AWB statistics; the KP's 0x1108) and the KP's AE wave-detection result. A request is a header (8 bytes: `00 00` write or `01 01` read, the register address LE, `00 00`) and its data: a write sends both in one transfer, a read sends the header and then a data phase. The driver splits a request into transfers of at most 0x80 bytes (FUN_405CD318, FUN_405CD670) and re-arms only the counts for a continuation, so a transfer that starts where the last one ended continues the request. Registers the firmware reads (one K-1 II and one KP LV + still run): K-1 II 0x4 (then written back with bit 14 set) and 0x50; KP also 0x1024, 0x1108, 0x1110, 0x1118, 0x111C, 0x3F016, 0x3F01C, 0x3F020 and 0x20000. `ponytail:` no register has a side effect (status bits, write-1-to-clear, self-clearing start bits); one goes in `PentaxBody.ppu` when a status read starts to matter.
- **AE/AWB statistics:** the PWCH6 statistics are written from the raw (see AE/AWB statistics), so LV AE and AWB run on both bodies.
- **Shutter:** `k1hle` posts the drive events for open and close at once. With the close (and the capture's mirror-down) it also drops port 0x7e (0xD000202C bit 7), which the skipped drive-task branches would have done, so the next aperture drive raises it again and the board's ack starts on that edge (see Capture).
- **M100 AF sensor** reported absent, **SRIC** sensor-ready high, **aperture** drive acked (high until the first read at least 2 ms after the request) (GPIO levels).

On top of these, each body's description adds what its LV needs: the KP's timer ch3 interrupt, PPU register 0x1108, EXIU ch 30 pulse and the L toggle (see [Live view (KP)](#live-view-kp)); the K-1 II's PPU optical-black reply (see [Live view (K-1 II)](#live-view-k-1-ii)).

- What the firmware programs (MMIO log): IZA port 1 = 720x480, config 0x201, Y and CbCr pitch 1920, CbCr at Y + 1920·1088 (Vram 0xA0F01000 / 0xA10FF000); the display main layer is NV12. That the port's format code 2 means 4:2:0 is an inference from the display reading it as NV12 with correct colours.

One live-view frame: what the camera's own path would be (grey, dashed: not modelled), what the firmware does each frame (purple), and what the board puts in its place (green). Dashed edges are inferred.

```mermaid
%%{init: {'theme': 'base', 'themeVariables': {'primaryTextColor': '#000000', 'textColor': '#000000', 'lineColor': '#333333', 'clusterBkg': '#ffffff', 'clusterBorder': '#333333', 'titleColor': '#000000', 'edgeLabelBackground': '#ffffff', 'fontSize': '15px'}}}%%
flowchart TB
  subgraph lvf["Live view, per frame"]
    direction TB
    subgraph cam["On the camera (not modelled)"]
      sens["Image sensor"]
      ppu["PPU accelerator"]
      lvds["PRO LVDS 0x20040200"]
      b2yd["B2Y sensor-direct (DINSEL 1),<br/>window 2444x978 (KP 2000x800)"]
      yw0["YW0 ring, 4 banks"]
    end
    subgraph fwb["Firmware (image B)"]
      step["LV frame step: WBGARR/WBGAGR, tone and gamma<br/>tables, YRTRG, IZA job 0x48005"]
      iza["IZA LV job (IZACTL1 bit 15):<br/>YW0 bank 0 to the 720x480 Vram"]
      tri["LV 3A: AWB (K-1 II gains to<br/>LiveViewService +0x8508) and AE"]
      hcp["Histogram Display on: CPU copies<br/>256 bins from MPI RAM A after the job"]
      fdt["Face detection task + AHFD library:<br/>waits for an AHIP frame (flag 8)"]
    end
    subgraph brd["Board"]
      vd["VD clock: virtual timer, about 15 fps<br/>(PRO VHDINTFLG, GIC 0x41)"]
      pix["Frame into IZA port 1 at the job start:<br/>developed from sensor-raw (or the bars)<br/>with the programmed WB, CC, tone, gamma and exposure;<br/>the part the job's AFFINE matrix picks (zoom)"]
      cis["CIS register file: shutter (SHR, SVR) and gain<br/>written over the link; with sensor-raw scales<br/>the picture and the statistics"]
      hst["IZA Monitor (slot 9): Y bytes of port 1<br/>counted into MPI RAM A 0x24110000"]
      st["AE/AWB statistics (PWCH6, started once at LV start,<br/>runs free): at each VD while TRG bit 0 is set"]
      lcd["LCD scan-out: NV12 main layer<br/>+ OSD0, OSD1, 720x480 console"]
      ahip["AHIP (GIC 0x50): capture at the frame end =<br/>Y of the picture at 320x208 + histograms;<br/>search: the frontal classifier<br/>(or the scene-faces)"]
    end
  end
  sens -.->|"inferred"| ppu -.->|"LVDS, inferred"| lvds --> b2yd --> yw0 --> iza
  vd --> step --> iza
  step -->|"registers and tables, read by the board"| pix
  iza -->|"job start"| pix
  pix -->|"the GUI flips the Vram, draws OSD0 / OSD1"| lcd
  st --> tri
  tri -->|"WB gains, next frames"| step
  tri -->|"shutter and gain (CIS link)"| cis
  cis --> pix & st
  pix -->|"Monitor loaded"| hst --> hcp
  pix -->|"capture started"| ahip --> fdt

  classDef qemu fill:#1f4e8c,stroke:#0b2545,stroke-width:2px,color:#ffffff
  classDef board fill:#2e7d32,stroke:#1b4d1f,stroke-width:2px,color:#ffffff
  classDef mock fill:#fff3c4,stroke:#8a6d00,stroke-width:2px,stroke-dasharray:5 3,color:#000000
  classDef io fill:#ffffff,stroke:#000000,stroke-width:2px,color:#000000
  classDef fw fill:#5b2a86,stroke:#2e1445,stroke-width:2px,color:#ffffff
  classDef mem fill:#dbe9f7,stroke:#1f4e8c,stroke-width:2px,color:#000000
  classDef real fill:#e6e6e6,stroke:#555555,stroke-width:2px,stroke-dasharray:5 3,color:#000000
  class sens,ppu,lvds,b2yd,yw0 real
  class step,iza,tri,hcp,fdt fw
  class vd,pix,st,lcd,cis,hst,ahip board
  style lvf fill:#f2f2f2,stroke:#000000,stroke-width:2px,color:#000000
  style cam fill:#ffffff,stroke:#000000,stroke-width:2px,color:#000000
  style fwb fill:#ffffff,stroke:#000000,stroke-width:2px,color:#000000
  style brd fill:#ffffff,stroke:#000000,stroke-width:2px,color:#000000
```

### Capture (shutter)

```sh
cp sd.img shot.img                                                     # the mksd.sh card; the camera writes to it
QMP=qmp.sock D="-d guest_errors,plugin" NAND=nand.img QEMU=... prime-iv/emulator/run.sh 90 \
  -plugin ./libk1hle.dylib -drive if=sd,format=raw,file=shot.img
python3 prime-iv/emulator/qmp.py qmp.sock human-monitor-command '{"command-line": "sendkey spc 1000"}'  # at the status screen
# ~30 s later quit (QMP quit), then read a COPY of the card:
cp shot.img look.img && hdiutil attach -readonly -mountrandom /tmp -imagekey diskimage-class=CRawDiskImage look.img
cp /tmp/dmg.*/DCIM/102_0101/IMGP0001.JPG . && hdiutil detach /dev/diskN    # N from the attach output
exiftool -Model -ImageSize -YCbCrSubSampling IMGP0001.JPG

# boot again with shot.img, P, screendump, then: python3 prime-iv/emulator/pbcheck.py pb.png IMGP0001.JPG
```

The still path with `sensor-raw`, from the readout to the files and the review (details in the bullets below and in [ARCHITECTURE.md 4a-4c](../firmware/ARCHITECTURE.md#4a-the-raw-bayer-buffer-and-the-raw-codec-k-1-ii-and-kp-stills)). The firmware runs every step; the units are the board's models (green), buffers are light blue, host files white. Dashed edges: inferred, or the path without `sensor-raw`.

```mermaid
%%{init: {'theme': 'base', 'themeVariables': {'primaryTextColor': '#000000', 'textColor': '#000000', 'lineColor': '#333333', 'clusterBkg': '#ffffff', 'clusterBorder': '#333333', 'titleColor': '#000000', 'edgeLabelBackground': '#ffffff', 'fontSize': '15px'}}}%%
flowchart TB
  subgraph capf["Still capture"]
    direction TB
    raw["sensor-raw frame<br/>(K-1 II 7392x4950, KP 6112x4060;<br/>a file, or the board's colour bars)"]
    subgraph rdo["Readout (PRO write units)"]
      k1rd["K-1 II: PWCH0,<br/>one-line pitch, at 0xA9BC5440"]
      kprd["KP: PWCH1 even lines, PWCH0 odd lines,<br/>one frame at 0x6FAA1440"]
    end
    buf["Raw Bayer buffer (DDR)"]
    prch["PRO read PRCH0 / PRCH1<br/>(even / odd lines)"]
    stats["AE/AWB unit via PWCH6<br/>(source: memory)"]
    awb["WhiteBalanceCalcPipeService:<br/>still AWB, MakerNote 0x0405"]
    b2y["B2Y development<br/>(K-1 II two strips, KP one)"]
    yw0["YW0: full size"]
    yw1["YW1: 720x480 preview"]
    cpy["XCH mode 6 copy"]
    izt["IZA resize (format 0):<br/>160x120 thumbnail"]
    jpg["JPEG encoder: two rate passes,<br/>then the final"]
    rawc["RAW codec 0x200E0000:<br/>PEF (RCTL1 0x01) / DNG (0xC1)"]
    rev["ViewLastImage: XCH 6 / 1 to 4:2:0,<br/>CPU copy to the Vram"]
    lcd["Instant review<br/>(mode 4) on the LCD"]
    sd["Exif and FAT writers:<br/>SD card DCIM/..."]
  end
  raw -->|"copied at the readout start,<br/>scaled by ISO, Tv and Av (k1hle report)"| k1rd & kprd
  k1rd & kprd --> buf
  buf --> prch
  prch --> stats --> awb
  awb -.->|"WB gains (inferred)"| b2y
  prch --> b2y
  b2y --> yw0 & yw1
  yw0 -->|"main"| jpg
  yw1 --> cpy
  cpy -->|"preview"| jpg
  cpy --> izt -->|"thumbnail"| jpg
  cpy --> rev --> lcd
  buf --> rawc
  jpg & rawc --> sd

  classDef qemu fill:#1f4e8c,stroke:#0b2545,stroke-width:2px,color:#ffffff
  classDef board fill:#2e7d32,stroke:#1b4d1f,stroke-width:2px,color:#ffffff
  classDef mock fill:#fff3c4,stroke:#8a6d00,stroke-width:2px,stroke-dasharray:5 3,color:#000000
  classDef io fill:#ffffff,stroke:#000000,stroke-width:2px,color:#000000
  classDef fw fill:#5b2a86,stroke:#2e1445,stroke-width:2px,color:#ffffff
  classDef mem fill:#dbe9f7,stroke:#1f4e8c,stroke-width:2px,color:#000000
  classDef real fill:#e6e6e6,stroke:#555555,stroke-width:2px,stroke-dasharray:5 3,color:#000000
  class raw,sd io
  class k1rd,kprd,prch,stats,b2y,cpy,izt,jpg,rawc,lcd board
  class awb,rev fw
  class buf,yw0,yw1 mem
  style capf fill:#f2f2f2,stroke:#000000,stroke-width:2px,color:#000000
  style rdo fill:#ffffff,stroke:#000000,stroke-width:2px,color:#000000
```

Mocks, from the highest level that works (each marked `ponytail:`):
- **Release and mechanics (`k1hle`; K-1 II, see [Capture (KP)](#capture-kp) for what the KP needs):** ReleaseCheck's gate bytes are cleared, so Space releases: the live-view one always, A's release-lock bit (CpuCoreState bit 0x21) only while A has no AF (`af=0`); with `af=1` A clears it itself once it focuses (focus priority, see [Autofocus](#autofocus-af1-in-progress)). The mirror-up, exposure, readout and mirror-down drive events (0x400001, 0x400004, 0x400005, 0x400018, 0x400002) are posted to ReleaseService's listener at once instead of driving motors. The mirror-down event replaces only the drive request's post of drive-task flag 0x10 (the bl at 0x4057C0E8 in FUN_4057C050; KP 0x4035B3E8), so `PermitMirrorDown` itself runs (its wait, power-hold assertion, state 3 and flag clear) and a patch to it is not bypassed. With the mirror-down (and LV's shutter-close) event `k1hle` also drops port 0x7e, 0xD000202C bit 7, as the drive-task branches it replaces would, so the next aperture drive (LV restart) gets its ack. The drive task also ends the release sequence, which `k1hle` now plays too (K-1 II): with the mirror-down event it sets the shared release phase (SRAM 0x0120FC01, shared variable 0x69) to 6, as the drive task does once the mirror is down, and back in CaptureBayer B sleeps 10 ms and runs ReleaseService's own sequence end FUN_402622E8 (phase 0 and "Sequence request" 0x71 with 0 to A); see [Autofocus](#autofocus-af1-in-progress) for why A needs it. The DspState wait (flag 0x1000, lr 0x4055C5A0) and the MakerNote's ShootingInformation (tag 0x404, FUN_404E6E10) are no longer HLE on the K-1 II: over four stills the flag came with no timeout (three of the four after more than the 1 ms timeout it used to get) and the ShootingInformation was never NULL, so the plugin's timeout and NULL guard are gone (the KP keeps its DspState timeout, without which its capture stays in mode 259). Each shot logs two `Assertion failed : ' IsPowerHoldOn() '` lines (ReleaseService.cpp, PermitExposure and the mirror-down permit): the power-hold state (FUN_40640648 on the service at 0x4125053C, item 4 = 1) that PermitMirrorUp waits for is off again by then, likely because the drive task that holds it is skipped (inferred). Image A runs its own release sequence: B's "Sequence request" 0x71 / 0x40 stops A's key scan until the sequence ends, then A clears the flag, replies 0x71 and scans again (the plugin no longer hides the flag from A's tick).
- **Sensor readout and development (board):** every PRO write unit (PWCHn), OBD and B2Y development pass the firmware starts "finishes" 100 ms later without moving pixels; VD keeps coming from the live-view frame clock. The start of a PWCH0 or PWCH1 readout (TRG 0x20044900 / 0x20044A00 = xx01) also writes the `sensor-raw` frame into guest memory. FACT (MMIO logs of stills): the unit's PWS +4 = s names its trim unit 0x20044100 + s·0x100, which holds PTRMVS +0x50 (first sensor line), PTRMVW +0x58 (lines) and PTRMHW +0x5C (samples per line); the unit writes to PWSA +0x1C at pitch PWLSIZE +0x20. K-1 II still: PWCH0 only, s 0, 4950 x 7392 from line 106 at 0xA9BC5440, pitch 14784 (one line). KP still: PWCH0 (s 0, from line 119) at 0x6FAA4400 and PWCH1 (s 1, from line 118) at 0x6FAA1440, each 2030 x 6112 at pitch 24448 (two lines), so PWCH1 writes the even and PWCH0 the odd lines of one 6112 x 4060 frame at 0x6FAA1440, the address the DNG encode later reads (HSIZE 6112, VSIZE 4060, MSA 0x6FAA1440). The board's rule: a readout of pitch k lines (k = PWLSIZE / (2 x PTRMHW)) is every k-th line of a frame k x PTRMVW tall, starting at frame line PTRMVS mod k (INF; k 1 on the K-1 II, 2 on the KP); when that frame is the file's size, it gets those rows of the file, and the frame's line 0 is what the RAW codec and development accept as the copied frame. Other readouts are only logged (`pentax: sensor-raw: readout WxH pitch P is not the file's size, not copied`), except the K-1 II viewfinder AE sensor's 152-sample frames on PWCH0 and PWCH1 (pitch 0x260, see [AE metering sensor (K-1 II)](#ae-metering-sensor-k-1-ii)), which are skipped quietly (they used to log every ~30 s); the copy logs `pentax: sensor-raw readout -> 0xADDR pitch P WxH line L`. `ponytail:` the whole frame lands at the start, and it is the same frame in every shot, scaled by the exposure (see [Exposure](#exposure)).

- **Development (board, with `sensor-raw`):** when a B2Y pass ends (its 100 ms timer) after a frame was copied, with DINSEL 0x20061094 bit 0 = 1 (input = the PRO stream) and PRCH0 (0x20045600 = xx01) started since the last unit end (the firmware starts it 1 ms after YRTRG), `pentax_develop` ([`sensor.c`](https://github.com/hcarvalhoalves/qemu/blob/pentax/hw/arm/pentax/sensor.c)) runs on the host with the virtual clock stopped (about 1 s per strip). It reads the strip the firmware programmed: PRCH0 PRSA (even lines) and PRCH1 PRSA (odd lines; their difference = PRLSIZE / 2 = the line pitch, checked), PRHSIZE bytes per line, 2 x PRVSIZE lines, then the B2Y window PDIHSTA/PDIVSTA, PDIHSIZ x PDIVSIZ (K-1 II: 14/134, 3776 or 3720 x 4922 = the DNG's crop origin, two strips per still; KP: one strip, 60/44, 6022 x 4016 in the frame from line 0, PRCH0/PRCH1 one line apart at pitch two lines; the camera's own full-size JPEG lines up with the raw at 60/44 too, not at the DNG's DefaultCropOrigin 6/16). Per sample: `>>` read unit 0 M2PBSFT [3:0] (2: 14 -> 12 bit), `+` PZSFTA2 0x20041A04 (11-bit signed, -16 = the black 64 at 12 bits; -32 at ISO 1600 and -64 at ISO 3200, where the real black is higher: the board subtracts at most the file's black, else high-ISO stills lost up to 48 levels and turned blue), white-balance gain WBGARR/WBGAGR / 256 per CFA site (YRIMGSEL [17:16] = colour at the stream's (0,0)), clip WBLV. Then a bilinear demosaic, the CC1-CC5 3x3 matrix / 256 (when CCCTL bit 0), the tone-control gain table 0x24120800 (u16, 0x1000 = 1.0, indexed by the TCYC-weighted 12-bit Y >> 2), the 256-entry gamma LUTs 0x24123500/3600/3700 (R/G/B, index x >> 4, linear in between) and the YC1-YC5 matrix / 256 (+128 on chroma). YW0 (YWCTL bit 0) gets the window rows from YW0HTRM's skip column, YW0HTRM's width wide (when YW0MD bit 14), 4:2:2 semi-planar at YW0A00/A10 and pitches YW0DEF0/1; YW1 (bit 1) gets a box-averaged resize by YW1HRSZ/VRSZ [31:16] / 1024 (10.22 / 10.23 for 7360x4912 -> 720x480), YW1TRMH's width and start column, (PDIVSIZ - 1) x 1024 / VRSZ = 480 lines. The KP never writes YW1TRMH (FACT, MMIO log): width 0 there means the whole resized width, (PDIHSIZ - 1) x 1024 / HRSZ = 720 (INF; 481 lines). Window (0,0) = output (0,0) makes both strips join exactly (YW0 strip 2 skips 64 columns, YW1 strip 2 starts 3 columns in). The sensor-direct B2Y passes (YWCTL 0x211, no PRCH start) and passes before any copied frame keep the no-raw behaviour below. `ponytail:` no ELF noise filter, edge enhancement (sharpness), luma NR, colour LPF, chroma suppress, multi-axis colour (identity in every dump), deknee or gamma fine-step tables 0x24122400..; YW2 is not written; one strip window above 8192 columns, or one outside the PRCH area, is logged (`pentax: sensor-raw: B2Y window ... not developed`) and not developed. Which register means what is listed per row in [What the board models](#what-the-board-models), FACT or INF.
- **RAW codec (board, with `sensor-raw`):** the encode the RAW writers use (RCTL1 bit 10 = 0) is modelled: HSIZE (+0x44) x VSIZE (+0x48) u16 samples at MSA (+0x50, the readout buffer), Huffman DPCM with the firmware's CODE/LEN tables, to MDA (+0x54), byte count in CCNT (+0x60). PEF mode (RCTL1 0x01, DEFINIT 0): the same-colour sample two columns left, columns 0/1 from two rows up, no byte stuffing. DNG mode (RCTL1 0xC1, DEFINIT 0x2000): lossless JPEG (predictor 1, 2 components): columns 0/1 from the row above, 0xFF stuffed with 0x00; the firmware writes the SOF3/DHT/SOS header and the EOI around the stream itself. The encode runs only on the frame the readout copied: MSA must be that readout's address and HSIZE x VSIZE its size (this also bounds the host buffers). Otherwise, and without `sensor-raw`, it only completes, as before, with CCNT = DSIZE (the file then has no raw data; logged `pentax: sensor-raw: encode WxH at 0xADDR is not the copied frame, not encoded`). Samples and DEFINIT are clamped to 14 bits (`ponytail:`, the K-1 II's depth), and the stream is cut at CLMT. Without a copied frame the B2Y outputs (YW0 full size, YW1 the 720x480 preview) are filled by the JPEG encoder below instead.
- **JPEG encoder (board):** a host libjpeg encode of the encoder's own input planes: Y at JIMGAY +0x430 (pitch +0x410), Cb,Cr pairs at JIMGACB +0x434 (pitch +0x414, every other line for 4:2:0), JIMGSH x JIMGSV, quantization as below. Main = YW0 directly, preview = the XCH copy of YW1, thumbnail = the IZA resize of that copy, so all three are the development above (`ponytail:` a 4:4:4 input would be read as 4:2:2; no still uses it). The KP's rate passes (1/8 and 1/4 of the size, see the KP section) sample those planes nearest neighbour; at full size the KP took the main picture for 64 times its size and stored it at the coarsest quantization (545 KB, posterized). The firmware's two rate-estimation passes only count bytes; the final pass writes the stream. JPBYTCNT is always the full length, so the firmware's own rate control can retry with a lower Q. The virtual clock is stopped while libjpeg runs, so host encode time (0.1-0.2 s per 7360x4912 pass) is not guest time.
- **Thumbnail (board, IZA):** the capture's IZA job (IZACTL1 0x40005, slots 7 and 29) is a resize with port format 0, Y and CbCr in one job: the 736x512 preview input (720x480 picture, pitch 736) to 160x104 at line 8 of the 160x120 4:2:2 thumbnail (slot 29 list words 7/8 = x 0..159, y 8..111). The board now does both planes for format 0 (before, it took it for a CbCr-only pass and wrote garbage; without `sensor-raw` the encoder ignores that input, so nothing visible changed). `ponytail:` the whole 736x512 port is the source, so the 16 pad columns and 32 lines below the picture show as a thin band at the thumbnail's right and bottom; the real input window is in a register not decoded.
- **Instant review:** the review (mode 4) shows the 720x480 preview the last encodes read (B2Y YW1, which XCH mode 6 copied to 0xB7475800 / 0xB74F4000; 0xA4BEE400 / 0xA4C6CC00 in an LV capture), the developed raw frame. ViewLastImage FUN_408D35A4 (same-size branch FUN_408D33FC) converts it from 4:2:2 to 4:2:0 at 0xBE445400 / 0xBE49B800 with XCH mode 6 (Y) and mode 1 (CbCr: XDVW 240, +0x24 = 0xAAAAAAAA, so source lines 0, 2, 4, ...), then the CPU copies it to the Vram (FUN_402EC568 via FUN_409BE12C, then FUN_402ECF34). The board's XCH mode 1 copies the source lines whose bit is set in +0x24 (32-line cycle, MSB = line 0; that +0x24 is the line mask is an inference: the job halves the line count and keeps the width). YW1 is Y 0x200612C0, C 0x200612D0, pitches 0x20061300/0x20061304, enabled by YWCTL 0x20061204 bit 1 (720x480 4:2:2). History, before the board went raw-only: without `sensor-raw` the board wrote the host scene into YW1 itself when B2Y completed, as a stand-in (after a short Space tap the firmware runs the review XCH copies straight after the B2Y pass, before the preview encode, and on the KP the review was then about 60% green (zeros) from the second shot on; with a 1 s press the encode came first). That write is gone: the review is always the developed YW1.

### Live view development

Board, with `sensor-raw`. FACT (MMIO logs of LV sessions, K-1 II and KP): every LV frame the firmware programs WBGARR/WBGAGR 0x2006004C/50 and memcpys the tone and gamma tables (0x24120800, 0x24123500-0x24123800) before YRTRG, and that comes before the IZA LV job; CC1-5 0x200600A0-B0 with CCCTL 0x20060080 and 0x20060BD4 are written at LV start and on each Custom Image change. The real path is sensor-direct (PRCH never started, DINSEL 1), a B2Y window of 2444x978 (K-1 II; INF: a 1/3 x 1/5 readout) into the YW0 ring, then the IZA LV job resizes YW0 bank 0 to the 720x480 Vram. The board does not model that path. At the IZA LV job start it develops each port-1 pixel straight from the raw file: it box-averages the RGGB quads of the pixel's cell of the still's picture area, from a per-body table picked by the file's size (`pentax_raw_geos` in [`sensor.c`](https://github.com/hcarvalhoalves/qemu/blob/pentax/hw/arm/pentax/sensor.c), a table of raw file formats, not per machine; K-1 II 7392x4950: 14,28, 7360x4912 = the DNG crop; KP 6112x4060: 60,44, 6016x4000 = the still's B2Y window and JPEG size; R at even sites; FACT from the stills), takes them to 12 bit with black -16 as the still path does (file facts; the LV PRO registers are not read), then applies WBGARR/WBGAGR and the WBLV clips per site, G = (Gr + Gb) / 2, then the same CC, tone, gamma and YCbCr stage as the still development (`pentax_b2y_px`, shared with `pentax_develop`). The guest clock is stopped while it runs. It is scaled by the programmed exposure (see [Exposure](#exposure)). `ponytail:` no 3H/5V readout, no YW0 or IZA resize model; the area is a table because LV has no still registers to read it from. Without a raw of a known size LV shows the scene as before. Either body's raw develops in either body's LV; the stills take only the body's own (the readout size must match).

### AE/AWB statistics

Board, both bodies. The AE/AWB unit (0x20044000) writes block statistics through PRO write unit PWCH6; the LV AE and AWB and the still's AWB read them. Model (`pentax_aeawb`, [`sensor.c`](https://github.com/hcarvalhoalves/qemu/blob/pentax/hw/arm/pentax/sensor.c); FACT = the firmware's reader FUN_403c2884 / KP FUN_4057e72c, proof against a camera DNG; details in ARCHITECTURE.md 4c):
- Output at PWSA 0x20044F1C, per block row: `u32 Ysum[W]`, then W x `{u32 N, Rsum, Gsum, Bsum}`; sums over 2x2 RGGB quads of 12-bit samples, G = (Gr + Gb + 1) >> 1, Y with the AEYK weights. Grid: origin +8/+0xC, block +0x10/+0x14, counts +0x18/+0x1C (7 bits), windows +0x20/+0x24.
- Source PWCH6 +4 bit 0 = 1 (a still): the frame in guest memory through PRCH0/PRCH1 (PRSA, PRLSIZE, PRHSIZE, M2PBSFT), black included, exactly as the hardware. 0 (LV): the sensor, black-free: the `sensor-raw` picture-area cell per block (as the LV picture) (`ponytail:` every 4th quad, the grid's own offsets ignored as in the LV picture), times the programmed exposure (which includes 2^`scene-ev`), as the LV picture (see [Exposure](#exposure)).
- When: at the PWCH6 end, and in LV at each VD while its TRG bit 0 is set (the unit runs free; the firmware only moves PWSA), then PWCH6 INTFLG bit 0.
- `ponytail:` the colour limits +0x38..+0x70 are not decoded (the firmware sets 0..0xFF).

Each body's numbers: [Development and statistics (K-1 II)](#development-and-statistics-k-1-ii), [KP with `sensor-raw`](#kp-with-sensor-raw).

### AE metering sensor (K-1 II)

Board, K-1 II (`PentaxBody.ae_afe_spi`). In the viewfinder the K-1 II meters with its own AE sensor, which AeSensorService ("ASS") on image B drives; image A takes no part (its `WaitNormalAdEnd` is a different thing, see [Open problems (K-1 II)](#open-problems-k-1-ii)). What the firmware does (FACT, Ghidra and run-time traces of B: mmio logs, memory-access and register traces; ae notes):
- **AFE registers**: 6-byte frames {register u16 LE, value u32 LE} on the SPI unit 0xD0005000 (writer FUN_4052EA5C -> FUN_4090D9A4; select +0 bit 30, bytes from +4, count +0x18 = 6). Per metering frame the service writes 0x10, 0x11, 0x12, 0x13 and 0x31 (FUN_405850B0): 0x10 [4:0] = readout mode, the index of 7 x flicker + m in the table at 0x40A3CB13 (FUN_4052EE58); 0x11 [31:8] = a start line and 0x13 [9:0] = whole periods, for long integration; 0x12 [21:8] = shutter clocks with bit 0 set, for short integration; 0x31 = gain, [13:12] a CDS step and [10:0] a VGA code. FUN_40584280 picks the step from the exposure p (x 0x2000): 1 for p <= 0x1FFF, 0 below 0x2D34, 2 below 0x3FD9, 3 above (thresholds read at run time, nominally 2^-1/2, 2^1/2, 2), and FUN_4089772C sends code = log10(p' / 0x2000) x 20 / 0.0342 (traced: p' 23199 -> 264, 18499 -> 206, 8192 -> 0), so the VGA code is in 0.0342 dB steps. Readout modes m 0-3 are worth 1, 4, 8 and 40 times (the split in FUN_404BA284); its tables at 0x40A4B2B0 / 0x40A4B370 give each mode's line time (13.37, 21.37, 32.04, 117.37 us), frame period per flicker setting and shutter offset.
- **VSYNC**: EXIU channel 0x18, GIC 0xD4 (dispatch FUN_405834B8, ISR FUN_40583384: frame counter +0x94F4, flag 1). The standby cycle FUN_405872E0 steps on the counter, the metering loop FUN_40586BF0 runs only with it, and FUN_40581CE8 waits up to 1 s for one (`[ASS] AFE VSYNC ERROR`). Without it P showed no Tv/Av and Space did nothing in P from the viewfinder.
- **Frames**: PRO write units PWCH0 and PWCH1 (trim units 0/1: 152 samples per line; PWLSIZE 0x260 = two lines, PWCH1 one line after PWCH0), started once (TRG xx01) and then one frame per VD into four rotating buffers (0xBD527400, 0xBD563000, 0xBD59EC00, 0xBD5DA800 in one run). Per frame the service writes the AFE batch, then the PWCH0/1 addresses and the trim height: 10 lines per unit in readout mode m 3 (dim scenes), 50 / 100 / 402 in m 2 / 1 / 0 (brighter ones), 40 at boot. It waits for both ends (events 0x80000013/14 -> flag 0x10, FUN_405835D4), 1 s at most (`WaitForProcess() NG PATTERN:0x00000010`).
- **Reading them**: the wave-detect type (FUN_406E4A98; geometry table at 0x40A4EBF8: 120 samples x 720 / 180 / 90 / 18 lines for types 0-3, 30 x 45 cells) follows the mode. Every type starts at line y0 = lines / 10 (descriptor +0x10) and takes 2x2 cells (line 0: s0 + s2, s1 + s3; line 1 the same) over 30 cells from column 18, with three more cells (columns 138-151) for the black level, into a 45 x 30 grid, transposed with the rows reversed (the sensor sits rotated). Type 3 (FUN_406E3568, m 3, rows 2-19) stops there. Types 0-2 (FUN_406E3E20) also subtract, per column, the dark rows above y0. Then a per-cell gain (about x2 at the centre, FUN_406E2200), the log grid (FUN_404BAC98) and FUN_404B826C give the measured value (+0x13C, 0x100 per EV of signal), which the loop drives to the target (+0x140 = 0xE00); in range it gets there in one step.
- **The exposure the firmware believes** for each frame (state at +0x18 of FUN_404BB190's request): +0x24 the type, +0x2C the gain (8190 x the 0x31 gain in the model's terms, CDS step included), +0x30 the integration in us (2 us to 80 ms seen), times the type's factor 1 / 4 / 8 / 40 (table at 0x40A4B390). It matched the registers as the model inverts them, for every mode.

Model ([`sensor.c`](https://github.com/hcarvalhoalves/qemu/blob/pentax/hw/arm/pentax/sensor.c), `pentax_aes_*`):
- The AFE frames land in a register file. The VSYNC runs from the AFE's first register on, on the VD's 67 ms grid (`ponytail:` the board's VD period): at the VD, the frame start, 5 ms before the frame end (INF: the readout). The metering loop (FUN_40586BF0) skips (`SKIP ExcuteWaveDetectExposure`) or cancels (`CANCEL`, FUN_40585694) a frame when a VSYNC came since it took the frame end (FACT); with a free-running VSYNC timer that had drifted to 1.2 ms after the frame end, every other frame cancelled and Space took no still (see [Clock](#clock-icount)).
- PWCH0-5 with TRG bit 0 still set end again at every VD frame end after their first (100 ms) end, as PWCH6 does in live view. In stills the firmware stops the unit right after its end, and in live view PWCH0/1 are stopped, so neither changes.
- At each frame end the free-running pair gets the metering image: sample = 64 + light x 4 x exposure x `PENTAX_AES_K`, light = the 12-bit black-free RGGB of the `sensor-raw` picture area (cells of a 69 x image-lines/2 grid), as shot at `sensor-raw-exposure` and times 2^`scene-ev`, laid out rotated as the firmware reads it. The first tenth of the lines (the dark rows) and columns 138 and up are black. Exposure = integration (inverted from the registers with the firmware's tables) x readout-mode factor x CDS step x 10^(code x 0.0342 / 20), from the registers latched when the firmware re-arms PWCH0, right after its batch.
- Readout modes m 0-3 are worth the firmware's 1, 4, 8 and 40 times (FACT: the split FUN_404BA284 enters modes 1-3, the dim scenes, by dividing the gain by 4, 8 and 40; the wave detection FUN_406E3E20 sums 16 / 4 / 2 lines per cell for types 0-2, geometry 0x40A4EBF8, and divides by 16 / 4 / 2, so every type gives 4 x the mean sample), times 2.07, mode 0's calibration from the earlier fit. The factors are a ROM table (0x40A4B390), not factory data: no item of the AE_SENSOR record (`E:\AeSensor.bin`) depends on the readout mode (see [What the adjust data covers](#what-the-adjust-data-covers-and-whether-defaults-are-adequate)). The earlier fitted 2.07 / 5.38 / 8.44 for modes 0-2 made each step from a dim mode into mode 0 meter up to 1 EV too bright (a night DNG, P, `scene-ev` 0 -> +3: ISO 3200 -> 200, 4 EV). `ponytail:` `PENTAX_AES_K` = 0.066 makes P at `scene-ev` 0 meter the as-shot EV.
- Night DNG, viewfinder P, `scene-ev` -2, 0, +3, +5 (`ICOUNT=on` and `off` alike): 1/100 F2.5 ISO 6400, ISO 1600, ISO 200, 1/125 F3.5 ISO 200, steps of +2.0, +3.0 and +1.3 EV (before: 1/80 F2.4 ISO 6400, 1/100 F2.5 ISO 3200, ISO 200, 1/125 F3.5 ISO 200: +1.4, +4.0, +1.3). The last step stays in mode 0 both times (INF: the photometry FUN_404B85E0 weights each cell by its absolute Bv against 0x900, so a scaled night scene with lamps does not meter linearly). Bright scenes stay in mode 0 and are unchanged.
- Frame period: the board's 67 ms VD. INF: the firmware's long integration counts whole periods of 40 ms (50 Hz) or 33.4 ms (60 Hz, menu item 0x1FA) per readout mode (tables 0x40A4B2B0), so the real AE sensor runs at 25 / 30 fps; the model stays on the VD's grid, which keeps the VSYNC clear of the metering computation (see the VSYNC note above).
- INF: the register meanings above (from the firmware's arithmetic, not from a datasheet), CFA R G / G B, 14 bits (the trims clip at 0x3FFF), black 64, the latch point.

Three bugs kept the metering at its clip limits before (fixed): frames taller than 256 lines were skipped, so the bright modes' buffers kept stale data; the dark rows held picture, so types 0-2 zeroed every cell and the firmware crept its exposure down about 2% a cycle instead of metering; and the board's VD could fall inside a register batch, mixing two frames' settings.

What it gives (verified, K-1 II, scene JPEG and `sensor-raw`):
- No `[ASS] AFE VSYNC ERROR` and no `WaitForProcess() NG PATTERN` in viewfinder sessions.
- P, Av, Tv and Sv meter the scene and follow `scene-ev` about 1:1. History (the host scene, before the board went raw-only): P, `scene.jpg` (EV 13 as shot), half-press 4 s at each step: scene-ev -2, -2, 0, 0, 2, 2, 4, 4, 0, 6 read 1/200 F5.0, 1/200 F5.0, 1/320 F7.1, 1/320 F8.0, 1/500 F11, 1/500 F11, 1/1250 F14, 1/1250 F14, 1/320 F8.0, 1/3200 F16, all at ISO 200 AUTO (EV 11.3, 13.2-13.3, 14.9, 16.9, 18.6). At scene-ev 0: USER1 1/250 F6.3 ISO 100, Av F8 1/320 ISO 200, Tv 1/125 F13 ISO 200 (EV 13.3-13.4). With the IMK12675 raw (as shot 1/160 F8 ISO 400, EV 11.3): scene-ev -2, 0, 0, 2, 4 read EV 8.6, 11.0, 11.0, 13.0, 14.6. With other calibrations (`PENTAX_AES_K` 1e-3 to 1e-1) the readings stay monotonic from scene-ev -6 to 8.
- Space takes the still from the viewfinder in P (modes `281 4 1`, `IMGP0001.JPG`).
- The M status screen shows the meter bar near 0 (1/125 F8 ISO 100), so the K-1 II status screenshots differ from the old baselines there (reg.sh: `s1`, `s3_back`, the menu run's `s1`); menus, playback, LV and capture are unchanged. The KP is unchanged (capture runs byte-identical).

The KP's AE sensor: see [AE metering sensor (KP)](#ae-metering-sensor-kp).

### AE metering sensor (KP)

Board (`PentaxBody.ae_afe_spi`, `ae_ppu_wd`, `aewd_k`, the board ID 0x0F). The KP has the K-1 II's AE sensor and AFE, but its AeSensorService (B, same strings, own addresses) takes the metering grid from the PPU instead of computing it from the PWCH0/1 frames. What the firmware does (FACT: Ghidra, MMIO logs and run-time traces of B; kpae notes):
- **Why it never ran**: every AE-sensor service asks the board ID (FUN_408F66DC, GPIO straps 0xD000202C b4/b3 and 0xD0002028 b1/b0), which the board read as 0 before it drove the production ID 0x0F: AeSensorService's start FUN_4066B958 and its VSYNC wait FUN_40663648 (through FUN_4066361C / FUN_40663600), FUN_409CEAF0, AeSensorControl FUN_40936760 (`VALID_AE_SENSEOR_FUNC_CALL`, +0xC cleared, so FUN_409369E4 never starts the state machine FUN_4066C3E8) and AeSensorExposureService (+0x1A0, FUN_409D3E8C). With ID 0 the service never touched its AFE: no VSYNC dispatch (0x40665244), no metering loop. (The loop is FUN_40668A30, called from FUN_4066990C; 0x4066EE54, named before, is another function.)
- **AFE and VSYNC**: once started, the same AFE set-up as the K-1 II's, byte for byte (registers 0x00-0x06, 0x32, 0x40-0x45, 0x50, 0x60, 0x70/0x71 and the 20-byte table frames, `ae/spi.py` on both logs), then per frame 0x10, 0x13, 0x11 (twice), 0x12 (twice), 0x31 (twice). The readout-mode tables are byte-identical to the K-1 II's (0x40A9F884 / 0x40A9F944 / 0x40A9B339 / 0x40A9F964). VSYNC: EXIU ch 0x18, GIC 0xD4 (FUN_40665058). PWCH0/1 are started free-running (trims 152 x 402, pitch 0x260) but never re-armed.
- **Wave detection in the PPU**: per metering frame the loop queues a PPU read (FUN_40668774 -> FUN_409DE9E8: header `01 01 00 00 02 00 00 00`, register 0x20000, 0x2E0C bytes, +0x9BC0 for type 3) with flags 0xB10: it is sent on PPU event class 0x10 and its reply raises an event. The PPU driver (FUN_407061B0) ties class 0x10 to `pcExtIntPortInt0`, EXIU ch 7 = GIC 0xB3 (class 2 CIS VD GIC 0xB1, 4 AFE VD 0xD4, 8 `Hs` 0xDA, 0x40 timer 0x83); AeSensorService also counts GIC 0xB3 (FUN_40664ED8). The reply goes to AeSensorPPUControlService's driver 0x13A (`PPUControlAewdRegDriver`, FUN_409FE148), which forwards event 0x120B001 to the service: flag 0x4000, which FUN_40667334 polls every 1 ms with no timeout. The board never raised INT0, so the loop stopped after its first frame. The service also programs the PPU's AEWD registers 0x2400-0x2418 (0x31, 0x24, 0x100, 0x28, 0x168, 0x1018, 0, 2, ..., 0x130, 0x192 at start).
- **The result** (WaveCorrect FUN_409DBF38, pipe command 0x8000000F): a 12-byte header, then four planes (INF: R, Gr, Gb, B) of rows of 32 u16, 30 cells plus two black cells, into a 45 x 30 grid (index cell + 30 x row). Rows per plane by type: types 0 and 1 45 (type 1 subtracts each row's black cells), type 2 46 (two fields: rows 1-22 -> grid rows 2k - 1, rows 23-45 -> 2(k - 23)), type 3 10 (rows 1-4 -> grid rows 10k - 5 to 10k - 1, rows 5-9 -> 10(k - 5) to 10(k - 5) + 4); row 0 of types 2 and 3 is not read. Then WaveDetect (0x80000002, flag 0x2000) and the exposure step (0x80000003, flag 0x4000), as on the K-1 II.

Model ([`sensor.c`](https://github.com/hcarvalhoalves/qemu/blob/pentax/hw/arm/pentax/sensor.c) `pentax_aewd_frame`, [`kp.c`](https://github.com/hcarvalhoalves/qemu/blob/pentax/hw/arm/pentax/kp.c), [`k1hle.c`](https://github.com/hcarvalhoalves/qemu/blob/pentax/contrib/plugins/k1hle.c)):
- The board ID: the KP's straps read 0x0F ([Board ID (KP)](#board-id-kp)); until then `k1hle` returned 1 at the five AE-sensor call sites (its BID job, now gone). With `board-id=0` the services stay off again.
- The AFE frames and the VSYNC as on the K-1 II (`ae_afe_spi`). With `ae_ppu_wd`, each AE VSYNC after the first batch fills the result of the frame just ended and pulses EXIU ch 7; a PPU read of register 0x20000 returns it. Cell = the K-1 II model's black-free signal (light x exposure, the same register inversion) x `aewd_k`, clipped to 0xFFFF, laid out for the type (taken as the latched readout mode m); the registers are latched at the batch's last write (0x31), since the KP never re-arms PWCH0.
- **AEWD window** (FACT: B's register shadow at service +0xA8, one setter per register FUN_409FE574..FUN_409FE72C, bit-field setters FUN_409F7F74..FUN_409F823C; values from a run-time dump): u16 registers 0x2400-0x241A. 0x2400 = 0x31 (flags: bit 0, bit 1, [3:2], bit 4, bit 5, bit 6; FUN_409DE7B4 also writes 1 << type | 0x100 there), 0x2402 = 36, 0x2404 = 256, 0x2406 = 40, 0x2408 = 360 (9-bit each), 0x240A = 0x1018 (two bytes, 24 and 16), 0x240C = 0 (15-bit), 0x240E = 2 (fields [3:0], 4, [7:5], 8, [10:9]; also written 0x101), 0x2410-0x2414 = 0, 0x2416 = 304, 0x2418 = 402, 0x241A = 0, then 0x241C + 2n per-entry values. INF, from the K-1 II's software wave detection on the same sensor (geometry 0x40A4EBF8: x0 18 of 152 samples, y0 = lines / 10, 30 cells of 4 samples, 45 rows): 0x2416 / 0x2418 = the frame (304 = 2 x 152 per line, 402 lines), 0x2402 / 0x2404 = H start and size (36 + 256 = 32 cells of 8: 30 picture cells and the two black cells), 0x2406 / 0x2408 = V start (the 40 dark rows) and size (45 rows of 8 lines). So the window is the sensor's picture area, which the model's 30 x 45 cells over the whole `sensor-raw` picture already stand for; the model does not read the registers. Black 0, header 0.
- **Against a real KP** (exiftool on KP DNGs, read in place): `AEMeteringSegments` (0x0209) is 4050 bytes, three planes of 30 rows x 45 columns, row-major in the scene's orientation (top left first): over 30 DNGs plane 0 correlates +0.37 with the preview's log brightness on that grid and every other orientation or plane stays below 0.13; planes 1 and 2 follow colour weakly (B/G +0.29, R/G +0.23). A KP still developed in the emulator from the same KP DNG now gives plane 0 correlated with the scene in the camera's orientation (id), rows 2-3 carrying signal: on two KP DNGs plane 0 vs the native raw is +0.95 / +0.70 and vs the DNG's own `AEMeteringSegments` +0.32 / +0.49, the id orientation beating every flip. The model's grid is almost a clean copy of the scene, so it correlates with the raw more tightly than the real AE sensor does (+0.37), which has its own optics (see the shading note below). Before the cell-offset fix ([the write at `(c + 28) mod 32`](https://github.com/hcarvalhoalves/qemu/blob/pentax/hw/arm/pentax/sensor.c)) plane 0 read about +0.05 with rows 2-3 dead.
- `ponytail:` the window registers are not read (30 x 45 `sensor-raw` cells over the whole picture). INF: the plane order, the type = m, the orientation (cell column = scene row, grid row = scene column from the right, as the K-1 II's sensor). The firmware reads the 32 cells so that `AEMeteringSegments` row R is buffer cell (R + 28) mod 32 (equivalently buffer cell C feeds row (C + 4) mod 32): the 30 picture cells start at buffer cell 28 and wrap (28..31, 0..25), the two black cells are 26 and 27 (FACT: a ramp probe), so the model writes each picture cell at (c + 28) mod 32. `aewd_k` = 8.5 is fitted so that P at `scene-ev` 0 meters the as-shot EV 13 of `scene.jpg` (a host scene then); the colour bars now meter the same (see [Raw-only sensor](#raw-only-sensor)).
- **BV shading / AE-sensor vignetting:** the firmware adds a per-segment vignetting correction (`m_ariTotalVignettingCorrectQuaterEv256`, AutoExposureService.cpp, 1024 bytes = quarter-EV in 1/256) calibrated to the AE sensor's own optical falloff. The model feeds a vignetting-free scene (a near-perfect copy of the main-sensor raw), so that correction over-brightens the metering toward the edges by a fraction of an EV at the corners. It is a smooth radial bias, secondary to metering accuracy; it is why the emulated grid tracks the raw (+0.95) far more tightly than the real AE sensor does (+0.37). INF, not modelled. `ponytail:` apply a matching radial falloff on the AE grid only if a patch exercises edge metering.

What it gave (verified, KP, `scene.jpg` as the host scene before the board went raw-only, half-press 4 s per step; EV at ISO 100):
- P, scene-ev 0, 0, -2, -2, 2, 2, 4, 4, -4, -4, 0, 0: 1/320 F7.1 (EV 13.0) twice, 1/200 F5.0 (11.3) twice, 1/500 F10 (14.6) twice, 1/1000 F14 (16.6) twice, 1/125 F3.2 (9.3) twice, 1/320 F7.1 twice, all ISO 200 AUTO: -1.7 / +1.6 EV at -2 / +2 and -3.7 / +3.6 at -4 / +4, as the K-1 II (+1.65 at +2, +3.65 at +4), stable at each step and the same on return. Before the fit (`aewd_k` 1) P read 1/160 F4.0 (EV 10.3).
- Tv 1/125: F11 (12.9), F20 at +2 (14.6); Av F8: 1/250 (13.0), 1/800 at +2 (14.6), 1/80 at -2 (11.3).
- The P still from the viewfinder takes the metered exposure (`k1hle: still exposure 3012 us F7.0 ISO 200` for 1/320 F7.1), `IMGP0001.JPG` written.
- With the KP raw (`sensor-raw` IKP13537, `sensor-raw-exposure=1/2000:200:6.3`, as shot EV 15.3): P reads 1/500 F10 ISO 200 (14.6), -1.6 / +2.0 EV at -2 / +2.
- No `[ASS]` error lines. The service now runs in every KP session with the new plugin: the M status screen shows the meter bar at 0 (1/125 F8 ISO 100 = the scene's EV), and a still's MakerNote carries `AEMeteringSegments` and `FaceDetect On`; the KP capture runs' screens are otherwise byte-identical (status capture: the post-shot status and INFO screens differ by the meter bar; LV capture: every screen identical) and the card JPEGs' pixels identical. Without the plugin's BID hook nothing changes. The K-1 II is unchanged (`reg.sh`, two runs each: status, playback, menu and LV screens byte-identical to the previous build's; the capture frames are the same images, the review starting a screendump earlier or later, as between two runs of the previous build).

### Exposure

Board, both bodies. The firmware writes the exposure into the image sensor (CIS) over a serial link, and nowhere else in LV (FACT, expo/exp traces: the PPU link carries no exposure). The board models that link and the sensor's register file and scales the `sensor-raw` frame by the programmed exposure over the raw's own (`sensor-raw-exposure`), so the light on the scene is the raw's times 2^`scene-ev` (`pentax_cis_*` / `pentax_lv_k`, [`sensor.c`](https://github.com/hcarvalhoalves/qemu/blob/pentax/hw/arm/pentax/sensor.c)). The link and registers are body data (`PentaxCis`), and `k1hle`'s hooks are per firmware:

| | K-1 Mark II 2.51 | KP 1.31 |
|---|---|---|
| Link | GPIO bit-bang (FUN_4046a030): CE 0xD000203C bit 7 active low, CLK 0xD0002028 bit 2 (data taken on the rising edge), DATA bit 3, LSB first | SPI unit 0xD0005000: select +0 bit 30, bytes MSB first from +4, the count written to +0x18 starts it |
| Frame | `02 reg val`, sent only when a value changed (FUN_405024f0) | `81 regHi regLo val` (FUN_40606bac -> FUN_409fa850) |
| SHR (shutter) | regs 6/7 = AE lines + 1 | regs 7/8 = AE lines / 2 |
| SVR (frames) | regs 2/3 | reg 3 |
| Analog gain | regs 0x22/0x23 | regs 0x1D/0x1E |
| Default LV mode VMAX / LT | 1404 lines / 11881 ns | 1586 lines / 10511 ns |
| Readout gain per ISO (FACT, traced) | ISO 100 = code 0 (1x), 400 = 0xBFF (4x), 6400 = 0xEFF | ISO 100 and 200 both gain 1 |
| Still recipe (CaptureBayer r1) | FUN_40389180: Tv +0x0C, Sv +0x0E, Av +0x10 | FUN_40932CA8: Tv +0x44, Sv +0x46, Av +0x48 |
| LV AE lens Av (cfg = [r0 + 8] / [r0 + 0xC]) | FUN_40235DFC, cfg +0x88, `strh r8` at 0x402369F8 / 0x40236B44 | FUN_408EC7F4, cfg +0x84, at 0x408ED488 / 0x408ED5D4 |

- **Link.** Frames of another length or opcode, and registers past 0xFFF, are ignored. The register file is 4 KB.
- **LV:** t = (SVR x VMAX + VMAX - SHR_AE) x LT, the inverse of the firmware's own debug conversion (FUN_4062d798), with VMAX / LT of the readout mode in CIS register 0 (`PentaxCis.modes`; the default LV mode from the firmware's getters). Times the analog gain 4095 / (4095 - code) (the other channels are written equal) and the PRO digital gains 0x20041308 x 0x20040F08 / 0x100 each (written every LV frame, 1x in every run seen).
- **Latch delay.** The sensor's registers (SHR, SVR, analog gain, mode) count for the LV picture and statistics as latched at the VD before the last one: a value the firmware writes after a frame end shows one picture later than before (INF: the real sensor latches 1-2 frames late). The PRO gains and stills use the registers as written. Checked (colour bars, one run per body): the AE settles in as many steps as before (K-1 II LV 1405 -> 842 -> 841 lines, KP 1586 -> 950 -> 948), then steps SHR by 1 (K-1 II) or 2 (KP) lines, 0.1-0.3%, every few frames, where it used to stay put; LV and movie LV centre luma 125-126 on both.
- **Movie LV timing.** 1080 30p movie live view runs the zoom modes' timing (FACT, the readout-mode table's current entry in RAM, and the board's `pentax: cis mode` log line): K-1 II mode 5, CIS register 0 = 0x64 (records {HMAX 640, 100, VMAX 2808, ...}), KP mode 6, 0x1C ({758, 100, 1, VMAX 3174, ...}): 33.4 ms frames, against LV's 16.7 ms (K-1 II mode 11, 0x84; KP mode 10, 0x24). The tables also hold 25p / 24p-like modes (K-1 II VMAX 3366 / 3510), not mapped to their register values (60i, 50i, 720p not tried). The board's VD stays on its 67 ms grid in every mode.
- **LV aperture:** times (F_raw / F)^2, F the aperture the LV AE believes the lens is at (below; none reported yet = F_raw). The firmware simulates the rest of a set Av on the sensor (FUN_40235dfc adds the difference to the exposure when its lens Av changes, FACT), so M-mode Av steps change the picture through SHR and gain.
- **Stills:** `(v - 64) x k + 64`, clipped to 0..16318, k = 2^`scene-ev` x gain / (ISO_raw / 100) x t / T_raw x (F_raw / F)^2. The gain is the CIS's at the readout (table above). ISO 200 reads at gain 1 on both bodies, with the x2 applied in development (FACT for the KP, expo/fix; INF for the K-1 II, from the P-still factors and JPEG levels: the K-1 II's P stills at ISO 200 back out to a readout gain of 1.000, x 0.916 = 0.25 x 1.00 x (8 / 4.18)^2). t and F come from the mechanism mock: the still's Tv and Av reach no modelled bus (SHR at its minimum, the mechanical shutter is `k1hle`'s on the K-1 II and skipped with board ID 0 on the KP, no lens). T_raw and F_raw are snapped to the firmware's grid (the nominal 1/3-EV value, then 1/8 EV: 1/125 s = 2^-7 s = 7812 us, F6.3 = 6.44) so an equal setting gives k = 1 exactly.
- **Mechanism mock** 0x1F000000 ([`sensor.c`](https://github.com/hcarvalhoalves/qemu/blob/pentax/hw/arm/pentax/sensor.c)), written by `k1hle` (job 7) with `qemu_plugin_write_memory_hwaddr`, u32 words, 0 = not reported (then the raw's own value, k unchanged): +0 the still's shutter time in us and +4 its f-number x 100, at each CaptureBayer entry from the shot's recipe (r1): APEX codes, code = 8 x APEX + 68 (FACT, recipe dumps: Tv 0x7C 1/125, 0x81 1/200, 0x77 1/80; Av 0x74 F8, 0x79 F10, 0x6F F6.3); +8 the f-number x 100 the LV AE believes the lens is at: its cfg offset, u16 = 8 x Av (0x30 in M at F8, 0x34 = F9.5 a moment after, 0x14 = F2.4 wide open in P on the K-1 II, FACT), read at each LV AE entry and taken from r8 at its two `strh r8` stores (table above), where the AE adds the change to the exposure. Read only at the next AE entry (about 5 frames later), the lens change lagged that compensation and threw the P-mode AE off (one EV +1.3 still came out 4.5 EV over the EV 0 one). The still's ISO is in the recipe's u16 Sv code right after Tv (K-1 II +0x0E, KP +0x46), ISO = 100 x 2^((code - 32) / 8) (FACT, recipe dumps: 0x20 ISO 100, 0x28 200, 0x30 400, 0x38 800 on the K-1 II; 0x20 at ISO 100 and 0x28 in an ISO 200 P still on the KP); `k1hle` only logs it (word +0xC fed the removed host scene). Without the plugin (or an older one) nothing is reported and stills scale by the gain only, as before.
- `ponytail:` the mock is a mailbox for the HLE, not a device (upgrade: the shutter's timer and magnet outputs and a lens model); the lens is where the firmware believes, at once; one gain for all four CFA sites; the PPU's below-1x gain (register 0x9A) is not modelled; the sub-MCU aperture command 7 is B's SendApertureControlInfo(value, mode) (FUN_405fe714, F): byte 2 the value (0x20 at F8, 0x24 at F9.51 on both bodies), byte 3 the mode; 0xFF with mode 2 opens the aperture (the K-1 II's LV start, after a still: so M-mode LV at F8 runs open, while its AE assumes F8), and a lens with LensInfo item 0x13 set (FUN_402768f0) gets the aperture over the lens link (FUN_4027693c) instead. The board logs each new value and mode (`pentax-lens:` line) but does not use it: `k1hle` skips the release drive task, so a viewfinder still sends no command 7.
- **Where the real still Tv and Av go (K-1 II, static, Ghidra; the upgrade path for the mock).** Both pass through B's mirror/shutter drive task, which `k1hle` job 5 skips, so today no modelled device sees them. PermitMirrorUp's request FUN_4057B5DC(drive, av, ..., tv = 7th argument, ...) stores the release stop-down value at +0x138 (0xFF becomes 0x40) and the Tv code (8 x APEX + 68) at +0x4C; the drive task later sends +0x138 to the lens as sub-MCU command 7 (SendApertureControlInfo FUN_405FE714, the `pentax-lens:` line; FUN_4057ADAC sends +0x139 = exposure-store byte 3 - 0x4C on its path). FUN_4057DA34 turns the Tv code into the shutter count: +0x128 = T[(code + 3) & 7] << S[(code + 3) >> 3] with T at 0x40A5287C (0x5E8, 0x567, 0x4F5, 0x48F, 0x42A, 0x3D2, 0x382, 0x337) and S at 0x4057DDC0 (6, 7, 6, 7, ...; +0x126 from 0x40A5289C is a count of extra full periods for slow speeds), 0x20F58 when +0x4FE is set. The counts are microseconds x 0.8428 (1/125 6584, 1/60 13168 for 7812.5 / 15625 us): 27 MHz / 32, the reload timer's prescaled clock. FUN_4035DBB0(timer, count, 0x400, 0, 1) loads it (ctrl 0x1402, reload = count, then INTE) into the drive's timer +0x40, device 0xB0 of FUN_40677C28 with interrupt 0x84, so reload-timer channel 4. A shutter model is therefore: let the drive task run (drop job 5's mirror-up and exposure posts), list ch4 in the K-1 II's timer IRQs with the /32 prescaler, model the magnet / encoder GPIOs it waits on (+0x460..+0x46C, +0x490..+0x498), and take the exposure time as the ch4 period between the curtain events; the aperture from the command 7 value seen by the lens (F8 0x20, F9.51 0x24 in LV: 8 x (Av - 2), one lens only).
- **No host scene.** Earlier builds also took a host JPEG (`sensor-image`, or the colour bars as YCbCr) scaled by the same k in linear light, with stills encoded from it by the board; `sensor-raw` is now the only input and the colour bars are a raw frame the board makes, so every path above is the raw one.

How it was verified (`expo/fix`, `sensor-raw` = the raws of IMK12675 / IKP13537 with `sensor-raw-exposure=1/160:400` / `1/2000:200`; Y = mean luma of the LV picture's centre in the screendump; `pentax: cis lines N gain G F F: k of the raw` in `log.txt`; JPEG = the card file's mean luma; per-run lines in `expo/fix/<run>/y.txt` and `jpg.txt`). The `pentax: cis lines ... k` line is printed only when the lines, the gain or the lens change, so after a `scene-ev` change it shows a stale k until the AE next writes. Each body's numbers: [Exposure (K-1 II)](#exposure-k-1-ii), [Exposure (KP)](#exposure-kp). Both bodies' P stills match their LV.

Checks on both bodies:
- With `sensor-raw` and the default `sensor-raw-exposure`, new plugin (split/matrix rows g4-g6, `res/expofix` vs `res/expo`): `m2raw` (PEF and DNG, strip identical to the camera's), `kpraw`, `dngstat` (exact) and the `jcap` still unchanged (readouts x 1.000; the K-1 II's report t 7812 us F 8.00, the KP harness in kpraw/impl loads its own older plugin, t 0); the LV numbers move by the lens term, verdicts OK: `kplv.sh` lv1 median [25, 17, 5], B/R AWB 0.70 / Tungsten 2.23, chroma Bright 12.13 / Mono 1.64; `lvm.sh` K-1 II chroma Bright 17.8-18.1 / Mono 1.64, KP B/R AWB 0.89 / Tungsten 2.07 in 3 of 5 runs; the other 2 FAILed with the known K-1 II LV freeze (Mono 17.56, no `drive event 400008` at L; see [Open problems (K-1 II)](#open-problems-k-1-ii)); the same K-1 II session alone (`expo/fix/lvd.sh`) passed 9 of 9 with the new plugin and 4 of 4 with the old one, and `lvm.sh` with the old plugin 2 of 2, so a plugin effect is not ruled out (INF: the known flake).
- Before the board went raw-only, without `sensor-raw` (the host scene): `reg.sh` 7 IDENT, same verdicts (the review frames one screendump index apart); `kreg` new vs the HEAD binary and plugin: same report, PNGs identical except KP lv1's `OK LV` guide hint (timing), card JPEG pixel-identical (2 bytes differ).
- History, the host scene before the board went raw-only (`scene-exposure=1`, `scene.jpg`): `reg.sh` and `kreg` reports identical to the build before it, LV `pbcheck` OK.
- Not checked: the frames field (SVR) in a long LV exposure.

### Histograms

Board, both bodies. Neither needs `sensor-raw`; both run only while a histogram view is on (FACT, expo/hist):
- **LV** (Rec menu 5 > Live View > Histogram Display): the LV IZA job then also loads the **IZA Monitor** (slot 9, list at 0x2008092C), and the CPU copies 256 u32 bins from the MPI histogram RAM A 0x24110000 after the job (FUN_402e17a8 at 0x402E1F18). The board counts every Y byte of the LV picture it wrote to port 1 into each enabled histogram (list word 1 bits 0/4/8 = A/B/C at 0x24110000 + 0x400 k). `ponytail:` the select / tap / shift fields are ignored (only LV's was seen). The B2Y YW histogram (YWHSTMD 0x200613A8, 128 u16 at 0x24128000) is a dead path: its enable FUN_405aa5cc(svc, 0) always returns 0.
- **Playback** (INFO palette: histogram, RGB histogram) and GetRgbHistogramLastImage: **XCH ch0 mode 3** over an 8-bit plane: lines with their XVEN bit, bytes with their XHEN bit (cycles XCYC [4:0] / [12:8], 0 = 32), at most XDHW per line; 256 u32 at 0x200D0400 and the peak bin in 0x200D0044 [7:0] (the firmware's normaliser).
- **RGB view** (INFO, Right x3, OK in playback): the firmware first converts the 640x428 YCbCr preview to RGB, 3 bytes a pixel (FUN_402af6b0, message 0x708001): an IZA job of 1DLoader0, Store2 and Csc0 (list at 0x20080A0C), read port 0 format 0 (4:2:2), write port 1 format 1 (pitch 1920). Mode 3 then bins bytes 0, 1 and 2 (XHEN 0x90 / 0x48 / 0x24000000, cycle 6), which the GUI draws as R, G and B (FUN_40952994; FACT). The board performs that job with the firmware's matrix (0x40AE84A4, 4.12 fixed point, rows G, B, R: JFIF full range) and writes R, G, B. Checked on both bodies on the colour-bars capture: R, G and B each peak near 0 and at the bars' 220-250 levels, with 4, 4 and 2 spikes, as the bars' own colours give.

Each body's results: [Exposure (K-1 II)](#exposure-k-1-ii), [Exposure (KP)](#exposure-kp).

### Live-view zoom

Board, both bodies. In live view **Return (OK)** magnifies and Return again goes back (the KP's LV screen shows `OK LV🔍`); the arrows pan. The rear e-dial steps the magnification: on the KP `,` gives x2, x4, x8, x16; on the K-1 II `.` gives x2, x4, x8, x10, x16 (seen in P; an earlier note that neither e-dial changed it on the K-1 II did not hold in that run).

What the firmware does (FACT, MMIO logs and QMP dumps of the IZA unit lists, both bodies):
- The IZA LV job is an **AFFINE** pass (unit slot 5, its command list word 20 points to a 16.16 matrix, the same as playback's rotate) from the B2Y frame in port 0 to the 720x480 Vram in port 1: source x = m0 + m2·x, source y = m1 + m5·y.
- Plain LV: m0 = m1 = 0, m2 = 3.3931 and m5 = 2.0354 on the K-1 II (720 and 480 pixels = the B2Y window PDIHSIZ x PDIVSIZ 0x20061140/44 = 2444 x 978, a 1/3 H x 1/5 V readout); KP 2.7764 / 1.6646 (2000 x 800).
- OK switches the sensor to another readout mode and sets a crop: K-1 II x2 = a 2444 x 1630 frame (1/3 x 1/3, the whole picture), matrix origin 611, 408 and m2 = m5 = 1.6958 (the centre half). K-1 II x4: the same frame, m2 = 0.8472; x8, x10, x16: CIS register 0 = 0x44 (register 1 = 1), a 1:1 band of 7332 x 950 lines (900 at x16), m2 = 1.2708 / 1.0167 / 0.6347. KP x2 and x4: 2000 x 1334, m2 = m5 = 1.3875 / 0.6931; x8 and x16: a 1:1 band of 6000 x 1200 lines, 1.0403 / 0.5194. Each arrow press moves the origin (K-1 II 54 px at x2, 20 px at x16; KP 44 px at x2, 33 px at x8, 17 px at x16). In the full-picture modes no register except the matrix changes on a pan.
- The 1:1 band's first sensor line is in CIS registers 8/9 on the K-1 II (2014 at x8, then the line count 950 / 900 in 0x0A/0x0B) and 0x0A/0x0B on the KP (1442, the count 1200 in 0x0C/0x0D). The first band is centred on the picture (the crop's centre is the band's: K-1 II m1 171 + 305 = 475, KP 350 + 250 = 600). A vertical pan moves m1 within the band; past its edge the K-1 II moves the band and m1 back by the same lines (start 1718 / m1 580 to 2000 / 298, then 2280 / 298 to 578: start + m1 stays the same line). The KP's band did not move over 20 presses at x16 (m1 475 to 135 and back), so its edge was not reached.
- The zoom modes have their own frame length, from the firmware's readout-mode tables in RAM (records {HMAX, ..., VMAX}): K-1 II LV mode 11 = 640 / 1404, zoom mode 5 = 640 / 2808. KP LV mode 10 = 758 / 1586, x2/x4 mode 12 = 758 / 3174, x8/x16 mode 13 = 1620 / 1482. The CIS mode register 0 reads 0x84 / 0x64 (K-1 II LV / zoom) and 0x24 / 0x1C / 0x0C (KP).

What the board does (`pentax_lv_window`, [`sensor.c`](https://github.com/hcarvalhoalves/qemu/blob/pentax/hw/arm/pentax/sensor.c)): at the IZA LV job start it reads the matrix and the B2Y window and shows that part of the `sensor-raw` frame (box-averaged quads over the window, one quad per pixel past 1:1). The window's lines cover band = PDIVSIZ / PDIHSIZ x m2 / m5 x 3/2 of the picture height (INF: the matrix keeps the picture's aspect, so the vertical subsampling is m2 / m5 times the horizontal; this gives 1.0 for every full-picture mode and 0.30 for the KP's 1200-line band). A 1:1 band's lines start at the sensor line in the band registers minus the picture's top line (`PentaxCis.band_reg`, `band_top`: K-1 II 8 and 45, KP 0x0A and 42; INF, from the centred first band: 2014 - (4888 - 950) / 2 and 1442 - (4000 - 1200) / 2), plus m1, of a picture of PDIHSIZ / 1.5 lines, so a vertical pan past the band's edge shows the band the firmware asked for. The exposure uses the mode's VMAX and line time (`PentaxCis.modes`, chosen by CIS register 0), so zoom is as bright as LV. Before, the zoom picture was the whole scene and nearly black (the exposure clamped to one line). `ponytail:` the K-1 II's 1:1 mode (0x44) has no timing in `PentaxCis.modes` (not measured), so its exposure takes LV's (AE closes on it: the bars at x16 settle at 1.39 of the raw); the picture is 3:2, and a window within 1% of the whole picture is the whole picture (LV's matrix maps to 2443 of 2444 columns), so plain LV is unchanged.

Verified (both bodies; first with `sensor-image` and `sensor-raw`, again raw-only with the bars and each body's DNG, see [Raw-only sensor](#raw-only-sensor)): x2 shows the centre half and the guide box; two Right presses move the view right; KP x4, x8, x16 show the expected crops (with the KP raw, x8 is 1:1 sharp); OK again gives back the full picture. K-1 II x8-x16 (one run with the bars, P): each step draws its readout (`x8`, `x10`, `x16`) and the guide box shrinks; each band change logs `Assertion failed : ' 0 '` at `DefectPixelCorrectHardware.cpp:2415:MakeWindowDefectDataSingleLaneToDualLane()` (FUN_4037ea40: the defect-correction data is not valid, FUN_4037b630 / flags +0x14 / +0x15; INF, the board has no factory defect map) and LV goes on. The K-1 II regression (no `sensor-raw`) is byte-identical to the previous milestone and the KP capture is unchanged.

### Face detection (AHIP)

FACT (static and traced, K-1 II; the KP runs the same driver): live-view face detection (FaceDetectionService, contrast AF mode Face Detection, the default) waits for each frame from the **AHIP** unit 0x24140000. Its interrupt is GIC **0x50**: ImageInterruptService posts it as event 0x80000049 without reading a register, and the AHIP listener (FUN_404495ec) runs the ISR FUN_402ef920, which reads status +0x418 & enable +0x410 and clears it at +0x414. Three engines, each started by bit 0 of its control register:
- **capture** +0x200 (FUN_402f1204): the LV frame reduced to +0x210 = 320 x 208, Y at [+0x458] (ring of 3, with 160 x 104 planes after it) -> status 0x100000;
- **search** +0x010, started by the ISR's tail on a captured frame -> 0x20000: the frame goes to the waiting FD task (flag 8, FUN_4028d544) with a count [+0x58] + [+0x5C] and a 0x2000-byte list at [+0x470], and on to the AHFD library (FUN_405a11fc). Its window registers +0x1C-0x30 and the cascade-like table RAM +0x1000-0x8FFF the driver loads make it the face-candidate detector (INF);
- **block search** +0x100 (FUN_402f002c), used by MovieShakeReductionService (FUN_404188f8), not by FD: up to 5 windows with a search range -> 0x80000 (results +0x11C + 0x28 n) and 0x40000.

Before, nothing ended a capture: the FD task slept until LV stopped and then printed `[FDS] FD ERROR! (-6)` / `FAIL STOP`. The board models the status register and IRQ; a capture ends at the next LV frame end or 33 ms after its start, whichever comes first, the search and block search 2 ms after their start. The FD loop runs once per LV frame (292 library calls in about 15 s of K-1 II LV).

**Faces** (both bodies). FACT (static and traced, details in [ARCHITECTURE.md](../firmware/ARCHITECTURE.md), AHFD candidate list): the search engine reports face candidates in a list the AHFD library reads, 8 bytes each (a score, a pose, a scale index into the scale steps the driver programs, the centre x and y). The library clusters them into tracks and verifies every track on the captured Y with its own cascade classifier; only a track that passes is a face. It also needs three histograms the capture writes, else it takes its backlit classifier and rejects everything. The board:
- capture: the Y of the LV picture box-filtered to the capture size (320 x 208), and the three 256-bin histograms (INF: Y, Cb, Cr of the half-size frame; the CbCr rows are read as NV12, one per two Y rows: before, the lower half came from past the end of the chroma plane);
- search, the detector: the AHFD library's own frontal classifier, stage 0, slid over the captured Y. FACT for the classifier (ARCHITECTURE.md, AHFD candidate list): 100 Haar-like weak learners in a 22 x 22 window, each a feature value from integral-image corners binned into 64 votes, with a running-sum rejection threshold after each one; it lives in the firmware image, and the board reads it there (`PentaxBody.fd_stages`, the stage list: K-1 II 0x40D56740, KP 0x40DD6C44; no table is copied into QEMU). The board runs it at every scale step the driver programs (at most 32; the firmware programs 23; side 1 + step x 21 / 1024 pixels, 12-140 at 320 x 208), with a stride of 1/16 of the side (at least 2 pixels, the grid's phase alternating per search). Each search also runs one more pose in turn (FACT for the library's side: the pose table 0x40D21A8C, FUN_4059840C turns a track's square by its roll, source = centre + R(roll) (u, v) with y down, and FUN_40598288 picks the classifier by yaw, mirroring the weaks for -45): the frontal stage 0 on the Y turned by +30 or -30 degrees (poses 9 and 8), or the yaw 45 classifier's stage 0 (stage list K-1 II 0x40D62390, KP 0x40DE2894) on the Y and on its mirror (poses 16 and 17); the centres are turned back into the frame. The windows that pass all 100 weaks, best sum first and one per overlapping group (overlap below 30% of the smaller square, the library's own clustering rule), become the candidates: score = the sum, the pose, the step, the centre; at most 32. The library then clusters them, verifies each track with both stages (the 60 MCT weaks too) and its brightness LUT, and tracks the faces it accepts, so a false candidate only costs time;
- search with `scene-faces` set: one candidate per rectangle instead (score 0x80000, upright and frontal, centre = the rectangle's centre, scale = the programmed step whose side is closest to the rectangle's mean side).

`ponytail:` the search is not the engine's: the engine has its own smaller, binarised cascade (4 detectors, ARCHITECTURE.md, AHIP) that is not modelled, so the candidates are the library's stage 0 verdicts in five poses (upright frontal, roll +-30, yaw +-45; not roll 60-180 nor yaw 90; one extra pose per search, so a tilted or turned face gets a candidate every fourth search, about 20 ms of host time per search), over the whole frame (the +0x1C-0x30 search windows are ignored). The frontal pass alone took about 10 ms of host time per search at 320 x 208 (stride 1 took twice that). The capture takes the Vram (zoomed when LV is; the camera takes the B2Y frame) and the `scene-faces` rectangles are scene coordinates, so a zoomed view does not match them. The capture's other planes (the 160 x 104 quarter planes, the full-size and 2x ones; layout in ARCHITECTURE.md, AHFD candidate list) are not written: the library copies their pointers but never read them in our traces. The 160 x 240 capture of the first LV seconds is the firmware's placeholder set-up before the LV size is known, not a portrait search.

**Testing the detector**: any K-1 II or KP DNG with an upright face, P mode (in M the LV follows the body's own Tv / Av / ISO and a night raw is black), `af=1`, live view (L): `MACHINE_OPTS=af=1 ./launch.sh k1II_v251.zip FACE.DNG`. The yellow face frame is drawn on the face the library picked; `scene-faces` is no longer needed.

Results (2026-11, the owner's own DNGs, 6 K-1 II and 5 KP; counts only): with `af=1`, P mode and LV on, the face frame was drawn on a face in 7 of the 8 raws with faces: K-1 II 4 of 5 (faces about 15-45 pixels at 320 x 208, after at most 12 LV searches, one with a face of about 16 pixels within 66), KP 3 of 3 (faces of 40-60 pixels, after 35-39 searches, the same delay as with a `scene-faces` rectangle on the face: LV AE settling, INF). The eighth is a face larger than the picture and not upright (no candidate, nothing drawn). No frame on 3 raws without faces (0-3.5 candidates per search, all rejected by the library) nor on the colour bars of either body (no candidate). The LV search rate is unchanged (11-14 searches per second of host time with or without the detector). `scene-faces` still overrides: on a face raw, a rectangle on the face draws the frame and one on the background draws none (the detector's candidates are not sent). `[FDS] FD ERROR! (-6)` / `FAIL STOP` 0.1-0.2 s after entering LV came in 6 of the 13 runs with the detector and 5 of 13 with it disabled: the stop's timeout below (since fixed), not the detector.

A second, independent set (other raws of the same owner, picked by a separate tester; counts only): the frame was drawn on 4 of 7 upright, roughly frontal faces (K-1 II 3 of 5, KP 1 of 2), so the 7 of 8 above does not carry over. The misses: two faces of about 30 pixels with the head slightly tilted (2 runs), one face of about 27 pixels (6 runs), the larger (about 40 pixels) of two faces in one raw while the smaller got the frame, and a 3/4-turned KP face. The 27-pixel face is not the detector's miss: 8 `scene-faces` rectangles on and around it drew nothing either, so the library rejects it (cause not traced). INF: the other misses are stage 0's limits (upright and frontal only, the stride) or the library's later stages; not separated. `[FDS] FD ERROR! (-6)` came in about 8 of 28 runs with the detector and about 15 of 22 with `scene-faces` (detector bypassed), on the KP colour bars once in 3 runs and on a KP raw without faces once in 2.

Tilted faces (since the roll and yaw candidates): a synthetic K-1 II raw (the raw layout of a K-1 II DNG, its picture replaced by the public-domain Armstrong portrait turned 30 degrees clockwise, about 25 degrees of head tilt), `af=1`, P, LV: the face frame from about 4 s of LV on; with the frontal-only search, none in 15 s. The yaw 45 candidates were not tested on a turned face; the 40-pixel and 27-pixel misses above are open.

Verified before the board went raw-only (K-1 II and KP, `af=1`, `sensor-image` = a 720 x 480 crop of NASA's public-domain [portrait of Neil Armstrong](https://commons.wikimedia.org/wiki/File:Neil_Armstrong_pose.jpg), `arm720.jpg`: the top 3300 x 2200 below the first 200 rows, resized with Lanczos; `scene-faces=0.54:0.348:0.12:0.185`): the library reports one face from the first seconds of LV and the yellow face frame draws on the face. It stays while the face is in the picture, also after `scene-faces` is cleared (the library tracks it on the picture). With `af=0` (MF, an A lens) the library still finds it but no frame is drawn. A sweep of 24 rectangles near the face found which ones verify: the inner face centred between the eyes and the mouth, side 0.12 of the width. The earlier test portrait (`astro.jpg`, a soft 720 x 480 JPEG whose face is about 50 pixels at 320 x 208) never passes: its best rectangle scores 223 against a threshold of 348. Without `scene-faces` nothing changed then (no detector yet): K-1 II regression screens byte-identical to the previous build (capture review frames a screendump earlier or later, as between two runs), KP LV capture identical but one review frame (c4), card JPEG the same.

`[FDS] FD ERROR! (-6)` / `FAIL STOP` on a KP zoom and now and then on entering LV (fixed): stopping FD (FUN_40449c60) sets its stop flag and waits 40 ms for an AHIP interrupt that finds the capture and search idle. The capture always runs (the ISR restarts it on each end) and ended only at the board's next frame end, every 67 ms (the board's fixed LV frame, longer than a camera's 33 ms or less, INF), so the wait timed out whenever the stop came more than 40 ms before it; the zoom's longer readout was not the cause. `ponytail:` a capture now also ends 33 ms after its start (the same picture again: one more search per board frame, about 10 ms of host time); upgrade: frames at the readout mode's own rate. Checked (KP, `af=1`, colour bars): LV entered 8 times and zoomed x2, x4, x8, x16 and back in one run, no `FD ERROR` or `FAIL STOP` (before: up to 15 of 22 runs on entry); the K-1 II entered LV 5 times without it.

Other live-view features (Rec menu 5 > Live View on the K-1 II: Grid Display, Electronic Level, Histogram Display, Highlight Alert, Flicker Reduction): the histogram works (see [Histograms](#histograms)); the electronic level is on by default and draws its gauges at level (the shake-reduction IC that measures the tilt is not modelled).

Grid display and highlight alert (K-1 II, colour bars, one run, QMP keys, screendumps and register reads with HMP `xp`):

- **Grid display works.** MENU, rear e-dial (`.`) to Rec page 5, Live View > Grid Display > Grid Style, the 4 x 4 grid: live view shows the three horizontal and three vertical lines over the picture, drawn by the firmware's OSD (the vertical ones fall on the bars' edges at 180 / 360 / 540, so they are easiest to see on a DNG).
- **Highlight alert does not show.** With it on, in M at 1/40 F8 ISO 100 (the white, yellow and cyan bars clipped at 254 on screen), six screendumps 0.25 s apart are identical and nothing marks the clipped bars. FACT (register reads): in live view the only display register the setting changes is bit 8 of the main (Vram) layer's +0x310 on both channels (0x200C4310 LCD, 0x200C0310 HDMI): 0xFFFF off, 0xFEFF on, steady over 20 reads in 3 s, so the firmware does not blink it; out of live view it reads 0xFFFF. INF: the alert is a display-unit function (an inverted enable bit, as the firmware's other bit-per-function registers) that marks and blinks the bright pixels itself; the board's scan-out ignores the bit. Its threshold, colour and blink rate are not known (the +0x318-0x328 words change with live view, not with the alert), and the writer was not traced (a gdbstub watchpoint on the register slowed the guest about 5x and caught nothing). Open in [TODO](../../TODO.md).

### Movie

Board, both bodies. **V** is the movie switch: the K-1 II's still/movie lever (DPU row 1 bit 1) or the KP's `sw_movie` (row 2 bit 6), a toggle like L. Set, the GUI enters movie live view (modes 2, 3); V again goes back to stills.

```sh
QMP=qmp.sock NAND=nand.img QEMU=... prime-iv/emulator/run.sh 60 -plugin libk1hle.dylib   # MODEL=kp for the KP
python3 prime-iv/emulator/qmp.py qmp.sock human-monitor-command '{"command-line": "sendkey v 300"}'   # movie LV; V again: stills
```

What works (verified on both bodies, first with `sensor-image` and `sensor-raw`, again raw-only with the bars and each body's DNG): movie live view shows the scene in the 16:9 band with black bars and the movie OSD (camera icon, microphone `AUTO`, the remaining time, `1'03"` on the launcher's empty 256 MB card); V, V, L, L goes movie, stills, still LV, stills. The K-1 II regression and the KP capture are unchanged (byte-identical screens; one KP capture frame sampled during the instant review differed, run-to-run timing).

What the firmware does (FACT, MMIO logs, IZA list dumps, Ghidra, execution traces; details in [ARCHITECTURE.md](../firmware/ARCHITECTURE.md#5a-movie)):
- **Movie LV picture.** The B2Y window becomes the 16:9 band (K-1 II 2444 x 1374, KP 2000 x 1126; LV 2444 x 978 / 2000 x 800) and the IZA job is the same AFFINE pass as LV's, but started without IZACTL1 bit 15 (0x40005) and reading a YW0 ring bank other than bank 0. Its output is 684 x 384, placed by slot 12's list words 7/8 at 18, 48 in the 720 x 480 Vram. The board treats any AFFINE job from a YW0 bank as the sensor's frame and honours the output window (`pentax_iza_from_yw0` in [`display.c`](https://github.com/hcarvalhoalves/qemu/blob/pentax/hw/arm/pentax/display.c), `pentax_lv_picture` in [`sensor.c`](https://github.com/hcarvalhoalves/qemu/blob/pentax/hw/arm/pentax/sensor.c)). Before, the job ran as playback's rotate and the screen was green (zeros) under the OSD.
- **Audio.** Movie LV starts the AudioService monitor (state 0xB, then 0xC): one 0x1680-byte record buffer from the AudioMacro (0x2C080000, FIFO 0x2C080100) on an HDMAC0 channel (K-1 II register dump: ch 4, IS 0x10, GIC 0x93), re-armed at each completion. The shutter (Space) asks LiveViewUiState for action 7 (0x1110013, MOVIE START); LiveViewService FUN_405ACCF4 first stops the monitor (state 0xD) and starts the movie only when AudioService is back at state 1 (FUN_40505358), which happens in the buffer-completion handler FUN_405066D4. With no DMA completion the start waited for ever. The board now completes AudioMacro transfers on HDMAC0 (row in [What the board models](#what-the-board-models), `pentax_aud_*` in [`soc.c`](https://github.com/hcarvalhoalves/qemu/blob/pentax/hw/arm/pentax/soc.c)); `ponytail:` silence at a fixed 48 kHz x 2 x 16 bit, no microphone.
- **H.264 codec.** MovieService FUN_40413FDC then sets up the codec (H264CodecDriver over the codec SDK's RB library) and waits, with no timeout, for its CPU at every step. The board answers as that CPU would (`pentax_h264_*` in [`codec.c`](https://github.com/hcarvalhoalves/qemu/blob/pentax/hw/arm/pentax/codec.c); `ponytail:` HLE, because the codec CPU runs encrypted microcode that cannot be modelled):
  - start-up: 0x1F to codec word 2, then 0 to word 0 (the doorbell) -> status 0x800;
  - each request written to word 0x28 (0xD0018050) -> the status bit of the same value (0x100 encode set-up, 1 input queued, 2 / 4 output queues read, 8 streams freed, 0x200 stop);
  - per frame the ARM queues an input bank (Vraw info record, EncReq queue) and sends 1, then 0x2000; 1 ms later the board encodes the bank, writes the stream into the codec's ring, fills the stream's Vstrm info record and NAL sizes, queues the bank in the Vraw Free queue and the stream in the EncDone queue, and raises status 0x1000 (stream ready) and 0x2000 (input free); MovieService reads them back with requests 4 and 2, copies the frame into the MOV and frees the stream (requests 8, 0x1000).
  - Formats in [ARCHITECTURE.md](../firmware/ARCHITECTURE.md#5a-movie) (FACT from the decompiled driver; the board's answers are what the driver accepts, so a faithful codec could differ in fields the ARM ignores).
- **Encoder input.** The firmware makes each input frame with an IZA resize (slots 7 + 29) from the YW0 bank to a 1920 x 1088 4:2:0 bank (one of 9, 0x2FD000 apart; port format 5). The board draws the sensor's frame there, as for the LV job (`pentax_iza_from_yw0`, [`display.c`](https://github.com/hcarvalhoalves/qemu/blob/pentax/hw/arm/pentax/display.c)).
- **Encoder.** `ponytail:` every frame is an IDR of I_16x16 macroblocks with DC prediction and only DC coefficients: the 16 luma DCs (Intra16x16DCLevel, 4 x 4 Hadamard) and the 2 x 2 chroma DCs per component, CAVLC, QP 24, deblocking off: a 4 x 4-pixel mosaic of the frame (chroma 8 x 8; it was 16 x 16 before), about 100 KB for a hard synthetic frame. [`h264check.sh`](h264check.sh) compiles the encoder on its own, encodes a synthetic 1920 x 1088 frame (noise, edges, gradients) and checks that VideoToolbox decodes it bit-exactly to the encoder's reconstruction (no emulator run). SPS Constrained Baseline level 4.0, 1920 x 1088 cropped to 1080. Each frame is AUD, SPS, PPS, slice with 4-byte start codes, the order EditEncodeStream (FUN_404175FC) needs. Upgrade: AC coefficients (CodedBlockPatternLuma 15 and the nC context of 9.2.1). I_PCM is out: 3 MB a frame, about 750 Mbit/s at 30p.
- **Stop.** Request 0x200, then two AXI bridge handshakes on GIC 0x48, each waited for with no timeout: 0x2002A100 = 0 answered by 0x2002A300 bit 16, then 0x20024104 = 1 by 0x20024304 bit 0 (board: at once). Unanswered, the stop hung under the busy ring.
- **Next start.** The first start finds the bridges as reset left them. Every later one (FUN_406FD844) reopens them: 0x20024104 = 1 answered by 0x20024304 bit 0 again, then 0x2002A100 = 1 answered by 0x2002A300 bit 0 (enable 0x2002A200 bit 0, the same event 0x80000042), each waited for with no timeout (FACT, K-1 II MMIO log and decompile). Until the board answered the second, a second recording in one session opened `IMGP0002.MOV`, left it at 0 bytes and the GUI stopped responding (V and P did nothing).
- **Audio at the stop.** The stop (AudioService state 0xA, FUN_40505528) waits for one more record-buffer completion (FUN_405066D4 hands the last buffers to MovieService and calls back "complete"); StoreImageService then waits, per 1 s unit (message 0x800007, FUN_40374B90 from 0x40376E24), up to 2 s for that unit's audio-done byte. With the record DMA at 48 kHz, the DMA stopped 2.1 s into every recording on both bodies (FACT, a DMA trace: the ISR wrote CONFB but no new CONFA, i.e. AudioService had no free buffer to queue), so the stop never saw its completion and every unit timed out (`Timeout!! -- Audio Comlete Wait --` every 3.3 s; 3 for a 6 s recording, more for a longer one: the K-1 II's "never stops"). Cause (INF): the board's VD is 67 ms, so a 30p movie gets 15 frames a second, and MovieService frees a record buffer only once the video has caught up with it. The board now runs record transfers at half the rate, the board's frame rate (`ponytail:` in [`soc.c`](https://github.com/hcarvalhoalves/qemu/blob/pentax/hw/arm/pentax/soc.c); upgrade: the movie modes' own 33.4 ms VD, then the full rate). Checked (launcher, `ICOUNT=shift=3,sleep=off`, `keys=`, colour bars): K-1 II V, Space, 8 s, Space: no timeout, movie LV with `1'03"` before the next key, a 4.0 s MOV whose LPCM track is 4.004 s too (`avmediainfo`: 0 error; `movframes.swift` decodes 0, 2 and 3.5 s); KP V, Space, 6 s, Space: no timeout. Before: 3 timeouts on each body (6 s recordings).
- **Playback (H.264 decode stubbed).** P shows the movie's PXTH thumbnail; Up plays it (K-1 II mode 223, KP 204). PlaybackMovService feeds the codec one stream at a time and takes back one picture per 0x1000 interrupt: the same start-up and requests as the encoder, after a memory map that sets the output banks (0xD0014100, stride +0x108, luma size +0x104, line +0x10C; 1920 x 1088 4:2:0) but not the encoder input (0xD00141A0); one-entry FIFOs, a hi / lo word pair each (hi 1 = an entry): Vcpb DecReq 0x25F8/F9 (ARM, then requests 1 and 0x2000), Vcpb Free 0x25FA/FB (request 2), Vdpb DecDone 0x25FC/FD (request 4), Vdpb Free 0x25FE/FF (ARM, request 8, then 0x1000); info tables at the work base, Vcpb + 0x40 x index, Vdpb + 0xC00 + 0x60 x bank (FACT, K-1 II decompile FUN_40313234..FUN_40313DBC, FUN_406FE560..FUN_406FE704, PbMovSvc FUN_405356C8; KP mmio log). Unanswered, every poll failed (`RB_Fifo_Vdpb_DecDone_Get Error fffffffe`, `RB_InfoTable_Vcpb_Set Error`) and the player showed whatever the banks held. `ponytail:` the board decodes nothing: each stream gives a mid-grey picture (Y, Cb, Cr 0x80) in the next of 4 banks the ARM has freed, 1 ms after its 0x2000 (`pentax_h264_decode` in [`codec.c`](https://github.com/hcarvalhoalves/qemu/blob/pentax/hw/arm/pentax/codec.c); upgrade: decode the board's own DC-only streams). Checked (both bodies, colour bars, launcher): the player runs the clip in real time (KP: 90 streams in, 90 pictures out, 42.5-45.5 s), grey with the pause icon, the counter and the volume bar, then returns to the thumbnail (mode 190 / 209), P to movie LV, V to stills, Space writes a JPEG. After the last picture PbMovSvc still polls DecDone for about 0.6 s (34 polls on the KP, each logging `RB_Fifo_Vdpb_DecDone_Get Error fffffffe` and a garbage `serial_num` block) before it ends the clip (INF: a real decoder still holds reference pictures then).
- **Thumbnail colours.** The PXTH thumbnail is a 640 x 360 4:2:0 JPEG (JPMODE 0x3A, CbCr 184 lines: Cr at Cb + 320 x 184); playback's CbCr resize reads it through a format 4 port of 360 lines, the same port config as a still's 4:2:2 (FACT, KP mmio log), so the board read 176 lines past the plane (360 - 184) and the thumbnail's lower half was garbage. `ponytail:` the IZA now treats the CbCr plane of the last 4:2:0 JPEG the codec decoded as 4:2:0 (`pentax_iza_csub` in [`display.c`](https://github.com/hcarvalhoalves/qemu/blob/pentax/hw/arm/pentax/display.c)); the bit the hardware takes it from is not known. Checked: the bars fill the thumbnail on both bodies.
- **MakerNote.** H264ContentsWriteService writes a MakerNote with tag 0x241, the SRIC (shake-reduction IC) information: FUN_4050F76C formats the SRIC record's build date with `%04d/%02d/%02d %02d:%02d:%02d` into a 20-byte stack buffer (FUN_40626D30). With no SRIC the record is zeros, the fields decode to -53328 / 65008, the string overflows and the next tag (0x8C, FUN_4022DC2C) ran with a corrupted this: data abort at 0x4022DC48. `k1hle`'s SRDT hook, which the KP already needed for its stills, now covers the K-1 II's FUN_4050F76C too (the tag's date stays empty).

Verified, both bodies, bars and each body's DNG (launcher and `h.sh` runs, QMP keys, screens looked at): V, Space: the movie OSD counts, `REC` shows (KP); Space: the busy ring, then back to movie LV with `1'03"`; P shows `101-0001` as a movie. Several recordings in one session: three in a row (K-1 II and KP), and V, V (out of movie mode and back) between two (K-1 II); each MOV checks the same, P shows the last one. The card holds `DCIM/101_0101/IMGP0001.MOV` (1.2-3.4 MB for 2-3 s): `avmediainfo` reads H.264 `avc1` 1920 x 1080, 29.97 fps, LPCM 48 kHz stereo, `Movie analyzed with 0 error`; macOS (AVFoundation / VideoToolbox, [`movframes.swift`](movframes.swift)) decodes every frame asked for, the bars or the scene as a mosaic; its PXTH thumbnail (640 x 360 JPEG) is the scene. Recordings are shorter than the keys' interval (1.5 s for 3 s): the emulated LV drops frames (`FRAME DROP`) and the firmware stamps the frames it encodes. The K-1 II regression and the KP capture give the same screens and files as the board before the change (`reg.sh`, `cap.sh`, run side by side).

Open: the played movie is grey (no decoder); the movie modes' 33.4 ms VD (record audio runs at half rate until then); 60i / 50i (interlaced banks) and the other sizes are not tested.

Not modelled: the movie readout modes' frame timing (the exposure uses LV's VMAX and line time; P-mode AE still settles, M-mode brightness may be off), the microphone and the AudioMacro registers, movie AF, H.264 decode (stubbed: grey pictures).

### Autofocus (`af=1`, in progress)

With `af=0` the body has no AF: the M100 AF sensor reads as absent (image A prints `M100 is not connected.` and `Forced 1ms Timer Start.`), the lens is an A lens (contacts only), and the status screen shows MF. `af=1` models the AF hardware in [`io.c`](https://github.com/hcarvalhoalves/qemu/blob/pentax/hw/arm/pentax/io.c) (AF hardware: the M100 link, the lens ROM) and [`af.c`](https://github.com/hcarvalhoalves/qemu/blob/pentax/hw/arm/pentax/af.c) (the line-sensor readout, the AF motor). The firmware facts are in [ARCHITECTURE.md](../firmware/ARCHITECTURE.md#4f-autofocus-hardware-m100-phase-detection-sensor-and-lens-k-1-ii).

- **M100 link:** register writes on MFS ch3 (chip select GPIO 0xD0002044 bit 1) go to a register file; the SP line (0xD0002044 bit 2) and 0xD0002014 bit 4 follow registers 0xFD and 0xFE bit 0, which the presence and link tests check. Image A prints `M100 Connect OK` and `M100 Communication OK. 1ms Timer Start.`. Reads (5 or 14 bytes) return 0.
- **1 ms AF tick:** timer ch1 (GIC 0x81). Image A's AF engine (AfControl FUN_4003D654) runs only from it.
- **Lens:** a K-AF lens: the DPU contact lines give C = 0x10, and MFS ch0 streams 16 ROM bytes after RES falls. The ROM is the firmware's own test vector (FUN_4009DC90, an F 50mm F1.4), so no lens data from a camera is needed. The status screen shows AF.S and the AF area (33 points on the K-1 II, 27 on the KP). Outside a lens session ch0 reads 0: it also carries image A's external-flash traffic, and 0xFF made a flash look present (F: a 1 s `EX_LIGHT_COM_ERROR` wait per AF cycle, and the flash handler, preempting a lens ROM read, spun for ever).
- **Line-sensor readout:** UDC1 counts the pixels of a line (5832) while the pixel clock runs: PWM 0x2C012C20, which A stops in its compare handler and starts again for the next zone (control bit 15; F, [ARCHITECTURE.md](../firmware/ARCHITECTURE.md#4f-autofocus-hardware-m100-phase-detection-sensor-and-lens-k-1-ii)), one pixel per PWM period: cycle + 1 clocks of 27 MHz (I: the reload timers' clock) with the clock select, 185 ns at A's cycle 4, so a line takes 1.08 ms. The ADC units feed HDMAC1 ch5 / ch6 while they are armed, and the compare raises GIC 0x5D; the count waits at the compare (interrupt enabled) until A next writes the pixel clock's control, standing in for A's handler, which stops the clock first thing (it once waited only while the interrupt was pending; see the read errors below), and in A's set-up windows it advances at most 10 us of pixels per access (the same section). Image A's readout completes: no `OB_COUNT_WAIT_ERROR`, `AF_SP_ERROR` or `AF_ADCLK_OVER_COUNT`. The board counted one pixel per microsecond, clock or not, until the fix below (`AF_PCLK_HZ` in `af.c` is the knob).
- **Line-sensor picture:** in the firmware's block layout (F, [ARCHITECTURE.md](../firmware/ARCHITECTURE.md#4f-autofocus-hardware-m100-phase-detection-sensor-and-lens-k-1-ii)): a block of 18 pixels is one image column, its pixels 2 halves x 9 sub-lines. Each image pair (segments 3 / 7, 4 / 8, 5 / 9, 1 / 11 of line 0; on line 1 the zones 84 blocks apart) sees one aperiodic texture (value noise, a knot every 3 columns) along the blocks, its two images shifted by d = 0.0027 block x (lens - `scene-focus`) + 0.055 block; each sub-line reads it 50 columns further, both halves alike, line 1 1000 further; the gaps read 0x3C0, black once A inverts the pixel. The scale is A's own: it turns a defocus into pulses x 0x128 / 256 (AfPulse, F), and the model shows about 310 defocus units per block, so 0.0027 block per pulse makes a measured defocus convert to the pulses to the subject (about 1 pulse per pulse); 0.055 block is where A's corrected defocus reads 0 (F: -17 at d = 0, from A's own per-area offsets). The whole line sees the lens where it was when its readout started (the UDC1 count reset): with each pixel's own position, the defocus read while the lens moved at full speed was garbage (thousands of units). The calibration knobs are `#define`s in `af.c` (AF_PD_K, AF_PD_0, AF_SUBLINE, AF_LINE1, AF_GAP, AF_KNOT). The knot spacing was 6 columns until this round; A judged 26 of the 90 areas it computes unreliable then, both of the centre point's among them (F, below), so the selected point's result was never valid.
- **Thermistor:** ADC unit 0 channel 3 (0x2C01001C) reads 25 C by each body's conversion (`PentaxBody.thermistor`: K-1 II 585, KP 423; F, [ARCHITECTURE.md](../firmware/ARCHITECTURE.md#4f-autofocus-hardware-m100-phase-detection-sensor-and-lens-k-1-ii)), `af=0` too. It read 0: 400 C on the K-1 II (its value for AD < 1), whose AF temperature correction then moved every area's defocus by 70-82/256 of a correlation sample; the MakerNote's CameraTemperature now reads 25 C on both bodies (was 0 C).
- **AF motor:** an H-bridge on PWM ch1 / ch2 drives the lens at up to 4000 pulses/s; the pulses count down reload timer ch2 (event-count mode) and UDC3 (x2), which AfMotor reads on its control tick, timer ch5 (GIC 0x85). Each pulse also latches EXIU ch 0x10, the encoder edge AfMotor's stall check polls: without it every drive stopped after 20 ms, about 40 pulses, whatever AfControl asked for. UDC3 counts towards zero while the motor turns the commanded way (AfMotor loads +2N for direction 1, -2N for direction 0, and re-drives |count| / 2); counting the other way made AfMotor re-drive its 0x17-pulse backlash take-up for ever. The lens follows the motor through 23 pulses of gear backlash and stops at 0 and 1200. AfMotor's drives now run their whole length (F: a 0x1A4-pulse drive moves the lens about 400 pulses at 4000 pulses/s) and end normally (no `PWM_DRIVE_ERROR`). The motor has inertia: its speed follows the drive with a 3 ms time constant, and braking (both outputs equal) stops it with 0.5 ms; while it turns, a timer advances it at each pulse, so the encoder edges and counts come when the motor makes them, not when A next reads a counter; writes to PWM ch1 / ch2 and timer ch2 first bring it up to date. EXIU ch 0x10 raises GIC 0xBC when A unmasks it, which it does for the drives where it counts each pulse (F, [ARCHITECTURE.md](../firmware/ARCHITECTURE.md#4f-autofocus-hardware-m100-phase-detection-sensor-and-lens-k-1-ii)), and a PWM trigger sets the control register's IRQF (bit 4), which A's backlash drive waits for. Without these, AF-S drives were cut after about 20 ms by AfMotor's stall check, or never ended (`PWM_DRIVE_ERROR`, the AF sequence stuck waiting); without inertia AF-S still stopped 80-280 pulses short (F: 300 -> 382, 950 -> 668, 150 -> 254, 1100 -> 824). The knobs are `AF_TAU` and `AF_TAU_BRAKE` in `af.c`.
- **AF/MF lever (J):** set, the status screen shows MF and a half-press drives nothing; cleared, AF.S again (both bodies; F).
- **AF after a still:** works. Until this round S and the AF button started no readout or drive after the first still of a session (also after MF -> capture -> AF; the build before the pixel-clock fix too). F (dumps of AfAccessor and A's CC-comm object before and after the still, traces of the 0x71 store and of the shared SRAM byte): B's "Sequence request" 0x71 / 0x40 starts A's own release sequence (AfAccessor +0x109 / +0x10D), during which A's AF tick and AF loop do no AF; A ends it when the release phase B's drive task writes to SRAM 0x0120FC01 reads 6 (mirror down), and the drive task finishes with phase 0 and 0x71 / 0. `k1hle` replaces that task with posted drive events, so the phase stayed 0 (only its boot-time 0 was ever written) and +0xF6 stayed 0x40: A stayed in the sequence for good ([ARCHITECTURE.md](../firmware/ARCHITECTURE.md#4f-autofocus-hardware-m100-phase-detection-sensor-and-lens-k-1-ii)). `k1hle` now writes phase 6 with the mirror-down event and has B run its own sequence end 10 ms later (see Capture). F, through the launcher (AF-S, Select centre): subject 800, half-press, Space (IMGP0001), subject 400, half-press -> lens 406 with the AF beep, subject 1000, AF button -> 995 with the beep; with a second still between them both JPEGs are written and AF works after each; J (MF), half-press, Space, J back, subject 400, half-press -> 411 with the beep. B now sends A 0x71 / 0 after each still and A replies; with `af=0` A then prints `AFSENSOR_SP_PULL_UP_CHECK_ERROR M100 No Connect` once per still (its M100 check at the sequence end; there is no M100 with `af=0`), and the GUI modes, the screens (LV, LV return, status, playback) and the three JPEGs of a two-viewfinder-plus-one-LV session are the same as the old plugin's.

- **Live-view contrast AF (K-1 II; in progress):** the PRO's contrast AF detect unit 0x20042000 is modelled in [`sensor.c`](https://github.com/hcarvalhoalves/qemu/blob/pentax/hw/arm/pentax/sensor.c) (`pentax_afd_frame`), with `af=1` only. F (Ghidra on B: the driver CProAfDetectUnit FUN_403e4780, its register dump FUN_403e546c, ContrastAfService FUN_404d6cd0, the PRO ISR FUN_4060ef60; an MMIO log of LV): AFTRG +0 [1:0] = 1 runs it; AFINTENB +0x10 / AFINTFLG +0x14 bit 0 (written 1 to clear), summary 0x20040018 & 0x50000, GIC 0x40, event 0x8000000F; frame AFGV / AFGH / AFGVW / AFGHW +0x1C..+0x28 (LV: 4, 10, 376, 2444); 35 window slots at +0x400 + n x 0x80 (V start +0xC, H start +0x10, V size +0x14, H size +0x18), of which LV sets 15, a 5 x 3 grid of 286 x 58 (V 0x68 / 0xA0 / 0xD8, H 0x220-0x650). ContrastAfService takes each window's +0x28, +0x34 and +0x1C, each >> 2, as its contrast, V contrast and Y (`m_ardwContrastAfData` / `...DataV` / `...DataY`), per frame together with the lens pulse count, which B reads from UDC3 itself (FUN_404C1E00); in LV B drives the AF motor (PWM ch1 / ch2) itself. Model: at each LV frame end the unit measures the IZA LV picture in each window (sum of \|dY\| along rows and down columns, and of Y), scaled to the frame's pixel count, the contrast times 1 / (1 + (defocus / 40 pulses)^2); it raises AFINTFLG. INF: which summary bit is AF (0x10000 here), the result units and filters.
  - What it does (F, K-1 II, `IMK12675` raw and colour bars, through the launcher): the firmware clears AFINTFLG every frame (the IRQ is serviced) and the centre window reads about 117000 x 2.7 on the raw. A half-press in LV still does the same fixed drive whatever the contrast and `scene-focus` (150 or 400): nothing for about 3 s, then far to the hard stop (600 -> 0), near to 309, a 2-pulse step, far to the hard stop again; no beep, the AF frame stays white. The previous build did the same (the 3 s wait and the far drive), so B is not yet using the contrast: open (TODO).

**AF log:** with `af=1` the board prints `pentax-af:` lines on stderr (the launcher's terminal; no flag, `-D` sends them to a file), in virtual seconds: one per line-sensor readout whose lens position or subject changed (the lens it saw, `scene-focus` and the phase difference d it shows, in blocks and pixels), and one per AF motor run that moved the lens, at its end but stamped with its start (near is towards closest focus; how long, the top drive speed, the lens before and after, the pulses moved, and whether it hit a hard stop). Idle prints nothing; a half-press 10-40 lines. `af=0` prints none. From a half-press (subject 800, lens at 600):

```
pentax-af: 30.893 s sensor reads: lens 594, subject 800, phase -0.50 blocks (-9 px)
pentax-af: 30.888 s motor ran far for 16 ms, up to 2000 pulses/s: lens 600 -> 574, moved -26 pulses
pentax-af: 30.905 s motor ran near for 54 ms, up to 4000 pulses/s: lens 573 -> 650, moved +100 pulses
pentax-af: 30.959 s motor ran near for 2 ms, up to 4000 pulses/s: lens 651 -> 655, moved +4 pulses
...
pentax-af: 31.229 s motor ran near for 2 ms, up to 4000 pulses/s: lens 799 -> 801, moved +2 pulses
pentax-af: 31.234 s sensor reads: lens 801, subject 800, phase +0.06 blocks (+1 px)
```

The picture had a bug until now: the texture's knot values were computed in unsigned arithmetic, so about half of them wrapped to 4.29e9 and those pixels saturated at 0xFFFF (F: a dump of the line buffer 0x0100A000 at relocation held 1584 such pixels in diagonal bands; A inverts them to 1024, a clipped flat run). What the correlation saw was the fixed segment edges and those bands, not the shifted texture: that is why nothing below one block was consistent. With the texture fixed (and the lens at rest, no half-press; F, the most frequent value over about 100-200 readouts of SetBackupDefocusData FUN_40034C1C, area 0x5D, signed):

| `scene-focus` | 400 | 500 | 580 | 600 | 620 | 700 | 800 |
|---|---|---|---|---|---|---|---|
| lens - subject (pulses) | 200 | 100 | 20 | 0 | -20 | -100 | -200 |
| defocus | 171 | 82 | 15 | 0 | -17 | -82 | -168 |

(400, 500, 600, 700, 800 with the final AF_PD_K 0.0027; 580 and 620 measured with 0.0029.) A turns 171 into 171 x 0x128 / 256 = 198 pulses.

Linear through 0, about 310 per block, both signs; every area (0-0x5C) shows the same sign as 0x5D, lines 0 and 1 alike. The correlation shift A interpolates is 2 samples per block on line 0 (F: k = 2 at d = 1 block, k = 1 at d = 0.5 with a 0 minimum).

What AF-S does through the launcher (F: `launch.sh k1II_v251.zip` with its NAND image, a fresh `PENTAX_CACHE`, `MACHINE_OPTS=af=1,scene-focus=N`, QMP keys; K-1 II, viewfinder, AF Active Area = Select with the centre point, lens starting at 600, half-press 3 s, one QEMU on the host, fork 56ed256; the lens after the last drive and the `pentax-audio` line of the AF beep; the half-press starts at about 30.7 s):

| Subject | 150 | 300 | 400 | 800 | 1000 | 1100 | 800 | 300 | 1000 |
|---|---|---|---|---|---|---|---|---|---|
| Lens at the end | 158 | 308 | 410 | 798 | 996 | 1095 | 798 | 310 | 996 |
| AF beep (virtual s) | 31.152 | 31.045 | 31.042 | 31.073 | 31.185 | 31.157 | 31.065 | 31.073 | 31.126 |

No hard stop in any run, 0.3-0.45 s from the first drive to the beep.

**Why AF failed through the launcher, and the fix.** An independent check found the results below only held without `nand-image`: with the launcher (which always attaches its NAND), subject 800 drove to about 630-690, then far to the 0 hard stop and searched (16 of 21 half-presses in this round's launcher runs before the fix, traced ones included), no beep, no focus-priority release; 300 ended at the 1200 stop, 1000 at 358; AF-C hit the stops 61 times. The NAND was not the cause (F): launcher runs with `nand-image` removed (the body in its `E000` state) failed the same way, and the CPU-core adjust items A copies into AfAdjustData read byte-identical with and without it (0x41660000-0x41662CD0 at the status screen); the earlier no-NAND runs that focused also logged every MMIO access (`-d plugin`) (I: that changed their timing, not traced further). What failed (F, traced): during a drive A takes readouts of only the Spot area's zones (area 0x28 without 0xC), and those read the Spot defocus hundreds to thousands of units off (-86, then 2852; -174, -387, then 1398), also with the picture frozen at one lens position; one of the wrong sign made the detection reverse the drive (FUN_40052DBC returns 2 -> FUN_4005A814, AfDebug event 0x14) into a search that ended at a hard stop. A stops and restarts the pixel clock around each zone and changes its period within a line, which the board ignored (one pixel per microsecond regardless); with the clock decoded those readouts read within a few units of their neighbours (-130, -126, ... -76) and AF converges (above). Decoding the stop / start and the wait at the compare at one pixel per microsecond also gave consistent readouts and focus in two runs; the 27 MHz period is the firmware's own setting (I). `mknand.py`'s image is unchanged, so cached NANDs (`~/.cache/pentax-rom/<body>/nand.img`, the user's settings) stay as they are.

Earlier, without `nand-image` (direct QEMU runs with `-d plugin` logging, not the launcher; the board before the fix), K-1 II, viewfinder, AF Active Area = Select with the centre point, lens starting at 600, half-press 3 s, `scene-focus` = subject, one QEMU on the host; F, the last `sensor reads` lens of each run and the `pentax-audio` line of the AF beep:

| Subject | 150 | 300 | 400 | 550 | 700 | 800 | 950 | 1100 |
|---|---|---|---|---|---|---|---|---|
| Lens at the end | 160 | 307 | 410 | 558 | 699 | 796 | 948 | 1096 |
| AF beep (virtual s; the half-press starts at about 30.9) | 31.275 | 31.300 | 31.243 | 31.021 | 31.170 | 31.299 | 31.366 | 31.322 |

Auto area (the default, 33 points, also without the NAND): 400 -> 400 and 1100 -> 1098, each with the beep. Earlier rounds called the Select runs "Spot": the test script's menu keys select Select (the status screen shows SEL, the MakerNote `Center; Single Point`); Spot itself is used by the AF-C test below. With the 6-column texture the Select runs ended at 154, 309, 413, 557, 698, 801, 945, 1093 (and 153, 407, 557, 698, 799, 1099, 306, 946, 158, 1089), without a beep. A's own in-focus band is |defocus| <= 16 in the sequence's test (FUN_400450B8; F, the width FUN_40044D30 returned; about 19 pulses at A's 0x128 / 256), so every run ends inside it. F (traced): A runs its AF sequence as the firmware lays it out (ARCHITECTURE.md 4f, AF-S sequence): a search drive towards infinity first (step 3, before any new measurement, whatever the subject), a measurement (7), the detection (8), then either one drive to the measured defocus (1) and the end (0xA), or, from far, measurements during the drive (9, 7, 8 repeated) that close in on the subject; no stall and no `PWM_DRIVE_ERROR` in these runs. After the sequence A calls FUN_4002EA30(1) on every AF tick (AfAccessor +0x131 and +0xB2 set, INF: its AF-done state).

Host load matters (measured without the NAND, before the fix): AfMotor's control loops run every 1 ms of virtual time, and with three of these QEMUs at once on the 8-core host (other jobs running too) 4 of 6 runs saw a stall (the search drive cut at about 20 ms, then a second sequence) and ended 4-24 pulses off (F: 150 -> 136, 800 -> 776, 1100 -> 1076); with earlier motor settings some searched to a hard stop (800 -> 0, 400 -> 1200). With `ICOUNT=off` run AF tests one QEMU at a time; under icount (the default) the motor's loops count instructions, not host time (three at once: no stall, [Clock](#clock-icount)).

Why confirmation, AF-C and focus priority did not work (F, traced this round; details in [ARCHITECTURE.md](../firmware/ARCHITECTURE.md#4f-autofocus-hardware-m100-phase-detection-sensor-and-lens-k-1-ii)): each AF cycle (FUN_4003AB34) first asks whether the selected point's result (area 0x5D) is valid (FUN_40033D20, byte +0x64 of its record); only then does it run the in-focus test FUN_40044F58, whose pass confirms (FUN_40039D80: the beep request, the release unlock, the AF info to B). The record is a copy of the selected area's own result (AfOperationSelectAlgorithm FUN_40074880), and with the 6-column texture both of the centre point's areas (0xC, 0x28) were invalid at rest and during every half-press, so A never confirmed, and after its first drive it never measured again (the invalid path FUN_40039AA4 returns 0xD at once). With auto area A picked a valid area and did confirm (the beep request went out) even then. The earlier inference that A's AF mode was FUN_4002CECC was wrong: that byte is AfMotor +0x75, the last drive direction; the AF mode is byte +0x19 of AfControl's +0xC object (1 in AF-S, 2 in AF-C, traced), so the menu's AF.C did reach A.

- **Focus confirmation:** works. A sends B command 0xA000 (FUN_4002FE10, from FUN_40044B0C when the in-focus test passes); B's DspCoreInstructionService (FUN_402DB424) asks AudioService for the AF beep (FUN_402DB3FC -> FUN_40505D94, category 1), and AudioDriver FUN_408BCFA8 plays it: one 0x4380-byte (90 ms) HDMAC0 transfer, which the board completes and now logs as a `pentax-audio:` line (`31.299 s play 17280 bytes (90 ms) from 0x42b9b400`). A full press that focuses gives no beep (A's beep condition, FUN_40044B0C, also needs AfAccessor +0xFC / +0xA9 clear [INF: set once the release starts]). B's CameraInfo AfOk (+0x165) is a live-view field.
- **VF in-focus indicator:** logged. F (static): image A's StatusLcdDriver (FUN_400205cc) bit-bangs a serial segment LCD driver in the CCB style: data GPIO 0xD0002034 bit 7, clock bit 6 (rising edge, LSB first), CE DPU register 4 bit 2; with CE low the address 0x41, then with CE high one 72-bit frame (7 segment bytes, a 0, a trailer whose bits 6-7 = 0, 2, 1, 3 name frame 0-3), CE falling. FUN_4002099c spreads the driver's 27-byte segment image (+0x10) over the frames. AfAccessor FUN_40029AE0(1) sets image byte 13 bit 7 (and StatusLcdDisplay's own copy, 0x0D80 at 0x40111BE0) and FUN_40029AE0(0) clears it with Infocus (+0xB3); FUN_40044A80 calls it from the in-focus pass, FUN_4003731C / FUN_400396DC / FUN_40044C18 and others clear it. The board decodes the frames (`PentaxBody.lcd_focus` = frame 1 byte 6 bit 7, K-1 II only) and logs `pentax-vf: 31.462 s in focus on` when the bit changes. F (`launch.sh`, `af=1`, Spot, half-press 3 s, then Space): on at the AF beep (the same millisecond), off 2.6 s later as the half-press ends, on again during the release's AF and off after it; the same with the default area. Frames 2-3 change about 8 times a second (INF: an animated segment); nothing is drawn and the rest of the segment map is not traced (open in [TODO](../../TODO.md)).
- **Focus-priority release:** works. Through the launcher (F, fork 56ed256): Space held 3 s, subject 800: the lens reached 799 and the camera released, `IMGP0001.JPG` on the card with `FocusMode AF-S (Focus-priority)`, `AFPointsInFocus 17`. B's ReleaseCheck (FUN_402BD9B8) waits while its +0xF0 is 1, a copy of A's CpuCoreState bit 0x21 (byte 4 bit 7, FUN_402BE248); A clears the bit once AF-S focuses (F: 1 at rest, 0 from the beep to the end of the half-press, 1 again after it), in MF (J), and keeps it set while it cannot focus. `k1hle` used to clear +0xF0 on every check, so Space released at once; it now does that only while A has no AF (AfAccessor +0xDB2 = 2, `af=0`, where A never clears it). F, without the NAND (before the fix): Space held 3 s (centre point, focus-priority): subject 800 released (mirror-up drive event) after the lens reached 786, subject 150 at 163; the MakerNote says `AFPointsInFocus 17` (was empty); MF (J) and `af=0` release at once as before. With a picture without contrast (a temporary build, texture amplitude 0) the lens searched to the hard stop and Space did not release in 3 s.
- **AF-C:** works. `afc.sh`'s keys through the launcher (F, fork 56ed256: AF.C, Spot, lens 600, one 9.5 s half-press, `qom-set /machine scene-focus` 400, then 900, then 250): the lens reached 410 in 0.3 s, 895 in 0.44 s and 263 in 0.48 s after each change, no hard stop, the AF beep once at the first focus. Earlier, without the NAND and before the fix, the lens ended at 409, 896 and 264, but on the way A twice drove past and searched to the far hard stop (774 -> 0 and 749 -> 0 for subject 900, and 515 -> 1200 at the start); through the launcher it never reached 400. That was the drive-time readouts above.
- **MF (J) with `af=1`:** works: the status screen shows MF and a 3 s half-press moves nothing (F: no motor run, lens 600, no beep).

Earlier (before this round): every half-press started with the same search move and then stepped about, ending 150 -> 597, 400 -> 411, 800 -> 475, 1100 -> 1086; that was the motor model, not the picture: drives were cut by the stall check or never ended (above).

**Read errors and `AfSensorReadout.cpp:337` (mostly fixed).** AF printed `AF_SENSOR_READ_ERROR` / `AF_DMAC_TRANSFER_ERROR` (SP count 5832: every pixel counted, a DMA zone not finished) once every 10-30 s, 0-3 such lines per half-press through the launcher, and 0-2 `Assertion failed` at `AfSensorReadout.cpp:337` (the compare handler found the count outside its zone and cut the readout). Two windows of A's in which QEMU let virtual time run while A executes a few instructions (host latency, the other vCPU's slice), so the count ran on where the hardware's would not:
- *After a compare* (fixed in fork c4fd584). F (a board log of UDC1 accesses and a trace of the handler's count read, 0x400839C0): after the compare matches, A writes UDC1's CSR with the compare flag cleared before its handler stops the pixel clock, and QEMU let 13-60 us pass in between, 70-300 pixels; the board held the count only while the flag was set, so the handler read 0x155-0x18B for the compare 0x120 and, past the zone end (0x1C2, 0x7AA), asserted (counts 0x23B, 0x2FB, 0x7B7-0x881 seen) and set the next DMA zone from that count, which then never finished. The count now holds at the compare until A writes the pixel clock's control. F, through the launcher: a traced run of 6 half-presses read exactly the compare in all 182 handler calls (0x120, 0x708), no assertion (the same trace before: 6 assertions, 2 read errors). That fix alone left read errors at about one per 4 AF actions (an independent check: 6 `AF_SENSOR_READ_ERROR` and 1 `AF_DMAC_TRANSFER_ERROR` in about 23 AF actions, 3 in a 3-still session); the round's own claim of one in 16 half-presses was too low.
- *At a readout start* (fork a3bd5f5). F (a board log of A's UDC1 / pixel-clock / HDMAC1 writes and the pixels each DMA channel missed, per readout): every read error was a readout in which neither channel got a pixel. At its start A enables the count (CSR 0xC1) with the clock running, turns the interrupt off (0x81), stops the count (0x01) and sets the first compare (0x120); normally the count is 5-10 there, but QEMU let 34-51 us pass inside that window and it reached 291-688, past 0x120, so no compare matched, no zone ran and A's 31 ms wait (FUN_40084904) timed out. `af_catch_up` (`af.c`) now advances the count at most 10 us of pixels (`AF_STALL_NS`) on A's write to UDC1, its access to the CSR (INF: A changes it by read-modify-write) and while UDC1 counts with its interrupt off; the time beyond is a pause of the clock. Count polls (every 10-25 us) and the compare (the timer) are not capped; 3 caps per 1-2k readouts in traced runs. `ponytail:` the cap guesses which gaps are pauses; icount would remove them all. Under icount ([Clock](#clock-icount)) neither the hold nor the cap changes anything measured: no read error or assertion in 16 half-presses each with both, either or neither; they stay for the host clock.

F, through the launcher, one QEMU, after both: the 22-run regression (AF-S matrix, AF-C, focus priority, MF -> capture -> AF, the two 8-half-press runs, 2- and 3-still sessions, Spot sessions; about 60 AF actions) gave 2 `AF_SENSOR_READ_ERROR` (each with `AF_DMAC_TRANSFER_ERROR`), both outside a half-press (A also reads the sensor at boot and about once a second while idle): one at 2.1 s after boot, one while the menu was open; no 337 assertion. Seven traced runs (32 half-presses, 3 sessions with stills) had none, so the rest is not traced. Other A lines seen in these runs, with `af=0` too or before this round, not AF readout errors: `TimeUp!!( WaitNormalAdEnd )` (A's ADC averaging, see [Open problems (K-1 II)](#open-problems-k-1-ii); about once per run, most at boot), `VMS_CHANGE_TIME_OVER_ERROR` (A's sensor-reference step took over 1 ms, ARCHITECTURE.md 4f; mostly at boot), `SKIP_READ_UDC_COUNT_OVER` (a debug line of the relocation's count check, 0-2 per run; INF: the same host latency) and once `WaitBusyAnyCommand ... TimeUp!!!` / `InstId 7 is busy` after a still (also in a run of the build before). Closed as host latency: the deterministic clock (`ICOUNT=on`, the launcher default) shows none of these lines (F, K-1 II through the launcher with `af=1`: boot, MENU opened and closed twice, 3 half-presses each with the beep, a still; no `AF_SENSOR_READ_ERROR`, `AF_DMAC_TRANSFER_ERROR`, `SKIP_READ_UDC_COUNT_OVER`, `VMS_CHANGE_TIME_OVER_ERROR`, `TimeUp` or assertion in the console). They remain possible with `ICOUNT=off`.

KP: the link, lens and lever work as on the K-1 II, but the AF readout goes through the PPU (`PentaxBody.af_ppu`, [`af.c`](https://github.com/hcarvalhoalves/qemu/blob/pentax/hw/arm/pentax/af.c)). KP image A never touches UDC1 or HDMAC1 ch5 / ch6. F (Ghidra on KP image A, and a register trace of a readout):

- **Link:** A's AfPPUDriver talks to the PPU over MFS ch1 in CSIO mode. That is the DPU's channel, but the PPU has its own chip select, GPIO 0xD0002020 bit 0 (low = selected). Its frames look like those on B's PPU link (MFS ch4 and HDMAC1, in the register table below): an 8-byte header (00 00 = write; the register address is at +2, little-endian), then u16 data. A read sends the header, then 0x80-byte chunks of dummy bytes, and the replies are the data (FUN_40076374, FUN_40075C78).
- **Start:** A writes register 0x100010 with bit 0 set (and 0x100012) to start a conversion (FUN_4005F0C0). Bit 0 clear stops it (FUN_4005F0CC).
- **AD end:** the PPU's INT1 line is GPIO 0xD0002000 bit 4, also on EXIU ch 0x1C (GIC 0xD8). It rises when AD1 is done and falls when AD0 is done. A polls the line, waiting up to 30 ms for each (FUN_400A250C, AD1 first). Its INT1 handler (FUN_400A20AC) follows the same edges and re-arms the trigger level for the other one. Some readouts only wait on the handler (FUN_400A301C), and without the EXIU edge each of those logged `AF_SENSOR_READ_ERROR` with `INT1 Status: 0`.
- **Data:** A reads AD1 from 0x128000 (7 zones of 0x268 bytes, from 0x1C and 0x2A0 apart, into 0x0100C370) and AD0 from 0x110000 (5 zones of 0x4A4 bytes, from 0x38 and 0x510 apart, into 0x0100A000) (FUN_400A22EC).

The board raises the line 1 ms after a start and drops it 1 ms later (`AF_PPU_AD_NS`, I). The MFS RX FIFO holds 128 bytes, enough for A's chunks. Before, each readout asserted at `AfSensorReadout.cpp:1138` (`WaitAdEnd`, `AD1 ProcessTime: 31, ErrorTime: 30`). Now, on a KP run with `af=1` and two half-presses: no assertion, no read error, and the motor drives. The lines now show the KP's own picture:

- **Layout** (F, KP 1.31 image A, disassembly): the readout copies each zone to the same offset in A's buffer (FUN_400A22EC; zones 0 and 4 of AD0 only from 0xF4, 0x328 bytes), so a sample's PPU address is its buffer index. A's 30 AF areas (FUN_400A8E14 -> FUN_400A8C20) address a sample as zone x 648 (AD0, areas 0-17) or (zone) x 336 (AD1, areas 18-29) + 2 x pixel + sub-line: a zone's samples are pixel pairs, two sub-lines interleaved. An area's image is 32 (types 0, 1), 35 (type 2) or 42 (type 3) pixels long (FUN_4009C2D4); its two images start at fixed pair offsets (FUN_400A8C20): type 0 (areas 0-2, 4-6, 8-10, 12-17; three areas end to end) 61 and 167, type 1 (3, 7, 11) 14 and 279, type 2 (19-28; two areas end to end, 35 apart) 7 and 91, type 3 (18, 29) 20 and 106. Area to zone: FUN_4009C730's table (0x40105C81) through FUN_4009C594 (0x40105BB8); line type FUN_4009C2A0. A reverses the pixel order of areas 0-17 (FUN_4009C78C, used in the area reader FUN_400A63C4).
- **Picture:** each pair of images sees one texture, image 0 shifted by +d/2 and image 1 by -d/2 pixels (sign flipped on AD0 for A's reversal), the second sub-line `AF_SUBLINE` further along it, each zone its own stretch, the rest `AF_GAP`; `AF_KP_PD_K` / `AF_KP_PD_0` are the KP's phase knobs. F: a `pmemsave` of A's buffers 0x0100A000-0x0100D5D0 after a readout holds the images at the decoded offsets, image 1 the texture of image 0 moved by the logged phase. The KP also logs `pentax-af: ... sensor reads` (phase in pixels).
- **Still open:** a half-press steps the lens 1-2 pulses at a time to the far hard stop, back, and never beeps, whatever the sign and size of d (four variants tried: either sign, AD0 reversed or not, the sub-lines alike or apart; F, `scene-focus=800`, a KP DNG). Traced with `lldb` on QEMU's gdbstub (core 1, breakpoints in image A): the correlation matches the K-1 II's code (KP 0x4007D2E0 = K-1 II FUN_4005E53C, 0x4007CAB4 = FUN_4005DD10, 0x40098B94 = FUN_4007A5A8, 0x400990FC = FUN_4007A940, found by masked instruction matching); at rest A correlates every readout (0x4007D2E0 on one object) with its reliability ratio 0-2 (reliable below 33) and the NG flag (+0x20) cleared; in the half-press the per-area function 0x40098B94 finds its correlation object's +0x20 (and +0x21) set and returns before computing a shift (+0x2E, the validity, stays 0), so A has no valid area and searches. In a deterministic run 0x40098B94 is not reached at all during the half-press. Next: why the half-press's correlation objects stay NG (what the AF sequence's measurement waits for; the PPU status registers 0x100018 / 0x10001A, which A polls before every readout and the board answers 0, are a candidate: returning nonzero changed nothing in one run).

Regression of the pixel-clock fix (fork 56ed256): `af.c` runs only with `af=1`, so `af=0` is unchanged by construction; through the launcher with `af=0` a full press wrote the 840219-byte JPEG as before and printed no `pentax-af` line. KP with `af=1` through the launcher: the same `WaitAdEnd` assertions as before (its A never starts UDC1).

Regression of the round before (fork 3d45280: the 3-column texture, the audio log, the release gate; K-1 II `reg.sh` and KP `cap.sh` with `af=0`, compared with the `rbase` baseline and the reports of the three previous builds, not run side by side): K-1 II status, playback, return, menu screens byte-identical to the baseline, the LV return screen identical to its status screen, LV and capture modes and drive events the same, the capture JPEG 840219 bytes as in those reports, no bad lines; KP: every screen hash one of those reports' (the review frames shift by a frame or two with timing), the JPEG 749 kB, `pbcheck` OK, no bad lines. No `pentax-audio` line in any `af=0` run (no sound is played there).

Regression of the texture fix, the thermistor and the new scale (fork 797fe35 against 59ed9d1, the same scripts on both builds): K-1 II `reg.sh` with `af=0`: status, playback, menu and LV screens byte-identical; the LV run's return screen differs from its status screen in the exposure-meter box (x 230-260, y 234-248) in both new runs, not in the old one (the box was already seen to vary between runs); the capture's modes and drive events are the same and its JPEG differs in 2907 and 3366 bytes (CameraTemperature 0 C -> 25 C; two old-build runs once differed by about 3200, AEMeteringSegments). With `af=1`: status and menu differ only in that box; the LV frames match in a second pair of runs (the `OK LV` guide shows in some runs of either build); one of two new captures printed `Assertion failed : ' m_PpuObReadComp '` (CaptureB), the other did not, and the old build's `af=1` LV run once failed to leave LV. KP `cap.sh` with `af=0`: every screen the same hash as the old build, the JPEG differs in 10 bytes (CameraTemperature 0 C -> 25 C); with `af=1` the same `WaitAdEnd` assertions as before.

Regression of the block-layout picture (fork 54a7c0d against 43d7dc8): with `af=0` the Spot-area menu, status and half-press screendumps are byte-identical (`af.c` runs only with `af=1`).

Regression (the AF readout build, against the one before it): with `af=0`, `reg.sh` screens are byte-identical except the exposure-meter needle on the LV run's status and return screens (a box at x 230-244, y 234-248; the previous build's two runs differed from each other in the same box on the return screen); the capture JPEG differs in 4 bytes from one of those runs and in about 3200 (AEMeteringSegments in the MakerNote) from the other, as those two did from each other. With `af=1`, `reg.sh`: every screen byte-identical, LV `pbcheck` OK, the same 7360x4912 JPEG (14 MakerNote bytes differ), no assertion lines. KP `cap.sh`: every screen byte-identical with `af=0` and `af=1`; the JPEG differs in 1 and 4 bytes; with `af=1` the `WaitAdEnd` assertions above.

### NAND (`nand-image=`)

Usage: `python3 prime-iv/emulator/mknand.py nand.img [DRIVES]` (DRIVES: `respkg.py`'s output directory, whose B/ and E/ files go onto the B: and E: drives; the launcher passes it), then
`-M pentax-k1ii|pentax-kp,nand-image=nand.img`. Without `nand-image` the controller behaves as
before (no chip; every command times out).

- **Geometry (changed for both paths).** The chip is now 1024 blocks x 64 pages x (2048 + 64) bytes. Before, it was
  128 pages x (8192 + 448), and that size was a guess. Why the change (F):
  - `FUN_4025bd00` reads block 0 page 0 into a 0x808-byte stack buffer through `FUN_4054c088`, and
    that function always transfers a whole page. With 8 KiB pages, B crashed with a Prefetch Abort
    at 0xFFFFFFFE as soon as a chip answered.
  - The mount checks the last page for bad-block marks at page 0x3F (0x41211E12).

  The driver derives the rest from the geometry (dump at 0x412A25A0): 4 sectors a page, 0x100
  sectors a block, 4-bit ECC with 8 bytes a sector, bad-block bytes at spare +0x2A/+0x2B,
  metadata at spare +0x2C. Without an image, boot and screens are unchanged (status md5
  a2844cc5 = verify-PIX).
- **What the board models.** For each command, the firmware function that issues it and what the board does:
  - MAP10 0x41/0x42/0x43 (spare/main/main+spare): sets the transfer mode.
  - MAP10 erase: completes with INTR 0x100.
  - Plain MAP10 DMA (spare reads and bad-block marks): completes with INTR 0x4.
  - CDMA descriptors: main data at +0x18, plus 8 metadata bytes a page at +0x38.
  - DMA controller 0x33000000, channel 0 (GIC 0x6C): the bounce-buffer copies the NAND driver does
    for partial pages (`FUN_405490fc`, callback `FUN_405490d8`).

  Writes persist: every program and erase is written straight back to the image file (`pwrite`, no `fsync`; a read-only file keeps writes in RAM with a warning). The file stores every byte inverted (XOR 0xFF), so erased flash is zeros on disk and can be a sparse hole: at load the board extends the file to the whole chip (138,412,032 bytes apparent) with `ftruncate` and punches every all-zero 4 KiB run out (`F_PUNCHHOLE` on macOS, `FALLOC_FL_PUNCH_HOLE` on Linux), and an erase punches the block (blocks are 33 x 4 KiB, so they align). On APFS a write into a hole fills the gap back to the previous allocated data with zeros, so a fresh [`mknand.py`](mknand.py) image uses about 37 MB and a session's writes can grow it; the next load shrinks it again (1.2 MB after one boot with saved settings). Images from before the inverted format must be regenerated. The camera saves its settings only at shutdown: switch it off with Q (the main switch), wait for `Good-bye...`, then quit. Verified on both bodies: WB set to Tungsten, Q, a reboot from the same file shows Tungsten (K-1 II USER_DATA landed in physical block 0x228; `CAMERA_LOG` too). B: and E: are FAT drives now (see B: and E: below).

  Simplifications: no ECC or timing. Logical blocks that the FTL leaves
  unmapped are read as physical 0xFFFF and still answer TIME_OUT.
- **FTL (B, F).** The partition table at 0x412971AC, in logical sectors:

  | Partition | Start | Count | Contents |
  |---|---|---|---|
  | 0 ("drive J") | 0x100 | 0x12000 | raw records |
  | 1 | 0x12100 | 0xC000 | |
  | 2 | 0x1E100 | 0x2000 | B: FAT |
  | 3 | 0x20100 | 0x14000 | E: FAT |

  - The mount (`FUN_4054a884`) scans physical blocks from 0xC0 up. Page 0's spare decides each block:
    all 0xFF means free; otherwise the metadata holds the logical block number, big-endian
    (written by `FUN_4054a0f8`).
  - Records in partition 0 are raw sector stores (`FUN_4023dc84(obj, sector, n, NAME)`): a header
    sector holding NAME, zero-padded to 512 bytes, followed by the data sectors. For example,
    USER_DATA is at 0x100 and ADJUST_GENERAL at 0x1100/0x1101.
- **Why all of partition 0 is mapped (F).** If any read in partition 0 *fails*, the firmware wipes
  the whole partition, adjust data included. This happens through
  `CUserDataInfo::eERROR_FLASH` / `CCameraLogDataInfo::eERROR_FLASH`, and through the adjust restore
  loop's write-error path, which all call `CFlashMemoryService::RestoreFlashMemoryDriveJ`
  `FUN_40671be4` → `FUN_4054d8fc(0)`. That path erases logical sectors 0x100-0x120FF and reformats.
  Without a chip, the erase fails, so the wipe is harmless. With a chip, it removed the record
  (seen in a run). A blank but readable partition reads as `eERROR_READ` ("not enabled"), and the
  firmware takes its defaults without wiping anything.

- **A: (F, both bodies, through the launcher).** Partition 1 (logical sectors 0x12100 + 0xC000; FUN_4040551C maps A to 0x12100, NandFlashDriver's IsValidPartition expects type 4) holds A: as FAT16 (4 sectors a cluster, 512 root entries): [`mknand.py`](mknand.py) writes the package's `A/` tree into it, subdirectories (`Icon`, `Jpeg`, `LE`, `RT`, `Sound`; KP also `wlan`) as FAT directories with `.` and `..`, and maps only the logical blocks the files fill (0x2D of 0xC0 on the K-1 II), so the rest of the partition's blocks stay in the FTL's free pool. The firmware reads it through its own FTL and FAT code (`NAND Flash Mount Success! : A Drive`); `k1hle`'s A: hooks are gone. Checked: StartupMode Normal, no IconDecoder / AudioService / ResourceString assertions, icons on the status screen, VF and LV stills on both bodies. The launcher remakes a cached `nand.img` from before this once (it marks new ones with a `nand-a` file next to them), which resets the body's settings. Fixed with it: `fat()` chained every file of three clusters or more wrongly (every link pointed at the file's second cluster); B: and E: files are smaller, so it did not show there.
- **B: and E: (F, both bodies, through the launcher).** [`mknand.py`](mknand.py) maps partitions 2 and 3 (physical blocks 0x1E0-0x33F, after partition 0's 0xC0-0x1DF; partition 1 is left unmapped, so blocks 0x340-0x3FF are the FTL's free pool) and writes a FAT volume into each: the boot sector at the partition's first sector, no MBR (the firmware mounts it: `NAND Flash Mount Success! : B Drive`), B: FAT12 and E: FAT16, 4 sectors a cluster, 512 root entries; the FAT and root sectors are written in full, since an erased page reads 0xFF. With the launcher the root directories hold the update package's B/ files (`LogData.bin`, `Mode.bin`; the K-1 II adds `SpFFlg01-16.bin`) and E/ files (65 on each body: `Adjust.bin`, `AeSensor.bin`, `Hw1Pixl.bin`, ...), as the update writer FUN_40514870 lays the package down. 64 of the 65 start with `ffffffff`, the "not adjusted" mark (61 are only those 4 bytes); `WifiInfo.bin` is 192 bytes starting `a55a5aa5 PENT`. What changes on the console (K-1 II; the KP's lines are the same apart from its own): `CCameraLogDataInfo::ReadFile Error`, `CWiFiInfo::ReadFile Error`, `WiFi backup read error` and `CWiFiInfo::Reset Read File error` are gone; `Default HWn defect is error` becomes `Default HWn defect length is error` (the file is read, its 4 bytes are too short); and the adjust restore now finds its backup files: `adjust data backup file is used.` lists the items it copied from E: (first boot 78 items plus `cpu adjust` and `test adjust`; ADJUST_GENERAL, 087, is not among them), and the boot reaches the A: mount at 2.6 s instead of 0.9 s (those writes) on the first boot, 0.9 s on the next. The copied items are the same unadjusted templates, so nothing the board models changes: the status screen is byte-identical to the old image's, Space writes a JPEG on both bodies, `E000` stays away. B: writes work: at shutdown (Q) the firmware rewrote `LogData.bin`'s directory entry (date 2018-01-01, the RTC's) in place. Cached NANDs from before this have no B:/E:; delete `$PENTAX_CACHE/<body>/nand.img` (this resets the body's settings) to get them.

How the image file, the board's chip and the firmware's FTL fit together (F from the firmware, as above). The board is green, firmware code purple, NAND contents light blue; dashed edges are error or unmapped paths.

```mermaid
%%{init: {'theme': 'base', 'themeVariables': {'primaryTextColor': '#000000', 'textColor': '#000000', 'lineColor': '#333333', 'clusterBkg': '#ffffff', 'clusterBorder': '#333333', 'titleColor': '#000000', 'edgeLabelBackground': '#ffffff', 'fontSize': '15px'}}}%%
flowchart TB
  subgraph ndf["NAND: image file, chip, FTL"]
    direction TB
    file["nand-image file: every byte XOR 0xFF,<br/>erased = zeros = sparse holes"]
    chip["Board chip (nand.c): 1024 blocks x 64 pages<br/>x (2048 + 64 spare), Denali, DMA ch 0"]
    low["Blocks below 0xC0: not scanned by the mount<br/>(on the camera: block 0 the boot map, 1..0xBE the firmware)"]
    mnt["Mount FUN_4054a884: physical blocks from 0xC0,<br/>page-0 spare all 0xFF = free, else the logical block<br/>(big-endian metadata, spare +0x2C)"]
    l2p["u16 logical-to-physical table 0x412A25FC,<br/>rebuilt at every mount"]
    subgraph parts["Partitions, logical sectors (table 0x412971AC)"]
      p0["0, drive J, 0x100-0x120FF:<br/>raw records (NAME sector + data)"]
      p1["1: 0x12100, 0xC000 sectors"]
      p2["2: B: FAT"]
      p3["3: E: FAT"]
    end
    rec["USER_DATA 0x100, ADJUST_GENERAL<br/>0x1100 / 0x1101, ... (74 items)"]
    e000["E000 check FUN_405119c8: word 0<br/>0xA55A5AA5 and word 1 non-zero"]
    wipe["A read error in partition 0:<br/>RestoreFlashMemoryDriveJ erases and reformats it"]
    fatv["B: FAT12, E: FAT16 (mknand.py): boot sector at the<br/>partition start, the package's B/ and E/ files"]
    unm["Unmapped (partition 1, logical blocks never written):<br/>physical 0xFFFF, TIME_OUT"]
  end
  file <-->|"load: extend, punch holes / program, erase: pwrite"| chip
  chip --- low
  chip --> mnt --> l2p --> parts
  p0 --> rec --> e000
  p0 -.->|"on a read error"| wipe
  p1 -.-> unm
  p2 & p3 --> fatv

  classDef qemu fill:#1f4e8c,stroke:#0b2545,stroke-width:2px,color:#ffffff
  classDef board fill:#2e7d32,stroke:#1b4d1f,stroke-width:2px,color:#ffffff
  classDef mock fill:#fff3c4,stroke:#8a6d00,stroke-width:2px,stroke-dasharray:5 3,color:#000000
  classDef io fill:#ffffff,stroke:#000000,stroke-width:2px,color:#000000
  classDef fw fill:#5b2a86,stroke:#2e1445,stroke-width:2px,color:#ffffff
  classDef mem fill:#dbe9f7,stroke:#1f4e8c,stroke-width:2px,color:#000000
  classDef real fill:#e6e6e6,stroke:#555555,stroke-width:2px,stroke-dasharray:5 3,color:#000000
  class file io
  class chip board
  class mnt,l2p,e000,wipe fw
  class low,p0,p1,p2,p3,rec mem
  class fatv mem
  class unm mock
  style ndf fill:#f2f2f2,stroke:#000000,stroke-width:2px,color:#000000
  style parts fill:#ffffff,stroke:#000000,stroke-width:2px,color:#000000
```

### E000

**E000** is the firmware's only "Camera Warning code". It means one record is not "adjusted":
ADJUST_GENERAL (adjust item 0x57), a 16-byte record. B `FUN_405119c8` returns "E000" unless both of these hold:
- word 0 is 0xA55A5AA5 (the magic `FUN_40262c10` checks);
- word 1 is non-zero.

At boot the record is loaded from NAND logical sectors 0x1100 (header "ADJUST_GENERAL") and 0x1101
(data). `FUN_406718a0` → `FUN_406228f8` then checks the magic again, and if it does not match it copies the
template `ffffffff 0 0 0` (0x40E00B3C; identical to the package's `E/Adjust.bin`). [`mknand.py`](mknand.py)
writes `A5 5A 5A A5 01 00 00 00` + zeros:
- The magic is the firmware's own constant.
- Word 1 = 1 is the smallest value that passes the check. What word 1 means is unknown (I: maybe a
  factory stage word); only the PTP adjust path `FUN_408C219C` sets it.

No camera's data is copied. The KP 1.31 uses the same logic, sectors, FTL and partition table
(F: same console changes, no E000 on screen or console).

Verified results: [E000 (K-1 II)](#e000-k-1-ii); KP in [Boot and screens (KP)](#boot-and-screens-kp).

### What the adjust data covers (and whether defaults are adequate)

Partition 0 holds the factory adjust records: 74 on the K-1 II, 64 on the KP (FACT; the record and item tables, their formats and readers: [ARCHITECTURE.md, Factory adjust records](../firmware/ARCHITECTURE.md#factory-adjust-records)). With [`mknand.py`](mknand.py)'s image only ADJUST_GENERAL is adjusted. For every other item the firmware loads its ROM template (or a zero fill), whose word 0 is 0xFFFFFFFF, "not adjusted" (FACT, FUN_406718A0).

What the blank records do (FACT unless marked):
- **Most readers traced check the magic and, unadjusted, use their own built-in values**, not the template: the AE sensor's CDS gains (0x2000), ISO base (0x1A1A), colour (7000, 0x2000, 0x2000, 23000), position (0), BV shading table (ROM 0x40A4E73D), MV5 and ActOb tables (zeros); the black base offset (0x92E / 0x834 / -0x244 / -0x15E, console `NOT ADJUST BLACK BASE OFFSET` at each capture) and the black dummy (0xFA000); the hardware and software defect maps (not adjusted: no defect correction, `Default HWn defect is error`, `NOT ADJUSTED ... DEFECT PIXEL DATA`). The KP's LV ISO400 gain (CCD_GAIN) stays off with `[LVS3A] Live View ISO400 Gain Unadjusted!`. Those values are the firmware's own design values; the console lines are only warnings.
- **Some readers use the template as data**: the LV-start white balance (AWG_GAIN, 0x2990 / 0x2000 / 0x2000 / 0x5D2A), and AF: image A copies CPU-core items 4-0x2D into AfAdjustData, where the per-pixel gain table is 0xFF and the dark table 0 for every pixel, the per-row factors 0x100 and the offsets 0. INF: uniform tables are what the board's ideal AF line sensor needs. F: with them (the launcher's NAND) AF-S, AF-C and focus priority work, and runs without the NAND read the same CPU-core items (see [Autofocus](#autofocus-af1-in-progress)).
- **The AE sensor's per-mode factor is not adjust data.** No AE_SENSOR item depends on the readout mode; the factors 1 / 4 / 8 / 40 are a ROM table (0x40A4B390). So the board's earlier fitted 2.07 / 5.38 / 8.44 could not come from a record; the board now uses the table's factors (see [AE metering sensor (K-1 II)](#ae-metering-sensor-k-1-ii)).

Measured (K-1 II, colour bars, P, half-press; an experimental image, not the launcher's): an AE_SENSOR record holding the firmware's own templates marked adjusted moves the reading from 1/400 F9.0 ISO 200 (EV 14.0 at ISO 100) to 1/400 F8.0 ISO 100 (EV 14.6), +0.66 EV, because the templates are not the built-in values (ISO base 0x186A against 0x1A1A, a flat BV table against the ROM one). So "the template, marked adjusted" is not neutral, and copying a camera's records is not an option (no camera's data goes into the project).

So [`mknand.py`](mknand.py) still writes only ADJUST_GENERAL (FACT for the readers above; INF that no other record is needed for what the board models). The launcher's NAND image (`$PENTAX_CACHE/<body>/nand.img`, default `~/.cache/pentax-rom/k1/` or `kp/`) is unchanged by this and does not need to be made again; to reset a body's settings, delete that file and the launcher makes a fresh one.

What is still to work out:
- the field-level format of the records not listed above (manufacturing, block control, LCD, shading, the K-1 II SENSOR_* maps, the KP PLANE maps);
- what word 1 of ADJUST_GENERAL means;
- why the firmware never applies Highlight Correction on the board; the reference shots used it, and it explains the gap between the board's development and the camera's own JPEG (about 0.5 EV on the K-1 II, 1.5-2 EV on the KP), not the black level or white balance (see [ARCHITECTURE.md 4b](../firmware/ARCHITECTURE.md#4b-development-of-a-still-pro-read-and-b2y-k-1-ii)).

### What the board models

The device windows from the page table are covered by a RAM-like register file: reads return the last value written, writes are optionally logged. Real models and overrides sit on top. Every stub carries the PC and evidence in a comment in [`hw/arm/pentax/*.c`](https://github.com/hcarvalhoalves/qemu/tree/pentax/hw/arm/pentax).

| Address | Behaviour | Why |
|---|---|---|
| 0x01000000 (1 MB SRAM, plus aliases), 0x30000000, 0x34000000, 0x40000000-0xBFFFFFFF, 0xC0000000 | Plain RAM | Page table and scatter-load targets. A's memory pools are at 0xBFFA0000-0xBFFFFFFF. |
| 0xF8100000 | QEMU `a9mpcore_priv` (SCU, GIC, timers, watchdog), 256 IRQs | The firmware's layout matches QEMU's exactly. The tick is the watchdog, PPI 30. |
| 0xF8102000 | QEMU `l2x0` | PL310. Lockdown and interrupt registers log "bad offset" and are harmless. |
| all device windows | RAM-like register file, 1/2/4/8-byte access | 8 bytes because Thumb LDRD on MMIO (0x4067EDE0) aborted with a 4-byte maximum |
| 0x20010024 | reads 1 | MXIC busy poll, FUN_4067EA4C |
| 0x32800000 / 0x32000000 (Denali NAND) | Without `nand-image` (with it, see [NAND](#nand-nand-image)): fail-fast stand-in, geometry 1024 x 64 pages x (2048+64) bytes (was 128 pages/block, 8192+448, speculative). Every MAP10 command (CDMA or DMA) completes at once with INTR_STATUS0 TIME_OUT, and CDMA also sets descriptor +0x20 = 0x8000 and 0x32800720 bit 1. Status registers are write-1-to-clear; IRQ 0x66 = status & enable; RST_COMP always reads 1 | FUN_4054A9C0 (geometry; zeros gave -8 and 30 ms per access), FUN_40549710 / FUN_405499FC, ISR FUN_4054BC30. Cuts B's boot from ~14 s to ~0.15 s |
| 0xD000202C / 0xD0002018 / 0xD000203C (GPIO) | Sub-MCU handshake: Stom (0xD0002018 bit 3) echoes Mtos (0xD000202C bit 6). Sshs (0xD000203C bit 0) goes low while Mshs (0xD000202C bit 5) is high; after Mshs falls it goes high ("poll me") when the MCU has a frame queued | CpuHandshakeService FUN_40369E60; CpuCommunication FUN_402926F0 / FUN_40292410; FUN_4046E7AC |
| 0x2C090020 (MFS ch2, CSIO) | The body sub-MCU. While the SRIC chip select (0xD000201C bit 6) is high, each byte is exchanged with the MCU. Frames are `[cmd][seg][13][sum]`. After the handshake the MCU pushes 0x58 PowerOn {0,0}, (K-1 II values; KP lengths in the `PentaxBody` table) 0x4E Version {0 x 11} and 0x41 CpuSwitch {FF,FE,00,00} (door closed, keys released, DC input; with `-drive if=sd` byte 1 is 0xCE: SD1 detect bit 4 = 0 = card, SD1 write-protect bit 5 = 0), and answers info requests with the same cmd (other data zero). The P key (Playback) clears/sets byte 0 bit 2 and queues a fresh 0x41 frame, raising Sshs ("poll me") if Mshs is low. CpuControl requests 0x72/0x73/0x74/0x7F (1 byte) and 0x7E (5 bytes) get zero replies | FUN_40253F08 start-up steps, FUN_4025C900, FUN_4032C4DC; tables 0x40A52D9C / 0x40A52DBC / 0x40A52E0C. Without the 0x7x replies A logs `InstId 12 is busy` and `NotifyCpuMeteringControl wait timeout!` (FUN_402DC560 releases semaphore 33 on 0x73/0x74/0x7F) |
| 0x2C090020 (MFS ch2, CSIO), K-1 II | The SRIC while its chip select (0xD000201C bit 6) is low: see [SRIC (K-1 II)](#sric-k-1-ii). Its bytes reach the RX FIFO only with SCR.RXE set (the upload is TX only). |
| 0x2C090010 (MFS ch1, CSIO) | A's "DPU" IO expander, chip select GPIO 0xD0002038 bit 2 (an edge resets the byte count). `[reg]`, dummy reads a register, `[reg\|0x80][val]` writes one. Reg 0 = key-matrix columns of the row selected one-hot in reg 7 bits 2-5 (`pentax_keys` in [`io.c`](https://github.com/hcarvalhoalves/qemu/blob/pentax/hw/arm/pentax/io.c), reset to the body's `keys_idle`: K-1 II all released except row 1 = 0xFB as afmode is active-high; row 2 bits 0-3 = mode-dial code 0xF), reg 1 = levels (`pentax_reg1` = 0xFF: no USB cable, keys released); the rest read back what was written. The keyboard handler drives the rows and reg 1 (see Buttons) | A DpuDriver GetReg FUN_4000C0B8 / SetReg FUN_4000C154, rows FUN_400BF3C4, key scan FUN_400BE97C. Reg 1 bit 6 = 0 (USB cable) made B start in USB mode |
| 0x200D0000 (TransRect "XCH"), GIC 0x5A | Start (XTRG ch0 +0xC / ch1 +0x50 bit 0) completes at once: ICF bit 0 / bit 4, W1C at +8, IRQ = ICF & ICE (+4) & 0x11. XMD 7 (fill) is performed: XDVW lines of XDHW bytes at XDA + line·XGHW set to the XFDT byte. XMD 6 (copy) copies XDVW lines of XDHW bytes from XSA (+0x3C, pitch XSHW +0x2C) to XDA (pitch XGHW). The line/pixel enable masks XVEN/XHEN are ignored (playback uses 0xFF000000 with XCYC 0x808: everything). XMD 1 is the same copy but skips source lines whose bit in +0x24 is clear (32-line cycle, MSB first; +0x28 and XCYC ignored). XMD 3 on ch0 is the histogram: 256 u32 at 0x200D0400, peak bin in +0x44 [7:0] (see [Histograms](#histograms)). Other modes log `XCH ... mode N not modelled` (guest_errors) | CTransRectDriver (dump FUN_402FF9D8), ISR FUN_4060E6BC. The UI start waits for it with no timeout. All 18 operations up to the menu are fills; playback copies the decoded Y and CbCr planes with mode 6 (two per image); the capture review converts the 4:2:2 preview to 4:2:0 with mode 6 (Y) and mode 1 (CbCr, +0x24 = 0xAAAAAAAA, XDVW = half the lines; request built in FUN_408D33FC, sibling FUN_402EC69C; programmer 0x402FF510 writes struct +0x28 to +0x24) |
| 0x200C0000-0x200C7FFF (display, ch0 HDMI / ch1 LCD at +n·0x4000) | Triggers at +0x100 of each block: writing bits[1:0] = 01 reads back 11 (running), 10 reads back 00. LCD VSYNC: INTF 0x200C5114 bit 16 at 60 Hz (W1C), IRQ 0x4C = INTF & INTE & 0x13131. Scan-out: see below | FUN_4056C388/FUN_4056D28C (start), FUN_4056C364/FUN_4056D264 (== 3 test); ISR FUN_4060E960, handler FUN_4066AC50 |
| 0x200E0000 (RAW codec), GIC 0x54 | RCTL1 +4 bits[1:0] = 1 completes at once, and the board clears bits[1:0] again (the firmware only ever sets the start bit, FUN_402853A4 at 0x40300048, and its other field setters read-modify-write +4, so a kept bit restarted the codec at each of them): RINTF +0xC bit 0 (W1C), IRQ = RINTF & RINTE (+0x40) & 0x31; COND +8 stays 0. In 8-bit decode mode (RCTL1 bits[10:8] = 6, the only mode the GUI uses) it decodes DSIZE (+0x4C) bytes from MSA (+0x50) to MDA (+0x54): MSB-first bits, the CODE/LEN pair i (12-bit code << 4 at +0x80.., length at +0xA0..) is diff category i (i raw bits, JPEG-style sign), predictor = previous output byte across lines, seeded with DEFINIT (+0x58). CCNT +0x60 = DSIZE. With `sensor-raw` the encode (bit 10 = 0) of the frame the readout copied is performed (see Capture and the row for 0x200E0044 below); other modes (12/14-bit RAW decode, and the encode without `sensor-raw`) only complete. [`prime-iv/emulator/rawdec_check.py`](rawdec_check.py) is the offline reference: it decodes all 1368 `A:\Icon\Icon.bin` entries to exactly DSIZE bytes | FUN_402853A4, FUN_402FFB78, ISR FUN_4060E7A0; parameters from FUN_402FFC1C via RawCodecPipeService FUN_402A35A8; IconDecoder FUN_409B95B4 (zero-run RLE, directory 0x40D101E4) and its table 0x40D16CD8 (FUN_409B8F54). IconDecoder waits with no timeout; without completion nothing is drawn |
| 0x24138000 (JPEG codec), GIC 0x44 | JPCMD +4 bit 0 (start) and bit 31 (reset) self-clear. A start completes 2 ms later: if JPINTSET +0x28 has bit 3 (AnalyzeMarker), the board walks the JPEG markers at JCODA +0x440 to the SOF and writes height +0x18, width +0x1C and the format in JPMODE [2:0] (0x11 -> 0, 0x21 -> 1, 0x22 -> 2), then sets JPINTSTA +0x2C bit 3; otherwise it sets bit 31. JPMODE bit 3 clear is an encode, whatever JPINTSET says (encodes run with 0x30F): the board encodes the scene with libjpeg at JIMGSH +0x418 × JIMGSV +0x41C, chroma per JPMODE [2:0], quant tables from +0x100 (luma) / +0x140 (chroma) (64 bytes each, natural order, MSB of each word first), writes at most JCODSV +0x458 × 512 bytes of the JFIF to JCODA (none when 0: the rate passes) and the full length to JPBYTCNT +0x20, also when the stream was cut (JpegPipe then retries with a lower Q). The virtual clock is stopped while libjpeg runs. A decode (JPMODE bit 3) first runs libjpeg on the host over at most +0x458 × 512 bytes at JCODA. It writes semi-planar YCbCr: Y to JIMGAY +0x430 (pitch +0x410), and interleaved Cb,Cr pairs to JIMGACB +0x434 (pitch +0x414; every line for 4:2:2, every other line for 4:2:0). The size is +0x418 × +0x41C and JIMGACR +0x438 is unused. There is no decode-time scaling, and the firmware never asks for any (FACT, Ghidra on B: DecodeProcess FUN_40301334 resets the codec with FUN_40300B74, which writes JPCTL [10:8] = 0, JIMGSHDG +0x420 = 0, JHOFFSET / JVOFFSET +0x424 / +0x428 = 0 and JMODE [17:16] = 1 for every decode; those setters have no other callers, and FUN_403011C0 then sets only the stream, size, addresses and pitches. Scaling after a decode is the IZA's resize). Once a `sensor-raw` frame was copied, the encoder reads its input planes (Y at +0x430, CbCr pairs at +0x434, pitches +0x410/+0x414) instead of the scene. Otherwise the encoder does not read its input planes; after the encode it writes the same scene into them (JIMGAY/JIMGACB, pitches +0x410/+0x414, CbCr every line unless JPMODE [2:0] = 2), which is what the capture review then shows. JPINTSTA is cleared by writing 0. IRQ = JPINTSTA & ((JPINTSET & 0x31F) \| 0xC0000400) | CJpegCodecDriver FUN_40301540, AnalyzeMarker FUN_40300FC8 (arms a 1 s alarm after the start, hence the delay), DecodeProcess FUN_40301334 (asserts unless the format matches the request), service FUN_403006E4 (bit 3 -> 0xE00005, bit 31 -> 0xE00003), ISR FUN_4060EDE4, clear FUN_40511C94 (writes ~status). MenuModeBase and LanguageSetMode both decode `A:\Jpeg\Menu.jpg` (720x480, 4:2:0); `StartUp.jpg` was not opened in these runs. **Semi-planar:** the menu decode has JIMGACR = 0 and CbCr at Y + 736·480, and the register state otherwise differs from playback's only in format, size and addresses; playback's CbCr pitch (720 bytes for 360 pairs per line) fits interleaved pairs, as do the IZA pitches. Playback decodes the 720x480 MakerNote preview and then the 7360x4912 SubIFD1 JPEG, both 4:2:2. A capture encodes 7296x4864 twice then 7360x4912 (main), 704x480 twice then 720x480 (preview), 160x120 three times (thumbnail), all JPMODE 0x31; length check FUN_402805C8 |
| 0xD0010000-0xD00141BF (H.264 codec), its CPU's memory 0xD0018000 (u16 words), GIC 0xC2; 0x2002A100/200/300 and 0x20024104/204/304 (AXI bridges), GIC 0x48 | Status 0xD0010034 (W1C) & enable 0xD0010044 drive GIC 0xC2. Word 0 written while word 2 = 0x1F: status 0x800. A request at word 0x28 sets the status bit of its value (1, 2, 4, 8, 0x100, 0x200, 0x400); request 1 queues the banks of the EncReq queue (words 0x25E9/EB/ED), requests 2 / 4 write up to 6 queued indices into the Vraw Free (0x25EF..) / Vstrm EncDone (0x25F5..) queues, request 8 clears the valid bit of the freed Vstrm records; 0x2000 encodes the queued banks 1 ms later (inputs and tables from the bridge map 0xD0014158/5C/88 and 0xD00141A0-AC) and raises 0x1000 and 0x2000. After a memory map without 0xD00141A0 (playback), the decode requests instead: 1 queues the stream index of Vcpb DecReq (word 0x25F9), 0x2000 fills the next free of 4 output banks with grey 1 ms later, 2 / 4 hand out one Vcpb Free (0x25FA/FB) / Vdpb DecDone (0x25FC/FD) entry, 8 frees the bank in 0x25FF ([Movie](#movie)). Bridges: 0x2002A100 bits[1:0] = 0 sets 0x2002A300 bit 16 and = 1 sets bit 0, 0x20024104 = 1 sets 0x20024304 bit 0 (W1C, enables +0x200 / 0x20024204) | MovieService and H264CodecService wait for each with no timeout; see [Movie](#movie) |
| 0xFFF6F000 (EXIU) | EIMASK +0 (reset 0xFFFFFFFF), EIREQSTA +8, EIRAWREQSTA +0xC, EIREQCLR +0x10 (write-1-to-clear), EILVL +0x14, EIEDG +0x18; channel 0x11 = Sshs -> GIC 0xBD; channel 0x18 -> GIC 0xD4 pulsed every 67 ms once the AE-sensor AFE got a register (its VSYNC, see [AE metering sensor (K-1 II)](#ae-metering-sensor-k-1-ii)); KP: channel 7 -> GIC 0xB3 (the PPU's INT0) with it, AE wave detection done (see [AE metering sensor (KP)](#ae-metering-sensor-kp)); channel 30 -> GIC 0xDA pulsed at each LV frame end ("process done", see the KP's Live view). Channel n -> GIC 0xAC + n below 20, 0xBC + n from 24 | B ExternalInterruptDriver 0x402C1A44..0x402C1CC4 |
| 0xD0004004 / 0xD0004008 (power block) | Wake latch resets to 0x100 (woken by sw0, the main switch); live switch levels read `pentax_pwr` = 0x1E (active-low: main on, the rest released); bit 1 = shutter half press from the keyboard | FUN_40360654, FUN_4036080C; A FUN_4001FE44 |
| 0xD0002000 bit 5 / 0xD0002034 bit 1 (GPIO) | SwR (shutter full press) and AF start read 1 (released) unless the keyboard presses them | A SwitchService FUN_400149EC (active-low). The RAM-like 0 read as pressed |
| 0x2C014040 / 0x2C014080 (UDC, e-dials) | Count (low 16 bits) accumulates keyboard detents (2 counts each); a write to reload +4, or to CCR +0x14 with bit 6, clears it | A FUN_4001D5E0, FUN_400BFC60 (divides by 2), FUN_400C21C4 (clears after a non-zero read) |
| 0xD0003000 | reads 0xC0 | RTC ready and oscillator OK. FUN_402229CC waits with no timeout ('RTC OSC NG!!'). |
| 0xD0020000[1:0], 0xD000501C bit 31, 0x2414040C, 0x38010004 bit 0 | read 3 / 0 / 0x221 / 0 | H.264 codec-CPU boot poll, AFE serial busy, face-detect ID, USB PHY |
| 0x2C011000-0x2C01109F | ctrl bit 2 (UF) sets after (reload + 1) ticks of a started channel and clears when written 0 (it read always set until fork 185c05c, which lost KP e-dial detents, see [Open problems (KP)](#open-problems-kp)); counters are 27 MHz down-counters on virtual time (`PENTAX_TMR_HZ`, [`soc.c`](https://github.com/hcarvalhoalves/qemu/blob/pentax/hw/arm/pentax/soc.c)); two reads never return the same value (A's elapsed time is ts - now - 1 when now >= ts, so two reads in one 37 ns tick gave 159 s and stopped AF drives at random). Channels in `PentaxBody.tmr_irqs` (the KP: channel 3 only): a TRG write with CNTE starts a (reload + 1)-tick countdown that raises GIC 0x83 if INTE is set (RELD re-arms); writing UF = 0 or INTE = 0 drops it | A's delay loop and timebase (FUN_4001C1F8, FUN_4001E08C) |
| 0x3F000000 | bits 16 and 8 mirror bit 0 | Power/bus handshake, FUN_4023D268 |
| 0xFFF50000 | IPCU: 8 mailboxes, claim/send/ack/status; line L raises GIC ID 0x30+L | Inter-core messaging and the cross-core semaphore (B FUN_4049D49C/FUN_4049D598, A FUN_400D7F50) |
| 0x2C090000 (6 ch) | MFS UART/CSIO: TDRE/TBI drop briefly after a write, RDRF, a 64-byte RX FIFO with real counts, CSIO clocks in 0x00 (ch2: the sub-MCU, row above); ch5 is serial0 | Console. FBYTE must report the real FIFO count: a RAM-like value overflowed a stack in A (FUN_4007D3D0) and crashed CCMain. |
| 0x2C013000 (4 ch) | F_I2C master; every transfer completes immediately; each address is a 256-byte register file; device 0x1C reg 0x0D = 0x2A, device 0x30 reg 0x30 has bit 7 set | Accelerometer ID check (FUN_40099BAC, else an assert in RootFactory.cpp:581). B re-reads 0x30/0x30 until bit 7 is set, with no timeout (FUN_403A8D50). |
| 0x20080000 (IZA "MultipleImageProcess"), GIC 0x56 | A start (IZACTL1 +4 bits[1:0] = 1) completes at once: INTIZ0 +0x14 bit 0 and INTIZ1 +0x18 = INTEN1 (+0x10) & 0x1F7F (not bits 16-20: bit 16 is ring-buffer full, and LV printed `_RING_BUFFER_FULL`), both W1C; IRQ = (INTIZ0 & INTEN0 (+0xC) & 5) \| (INTIZ1 & INTEN1 & 0x1F1F7F). +4 bit 2 (idle) always reads 1 and +0x20 bit 0 (unit-table access ready) is an override. Before completing, the board recognises the three playback jobs (only when IZACTL1 bit 15 is clear; set, it is the LV job, see below) by which unit slots (+0x800 + 0x20·k) have a command list loaded (+0xC). It does them on the host, nearest neighbour, on semi-planar images. Ports are at +0x200 + 0x40·n: config +0 (bits 8-11: 6 = Y only, 4 = CbCr), Y and CbCr pitch +0x10 / +0x14, size +0x20 (H<<16 \| W), Y and CbCr +0x24 / +0x28.<br>• **Affine** (slots 5 + 12): port 0 to port 1 through the AFFINE matrix that slot 5's list word 20 points to: output pixel (x, y) takes source pixel (m0 + m2·x + m4·y, m1 + m3·x + m5·y), 16.16, nearest neighbour; m2-m5 are signed 24-bit (FACT: playback of a JPEG re-tagged Orientation 3 on the KP programs 719, 479, 0xFF0000, 0, 0, 0xFF0000, i.e. −1 on both axes, and the board then shows the colour bars reversed under the rotation icon), Y and CbCr (formats 2 and 5 4:2:0); a source outside the image gives black (`ponytail:` INF, the hardware's fill is not known). So any angle, flip or scale is followed. Before, only the sign of m4 was read (±90° only; a 180° file came out turned 90° and stretched).<br>• **Fill** (slots 12 + 19): port 0 Y = 0 and H/2 rows of CbCr = 0x80.<br>• **Resize** (slots 7 + 29): a Y or a CbCr pass, or both when port 0's format is not 4 or 6 (the capture thumbnail, IZACTL1 0x40005: 736x512 to 160x104 at y 8 of a 160x120 4:2:2 image; the whole port is the source, `ponytail:`), placed at the output window in slot 29's list words 7/8. Formats 2 and 5 are 4:2:0 (half the CbCr lines, INF: a movie's thumbnail, 1920x1088 format 5 to 640x360 format 2, is then JPEG-encoded as 4:2:0). A resize from a YW0 bank is a movie's encoder input and gets the sensor's frame (see [Movie](#movie)).<br>• **YCbCr to RGB** (Csc0, list at 0x20080A0C, with port 1 format 1): port 0 YCbCr to 3-byte R, G, B, JFIF (the playback RGB histogram, see [Histograms](#histograms)). Unit slots are not all at +0x800 + 0x20·k by ID (Csc0, ID 17, is at +0xA00; the table is in [ARCHITECTURE.md](../firmware/ARCHITECTURE.md)).<br>Other jobs only complete | MultipleImageProcessService start FUN_40303714 (polls +0x20 bit 0 per unit), end FUN_40303A38 (polls +4 bit 2, asserts after 5 s); ISRs FUN_4060E708 / FUN_4060E754; notify FUN_40302B54 turns status bits into completion codes 0x2150001-0x2150010 but only for bits in the waiter's mask, so raising every enabled bit is safe. AffineConvertService FUN_402AC350 waits for 0x2150004 (INTIZ1 bit 2; its listener 0x402ABDB0 sets the flag). Without the +0x20 override the start loop polled (about 1,800 times in 7 s; it asserts only after 5,000) and playback stayed on the status screen. Port setup: FUN_402E3A1C (read) / FUN_402E4E7C (write). Matrix (16.16, sx = m0 + m2·x + m4·y, sy = m1 + m3·x + m5·y): Rotate 270 CW file 719, 0, 0, 1, −1, 0; re-tagged Rotate 90 CW 0, 479, 0, −1, 1, 0. Every register and the first 64 list words were identical between the two orientations. Resize window: `0x110A0020, 0x020700C8, 0x01DF0000` = x 200..519, y 0..479 for a portrait image; thumbnail `0x110A0020, 0x009F0000, 0x006F0008` (port 0 config 0xE4000001, size 0x020002E0; port 1 0x006800A0, pitch 160), board log of a K-1 II capture |
| 0xD0002044 bit 2 / 0xD0002028 bit 7 / 0xD0002038 bit 7 (GPIO) | Read 1 / 1 / 1 from the rise of 0xD000202C bit 7 until the first read at least 2 ms later by the core that made the request (else 0). Other cores read the pulse but do not end it: image A's DPU chip-select read-modify-write of 0xD0002038 (FUN_400149C4, key scan) used to end it while B's 1 ms poll slept, which froze K-1 II LV (see [Open problems (K-1 II)](#open-problems-k-1-ii)). Sub-MCU command 7 also starts the 0xD0002038 ack (both bodies; was KP only) | M100 SP pull-up missing: A FUN_4003FCC4 @0x4003FCE8 prints `M100 No Connect`, starts its forced 1 ms timer and hands the AF block to B (FUN_40037874), so LV's AF lock FUN_4024CB44 returns. SRIC / sensor ready (`m_pcPortSric`, port 0x76), else asserts at LiveViewService.cpp:3208. Aperture drive ack: FUN_4057FB8C raises 0xD000202C bit 7 (port 0x7e) and waits (no timeout, 1 ms polls) for high then low (0x4057FBE8-0x4057FC18). Only a rise arms the ack, so `k1hle` drops bit 7 with the shutter-close / mirror-down events it posts in place of the drive-task branches that would |
| 0x2C030020 / 0x2C030024 (HDMAC1 ch1/ch2) + 0x2C090041 (MFS ch4 SCR), GIC 0x98 | PPU link: a CONFA write with EB (bit 31) arms ch1. When ch4 SCR gets TXE\|RXE (bits 0/1) while EB is still set, CONFA[15:0]+1 reply bytes go to ch1's DADD (+0xC) (the register file's, see the PPU in the device list above), ch1's DADD and ch2's SADD (+0x18) advance by that count, EB clears on ch1 and ch2, CONFB SS (bits 18:16) = 5 and GIC 0x98 rises; a CONFB write sets the IRQ to SS != 0 | FUN_405CD318 arms RX, TX, CS, marks the entry in flight (status 4), then FUN_405D8410 sets SCR \|= 3 (0x405D8418); completing earlier left the entry stuck and gave `PPU_*_REG TIMEOUT` (1 s each). B table 0x41011880[0x98] = 0x40219F54 -> FUN_405CD77C (SS = 5 -> status 8 -> 0x1200001 to the waiter FUN_4051A43C). High ISO adds no PPU command (K-1 II ISO 400 vs 6400: only the gain payload differs); the high-ISO NR runs on-chip (IO_ELA, SPR) |
| 0x2004002C / 0x20040030 (PRO VHDINTENB / VHDINTFLG), 0x20061080 / 0x20061084 (B2Y YINTE / YINTF), 0x20060004 (B2YFLAG), GIC 0x41 / 0x51 | Mock sensor frame clock, started by the first write to any of the four: while ENB & 0x1111, VD sets VHDINTFLG \|= 0x1111, and 5 ms later the frame end sets YINTF \|= 0x80 (and the IZA LV interrupts, next row); then 62 ms to the next VD. At a VD with ENB = 0 the timer stops; setting ENB again resumes it on the same 67 ms grid. Flags are W1C; IRQ 0x41 = VHDINTFLG & ENB & 0x1111, IRQ 0x51 = YINTF & YINTE & 0xFEF1. B2YFLAG[3:0] reads 0 from the frame end to the next VD if YRTRG 0x20061100 bit 0 is set, else 0xF (see [Performance](#performance): with B2Y busy from VD to frame end, each LV pass took two frames) | Event 0x80000001 (listener FUN_405A8B2C takes any bit; CaptureBayer FUN_40384604 needs bit 4), YW end -> LV flag 0x8000000 and busy poll in FUN_405A877C. The GUI waits for 8 frames of FUN_405B8BD8 before the first Vram flip (FUN_405A9BC4 -> FUN_4066CC68) |
| 0x20044900 + n·0x100 (PRO PWCHn, n 0-6), 0x20040704/0x20040708 and +0x100 (OBD0/1 ENB/FLG), 0x20040018 / 0x2004001C (summaries), 0x20061100 (B2Y YRTRG), GIC 0x40 / 0x51 | Capture units: a TRG write with low bits 01 latches a start; 100 ms later (one-shot timer) each started PWCHn sets INTFLG +0x14 bit 0, each OBD with ENB bit 0 sets FLG bit 0, and a started B2Y sets YINTF \|= 1 \| (YWCTL 0x20061204 & 7) << 4 \| 0x80. Flags are W1C; summaries 0x2004001C = 0x40 << n per PWCH flag, 0x20040018 = 0x10 / 0x20 for OBD0 / OBD1. IRQ 0x40 = any (PWCH flag & INTENB +0x10 & 0x111) or (OBD flag & ENB). A PWCHn (n 0-5) whose TRG still reads xx01 after its end ends again at every VD frame end (free-running, as PWCH6 in LV; the K-1 II's AE-sensor frames on PWCH0/1) | ISR FUN_4060EF60. CaptureBayer readout waits for 0x201 at lr 0x40385530 (OBD0 event 0x80000007 + PWCH0 0x80000013); ProPipeService FUN_402A300C waits for PWCH6 (0x80000019, lr 0x402A3220); ColorProcessPipe FUN_4029DAC4 waits for 0xC000 at lr 0x4029E4DC. The PWCH6 pass writes VHDINTENB = 0 right after its start, so the ends do not wait for a VD; 100 ms keeps the readout end after its VD and after the PPU OB read (see Capture). One timer serves all units. Without `sensor-raw` a unit started while it is pending ends with the pending ones (the old behaviour, kept so runs stay identical). With `sensor-raw` each unit has its own 100 ms end. That join let a readout end early or a B2Y end before its PRCH0 start, and a shutter 60-150 ms (guest) after leaving the Custom Image screen crashed CaptureBayerService (Data Abort, then pcReadOutBayerConfig/Param/ProConfig null at CaptureBayerService.cpp:2792-2794) in 3 of 28 runs. INF: host develops stop the guest clock while keys queue, so the shutter lands right after a strip's end, in the next strip's window. After the change there were 0 crashes in 16 such runs, but the mechanism is not proven. `ponytail:` per-unit deadlines in both modes would be cleaner |
| 0x20062100 / 0x20062104 / 0x20062110 (IO_ELA ELAINTE / ELAINTF / ELATRG), 0x200A0004 / 0x200A0008 / 0x200A000C (SPR SPRTRG / SPRICE / SPRICF), GIC 0x43 / 0x4F | High-ISO NR engines: a TRG write with bit 0 set starts a 100 ms one-shot (each engine its own); at its end ELAINTF \|= 0x02 / SPRICF \|= 1. Flags are W1C; IRQ 0x43 = ELAINTF & ELAINTE & 0x32, 0x4F = SPRICF & SPRICE & 1. Nothing is computed (`ponytail:` no denoise). KP: the same engines, registers and IRQs (static, see [KP high-ISO NR](#kp-high-iso-nr)) | ELA: FUN_403017D4 (start lr 0x40301FAC), wait in FUN_402AB064, ISR FUN_4060EE74 (event 0x80000031). SPR: FUN_402AA0E8 (start lr 0x402AA194), ISR FUN_4060E8C8 (0x80000030). Both waits have no timeout; without the model every K-1 II still at ISO 3200 and up hung (Capture (K-1 II)). Neither starts at ISO 100-1600, so those runs are unchanged. ELAINTF bit 0x02 is a guess (the ISR passes 0x02, 0x10 or 0x20) |
| 0x20044000-0x20044070 (AE/AWB unit), 0x20044F04 / 0x20044F1C (PWCH6 source / PWSA) | At the PWCH6 end, and at each LV VD while PWCH6 TRG bit 0 is set (then INTFLG bit 0), the block statistics are written to PWSA from memory (PRCH0/1) or the sensor scene; see AE/AWB statistics | LV AE/AWB and the still's AWB (FUN_403c2884, KP FUN_4057e72c); MakerNote 0x0405 |
| 0x20045600 / 0x20045700 (PRCH0/1 TRG, PRSA +0x1C, PRLSIZE +0x20, PRVSIZE +0x24, PRHSIZE +0x28), 0x20045018 (read unit 0 M2PBSFT), 0x20041A04 (PZSFTA2), B2Y 0x20061094 (DINSEL), 0x20061104 (YRIMGSEL), 0x20061138-0x20061144 (PDIHSTA/PDIVSTA/PDIHSIZ/PDIVSIZ), 0x2006004C-0x20060058 (WBGARR/WBGAGR/WBLV), 0x20060080 / 0x200600A0-B0 (CCCTL / CC1-5), 0x20060810 (TCYC), 0x20060840-50 (YC1-5), 0x20061204-0x2006120C (YWCTL / YW0MD / YW1MD), 0x20061240/50/80/84 (YW0 Y, C, pitches), 0x200612C0/D0, 0x20061300/04 (YW1), 0x20061358/5C (YW1HRSZ/VRSZ), 0x20061368 (YW1TRMH), 0x200613A0 (YW0HTRM), table RAM 0x24120800 (tone), 0x24123500/3600/3700 (gamma) | With `sensor-raw` only: a PRCH0 start latches; at a B2Y end with a copied frame, DINSEL bit 0 and the latch, the board develops the strip into YW0/YW1 (see Capture: Development). Without them the YW1 scene stand-in stays | FACT (MMIO logs and register snapshots of K-1 II stills, and a KP still): the addresses and values, PRCH pitch = PRLSIZE / 2 = PRCH1 - PRCH0, the window = the DNG crop (K-1 II) / where the camera's JPEG lies in the raw (KP), the KP not writing YW1TRMH, WB halves (Tungsten raises WBGARR [26:16]), CC/YC packing (12/9-bit signed, low half first; every CC row sums to 256, YC = BT.601 full range), YW0 strip 2 skip 64 / YW1 start 3, the tone table changing with Shadow Correction, the firmware waiting for YW done before the next strip (FUN_4029DAC4), YRIMGSEL [17:16] from cfg+8 0/1/2/3 -> 0/2/3/1 (FUN_4027E6A0). INF: M2PBSFT = a right shift, PZSFTA2 = an added black offset, 256 = gain 1.0, CC is RGB -> RGB, the tone index (Y >> 2) and place (before the gamma), the gamma channel order and index (x >> 4), +128 on chroma, YW1 ratios in 1/1024 and its 480 lines, window (0,0) = output (0,0); 4:2:2 for YW0MD/YW1MD [10:8] = 5 |
| 0x20044904 / 0x2004491C / 0x20044920 and +0x100 (PWCH0/1 PWS / PWSA / PWLSIZE), 0x20044150 / 0x20044158 / 0x2004415C and +0x100 (trim units 0/1 PTRMVS / PTRMVW / PTRMHW), 0x200E0044-0x200E0060 (RAW codec HSIZE, VSIZE, MSA, MDA, DEFINIT, CLMT, CCNT) | With `sensor-raw`: a PWCH0/1 start copies its rows of the file (every k-th from PTRMVS mod k, k = PWLSIZE / (2 x PTRMHW)) to PWSA, PTRMVW lines of PTRMHW u16 at pitch PWLSIZE, when the k-line frame is the file's size; an encode start (RCTL1 bit 10 = 0) compresses HSIZE x VSIZE u16 from MSA to MDA, PEF or lossless-JPEG style by RCTL1 bits 7:6 (both set = DNG), seeded with DEFINIT, cut at CLMT, length to CCNT bits [28:0] | Readout: MMIO logs of a K-1 II and a KP still (FACT); PWS = trim unit and the line interleave (INF; the KP's DNG strip and both bodies' dcraw round trips are exact). CCNT: FUN_40285BD0 via FUN_403000AC (FACT). Predictors: dcraw's PEF and DNG decoders, and the byte-identical DNG strip (FACT for this frame); the meaning of each of bits 7 and 6 (INF) |
| 0x20080260-0x20080268 (IZA port 1), LV job | An IZA start with IZACTL1 bit 15 set (the LV job; set from the job's first parameter byte by FUN_40636740, never by playback) skips the playback jobs and writes the picture as NV12 to port 1 (Y +0x264 pitch +0x250, CbCr +0x268 pitch +0x254, size +0x260): the `sensor-raw` frame (K-1 II 7392x4950, KP 6112x4060, or the board's colour bars) developed with the B2Y registers 0x2006004C-58, 0x20060080, 0x200600A0-B0, 0x20060810, 0x20060840-50 and the tables at 0x24120800 / 0x24123500 (Live view development). At each frame end while IZACTL1 bit 0 is set, INTIZ1 \|= INTEN1 & 0x44 and INTIZ0 \|= 1. | Port 1 of the LV job is the Vram the firmware flips right after the start (0x200C4210 at lr 0x4056C718; 0xA0F01000 / 0xA0B04C00 / 0xA12FD400), so its own OSD stays on top. Dynamic: LV starts are IZACTL1 = 0x48005, playback's 0x40005, both at lr 0x403037A8. PRO, B2Y and YW buffers stay garbage |
| 0x24140400 bit 8 | reads 0 | AHIP reset done; LV start spins on it |
| 0x2C020010 + 0x10·n (HDMAC0 ch n CONFA / CONFB / SRC / DST), GIC 0x8F + n | A channel started (CONFA EB) with IS 0x10-0x15 (the AudioMacro's record / play requests) ends after its bytes at 48 kHz, 2 x 16 bit (record at half that rate, the board's 15 frames a second, see [Movie](#movie)): record buffers get silence, SS = 5, EB clears, the addresses advance, the IRQ rises with CI; a CONFB write sets it to SS != 0 | Movie live view keeps a record buffer in flight; recording starts only after a stop has seen its buffer end (see [Movie](#movie)) |
| 0x24140000 AHIP | status +0x418 / enable +0x410 / clear +0x414 on GIC 0x50; a capture (+0x200 bit 0) ends at the next LV frame with the LV picture's Y (box filter) and three histograms at [+0x448]; the search (+0x010) ends 2 ms after its start with the candidates at [+0x470] (the firmware's frontal classifier run over the captured Y, or the `scene-faces`), count +0x58 (+0x5C reads 0); the block search (+0x100) 2 ms after its start with nothing found | Live-view face detection ([Face detection (AHIP)](#face-detection-ahip)) |
| 0x1F000000-0x1F00000F (board mock, no firmware access) | Mechanism mailbox `k1hle` writes: +0 still shutter time (us), +4 still f-number x 100, +8 the LV AE's lens f-number x 100; 0 = none. With `sensor-raw` they scale the still readout and the LV picture (see [Exposure](#exposure)) | k1hle job 7: CaptureBayer recipe Tv/Av, LV AE cfg +0x88 / +0x84 |
| K-1 II: 0xD000203C bit 7, 0xD0002028 bits 2-3 (GPIO); KP: 0xD0005000 bit 30, 0xD0005004.., 0xD0005018 (SPI unit) | The image sensor's register link (body data `PentaxCis`): K-1 II bit-banged frames `02 reg val` (CE low, data LSB first on CLK rising), KP SPI frames `81 regHi regLo val` (count write starts it) land in a 4 KB register file. With `sensor-raw` its shutter, frames and gain registers scale the LV picture, the LV statistics and the still readout (see [Exposure](#exposure)) | K-1 II FUN_405024f0 -> FUN_4046a030; KP FUN_40606bac -> FUN_409fa850; traced in expo/exp |
| 0x2008092C (IZA Monitor slot 9 list), 0x24110000-0x24110BFF (MPI histogram RAM A/B/C) | At an IZA start with the Monitor loaded, each histogram enabled in list word 1 (bits 0/4/8) gets 256 u32 counts of the Y bytes of write port 1 (see [Histograms](#histograms)) | LV histogram: FUN_402e17a8 copies RAM A at 0x402E1F18 (expo/hist) |
| 0x36000000 (card host), GIC 0x60 | QEMU `sysbus-sdhci` (spec v2 defaults; ADMA2 descriptor addresses byte-exact, see SD card) with an `sd-card` from `-drive if=sd,index=0`, and on the K-1 II slot 2's from `index=1` behind the GPIO 0xD0002028 bus switch (see SD card); card-present and write-protect in PRNSTS come from QEMU's card model. The sub-MCU's SD1/SD2 detect/write-protect bits (row above) follow the drives | MediaDriverFactory FUN_4035F7B4 (host at 0x36000000, IRQ attach 0x60); CpuInformation FUN_40253E7C forwards CpuSwitch ids 10/11 (byte 1 bits 4/5) and 12/13 (bits 6/7) as card 0xE2/0xE3 detect (`!bit`) and write-protect (`bit`; with bit 5 set the card showed a key icon and 0 shots) |
| 0x37000000 | QEMU `sysbus-sdhci`, no card, IRQ not wired | WLAN SDIO (likely) |


The LCD scan-out is described under [Rear LCD](#rear-lcd).

**Adding a stub.** For a polled bit or a constant, add `{addr, keep, set, "why + PC"}` to `pentax_ovr[]` ([`machine.c`](https://github.com/hcarvalhoalves/qemu/blob/pentax/hw/arm/pentax/machine.c)). The read returns `(stored & keep) | set`, so `keep=0` gives a constant. Registers that clear themselves or derive from others are special-cased in `pentax_win_read`. A real device is a small MMIO region on top of the window, raising its interrupt with `qemu_set_irq(pentax_irq(GIC_ID), level)`. GIC IDs come from the firmware's static handler tables: B at file offset 0x1011880 (VA 0x41011880, loaded to 0x41211880) and A at VA 0x40180728.

### Debugging

- **Exceptions and IRQs:** `D="-d int,guest_errors"` logs SVCs, IRQs and aborts with return PCs. Use `-trace gic_acknowledge_irq` / `-trace gic_enable_irq` for interrupt traffic. Do not use HMP `xp` on GIC addresses; it hangs.
- **Every device access:** `D="-d unimp,guest_errors"` logs `k1ii: rd/wr addr = value lr=...`. In leaf memcpy routines `lr` can be data rather than a return address.
- **SIGTERM:** QEMU used to ignore SIGTERM (so `timeout` could not stop it) once the board's first JPEG decode failed: libjpeg's error exit `longjmp`ed, and on macOS `setjmp`/`longjmp` save and restore the signal mask with `sigprocmask`, which from a vCPU thread (all signals blocked) blocked SIGTERM for the whole process. The board now uses `sigsetjmp(jb, 0)` / `siglongjmp`, and both models exit on SIGTERM.
- **gdb stub:** `prime-iv/emulator/run.sh 600 -s -S`, then `lldb` → `gdb-remote 1234` (gdb is not installed here; not tried yet). Function names and addresses correspond to the Ghidra analysis (load the image as ARM:LE:32:v7 at 0x40000000).
- **Trace plugin** ([`contrib/plugins/k1iitrace.c`](https://github.com/hcarvalhoalves/qemu/blob/pentax/contrib/plugins/k1iitrace.c)). Build it in the QEMU build dir:
  ```sh
  ninja contrib/plugins/libk1iitrace.dylib
  prime-iv/emulator/run.sh 60 -plugin qemu/build/contrib/plugins/libk1iitrace.dylib,pc=0x4067b248 -d plugin
  ```
  - `pc=ADDR` logs cpu, r0-r3, sp, lr and cpsr each time ADDR executes. Useful PCs:
    - task starts: 0x4067B248 (B; r0 = object, r1 = Run) and 0x400DBDD4 (A);
    - fatal hooks: 0x4041C778, 0x400D8258, 0x4049D6A8.
  - `lr0=ADDR` logs only when lr == 0 or the T bit is set at ADDR.
  - `ring=ADDR` dumps that vCPU's last 256 translation-block PCs when ADDR runs. `ring=0x0100700C`, A's prefetch-abort vector, is how the FBYTE overflow was found.
  - `wlo=A,whi=B,wcpu=N[,wzero=1]` logs stores by vCPU N into [A,B): the first store per PC, or every store of zero.

### Capturing what the firmware programs into the imaging pipeline

`MMIOLOG=$PWD/mmio.txt prime-iv/emulator/run.sh 60` adds `-M pentax-k1ii,mmio-log=FILE` (`pentax-kp` with `MODEL=kp`). Every write to 0x20000000-0x27FFFFFF and 0xD0000000-0xD00FFFFF is logged as `cpu addr size value lr`, except GPIO 0xD0002xxx (about 40k writes/s). Register names for those addresses are in [`prime-iv/firmware/notes/pipeline_regs.txt`](../firmware/notes/pipeline_regs.txt) and [`prime-iv/firmware/notes/mmio_regnames.txt`](../firmware/notes/mmio_regnames.txt).

- **Boot writes about 27k lines.** They include 1,280 writes to the B2Y gamma RAM at 0x24122400-0x241238FF (a monotonic 8-bit curve at 0x24123500), the 0x24120000-0x24125FFF tables, and the YC control at 0x20060800.
- **The Custom Image colour matrix (CC1-CC5, 0x200600A0-0x200600B0), white balance and per-shot tone writes are not in the boot log.** They happen only in ColorProcess `UpdateParameter`, i.e. during live view or capture. Both are now reached, and MMIO logs of LV sessions and stills show these writes (see [Live view development](#live-view-development) and Development in [Capture (shutter)](#capture-shutter)); to study those functions alone (e.g. the tone-curve builder `FUN_402320FC`), drive them under Unicorn.


### Performance

Firmware time now runs at 0.98-0.995 of wall time in every state on both bodies; before it was 0.67-0.79 (0.47-0.50 in live view with `sensor-raw`). Measured with `-display none`, 10 s windows, firmware ms per wall ms from the 1 ms tick count, base and new build side by side (host arm64, 8 cores, load 3-4.5):

| State | K-1 II before | K-1 II now | KP before | KP now |
|---|---|---|---|---|
| Status screen | 0.705 | 0.995 | 0.689 | 0.995 |
| Menu | 0.688 | 0.995 | 0.688 | 0.994 |
| LV, scene | 0.679, 7.2 LV passes/s | 0.984, 15/s | 0.682, 7.5/s | 0.985, 15/s |
| LV, `sensor-raw` | 0.485, frame clock 10/s | 0.975, 15/s | 0.498, 11/s | 0.98, 15/s |
| Shot, scene: Space to last card write | 3.6 s (2.1 s of it the card write) | 1.8 s (0.4 s) | 2.3 s (1.3 s) | 1.3 s (0.4 s) |
| Shot, `sensor-raw` | 6.4 s (3.6 s) | 2.9 s (0.8 s) | 3.2 s (1.5 s) | 1.5 s (0.4 s) |

Image B's host CPU in live view went from about 61-73% to about 30%.

**Where the time went, and what was done** (profiles: `sample`, per-thread CPU, a TB/MMIO profiling plugin):

1. **Lost ticks (everywhere).** QEMU on macOS has no `ppoll`, so the main loop slept with `g_poll` in whole milliseconds, and the kernel's timer coalescing added about 0.5 ms more: a 1 ms wait returned after 1.5 ms. The firmware's 1 ms tick (the MPCore watchdog, GIC 30) then fired back to back and merged, so the firmware saw 650-790 ticks a second, with both CPUs idle in WFI. Fix ([`util/qemu-timer.c`](https://github.com/hcarvalhoalves/qemu/blob/pentax/util/qemu-timer.c), `qemu_poll_ns`, Darwin only): wait on the same fds with a fresh kqueue whose timer is `NOTE_NSECONDS | NOTE_CRITICAL` (no leeway), then let `g_poll` fill in the results; fall back to `g_poll` if kqueue cannot watch an fd. The main thread costs 3-6% of a core instead of 1-3%.
2. **Two frames per LV pass (both bodies).** The LV loop (K-1 II FUN_405B8BD8) wakes on the VD, spins (FUN_405AA384) until B2Y is idle, takes the frame end, spins until B2Y runs again, then clears the VD event and sleeps on it. The board had B2Y busy from the VD to the frame end, so the second spin ended only at the next VD, the loop cleared that VD's event and slept a whole frame more: 7 passes a second and a `FRAME DROP 1 2` (KP `Frame Drop by Process 1 2`) every pass. Now B2YFLAG reads busy from the frame end to the next VD ([`sensor.c`](https://github.com/hcarvalhoalves/qemu/blob/pentax/hw/arm/pentax/sensor.c), `pentax_vd_tick`): 15 passes a second, B sleeps most of each frame, no drop lines after LV start. Busy starting 1 ms before the VD instead made the loop spin without sleeping, and LV exit stopped working.
3. **`sensor-raw` LV development.** Each LV frame re-averaged the 73 MB raw (`pentax_raw_cell`) and developed every pixel with the guest clock stopped: about 30% of wall time. The per-cell raw means are now computed once per grid size (they depend only on the raw), and the developed frame is kept and reused while the picture size, the B2Y registers and tables, the exposure factor and the WB gains and clips are unchanged. A check build that also developed every reused frame found 0 differences in 542 (K-1 II) and 484 (KP) reused frames.
4. **SD card writes.** Upstream `sd.c` called `blk_is_inserted()` (a coroutine round trip) for every byte; now once per block ([`hw/sd/sd.c`](https://github.com/hcarvalhoalves/qemu/blob/pentax/hw/sd/sd.c), reads too). Card writes 4-5x faster.
5. **Still development** (`pentax_develop`, `sensor-raw` stills and WB / Custom Image re-runs): the demosaic and B2Y pass is split by rows over the host's cores (up to 8), joined before returning. The JPEG is byte-identical apart from the Exif date.

Behaviour checks, all passing: K-1 II `reg.sh` (status, playback, menu, LV-exit screens byte-identical to the reference; LV and capture `pbcheck` OK), KP `cap.sh` from the status screen and from LV, `rawcap.sh` (PEF and DNG raw strips byte-identical, DNG strip identical to the camera's), `lvm.sh` (LV WB and Custom Image), 8 guest-timed `sensor-raw` LV sessions on the final build (0 frozen; 20 over all the builds). What differs is timing only: the capture review comes up earlier, JPEG Exif times are 2 s later (firmware time now runs at real speed), the KP LV AWB B/R is 0.90 instead of 0.89, and transient OSD elements (exposure bar) are caught at different moments.

**Under the default clock (`ICOUNT=on`)** the table above (measured with `ICOUNT=off`) is not the limit any more: both cores run in turns on one host thread, so what costs host time is that thread. F, K-1 II through the launcher, no DNG, `sample` 8 s per state, a guest profile plugin for the instruction counts: the thread is busy about 85-95% of a core on the status screen and in LV; the guest executes about 48 M instructions a second (image A 32-34 M, B 13-16 M), so both cores are idle most of the virtual time and A does not spin flat out. A's instructions are its Main-Perform pass (FUN_400D895C, a byte copy out of the settings tables, 25-28%; the getters FUN_400976B4/400972C0/400961D0/400969FC, 30-40%). The thread's own time: 15-19% the generated code, 14-18% `helper_lookup_tb_ptr` (A's getters return through `bx lr` / `pop {pc}`, which TCG does not chain), 5% `write` and 5-13% BQL waits (each virtual-clock deadline, about 10k a second with the 100 us quantum, notifies the main loop), 3-4% each W^X toggling and stores to pages that hold code; MMIO and `cpu_io_recompile` about 1%.
- So lock-free timer-block and B2YFLAG reads (`memory_region_enable_lockless_io`) would buy nothing under icount (one vCPU thread; the BQL waits are the main loop's), and are left for `ICOUNT=off`. A's pass is the firmware's design (its cost is TCG's per-call overhead; HLE of a byte copy called per setting would cost more in plugin callbacks than it saves).
- **Face search (done):** in LV the AHIP search (`pentax_fd_scan`, [`sensor.c`](https://github.com/hcarvalhoalves/qemu/blob/pentax/hw/arm/pentax/sensor.c)) took about 19% of the vCPU thread on the K-1 II. Its window rows are now split over the host's cores (up to 8) in scan order and joined in that order, so the candidates are the same list (F: a check build ran both over 880 scans of a K-1 II LV session, 3645 candidates, no difference); the thread now waits about 6-7% for the join.

**What is left** (each small now, or a behaviour change):
- JPEG encode on the host (K-1 II about 0.6-0.95 s per shot, clock stopped; libjpeg-turbo 3.1, one thread) and the per-512 B synchronous card write (about half of the remaining card time). Under icount neither costs firmware time (the encode stops the clock; a blocked vCPU thread executes no instructions), only wall time.
- The main-loop notification per virtual-clock deadline (`icount_notify_aio_contexts`, 5% `write` plus BQL hand-offs): a longer quantum (`PENTAX_QUANTUM_NS`) would cut it but changes how finely the cores interleave.
- Lock-free timer-block and B2YFLAG reads, for `ICOUNT=off` only (see above).
- B's console `putc` spins on the UART's 2 us transmit timer (3-5% of B in LV before the drop lines went away).
- Not worth doing: the `k1hle` plugin (PC-filtered at translate time, about 0.1% of samples), device-window dispatch and logging checks (under 2%), the PMU.
- A Cocoa display window (as `launch.sh` runs it) was not profiled.

### Open problems (common)

Most important first; body-specific ones are in [Open problems (K-1 II)](#open-problems-k-1-ii) and [Open problems (KP)](#open-problems-kp).

- **After a capture.**
   - The review and the JPEG are the board's model of the firmware's development, about 0.5 EV darker than the camera's own on the K-1 II and about 1.5-2 EV on the KP (see Capture and the KP section); no sharpness, NR or chroma-suppress stages (their controls are on the `develop` log line: `EE` the two edge units 0x20060900/0x20060980, `CLPF` the colour LPF 0x20060BA0; see [ARCHITECTURE.md 4b](../firmware/ARCHITECTURE.md#4b-development-of-a-still-pro-read-and-b2y-k-1-ii)); the AE/AWB statistics are the hardware's (see AE/AWB statistics), but the still's exposure does not come from them; the same frame, scaled by the still's ISO, Tv and Av; Tv and Av reach no modelled bus and come from `k1hle`'s report (see [Exposure](#exposure)). The thumbnail takes a thin pad band. The APP7 preview is encoded at the lowest quality (also without raw). On the K-1 II, `k1hle` replays only port 0x7e of the skipped shutter-close / mirror-down branches (not their Mtos/Stom handshake or state +0x12C). Drive-task flag 0x40000 also clears bit 7 and then waits for the 0x96 pulse (static), so it would hang on the board's edge-armed ack; when it runs is unknown.
   - **What is HLE or missing in a shot.** DspState is HLE on the KP (see Capture); AF is not modelled; AE and AWB run on the board's statistics (see AE/AWB statistics); the JPEG is encoded from the guest's development of the raw frame (a DNG's or the colour bars). RAW capture works (PEF and DNG, verified by a dcraw round trip on both bodies), with developed previews. The K-1 II also needs the release gate, mirror and exposure HLE (see [Open problems (K-1 II)](#open-problems-k-1-ii)).
   - **Live view AE** settles: the `sensor-raw` frame follows the shutter and gain the firmware writes over the CIS link (see [Exposure](#exposure)). The aperture is the one the firmware believes it drove (`k1hle` reports it; no lens). Movie LV's exposure uses its own readout mode's timing, and the sensor's registers apply one frame late ([Exposure](#exposure)). Not modelled: the frames field in long exposures; the LV frame rate (the VD is 67 ms in every mode).
1. **SRIC (SAMBA-Z shake-reduction IC).** Its firmware (`A:\kb597s.bin` on the K-1 II, `A:\KB581s.bin` on the KP) is in the update package (served by `k1hle`). On the K-1 II the board models the SRIC (see [SRIC (K-1 II)](#sric-k-1-ii)): the boot, its upload checksums and the handshake succeed on their own, and the communication frames get idle replies; it reports no shake data and no information record, and does not move the sensor. On the KP the plugin still forces the result OK (the model is not wired to the KP's pins), and the board holds sensor-ready high on both.
2. **NAND contents.** `nand-image=` now gives the Denali controller a chip (see NAND). With
   [`prime-iv/emulator/mknand.py`](mknand.py)'s image, partition 0 ("drive J": user data, camera log, WiFi, adjust
   items, trial info) reads back and `E000` is gone; B: and E: (partitions 2 and 3) are FAT drives
   holding the update package's B/ and E/ files, so the camera-log, WiFi and adjust backup files read
   (see NAND). Still missing: the other 73 factory adjust records, and the E: backup files, are blank
   (the package's unadjusted templates; a camera's own are not used), and the firmware uses its built-in values for them
   (defect maps, black level, AE-sensor and AF calibration, gains: see "What the adjust data covers"); writes go back to the image file at once (see NAND); the camera writes its settings when it is switched off (Q).
3. **PPU (accelerator chip)** over MFS ch4 SPI plus HDMAC 0x2C030000: a register file (writes read back, no side effects; no timeouts); the 0xDA handshake interrupt (EXIU ch 30) is pulsed only at the KP's LV frame ends. On the K-1 II the PPU driver (FUN_405CCE80) and CapturePreProcesserService (FUN_40381E2C, event 0x5025001) listen on it, but no run has shown a request or a wait that needs it (no `PPU_*_REG TIMEOUT`). It carries the sensor input (LVDS/MIPI); the picture is injected after it.
4. **Other peripherals:** the M100 AF sensor (reported absent, so MF only; `af=1` models its link, readout and the AF motor; AF-S and AF-C focus, focus priority and the AF beep work, see [Autofocus](#autofocus-af1-in-progress)), the lens (an A lens; `af=1` gives a K-AF lens ROM), GPS (see below).
   <a id="gps"></a>**GPS (K-1 II).** The built-in GPS is behind the body sub-MCU; image B reads it as CpuInformation replies (static analysis, B's CpuInfoService FUN_4032BB18 slots and the request table 0x40A52DBC):
   - 0x5E (39 bytes) is the built-in GPS information: B's BuiltInGpsInformationService (FUN_403AA6EC, notify 0xA0006) ignores it unless byte 0 is 0, and keeps bytes 3-6 (latitude) and 7-10 (longitude), each bit 31 = sign and a 31-bit magnitude, and byte 2 (status: bits 7-6 and 5-0); the field table is 0x40A52648, and ImageHistoryWriter (FUN_404D1EC0) reads latitude as fields 1 and 0, longitude as 4 and 3. Units and status codes are not decoded.
   - 0x5F (26 bytes) is a GPS log record: a u16 index (0xFFFF = end of log) and 24 bytes, into BuiltInGpsManagementService's 8000-entry log (FUN_40247918, notify 0xA0007).
   - 0x7E (5 bytes) is the return of B's GpsControl instruction 0x7E (CpuInstructionService FUN_402DC10C: 4 argument bytes; sub-command 0 sets power 0/1/2, 2 and 7 read 4 bytes, 5 reads 2; B waits 2 s, then logs `GpsControl error!`).
   - The board answers all three with zeros (no fix, empty log), and B logs nothing about GPS at boot. Image A forwards GPS data to B as data id 0x0C GpsInfo (a 0xA0-byte buffer) and B sends 0x2E BuiltInGps to A.
5. <a id="sub-mcu-commands"></a>**Sub-MCU commands** (static analysis of B's CpuCom tables, checked in one run each): B's RX length table for its own commands (0x40A52A7A; KP 0x40AA80CA) gives 0x01, 0x05 and 0x06 a reply of length 0, an empty frame of the same command; the TX table (0x40A52AC6; KP 0x40AA811E) gives B's lengths: 0x01 8 bytes (DspStateToCpuService), 0x02 2 (DspCpuControlInformationService), 0x04 6, 0x05 5, 0x06 64 (CpuSilcdControlInformationService, likely the top LCD; five 13-byte segments), 0x07 2 (aperture). B has RX handlers for 0x01, 0x05 and 0x06 (its dispatch table at 0x4124DB18 read at run time). Such a frame from the MCU is a request, not an ack: B's handler re-sends its data (0x06 traced: FUN_40259D94 -> FUN_403AD3D0 offers the frame to its listeners, else sends the 64-byte buffer again). A board that answered each with that empty frame (fork 5c48bbb09e) made B re-send all three at every 130 ms CpuComm slot; in LV 0x06's five segments filled the slot, each aperture command (0x07) waited about 1 s and a K-1 II LV still never started. The board answers none of them: B sends 0x01 at a state change, 0x05 once and 0x06 eight times in a boot plus LV (F, keys= script). Byte-mode CpuCom (block size 1) is not modelled: B's only mode setter (FUN_4025A440, from the CpuCommS task FUN_403AB93C) selects 16-byte blocks before the handshake. The 0x06 content is not decoded (open in [TODO](../../TODO.md)).
6. **Playback and SD card:** the IZA model only knows the four jobs playback uses (AFFINE, fill, nearest-neighbour resize, YCbCr to RGB). The AFFINE pass follows the whole matrix, so 180°, flips and free angles are done as programmed (180° checked on the KP; flips and free angles not seen). The JPEG codec has no decode-time scaling, and B never asks for any (see the JPEG codec row). Right/Left were tried with one DNG and one captured JPEG on the card; deletion and zoom are untested. The Y and RGB histogram views are modelled (XCH mode 3 and the IZA Csc0 job, see [Histograms](#histograms)). Slot 2 is not modelled: the board has one card host and no `SdBusSwitch` model, so SD2 detect stays high. Card writes work (the capture's FAT write is clean under `fsck_msdos -n`).

## PENTAX K-1 Mark II 2.51

`-M pentax-k1ii`, `MODEL=k1` (the default), `k1hle` `model=k1` (the default). Firmware update file `k1II_v251/fwdc240b.bin`, flat image `k1ii_plain.bin` (32 MB, VA 0x40000000); see Run.

### Status (K-1 II)

| Goal | Status | Evidence |
|---|---|---|
| Core 0 reaches `main` and starts REALOS | done | Console output in [Boot (K-1 II)](#boot-k-1-ii); the TB coverage map reaches 6,356 Ghidra functions in image B |
| Tick fires, tasks are scheduled | done | IRQ 30 (private watchdog) about 790/s on each CPU; the console shows tasks Main_DC, CpuCommS, AeSenSer, CaptureB, ComCtlSv, Schedule, Shell, CardCont, AudioSer, GuiApp, SwitchSe, GpsContr (B) and Main_CC, CCMain (A) |
| Core 1 released, image A runs its RTOS | done | `[CP] ... MAIN TASK.`; IPCU interrupts on IDs 48 and 50 acknowledged about 1,900 times each in 40 s |
| Console captured | done | UART ch5 modelled, polled putc 0x4020155A (B) and FUN_400E81DA (A) |
| Run without crashing | done | No aborts in 65 s with `-d int,guest_errors`; no `TriggerShutDown` in 180 s (firmware time >= 60 s) |
| Body sub-MCU link | done (start-up info) | `cpu handshake result : 0`, `power monitor : sw0`. CpuInformation 0x58/0x4E/0x41 are delivered at about 150 ms (FUN_4032C4DC), and SwitchInfo bytes 12-15 read `ff fe 00 00` |
| NAND | fail-fast stand-in without `nand-image`; a chip with it | Without an image: `FileSystem is started` at about 150 ms (was 14 s), every operation ends in TIME_OUT, so the drives are empty. With `nand-image=` the drive J items read back, `E000` is gone and settings are saved (see [NAND](#nand-nand-image) and [E000 (K-1 II)](#e000-k-1-ii)) |
| Startup mode | Normal with `k1hle`, DspOnly without | Without the NAND's A: drive and the plugin, `SAMBA-Z BOOT NG`, `StartupMode : DspOnly`. With them, A: holds the update package's files, the SRIC boots on the board's model (see [SRIC (K-1 II)](#sric-k-1-ii)) and B prints `StartupMode : Normal`, `New Mode Id 281`, `New Mode Id 1` at about 0.37 s (1.4 s before the PPU link) |
| Rear LCD | done (status screen, menus) | OSD0 + OSD1 composited into a 720x480 QEMU console; the status panel frame and the `E000` warning appear (see [Boot (K-1 II)](#boot-k-1-ii)) |
| Body buttons | done (host keyboard) | See [Buttons (K-1 II)](#buttons-k-1-ii). Every mapped key changes A's key bitmap, and several change the screen at the status screen |
| Menus | done (text, icons, background) | MENU draws the menu, Down/Right move the highlight and enter sub-menus (see [Buttons (K-1 II)](#buttons-k-1-ii)). The JPEG codec model completes the menu background's AnalyzeMarker and decodes `A:\Jpeg\Menu.jpg`, so `JpegCodecService.cpp:201` no longer fires and the draw dispatcher FUN_40617FE4 keeps running (270 hits before MENU, 977 after five keys). The grey gradient shows through the OSDs: an empty area reads 65 where `Menu.jpg` decodes to 67 in Pillow (limited range would give about 58) |
| SD card | done (mount, slot 1) | `-drive if=sd` card initialised over SDHCI/ADMA2 and mounted as FAT32; the status screen shows the card and 9 shots remaining (see SD card) |
| Playback | done (photo, OSD and info) | P opens mode 209 on the card's DNG and shows the photo upright with its exposure line; INFO's detailed view (mode 211) shows the MakerNote data and a thumbnail; no card / no image give the camera's messages. [`prime-iv/emulator/pbcheck.py`](pbcheck.py) passes for a portrait and a landscape file (see Playback) |
| Live view | done (mock sensor, OSD) | L shows the `sensor-raw` frame (or the colour bars) developed under the LV OSD, L again returns to the status screen |
| Shutter / capture | done (viewfinder and LV; with `sensor-raw` the firmware's own development, else a mock) | Space writes `DCIM/102_0101/IMGP0001.JPG` (7360x4912 JPEG of the sensor scene, K-1 II Exif; with `sensor-raw`, of the B2Y development of the raw, which Custom Image, WB and D-Range settings change); the review shows the scene, then the status screen or live view comes back and P shows the file in the same session and after a reboot; [`pbcheck.py`](pbcheck.py) passes on the review, the file and its playback (see Capture). With `sensor-raw`, RAW captures (PEF, DNG) carry the real raw frame: the DNG's raw strip is byte-identical to the camera's own |

### Boot (K-1 II)

- Verified 55 s run: `StartupMode : Normal` at 1401 ms, `New Mode Id 281` at 1426 ms, `New Mode Id 1` at 1438 ms, no assertions, no `DISP_*ERROR`. Since the PPU link is modelled (see Live view) the one `PPU_SYSTEM_REG TIMEOUT` (1 s) is gone and `New Mode Id 1` comes much earlier (one run: `StartupMode : Normal` at 347 ms, `New Mode Id 1` at 374 ms; other runs 351 ms without a card, about 580 ms with one); the screens below are byte-identical. The screendump shows the grey StatusDisplayMode panel frame (OSD0) with the red `E000` box (OSD1) at the bottom left. The box stays: 300 ms presses of S, Space and A leave it, while screens that redraw the panel (Down, the mode dial) and MENU clear it. Before the shutter GPIO was modelled, SwR read as pressed and the box vanished after about 2 s; why is not known. The RAW codec decodes the icons, so the panel shows its icons and values (`M`, `1/125`, `F 8.0`, `ISO 100`, the EV scale, `AWB`, `SPOT`, `MF`, `JPEG`, `DC IN`).

What a 30 s run without plugins prints (verified, abridged; the lines before RootFactory are unchanged):

```
[CP] 00000002 [Main_CC ] System is started
[DP] 00000004 [Main_DC ] System is started
[DP] 00000012 [Main_DC ] BasicFactory is started
[CP] 00000031 [Main_CC ] all ch of DC-DC is enabled.
[CP] 00000039 [Main_CC ] BasicFactory is started
[CP] 00000051 [Main_CC ] PPU is started
[DP] 00000126 [Main_DC ] FileSystem is started
[DP] 00000130 [CpuCommS] cpu handshake result : 0
[DP] 00000183 [Main_DC ] power monitor : sw0
[DP] 00001249 [Main_DC ] RootFactory is started
[CP] 00001250 [Main_CC ] RootFactory is started
[DW] 00001294 [ComCtlSv] SAMBA-Z BOOT NG
[DP] 00001393 [Schedule] StartupMode : DspOnly
[DW] 00001393 [Schedule] SRIC Handshake NG!!
[DP] 00001418 [GuiApp  ] New Mode Id 281
[DP] 00001428 [GuiApp  ] New Mode Id 159
[CD] 00001448 [CCMain  ] M100 Communication NG.
```

Without a NAND image A: is empty: B asserts on every missing file (icons, sounds, `kb597s.bin`), starts in `DspOnly` and enters LanguageSetMode 159. There is no shutdown. The GUI recipe is in [The k1hle plugin](#the-k1hle-plugin).

### SRIC (K-1 II)

The shake-reduction IC ("SAMBA-Z", its own CPU and DSP) shares MFS ch2 with the body sub-MCU; B drives it from SricBootService, SricHandshakeService and SricCommunication ([`hw/arm/pentax/io.c`](https://github.com/hcarvalhoalves/qemu/blob/pentax/hw/arm/pentax/io.c)). Pins, from B's port objects (GPIO device table at 0x40D1D990, driver table 0x41227FE4; an ext-int port's id is its EXIU channel):

| Line | Pin | Model |
|---|---|---|
| Scs (out, active low) | 0xD000201C bit 6 | one frame per low period |
| Mrhs (out) / Rshs (in) | 0xD000202C bit 2 / 0xD0002010 bit 0, EXIU ch 0 (GIC 0xAC) | Rshs echoes Mrhs, with its EXIU edges |
| Srdyo (in) | 0xD0002000 bit 6, EXIU ch 0x1F | low (ready) |
| Mtor (out) / Rtom (in) | 0xD000202C bit 3 / 0xD0002028 bit 6, EXIU ch 0x12 | Rtom echoes Mtor |

- **Boot** (FUN_402672B8, `SRIC Boot Start` ... `SRIC Boot Finish`): 5-byte commands `[cmd][3 args][0xA0]`, answered full duplex with `[' '][cmd][2 data][0]` (else `BOOT COM ERROR`). 0xE3 address and 0xE4 size, then 0xE1 and a TX-only frame with one block of `kb597s.bin` (CPU SRAM 0x9278 bytes, DSP data and program 0x1000 each). 0x66 / 0x67 return the low / high half of the block's checksum, LSB first, which B compares with the file's header (+0xC per block; `CHECKSUM NG` otherwise). The checksum is the 32-bit sum of the block's big-endian 32-bit words (it matches all three of 2.51's header values). 0xE2, the last command, starts the program.
- **Handshake** (FUN_402777D8): Mtor high, Rtom high within 200 ms, Mtor low, Rtom low (else `SRIC Handshake NG!!`).
- **Communication** (FUN_40265E40, after the boot): 16-byte frames `[cmd][14 data][byte sum]` with Mrhs / Rshs as request / acknowledge. The SRIC answers each frame with `'Y'` and no data, which B's step FUN_403AC4F0 takes as nothing to report (about 18 frames a second at the status screen).
- Verified run: `SAMBA-Z BOOT NG` and `SRIC Handshake NG!!` are gone, no `SricComErr`, the startup listener gets 0x11002 itself (`k1hle` no longer hooks it on the K-1 II), and Space still writes the JPEG.
- Not modelled (`ponytail:` in the source): replies to B's commands (FUN_4036A238: shake data; the SricInformationService record, so the Exif date stays HLE; sensor-shift moves for SR, pixel shift, AA filter simulation, horizon correction), a reset (the SRIC boots once per power-on), the KP's pins.

### Buttons (K-1 II)

The K-1 II's own keys and its mode dial, on top of the common keys ([Buttons (host keyboard)](#buttons-host-keyboard)). A's key scan is FUN_400BE97C (location table 0x40A51D44).

| Host key | Camera input | Wire (0 = pressed) |
|---|---|---|
| Up / Down / Left / Right | 4-way pad | DPU row 0 bit 3 / 4 / 1 / 2 |
| M | MENU | DPU row 0 bit 6 |
| I | INFO | DPU row 0 bit 5 |
| L | LV | DPU row 1 bit 0 |
| Backspace / Delete | Erase | DPU row 2 bit 4 |
| O | ISO | DPU reg 1 bit 2 |
| J | AF/MF lever (`sw_afmode`), a toggle: each release flips it (starts at AF); set, the status screen shows MF | DPU row 1 bit 2 (active-high) |
| V | still/movie lever (switch id 0xC, bitmap byte 1 bit 7, A's `emulate Movie switch` FUN_400C0290), a toggle (starts at still); set, movie live view ([Movie](#movie)) | DPU row 1 bit 1 |
| H | GPS button (`sw_gps`, switch 0x31: SwitchInfo byte 12 bit 6, A's `emulate GPS switch` FUN_400C1410); every press and release pushes a 0x41 frame. B sees it (0x416022C0 bit 6 low while held); the status screen does not change, see [GPS](#gps) | sub-MCU CpuSwitch (0x41) byte 0 bit 6 |
| 1-9, 0 | Mode dial: P, Sv, Tv, Av, TAv, M, B, X, USER1, USER2 | DPU row 2 bits 0-3 = 1, 5, 7, 6, 14, 15, 13, 12, 2, 10; the board starts at 15 (M) |

- The mode-dial codes are the KP's: A's debug command `emulate Mode Dial` (FUN_400BE1D0, help `[0:Green, 1:P, ... 13:USER5]`) turns a position into its code: Green 3, P 1, Sv 5, Tv 7, Av 6, TAv 14, M 15, B 13, USER1-5 2, 10, 11, 9, 8. The K-1 II dial has no Green position, and the one valid code left (FUN_4041B7C8: 1-3, 5-15), 12, is X (the status screen shows a red `X`, 1/200). USER3 (11), USER4 (9) and USER5 (8) are KP positions (Shift+3-5 there). Verified on screen, one run: each key 1-9, 0 draws its mode letter (`Program AE`, `Sensitivity Priority AE`, ..., `Bulb Exposure`, `X`, `USER2`).
- DPU reg 6 bits 2/3 are the MIC and headphone jacks (switches 0x19/0x1A, labels at 0x40943A7C/0x40943A80), not keys. The board's 0 reads as "plugged in"; nothing visible depends on it.
- Verified (QMP, at the status screen, before MENU): A's key bitmap (`*(obj+0x84)` of FUN_400BE97C, copied to the shared 0x41600020) shows every key above, and the dials reach FUN_400C21C4 as -2/-2/+2. On screen:
  - mode-dial code 2 draws `USER1`;
  - Down re-enters mode 1 and draws `Outdoor View Setting` (in one earlier run Left drew it); the next key only closes it, so MENU right after an odd number of Downs does not give mode 81;
  - Left enters mode 21 with no visible change;
  - LV gives mode 3 (a black screen before the sensor mock; now live view, see Live view);
  - OK re-enters mode 1.
- Verified (QMP `sendkey ... 300` from the status screen: MENU, Down, Down, Right, Down, 2-4 s apart; identical screendumps in two runs):
  - MENU gives `New Mode Id 81` and the first menu page over the grey `Menu.jpg` gradient (`Phase Detection AF`, `Contrast Detection AF`, `AF Assist Light`, `AE Metering`, `ISO AUTO Setting`, `Flash Mode`, `Program Line`, `Exit`), with the tab bar icons and each item's value icon (`AF.S`, `PEAK OFF`, the metering icon, `Normal`);
  - the first Down highlights `Phase Detection AF` in blue, the second moves it to `Contrast Detection AF`;
  - Right enters that sub-menu (`New Mode Id 104`, `Contrast AF` highlighted) and Down moves the highlight to `Focus Peaking`;
  - MENU goes back to mode 81, a second MENU to mode 1 (the status screen), and a third MENU re-opens the menu (a second JPEG decode).

### SD card and playback (K-1 II)

SD card:

- Verified (60 s run, 256 MiB card with the 52 MB DNG): B prints `カードマウント正常終了` ("card mount completed normally", FUN_4043B8AC, event 0x10032) at about 1.6 s, after the first `メディアマウント完了待ち` ("waiting for media mount"). The second slot still prints `カードなしorマウントエラー` ("no card or mount error"), as it does twice without a card. Compared with a run without the card, the console differs only in that line, with no asserts and no `sdhci` guest errors. The status screen shows the slot-1 card icon (`▶1`) and `JPEG 9` (shots remaining) instead of the crossed-out card and `JPEG -----`.

Playback:

Verified (75 s run, the [`mksd.sh`](mksd.sh) card above with `IMK12675.DNG`, keys sent with QMP `sendkey ... 300` at the status screen, 2-7 s apart):
- **P** gives `New Mode Id 209` (single-image playback), then, about 1.8 s of firmware time later, `[ImageCon] UpdateImgaeInfo Result = 1`. The screen shows the **photo**, upright (the file is Rotate 270 CW) and centred as a 320x480 portrait with black bars, under the playback OSD: the rotation icon, `101-2675`, `RAW DNG`, `1/160`, `F8.0`, `ISO 400`, `+0.3`, and the 4-way hint. The overlay values match the file's EXIF.
  - [`pbcheck.py`](pbcheck.py) prints `median |diff| [19, 18, 18]; mean |diff| 28.5 upright vs 109.1 turned` and `OK`. The per-pixel difference comes from the board's nearest-neighbour scaling against Pillow's box filter on fine foliage.
- **A landscape file** (`IMK12691.DNG`, Horizontal, on its own card): full-screen photo, `ISO 320`, `0.0`. [`pbcheck.py`](pbcheck.py) gives median [18, 18, 18], 28.0 upright vs 62.3 turned, `OK`.
- **Right / Left** leave the screen unchanged (byte-identical screendumps; one file on the card).
- **INFO** opens the playback display-style palette (`Standard Information Display`, five choices) over the dimmed photo. **Right, Return** select the detailed view: `New Mode Id 211` and a full MakerNote overlay with the photo as a thumbnail at the top left (`TAv`, drive mode, `AF.S` with the AF-point map, `FLAT` Custom Image with its parameters, `5000K`, shake reduction on, `FF`, `RAW DNG`, `sRGB`, `50.0mm`, `07/07/2026 12:59`).
- **P** again returns to the status screen (`New Mode Id 1`, byte-identical to the screen before P).
- No asserts and no `.cpp` lines in the console, and no guest errors. B used to print `OnNotifyCompletion 2150010` 12 times on the first display and twice on the detailed view: an IZA listener's debug print for INTIZ1 bit 18, which the stub raised with every start. Since live view, the stub no longer raises bits 16-20 (bit 16 is ring-buffer full, see the IZA row); the print is gone and the playback screendumps are byte-identical.
- **Rotation direction:** a copy of the file re-tagged Orientation 6 (Rotate 90 CW; made with exiftool on a scratch copy) changes the firmware's rotation icon and its affine matrix (see the IZA row), and the board turns the picture the other way, so it comes out upside down, as the camera would show those pixels.
- **No card:** P gives `New Mode Id 280` and `No card in the camera` with the SD1/SD2 icons crossed out; after about 5 s the camera returns to mode 1. **A card with no image** (`mksd.sh ... README.TXT`): `New Mode Id 227` and `No image` under the slot-1 icon. Both screens are byte-identical to the runs before pixels were modelled.

### Live view (K-1 II)

Verified (60 s runs, keys from the status screen):
- **L** gives `New Mode Id 3` about 0.1 s later and, from the first flip on, the colour bars under the live-view OSD (`M`, `AWB`, `1/125`, `F8.0`, `ISO 100`, the EV scale, the level gauge, `DC IN`, the card and `9` shots). `k1hle: drive event 400007 (shutter open)` is logged once (`log.txt`, needs `D="-d guest_errors,plugin"`).
- 40 screendumps 0.25 s apart all show the bars (none blank); any two 1 s apart differed only in the bottom quarter (y 360-480), where the white block moved (the bars are still since the board went raw-only).
- Before the board went raw-only, with `sensor-image` = the 720x480 preview of `IMK12684.DNG`: the photo under the same OSD in all 20 screendumps 0.5 s apart; [`pbcheck.py`](pbcheck.py) prints `median |diff| [1, 2, 2]; mean |diff| 8.5 upright vs 101.2 turned` and `OK` on each.
- Fixed: the first version drew the picture only at frame end and let the IZA start run the playback rotate (the LV job also loads unit slots 5 and 12), which copied the empty B2Y output into the Vram the firmware then showed; about 1 screendump in 5 was solid green under the OSD.
- **L** again: `k1hle: drive event 400008 (shutter close)`, `New Mode Id 1`, and a screendump byte-identical to the status screen before LV. P then plays the DNG, byte-identical to the playback baseline.
- L, L, L, L (4-5 s apart): modes 3, 1, 3, 1, events 400007 400008 400007 400008, [`pbcheck.py`](pbcheck.py) OK on both LV screens, both exits byte-identical to the status screen, then P byte-identical to the playback baseline. Before the port 0x7e fix the second LV entry hung the same way as LV after a capture (see Capture).
- After `New Mode Id 3` the console has no `PPU_*TIMEOUT`, `[LVS] VSYNC ERROR`, `LV TIME OUT`, `_RING_BUFFER_FULL` or `.cpp:` lines. Known noise, left as is: before the AE-sensor model, the periodic `[ASS] AFE VSYNC ERROR`; before the AHIP model, `[FDS] FD ERROR! (-6)` / `FAIL STOP` when LV stopped (face detection got no frame).

- K-1 II LV needed two more fixes to run its 3A: the PPU's OB read (register 0x50, 32-byte reply) returns R, Gr, Gb, B = 0x205 x 0x100 at +0..+12 (before: zeros, `AbnormalObB2 0`, LV restarted every frame and reset the 3A), and the aperture ack on command 7 (see the 0xD0002044 GPIO row in What the board models; before, the second LV aperture drive waited forever, the 3A hold LiveViewService+0xEAC4 never cleared and L could not leave LV: no `drive event 400008`).

### Capture (K-1 II)

Verified before the board went raw-only (110 s runs from the status screen with the [`mksd.sh`](mksd.sh) card, Space held 1 s; six runs at once, the load that used to expose the hang below): four with `sensor-image` = the preview of `IMK12691.DNG`, one with the preview of `IMK12675.DNG`, one with the colour bars.
- All six consoles go `New Mode Id 281` at once, `Non Adjust PPU SDPC` (the PPU returns zeros), `[ImageCon] UpdateImgaeInfo Result = 1` about 0.5 s later, `New Mode Id 4` (the review) about 4.1 s after 281 and `New Mode Id 1` 1 s after that. There are no asserts, `.cpp:` lines, `VD Wait NG` or `Cis Not Found`. With the IMK12691 scene JpegPipe logs `Jpeg Encode Retry Q 055 H 0160 V 0120 targetRatio 91 %`: its 160x120 thumbnail came out over the firmware's size target, and the firmware re-encodes it with a lower Q (its own rate control; the thumbnail then decodes). `log.txt` shows the five drive events and `open C:\DCIM\102_0101\IMGP0001.JPG -> passthru` (the firmware's own FAT writer).
- About 25 s later the status screen is back, identical to the one before the shot except for the shots-left count (9 becomes 8 after a 13 MB file).
- The card then has `DCIM/102_0101/IMGP0001.JPG` next to the DNG (the folder name follows the RTC date, 2018-01-01), and `fsck_msdos -n` reports no errors (5 files, as against 3 before). exiftool: `PENTAX K-1 Mark II`, `RICOH IMAGING COMPANY, LTD.`, 7360x4912, YCbCr 4:2:2, `1/125`, `F8.0`, `ISO 100`, a 720x480 preview in APP7 and a 160x120 thumbnail. Pillow decodes the file, the preview and the thumbnail.
  - IMK12691 scene: 13,037,319 bytes in all four runs; `pbcheck.py IMGP0001.JPG scene.jpg` prints `median |diff| [1, 1, 1]; mean |diff| 1.3 upright vs 59.5 turned` and `OK`.
  - IMK12675 scene: 12,206,559 bytes, median [0, 0, 0], `OK`. Colour bars: 812 KB.
- **P in the same session** (after INFO) opens mode 209 on the new file (`102-0001`, `JPEG`, `1/125`, `F8.0`, `ISO 100`, `0.0`, plus the RAW-save hint): `pbcheck.py pb.png IMGP0001.JPG` prints median [17, 16, 17] (IMK12691), [13, 13, 13] (IMK12675) and [1, 1, 1] (bars), `OK`.
- **After a reboot** with that card, P shows the same (medians [17, 16, 16], [13, 12, 12], [1, 1, 1], `OK`), and **Left** then shows the DNG, byte-identical to the playback baseline.
- **Instant review** (IMK12675 scene, 40 screendumps 0.25 s apart from Space): the frames during mode 4 show the scene under the review icons (trash, AE-L, RAW+) and `pbcheck.py frame.png scene.jpg` prints `OK`; the review frame is byte-identical in a viewfinder and an LV capture. Before, it was solid green: B2Y's YW1 was never written (zeros) and XCH mode 1 logged `not modelled`.
- **In live view** (L, then Space held 1 s, IMK12675 scene): drive events 400007, 400001, 400004, 400005, 400018, 400002, then 400007 (LV restarts), GUI modes `281`, `4`, `3`; the live screen 15 s later passes [`pbcheck.py`](pbcheck.py). L then gives 400008, mode 1 and the status screen (only the shots-left box differs: 9 becomes 8), and P plays the new file ([`pbcheck.py`](pbcheck.py) OK). Two shots in a row in LV both come back to live view and write IMGP0001 and IMGP0002 (prototype run). Two `XCH ... mode 0 not modelled` lines in an LV capture are not traced.
- LV after a capture used to stay on the review frame with L and P dead. The release-drive task FUN_4057FE10 runs aperture drives (flag 0x800, FUN_4057FD08 -> FUN_4057FB8C): CpuCom cmd 7 (answered in the same ms), raise port 0x7d (0xD000202C bit 6) and wait for 0x53 (0xD0002018 bit 3), raise port 0x7e (0xD000202C bit 7), then poll port 0x96 (0xD0002038 bit 7) for high and then low, 1 ms sleeps at 0x4057FBE8, no timeout (port descriptors at object +0x490/+0x498/+0x494/+0x49C, k1t2 dumps). Port 0x7e is cleared again only by the shutter-close (flag 0x100, FUN_4057C140) and mirror-down (flag 0x10) branches (static), which `k1hle` replaces with posted events; the board starts the ack on a rise of bit 7, so the second aperture drive got no edge, spun forever, never posted 0x40000B, ReleaseService +0x3B stayed 7 and PermitShutterOpen FUN_4026232C never posted the 0x400007 that restarts LV. The earlier guess (an unanswered sub-MCU command) was wrong. `k1hle` now clears bit 7 with those events.

What it took, in the order the firmware hits it (dynamic unless marked):

  - The post-capture hang and the dead keys had one cause. B's release sends image A a "Sequence request" 0x71 with bytes 0x40, 0x00 (k1t2 hook on the store at 0x40092160 in FUN_40092044, which puts them at +0xF6/+0xF7 of A's CC-comm object; the firmware's `Sequence request 0:%02X, 1:%02X` debug line is not printed). Live view sends none. From then on A's 24 Hz tick FUN_40001AEC takes the in-sequence branch (FUN_40001A54 tests bit 6 at 0x40001A6C, so +0x9B is set instead of +0x9A), and the key scan FUN_400BE97C (reached through FUN_40029CB8 → FUN_40029B90 → FUN_40005E10 → FUN_40003C70) stops for good, because A's release sequence, which would end the state, is what the HLE skips. The scan count (k1t2 hook) falls from 12 per 0.5 s to 0 at the release. B's key handler FUN_40687094 (key state at 0x428D2B34, keys 0x10/0x1C/0x1F) then never hears of S2 being released. When A's last report before stopping already carried the press (`+0x70` set at 0x4068711C), the GUI waited for the release and stayed in mode 281 (no review, black screen); whether that last report caught the press depended on host timing: 1 to 4 runs in 6, more under host load (the 0.1-0.2 s libjpeg stalls were not the cause: freezing the clock during them still hung 3 of 8). In every run P was ignored until reboot. With the tick reading bit 6 as clear, 16 of 16 runs (4 or 6 at once) reached mode 1, and P works.
  - The readout VD (CaptureBayer `FUN_40385A04`, 1000 ms) needs VHDINTFLG bit 4; the readout end must come after it and after the PPU OB read, which CaptureWorkerService (event 0x30C0006) starts after a 30 ms sleep. With unit ends 5 ms after the start: `Assertion failed: m_PpuObReadComp` (CaptureBayerService.cpp:2795, +0x72 set by FUN_40384B74) and `VD Wait NG` / `Cis Not Found !`; 40 ms still asserted; 100 ms is clean.
  - ProPipe's PWCH6 pass runs with VHDINTENB written 0 right after its start, so unit ends cannot wait for a VD; starts are latched (TRG reads 00 again before the end).
  - JpegPipe encodes each picture three times (MMIO log: quant tables written to JPEG +0x100/+0x140 before each start, first byte 2, then 255, then the final, with JCODSV +0x458 = 0 for the first two; that the bytes are the standard JPEG tables scaled, in natural order, is an inference from their values). Ignoring the tables gave `Jpeg Encode Retry Q 002 ... targetRatio 191 %` down to Q 000 for a photo and no file. Writing the estimation passes too let the 178 KB 704x480 pass overflow the preview buffer, which sits 122 KB below the main stream (0xA85FB400 vs 0xA8619100), and wiped the main stream's header.

### Development and statistics (K-1 II)

Verified, LV development (`inv/lvset/lvm.sh`, `devcheck.py` metrics on LV screendumps, `sensor-raw` = the raw of `IMK12675.DNG`):
- K-1 II, Custom Image Bright -> Monochrome in LV: LV chroma 18.97 -> 1.64 (OSD icons included), visible at once after OK.
- K-1 II, AWB -> Shade in LV: B/R 0.91 -> 0.68 (stats/impl `lvdx.sh`). Before the AE/AWB statistics model it did not change (0.99 both): LV restarted every frame and its 3A never ran (see AE/AWB statistics).
- History, before the board went raw-only: K-1 II LV vs `scene.jpg` (the DNG's preview): median [26, 30, 17] (the still development's is [25, 29, 14]); `pbcheck` limit 24, so the `reg.sh` of that time printed `picture differs` for lv1/lv2 with `sensor-raw`, as it did for the card JPEG; without `sensor-raw` (the host scene) the LV screendumps were byte-identical to the build before. `reg.sh` now runs on the colour bars and prints the LV luma instead (see [Raw-only sensor](#raw-only-sensor)).

Statistics (stats/impl scripts; `sensor-raw` = the raw of `IMK12675.DNG`):
- Still, DNG (`dngstat.sh`): the emulated DNG's MakerNote 0x0405 (the firmware's converted capture statistics) equals the camera's own in 4096/4096 blocks for Y, R, G, B, and the count plane is equal. AsShotNeutral 0.461 / 0.655 (gains 2.17 / 1.53; the camera's 2.11 / 1.48; the fallback was 2.10 / 1.66).
- History, before the board went raw-only and before the exposure model: K-1 II LV, P (key 1), no `sensor-raw` (the host scene's colour bars, not scaled by the exposure): `scene-ev` 0 held 1/125 F3.5 ISO 200; +2 and -2 move the right way but do not settle (+2: 1/250 F5.6 -> 1/500 F10 -> 1/1000 F14; -2: 1/250 F6.3 ISO 100 -> 1/160 F4.0 -> 1/100 F2.5 ISO 200 -> 1/40 F2.4 ISO 6400, same in two runs); L leaves LV (400008). With `sensor-raw`, before the exposure model (now see [Exposure (K-1 II)](#exposure-k-1-ii)): ISO 800 or 1600 (0, varies by run), 200 (+2), 1600 (-1) at 1/100 F2.5; WBGARR goes 0x01A70218 (LV start) -> 0x01BC027B and moves on (AWB).
- `reg.sh`: status, playback and MENU byte-identical; the LV screen differs only in the M-mode meter bar (-3.x EV, zero statistics, to about 0 EV), `pbcheck` OK; the capture JPEG is the same file (median [0, 0, 0]), the review frames are the same but appear one 0.25 s screendump later. `lvm.sh`: OK (K-1 II chroma 18.1 / 1.6, KP B/R 0.89 / 2.05), once FAIL (the freeze in open problems). The KP's `cap.sh` results are in [KP with `sensor-raw`](#kp-with-sensor-raw).

Verified, development (`sensor-raw` = the raw of `IMK12675.DNG`, `sensor-image` = its preview, before the board went raw-only, Space held 1 s from the status screen; evidence and scripts in the dev notes' `m2` folder):
- Factory settings (Custom Image Bright, AWB, ISO 100): `IMGP0001.JPG` 7360x4912, 20,592,664 bytes (the scene path's is 12,206,559), console `Jpeg Encode Retry Q 099 / 098` (rate control at work on real detail). The colours and framing are right, but it is darker than the camera's own preview: `pbcheck.py IMGP0001.JPG scene.jpg` gives median [25, 29, 14] (limit 24), the review frames [28, 31, 18].
- The board does what the model says: a numpy run of the same pipeline with the firmware's registers and tables from an MMIO trace of the factory shot (`proto.py`) vs the card JPEG: median [2, 2, 3]; vs a review frame [5, 3, 5]; the ISO 400 Flat shot vs its own model: [2, 1, 2].
- Closer settings (m2/hl.sh, re-run with the current board; the shot's own EXIF: Flat, contrast -4, Kelvin WB, ISO 400, Shadow Correction Off, D-Range Expansion "On; Auto"). Both shots use Flat, contrast Low, Daylight (which here programs the same gains as AWB, 0x01A8021A) and ISO 400. At ISO 400 the gamma LUT the firmware programs rises faster than at ISO 100. Shot A (EXIF Shadow Correction Auto, D-Range Expansion "Off; Auto"): median [28, 26, 19], fails. Shot B (EXIF Shadow Correction Normal, D-Range Expansion "Off; Enabled"; the script's "Shadow off" step did not take): median [22, 21, 15], **passes** pbcheck vs scene.jpg. The same model with a 1.4x (0.5 EV) gain gives [12, 12, 9]; the DNG's BaselineExposure is +0.494 EV. So the camera brightens by about 0.5 EV somewhere this model does not have (INF; candidates: a PRO gain unit not started in these logs, or a stage not decoded).
- Settings reach the picture (`devcheck.py`, one session, four shots): B/R 0.99 (AWB) vs 2.89 (Tungsten); chroma 18.3 (AWB) vs 0.27 (Monochrome); Shadow Correction High lifts the darkest 20% from luma 4.7 to 8.6 (it writes the tone table 0x24120800: 0x17D4 at index 0 falling to 0x1000 at 130, Low; FACT from the MMIO log).
- The WB and Custom Image screens re-run B2Y on the last raw for each cursor move (FACT, MMIO trace), so after a shot they show the developed scene with the setting under the cursor. Each re-run cost about 1 s of host time per strip with the guest clock stopped (now split over the host's cores, see [Performance](#performance); not re-measured), so the background lags the cursor by seconds of wall time, and wall-clock key gaps shrink in guest time. `set.sh` therefore waits in guest terms: it waits for 4 more `pentax: sensor-raw: develop` log lines before a screen shot, and for mode 1 plus 2 s before the next shutter. With those waits: Tungsten screen B/R 2.53 and Monochrome screen chroma 2.98, and 4 of 4 sessions (4 QEMU at once) gave 4 files, with 0 exceptions.
- Thumbnail: the developed scene with the band noted above (pbcheck vs scene.jpg [34, 33, 26]). APP7 preview: the developed scene, [26, 26, 21]; it is encoded with near-maximal quantization (mean table value 249), as is the no-raw preview (238): the firmware's rate control already did that before this change (open).
- RAW: PEF (50,953,545 bytes) and DNG (52,233,417) still decode to exactly the input frame, the DNG strip is still byte-identical to the camera's, and their embedded previews are now the development.
- Without `sensor-raw` nothing changed: status / playback / MENU byte-identical, live view OK, review frames byte-identical to the previous run, the card JPEG 12,206,559 bytes, median [0, 0, 0], 5 bytes different from an earlier run (MakerNote). KP reports equal to the baseline with and without `sensor-raw`.
- Checks that change with `sensor-raw`: the capture's review frames and card JPEG are no longer the scene, so `pbcheck` vs `scene.jpg` (median [0, 0, 0], OK) is replaced by `pbcheck` vs the model's development of the same registers (`proto.py` output, OK, median at most 5) plus the upright-vs-turned test vs `scene.jpg` (29 vs 116); the JPEG's size is no longer 12,206,559.

Verified, RAW (`sensor-raw` = the raw of `IMK12675.DNG`, `sensor-image` = its preview, before the board went raw-only; menu MENU, Right, Down x4, Right: File Format → RAW, RAW File Format PEF or DNG; Space held 1 s):
- PEF: `IMGP0001.PEF`, 51,198,572 bytes, StripByteCounts 45,398,212, console `[RawCodec] ## RAW ENCODE OK ( 45 MB) 003 percent ##` (was `( 0 MB) 000`). `dcraw -E -4 -t 0` decodes it to exactly the 7392x4950 input frame.
- DNG: `IMGP0001.DNG`, 52,478,092 bytes, `( 46 MB) 005 percent`. The raw strip (offset 220,928, 46,627,043 bytes, header included) is **byte-identical to the strip of the camera's own `IMK12675.DNG`**, so the codec model, and the firmware's tables and header around it, match the hardware bit for bit for this frame. dcraw decodes it to the input frame.
- With a `sensor-raw` file of the wrong size (1000 bytes) nothing is copied, the encode is refused, and the PEF is the no-raw one (5,801,484 bytes, `( 0 MB)`).
- After a JPEG shot, a `pmemsave` of 73,180,800 bytes at 0xA9BC5440, 25 s after Space, equals the file (nothing else writes that buffer yet).
- Status / playback / MENU screendumps stay byte-identical to the baselines with and without `sensor-raw`, and the JPEG capture is unchanged (same size; the two bytes that differ between any two runs, at offset 18,489 in the MakerNote, differ the same way without the change).

- **High-ISO stills (ISO 3200 and up) hung before the NR engines were modelled** (FACT, k1hang/iso: MMIO logs, Ghidra). The still readout and PRCH0/PWCH6 finished, then B started an on-chip NR engine and waited for it with no timeout (0xFFFFFFFF, [0x40D1DB50]); the board had none, so no development and no review. Not the PPU: its traffic at ISO 400 and 6400 differs only in the gain payload, and nothing waits on it. Two engines, both now on the board (see the capture-unit row in [What the board models](#what-the-board-models)):
  - **IO_ELA** (noise extraction, 0x20062000, GIC 0x43), before development, only with High-ISO NR not Off: set up by FUN_403017D4 (ELATRG 0x20062110 = 1 at lr 0x40301FAC, ELAINTE 0x32), waited for by its caller FUN_402AB064 (FUN_4067BA20 bit 1); ISR FUN_4060EE74 posts 0x80000031. ISO 3200 and 6400 run one pass, 12800 and up six (ELACTL 0x10, 0x21 x4, 0xA1).
  - **SPR "Suppre"** (Y/C suppression, 0x200A0000, GIC 0x4F), after development, whatever the NR setting: FUN_402AA0E8 (CYCbCrOperationPipeService) programs +0x80..+0x2FC (read address = write address: in place), SPRICE +8 = 1, SPRTRG +4 = 1 (lr 0x402AA194) and waits for flag 0x200 (FUN_4067B8F0); ISR FUN_4060E8C8 posts 0x80000030.
  - ISO sweep on the old board (High-ISO NR Auto unless stated): 1600 no engine, works; 3200 and 12800 hang at ELA; 3200 with NR Off hangs at SPR. ISO 2000/2500 (1/3 steps) not measured.
  - `TimeUp!!( WaitNormalAdEnd )` was a red herring: it is image A's ADC averaging (see [Open problems (K-1 II)](#open-problems-k-1-ii)) and repeated at ISO 100 too. `Non Adjust PPU SDPC` is only the missing-adjust-data warning.

### Exposure (K-1 II)

Verified as described in [Exposure](#exposure) (`sensor-raw` = the raw of IMK12675, `sensor-raw-exposure=1/160:400`):
- M, LV, `]` (Tv) then `.` (Av): 1/125 F8 ISO 100: lines 841 gain 1.104 (t x G 11.0 ms, as traced), lens F9.51 (what the AE believes), k 0.32, Y 31.2; 1/160: 717, k 0.25, Y 25.5; 1/200: 603, 0.21, 22.1; Av one step: 464, 0.16, Y 17.6.
- Stills follow Tv, Av, ISO and `scene-ev`. M, viewfinder (`m1`): 1/125 F8 ISO 100 x 0.324, JPEG 43.0; 1/30 x 1.297, 91.0; 1/400 x 0.105, 18.6; then `scene-ev` +1 x 0.210, 31.9; -1 x 0.053, 7.3. From LV (`l1`): 1/200 F9 x 0.162, JPEG 26.3; F5.6 x 0.420, 50.5. Default `sensor-raw-exposure`, 1/125 F8 ISO 100 (`m0`): x 1.000 (t 7812 us, F 8.00), JPEG 80.5, as before.
- EV compensation in P, LV, then Space (`p1`; E held, rear dial 5 detents one way, then 10 back): EV 0: 1/160 F4 ISO 200, x 0.916, JPEG 102.6 (LV Y 93); EV -1.7: 1/250 F5.6, x 0.297 (-1.6 EV), 61.0; EV +1.3: 1/125 F3.2, x 2.385 (+1.4 EV), 140.0. The still matches its LV: x 0.916 = 0.25 x 1.00 x (8 / 4.18)^2 is a readout gain of 1.000 at ISO 200, and with ISO 200's x2 in development the still's effective k is 1.83, equal to the LV's (JPEG 102.6 vs LV Y 93 agrees). An ISO 800 still gives the same 2x: x 1.296 against the LV's k 2.594. Before the lens term the P still at EV 0 was x 10.0 (1/100 F2.5 ISO 400, JPEG 190.6, 2.5 EV over its LV).
- In one verifier run P AE settled at +1.7 EV for +1.3 compensation (1/160 F4 -> 1/100 F2.8: the AE's own choice on this scene). After a +1.3 still, LV comes back at k 7.99 and then settles. After `scene-ev` returns to 0, P AE takes more than 8 s to settle.
- P, LV (key 1): AE settles (gain 1.855 -> 1.863, lens F5.19, Y 93.1 -> 93.2). Before the lens term, 24 s: gain 4.375 -> 4.441 -> 4.451 -> 4.466 (1/100 F2.5 ISO 400), Y 91.3 -> 92.5. Before the exposure model, AE drifted (see [Development and statistics (K-1 II)](#development-and-statistics-k-1-ii)).
- Before the lens term (expo/impl): `scene-ev` +2 in P: Y jumps to 165, then AE brings it back in about 10 s (96 -> 93); back to 0: 94. In M (no AE, `k1sev`): `scene-ev` 0 / +1 / -1 gives Y 39.1 / 62.0 / 22.9.
- EV compensation in P (E held, rear dial; 6 detents one way, then 12 back): Y 92 -> 145 (ISO 1600, the EV scale near +1.5) -> 33 (1/320 F7.1 ISO 100). The meter bar and the histogram follow.
- Before the Tv/Av report (expo/impl), stills followed only the ISO: M ISO 100 x 0.25 at 1/125, 1/30 and 1/500 alike (JPEG 36.2).
- Viewfinder stills in P: Space did nothing before the AE-sensor model (the release waited for metering); now it takes the still (see [AE metering sensor (K-1 II)](#ae-metering-sensor-k-1-ii)) at the metered exposure (history, before the board went raw-only: `scene.jpg` as the host scene, scene-ev 0: 1/320 F8 ISO 200, Program AE in the Exif; `pbcheck` OK; on raw see [Raw-only sensor](#raw-only-sensor)).
- High ISO (k1hang/fix, M 1/125 F8, viewfinder, Space 1 s; ISO read off the status screen each time): with `sensor-raw`, ISO 1600 (no NR engine), 3200, 6400 (one ELA pass, one SPR pass), 12800, 25600, 102400 and 409600 (six ELA passes, one SPR pass) all save a JPEG, show the review (mode 4) and play back (mode 209) with the ISO in the overlay; ISO 6400 without `sensor-raw` too. Six-pass shots take about 40 s longer before playback. Before the ELA/SPR model ISO 3200 and up never finished (see [Capture (K-1 II)](#capture-k-1-ii)).

Histograms: the LV histogram is drawn and, with `sensor-raw`, moves with EV compensation (screendumps, expo/impl `k1h_cmp.png`); the playback Y histogram is drawn for the card's DNG (it showed stray spikes before), and so is the RGB view (see [Histograms](#histograms)).

History, the host scene before the board went raw-only (`scene.jpg`, `scene-exposure=1`; Y = LV centre luma, k from the `pentax: cis lines` log line, JPEG = card file luma):
- M, LV, `]` steps: 1/125 F8 ISO 100 k 1.001, Y 92.8; 1/160 0.774, 82.4; 1/200 0.650, 76.0; four `[` to 1/80 1.541, 111.7. The still at 1/80 F8 ISO 100: k 1.542 (t 12049 us), JPEG 124.0; at 1/125 F8 ISO 100 k 1 (JPEG 105.4, the scene as is). ISO 200 (O held, `.`): LV k 2.001, Y 123.6; the still at 1/125 F8 ISO 200 (recipe ISO 200): JPEG 134.3.
- P, LV (key 1): AE settles at once and stays (1/320 F7.1 ISO 200, k 1.12, Y 97.7 three times over 8 s). EV compensation (E held, rear dial 3 one way, then 6 back): k 1.78, Y 118.3, then 0.867, 86.9; the P still from LV at 1/320 F8 ISO 200 -0.3: JPEG 97.4. `scene-ev` +2: Y 156.3 at once, then AE closes (lines 843 -> 433 -> 408, Y 105.0 -> 102.2, stable); back to 0: the original 1/320 F7.1 and Y 97.7 again. Before (no exposure on the scene), P at +2 never settled (see [Development and statistics (K-1 II)](#development-and-statistics-k-1-ii)).

### E000 (K-1 II)

Verified (K-1 II, with the image vs without):

| Check | Result |
|---|---|
| Status screen | Differs only in the box (0,432)-(240,480): the red `E000` becomes the second card line, slot 2 `JPEG -----` |
| P playback | s2_pb md5 8696afe1, identical to verify-PIX |
| MENU, Down, Down | 4b571eec / 693ba75d, identical to verify-PIX |
| LV | modes 281 1 3 1; differences only in the (then moving) colour bars |
| Space capture | modes 281 1 281 4 1; IMGP0001.JPG written; card clean under `fsck_msdos -n` |

One run each of MENU and LV, made while the build was being rebuilt, missed a key; reruns were good.

On the console, these lines disappear:
- `Camera Warning code : E000`;
- the `CUserDataFlash` / `CCameraLogDataFlash` / `CTrialFlash` / `CWiFiFlash` "Flash Error" lines;
- `RestoreFlashMemoryDriveJ`;
- `CNandFlashDriver::Write ErrorCode = -12`;
- item 087 from the "adjust data backup file is used" list.

`eERROR_READ` (user data and camera log blank, defaults used) is new, and `WiFi Read Error` changes
from 4 to 1. No new errors appear.

### Resolved: the self-shutdown at 19.5 s

`TriggerShutDown(3)` is the **card-door** shutdown. Three independent analyses (static, start-up path, runtime trace) agreed, and a skeptical re-run could not refute it:
- **The call.** It is made by the Scheduler's switch-change listener FUN_404B4634 at 0x404B4914 (lr 0x404B4918), not by FUN_404B4BB8, which never runs.
- **The test.** It fires when FUN_406D8B1C reports `IsOn(0x32)`. The firmware's key-name table calls switch 0x32 `sw_door`; it is SwitchInfo byte 12, bit 7, active-low.
- **The source.** That byte is byte 0 of the body sub-MCU's CpuSwitchInformation reply (command 0x41). B stores it at 0x416022C0 (FUN_405F710C), and A copies it into the shared switch bitmap at 0x4160002C (FUN_400BF2DC).
- **Why it fired.** Nothing in the emulator played the sub-MCU, so the byte kept the 0 from the boot-time clear of shared memory, and 0 reads as "door open".
- **Fix.** The board now models the sub-MCU on its real wires (rows in [What the board models](#what-the-board-models)), with no firmware patches and no RAM pokes. It reports the door closed, keys released and DC power. A second shutdown, `TriggerShutDown(2)` (BatteryNG), appeared once the switches were released. The sub-MCU now reports DC input (CpuSwitch byte 1 bit 0 = 0, power source 4).
- **Shortcuts.** A reviewer rated two changes questionable, and both are marked `ponytail:` in the source. 0xD0004008 was a constant (main switch on, the rest released); the keyboard now drives its half-press bit, and the main switch stayed fixed on (now Q toggles it, see [Power-off and the main switch](#power-off-and-the-main-switch)). The NAND was a fail-fast stand-in for a missing chip, not a device model (it still is without `nand-image`), and the speed-up it brings shifts the A/B start-up race.

### Open problems (K-1 II)

- **Fixed: K-1 II LV freeze in about 1 of 20 LV sessions** (k1hang/lv; was "1 in 5-10 raw sessions"). Verifier, fixed build, with the guest-timed session script (L retried once if missed): 0 frozen in 72 sessions under extra host load; the old build froze 1 in 24 under the same load. FACT (g14 trace): in LV the second aperture drive FUN_4057FB8C finds 0xD000202C bit 7 already high, so the ack starts at sub-MCU command 7; B's first poll of 0xD0002038 bit 7 came before it and B slept; image A's DPU chip-select read-modify-write of the same port (FUN_400149C4, lr 0x4000BD44 / 0x4000BDAC, key scan, about 9000 reads per 45 s) read the ack 2 ms after its start, which ended it on the board; B's 1 ms sleep stretched to 15 ms under host load and B then polled at lr 0x4057FBF8 forever: no drive event 0x40000B, the LV 3A hold stayed, LV stopped after about 8 `FRAME DROP` lines and L was ignored (no 400008). Not caused by `sensor-raw` or the `k1hle` job-7 hooks (the old plugin without raw froze too). Load dependent: 7 freezes in 144 unfixed sessions. Fix: only the requesting core's read ends the ack ([`io.c`](https://github.com/hcarvalhoalves/qemu/blob/pentax/hw/arm/pentax/io.c)). Fixed board: 0 in 128 sessions (k1hang/lv) and 0 in 24 more in the real tree (k1hang/fix, `sensor-raw`, 4 at once). The earlier `lvm.sh` failures (2 of 5) were probably this race (INF: those runs were not traced). Host-timed harnesses can also count a slow guest as frozen (QEMU killed before L is handled); `k1hang/lv/s.sh` waits on guest events instead.
- **High-ISO NR is not computed.** ELA and SPR "finish" 100 ms after their start and move no pixels (SPR works in place, so the picture is just not denoised; later stages that read ELA's output see stale memory; the JPEGs look normal). Which ELAINTF bit means "done" (0x02, 0x10 or 0x20; the ISR takes any) is not known; the board sets 0x02.
- Release gate, mirror and exposure are HLE on the K-1 II (see [Capture (shutter)](#capture-shutter); the KP does not need them); the rest of what is HLE or missing in a shot is in [Open problems (common)](#open-problems-common). LV prints one `FRAME DROP` at its start (it printed one every pass, about 7 a second, before the B2Y timing fix in [Performance](#performance)).
- **Shell input** is gated by DebugService's factory-only "serial input" flag, so a stock firmware prints `Serial Input is disabled!` and the console stays output only. The emulator's UART RX is faithful; the gate lives in the firmware (B's shell 0x406788A4 reads only when FUN_4050785C reports the flag, set solely by the factory mode-set service 0x409050A8 from an authenticated card file, which the emulator does not forge). For debugging, the `serial-shell` debug patch flips the flag getter so the shell accepts input. Verified on both bodies: typing `SYS_help` over the serial lists the command table. See [Serial console shell](#serial-console-shell).
- **The LCD blanks after a viewfinder shot** as the KP's does (see [LCD off after a viewfinder shot](#lcd-off-after-a-viewfinder-shot)): event 0x3F7 comes from the power hold falling, not from the AE sensor or `WaitNormalAdEnd`. `WaitNormalAdEnd` is image A's ADC averaging (FACT): FUN_40005690 starts 32 samples of its ADC 0x2C010400 (channels 1 and 3, data +0x14 / +0x1C, busy +0xC bit 0; FUN_4008C164 per timer tick, FUN_4008C0AC) and waits 20 ms for them. With the 1 ms tick fix ([Performance](#performance)) it ends: one `TimeUp!!( WaitNormalAdEnd )` at boot in a 40 s run (it was every ~126 ms with the slow tick), and its values (0 today) did not change the metered exposure (constant 0, 0x100, 0x200, 0x3FF tried).

## PENTAX KP 1.31

`-M pentax-kp`, `MODEL=kp`, `k1hle` `model=kp`. Firmware update file `fwdc232b.bin`, flat image `kp_plain.bin` (19 MB, VA 0x40000000); see Run.

The KP runs on the same core and plugin: its machine `pentax-kp` differs from `pentax-k1ii` only in its body description ([`hw/arm/pentax/kp.c`](https://github.com/hcarvalhoalves/qemu/blob/pentax/hw/arm/pentax/kp.c)), and the plugin takes `model=kp`. It boots to its Normal-mode status screen and stays up.

### Boot and screens (KP)

**Verified** (QMP screendumps, `-display none`):
- `StartupMode : Normal`, `New Mode Id 259`, `New Mode Id 1` at about 0.4 s, then the status screen: M mode, 1/125, F8.0, ISO 100, the EV scale, the smart-function wheel (ISO, flash, drive, AWB), MF, DC IN and the `E000` warning, as on the K-1 II. With the launcher's NAND (no `E000`) and its empty 256 MB card the bottom row reads `JPEG [card] 16` (shots remaining), as on the K-1 II; inferred, not traced: without the NAND the `E000` warning takes that row (checked through `launch.sh`, KP 1.31).
- No shutdown: `k1hle` skips the KP's auto power off request (cause 1) as on the K-1 II, and the camera still answers keys past firmware time 120 s; `PH ON->OFF` at about 11 s is A's metering timer, which only stops A's `Temperature` log.
- MENU opens mode 74 (`Custom Image`, `AF with Viewfinder`, `AF with Live View`, ... over `Menu.jpg`), Down moves the highlight, INFO opens the control panel (shots remaining 13 with the card, date 01/01/2017), and P shows the DNG on the card with its info overlay, as on the K-1 II.

- English menus are expected. `A:\LE\LE_*.bin` and `A:\RT\RT_*.bin` are fonts, one pair per script (Latin, JP, CN_T, CN_S, KR), not language files: `LE_*` starts `LELR`, `Unicode UCS-2`, and the loader's asserts are `ptFontLoadInfo->parchDataBufferLE != NULL` / `...RT != NULL` in `LoadFontData`. The path table holds one entry {RT, LE, flags, 1} per script (KP 0x40D90884, K-1 II 0x40D100F8). Fonts load when text first needs them: the `JP` pair loads when the menu opens (just after `Menu.jpg`), on the K-1 II as well, and the Language page also loads `CN_T`, `CN_S` and `KR` to draw each language's name in its own script. The menu language is the Language setting, and it is English with the first-boot markers. Inferred: the menu needs the JP font for a Japanese label such as `Language/言語` (the firmware holds 言語 20 times, UTF-16).

With the NAND image (see [NAND](#nand-nand-image)) the modes are 259 1 / 190 1 / 74 / 259 1 2 3 1 1 / 259 1 259 4 1 190. The status screen no longer
shows E000, and playback, MENU and the capture JPEG are unchanged.

### Buttons (KP)

A's live key scan is FUN_400D2D3C (FUN_400D33C8 calls FUN_400D2600 instead only when the board revision `[0x40200824] & 0xF` is 2 or more). The two scans read three switches from different rows (F, disassembly): from board revision 2 FUN_400D2600 takes `sw_afmode`, `sw_raw` and `sw_afmdsel` (bitmap byte 1 bits 2, 4, 5) from DPU row 0 bits 5, 3, 4 instead of row 1 bit 5, row 2 bit 3 and row 1 bit 4, and `sw_flpop` from PD.0 only (row 2 bit 4 then qualifies the live-view and movie bits), so the board maps J, R and F by board ID (`PentaxKey.rev`). F, KP with the default board ID 0x0F through the launcher: J shows MF and a 3 s half-press drives nothing; F held highlights the AF area panel (before, J did nothing). The KP's switch ids, names (FUN_4037486C) and bitmap bits (location table 0x40106994) are its own, not the K-1 II's. The same host keys as the K-1 II are used where the function matches:

| Host key | KP input | Wire (0 = pressed) |
|---|---|---|
| Enter / I / M | OK / INFO / MENU | DPU row 0 bits 0 / 1 / 2 |
| Arrows | 4-way pad | row 1 bits 0-3 (left, right, up, down) |
| Backspace, Delete | `sw_erase`: delete in playback, Fx2 when shooting (toggles `Electronic Level`) | row 2 bit 7 |
| R | `sw_raw`, Fx1 (the guide shows `Fx1 → RAW+`; `Fx1 Check` in the Custom Image screen) | row 2 bit 3; row 0 bit 3 from board ID 2 |
| F | `sw_afmdsel`, the AF mode button: held, the status screen highlights the AF mode (front-dial icon) and the AF area (rear-dial icon; with `af=1`, AF.S and AUTO) | row 1 bit 4; row 0 bit 4 from board ID 2 |
| X | `sw_flpop`, the flash pop-up switch (the KP has no built-in flash): only a factory release test reads it | row 2 bit 4 below board ID 2; PD.0 |
| J | `sw_afmode`, the AF/MF lever, a toggle (starts at AF); set, the status screen shows MF | row 1 bit 5; row 0 bit 5 from board ID 2 |
| L | `sw_live`: live view on, L again off (a toggle, see Live view below) | row 2 bit 5 |
| V | `sw_movie`, a toggle like L: movie live view, V again back to stills ([Movie](#movie)) | row 2 bit 6 |
| E / G | `sw_xvavset` (EV) / green, as on the K-1 II (common keys) | DPU reg 1 bits 3 / 5 |
| S, Space, A, P | half press, full press (also half), AF, Playback: the common keys, same wires as the K-1 II (Space: A's bitmap byte 5 bits 1 and 4) | |
| `[` `]` / `,` `.` | front / rear e-dial, the common UDC counters | |
| 1-9, 0 | mode dial: AUTO, P, Sv, Tv, Av, TAv, M, B, USER1, USER2 | row 3 bits 4-7 = 3, 1, 5, 7, 6, 14, 15, 12, 2, 10 |
| Shift+3, 4, 5 | mode dial: USER3, USER4, USER5 | row 3 bits 4-7 = 11, 9, 8 (a digit dial takes Shift+0-9 as positions 10-19) |
| `;` / `'` | function dial, one position back / on: C1, C2, C3, CH/CL, HDR, AE, `--` | row 2 bits 0-2 = 4, 5, 1, 0, 2, 3, 7 |
| `-` / `=` | setting dial, one detent each way | row 3 bits 0-3, 14-step Gray code (FUN_400D252C) |

- Codes, all verified on screen: USER3 (11), USER4 (9) and USER5 (8) are on Shift+3-5 (one run: Shift+3 draws `USER3`, Shift+5 `USER5`, each with its saved mode); 13 reads as B; 0 and 4 change nothing. Function dial code 6 reads as 7 (`--`). The firmware's codes form one-bit (Gray) steps in the order above, so that is probably the physical order (inference).
- Space takes a picture (see Capture below). Before the capture fixes it turned the LCD black, the GUI stayed in mode 259 and ignored every key.
- R (Fx1) in the Custom Image screen (mode 23, footer `Fx1 Check`) used to hang the GUI (no mode, no console line, every key ignored; 5 of 5 runs). It waited at the same DspState wait as the capture: with that wait's timeout, R redraws the screen over a solid green background with an `Fx3 →` save hint, and MENU, OK and MENU work after it (modes 23, 74, 23, 74, 1). Without the timeout it still hangs (verified). The green was the check picture before the board developed stills (inferred: zeros in YCbCr). Check takes a check exposure: the console logs the capture's `NOT ADJUST BLACK BASE OFFSET` and `[DRAM]` lines, and the firmware develops it with the setting under the cursor. With the development model (see Capture) the screen shows that picture behind the OSD: the DNG's scene with `sensor-raw`, the colour bars without one (verified through `launch.sh`, with and without a DNG, with and without an earlier shot).
- F and X (verified through `launch.sh`, F held with QMP `input-send-event`): held, F highlights the AF mode panel with a front-dial icon and the AF area panel with a rear-dial icon (MF and SPOT on the default A lens; AF.S and AUTO with `af=1`); released, the screen returns. X changes nothing on screen. B's GUI asks its key object (vtable 0x40E16210) for key 0xB in the AF-area display (FUN_405D3D08, FUN_405D7698) and in a status word with the setting 0xE2 (FUN_40700740), as the K-1 II's AF mode button. Key 0x10 (`sw_flpop`) is read only by FUN_408D20A4, a factory release test (`RELEASE_TIMES` loop), so on the KP, which has no built-in flash, it does nothing in normal use. The Fx buttons are keys 10 (Fx1, R), 9 (Fx2, Backspace) and 0x14 (Fx3, `sw_xvavset` on E) (FUN_407191C8).
- Not mapped: DPU reg 1 bits 0 and 1 (ids 0x15 and 0x19) change A's bitmap but are not in B's switch translator table (0x40D976C4), so they are not mapped either. `sw_afmode` (row 1 bit 5) is not in that table either, yet it reaches the status screen (MF), so it is mapped (J). Reg 1 bit 2 is the KP's USB cable (debounced, bitmap byte 4 bit 4), so O (the K-1 II's ISO) is K-1 II only.
- Verified (QMP `sendkey ... 300`, 2-3 s apart; A's bitmap traced at FUN_400D2D3C's report call 0x400D3398, one bit per key):
  - Status screen: `[` gives 1/160 and then 1/200; `,` gives F9.0 and `.` F8.0; E highlights the EV scale; G resets to the program line (1/125, F2.8); Backspace toggles `Electronic Level`. S and A set the half-press and AF-start bits; their effect on screen was not checked.
  - Every mode-dial key draws its guide banner (`Scene Analyze Auto`, `Program AE`, ..., `USER1 HDR LANDSCAPE`, `USER2 MACRO`) and the mode letter. `'` six times walks the function dial through its positions (in USER2 MACRO: `Image Magnification`, `Grid Display`, `Outdoor View Setting`, `Continuous Shooting`, `HDR Capture`, `AE Metering`, `Disable`), and `;` goes back one. With the function dial on a position, `=` changes its value (`Continuous Shooting` L, `HDR ADV`, Custom Image `AUTO`).
  - Menus: MENU (74), Down, Right enters `AF with Viewfinder` (93), Down, OK opens the `AF Active Area` list, MENU cancels and MENU goes back (74). `]` steps through the tabs (C1 87, Setup 82), and on a top-level item Right also moves to the next tab (74 to 75). Up wraps to the last item. Right enters `Sound Effects` (152), Right goes to its page 2 (153), `,` goes back to page 1, and MENU returns to the tab (82) and exits.
  - Playback with the baseline card (a K-1 II DNG): P opens mode 190 and shows the photo (`101-2675`, RAW DNG, 1/160, F8.0, ISO 400, +0.3). INFO opens and closes the `Standard Information Display` selector. Backspace opens `Delete` / `Cancel` (mode 196), MENU cancels, and P returns to the status screen (mode 1).

### Live view (KP)

```sh
MODEL=kp FW=kp_plain.bin QMP=qmp.sock NAND=kp_nand.img QEMU=... prime-iv/emulator/run.sh 60 -plugin libk1hle.dylib,model=kp
python3 prime-iv/emulator/qmp.py qmp.sock human-monitor-command '{"command-line": "sendkey l 300"}'  # LV; L again leaves
python3 prime-iv/emulator/qmp.py qmp.sock screendump '{"filename": "/abs/path/lv.png", "format": "png"}'  # 9 s later
```

The KP GUI keeps live view only while `sw_live` reads pressed: holding the key gives mode 2 (the mode guide over the picture) and about 3 s later mode 3 (the live-view screen), and releasing it gives mode 1 and stops LV. So the board makes L a toggle: each release of L flips the line, so one press enters LV and L again leaves it (inferred: the firmware treats the line as a level; a held L cannot be expressed). It flips on the release because a held host key sends repeated key-downs (QEMU's `ui/kbd-state.c` passes autorepeat through, and the Cocoa display does not filter it) but only one release; 16 key-downs over 1.5 s and one release enter LV once.

Mocks the KP needs on top of the K-1 II's (fields of its body description in [`kp.c`](https://github.com/hcarvalhoalves/qemu/blob/pentax/hw/arm/pentax/kp.c), except the HDMAC advance below, which is common; each marked `ponytail:` in [`hw/arm/pentax/`](https://github.com/hcarvalhoalves/qemu/tree/pentax/hw/arm/pentax)):
- **Reload timer ch3 interrupt.** LV start (FUN_40673C10) arms a 120 us one-shot on timer ch3 (0x2C011030) and waits, with no timeout, for its IRQ 0x83. The board fires GIC 0x80 + n when a channel it was told to interrupt for underflows (ctrl INTE, TRG, CNTE; RELD re-arms), and drops the line when the ISR clears UF. Only ch3: with every channel live, A's 1 ms tick (ch1) and its ch7/ch8 one-shots started too, and the KP booted about 13 times slower in firmware time.
- **PPU register 0x1108** (SLVS-EC training complete bit 1, standby-in complete bit 0) reads 3; the other registers read back what the firmware wrote (the PPU's register file). The HDMAC now advances its addresses (ch1 destination, ch2 source) by each frame, for both bodies, because a read's data phase re-arms only the counts and the firmware copies the value from rxbuf + 8. Without the reply: `TRAINING COMPLETE NG`, `[LVS] SLVS-EC Training Retry NG`.
- **"Process done" interrupt**: EXIU ch 30 (GIC 0xDA) is pulsed at each LV frame end; it becomes flag 8 of LiveViewService, which each frame waits for. Without it: `[LVS] WaitForProcess() NG PATTERN:0x00000008` and `RestartImageSensor` every second.
- **Aperture ack on sub-MCU command 7**: in LV the firmware raises port 0x7E only when it is low and never clears it, so from the second aperture drive on the ack (0xD0002038 bit 7) also starts on command 7. Without it: `LiveviewApertureControl Error 2` and blank exposure values on the LV screen. Now for both bodies: once the K-1 II's LV runs AE it drives the aperture again too (see AE/AWB statistics).
- **Shutter**: with the board ID 0x0F LiveViewService drives the shutter: `k1hle`'s job 4 answers PermitShutterOpen (0x40355690, listener 0x40354E1C, `drive event 400007 (shutter open)`). The KP has no shutter-close wait to answer. The exposure values after LV are no longer blank (status screen after L, L: `1/400 F9.0 ISO 200`, F, launch.sh run).

Verified (60-80 s runs, keys from the status screen):
- **L** gives `New Mode Id 2` and then `New Mode Id 3`, with the picture under the KP's LV OSD (before the board went raw-only: the moving colour bars or the `sensor-image`) (`M`, AWB, the level gauges, the EV scale, `1/125 F8.0 ISO 100` in red, `OK LV🔍`). [`pbcheck.py`](pbcheck.py) prints `median |diff| [2, 2, 1]; mean |diff| 9.2 upright vs 113.6 turned` and `OK` on every screendump (IMK12675 preview; IMK12691 OK too).
- **L again** gives `New Mode Id 1` and the status screen. It is byte-identical to the one before LV once the exposure values are drawn again: in 3 runs at once they were blank for the first 2-6 s after the key, then identical.
- L, L, L, L (modes 2 3 1 2 3 1), then MENU (74) or P (190, the DNG, [`pbcheck.py`](pbcheck.py) OK) work as before. 3 runs at once and 1 alone all pass. The consoles have no asserts, `.cpp:` lines or timeouts. Known noise, left as is: `Frame Drop by Apetrure 1 2` twice at the start and one `[LVS3A] Live View ISO400 Gain Unadjusted!`. `[FDS] FD ERROR! (-6)` / `FAIL STOP` at the exit is gone with the AHIP model (once after a zoom then, since fixed: see [Face detection (AHIP)](#face-detection-ahip)).

### Capture (KP)

```sh
cp sd.img shot.img                                                     # a copy: the camera writes to it
MODEL=kp FW=kp_plain.bin QMP=qmp.sock D="-d guest_errors,plugin" NAND=kp_nand.img QEMU=... prime-iv/emulator/run.sh 90 \
  -plugin libk1hle.dylib,model=kp -drive if=sd,format=raw,file=shot.img
python3 prime-iv/emulator/qmp.py qmp.sock human-monitor-command '{"command-line": "sendkey spc 1000"}'  # status screen or LV
# then read a copy of shot.img as for the K-1 II (Capture (shutter) above): DCIM/102_0101/IMGP0001.JPG
```

With the board ID 0x0F ([Board ID (KP)](#board-id-kp)) CaptureBayer runs the mirror and shutter paths and `k1hle` plays them as on the K-1 II: PermitMirrorUp 0x403552E8 (request FUN_4035B108) -> 0x400001, PermitExposure 0x403554F8 (FUN_4035B274) -> 0x400004, CaptureBayer's drive waits at lr 0x40934938 / 0x40934A2C -> 0x400005 / 0x400018, PermitMirrorDown 0x403555B0 runs and its request FUN_4035B378's post to the drive task (0x4035B3E8) becomes 0x400002, then the sequence end FUN_4035564C (what CaptureBayer calls itself with ID 0) at PermitMirrorDown's return sites, or for an LV still (no mirror down) after the shutter close FUN_40355838 returns (0x40934B2C). Without the sequence end the GUI stayed in mode 259 and A stopped scanning keys. The LV still's shutter close waits with no timeout for the power hold (FUN_4070C868, StateInformation item 4) that the skipped drive task holds, so called from there it returns 1. Other hooks (rows in the table below):
- **DspState wait**: 1 ms timeout instead of none (as on the K-1 II).
- **SRIC information date** (Exif tag 0x241): not formatted, because the record an SRIC would fill is zeros and its 36-character date overflowed a 20-byte buffer.
- **JPEG rate passes** (board): compressed at the 1/8 and 1/4 output size the firmware asks for.
- **Release gate**: ReleaseCheck FUN_4045EB5C refuses while +0xED, A's release lock (CpuCoreState bit 0x21, copied at 0x4045F688), is set; `k1hle` clears it at 0x4045F68C while A has no AF sensor (`af=0`: the M100's SP line 0xD0002044 b2 reads high), as on the K-1 II. With `af=1` (the board default) A keeps it set until it focuses (AF-S, focus priority), which the KP's AF does not do yet, so a still never releases (F, launch.sh: no `drive event 400001` in VF; none in LV either); J did not switch the status screen to MF with board ID 0x0F: the revision-2 key scan reads it from row 0 bit 5 (fixed, see Buttons (KP)). Use `af=0` for KP stills until the KP AF focuses.
- **Flash pop-up switch** PD.0 (0xD0002034 b0, active low; sinu0/pentax-kp-fw, facts only): from ID 2 B reads `sw_flpop` there, and while it read 0 ReleaseCheck never released (traced). It reads 1 (flash down) and X drives it with DPU row 2 bit 4.
Not needed on the KP: the ShootingInformation guard and the port 0x7E clear.

Verified before the board went raw-only (110 s runs, `sensor-image` = the IMK12675 preview, Space held 1 s; 4 runs at once: 2 viewfinder, 1 LV, 1 colour bars):
- Viewfinder: `New Mode Id 259` (the K-1 II's 281), the review (mode 4) about 0.6 s later, then mode 1 about 1 s after that. The review screendumps show the scene under the KP's review icons (trash, `Fx3 RAW+`) and pass [`pbcheck.py`](pbcheck.py); the status screen that follows is byte-identical to the one before the shot (34de796f) until the firmware switches the LCD off (see LCD off after a viewfinder shot below). INFO wakes it, P opens mode 190 on the new file ([`pbcheck.py`](pbcheck.py) OK), P returns, MENU opens 74.
- The card gets `DCIM/102_0101/IMGP0001.JPG` (`k1hle: open C:\DCIM\102_0101\IMGP0001.JPG -> passthru`), 7,306,176 bytes in every scene run: exiftool `PENTAX KP`, `RICOH IMAGING COMPANY, LTD.`, 6016x4000, YCbCr 4:2:2, 1/125, F8.0, ISO 100, `2017:01:01 00:00:04`; `pbcheck.py IMGP0001.JPG scene.jpg` prints median [0, 0, 0] and `OK`; `fsck_msdos -n` 5 files, no errors. Colour bars: 559,144 bytes, playback [`pbcheck.py`](pbcheck.py) OK.
- In LV: L (modes 2, 3), Space: 259, 4, then 3 again with the live scene ([`pbcheck.py`](pbcheck.py) OK); L leaves to mode 1 with the status screen byte-identical to the one before LV; the same file.
- Four shots in a row (two in the viewfinder, two in LV) write IMGP0001-0004, all [`pbcheck.py`](pbcheck.py) OK; P plays the last, Left the one before.
- No asserts, `.cpp:` lines, `Exception`, `Wait NG`, `Retry` or `NG PATTERN` in the consoles. Before the fixes, in order: GUI stuck in mode 259 at the DspState wait; then `Exception detected at address 0x406accb8 ... ImageContentsWriteService ... Data Abort` (the SRIC date); then a 616 KB file encoded with the all-255 rate-pass tables (`pbcheck` median [9, 7, 9]).

### KP high-ISO NR

- The KP's firmware has the K-1 II's two high-ISO NR engines (see the capture-unit row in [What the board models](#what-the-board-models) and [ARCHITECTURE.md 4d](../firmware/ARCHITECTURE.md#4d-high-iso-noise-reduction-io_ela-and-spr-k-1-ii-stills)) at the same addresses, with the same interrupt masks, GIC lines (0x43, 0x4F) and events (0x80000031, 0x80000030) (FACT, Ghidra: ISRs FUN_406FBFD0 / FUN_406FBA24 in the dispatcher FUN_406FC64C). The board's ELA / SPR model is in the core, so it serves the KP as is.
- Run (FACT, `launch.sh` with a KP DNG, `mmio-log`, `keys=` script: Sv, Up, the rear dial `,` 15 times, OK, Space): the status screen and EXIF read ISO 3200 (1/640 F13), the readout logs `ISO 3200, gain 2.000`, B starts IO_ELA (ELAINTE 0x32, ELATRG = 1 from lr 0x40509E38) and SPR (SPRICE = 1, SPRTRG = 1 from lr 0x403BAF44), both finish on the board's model, and `IMGP0001.JPG` (6016x4000) is written. ISO 100-320 stills write neither. Which ISO first starts each engine on the KP was not traced.

### KP with `sensor-raw`

Input: a KP raw, 6112x4060, from `IKP13537.DNG`: ISO 200, black 64, Daylight, Bright, D-Range Expansion on, -1.0 EV; `sensor-image` = its 720x480 preview (before the board went raw-only); scripts in the kpraw notes' `impl` folder. The still readout copies it (see Capture: the two write channels each take every other line), the board develops it with the KP's registers (one strip, window 6022x4016 at 60,44), the RAW codec encodes it and LV is developed from it. Verified:
- JPEG, factory settings (Bright, AWB, ISO 100): `IMGP0001.JPG` 6016x4000, 7,897,717 bytes; [`pbcheck.py`](pbcheck.py) vs the DNG's preview median [32, 24, 12] (limit 24), review [36, 26, 16], playback [34, 26, 14]; framing and colours right, darker: linear mean ratio camera / board 4.1 R, 3.0 G, 3.2 B. Explanation (INF): the camera shot with D-Range Expansion (highlight correction) on, which records 1 EV under and lifts it in development, plus the DNG's BaselineExposure +0.49 EV, the K-1 II's unexplained 0.5 EV; the emulated shot is ISO 100, where the firmware applies no highlight correction. The K-1 II development's is [25, 29, 14].
- Settings reach the stills (`devcheck.py` on the JPEG): B/R 0.52 (AWB) vs 2.83 (Tungsten); chroma 10.50 (Bright) vs 0.03 (Monochrome).
- RAW (MENU, Right, Down x2 = Image Capture Settings, Right; File Format: Right, Down = RAW, OK; RAW File Format: Down x3, Right, Down = DNG, OK): PEF 27,484,413 bytes, DNG 27,745,373 bytes, both 6112x4060, dcraw decodes both to exactly the input frame; the DNG's raw strip (offset 218,144, 25,788,042 bytes) is **byte-identical to the camera's own `IKP13537.DNG`**. Their previews are the development ([34, 24, 14] vs the camera's).
- Statistics: the emulated DNG's MakerNote 0x0405 (64 x 62 blocks) equals the camera's in 3968/3968 blocks for Y, R, G, B, and the rest of the tag is equal. AsShotNeutral 0.465 / 0.566 (AWB; the camera's Daylight 0.418 / 0.564).
- LV: [`pbcheck.py`](pbcheck.py) vs the preview [34, 26, 10]; B/R 0.71 (AWB) -> 2.18 (Tungsten), chroma 10.06 (Bright) -> 1.65 (Monochrome, set from MENU).
- JPEG rate control: the KP's rate passes now sample the developed planes at 1/8 and 1/4 size; at full size the first file was 545 KB and posterized.
- Under load (4 QEMU at once) a KP sensor-raw capture used to fail: 1 of 7 skipped the review (modes 259 1 259 1) and still wrote the file; 1 of 9 asserted `m_PpuObReadComp` (CaptureBayerService.cpp:3171) and wrote no file. Cause: the host copy of the readout (two channels on the KP) ran inside the MMIO write with the virtual clock running, eating the readout's 100 ms window before the PPU OB read. Fixed: the copy now runs between `cpu_disable_ticks`/`cpu_enable_ticks`, like the RAW codec. After the fix 6 of 6 KP raw captures run 3 at once (plus one interactive QEMU) showed the review and wrote the file with no assertion; the K-1 II PEF/DNG raw captures are unchanged (strip identical to the camera's).
- Without `sensor-raw`, and with the K-1 II's raw on the KP (a 6112x4060 frame is not that file's size: not copied; LV is still developed from it): unchanged (`cap.sh`: same frames and hashes, JPEG 7,306,176 bytes [0, 0, 0]; `lvm.sh` KP B/R 0.89 / 2.05). K-1 II unchanged: `reg.sh` byte-identical, review frames and LV the same hashes as before; with its raw the JPEG pixels, review and LV equal the previous board's (A/B run), PEF/DNG round trips and the DNG strip as before, `dngstat.sh` 4096/4096.
- LV, AWB -> Tungsten in LV: LV B/R 0.95 -> 2.07 (WBGARR ramps to the preset; FACT from the MMIO log) (`inv/lvset/lvm.sh`, `devcheck.py` metrics on LV screendumps, `sensor-raw` = the raw of `IMK12675.DNG`, a K-1 II raw developed in the KP's LV).
- KP LV with `sensor-raw`, before the exposure model (now see [Exposure (KP)](#exposure-kp)): Av (key 5) ISO 3200 / 6400 (0 EV, drifting), 3200 (+2), 1/125 ISO 200 (+4), 1/15 ISO 6400 (-2); P (key 2) ISO 400 -> 800, 200 (+2), 3200 -> 6400 (-2); WBGARR 0x01A20229 -> 0x01BA027E -> 0x01C6027E. M: the meter bar moves.
- `cap.sh` (KP), after the AE/AWB statistics model: same frames, the review one shot later in one of two runs; under 4-QEMU load 3 of 9 runs failed (no review, missed playback key, boot hang), all 6 run alone or 2 at a time matched (not checked whether this predates the change).

### Exposure (KP)

Verified as described in [Exposure](#exposure) (`sensor-raw` = the raw of IKP13537, `sensor-raw-exposure=1/2000:200`):
- M, LV: the first `]` after entering LV does not register (two runs); 1/125: lines 948 gain 1.063, lens F9.51, k 7.7, Y 156.5; then slower: gain 1.38 / 1.63, k 9.9 / 11.8, Y 174 / 185; Av: 1900 lines, k 15.9 / 18.7, Y 203 / 213.
- Stills, M from LV (`l2`): 1/80 F6.3 x 19.05, JPEG 193.8; F10 x 8.01, 135.9.
- EV compensation in P, LV, then Space (`p2`; E held, rear dial 5 detents one way, then 10 back): EV 0: 1/400 F8 ISO 200, x 3.087, 117.6 (LV Y 139); EV +1.7: 1/250 F5.6, x 9.51 (+1.6 EV), 190.1; EV -1.3: 1/500 F11, x 1.092 (-1.5 EV), 57.9. The still matches its LV: ISO 200 is gain 1 at the readout and x2 in development, so its effective k is 6.2 against the LV's 5.9. Before the lens term the P still at EV 0 was x 1.5 (1 EV under its LV).
- P, LV (key 2): AE settles (gain 1.160 twice, lens F11.31, Y 138.8). Before the lens term, 24 s: lines 596 -> 588 -> 590 -> 590 (1/500 F10 ISO 200), Y 142.7 -> 141.7. Before the exposure model, AE drifted (see [KP with `sensor-raw`](#kp-with-sensor-raw)).
- Before the lens term (expo/impl): `scene-ev` +2 in P: Y jumps to 227, then AE brings it back in about 10 s (151 -> 147); back to 0: 142.
- With the exposure model as committed (verifier run): after `scene-ev` returns to 0, P AE takes about 12 s to settle.
- EV compensation in P (E held, rear dial; 6 detents one way, then 12 back): Y 142 -> 62 (1/500 F11 ISO 100, -1.3) -> 216 (1/250 F7.1 ISO 200, +1.x). The meter bar and the histogram follow.
- Before the Tv/Av report (expo/impl), P stills were x 0.50 at any EV compensation (one 0.648: an APGC gain of 1.30 written at ISO 100; that JPEG came out darker, 15.0 vs 16.9; not traced).
- ISO on the KP: no ISO key is mapped (O is ISO only on the K-1 II), but in Sv the rear dial sets it (`,` up, `.` down) and Up opens the ISO screen, where `,` steps it and OK confirms (FACT: Sv, `,` x3 gives ISO 200; Up, `,` x15, OK gives ISO 3200).

History, the host scene before the board went raw-only (`scene.jpg`, `scene-exposure=1`, as for the K-1 II):
- M (key 7), LV: 1/125 F8 ISO 100 k 0.962, Y 91.2; `]` twice: k 1.245 / 1.468, Y 102.2 / 109.6; four `[` to 1/200: k 0.649, Y 76.0. The still at 1/200 F8 ISO 100: k 0.648 (t 5066 us), JPEG 86.5.
- P (key 2), LV: AE settles (1.112-1.114 over 8 s, Y 97.5). EV compensation (E held, rear dial 3 one way, then 6 back): k 0.561, Y 71.1, then 2.69, Y 137.8; the P still from LV at 1/200 F5.0 ISO 200 +1.0 (recipe ISO 200): k 2.81, JPEG 147.3, against the LV's 2.72 and Y 138.

Histograms: the LV histogram is drawn and, with `sensor-raw`, moves with EV compensation (screendumps, the KP row of expo/impl `hist_cmp.png`); the playback Y histogram is drawn for the card's DNG (it was a flat line before), and so is the RGB view (see [Histograms](#histograms)).

### What differs from the K-1 II, and the fix for each

| Difference | Symptom before the fix | Fix |
|---|---|---|
| Image A is 3 MB, so B's reset vector is 0x40300000 (K-1 II 0x40200000) | nothing runs | `PentaxBody.entry` ([`kp.c`](https://github.com/hcarvalhoalves/qemu/blob/pentax/hw/arm/pentax/kp.c)) |
| Sub-MCU reply lengths (KP tables 0x40AA83FC / 0x40AA80A8): CpuSwitch 0x41 is 5 bytes, 0x4E 10, new command 0x53 (2); 0x75 is listed by the firmware but not answered (not in `kp_mcu`) | the KP dropped the frames: `cpu startup step 1 error!!!`, `Startup with CardDoorOpen!`, `TriggerShutDown(3)` and `Good-bye...` at 1.7 s | `PentaxBody.mcu` (`kp_mcu`: command and reply length); byte 4 of 0x41 is the cable switch / microphone jack (`jack`, default 0 = none): A's FUN_400D376C turns 1/2/3 into switch bitmap byte 16 = ~1/~5/~3, which B reads as switch ids 0x1B (a plug in), 0x3E (cable switch) and 0x3D (microphone) (bits 0/2/1, active low; B's location table 0x40AA74E0). B turns 0x3D/0x3E into press/release ids 0x44/0x45 (FUN_403753FC) and shows the jack's icon on the status screen and other GUI screens (FUN_40712DEC / FUN_40712E30) |
| SRIC chip select 0xD000201C bit 6: the K-1 II's port init (lr 0x4021ABCC) writes it high; the KP's (lr 0x40313ACC) writes 0 and raises it (lr 0x4036596C) only after the MCU start-up frames | the MCU, which answers only while the line is high, stayed silent: same door-open shutdown | `PentaxBody.sric_cs_pullup` (set by the KP): the line reads high until B first drives it high (a pull-up; inference) |
| A's key scan (FUN_400D2D3C) maps other rows, three Gray-coded dials and other reg 1 bits (see Buttons); all rows idle 0xFF | wrong keys | `PentaxBody.keys` (`kp_keys`, on top of the common keys), `keys_idle` and `dials` (`kp_dials`: Gray-code tables `kp_md/fd/sd`) |
| Firmware addresses | - | `k1hle` table `fnpcs[1]`: SRIC OK (listener 0x404E0088), first-boot markers (mode select 0x404998EC, language mode 148), auto power off (TriggerShutDown 0x404A8290), shutter open (0x40355690 / 0x40355718, listener `mdls[1].relcb` 0x40354E1C), DspState wait and SRIC date (capture, rows below) |
| LV start arms reload-timer ch3 and waits for IRQ 0x83 | L: GUI mode 2 over black for good | ch3 underflow interrupt, enabled by `PentaxBody.tmr_irqs` = bit 3 ([`kp.c`](https://github.com/hcarvalhoalves/qemu/blob/pentax/hw/arm/pentax/kp.c)) |
| LV polls PPU register 0x1108 for SLVS-EC training | `TRAINING COMPLETE NG`, sensor restarts | 0x1108 reads 3 (`PentaxBody.ppu`, `kp_ppu`); HDMAC addresses advance (both) |
| LV waits for "process done" (GIC 0xDA) every frame | `WaitForProcess() NG PATTERN:0x00000008` each second | EXIU ch 30 pulse per LV frame (`PentaxBody.lv_exiu_pulse`, set by the KP) |
| LV aperture drive never clears port 0x7E | `LiveviewApertureControl Error 2`, blank exposure values | board: the ack also starts on sub-MCU command 7 (both bodies; see the GPIO row) |
| GUI keeps LV only while `sw_live` is held | a press entered LV and its release left it | each release of L toggles the line (`PentaxKey.toggle` on the KP's L key) |
| DspState wait (flag 0x1000, lr 0x40635518, no timeout) | Space: LCD black, GUI stuck in mode 259; R (`Fx1 Check`) hung | `k1hle` WAIT hook: 1 ms timeout, as on the K-1 II (`mdls[1].dsp_lr`) |
| Exif tag 0x241 formats the SRIC information date (FUN_405EE970) into a 20-byte buffer; without an SRIC the record is zeros and the string is 36 characters | data abort at 0x406ACCB8 in ImageContentsWriteService (`Exception detected`) | `k1hle` SRDT: FUN_405EE970 returns at once (the K-1 II's FUN_4050F76C too, for its movies' MakerNote, see [Movie](#movie)) |
| JpegPipe rate passes (FUN_403B2A9C) ask for a 1/8 and a 1/4 output size (+0x1C / +0x18) and multiply the count by 64 / 16 | full-size counts made it pick the lowest quality (all-255 tables, a 616 KB file, `pbcheck` median 9) | the encoder compresses at the output size when it is smaller than the input (`PentaxBody.jpeg_rate_size`, set by the KP) |

### LCD off after a viewfinder shot

Firmware behaviour, not a board gap. About 2 s after the status screen comes back (when A logs `PH ON->OFF`, about 4 s after the release) the LCD goes black; the first key only turns it on again (MENU also opens the menu, because the key is handled normally too). FACT (MMIO logs, Ghidra, run-time traces; evidence in the investigation notes `inv/dark`): StatusDisplayMode StartMode FUN_405c03fc sets status object +0x4e at 0x405c047c to (start message +0x24 == 0x6d); the field is 0x6d when the status screen is entered from the post-shot review (mode 4 -> 1) and 0 at boot or after S alone. Its event handler FUN_405c10a4, on event 0x3fd (it arrives with A's `PH ON->OFF`, also after S alone), when +0x4e = 1 and the display is on, calls FUN_4072c178 -> FUN_406c32d4 -> FUN_406c3248 -> FUN_406c2f58 (0x200C5410 = 1, OSD area enables 0x200C7540 / 0x200C6540 = 0) and thunk_FUN_40429ce0 (next to `[PMC] LCD BackLightOn`; INF: backlight off), then sets +0x4d = 2, +0x4e = 0. A key while muted goes FUN_405c0264 -> FUN_4072c040 -> FUN_406c2e7c (display on, nothing else). S1 held also mutes the LCD (0x405c0314 off, 0x405c02e4 on at release). No user setting is read on this path. INF: event 0x3fd = the metering timer expired, and a real KP does the same (one forum user report, not checked on a body). So the board leaves it as it is. The K-1 II has the same code (StartMode 0x40715d74 compares message +0x1c with 0x6d into +0x51, 1 after a shot; handler 0x407164c0, case 0x3f7 of its jump table at 0x40716460) and now blanks the same way. FACT (Ghidra; `k1iitrace` on both bodies): the event is the power hold's end. B's GuiApplicationBase key/state handler FUN_406B9208 keeps IsPowerHoldOn() (FUN_40640648: StateInformation item 4, state byte 0 bit 7) in +0xA5; when it goes 1 -> 0 it sends message 0x11F0005 to the application, whose handler FUN_406B22C4 calls vtable slot 0x4C, FUN_4045F560: if the status mode (1) is active it posts event 0x3F7 to it. The KP runs the same chain with its own numbers: message 0x11F0007 (handler 0x404D0768, case 1 -> slot 0x4C), FUN_4049831C posts 0x3FD; traced once after a viewfinder still, in a run whose only `PH ON->OFF` came 4 s after the release. Before, the K-1 II never got the event (20 s and 38 s runs); now (launch.sh, two viewfinder stills) the power hold falls and FUN_4045F560 runs once per shot, and the LCD goes black about 2 s after the status screen returns; a key wakes it. Which change made the power hold end after the shot is not traced (INF: image A running its own release sequence).

### Board ID (KP)

[FACT: launch.sh runs, Ghidra] The KP's board-ID straps (B FUN_408F66DC: PB4 PB3 PA1 PA0 = 0xD000202C b4/b3, 0xD0002028 b1/b0, read once as inputs with pull-ups) read 0x0F, as a production body does (Development Menu7 shows `BOARD VER 0x0F`; fact from sinu0/pentax-kp-fw, facts only). Both cores print `BoardVer : 0F`. The board drives each pin only while its DDR (+0x100) bit is clear ([`io.c`](https://github.com/hcarvalhoalves/qemu/blob/pentax/hw/arm/pentax/io.c) `pentax_strap`). With it:
- P9.1 (0xD0002024 b1), the card door, read from ID 2, reads 1 (closed). P0.5, PD.1 and P9.1 all low would start the SD Writer (sinu0); P0.5 and PD.1 are the shutter and AF keys, idle high.
- The mirror and shutter position switches P3.7 / P6.2 (0xD000200C b7, 0xD0002018 b2) read 0 at rest (sinu0); the board leaves them RAM-like 0. Nothing read them in the runs below (INF: the drive task that would is skipped).
- `VALID AE SENSEOR FUNC CALL 1`: the AE-sensor services start without `k1hle`'s former BID job.
- Verified (launch.sh, `af=0`, colour bars): P, viewfinder still (modes 259, 4, 1; drive events 400001, 400004, 400005, 400018, 400002; a JPEG), L (2, 3; `400007 (shutter open)`), LV still (259, 4, 3; a JPEG), L (1: the status screen shows `1/400 F9.0 ISO 200`, not blank), playback of both.
- `board-id=N` (0-15) sets another value; 0 takes the firmware's ID-0 paths (no mirror or shutter drives, AE-sensor services off: blank viewfinder P / Tv / Av readouts). The K-1 II drives no strap (reads 0, which its firmware treats as a normal board; its special value is 10).

### Open problems (KP)

- KP stills with `af=1` (the default) released at last: `k1hle`'s KP release gate now clears A's release lock (ReleaseCheck `+0xed`) regardless, not only with `af=0` (fork `8e74489`), so a default KP (`af=1`, board 0x0F) takes a still (F: a viewfinder still wrote `IMGP0001.JPG`). `ponytail`: this drops focus priority on the KP (it releases whether or not AF reached the subject); the proper fix is the KP line picture, below. `af=0` still works too.
- `Exposure is Canceled!` (CaptureP) is printed at every still with the board ID 0x0F, and `Assertion failed : ' LastCommand_StandbyExposure==false '` twice at a viewfinder still; the file is written and the review shown. Not traced.
- `Frame Drop by Process` once or twice at LV start (every pass before the B2Y timing fix, see [Performance](#performance)).
- USER3-5 on the mode dial have no key.
- Fixed: e-dial detents were lost (F held with a dial seemed not to change the AF mode or area; in M the dials seemed dead). Cause (FACT, board traces of the UDC reads, A's key report at 0x400D3398, B's read of the shared report 0x41300020 and the IPCU writes): A reads the dial count once and puts the detent in two successive key reports (bitmap bytes 8 / 9); B takes a detent only when two reports in a row carry it (KP B: report snapshot 0x40571978, key dispatcher 0x404EEAA4). A sends each report through IPCU mailbox 1 (board writes at +0x180..+0x194, mailbox = (offset - 0x100) / 0x80) and first waits up to 100 ms for B's ack of the previous one (0x400AF08C, the wait timer FUN_4003CAE8 / FUN_4003E90C on reload timer UF), but the board read UF always set, so A did not wait and overwrote messages B had not read yet (241 send timeouts in one run; B's ack latency 7 us median, 54 us max). Now UF is modelled ([`soc.c`](https://github.com/hcarvalhoalves/qemu/blob/pentax/hw/arm/pentax/soc.c), fork 185c05c). Verified (`keys=`, `af=1`): M: 3 x `[` and 2 x `,` give 1/250 F10 (before: 1/200 F10); Sv: 3 x `,` give ISO 200; F + `[` AF.S -> AF.C; F + `,` changes the AF area; the still is written; K-1 II (colour bars, P): 2 x `[` and 1 x `,` give 1/80 F7.1, against 1/125 F8.0 with no dial, and the 7360x4912 still is written.
- The SRIC is not modelled: `KB581s.bin` is served and the result is forced OK, as on the K-1 II.
