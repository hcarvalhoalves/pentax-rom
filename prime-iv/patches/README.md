# PRIME IV firmware patches

Byte-level patches to the K-1 Mark II / KP firmware, and a tool to bake one into
a factory update `.zip` so the patched firmware runs through the normal path
(the emulator decompresses and loads it exactly like a stock update).

## Apply a patch

```sh
python3 prime-iv/patches/apply.py k1II_v251.zip seasonal_custom_image
# -> k1II_v251_seasonal_custom_image.zip
```

`apply.py FACTORY.zip PATCH [PATCH...] [-o OUT.zip]` uncompresses the update file, applies
the patch to the flat image, recompresses the whole image with the vendor's
LZ77 format (`firmware/pcomp.py`), reassembles the update file with the second
image / resource package / size unchanged, **verifies** it decompresses back to
exactly the patched image, restores the whole-file checksum (the integrity check
the camera runs when flashing), and repackages the zip. Test the result with the
emulator:

```sh
./launch.sh k1II_v251_seasonal_custom_image.zip [SAMPLE.DNG]
```

### Patch sets

Give several patches to apply them together, in the order listed:

```sh
python3 prime-iv/patches/apply.py kp_v131.zip serial_shell_kp kp_custom_image_k1
# -> kp_v131_serial_shell+kp_custom_image_k1.zip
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
- Stub code is written as ARM assembly (`PATCH.s`) and committed assembled
  (`PATCH.hex`), so `apply.py` needs no assembler. [`armasm.py`](armasm.py)
  assembles it with the host clang (`--target=armv7-none-eabi`, refusing any
  relocation: firmware targets are cave-relative `.set`s, a `bl` is an
  encoded word) and `armasm.py --check PATCH` reassembles and compares.

- **`serial_shell`** (K-1 II) / **`serial_shell_kp`** (KP) — **debug patch.** Let
  the debug command shell take input on the serial console. One instruction in
  DebugService's "serial input" flag getter (`cmp r1,#1` -> `cmp r1,r1`) is
  flipped so it always reports enabled, skipping the factory-file gate the stock
  firmware requires. Flash it, attach the serial (`SERIAL=...` on the launcher),
  and type commands (`SYS_help` lists them). Debug-only; see
  [Serial console shell](../emulator/EMULATION.md#serial-console-shell).
- **`seasonal_custom_image`** — enable the four hidden seasonal Custom Image
  looks on the K-1 II 2.51 (HARUBENI / KATEN / KYUSHU / FUYUNO). The look data
  ships; four jump-table entries in `FUN_408a4a8c` are repointed to the same
  unconditional "true" path satobi and gold already take. See the module
  docstring for the full reverse-engineering notes.

- **`kp_custom_image_k1`** (KP 1.31) — the K-1 Mark
  II's SATOBI, HARUBENI, KATEN, KYUSHU, FUYUNO and Gold Custom Image looks on
  the KP: develop (look matrices, Gold's tone curves, HARUBENI's toning, the
  level offsets), the default parameters, the per-look user parameters in the
  NAND settings, ImageTone 12..17 in the maker note, the smart-function dial
  and control-panel selectors, the Custom Image screen's cells and parameter
  editing, movie Custom Image (dial, screen, its own per-look parameters),
  RAW development (look grid and Parameter Adj.), HARUBENI's toning item,
  labels and icons. Stubs in
  [`kp_custom_image_k1.s`](kp_custom_image_k1.s); the module docstring lists
  every site. The maker note carries the looks in ImageTone, HARUBENI's
  toning tag and the RAW-development entry (tag 0x021A), as the K-1 II's.

## Audit the effective change

The repacked firmware's compressed bytes differ from factory -- `pcomp` is a
valid but different LZ77 encoder, so the whole stream re-encodes (a no-op repack
is not byte-identical). The change that actually matters is the *decompressed*
image diff, which is reproducible and compression-independent:

```sh
python3 prime-iv/firmware/fwdiff.py k1II_v251.zip k1II_v251_seasonal_custom_image.zip
# 0x8a4994  VA 0x408a4994   1 B  03 -> 31   ... (the four patched bytes, and nothing else)
```

A no-op round-trip shows 0 changed regions here, so `fwdiff` confirms a patched
build contains only its intended edits.

## Notes

- Offsets are into the **decompressed** flat image (`firmware/pdecomp.py`
  output, loaded at VA `0x40000000`, so file offset = VA − `0x40000000`).
- The compressor (`firmware/pcomp.py`) is a plain greedy matcher — a few seconds
  per changed block, fine for localized patches.
- These target the decompressed image the emulator loads. Flashing a real body
  would also need the vendor's signature/verification satisfied, which is out of
  scope here.
