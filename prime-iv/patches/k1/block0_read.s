@ k1/block0_read: a read-only USB vendor SCSI command that returns NAND
@ block 0. Assembled by armasm.py at CAVE into block0_read.hex.
@
@ The module's EDIT turns FUN_40439e1c's first instruction (the External
@ Operation Service factory's prologue, `push {r3-r7,lr}` = e92d40f8) into
@ `b CAVE`. That factory is where the 0xF0 dispatcher is wired up, and it runs
@ past the early-boot NAND init (splicing the VendorCommandFactory FUN_40899248
@ instead crashes the emulator: its detour shifts the delicate early-boot core
@ timing, see EMULATION.md "Clock"). The detour re-runs that push, registers a
@ new handler on the spare vendor group 0x06 (FUN_406e6850(dispatcher, 6,
@ handler); a no-op if the slot is already taken, so re-entry is harmless), then
@ falls back into the stock factory build. The
@ handler object (vtable at CAVE+0x400, object at CAVE+0x410) answers the
@ dispatcher's availability gate (vtable+0x8 -> 1) and execute (vtable+0xc):
@ it reads block 0 page `cmd` (0/1/2) into the CameraCommand result buffer and
@ reports 512 result words (one 0x800 page). Read-only: it only reads NAND.
@
@ Page 0 is read exactly as the boot reader FUN_4025bd00 does (FUN_4025bcc0
@ saves SPARE_AREA_SKIP_BYTES, sets it 0 and ECC 1/4; FUN_4025bbd4 restores),
@ so ECC and the 2-byte spare shift are handled; pages 1/2 use the plain locked
@ read (ECC level as left by boot). The NAND lock (FUN_4025bc50 takes
@ nandObj+0x78) is always taken via that call; the raw read is never called
@ unlocked.
	.syntax unified
	.arm
	.text
	.set	CAVE, 0x40F42000
cave:
	.macro	BLA va			@ bl to a firmware VA (resolves without a relocation)
	.word	0xEB000000 | (((\va - CAVE - (. - cave) - 8) >> 2) & 0xFFFFFF)
	.endm
	.macro	BA va			@ b to a firmware VA
	.word	0xEA000000 | (((\va - CAVE - (. - cave) - 8) >> 2) & 0xFFFFFF)
	.endm
	.set	HANDLER, CAVE + 0x410

@ ---- registration detour: spliced over FUN_40899248's first instruction ----
reg_detour:
	push	{r3, r4, r5, r6, r7, lr}	@ e92d40f8: the replaced prologue, verbatim
	push	{r0, r12}			@ save param_1 (r0); keep 8-byte alignment
	BLA	0x408C912C			@ r0 = dispatcher-base getter
	ldr	r1, [r0, #4]			@ r1 = dispatcher object
	cmp	r1, #0
	beq	1f				@ not built yet: skip registration
	mov	r0, r1				@ arg0 = dispatcher
	mov	r1, #6				@ arg1 = group 0x06 (a spare group)
	movw	r2, #(HANDLER & 0xFFFF)
	movt	r2, #(HANDLER >> 16)		@ arg2 = handler object
	BLA	0x406E6850			@ register (sets the slot only if null)
1:	pop	{r0, r12}			@ restore param_1
	BA	0x40439E20			@ back to FUN_40439e1c + 4

@ ---- availability gate (vtable +0x8): always available, read-only ----
gate:
	mov	r0, #1
	bx	lr

@ ---- execute (vtable +0xc): (this, arg3, cameraCmd) ----
@ cmd = cameraCmd+0xaf9 selects the page; result goes to cameraCmd+8.
execute:
	push	{r4, r5, r6, lr}
	mov	r4, r2				@ r4 = cameraCmd
	ldrb	r5, [r4, #0xAF9]		@ r5 = cmd (page 0/1/2)
	cmp	r5, #2
	bhi	illegal				@ cmd > 2 -> illegal parameter
	BLA	0x40677B5C			@ r0 = driver registry
	mov	r1, #0x12D			@ NandDriver driver id
	BLA	0x40677C28			@ r0 = NAND driver object
	movs	r6, r0				@ r6 = nandObj
	beq	notready
	cmp	r5, #0
	bne	plainread
	@ page 0: FUN_4025bd00's ECC/skip dance, into cameraCmd+8
	mov	r0, r6
	BLA	0x4025BCC0			@ save skip, skip=0, ECC_ENABLE/CORRECTION 1/4
	mov	r0, r6
	mov	r1, #0				@ block 0
	mov	r2, #0				@ page 0
	add	r3, r4, #8			@ buf = result area
	BLA	0x4025BC50			@ locked raw page read
	ldr	r0, [r4, #(8 + 0x10C)]		@ header ECC word in the page (+0x10C)
	ldr	r1, [r6, #0x70]
	str	r0, [r1]			@ **(nandObj+0x70) = header ECC, as FUN_4025bd00
	mov	r0, r6
	BLA	0x4025BBD4			@ restore skip + ECC level
	b	done
plainread:
	mov	r0, r6
	mov	r1, #0				@ block 0
	mov	r2, r5				@ page = cmd
	add	r3, r4, #8			@ buf = result area
	BLA	0x4025BC50			@ locked raw page read
done:
	mov	r0, r4				@ cameraCmd
	mov	r1, #0x200			@ 512 result words = one 0x800 page
	BLA	0x4063447C			@ set result word count
	mov	r0, #1				@ status 0x01 (OK)
	pop	{r4, r5, r6, lr}
	bx	lr
illegal:
	mov	r0, #0x83			@ illegal parameter
	pop	{r4, r5, r6, lr}
	bx	lr
notready:
	mov	r0, #0x84			@ not ready (no NAND driver)
	pop	{r4, r5, r6, lr}
	bx	lr

@ ---- handler object + vtable, at a fixed cave offset (HANDLER = CAVE+0x410) ----
	.org	0x400
vtable:
	.word	0				@ +0x0
	.word	0				@ +0x4
	.word	CAVE + (gate - cave)		@ +0x8 availability gate
	.word	CAVE + (execute - cave)		@ +0xc execute
handler:
	.word	CAVE + (vtable - cave)		@ handler object: first word = vtable ptr
