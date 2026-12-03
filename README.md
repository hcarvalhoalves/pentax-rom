# PENTAX ROM Firmware Emulator Project

The goal of this project is to document and emulate the firmware of every PENTAX camera. With the firmware running in an emulator, custom firmware patches can be tested without risking a camera. The project should also serve as a reference for other cameras built on the same Milbeaut image processors, which Fujitsu designed and Socionext now makes.

## Why this project exists

This is a non-profit project, made out of love for PENTAX cameras by someone who uses and cares about them. Its aims are:
- to document how these cameras' firmware and hardware work;
- to help with their repair, in the spirit of right-to-repair laws;
- to help owners keep using cameras that are out of warranty and no longer made.

The repository contains no copies of PENTAX firmware, ROM images or their extracted resources. You supply your own firmware update files, downloaded from the manufacturer, and the tools here only read them. The only material from the cameras in the repository is a few screenshots of camera screens, taken in the emulator, to illustrate the documentation. Nothing here is meant to infringe anyone's intellectual property; see [Trademarks and affiliation](#trademarks-and-affiliation).

## Cameras

The work is split by processor generation, one directory each. Each directory's README has its tools, how to use them and what is known.

| Body | Firmware | Architecture | CPU | Status | Directory |
|---|---|---|---|---|---|
| PENTAX K-1 Mark II | 2.51 | PRIME IV[^iv] | dual ARM Cortex-A9, REALOS | Documented and emulated (`-M pentax-k1ii`) | [`prime-iv/`](prime-iv/) |
| PENTAX KP | 1.31 | PRIME IV[^iv] | dual ARM Cortex-A9, REALOS | Documented and emulated (`-M pentax-kp`) | [`prime-iv/`](prime-iv/) |
| PENTAX K-3 II | 1.12 | PRIME III[^iii] | ARM Cortex-A9, T-Kernel | Firmware tools and first notes | [`prime-iii/`](prime-iii/) |
| PENTAX K-5 II | 1.07 | PRIME II[^ii] | Fujitsu FR (two) + Cortex-M | Firmware tool and first notes | [`prime-ii/`](prime-ii/) |
| PENTAX K10D | 1.31 | PRIME[^i] | Fujitsu FR (two) | Firmware tool and first notes | [`prime/`](prime/) |

[^iv]: **PRIME IV.** A Milbeaut system-on-chip with two Cortex-A9 cores, each running its own firmware image on REALOS: image A controls the body, image B runs the GUI and the imaging pipeline. The emulator runs it unmodified, up to the rear LCD and the menus.
[^iii]: **PRIME III.** Ricoh's marketing name for the K-3 / K-3 II engine; which Milbeaut part is behind it is not yet confirmed in the firmware. An ARM Cortex-A9 running T-Kernel, with an XOR-obfuscated update file; it needs a new machine, not a new body file.
[^ii]: **PRIME II.** Ricoh's marketing name for the K-5 / K-5 II engine, likely a Fujitsu Milbeaut M-5 (inference). The K10D design one generation on: two Fujitsu FR CPUs plus a Cortex-M shake-reduction MCU, three processors in all.
[^i]: **PRIME.** The first generation, a Fujitsu Milbeaut M-4 (MB91680 or MB91683 per prior work; not confirmed in the firmware) in the K10D (2006). Two big-endian Fujitsu FR CPUs, no ARM; emulating it needs an FR CPU target in QEMU.

The top level holds:
- `prime-iv/`, `prime-iii/`, `prime-ii/`, `prime/`: one tree per generation, each with `firmware/` (tools and `ARCHITECTURE.md`) and, once emulated, `emulator/` and `docs/`;
- [`launch.sh`](launch.sh): the launcher, one line from a firmware zip to the emulated body;
- [`patch.py`](patch.py) and [`fwtest.py`](fwtest.py): patch a factory firmware zip and vet the result on the emulated camera, for every body ([PATCHING.md](PATCHING.md)); [`detect.py`](detect.py) recognises a firmware for all three; [`devmenu_card.py`](devmenu_card.py) puts the Development Menu files on a mounted SD card (K-1 Mark II and KP; [Debug menu](prime-iv/firmware/ARCHITECTURE.md#debug-menu-development-menu));
- `qemu/`: the QEMU fork, a submodule;
- [TODO.md](TODO.md): the checklist of what is done and what is next, per generation.

## QEMU fork

The emulator lives in `qemu/`, a shallow submodule pointing at the project's [fork of QEMU 11.0.0](https://github.com/hcarvalhoalves/qemu/tree/pentax/) (branch `pentax`). The machines of every generation live there, under [`hw/arm/pentax/`](https://github.com/hcarvalhoalves/qemu/tree/pentax/hw/arm/pentax), with the plugins in [`contrib/plugins/`](https://github.com/hcarvalhoalves/qemu/tree/pentax/contrib/plugins). Clone with a plain `git clone`, then `git submodule update --init --depth 1 qemu`; avoid `git clone --recursive`, which also fetches QEMU's own nested submodules (gigabytes). [`launch.sh`](launch.sh) runs that line itself if needed and builds QEMU from `qemu/`.

## Run

[`./launch.sh FIRMWARE.zip [SAMPLE.DNG]`](launch.sh) is the single entrypoint for every emulator: it recognises the body and architecture from the firmware update file and hands over to that architecture's launcher (today [PRIME IV](prime-iv/README.md#quick-start); the others say they are not emulated yet and point to their README).

Every run starts from a flashed internal NAND, as a body does: the emulated camera boots only from its NAND (no firmware loaded around it). `launch.sh FIRMWARE.zip` means "a camera with this firmware installed": it programs the body's NAND with the zip's update file, the way the camera's own updater lays it down, when the NAND holds other firmware (settings and card kept), and leaves it alone otherwise. `NAND_KEEP=1 ./launch.sh FIRMWARE.zip` boots the NAND exactly as it is, e.g. after an update on the emulated camera. The pre-loader that decodes the NAND at power-on is not in any firmware image; the board models it (see [prime-iv/emulator/EMULATION.md](prime-iv/emulator/EMULATION.md#boot-from-the-nand)).

To patch a firmware and test the patched file on the emulated camera before flashing a body, see [PATCHING.md](PATCHING.md): `./patch.py FACTORY.zip PATCH...` and `./fwtest.py --update-fw OUT.zip`, which runs the whole update cycle: boot the old firmware from the NAND, update, boot the new one from the NAND.

## License

The project's own work (the QEMU board and the plugins in [the fork](https://github.com/hcarvalhoalves/qemu/tree/pentax/), the scripts and tools, and the documentation) is licensed under the GNU General Public License, version 2 or (at your option) any later version; see [LICENSE](LICENSE). That matches QEMU, which the board is part of. The PENTAX firmware, its screens and resources are Ricoh Imaging's and are not included.

## Trademarks and affiliation

PENTAX is a trademark of its owners. The PENTAX camera business belongs today to Ricoh Imaging Company, Ltd. (part of Ricoh Company, Ltd.), and earlier belonged to HOYA Corporation and, before that, to Asahi Optical Co., Ltd., later PENTAX Corporation. Other names mentioned here, such as Fujitsu, Socionext and Milbeaut, are trademarks of their respective owners. They are used only to identify the products this project documents.

This project is independent. It is not affiliated with, endorsed by, sponsored by or connected in any way to Ricoh, HOYA, PENTAX, Fujitsu, Socionext or any of their companies.
