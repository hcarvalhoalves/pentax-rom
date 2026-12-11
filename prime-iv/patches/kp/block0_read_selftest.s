@ kp/block0_read_selftest: emulator-only proof for kp/block0_read. Assembled by
@ armasm.py at CAVE into block0_read_selftest.hex.
@
@ No USB device model exists (TODO.md), so this drives the real vendor dispatcher
@ directly. The KP mode-change logger has no clean prologue to splice, so this
@ EDIT replaces one instruction mid-function: the `add r2, pc, #..` (e28f2f8e)
@ at 0x404ce4d8 that loads "New Mode Id %d" just before the printf at 0x404ce4e8,
@ reached on each mode change after boot. The detour saves all registers, drives
@ group 0x06 pages 0/1/2 (FUN_406e6910 0x409c2608) and prints, restores, then
@ reproduces the replaced ADR (r2 = the "New Mode Id %d" string 0x404ce718, set
@ position-independently since the ADR cannot run from the cave) and returns.
@
@ Prints, per page: the group-0x06 handler slot (to show block0_read registered
@ it), status, an additive sum of the 512 result words and the first 8 words
@ (page 0 begins "FUJITSU!"). test_block0_read.py checks them against block 0 of
@ the NAND the board booted from.
	.syntax unified
	.arm
	.text
	.set	CAVE, 0x40F84000
cave:
	.macro	BLA va
	.word	0xEB000000 | (((\va - CAVE - (. - cave) - 8) >> 2) & 0xFFFFFF)
	.endm
	.macro	BA va
	.word	0xEA000000 | (((\va - CAVE - (. - cave) - 8) >> 2) & 0xFFFFFF)
	.endm
	.set	F_SLOT,   CAVE + 0x300
	.set	F_PAGE,   CAVE + 0x320
	.set	F_STATUS, CAVE + 0x340
	.set	F_WC,     CAVE + 0x360
	.set	F_SUM,    CAVE + 0x380
	.set	F_W,      CAVE + 0x3A0

st_detour:
	push	{r0, r1, r2, r3, r4, r5, r6, r7, r8, r9, r10, r11, r12, lr}	@ save all (mid-function splice)
	sub	sp, sp, #0xB00			@ a CameraCommand on the stack
	mov	r6, sp
	BLA	0x4094C1D0			@ dispatcher-base getter
	ldr	r5, [r0, #4]			@ dispatcher
	cmp	r5, #0
	beq	done_st
	ldr	r3, [r5, #0x54]			@ group-0x06 slot (diagnostic)
	mov	r0, #1
	mov	r1, #0
	movw	r2, #(F_SLOT & 0xFFFF)
	movt	r2, #(F_SLOT >> 16)
	BLA	0x40741954			@ FUN_4067c0f4 printf
	mov	r4, #0
page_loop:
	mov	r0, #6
	strb	r0, [r6, #0xAF8]
	strb	r4, [r6, #0xAF9]
	mov	r0, #0
	str	r0, [r6, #4]
	mov	r0, r5
	mov	r1, #6
	mov	r2, #0
	mov	r3, r6
	BLA	0x409C2608			@ FUN_406e6910 dispatch -> r0 status
	mov	r8, r0
	add	r1, r6, #8
	mov	r7, #0
	mov	r9, #0
sum_loop:
	ldr	r0, [r1], #4
	add	r7, r7, r0
	add	r9, r9, #1
	cmp	r9, #0x200
	blt	sum_loop
	mov	r0, #1
	mov	r1, #0
	movw	r2, #(F_PAGE & 0xFFFF)
	movt	r2, #(F_PAGE >> 16)
	mov	r3, r4
	BLA	0x40741954
	mov	r0, #1
	mov	r1, #0
	movw	r2, #(F_STATUS & 0xFFFF)
	movt	r2, #(F_STATUS >> 16)
	mov	r3, r8
	BLA	0x40741954
	ldr	r3, [r6, #4]
	mov	r0, #1
	mov	r1, #0
	movw	r2, #(F_WC & 0xFFFF)
	movt	r2, #(F_WC >> 16)
	BLA	0x40741954
	mov	r3, r7
	mov	r0, #1
	mov	r1, #0
	movw	r2, #(F_SUM & 0xFFFF)
	movt	r2, #(F_SUM >> 16)
	BLA	0x40741954
	mov	r10, #0
head_loop:
	add	r0, r6, #8
	ldr	r3, [r0, r10, lsl #2]
	mov	r0, #1
	mov	r1, #0
	movw	r2, #(F_W & 0xFFFF)
	movt	r2, #(F_W >> 16)
	BLA	0x40741954
	add	r10, r10, #1
	cmp	r10, #8
	blt	head_loop
	add	r4, r4, #1
	cmp	r4, #3
	blt	page_loop
done_st:
	add	sp, sp, #0xB00
	pop	{r0, r1, r2, r3, r4, r5, r6, r7, r8, r9, r10, r11, r12, lr}
	movw	r2, #(0x404CE718 & 0xFFFF)	@ reproduce the ADR: r2 = "New Mode Id %d"
	movt	r2, #(0x404CE718 >> 16)
	BA	0x404CE4DC			@ back to the instruction after the splice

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
