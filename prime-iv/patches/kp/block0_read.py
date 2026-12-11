"""Add a read-only USB vendor SCSI command that returns NAND block 0 (KP 1.31).

The KP twin of k1/block0_read (see it for the design). KP image-B addresses were
found by instruction-shape matching against the K-1 II decompile (there is no KP
decompile); the NAND-object layout and read sequence were confirmed against the
KP boot reader FUN_4025bd00 (0x403577a4).

    ./patch.py kp_v131.zip block0_read
    ./patch.py kp_v131.zip block0_read block0_read_selftest   (emulator proof)

A read-only handler on the spare vendor group 0x06 of the opcode 0xF0 dispatcher:
cmd 0/1/2 returns block 0 page 0 (the FUJITSU! header), page 1 (the 4-entry
sram-code LUT) or page 2 (the 128-entry sdram-code LUT), 0x800 bytes in the
CameraCommand result buffer. See block0_read.s.

Cave: the image-B zero run at 0x40F82000 (just above kp/log_custom_image's
0x40F80000, which is in the mapped-and-persistent region).
"""
from pathlib import Path

from common.log_curve import VA, b_

NAME = "block0-read"
MODEL = b"PENTAX KP"
DESCRIPTION = "Read-only USB vendor command (group 0x06) returning NAND block 0 pages 0/1/2"

SITE = 0x409C2C98           # FUN_40439e1c twin: ExternalOperationServiceFactory, push {r3-r7,lr}
CAVE = 0x40F82000
HANDLER = CAVE + 0x410
GROUP = 6

CODE_HEX = Path(__file__).with_suffix(".hex").read_text().strip()

EDITS = {SITE - VA: (0xE92D40F8, b_(SITE, CAVE))}


def build(factory):
    code = bytes.fromhex(CODE_HEX)
    o = CAVE - VA
    return {o: (bytes(factory.flat[o:o + len(code)]), code)}, {}
