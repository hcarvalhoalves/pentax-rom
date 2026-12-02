"""DEBUG PATCH: let the debug shell on the serial console take input (KP).

Firmware: KP v1.31 (fwdc232b.bin). The KP twin of k1/serial_shell.py (see it for
the gate): the same code at KP addresses -- shell set-up 0x4073DC44 (string
"Serial Input is disabled!" at 0x4073DEA8), getter 0x405E6E78 (DebugService
byte +0x64 here, vs the K-1 II's +0x68). Debug patch: skips the factory gate.
"""

NAME = "serial-shell"
MODEL = b"PENTAX KP"
DESCRIPTION = "DEBUG: the serial console shell accepts input (skips the factory gate)"

# Decompressed-image file offset -> (original u32 LE, patched u32 LE).
EDITS = {
    0x5E6E80: (0xE3510001, 0xE1510001),   # getter FUN @0x405E6E78: cmp r1,#1 -> cmp r1,r1
}
