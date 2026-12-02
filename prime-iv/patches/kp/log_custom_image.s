@ kp/log_custom_image: Flat -> Log stubs in the KP 1.31 image-B cave.
@ Assembled by armasm.py at CAVE into log_custom_image.hex; the module's
@ EDITS branch to the entry table below. The Log curve (256 u16) follows at
@ TABLE, built by the module. Flat is CI type 10 and Custom Image code 10.
	.syntax unified
	.arm
	.text
	.set	CAVE, 0x40F80000
	.set	TABLE, CAVE + 0x100
cave:
	.macro	FW name, va		@ a firmware address as a cave-relative label
	.set	\name, cave + (\va - CAVE)
	.endm
	.macro	BLA va			@ bl to a firmware VA (a plain bl relocates)
	.word	0xEB000000 | (((\va - CAVE - (. - cave) - 8) >> 2) & 0xFFFFFF)
	.endm

@ ---- entry table: EDITS branch to CAVE + 4 * index ----
	b	gamma			@ 0  b  at 0x4032D6F8 (tone tables)
	b	edit			@ 1  b  at 0x40770034 (parameter screen)
	b	summary			@ 2  bl at 0x4076C850 (look screen)
	b	raw			@ 3  b  at 0x40879B20 (RAW dev. Parameter Adj.)
	b	rawsum			@ 4  bl at 0x4087F198 (RAW dev. look screen)

@ FUN_4032D510's plain path, replaced `ldr r0, [r5, #0xc40]`
	FW	gamma_back, 0x4032D6FC
	FW	tail, 0x4032D768	@ the common tail
gamma:
	ldr	r0, [r5, #0xc14]	@ develop struct
	ldr	r0, [r0, #0x44]		@ CI type
	cmp	r0, #10			@ Flat
	ldrne	r0, [r5, #0xc40]	@ the replaced word
	bne	gamma_back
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

@ 0x4076FFBC (CustomImageParameterMode, RestrictionArrangeParameter): which
@ parameter items the edit screen shows, a byte each (+0x52 saturation,
@ +0x54 hue, +0x58 high/low key, +0x59 contrast, +0x5A contrast highlight
@ and shadow, +0x5B sharpness); r0 = 1. Code 10's jump-table entry (the
@ plain looks' 0x4077003C) comes here: saturation, hue and sharpness only.
	FW	edit_sharp, 0x4077005C	@ strb r0, [r4, #0x5b]; then the common end
edit:
	strb	r0, [r4, #0x52]
	strb	r0, [r4, #0x54]
	b	edit_sharp

@ 0x4076C784 (CustomImageMode): the look screen's parameter summary.
@ r9 / r7 / r6 = show high/low key / contrast / highlight-shadow contrast;
@ replaced `mov r1, r9` before the key item's call; lr is dead here.
summary:
	ldrh	r1, [r5, #0x46]		@ Custom Image code
	cmp	r1, #10			@ Flat
	moveq	r9, #0
	moveq	r7, #0
	moveq	r6, #0
	mov	r1, r9			@ the replaced word
	bx	lr

@ 0x40879AD8 (RawDevelopmentCustomImageParameterSetMode): jump table on
@ the CI type (+0x4C), r0 = 1, r1 = 0; one byte per item: +0x61
@ saturation, +0x62 hue, +0x63 high/low key, +0x64 contrast (and its
@ highlight / shadow), +0x65 sharpness. Type 10's entry (the plain looks'
@ 0x40879B28) comes here: saturation, hue and sharpness.
	FW	raw_tail, 0x40879B4C	@ +0x65 +0x66 = 1, +0x67 = 0, the end
raw:
	strb	r0, [r4, #0x61]
	strb	r0, [r4, #0x62]
	strb	r1, [r4, #0x63]
	strb	r1, [r4, #0x64]
	b	raw_tail

@ 0x4087F0C4 (RawDevelopmentCustomImageSetMode): RAW development's look
@ screen summary, keyed by CI type (+0x4C): r9 / r8 / r5 = show key /
@ contrast / highlight-shadow; replaced `mov r1, r9`.
rawsum:
	ldrb	r1, [r6, #0x4c]		@ CI type
	cmp	r1, #10			@ Flat
	moveq	r9, #0
	moveq	r8, #0
	moveq	r5, #0
	mov	r1, r9			@ the replaced word
	bx	lr
