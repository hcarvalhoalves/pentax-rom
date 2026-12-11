"""Add a read-only USB vendor SCSI command that returns NAND block 0 (K-1 II).

Firmware: K-1 Mark II v2.51 (fwdc251b.bin). No stock command, USB or otherwise,
reads NAND block 0 off a body (ARCHITECTURE.md, "Reading block 0 from a body").
This patch adds one: a read-only handler on the spare vendor group 0x06 of the
Mass Storage opcode 0xF0 dispatcher.

    ./patch.py k1II_v251.zip block0_read
    ./patch.py k1II_v251.zip block0_read block0_read_selftest   (emulator proof)

Protocol (opcode 0xF0, see ARCHITECTURE.md "USB vendor SCSI commands"):

    F0 4F ..            (no arguments; this command takes none)
    F0 24 06 pg 00 00   Send Command: group 0x06, cmd = pg (0/1/2 = block-0 page)
    F0 26 ...           poll until status 0x01 and length 0x800
    F0 49 00 00 00 08   Read Result: 0x800 bytes = block 0 page `pg`

Page 0 is the FUJITSU! header (NAND/DDR parameters); pages 1/2 are the boot
block's sram/sdram LUTs. The handler reads page `cmd` with the firmware's own
locked read (FUN_4025bc50 takes the NAND lock on nandObj+0x78), page 0 through
FUN_4025bd00's ECC/skip dance (FUN_4025bcc0 / FUN_4025bbd4). Read-only: it never
writes NAND. See block0_read.s for the spliced stub.

The EDIT replaces FUN_40439e1c's first instruction (ExternalOperationService
Factory BuildPackage, which wires up the 0xF0 dispatcher) with a branch to a
cave stub that registers the handler on group 0x06 (FUN_406e6850, as the 24
stock handlers are registered) and then re-runs the original prologue. So the
handler is registered when the USB external-camera operation is built, before
any 0xF0 command. Splicing the VendorCommandFactory FUN_40899248 instead crashes
the emulator (the detour perturbs a delicate early-boot core-timing window, see
EMULATION.md "Clock"); FUN_40439e1c runs past it.

Cave: the zero run of image B at 0x40F42000 (0x40F3BED5..~0x40F71000 stays mapped
and is where the log/seasonal patches live; higher addresses in the zero run are
reused as RAM at runtime and are NOT safe for code), just above log_custom_image.
"""
from pathlib import Path

from common.log_curve import VA, b_

NAME = "block0-read"
MODEL = b"PENTAX K-1 Mark II"
DESCRIPTION = "Read-only USB vendor command (group 0x06) returning NAND block 0 pages 0/1/2"

SITE = 0x40439E1C           # FUN_40439e1c: ExternalOperationServiceFactory BuildPackage, push {r3-r7,lr}
CAVE = 0x40F42000
HANDLER = CAVE + 0x410      # the handler object (block0_read.s lays it at .org 0x400 + 0x10)
GROUP = 6                   # the spare vendor group this command claims

CODE_HEX = Path(__file__).with_suffix(".hex").read_text().strip()

# replace the prologue `push {r3-r7,lr}` (e92d40f8) with `b CAVE`
EDITS = {SITE - VA: (0xE92D40F8, b_(SITE, CAVE))}


def build(factory):
    code = bytes.fromhex(CODE_HEX)
    o = CAVE - VA
    return {o: (bytes(factory.flat[o:o + len(code)]), code)}, {}
