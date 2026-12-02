@ k1/log_custom_image: Flat -> Log stubs in the K-1 II 2.51 image-B cave.
@ Assembled by armasm.py at CAVE into log_custom_image.hex; the module's
@ EDITS branch to the entry table below. The Log curve (256 u16) follows at
@ TABLE, built by the module. Flat is CI type 10 and Custom Image code 10.
	.syntax unified
	.arm
	.text
	.set	CAVE, 0x40F40000
	.set	TABLE, CAVE + 0x100
cave:
	.macro	FW name, va		@ a firmware address as a cave-relative label
	.set	\name, cave + (\va - CAVE)
	.endm
	.macro	BLA va			@ bl to a firmware VA (a plain bl relocates)
	.word	0xEB000000 | (((\va - CAVE - (. - cave) - 8) >> 2) & 0xFFFFFF)
	.endm

@ ---- entry table: EDITS branch to CAVE + 4 * index ----
	b	gamma			@ 0  b   at 0x40232F00 (tone tables)
	b	edit			@ 1  beq at 0x4073CEEC (parameter screen)
	b	summary			@ 2  bl  at 0x407395B8 (look screen)
	b	raw			@ 3  b   at 0x40858020 (RAW dev. Parameter Adj.)
	b	rawsum			@ 4  bl  at 0x4085D83C (RAW dev. look screen)

@ FUN_40232D10, r1 = CI type, replaced `cmp r1, #18` (Gold's test)
	FW	gamma_back, 0x40232F04	@ the Gold beq
	FW	gold_exit, 0x40232EE8	@ the Gold branch's exit (tables changed)
gamma:
	cmp	r1, #10			@ Flat
	beq	flat
	cmp	r1, #18			@ the replaced word
	b	gamma_back
flat:					@ R G B Y (r10 r9 r8 r6) = the Log curve
	.irp	r, r10, r9, r8, r6
	mov	r0, \r
	movw	r1, #(TABLE & 0xFFFF)
	movt	r1, #(TABLE >> 16)
	mov	r2, #0x200
	BLA	0x40683FF4		@ memcpy
	.endr
	b	gold_exit

@ FUN_4073CE54 (CustomImageParameterMode, RestrictionArrangeParameter):
@ which parameter items the edit screen shows, a byte each (+0x52
@ saturation, +0x54 hue, +0x59 high/low key, +0x5A contrast, +0x5B
@ contrast highlight and shadow, +0x5C sharpness); r0 = 1. Flat's
@ `beq 0x4073D020` (the plain looks' set) comes here: saturation, hue and
@ sharpness only, as Reversal Film (code 6) keeps sharpness only.
	FW	edit_sharp, 0x4073D040	@ strb r0, [r4, #0x5c]; then the common end
edit:
	strb	r0, [r4, #0x52]
	strb	r0, [r4, #0x54]
	b	edit_sharp

@ FUN_407394D8 (CustomImageMode): the look screen's parameter summary.
@ r10 / r9 / r5 = show high/low key / contrast / highlight-shadow contrast;
@ replaced `mov r1, r10` before the key item's call; lr is dead here (the
@ function pops it).
summary:
	ldrh	r1, [r6, #0x46]		@ Custom Image code
	cmp	r1, #10			@ Flat
	moveq	r10, #0
	moveq	r9, #0
	moveq	r5, #0
	mov	r1, r10			@ the replaced word
	bx	lr

@ FUN_40857FC4 (RawDevelopmentCustomImageParameterSetMode): r2 = CI type
@ (+0x4C), r0 = 1, r1 = 0; one byte per item: +0x62 saturation, +0x63 hue,
@ +0x64 high/low key, +0x65 contrast (and its highlight / shadow), +0x66
@ sharpness. Replaced `cmp r2, #10`: Flat keeps saturation, hue and
@ sharpness (the plain looks' tail 0x408580E8 sets +0x66 +0x67, clears +0x68).
	FW	raw_tail, 0x408580E8
	FW	raw_back, 0x40858024	@ cmpne r2, #11
raw:
	cmp	r2, #10
	bne	raw_back		@ the replaced compare's flags
	strb	r0, [r4, #0x62]
	strb	r0, [r4, #0x63]
	strb	r1, [r4, #0x64]
	strb	r1, [r4, #0x65]
	b	raw_tail

@ FUN_4085D754 (RawDevelopmentCustomImageSetMode): RAW development's look
@ screen summary, as FUN_407394D8 but keyed by CI type (+0x4C): r9 / r8 /
@ r5 = show key / contrast / highlight-shadow; replaced `mov r1, r9`.
rawsum:
	ldrb	r1, [r6, #0x4c]		@ CI type
	cmp	r1, #10			@ Flat
	moveq	r9, #0
	moveq	r8, #0
	moveq	r5, #0
	mov	r1, r9			@ the replaced word
	bx	lr
