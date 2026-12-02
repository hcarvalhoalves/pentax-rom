# PRIME IV: K-1 Mark II and KP

The K-1 Mark II and the KP are built on the same Milbeaut PRIME IV system-on-chip, a dual Cortex-A9 that runs two firmware images side by side. Image A controls the body, and image B runs the GUI and the imaging pipeline. The emulator runs the unmodified firmware: both cores boot their RTOS, and the rear LCD shows the camera's own screens. The host keyboard drives the body buttons and dials.

What the firmware does is in [ARCHITECTURE.md](firmware/ARCHITECTURE.md); what the emulator models and how is in [EMULATION.md](emulator/EMULATION.md). The commands below run from the repository root.

## Quick start

You need a firmware update zip from Ricoh's site and, optionally, any DNG shot on the same body. Clone with a plain `git clone`, then `git submodule update --init --depth 1 qemu` (QEMU is a submodule, `qemu/`; the launcher runs that line itself if needed). Avoid `git clone --recursive`, which also fetches QEMU's own nested submodules (gigabytes), and keep `--depth 1`: without it git fetches QEMU's full history. One line boots it, with the LCD in a window:

```sh
./launch.sh k1II_v251.zip IMGP0001.DNG    # PENTAX K-1 Mark II (firmware 2.51)
./launch.sh kp_v131.zip    IMGP0002.DNG    # PENTAX KP (firmware 1.31)
./launch.sh kp_v131.zip                    # no DNG: the sensor shows colour bars
```

[`launch.sh`](../launch.sh), the repository's single entrypoint, recognises PRIME IV and hands over to [`launch-prime-iv.sh`](emulator/launch-prime-iv.sh), which picks the body from the firmware and refuses a DNG from another model. The first run takes a minute or two: it builds QEMU and the plugin from `qemu/`, the project's [fork of QEMU 11.0.0](https://github.com/hcarvalhoalves/qemu/tree/pentax/), and caches the build with everything else in `~/.cache/pentax-rom`:
- the firmware image and its A: drive;
- the NAND image, which keeps the camera's settings between runs;
- an SD card, holding the DNG if one was given on that first run;
- the DNG's raw frame as the image sensor, for live view and shots, and its EXIF exposure. Without a DNG, the board makes colour bars as a raw frame of the body, so live view and shots (JPEG and raw files) show them, developed by the firmware.

Later runs start at once (after a `qemu/` change, ninja rebuilds only what changed). It needs python3, unzip, cc, pkg-config with glib, git and ninja, plus exiftool and dcraw for a DNG; the SD card step uses macOS's `hdiutil`, or a python FAT32 writer elsewhere. `QEMU_DIR=` reuses a tree of the fork you already built. `MACHINE_OPTS=` adds machine options, for example `MACHINE_OPTS=af=1,scene-focus=300 ./launch.sh k1II_v251.zip` (the options are listed in [EMULATION.md](emulator/EMULATION.md)). After `git pull`, run `git submodule update --depth 1 qemu` so the launcher's ninja step builds the new board. The guest runs on a deterministic clock by default (QEMU `-icount`: virtual time counts instructions instead of following the host), at about 0.85-0.9 of real time; `ICOUNT=off` runs it on the host clock ([Clock](emulator/EMULATION.md#clock-icount)).

Then use the keyboard as the camera's buttons:
- M opens the menu, and the arrows and Enter move around it.
- L turns live view on and off; in live view Enter magnifies and the arrows pan.
- Space takes a picture, and P plays it back.
- `[` `]` and `,` `.` turn the front and rear dials.
- Q switches the camera off and saves its settings.

The [full key map](#keys) is below.

| | Status screen | Menu | Live view |
|---|---|---|---|
| **K-1 Mark II** | ![K-1 II status screen](docs/img/k1-status.png) | ![K-1 II menu](docs/img/k1-menu.png) | ![K-1 II live view](docs/img/k1-lv.png) |
| **KP** | ![KP status screen](docs/img/kp-status.png) | ![KP menu](docs/img/kp-menu.png) | ![KP live view](docs/img/kp-lv.png) |

These are screendumps of the emulators started with the line above, firmware unmodified. Live view shows the sample DNGs developed by the camera's own firmware.

## What works

- Boot to the status screen, the menus, and every body button and dial, on both bodies.
- **SD card:** it is mounted, and playback shows the photos on it, DNGs included.
- **Live view and capture:** a mock image sensor feeds live view, and the shutter takes a picture that the firmware writes to the card as a JPEG, PEF or DNG. The magnified view (OK) shows the crop the firmware asks for, and the face-detection loop runs on each frame: the board finds face candidates in the picture with the firmware's own frontal classifier (or takes the ones given in `scene-faces`), and the firmware draws the face frame on the faces it confirms (`af=1`). V switches to movie live view and Space records a movie: the board stands in for the H.264 codec's CPU, and the firmware writes a MOV that plays on a computer (the picture as a 16 x 16-pixel mosaic, silent sound).
- **Development:** given the raw data of one of the body's own DNGs (`sensor-raw=`), the firmware develops the shots and live view itself. White balance, Custom Image and D-Range settings change the picture, and the firmware's AE/AWB statistics are computed from the raw. A DNG shot's raw data is byte-identical to the camera's own file.
- **Internal flash:** a NAND image (`nand-image=`) clears the `E000` warning and keeps settings across runs. Host key Q is the main switch: the camera shuts down and saves its settings.

[TODO.md](../TODO.md) is the checklist of what is done and what is next. What is modelled, what is mocked and what is still missing is in [EMULATION.md](emulator/EMULATION.md), section Status, with the details per body in "PENTAX K-1 Mark II 2.51" and "PENTAX KP 1.31".

## How the two machines are built

The fork adds [`hw/arm/pentax/`](https://github.com/hcarvalhoalves/qemu/tree/pentax/hw/arm/pentax) to QEMU: one shared core for Milbeaut PRIME IV bodies, plus one small file per body.

- **The core** models the system-on-chip and the camera hardware around it:
  - timers, inter-core mailboxes, UARTs and I2C;
  - the link to the body's sub-MCU, GPIO, and the button and dial expander;
  - SD and NAND;
  - the LCD controller and scan-out;
  - the 2D copy and resize engines, and the JPEG and RAW codecs;
  - the image-pipeline units (sensor readout, development, AE/AWB statistics);
  - the mock sensor.
- **Each body** is a `PentaxBody` description in [`k1ii.c`](https://github.com/hcarvalhoalves/qemu/blob/pentax/hw/arm/pentax/k1ii.c) or [`kp.c`](https://github.com/hcarvalhoalves/qemu/blob/pentax/hw/arm/pentax/kp.c). It holds:
  - the firmware's entry point;
  - the key matrix and dial codes;
  - the sub-MCU replies, and the replies of the accelerator chip that sits between the sensor and the SoC;
  - a few quirk flags.

  The core never tests which body it is running. Every difference is data in the description.
- **Both machines** take the same options: `sensor-raw`, `sensor-raw-exposure`, `scene-ev`, `scene-faces`, `af`, `scene-focus`, `nand-image`, `mmio-log`, `osd-top` and `honor-force`.

A new body on the same chip (K-70, KF, ...) needs only a new body file, its description filled in from that body's firmware, plus a table for the plugin. EMULATION.md, "Machines and adding a body", has the recipe.

The [`k1hle`](https://github.com/hcarvalhoalves/qemu/blob/pentax/contrib/plugins/k1hle.c) TCG plugin does the few jobs that are not hardware: it serves the A: drive from the extracted files, and it stands in for the parts of the boot that need hardware not modelled yet, such as the shake-reduction chip. It hooks firmware addresses, so it takes `model=k1|kp`.

## Manual setup

The steps `launch.sh` automates. Build QEMU and the plugin from `qemu/` (details in [EMULATION.md](emulator/EMULATION.md), Build):

```sh
git submodule update --init --depth 1 qemu
prime-iv/emulator/qemu-build.sh qemu    # configure once, then ninja; prints QEMU_DIR=.../qemu/build
```

Program a body's NAND with its firmware (K-1 II update file `fwdc240b.bin`, KP `fwdc232b.bin`). The board boots from the NAND only, so this is the camera's flash, laid out as the camera's own update writes it (the firmware, drive A:, and new B:, E: drives with the ADJUST_GENERAL record that clears E000):

```sh
python3 prime-iv/emulator/nandfw.py write k1ii_nand.img fwdc240b.bin   # new image, or reprogram one (settings kept)
python3 prime-iv/firmware/pdecomp.py fwdc240b.bin k1ii_plain.bin       # the flat image, for disassembly (VA 0x40000000)
```

Run it with the LCD in a window:

```sh
qemu/build/qemu-system-arm -M pentax-k1ii,nand-image=k1ii_nand.img \
  -display cocoa -monitor none -serial file:console.txt \
  -plugin qemu/build/contrib/plugins/libk1hle.dylib,model=k1 [-drive if=sd,format=raw,file=sd.img]
```

The board refuses `-bios` and `-kernel`, and a NAND with no firmware does not boot (an error, exit 1). For the KP, use `-M pentax-kp`, its own files and `model=kp`. [`prime-iv/emulator/run.sh`](emulator/run.sh) wraps the same command line for scripted runs (`MODEL=k1|kp`, `NAND=`).

## Keys

The host keyboard is the camera's buttons and dials; QMP `sendkey` works too.

| Key | Both bodies |
|---|---|
| Enter / I / M | OK / INFO / MENU |
| Arrows | 4-way pad |
| P | Playback |
| L | Live view on/off |
| V | Movie switch (K-1 II still/movie lever, KP `sw_movie`): movie live view on/off; in movie mode Space starts and stops recording |
| S | Shutter half press |
| Space | Shutter full press (also half) |
| A | AF button |
| J | AF/MF lever, a toggle (starts at AF); AF needs the `af=1` machine option |
| E / G | EV compensation / green button |
| Backspace, Delete | Erase (delete in playback; on the KP also Fx2 when shooting) |
| `[` `]` | Front e-dial, one detent down / up |
| `,` `.` | Rear e-dial, one detent down / up |
| 1-9, 0 | Mode dial positions (K-1 II: P, Sv, Tv, Av, TAv, M, B, X, USER1, USER2; KP: AUTO, P, Sv, Tv, Av, TAv, M, B, USER1, USER2) |
| Q | Main switch: off runs the camera's shutdown, which saves settings to the NAND image |

| Key | K-1 Mark II only |
|---|---|
| O | ISO button |
| H | GPS button (reaches the firmware; no GPS fix is modelled) |

| Key | KP only |
|---|---|
| R | Fx1 (RAW+) |
| F | AF mode select |
| X | Flash pop-up |
| `;` `'` | Function dial, one position back / on (C1, C2, C3, CH/CL, HDR, AE, `--`) |
| `-` `=` | Setting dial, one detent each way |
| Shift+3, 4, 5 | Mode dial USER3, USER4, USER5 |

Details, including which wire each key drives, are in EMULATION.md, Buttons (host keyboard), Buttons (K-1 II) and Buttons (KP).

**The image sensor takes raw data only:** `launch.sh` turns its DNG argument into the body's raw frame (`sensor-raw=FILE`) and exposure (`sensor-raw-exposure=`); by hand, make the frame with `dcraw` (the command is in EMULATION.md, Board options). Live view, metering and stills are all developed from it; without it the board uses colour bars in the same format.

## Layout

[`qemu/`](https://github.com/hcarvalhoalves/qemu/tree/pentax/): the project's fork of QEMU (branch `pentax`, on QEMU 11.0.0), a shallow submodule.

- The board is [`hw/arm/pentax/`](https://github.com/hcarvalhoalves/qemu/tree/pentax/hw/arm/pentax): the PRIME IV core and one file per body (EMULATION.md, "Machines and adding a body").
- The plugins are in [`contrib/plugins/`](https://github.com/hcarvalhoalves/qemu/tree/pentax/contrib/plugins): [`k1hle.c`](https://github.com/hcarvalhoalves/qemu/blob/pentax/contrib/plugins/k1hle.c), the plugin the GUI needs (see How the two machines are built), and [`k1iitrace.c`](https://github.com/hcarvalhoalves/qemu/blob/pentax/contrib/plugins/k1iitrace.c), a trace tool. ninja builds both.
- Fixes to QEMU itself (macOS timer precision, SD card speed, ADMA2 addresses) are separate commits under the board's, so each can go upstream on its own.
- To work on it: edit in `qemu/`, which is a normal QEMU tree; commit on the fork's `pentax` branch and push it; then commit the submodule bump here (`git add qemu`). `launch.sh` rebuilds from whatever `qemu/` holds.

[`prime-iv/`](./): this tree.

- `firmware/`: the analysis.
  - [ARCHITECTURE.md](firmware/ARCHITECTURE.md) covers the boot, the RTOS, the split between the two cores, the memory map, the peripherals and the imaging pipeline, with a section on how the KP differs.
  - [`pdecomp.py`](firmware/pdecomp.py) decompresses a firmware update file into the flat image the camera runs.
  - [`decomp.py`](firmware/decomp.py) searches a Ghidra C export (function bodies, callers, references) with ripgrep ([ARCHITECTURE.md](firmware/ARCHITECTURE.md#tools)).
  - [`respkg.py`](firmware/respkg.py) extracts the A: drive files (menus, fonts, JPEG resources, sensor-shift firmware) from it.
  - `notes/` holds the service-call, task, shared-variable and register tables.
- `emulator/`: running it.
  - [EMULATION.md](emulator/EMULATION.md) covers the build, the run, the key map, and what the board models and how, first for every body, then for the K-1 Mark II and the KP.
  - [`launch-prime-iv.sh`](emulator/launch-prime-iv.sh) is the PRIME IV part of the root [`launch.sh`](../launch.sh), which boots a body in one line (see Quick start); [`run.sh`](emulator/run.sh) is the scripted, headless runner.
  - [`qmp.py`](emulator/qmp.py) sends keys and takes screendumps.
  - [`mksd.sh`](emulator/mksd.sh) builds SD-card images, and [`mknand.py`](emulator/mknand.py) builds the NAND image.
  - [`pbcheck.py`](emulator/pbcheck.py) and [`rawdec_check.py`](emulator/rawdec_check.py) are checks.
  - [`fwupdate_test.py`](emulator/fwupdate_test.py) is the PRIME IV backend of the root [`fwtest.py`](../fwtest.py), and [`nandfw.py`](emulator/nandfw.py) programs an update file into a NAND image as the camera's update does (the board boots only from the NAND) and reads back what is flashed.
- `patches/`: firmware patches and [`apply.py`](patches/apply.py), the PRIME IV backend of the root [`patch.py`](../patch.py) ([README](patches/README.md); the workflow for every body: [PATCHING.md](../PATCHING.md)).
- The two machines and the plugin are in the `qemu/` fork (above).
- `docs/img/`: the screenshots above.

Firmware files, decrypted images, extracted parts and raw files are not in the repository. Use the update files from Ricoh's site. The screenshots in `docs/img/` show the firmware's own user interface.
