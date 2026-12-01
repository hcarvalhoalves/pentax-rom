"""DEBUG PATCH: let the debug shell on the serial console take input (K-1 Mark II).

Firmware: K-1 Mark II v2.51 (fwdc240b.bin). EDITS are offsets into the
DECOMPRESSED flat image (pdecomp.py output).

This is a debug patch. It skips the factory gate that normally decides whether
the console UART accepts input; it is for debugging on the emulator (or a body
on the bench), not for everyday use.

The gate
--------
B's shell set-up (FUN_406788a4, reached from the A:\\cmd_dc.txt loader's caller
at 0x408bc614) asks DebugService's "serial input" getter, FUN_4050785c, and
hands the answer to the UART driver's RX enable (FUN_4068a9a8 -> 0x40201661);
when it is 0 it prints "Serial Input is disabled!" and the console stays output
only. The getter returns 1 when DebugService's byte +0x68 is 1 or its stored
record holds 0x5AA5A55A at +0x28. Those are set only by the factory mode-set
service ("SERIAL INPUT : %s", 0x409050A8, from an authenticated factory file on
the card) or the Development Menu ("SERIAL INPUT EN"), both out of reach.

The patch
---------
One word in the getter: `cmp r1, #1` (the +0x68 byte test) becomes
`cmp r1, r1`, which is always equal, so the following `beq` always takes the
`mov r0, #1` return. Every caller (the shell set-up and the Development Menu's
label) then sees serial input enabled; the stored record is not touched.
"""

NAME = "serial-shell"
MODEL = b"PENTAX K-1 Mark II"
DESCRIPTION = "DEBUG: the serial console shell accepts input (skips the factory gate)"

# Decompressed-image file offset -> (original u32 LE, patched u32 LE).
EDITS = {
    0x507864: (0xE3510001, 0xE1510001),   # FUN_4050785c: cmp r1,#1 -> cmp r1,r1
}
