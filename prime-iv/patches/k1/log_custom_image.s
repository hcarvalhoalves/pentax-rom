@ k1/log_custom_image: the Flat -> Log stub in the K-1 II 2.51 image-B cave.
@ Assembled by armasm.py at CAVE into log_custom_image.hex; the module's EDIT
@ turns `cmp r1, #18` at SITE (FUN_40232D10, r1 = CI type) into `b CAVE`.
@ The Log curve (256 u16) follows at TABLE, built by the module.
	.syntax unified
	.arm
	.text
	.set	CAVE, 0x40F40000
	.set	TABLE, CAVE + 0x80
cave:
	.macro	FW name, va		@ a firmware address as a cave-relative label
	.set	\name, cave + (\va - CAVE)
	.endm
	.macro	BLA va			@ bl to a firmware VA (a plain bl relocates)
	.word	0xEB000000 | (((\va - CAVE - (. - cave) - 8) >> 2) & 0xFFFFFF)
	.endm
	FW	back, 0x40232F04	@ SITE + 4: the Gold beq
	FW	gold_exit, 0x40232EE8	@ the Gold branch's exit (tables changed)

	cmp	r1, #10			@ Flat
	beq	flat
	cmp	r1, #18			@ the replaced word
	b	back
flat:					@ R G B Y (r10 r9 r8 r6) = the Log curve
	.irp	r, r10, r9, r8, r6
	mov	r0, \r
	movw	r1, #(TABLE & 0xFFFF)
	movt	r1, #(TABLE >> 16)
	mov	r2, #0x200
	BLA	0x40683FF4		@ memcpy
	.endr
	b	gold_exit
