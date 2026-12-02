@ kp/log_custom_image: the Flat -> Log stub in the KP 1.31 image-B cave.
@ Assembled by armasm.py at CAVE into log_custom_image.hex; the module's EDIT
@ turns `ldr r0, [r5, #0xc40]` at SITE (FUN_4032D510's plain path) into
@ `b CAVE`. The Log curve (256 u16) follows at TABLE, built by the module.
	.syntax unified
	.arm
	.text
	.set	CAVE, 0x40F80000
	.set	TABLE, CAVE + 0x80
cave:
	.macro	FW name, va		@ a firmware address as a cave-relative label
	.set	\name, cave + (\va - CAVE)
	.endm
	.macro	BLA va			@ bl to a firmware VA (a plain bl relocates)
	.word	0xEB000000 | (((\va - CAVE - (. - cave) - 8) >> 2) & 0xFFFFFF)
	.endm
	FW	back, 0x4032D6FC	@ SITE + 4
	FW	tail, 0x4032D768	@ the common tail

	ldr	r0, [r5, #0xc14]	@ develop struct
	ldr	r0, [r0, #0x44]		@ CI type
	cmp	r0, #10			@ Flat
	ldrne	r0, [r5, #0xc40]	@ the replaced word
	bne	back
	.irp	r, r9, r8, r7, r6	@ R G B Y = the Log curve
	mov	r0, \r
	movw	r1, #(TABLE & 0xFFFF)
	movt	r1, #(TABLE >> 16)
	mov	r2, #0x200
	BLA	0x40748D9C		@ memcpy
	.endr
	strb	r11, [r5, #0xc1a]
	mov	r0, #0
	str	r0, [r5, #0xc40]
	b	tail
