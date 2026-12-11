@ k1/block0_read_selftest: emulator-only proof for block0_read. Assembled by
@ armasm.py at CAVE into block0_read_selftest.hex.
@
@ There is no USB device model in the emulator (TODO.md), so this stub drives
@ the real vendor dispatcher directly, the way a host 0xF0 "Send Command" would.
@ Its EDIT replaces FUN_406affc0's first instruction (the mode-change logger
@ "New Mode Id %d", reached after boot settles), then falls back to the stock
@ prologue; it runs on each mode change (a few times before the keys script
@ quits -- the host check reads the first B0SELFTEST block).
@
@ The loaded firmware image is mapped read-only, so the CameraCommand goes on
@ the stack (writable). For pages 0,1,2 it sets group=0x06 / cmd=page, calls
@ FUN_406e6910(dispatcher, 6, 0, cameraCmd) and prints, to the console UART, the
@ group-0x06 handler slot (to show block0_read registered it at FUN_40439e1c),
@ the returned status, the result word count, an additive sum of the 512 result
@ words and the first 8 words (page 0 begins "FUJITSU!"). The host-side check
@ (test_block0_read.py) compares the sum and head words with nandfw.py's block 0.
	.syntax unified
	.arm
	.text
	.set	CAVE, 0x40F44000
cave:
	.macro	BLA va
	.word	0xEB000000 | (((\va - CAVE - (. - cave) - 8) >> 2) & 0xFFFFFF)
	.endm
	.macro	BA va
	.word	0xEA000000 | (((\va - CAVE - (. - cave) - 8) >> 2) & 0xFFFFFF)
	.endm
	@ format strings at fixed cave offsets, so movw/movt load a plain literal
	.set	F_SLOT,   CAVE + 0x300
	.set	F_PAGE,   CAVE + 0x320
	.set	F_STATUS, CAVE + 0x340
	.set	F_WC,     CAVE + 0x360
	.set	F_SUM,    CAVE + 0x380
	.set	F_W,      CAVE + 0x3A0

st_detour:
	push	{r0, r1, r4, r5, r6, r7, r8, r9, r10, r11, lr}	@ e92d4ff3: replaced prologue
	push	{r0, r1, r4, r5, r6, r7, r8, r9, r10, r11, lr}	@ preserve across the detour (44+44 bytes: 8-aligned)
	sub	sp, sp, #0xB00			@ a CameraCommand on the (writable) stack
	mov	r6, sp				@ r6 = cameraCmd
	BLA	0x408C912C			@ dispatcher-base getter
	ldr	r5, [r0, #4]			@ r5 = dispatcher
	cmp	r5, #0
	beq	done_st
	ldr	r3, [r5, #0x54]			@ group-0x06 slot (dispatcher+0x3c+6*4)
	mov	r0, #1
	mov	r1, #0
	movw	r2, #(F_SLOT & 0xFFFF)
	movt	r2, #(F_SLOT >> 16)
	BLA	0x4067C0F4
	mov	r4, #0				@ page = 0
page_loop:
	mov	r0, #6
	strb	r0, [r6, #0xAF8]		@ group = 0x06
	strb	r4, [r6, #0xAF9]		@ cmd  = page
	mov	r0, #0
	str	r0, [r6, #4]			@ clear result word count
	mov	r0, r5				@ dispatcher
	mov	r1, #6				@ group
	mov	r2, #0				@ arg3
	mov	r3, r6				@ cameraCmd
	BLA	0x406E6910			@ dispatch -> r0 = status
	mov	r8, r0				@ r8 = status
	add	r1, r6, #8			@ result words
	mov	r7, #0				@ r7 = sum
	mov	r9, #0
sum_loop:
	ldr	r0, [r1], #4
	add	r7, r7, r0
	add	r9, r9, #1
	cmp	r9, #0x200			@ 512 words
	blt	sum_loop
	mov	r0, #1
	mov	r1, #0
	movw	r2, #(F_PAGE & 0xFFFF)
	movt	r2, #(F_PAGE >> 16)
	mov	r3, r4
	BLA	0x4067C0F4
	mov	r0, #1
	mov	r1, #0
	movw	r2, #(F_STATUS & 0xFFFF)
	movt	r2, #(F_STATUS >> 16)
	mov	r3, r8
	BLA	0x4067C0F4
	ldr	r3, [r6, #4]			@ result word count
	mov	r0, #1
	mov	r1, #0
	movw	r2, #(F_WC & 0xFFFF)
	movt	r2, #(F_WC >> 16)
	BLA	0x4067C0F4
	mov	r3, r7				@ sum
	mov	r0, #1
	mov	r1, #0
	movw	r2, #(F_SUM & 0xFFFF)
	movt	r2, #(F_SUM >> 16)
	BLA	0x4067C0F4
	mov	r10, #0
head_loop:
	add	r0, r6, #8
	ldr	r3, [r0, r10, lsl #2]		@ result word[r10]
	mov	r0, #1
	mov	r1, #0
	movw	r2, #(F_W & 0xFFFF)
	movt	r2, #(F_W >> 16)
	BLA	0x4067C0F4
	add	r10, r10, #1
	cmp	r10, #8
	blt	head_loop
	add	r4, r4, #1
	cmp	r4, #3
	blt	page_loop
done_st:
	add	sp, sp, #0xB00
	pop	{r0, r1, r4, r5, r6, r7, r8, r9, r10, r11, lr}
	BA	0x406AFFC4			@ back to FUN_406affc0 + 4

	@ format strings at the fixed offsets the F_* constants name
	.org	0x300
	.asciz	"B0SELFTEST slot6 0x%08x"
	.org	0x320
	.asciz	"B0SELFTEST page %d"
	.org	0x340
	.asciz	"B0SELFTEST status 0x%x"
	.org	0x360
	.asciz	"B0SELFTEST words %d"
	.org	0x380
	.asciz	"B0SELFTEST sum 0x%08x"
	.org	0x3A0
	.asciz	"B0SELFTEST w 0x%08x"
