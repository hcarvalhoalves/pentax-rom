# Patching PENTAX firmware

Two tools at the repository root cover every body: [`patch.py`](patch.py) bakes
patches into a factory firmware update zip, and [`fwtest.py`](fwtest.py) vets
the result by letting the emulated camera flash it through its own update path.
Both read the update file's header ([`detect.py`](detect.py), the same rules
[`launch.sh`](launch.sh) uses) and hand the work to that generation's backend.
Today PRIME IV has both (K-1 Mark II 2.51, KP 1.31); the other generations
answer that they have no backend yet.

What is specific to a generation lives with it: for PRIME IV, the patch list
and patch format in [prime-iv/patches/README.md](prime-iv/patches/README.md),
what the camera checks and what the emulator proved in
[Flashing a real body](prime-iv/patches/README.md#flashing-a-real-body), and
the emulated update in
[EMULATION.md, Firmware update](prime-iv/emulator/EMULATION.md#firmware-update-kp).

## 1. Make a patch set

```sh
./patch.py kp_v131.zip --list                     # the patches for this body that apply
./patch.py k1II_v251.zip seasonal_custom_image    # -> k1II_v251_seasonal_custom_image.zip
./patch.py kp_v131.zip seasonal_custom_image log_custom_image -o kp_custom.zip
```

`patch.py FACTORY.zip PATCH [PATCH...] [-o OUT.zip]` applies the patches in the
order given (a set) and writes a zip that installs like a factory one. Patch
names are per body: PRIME IV keeps each camera's patches in its own folder
(`prime-iv/patches/k1/`, `prime-iv/patches/kp/`), and naming another camera's
patch fails with a message saying whose it is. The
backend refuses, writing nothing, a patch made for another firmware (its
original bytes do not match), two patches of a set that change the same byte or
file, any output that would fail the camera's own update checks, and (PRIME
IV) any output whose stream leaves the factory envelope, the shape every
factory file's stream has and the only one the emulated camera boots
(`VERIFY failed: the stream is outside the factory envelope
(prime-iv/firmware/envelope.py): E3: ...`, naming the rule; the rules are in
[ARCHITECTURE.md, The pre-loader](prime-iv/firmware/ARCHITECTURE.md#the-pre-loader-boot-rom--ipl-what-is-known);
`prime-iv/firmware/envelope.py FIRMWARE...` checks any file). It prints
the effective change and the output's update-file SHA-256. Start from the
factory zip downloaded from Ricoh, never from an earlier output.

## 2. Vet it on the emulated camera

```sh
./fwtest.py --update-fw kp_custom.zip            # headless, about a minute
./fwtest.py --update-fw kp_custom.zip --display  # watch the camera's update screens
./fwtest.py --update-fw kp_custom.zip --manual   # drive the update screen yourself
```

`fwtest.py --update-fw FIRMWARE [--boot-fw ZIP] [--display] [--manual] [--keep]`
takes the file under test, an update zip or a bare update `.bin`, as `--update-fw`.
PRIME IV first checks its stream against the factory envelope
(`fwtest: factory envelope (envelope.py): pass`); a file outside it fails at
once with the rule (`fail: envelope: E8: ...`), before any emulator stage,
since the emulated camera would refuse to boot it.
The emulated camera boots only from its NAND, as a body does, so the test is a
body's whole update cycle, in three stages:

1. **boot_before**: a fresh NAND is programmed with the `--boot-fw` firmware
   (the one already on the camera's flash) the way the camera's own updater
   lays it down (`prime-iv/emulator/nandfw.py write`), and the camera boots it
   (the launcher's first-boot setup reaches the status screen). The board's
   decoded image must be `--boot-fw`'s. With `FIRST_BOOT=skip ./fwtest.py ...`
   no setup runs (about 20 s less): the plugin sets the first-boot flags and
   skips auto power off instead (see [launch.sh](launch.sh)), and this stage
   checks the booted image up to the update screen. Don't use it to vet a
   patch to the startup mode select or the power-off path: both are hooked.
2. **update**: FIRMWARE goes on a fresh card, the camera powers on with MENU
   held and runs its own user update, which flashes the NAND.
3. **boot_after**: the camera restarts from the NAND exactly as the update
   left it (no programming) and must boot FIRMWARE's image, reach the status
   screen and take a viewfinder still, with no assertion or `ERROR` line.

`--boot-fw` is any firmware zip for the same
body, patched or not: the default is the factory zip in the repository root
(recognised by its update file's sha256 in the backend's `FACTORY` list, so a
patched zip is never taken by default), and a patched `--boot-fw` tests that a
patched camera still updates, e.g. back to stock:
`./fwtest.py --update-fw kp_v131.zip --boot-fw kp_v131_seasonal_custom_image.zip`.
The report's `boot_fw` line names it and whether it is a
factory file. `--manual` hands you stage 2 only (the update screen); stages 1
and 3 stay scripted. Everything runs in
a private cache under `$TMPDIR`; your emulated camera's settings and card in
`~/.cache/pentax-rom` are not touched (only the QEMU build is shared). The
cache is removed on PASS unless `--keep`, and kept on a FAIL for its
`console.txt`. A run takes about 80 s (PRIME IV, headless).

### Reading `FIRMWARE.tested.txt`

Written next to FIRMWARE after every run, PASS or FAIL; exit status 0 = PASS.
The first block is the same for every generation:

| Field | Meaning |
|---|---|
| `result` | PASS or FAIL; a FAIL adds one `fail:` line per reason |
| `tested_at` | UTC time of the run |
| `update_fw`, `update_fw_sha256` | the file you gave, and its hash: check it is the file you will flash |
| `generation`, `update_file_size`, `update_file_sha256` | the update file inside it |
| `boot_fw` | the firmware zip the camera ran, its hash, and which factory file it is (or "not a factory file") |
| `repo_commit`, `qemu_commit` | the tools and the emulator (`(dirty)`: uncommitted changes; `QEMU_DIR` if a separate build ran) |
| `mode`, `wall_seconds` | scripted or manual, headless or display; how long it took |

Then the backend's own fields. PRIME IV: `body`, `update_file` (the name the
camera wants on the card), the decoded image's size and hash, `camera_checks`,
`factory_envelope` (pass, or the rule the stream breaks); one line per stage: `boot_before` (the `--boot-fw` zip
the NAND was programmed with, the image sha256 the board booted and the
virtual time of the status screen), `update` (the updater's last line and its
virtual time), `nand` (the NAND holds exactly what the updater should have
written), `sub_mcu`, `boot_after` (the image sha256 the board booted from the
updated NAND, which must be the file's, the status screen's virtual time, the
still, and whether E000 showed); then `icount`, `keys`, "What this proves" and
the updater's key console lines.

**E000 after the update fails the test.** The user update writes the
factory record ADJUST_GENERAL back from its backup file `E:\Adjust.bin`, so
the emulated NAND keeps the two equal, as a body's factory data does; an
updated NAND that boots with E000 means the update lost that record.

**The sub-MCU verdict is decided from the run, not assumed.** A body's
sub-MCU (PRIME IV: the body controller reflashed over CpuCom during the update)
must succeed: the run must log the board's sub-MCU update request and done
lines, with a sub-MCU flash equal to the file's decoded sub-MCU image, no
`com err` and no block retry the board logged (the camera ends in `ERROR`
after a retry although its log says `user fw update complete!`). A run with
no request line fails too: the step was skipped.

A PASS says the emulated camera accepted the file, wrote it byte for byte,
and then booted it from its NAND and took a still. Booting from the emulated
NAND proves the flashed stream is where the updater's map says and decodes
to the file's image with the decoder the project models; the real pre-loader
(boot ROM / IPL) is not in any firmware image, so its decoder is modelled
(it decodes as `pdecomp.py` does), not the real one. A PASS does not say the
patch does what it should: boot the output with `./launch.sh OUT.zip` and
check the feature.

## 3. Flash a real body, in stages

Nothing made here has been flashed to a real camera yet. Read the generation's
notes first (PRIME IV:
[Flashing a real body](prime-iv/patches/README.md#flashing-a-real-body), with
the update key, file name and recovery paths for each body). The order, each
step only after the one before worked on the body:

1. **Stock reflash**: the factory update file, through the camera's own update.
   Proves the procedure (card, file name, power, key at power-on).
2. **No-op repack**: `./patch.py FACTORY.zip noop_repack` (where the
   generation has one). PRIME IV writes the factory update file itself
   (same sha256), so this step is a second stock reflash; check the hash and
   skip it if you like.
3. **Small patch**: the patch that redoes the fewest blocks (PRIME IV: K-1 II
   `seasonal_custom_image`, KP `log_custom_image`). The first stream of ours:
   PRIME IV copies every factory stream block verbatim except the one or few
   the patch reaches, which become stored blocks (a form every factory stream
   already holds). **A real risk, not a dry run**: if the boot loader cannot
   decode it the camera does not boot, and the update screen that would let
   you reflash lives in the image that no longer boots; expect a service
   centre.
4. **The full patch or set.**

Each file: `fwtest.py` PASS first, and flash exactly the file whose
`update_fw_sha256` the report shows. Keep the camera powered (adapter or a full
battery) until it says it is done: a power cut while it writes the flash most
likely leaves nothing bootable. Before going back to stock, undo any setting
only the patch knows (PRIME IV KP `seasonal_custom_image`: select a stock Custom
Image look first).

## Adding a generation

A generation `<arch>` (a directory such as `prime-iii/`) joins by adding two
Python modules, found by path in [`detect.py`](detect.py)'s `BACKENDS`; it
needs its header rule in `detect.generation()` already (the one `launch.sh`
uses). The frontends own the command line, detection, hashing, the report
format and its common fields, and git; a backend owns everything about its
generation and returns data.

- `<arch>/patches/apply.py` (patch backend):
  - `available(fw) -> [(name, description)]`: the patches that apply to the
    update file bytes `fw` (only that body's);
  - `apply(zip_path, names, out_path=None) -> out_path`: write the patched zip
    (default name its own), printing what changed; exit with a message and
    write nothing on any refusal.
- `<arch>/emulator/fwupdate_test.py` (update-test backend):
  - `vet(fw, body, boot, launch, display=False, manual=False) -> dict` with
    `fails` (list of reasons, empty = PASS), `facts` (`[(key, value)]` for the
    report), `proves` (text), `log` (console lines) and `workdir` (the private
    cache, removed by the frontend on PASS). `fw` is the update file's bytes,
    `body` the name `detect.py` gave, `boot` the firmware zip to boot (`--boot-fw`) and `launch`
    the root `launch.sh`. Run everything in a private cache, never the user's.
  - `FACTORY`: `{sha256 of a factory update file: "BODY VERSION"}`, how the
    frontend finds the default `--boot-fw` (a name starting with the body).

PRIME IV's are [prime-iv/patches/apply.py](prime-iv/patches/apply.py) and
[prime-iv/emulator/fwupdate_test.py](prime-iv/emulator/fwupdate_test.py); both
still run directly (`apply.py FACTORY.zip PATCH [PATCH...] [-o OUT.zip]`, without `--list`;
`fwupdate_test.py` as `fwtest.py`).
