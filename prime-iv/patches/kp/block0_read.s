@ kp/block0_read: the KP 1.31 twin of k1/block0_read. Assembled by armasm.py at
@ CAVE into block0_read.hex. Same design; KP image-B addresses (found by
@ instruction-shape matching against the K-1 II decompile, no KP decompile).
@
@ The EDIT turns FUN_40439e1c's first instruction (ExternalOperationService
@ factory, KP 0x409c2c98, push {r3-r7,lr} = e92d40f8) into `b CAVE`. The detour
@ re-runs that push, registers a read-only handler on the spare vendor group
@ 0x06 (FUN_406e6850 KP 0x409c2548; dispatcher = *(FUN_408c912c()+4), KP getter
@ 0x4094c1d0), then falls back into the stock factory build. The handler reads
@ block 0 page `cmd` (0/1/2) into the CameraCommand result buffer and reports
@ 512 result words. Read-only.
@
@ NAND object via the driver registry (FUN_40677b5c KP 0x4073ecd4,
@ FUN_40677c28 KP 0x4073ed9c, NandDriver id 0x12c -- K-1 II is 0x12d -- found by
@ probing which registry slot's object carries the "NandDriver" name). Page 0
@ uses the ECC/skip
@ dance (FUN_4025bcc0 0x40357764, FUN_4025bc50 0x403576f4, FUN_4025bbd4
@ 0x40357678), as the KP boot reader FUN_4025bd00 (0x403577a4) does; pages 1/2
@ the plain locked read. The NAND object layout matches the K-1 II (+0x70 ECC
@ pointer, +0x74 saved skip, +0x78 lock), confirmed from 0x403577a4.
	.syntax unified
	.arm
	.text
	.set	CAVE, 0x40F82000
cave:
	.macro	BLA va
	.word	0xEB000000 | (((\va - CAVE - (. - cave) - 8) >> 2) & 0xFFFFFF)
	.endm
	.macro	BA va
	.word	0xEA000000 | (((\va - CAVE - (. - cave) - 8) >> 2) & 0xFFFFFF)
	.endm
	.set	HANDLER, CAVE + 0x410

@ ---- registration detour: spliced over FUN_40439e1c's first instruction ----
reg_detour:
	push	{r3, r4, r5, r6, r7, lr}	@ e92d40f8: the replaced prologue, verbatim
	push	{r0, r12}			@ save param_1 (r0); keep 8-byte alignment
	BLA	0x4094C1D0			@ dispatcher-base getter
	ldr	r1, [r0, #4]			@ r1 = dispatcher object
	cmp	r1, #0
	beq	1f
	mov	r0, r1
	mov	r1, #6				@ group 0x06
	movw	r2, #(HANDLER & 0xFFFF)
	movt	r2, #(HANDLER >> 16)
	BLA	0x409C2548			@ FUN_406e6850 register
1:	pop	{r0, r12}
	BA	0x409C2C9C			@ back to FUN_40439e1c + 4

@ ---- availability gate (vtable +0x8) ----
gate:
	mov	r0, #1
	bx	lr

@ ---- execute (vtable +0xc): (this, arg3, cameraCmd) ----
execute:
	push	{r4, r5, r6, lr}
	mov	r4, r2				@ cameraCmd
	ldrb	r5, [r4, #0xAF9]		@ cmd (page 0/1/2)
	cmp	r5, #2
	bhi	illegal
	BLA	0x4073ECD4			@ FUN_40677b5c: driver registry
	movw	r1, #0x12C			@ NandDriver id (KP; K-1 II is 0x12d)
	BLA	0x4073ED9C			@ FUN_40677c28: NAND driver object
	movs	r6, r0
	beq	notready
	cmp	r5, #0
	bne	plainread
	mov	r0, r6
	BLA	0x40357764			@ FUN_4025bcc0: skip=0, ECC 1/4
	mov	r0, r6
	mov	r1, #0				@ block 0
	mov	r2, #0				@ page 0
	add	r3, r4, #8			@ buf = result area
	BLA	0x403576F4			@ FUN_4025bc50: locked read
	ldr	r0, [r4, #(8 + 0x10C)]		@ header ECC word
	ldr	r1, [r6, #0x70]
	str	r0, [r1]			@ **(nandObj+0x70) = header ECC
	mov	r0, r6
	BLA	0x40357678			@ FUN_4025bbd4: restore
	b	done
plainread:
	mov	r0, r6
	mov	r1, #0				@ block 0
	mov	r2, r5				@ page = cmd
	add	r3, r4, #8			@ buf
	BLA	0x403576F4			@ FUN_4025bc50: locked read
done:
	mov	r0, #0x200			@ 512 result words (inline FUN_4063447c: *(cmd+4)=count)
	str	r0, [r4, #4]
	mov	r0, #1				@ status 0x01
	pop	{r4, r5, r6, lr}
	bx	lr
illegal:
	mov	r0, #0x83
	pop	{r4, r5, r6, lr}
	bx	lr
notready:
	mov	r0, #0x84
	pop	{r4, r5, r6, lr}
	bx	lr

	.org	0x400
vtable:
	.word	0
	.word	0
	.word	CAVE + (gate - cave)		@ +0x8 availability gate
	.word	CAVE + (execute - cave)		@ +0xc execute
handler:
	.word	CAVE + (vtable - cave)		@ handler object: first word = vtable ptr
