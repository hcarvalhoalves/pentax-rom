# PRIME IV firmware patches

Byte-level patches to the K-1 Mark II / KP firmware, and a tool to bake one into
a factory update `.zip` so the patched firmware runs through the normal path
(the emulator decompresses and loads it exactly like a stock update). The
workflow for every body (patch, vet, flash in stages) is in
[PATCHING.md](../../PATCHING.md); this page is the PRIME IV part:
[`apply.py`](apply.py) is the patch backend of the root `patch.py`.

## Apply a patch

```sh
./patch.py k1II_v251.zip seasonal_custom_image
# -> k1II_v251_seasonal_custom_image.zip
```

`patch.py FACTORY.zip PATCH [PATCH...] [-o OUT.zip]` (`--list` names the patches that fit the firmware) uncompresses the update file, applies
the patch to the flat image, rebuilds the LZ77 stream keeping every factory
block the patch does not reach byte for byte (the few it reaches become
stored blocks, or `firmware/pcomp.py` blocks when the slack runs out), reassembles the update file with the second
image / resource package / size unchanged, **verifies** it decompresses back to
exactly the patched image, restores the whole-file checksum (the integrity check
the camera runs when flashing; in the file's last word, as the factory does),
checks the stream is inside the factory envelope ([`envelope.py`](../firmware/envelope.py)),
runs the camera's own update checks on the result,
and repackages the zip. Test the result with the
emulator:

```sh
./launch.sh k1II_v251_seasonal_custom_image.zip [SAMPLE.DNG]
```

### Patch sets

Give several patches to apply them together, in the order listed:

```sh
./patch.py kp_v131.zip seasonal_custom_image log_custom_image
# -> kp_v131_seasonal_custom_image+log_custom_image.zip
```

Each patch's original bytes are checked against the image as the earlier
patches left it, and a patch's `build()` sees that image and their replaced
resource files. Patches of a set must not overlap: if two change the same
image byte (an EDITS word, a BLOBS run, cave data) or replace the same
resource-package file, `apply.py` names both patches and the address and writes
nothing. VERIFY then checks every change lies inside one of the patches'
declared ranges.

The emulator's `k1hle` plugin still stands in for the firmware at a few fixed
PCs. If a patch changes the code at one of them, QEMU prints
`k1hle: WARNING: firmware differs at hooked PC ...` on stderr at boot or when
the code first runs: that change may be bypassed in the emulator, so test it
on a body.

## Patches

The patches live in one folder per camera, and `patch.py` searches only the
folder of the firmware's body, so a patch cannot be applied to the other
camera (naming one says which camera it belongs to; `--list` lists only the
body's own):

| Folder | Body | Patches |
|---|---|---|
| [`k1/`](k1/) | K-1 Mark II 2.51 | `block0_read`, `block0_read_selftest`, `log_custom_image`, `movie_bitrate`, `noop_repack`, `seasonal_custom_image` |
| [`kp/`](kp/) | KP 1.31 | `block0_read`, `block0_read_selftest`, `seasonal_custom_image`, `log_custom_image`, `movie_bitrate`, `noop_repack` |
| [`common/`](common/) | (code both import; not patches) | `noop_repack` (the one module behind both bodies' `noop_repack`), `movie_bitrate` (the design and the step both bodies' `movie_bitrate` use), `log_curve` (the Log curve, cave layout) |

A name may carry its folder (`kp/log_custom_image`). Renamed in the move to the
folders: `kp_custom_image_k1` -> `kp/custom_image_k1`, `log_custom_image_kp` ->
`kp/log_custom_image`; then
`kp/custom_image_k1` -> `kp/seasonal_custom_image`, the K-1 II patch's name
(the old names fail with a message giving the new one; every output is
byte-identical; the KP port's output zip is now `kp_v131_seasonal_custom_image.zip`).

Each patch is a small module: `NAME`, `MODEL` (guard), `DESCRIPTION`, and
`EDITS` = `{flat_image_offset: (original_u32_le, patched_u32_le)}`. `apply.py`
asserts the original bytes, so a patch refuses any firmware it was not written
for. Optional, for patches that add code or data:

- `BLOBS` = `{flat_image_offset: (original_bytes, patched_bytes)}`: byte runs,
  asserted the same way (a blob into free space has `bytes(n)` as original).
  VERIFY accepts changes inside them and prints each one's size and SHA-1.
- `build(factory)` returning `(BLOBS, RESOURCES)`: data computed from the
  factory firmware at build time (`factory.fw` the update file, `factory.flat`
  its decompressed image, `factory.file(name)` a resource-package file), for
  tables a patch copies and extends.
  `RESOURCES` = `{package file name: new bytes}` replaces files of the A:
  drive resource package: [`respkg.rebuild`](../firmware/respkg.py) keeps the
  directory order and moves every later file up (16-byte aligned, at least one
  zero byte between files) within the padding before the trailer, and VERIFY
  checks that image A, the trailer and every other package file are unchanged.
- Stub code is written as ARM assembly (`PATCH.s`, next to the module) and
  committed assembled (`PATCH.hex`, which the module reads as `CODE_HEX`), so
  `apply.py` needs no assembler. [`armasm.py`](armasm.py)
  assembles it with the host clang (`--target=armv7-none-eabi`, refusing any
  relocation: firmware targets are cave-relative `.set`s, a `bl` is an
  encoded word); `armasm.py --check` reassembles every `k1/*.s` and `kp/*.s`
  (or one: `armasm.py --check kp/seasonal_custom_image`) and compares with the
  `.hex`. After changing a `.s`: `armasm.py kp/X.s > kp/X.hex`.

- **`noop_repack`** (both bodies: `k1/`, `kp/`) — no edit, through the whole
  pipeline: the output is the factory update file byte for byte (same
  sha256), which checks the pipeline (see
  [Flashing a real body](#flashing-a-real-body)).
- **`block0_read`** (both bodies: `k1/`, `kp/`) — a read-only USB vendor SCSI
  command (opcode `0xF0`, the spare group `0x06`) that returns NAND block 0,
  which no stock command reads off a body (see
  [Reading block 0 from a body](../firmware/ARCHITECTURE.md#the-pre-loader-boot-rom--ipl-what-is-known)).
  `[F0 24 06 pg]` then `[F0 49 …]` returns block 0 page `pg` (0/1/2 = the
  `FUJITSU!` header, the 4-entry sram-code LUT, the 128-entry sdram-code LUT),
  0x800 bytes each. A cave stub spliced into `FUN_40439E1C` registers the
  handler on the dispatcher; it takes the NAND lock through `FUN_4025bc50` and
  reads page 0 through `FUN_4025bd00`'s ECC/skip dance. **Read-only — it never
  writes NAND.** KP addresses were found by instruction-shape matching against
  the K-1 II decompile.
- **`block0_read_selftest`** (both bodies: `k1/`, `kp/`) — **emulator only**, do
  not flash a body. The board has no USB device model (TODO.md), so this stub
  drives the real vendor dispatcher directly and prints block 0 to the console;
  [`test_block0_read.py`](../emulator/test_block0_read.py) applies the two
  patches together, boots, and checks the returned pages against block 0 of the
  booted NAND.
- **`serial_shell`** — removed (`serial_shell` and `serial_shell_kp` now fail
  with a message): Development Menu page 6, SERIAL INPUT EN, turns the serial
  shell's input on without a patch; see
  [Serial console shell](../emulator/EMULATION.md#serial-console-shell).
- **`seasonal_custom_image`** (`k1/`) — enable the four hidden seasonal Custom Image
  looks on the K-1 II 2.51 (HARUBENI / KATEN / KYUSHU / FUYUNO). The look data
  ships; four jump-table entries in `FUN_408a4a8c` are repointed to the same
  unconditional "true" path satobi and gold already take. See the module
  docstring for the full reverse-engineering notes.

- **`seasonal_custom_image`** (`kp/`) — the K-1 Mark
  II's SATOBI, HARUBENI, KATEN, KYUSHU, FUYUNO and Gold Custom Image looks on
  the KP: develop (look matrices, Gold's tone curves, HARUBENI's toning, the
  level offsets), the default parameters, the per-look user parameters in the
  NAND settings, ImageTone 12..17 in the maker note, the smart-function dial
  and control-panel selectors, the Custom Image screen's cells and parameter
  editing, movie Custom Image (dial, screen, its own per-look parameters),
  RAW development (look grid and Parameter Adj.), HARUBENI's toning item,
  labels and icons. Stubs in
  [`kp/seasonal_custom_image.s`](kp/seasonal_custom_image.s); the module docstring lists
  every site. The maker note carries the looks in ImageTone, HARUBENI's
  toning tag and the RAW-development entry (tag 0x021A), as the K-1 II's.

- **`log_custom_image`** (`k1/`, `kp/`) —
  the factory **Flat** Custom Image becomes a Log look for movies, live view
  and stills. Flat has no curve of its own (the shared base curve with
  contrast -4), so a stub on Flat's CI type (10) in FUN_40232D10 [KP
  0x4032D510] copies one Log curve of our own into the R, G, B and Y tables
  (y = A + B log2(x + o): black 16, 18 % grey 102 at EV -2, 90 % white 170,
  clip 255, about 25-28 codes a stop around grey, rising to about 31 near
  the clip), and Flat's look matrix becomes the identity.
  One branch word, a 662-byte cave (stub, curve, label strings), 18 bytes of
  matrix and Flat's 160-byte label block per body (K-1 II: plus 8 bytes of
  the icon directory) (stubs: [`k1/log_custom_image.s`](k1/log_custom_image.s),
  [`kp/log_custom_image.s`](kp/log_custom_image.s); curve:
  [`common/log_curve.py`](common/log_curve.py)); Gold and every other look run stock code. Flat's label
  reads **V. LOG** in every language (Custom Image screen, control panel,
  RAW development: its one label block, repointed). On the K-1 II its icon
  draws the firmware's own "LOG" (the GPS log icon, id 539: Flat's directory
  entry 399 points at its bytes); the KP has no such icon and keeps FLAT
  (adding one would replace Icon.bin, which `kp/seasonal_custom_image` also
  replaces). The maker note keeps Flat's ImageTone 11 on purpose (the
  camera's read-back switches and exiftool know only the stock values; the
  RAW data is linear, so a converter's Flat is the right fallback).
  Composes with each body's
  `seasonal_custom_image`, in either order:

  ```sh
  ./patch.py k1II_v251.zip log_custom_image
  ./patch.py k1II_v251.zip seasonal_custom_image log_custom_image
  ./patch.py kp_v131.zip log_custom_image
  ./patch.py kp_v131.zip seasonal_custom_image log_custom_image
  ```

  Limits: 8-bit 4:2:0 H.264 (bands under strong grading); the LCD shows the
  flat picture (no assist); the curve ignores contrast, high/low key, the
  curve part of highlight/shadow correction, ISO and D-Range, while
  saturation, hue and sharpness still act (Flat's defaults are 0); in-camera
  RAW development with Flat gives Log too. Use Highlight Correction Off,
  Shadow Correction Off, sharpness minimum, EV -2.0, a fixed white balance,
  Color Space sRGB (Adobe RGB remaps the curve and matrix after the stub,
  see ARCHITECTURE.md).
  Grading: [`common/vlog_to_rec709.cube`](common/vlog_to_rec709.cube), a 1D
  LUT from the curve's own formula (grey at EV -2 -> 18 %, Rec.709 OETF,
  clip at 2.47 stops over grey; full-range input); `python3
  common/log_to_rec709.py [OUT.cube] [--3d N]` rebuilds it (or a 3D LUT for
  editors without 1D .cube) and self-checks it against the patch's table.
  Design and evidence: [ARCHITECTURE.md, Log encoding](../firmware/ARCHITECTURE.md#log-encoding).
  Verified in the emulator only, both bodies (`fwtest.py --update-fw` PASS
  alone and in the sets; with Flat selected the gamma RAM written in movie
  LV, during the recording and for the still equals the design bit for bit,
  the CC matrix equals Natural's (identity look); Natural, Bright and Gold
  write exactly the stock tables and matrices).
  **Manual test (a body, after the staged flashing below):** (1) before
  patching, record a stock clip and run `ffprobe -show_streams` on it: note
  `color_range` (pc = full; tv or unknown means players clip above 235: then
  set `CLIP = 235 / 255` in `common/log_curve.py` and rebuild); (2) flash,
  select V. LOG, Flat's place (K-1 II: Right on the 4-way pad, Down, Left, OK; KP: INFO, OK
  on Custom Image, Down, Left, OK; on the KP select it again in movie mode,
  which keeps its own look); the LCD turns flat and grey-lifted; (3) with
  EV -2.0, record a scene with a grey card, a white card and sky; check in
  a scope that the grey card sits near code 102 (40 %), the white near 170,
  black near 16 and the sky not clipped where a stock Natural clip clips;
  (4) take a JPEG the same way and compare; (5) select Gold or Natural and
  check they look as before; (6) sensor-direct full scale: with V. LOG and
  live view or a movie, point at a lamp or a sky well over the clip (EV +3):
  the clipped area must read code 255 (a top near 223 would mean the LV /
  movie input reaches only half the 12-bit range); (7) K-1 II: the Custom
  Image screen and status screen show "LOG" for V. LOG.

- **`movie_bitrate`** (`k1/`, `kp/`) — raises the movie bit rate by
  x1.43: 1080p30, 60i and 720p60 record at 30 Mb/s average, 33.3 Mb/s peak
  (stock 21 / 23.3); 24p, 25p, 50i and 720p50 scale the same way. One word
  per body, the class-0 base `movw` of H264BitRateTranslator (K-1 II
  0x406fc568, KP 0x409aaa2c: #21000 -> #30000, kb/s); the peak factor
  (avg x 10/9) stays stock. The step and its reasons are in
  [`common/movie_bitrate.py`](common/movie_bitrate.py): inside H.264 Level
  4.1 for both High and Main (the camera's profile is not known), small
  "(Movie)" units, a U1 card, no rate check anywhere on the ARM, and the
  codec's own level select moves the SPS to Level 4.1 once the peak
  passes 25 Mb/s. Change `BASE` there for another step (40000 / 50000;
  50000 is above Main's Level 4.1 limit; the u16 rate fields cap it at
  58981); `PEAK_DIV` must stay <= 10 (the codec rejects avg > peak).
  Design and evidence: [ARCHITECTURE.md, Movie encoder: bit rate](../firmware/ARCHITECTURE.md#1-bit-rate-feasible-with-limits-patch-the-arm-table).
  Verified in the emulator only, both bodies (EMULATION.md, [Movie](../emulator/EMULATION.md#movie)):
  `fwtest.py --update-fw` PASS; composes with the other patches; the codec gets peak 33333 / average 30000 (stock 23333 / 21000); each
  "(Movie)" unit is 3,499,427 bytes (stock 2,478,407) and every
  allocation succeeds; the remaining time on the launcher's 256 MB card
  reads `45"` (stock `1'03"`); with the board's encoder padded to the rate
  (`h264-fill=`) a K-1 II clip measures 29,995 kb/s and the card-full stop
  on a 64 MB card ends it with a clean MOV (`avmediainfo`: 0 error), and
  at 160 % of the rate too. What the emulator cannot show is whether the
  real encoder reaches the target: its rate control is encrypted microcode.
  **Manual test (a body, after the staged flashing below):** (1) record
  2 min of a high-detail scene (foliage, moving water) in 1080p30 on a
  stock body and run `ffprobe -show_streams` on the MOV: note `bit_rate`,
  `profile`, `level` (and `nb_frames`); (2) flash the patched file, record
  the same scene on a U3 card; (3) the patched clip's rate should be
  clearly above the stock one (towards 30 Mb/s) and `level` 41; if it
  stays near the stock 21-25 Mb/s, the encoder's microcode clamps the
  rate and a higher step gains nothing; (4) check no `[MS] DROP FRAME`
  (stutter) and that the recording stops by itself at the 4 GB limit
  (about 18 min) with a playable file; (5) 60i and 720p60 once each.

## Audit the effective change

Only the stream blocks a patch reaches differ from factory (`apply.py` prints
them: `block N (image 0x...): stored`); a no-op repack is byte-identical. The
change that actually matters is the *decompressed* image diff:

```sh
python3 prime-iv/firmware/fwdiff.py k1II_v251.zip k1II_v251_seasonal_custom_image.zip
# 0x8a4994  VA 0x408a4994   1 B  03 -> 31   ... (the four patched bytes, and nothing else)
```

A no-op round-trip shows 0 changed regions here, so `fwdiff` confirms a patched
build contains only its intended edits.

## Flashing a real body

This is the KP 1.31; the K-1 II 2.51's updater is the same code (its twin addresses are in
[ARCHITECTURE.md](../firmware/ARCHITECTURE.md#the-user-update-traced-on-the-kp-131-and-its-k-1-ii-twin)).
Nothing here has been flashed to a real camera yet. Read the whole section first.

### What the camera checks, and what apply.py verifies

The camera's updater (traced, and run on the emulated KP) checks only: the file
size, the header's type (2) and compressed flag, the body's project number and
two marks (header +0x18, +0x1F8 and the file's end - 0x10), the sub-MCU image
(its project number, marks and big-endian sum), and the whole-file 32-bit sum
(0). There is no signature, hash or encryption, and no version compare: the same
version and a downgrade are both accepted. `apply.py` keeps the header, the
sub-MCU image, image A, the package and the trailer of the factory file, and
every stream block the patches do not reach, restores
the sum, and its VERIFY step now runs the same checks on the output
(`camera_checks`), plus: the stream ends inside the 16 MiB the updater flashes,
and it is inside the factory envelope ([`envelope.py`](../firmware/envelope.py),
rules E1-E8, [ARCHITECTURE.md](../firmware/ARCHITECTURE.md#the-pre-loader-boot-rom--ipl-what-is-known)):
its blocks are cut like the factory stream's (the first decodes to 0x8000
bytes, every later one to 0x6000), every LZ block is shorter than 0x6000, its
tokens follow two rules every factory block keeps (each block's `00 00`
terminator is a flagged token, copy-map bit 1, an offset-0 back-reference,
with no map bit after it; no extension byte is 0: no match of length 10, no
0xFF chain ending in 0), the decoded image has the body's length, and the file
is zero from the stream end to 0x7E0200 (so the sum is restored in the last
word, the factory's own correction word, not in that padding). The boot loader
that decodes the stream from NAND is not in the image, so these are matched
rather than assumed unneeded, and the emulated camera boots nothing outside
them. They are the rules we found by comparing the four factory streams we
have; the decoder itself is unseen, so there may be others.

### What the emulator proved (F) and what it did not

Proved on the emulated KP 1.31 ([EMULATION.md](../emulator/EMULATION.md#firmware-update-kp)),
with the update file on the card and the firmware's own update screen:
- the stock file, `noop_repack`, `seasonal_custom_image` and the set
  `serial_shell seasonal_custom_image` (a debug patch since removed) all pass
  the load and the validity
  check, and the camera flashes them: the image read back from the NAND
  decodes to exactly `apply.py`'s flat image (and the patched zip boots and
  takes a still in the emulator);
- a file with one flipped byte (sum not restored) is refused before anything
  is written (`FirmwareData Invalid!`);
- the sub-MCU step runs to the end: the board's sub-MCU speaks the update
  protocol the DSP side expects (the 0x7F request, 128 blocks of 1 KiB with
  block number, data, verify and checksum, [ARCHITECTURE.md](../firmware/ARCHITECTURE.md#the-sub-mcu-update-protocol)),
  every block is accepted on the first try with no `com err` and no retry,
  the 128 KiB it received equals the file's decoded sub-MCU image (SHA-256),
  and the update ends on the camera's `COMPLETE` screen (before, it ended in
  `ERROR`). The log line `user fw update complete!` is not the result: B
  prints it after the DSP flash whatever happened, and a single block retry
  (which B does not log) ends the update in `ERROR` with that line printed;
  the board logs each retry. The same holds on the K-1 II 2.51 with
  `FWDC240B.BIN`. So the DSP side of the step does what it should with our
  files, and since every patch here leaves the sub-MCU image byte-identical to
  the factory's, the sub-MCU gets the factory image as with a stock file;
- a file whose sub-MCU stream was damaged (whole-file sum restored) is refused
  by the sub-MCU image's own sum before anything is written. The per-block
  checksum would not catch it: it compares the sub-MCU's sum with the DSP's
  own copy, so it only guards the transfer.

To vet a file of your own this way (KP or K-1 II), run `./fwtest.py --update-fw OUT.zip`
([PATCHING.md](../../PATCHING.md#2-vet-it-on-the-emulated-camera): options,
the `.tested.txt` report and the sub-MCU rule). It runs on a fresh card and
NAND in a private cache, so your emulated camera's state is not touched. It
runs the whole cycle: the NAND programmed with the `--boot-fw` firmware
(`nandfw.py write`) boots, the camera's update flashes the file, and the camera
restarts from the updated NAND, boots the file's image (the board logs its
sha256) and takes a still. It takes about 80 s. It fails on any sub-MCU `com err`, on any sub-MCU block
retry the board logged (the camera would show `ERROR`), or when the board's
sub-MCU flash differs from the file's decoded sub-MCU image, or when the run
logs no sub-MCU update request (the step was skipped); `user fw update
complete!` alone is not taken as success.

Not proved:
- **The boot loader.** The code that reads block 0's map and decodes the
  stream at power-on (boot ROM / IPL) is not in the update file. The emulator
  boots from the NAND through a model of it (it follows the map the updater
  writes and decodes the stream as `pdecomp.py` does,
  [EMULATION.md](../emulator/EMULATION.md#boot-from-the-nand)), so a flashed
  file that boots in the emulator is laid out and decodable as the model
  expects, not proved against the real decoder. A patched stream is the
  factory's byte for byte except the blocks the patch reaches (a block is
  reached when its bytes change, or when it back-references changed bytes in
  the 0x1FFF before it: the factory's blocks share one window). Those are
  stored blocks (0xE000, 0x6000 raw bytes), the form the boot loader already
  decodes 5 (K-1 II) or 6 (KP) times on every boot, but now at other places
  in the stream and with a different stream length; no real body has booted
  one yet. If the slack before the trailing sections ran out, `apply.py`
  would re-encode with `pcomp` (no patch here does).
- **The real sub-MCU's boot loader.** The sub-MCU side is modelled from what
  the DSP side checks (its own boot loader is not in the update file): when it
  takes over, how long a block takes to program, what it answers to the block
  number and what it does with the extra 1025th DMA byte are inferred. A real
  body's sub-MCU could time a step differently (the DSP waits 100 ms per
  transaction, 3 tries per block). With an unchanged sub-MCU image (every patch
  here) the body gets the same bytes in the same transfers as with a stock
  file, so the step should behave as it does for a factory update.
- The KP-only header words +0xA0..+0xB0 (the stream's length and byte sum):
  `apply.py` keeps the factory values, so they no longer match a patched
  stream. The
  updater does not read them (traced); their reader, if any, was not found.

### Procedure

1. Power: the AC adapter, or a full battery (the updater accepts one power
   source outright and otherwise wants the battery level item at 5, inferred
   "full"; else "Battery NG"). Keep it powered until the camera says it is
   done: a power cut during the NAND writes most likely leaves no bootable
   image (inferred: the blocks are erased and rewritten in place).
2. A card formatted in the camera, with the update file at its root named
   exactly `FWDC232B.BIN` (K-1 II: `FWDC240B.BIN`), taken from the zip `apply.py`
   wrote.
3. Camera off, card in, hold **MENU** and switch on. The screen shows
   `Ver:1.31 → 1.31` (running → file) with Start / Cancel; select Start, OK.
4. Wait for the end message, then switch off and on.
5. Check: the Setup menu's firmware version, a still, playback; then what the
   patch changes.

Staged order, each step only after the one before worked on the body:
1. **Stock reflash**: the factory `fwdc232b.bin` (proves the procedure).
2. **No-op repack**: `./patch.py kp_v131.zip noop_repack` writes the factory
   `fwdc232b.bin` itself (check its sha256 against the factory file's), so
   this is a second stock reflash: optional.
3. **Small patch**: `log_custom_image` (four stored blocks, the KP's smallest;
   on a K-1 II, `seasonal_custom_image`, one stored block). The first stream of
   ours the boot loader meets. **This step is a real risk to the
   body, not a dry run.** The updater accepts the file (emulated), but if the
   boot loader cannot decode the stream the camera will not boot, and the MENU
   reflash lives in the image that no longer boots: a failed step 3 most likely
   means a service centre (see Recovery). Take it only if you accept that.
4. **Full patch**: the other patch (KP `seasonal_custom_image`, K-1 II
   `log_custom_image`), or the set.

**Before going back to stock (downgrade) after `seasonal_custom_image`:** select a
stock Custom Image look for both stills and movies first. The stock firmware
asserts if a new look (SATOBI, HARUBENI, KATEN, KYUSHU, FUYUNO, Gold) is saved as
selected.

### Recovery, by evidence

- **Reflash the stock file** with the same MENU procedure: works as long as
  the firmware boots far enough to reach the update screen (the update code is
  in the flashed image itself). Evidence: traced and emulated. It does **not**
  help if the boot loader fails on the stream (step 3 above): then nothing of
  the flashed image runs, so neither this nor the SD Writer below is reachable.
- **SD Writer** (factory): `main` jumps to a writer at image +0 instead of
  starting the cores when the shutter's full press, AF/AE-L and (for board
  versions 2 and up) the card door all read low at power-on, and blinks the
  card LED twice (traced; pin names from sinu0/pentax-kp-fw, facts only). It is
  part of the flashed image too, so a patch that breaks `main` or the boot loader
  breaks it as well, and it reads factory files (`SDRAM.PAR`, `NAND.PAR`,
  `DATA.BIN`) whose contents we do not have. Evidence: traced, never run;
  not a usable recovery today.
- **Service centre**: a body that no longer reaches either needs a factory
  reflash. This is the expected outcome of a failed first patch (step 3) or of
  a power cut during the flash.

## Notes

- Offsets are into the **decompressed** flat image (`firmware/pdecomp.py`
  output, loaded at VA `0x40000000`, so file offset = VA − `0x40000000`).
- The compressor (`firmware/pcomp.py`) is a plain greedy matcher (native, a few
  seconds a whole image); it cuts blocks where the factory stream does, ends
  each block with a flagged terminator and never writes an extension byte 0.
  `apply.py` only falls back to it when stored blocks no longer fit;
  [`test_splice.py`](test_splice.py) checks the splice on both forms.
- The update file has no signature or encryption; see
  [Flashing a real body](#flashing-a-real-body) for the checks the camera makes.
