@ kp/seasonal_custom_image: stubs and look data in the KP 1.31 image-B cave.
@ Assembled by armasm.py at BASE; seasonal_custom_image.py holds the result
@ (CODE_HEX) and the jump-ins (EDITS) to the entry table below. See the module
@ docstring for what each site is.
@ Codes: preset/UI 0x2B..0x30 = SATOBI, HARUBENI, KATEN, KYUSHU, FUYUNO, Gold;
@ CI type 13..18 in the same order (the K-1 II numbers).
	.syntax unified
	.arm
	.text
	.set	BASE, 0x40F64A00
	.set	DON, 0x40F68000		@ donor data (build()): 6 look matrices
	.set	GOLD, DON + 0x100	@ Gold tone curves, 3 x 256 u16
cave:
	.macro	FW name, va		@ a firmware address as a cave-relative label
	.set	\name, cave + (\va - BASE)
	.endm
	.macro	BLA va			@ bl to a firmware VA (a plain bl relocates)
	.word	0xEB000000 | (((\va - BASE - (. - cave) - 8) >> 2) & 0xFFFFFF)
	.endm
	.macro	BLL label		@ bl to a cave label (a plain bl relocates)
	.word	0xEB000000 | (((\label - . - 8) >> 2) & 0xFFFFFF)
	.endm
	.macro	ABS label		@ absolute VA of a cave label
	.word	BASE + (\label - cave)
	.endm

@ ---- entry table: the module's EDITS branch here, index = ENTRIES order ----
	b	s_desc			@ 0  A1 0x40324ED8
	b	s_alt			@ 1  A2 0x40324F74
	b	s_ton			@ 2  A3 0x40324C58
	b	s_lvl			@ 3  A4 0x40325EBC
	b	s_tone			@ 4  A5 0x4032800C
	b	s_gold			@ 5  A6 0x4032D560 (beq)
	b	s_cim			@ 6  D4 0x406A105C
	b	s_focus			@ 7  D9 0x4076BCDC
	b	s_set			@ 8  C1 0x407309E4
	b	s_get			@ 9  C2 0x40730A88
	b	s_reset			@ 10 C3 0x40730CAC (bl)
	.irp	n, 0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16
	b	mp0_\n			@ 11.. master-preset getters, bank 0
	.endr
	.irp	n, 0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16
	b	mp1_\n			@ 28.. bank 1
	.endr
	b	s_sfds			@ 45 0x406E268C (smart-function dial state)
	b	s_tone2			@ 46 0x405D3558 (JPEG maker-note ImageTone)
	b	s_gcp			@ 47 0x4071ACEC GetCustomImagePanel
	b	s_scp			@ 48 0x4071AE34 SetCustomImagePanel
	b	s_pcx			@ 49 0x4079F394 (bls) panel cycle, still
	b	s_pcxm			@ 50 0x407A709C (bls) panel cycle, movie
	b	s_cells			@ 51 0x4076BCB0 Custom Image screen builder end
	b	s_onf			@ 52 0x4076CEE8 its OnFocus (cell -> code)
	b	s_setc			@ 53 0x4076CD7C its SetCode
	b	s_rap			@ 54 0x40770008 RestrictionArrangeParameter default
	b	s_dslotw		@ 55 0x407701A0 (bl) default table slot, writer
	b	s_rcells		@ 56 0x40880DAC RAW-development CI screen builder end
	b	s_rfocus		@ 57 0x40880DE4 its HandleInitialFocus
	b	s_ronf			@ 58 0x40880EF4 its OnFocus
	b	s_rbox			@ 59 0x4087F540 (bl) its cell container's size
	b	s_cinv1			@ 60 0x406A0F9C CiMode -> code (row byte 0)
	b	s_cinv2			@ 61 0x406A1774 CiMode row fill: CiMode -> code
	b	s_rpos			@ 62 0x4089E140 RAW development: code -> icon position
	b	s_rcyc			@ 63 0x408A0B8C RAW development: dial cycle
	b	s_rrap			@ 64 0x40879AEC RAW Parameter Adj.: restriction
	b	s_rsw1			@ 65 0x40879428 RAW Parameter Adj.: code switches
	b	s_rsw2			@ 66 0x4087CD18
	b	s_rsw3			@ 67 0x4087D044
	b	s_rsw4			@ 68 0x4087DA28
	b	s_rsw5			@ 69 0x4087DE84
	b	s_rdslotw		@ 70 0x4087A150 (bl) its default table: writer slot
	b	s_rdfl			@ 71 0x4087A21C its fill loop end
	b	s_touch			@ 72 0x404F816C ExtractImageTouchup (ImageTone)
	b	s_rwb			@ 73 0x4087CDAC (bl) RAW Parameter Adj. write-back
	b	s_mnid			@ 74 0x405D23AC maker note RAW-development entry: id
	b	s_mnh			@ 75 0x405D28D0 ... HARUBENI takes code 7's layout
	b	s_it1			@ 76 0x4031FA58 ImageTone -> CI type
	b	s_it2			@ 77 0x40337140
	b	s_it3			@ 78 0x405780A0
	.rept	18
	b	s_rdslot		@ 79.. (bl) its readers
	.endr
	b	s_dfl			@ 97 0x4077026C default table fill loop end
	.rept	20
	b	s_dslot			@ 98.. (bl) default table slot, readers
	.endr
	b	s_mset			@ 118 C4 0x40731250 movie user parameter set
	b	s_mget			@ 119 C5 0x407312F4 movie user parameter get
	b	s_mreset		@ 120 C6 0x40731488 (bl) movie bank reset
	b	s_vis			@ 121 0x4076C7D4 Custom Image screen: toning item
	b	s_sgu			@ 122 0x4074BDF8 USER-mode guide: toning item
	b	s_rpk1			@ 123 0x40877944 RAW Parameter Adj.: HARUBENI's items
	b	s_rpk2			@ 124 0x40878380
	b	s_rpk3			@ 125 0x408795BC
	b	s_rvis			@ 126 0x4087F118 RAW development CI screen: toning item
	b	s_mnt1			@ 127 0x40327C40 maker note: toning tag (still)
	b	s_mnh1			@ 128 0x40327F88 maker note: hue tag (still)
	b	s_mnt2			@ 129 0x405D3130 maker note: toning tag (JPEG)
	b	s_mnh2			@ 130 0x405D34D4 maker note: hue tag (JPEG)

@ ---- A: engine (CI type) ----
@ A1 descriptor for a CI type (leaf; r0 = k0 preloaded)
	FW	A1_back, 0x40324EDC
s_desc:	cmp	r1, #13
	blo	1f
	cmp	r1, #18
	bhi	1f
	ldr	r0, =desctab_abs - 13 * 4
	ldr	r0, [r0, r1, lsl #2]
	bx	lr
1:	cmp	r1, #12
	b	A1_back

@ A2 HARUBENI takes the alternate tuning pointer, as Muted/Bleach/Mono
	FW	A2_back, 0x40324F78
	FW	A2_alt, 0x40324FC4
s_alt:	cmp	r2, #14
	bne	1f
	str	r0, [r3, #0xc]
	b	A2_alt
1:	cmp	r2, #12
	b	A2_back

@ A3 HARUBENI joins the 5/7 toning path
	FW	A3_back, 0x40324C5C
	FW	A3_57, 0x40324C88
s_ton:	cmp	r0, #14
	beq	A3_57
	cmp	r0, #7
	b	A3_back

@ A4 level offset -1 for SATOBI (13) and FUYUNO (17)
	FW	A4_back, 0x40325EC0
	FW	A4_m1, 0x40325EEC
s_lvl:	cmp	r5, #13
	cmpne	r5, #17
	beq	A4_m1
	cmp	r5, #9
	b	A4_back

@ A5 maker-note ImageTone (tag 0x004F): CI type 13..18 -> 12..17, as the
@ K-1 II's FUN_40627DC0. Two KP writers share the shape (r0 CI type, r4
@ result): 0x40327FD8 and the JPEG maker note's 0x405D3524.
	.macro	TONE name, back, exit
\name:	cmp	r0, #13
	blo	1f
	cmp	r0, #18
	bhi	1f
	sub	r4, r0, #1
	b	cave + (\exit - BASE)
1:	cmp	r0, #12
	b	cave + (\back - BASE)
	.endm
	TONE	s_tone, 0x40328010, 0x40328094
	TONE	s_tone2, 0x405D355C, 0x405D35E0

@ A6 Gold RGB tone curves (reached by the beq taken when dev+0xd4 == 0)
	FW	A6_orig, 0x4032D6F8
	FW	A6_loop, 0x4032D588
s_gold:	ldr	r0, [r5, #0xc14]
	ldr	r0, [r0, #0x44]
	cmp	r0, #18
	bne	A6_orig
	ldr	r0, =GOLD
	str	r0, [sp, #0x1c]
	add	r0, r0, #512
	str	r0, [sp, #0x20]
	add	r0, r0, #512
	str	r0, [sp, #0x24]
	b	A6_loop

@ ---- D: selector ----
@ D4 GetCiMode: code 0x2B..0x30 -> CiMode 0x0C 0x0E 0x0F 0x10 0x11 0x0D
	FW	D4_back, 0x406A1060
	FW	D4_exit, 0x406A1110
s_cim:	sub	r12, r1, #13		@ a CI type 13..18 stands for its code
	cmp	r12, #5			@ (RAW Parameter Adj.'s write-back)
	addls	r1, r1, #0x2B - 13
	cmp	r1, #0x2B
	blo	1f
	cmp	r1, #0x30
	bhi	1f
	ldr	r4, =cimtab_abs - 0x2B
	ldrb	r4, [r4, r1]
	b	D4_exit
1:	cmp	r1, #12
	b	D4_back

@ D9 Custom Image screen initial focus (HandleInitialFocus, code -> cell id;
@ its default asserts): the new codes focus their own cells
	FW	D9_back, 0x4076BCE0
	FW	D9_exit, 0x4076BDA0	@ mov r0, r4; pop
s_focus: cmp	r0, #0x2B
	blo	1f
	cmp	r0, #0x30
	bhi	1f
	ldr	r4, =focustab_abs - 0x2B
	ldrb	r4, [r4, r0]
	orr	r4, r4, #0x1200000
	orr	r4, r4, #0x7000
	b	D9_exit
1:	cmp	r0, #13
	b	D9_back

@ D13 Custom Image screen builder (FUN_40769C4C, unrolled): it ends with a
@ tail call root->+0x26c(cell 0x1207012). The edit replaces the call's
@ `ldr r1,[sp,#0x40]`; with the frame still live (factory at [sp+0xB0]) the
@ stub makes that call, then creates six 64x48 icon cells 0x1207045..4A
@ (component table: the module's copy of 0x40A64A64 plus their entries),
@ adds them to the root (+0x22C), places them for both layouts (+0x3C, the
@ K-1 II's 19-cell grid: row 2 gets three, a row 3 three), registers them
@ (+0x26C) and rewrites the focus links (+0x128 {cell, 2, dir 4..7, next})
@ to the K-1 II's grid order. A link that exists is rewritten in place:
@ +0x128 asserts on a duplicate (type, dir).
	.set	CREATE, 0x406E8F0C	@ (factory, id, x, y, [sp] w, [sp+4] h)
s_cells: mov	r6, r0			@ root
	ldr	r1, [sp, #0x40]
	blx	r4
	ldr	r7, =celltab_abs
	mov	r8, #6
1:	ldr	r0, [sp, #0xB0]
	ldr	r1, [r7]
	mov	r2, #0
	mov	r3, #0
	mov	r12, #64
	str	r12, [sp]
	mov	r12, #48
	str	r12, [sp, #4]
	BLA	CREATE
	mov	r5, r0
	mov	r0, r6
	mov	r1, r5
	ldr	r12, [r6]
	ldr	r12, [r12, #0x22C]
	blx	r12
	mov	r9, #0
2:	add	r12, r7, r9, lsl #3
	ldr	r2, [r12, #4]
	ldr	r3, [r12, #8]
	mov	r0, r5
	mov	r1, r9
	ldr	r12, [r5]
	ldr	r12, [r12, #0x3C]
	blx	r12
	add	r9, r9, #1
	cmp	r9, #2
	blo	2b
	mov	r0, r6
	mov	r1, r5
	mov	r2, #0
	mov	r3, #0
	ldr	r12, [r6]
	ldr	r12, [r12, #0x26C]
	blx	r12
	add	r7, r7, #20
	subs	r8, r8, #1
	bne	1b
	ldr	r7, =linktab_abs
	BLL	s_links
	add	sp, sp, #372
	pop	{r4, r5, r6, r7, r8, r9, r10, r11, lr}
	bx	lr

@ focus links {cell, dir, next} from the table at r7 (id low bytes, ended by
@ 0) on the cells under r6 (found with r6->+8(id)): a link that exists is
@ rewritten in place, else added with +0x128 {cell, 2, dir, next, 0}.
s_links: push	{r0, lr}		@ [sp] is +0x128's fifth argument
3:	ldrb	r1, [r7, #2]		@ next
	orr	r1, r1, #0x1200000
	orr	r1, r1, #0x7000
	mov	r0, r6
	ldr	r12, [r6]
	ldr	r12, [r12, #8]
	blx	r12
	mov	r5, r0
	ldrb	r1, [r7]		@ cell
	orr	r1, r1, #0x1200000
	orr	r1, r1, #0x7000
	mov	r0, r6
	ldr	r12, [r6]
	ldr	r12, [r12, #8]
	blx	r12
	ldrb	r2, [r7, #1]		@ dir
	ldr	r12, [r0, #0xF4]	@ links {next, u8 type, dir}
	ldr	r1, [r0, #0xF8]
4:	cmp	r12, r1
	beq	5f
	ldr	r10, [r12], #4
	ldrb	r11, [r10, #4]
	cmp	r11, #2
	ldreq	r11, [r10, #8]
	cmpeq	r11, r2
	bne	4b
	str	r5, [r10]
	b	6f
5:	mov	r3, r5
	mov	r1, #0
	str	r1, [sp]
	mov	r1, #2
	ldr	r12, [r0]
	ldr	r12, [r12, #0x128]
	blx	r12
6:	add	r7, r7, #3
	ldrb	r1, [r7]
	cmp	r1, #0
	bne	3b
	pop	{r0, pc}

@ RAW development's Custom Image screen (RawDevelopmentCustomImageSetMode,
@ builder 0x4087F3F0, 12 cells, cells under 0x1207001 placed at creation):
@ the K-1 II's 18-cell grid (builder FUN_4085DC1C). The edit replaces the
@ builder's `add sp,sp,#412` before its tail call r4->+0x26C(cell 0x13); the
@ stub makes the call, creates cells 0x1207044..49 (factory [sp+0x38]),
@ adds and registers them under r4 and rewrites the links.
s_rcells: mov	r0, r4
	blx	r5
	mov	r6, r4
	ldr	r7, =rcelltab_abs
	mov	r8, #6
1:	ldr	r0, [sp, #0x38]
	ldr	r1, [r7]
	ldr	r2, [r7, #4]
	ldr	r3, [r7, #8]
	mov	r12, #64
	str	r12, [sp]
	mov	r12, #48
	str	r12, [sp, #4]
	BLA	CREATE
	mov	r5, r0
	mov	r0, r6
	mov	r1, r5
	ldr	r12, [r6]
	ldr	r12, [r12, #0x22C]
	blx	r12
	mov	r0, r6
	mov	r1, r5
	mov	r2, #0
	mov	r3, #0
	ldr	r12, [r6]
	ldr	r12, [r12, #0x26C]
	blx	r12
	add	r7, r7, #12
	subs	r8, r8, #1
	bne	1b
	ldr	r7, =rlinktab_abs
	BLL	s_links
	add	sp, sp, #412
	pop	{r4, r5, r6, r7, r8, r9, r10, r11, lr}
	bx	lr

@ its cell container 0x1207001 is 720 x 208 (`stm sp,{r0,r4}` with r4 = 208,
@ which other components share); the K-1 II's is 720 x 256, room for row 3
s_rbox:	str	r0, [sp]
	mov	r12, #256
	str	r12, [sp, #4]
	bx	lr

@ D5 RAW development keeps one 11-byte parameter row per CiMode (0x406A0D20);
@ 0x406A198C fills rows 0..11 (made 18 at 0x406A19A8) with 0x406A1770,
@ which takes the code from a CiMode switch (no default case: Bright) and
@ stores 0x406A0F98's code (asserts on an unknown CiMode) in byte 0. The
@ K-1 II's FUN_405C07A8 maps CiMode 0x0C..0x11 to 2B 30 2C 2D 2E 2F.
	FW	CI1_back, 0x406A0FA0
	FW	CI1_exit, 0x406A1050	@ mov r0, r4; pop
s_cinv1: sub	r12, r1, #12
	cmp	r12, #5
	bhi	1f
	ldr	r4, =gridtab_abs
	ldrb	r4, [r4, r12]
	b	CI1_exit
1:	cmp	r1, #12
	b	CI1_back
	FW	CI2_back, 0x406A1778
	FW	CI2_row, 0x406A180C	@ r6 = code, r7 = this
s_cinv2: sub	r12, r1, #12
	cmp	r12, #5
	bhi	1f
	mov	r7, r0
	ldr	r6, =gridtab_abs
	ldrb	r6, [r6, r12]
	b	CI2_row
1:	cmp	r1, #12
	b	CI2_back

@ RawDevelopmentParameterSetMode, its look item (+0x56, the code: byte 0
@ of the CiMode row): the icon position (0..18 the KP's; the default
@ asserts) and ChangeCustomImage, the dial's cycle over the looks (r1 != 0:
@ next; asserts on an unknown look, line 1275). After Parameter Adj. the
@ item can hold the CI type (13..18 for the new looks) instead, so both are
@ taken (the CI type as its code). The new looks take positions 19..24 (the
@ module adds them to the item's list 0x40A88FD0) and follow Cross
@ Processing in the cycle, in the grid order.
	FW	RPOS_back, 0x4089E144
	FW	RPOS_set, 0x4089E25C
s_rpos:	sub	r12, r1, #13
	cmp	r12, #5
	addls	r1, r1, #0x2B - 13
	cmp	r1, #0x2B
	blo	1f
	cmp	r1, #0x30
	bhi	1f
	ldr	r4, =rpostab_abs - 0x2B
	ldrb	r4, [r4, r1]
	b	RPOS_set
1:	cmp	r1, #12
	b	RPOS_back
	FW	RCYC_back, 0x408A0B90
	FW	RCYC_set, 0x408A0CB8	@ strb r4, [r6, #0x56]
s_rcyc:	sub	r12, r5, #13
	cmp	r12, #5
	addls	r5, r5, #0x2B - 13
	cmp	r5, #0x2B
	blo	2f
	cmp	r5, #0x30
	bls	1f
2:	cmp	r5, #9			@ Cross Processing -> next: SATOBI
	bne	4f
	cmp	r1, #0
	bne	1f
4:	cmp	r5, #1			@ the first (1) -> previous: FUYUNO
	bne	5f
	cmp	r1, #0
	beq	1f
5:	cmp	r5, #12
	b	RCYC_back
1:	ldr	r12, =rcyctab_abs
	mov	r4, #0
3:	ldrb	r2, [r12, r4]
	cmp	r2, r5
	addne	r4, r4, #1
	bne	3b
	cmp	r1, #0
	addne	r4, r4, #1
	subeq	r4, r4, #1
	cmp	r4, #18
	movhs	r4, #0
	cmn	r4, #1
	moveq	r4, #17
	ldrb	r4, [r12, r4]
	b	RCYC_set

@ its HandleInitialFocus (code at +0x4C -> cell; asserts on an unknown code).
@ Opened on a file's look, +0x4C holds the CI type (13..18 for the new
@ looks, from the ImageTone): taken as its code.
	FW	RF_back, 0x40880DE8
	FW	RF_exit, 0x40880E9C	@ mov r0, r4; pop
s_rfocus: sub	r12, r0, #13
	cmp	r12, #5
	addls	r0, r0, #0x2B - 13
	cmp	r0, #0x2B
	blo	1f
	cmp	r0, #0x30
	bhi	1f
	ldr	r4, =focustab_abs - 0x2B
	ldrb	r4, [r4, r0]
	sub	r4, r4, #1		@ the RAW screen's ids are one lower
	orr	r4, r4, #0x1200000
	orr	r4, r4, #0x7000
	b	RF_exit
1:	cmp	r0, #12
	b	RF_back

@ its OnFocus (r1 = cell id - 0x1207009): cells 0x44..0x49 -> code
	FW	RONF_back, 0x40880EF8
	FW	RONF_set, 0x40880F3C	@ strb r1, [r4, #0x4C]
s_ronf:	sub	r12, r1, #0x44 - 9
	cmp	r12, #5
	bhi	1f
	ldr	r1, =gridtab_abs
	ldrb	r1, [r1, r12]
	b	RONF_set
1:	cmp	r1, #12
	b	RONF_back

@ OnFocus (0x4076CECC, r1 = cell id): cells 0x1207045..4A -> their code,
@ then SetCode(code, 1) as for the KP's cells
	FW	ONF_back, 0x4076CEEC
	FW	ONF_set, 0x4076CF3C	@ mov r0, r4; bl SetCode
s_onf:	sub	r12, r1, #0x1200000
	sub	r12, r12, #0x7000
	sub	r12, r12, #0x45
	cmp	r12, #5
	bhi	1f
	ldr	r1, =gridtab_abs
	ldrb	r1, [r1, r12]
	mov	r2, #1
	b	ONF_set
1:	cmp	r0, #13
	b	ONF_back

@ SetCode (0x4076CD78): code -> setting value is the identity for 0..12;
@ the new codes are their own value too
	FW	SETC_back, 0x4076CD80
	FW	SETC_set, 0x4076CE48	@ strh r6, [r5, #70]; r4 = value
s_setc:	cmp	r1, #0x2B
	blo	1f
	cmp	r1, #0x30
	bhi	1f
	mov	r6, r1
	mov	r5, r0
	mov	r4, r1
	b	SETC_set
1:	cmp	r1, #13
	b	SETC_back

@ smart-function dial (C1 = Custom Image) display state: the KP-only
@ GetSmartFunctionDisplayState asserts on an unknown look (GuiModeTool.cpp
@ line 2947). It is keyed by the look's p0 (CI type, via 0x40710304), not
@ by the code. The looks' states are 39..50; the new ones get 0x6C..0x71
@ (after the last state in use, 0x6B), whose icons the module adds to the
@ state icon list 0x40A5F090.
	FW	SF_back, 0x406E2690
	FW	SF_exit, 0x406E2B60
s_sfds:	cmp	r0, #13
	blo	1f
	cmp	r0, #18
	addls	r4, r0, #0x6C - 13
	bls	SF_exit
1:	cmp	r0, #13
	b	SF_back

@ control panel (CaptureAssociatedDataHelper): code <-> panel index. The
@ KP's indices are 0..19 (Auto, the looks, Cross Processing's variants);
@ the new looks take 20..25 (code - 23). GetCustomImagePanel asserts on an
@ unknown code (line 19186).
	FW	GCP_back, 0x4071ACF0
	FW	GCP_exit, 0x4071AE28
s_gcp:	cmp	r6, #0x2B
	blo	1f
	cmp	r6, #0x30
	subls	r4, r6, #23
	bls	GCP_exit
1:	cmp	r6, #13
	b	GCP_back
	FW	SCP_back, 0x4071AE38
	FW	SCP_set, 0x4071AF60
s_scp:	cmp	r1, #20
	blo	1f
	cmp	r1, #25
	bhi	1f
	mov	r5, r2
	mov	r6, r0
	add	r4, r1, #23
	b	SCP_set
1:	cmp	r1, #20
	b	SCP_back

@ The panel's cycle (GetNextValue over a list, 0x4079F37C / movie
@ 0x407A7084) shares one register between the list's last index and the
@ "Cross Processing variant -> 12" store; the module makes the index 18, so
@ these stubs do the store with the 12.
	FW	PCX_back, 0x4079F398
	FW	PCXM_back, 0x407A70A0
s_pcx:	mov	r0, #12
	strb	r0, [r4, #0x48]
	b	PCX_back
s_pcxm:	mov	r0, #12
	strb	r0, [r4, #0x45]
	b	PCXM_back

@ CustomImageParameterMode RestrictionArrangeParameter (0x4076FFBC): which
@ parameters a look offers, a switch on the code whose default asserts
@ (line 1752). The edit replaces its default branch (code >= 12). As the
@ K-1 II's FUN_4073CE54: HARUBENI flags +52 +57 (the KP's +58..+5B after,
@ the K-1 II's +59..+5C), the others take the plain looks' case.
	FW	RAP_plain, 0x4077003C
	FW	RAP_tail, 0x40770050
	FW	RAP_assert, 0x40770084
s_rap:	cmp	r2, #0x2C
	beq	1f
	cmp	r2, #0x2B
	blo	RAP_assert
	cmp	r2, #0x30
	bls	RAP_plain
	b	RAP_assert
1:	strb	r0, [r4, #0x52]
	strb	r0, [r4, #0x57]
	b	RAP_tail

@ CustomImageParameterMode keeps each look's parameter defaults in a table
@ in its object, 9 bytes per code at +0x5E + 9 * code, filled for codes
@ 0..12 (0x40770180) and read at 20 sites (`add r0,r0,r0,lsl#3` before
@ `add r0,r0,this`). The module grows the object (0x108 -> 0x140 at
@ 0x406EBC50) and puts the new codes' rows after its end, at 0x108 + 9 * k:
@ every `code * 9` becomes a bl to these stubs (flags kept), and the fill
@ loop runs on through 0x2B..0x30.
	.macro	SLOT name, wname, past, first	@ key * 9 -> row offset; new keys past the end
\name:	mrs	r12, apsr
	cmp	r0, #\first
	addlo	r0, r0, r0, lsl #3
	subhs	r0, r0, #\first
	addhs	r0, r0, r0, lsl #3
	addhs	r0, r0, #\past
	msr	apsr_nzcvq, r12
	bx	lr
\wname:	cmp	r6, #0x2B
	addlo	r1, r6, r6, lsl #3
	subhs	r1, r6, #0x2B
	addhs	r1, r1, r1, lsl #3
	addhs	r1, r1, #\past
	bx	lr
	.endm
	SLOT	s_dslot, s_dslotw, 0x108 - 0x5E, 0x2B
	FW	DFL_loop, 0x4077018C
s_dfl:	cmp	r6, #13
	moveq	r6, #0x2B
	cmp	r6, #0x31
	blo	DFL_loop
	pop	{r4, r5, r6, pc}

@ RAW development's Parameter Adj. (RawDevelopmentCustomImageParameterSetMode)
@ keys its switches by the CiMode row's byte 1 at +0x4C, the CI type (equal
@ to the code for the KP's looks; 13..18 for the new ones). Its default
@ table is 9 bytes per look at +0x68 + 9 * type (filled per code 0..12 by
@ 0x4087A130, read at 18 sites): its object grows from 0xF4 to 0x130
@ (0x406ECA90) and the new looks' rows sit at 0xF4 + 9 * (type - 13), the
@ fill loop going on through codes 0x2B..0x30 (same order). Its restriction
@ (0x40879AEC: which items show) and the four switches that draw and reset
@ the items (plain looks / Muted and Bleach Bypass / Monochrome groups) take
@ the new looks as plain looks, except HARUBENI (14), which joins Muted and
@ Bleach Bypass's toning group (as on the Custom Image screen), and so do
@ the three item pickers 0x40877944, 0x40878380 and 0x408795BC (14 as 7).
	SLOT	s_rdslot, s_rdslotw, 0xF4 - 0x68, 13
	FW	RDFL_loop, 0x4087A13C
s_rdfl:	cmp	r6, #13
	moveq	r6, #0x2B
	cmp	r6, #0x31
	blo	RDFL_loop
	pop	{r4, r5, r6, pc}
@ On OK it writes the look's row back with byte 0 (the code) = byte 1 (the
@ CI type), the same for the KP's looks; the new looks get their code.
s_rwb:	sub	r12, r0, #13
	cmp	r12, #5
	addls	r12, r0, #0x2B - 13
	movhi	r12, r0
	strb	r12, [sp]
	bx	lr
	.macro	PLAIN name, reg, back, plain, toning
\name:	cmp	\reg, #13
	blo	1f
	.ifnb	\toning
	cmp	\reg, #14
	beq	cave + (\toning - BASE)
	.endif
	cmp	\reg, #18
	bls	cave + (\plain - BASE)
1:	cmp	\reg, #12
	b	cave + (\back - BASE)
	.endm
	PLAIN	s_rrap, r2, 0x40879AF0, 0x40879B28
	PLAIN	s_rsw1, r0, 0x4087942C, 0x408795EC, 0x4087954C
	PLAIN	s_rsw2, r0, 0x4087CD1C, 0x4087CD54
	PLAIN	s_rsw3, r0, 0x4087D048, 0x4087D080, 0x4087D0C8
	PLAIN	s_rsw4, r0, 0x4087DA2C, 0x4087DA64, 0x4087DA7C
	PLAIN	s_rsw5, r2, 0x4087DE88, 0x4087DEC0, 0x4087DEEC
	.macro	HARU7 name, site, insn	@ r0 = CI type, dead after the test
\name:	cmp	r0, #14
	moveq	r0, #7
	.word	\insn
	b	cave + (\site + 4 - BASE)
	.endm
	HARU7	s_rpk1, 0x40877944, 0xE350000B
	HARU7	s_rpk2, 0x40878380, 0xE3500007
	HARU7	s_rpk3, 0x408795BC, 0xE3500007
@ Maker note: the toning tag (0x0069) is written for CI types 5 and 7 and the
@ hue tag (0x0067) is not; HARUBENI (14) is written as they are, as the
@ K-1 II does (its JPEGs: Hue None, Bleach Bypass Toning Red).
	HARU7	s_mnt1, 0x40327C40, 0xE3500007
	HARU7	s_mnh1, 0x40327F88, 0xE3500007
	HARU7	s_mnt2, 0x405D3130, 0xE3500007
	HARU7	s_mnh2, 0x405D34D4, 0xE3500007

@ ImageTone -> CI type: four switches read a file's ImageTone (maker note
@ 0x004F; the inverse of A5) and map 0..11 to the look's CI type, asserting
@ or falling back to 0 on anything else: ExtractImageTouchup 0x404F816C
@ (playback of a RAW-developed JPEG), 0x4031FA58 and 0x405780A0 (the other
@ extractors) and 0x40337140 (a file's look for RAW development). ImageTone
@ 12..17 -> CI type 13..18.
	.macro	ITCI name, in, out, back, exit
\name:	sub	r12, \in, #12
	cmp	r12, #5
	addls	\out, \in, #1
	bls	cave + (\exit - BASE)
	cmp	\in, #12
	b	cave + (\back - BASE)
	.endm
	ITCI	s_touch, r0, r4, 0x404F8170, 0x404F821C
	ITCI	s_it1, r0, r4, 0x4031FA5C, 0x4031FB08
	ITCI	s_it2, r3, r0, 0x40337144, 0x403371D0
	ITCI	s_it3, r0, r4, 0x405780A4, 0x40578150

@ F2 the maker note's RAW-development parameter entry (0x405D2154..): a
@ 13-u16 block per code 0..42, each led by the look's id, a code the KP
@ lacks dropping out of the count. The module raises the size 0x47A ->
@ 0x516, the count and the loop end 43 -> 49 (the K-1 II's numbers); the
@ new codes get the K-1 II's ids 0x1C..0x21 (FUN_404E5FE4, without its
@ seasonal gate) and its parameter layout: the plain looks' block, HARUBENI
@ Bleach Bypass's (code 7, with the toning).
	FW	MN_back, 0x405D23B0
	FW	MN_block, 0x405D28C0	@ r0 r10, r1 block, r2 id, r3 r9
s_mnid:	cmp	r6, #0x2B
	blo	1f
	cmp	r6, #0x30
	bhi	1f
	ldr	r2, =mnidtab_abs - 0x2B
	ldrb	r2, [r2, r6]
	ldr	r0, [r5]
	mov	r3, r9
	add	r1, r0, r4, lsl #1
	b	MN_block
1:	cmp	r6, #41
	b	MN_back
	FW	MNH_back, 0x405D28D4
s_mnh:	cmp	r6, #7
	cmpne	r6, #0x2C
	b	MNH_back

@ ---- C: per-look user parameters, still rows code + 0x40 (bank +0x880..+0x8BB),
@ movie rows code + 0x38 (the +0x4E6 block: bank +0x8C4..+0x8FF) ----
@ The still (C1-C3) and movie (C4-C6) paths are twins with the same registers.

@ Setter (r4 code, r5 bank, r6 this, r7 value, r8 idx; r9 free).
@ A row whose p0 (base CI type) is 0 has never been written: fill it with the
@ defaults first (p9..p1, then p0, so UPGET keeps returning defaults).
@ ST_SET (obj, row, idx, value, [sp] bank), ST_GET (obj, row, idx, bank),
@ UPGET (this, code, idx, bank): user value or default.
	.macro	USET name, back, write, st_set, st_get, upget, row
\name:	cmp	r4, #0x2B
	blo	1f
	cmp	r4, #0x30
	bhi	1f
	sub	sp, sp, #8		@ [sp] bank argument, [sp+4] value
	add	r0, r6, #24
	add	r1, r4, #\row
	mov	r2, #0
	mov	r3, r5
	BLA	\st_get
	cmp	r0, #0
	bne	3f
	mov	r9, #9
2:	mov	r0, r6
	mov	r1, r4
	mov	r2, r9
	mov	r3, r5
	BLA	\upget
	str	r0, [sp, #4]
	mov	r3, r0
	str	r5, [sp]
	add	r0, r6, #24
	add	r1, r4, #\row
	mov	r2, r9
	BLA	\st_set
	ldr	r3, [sp, #4]
	str	r5, [sp]
	ldr	r0, [r6, #0x10]
	add	r1, r4, #\row
	mov	r2, r9
	BLA	\st_set
	subs	r9, r9, #1
	bpl	2b
3:	add	sp, sp, #8
	add	r4, r4, #\row
	b	cave + (\write - BASE)
1:	cmp	r4, #13
	b	cave + (\back - BASE)
	.endm

@ Getter (r5 code, r6 this, r7 bank, r8 idx): the row, or the defaults (DEF:
@ the master-preset defaults for r5; EXIT: mov r4, r0 ...).
	.macro	UGET name, back, def, exit, st_get, row
\name:	cmp	r5, #0x2B
	blo	1f
	cmp	r5, #0x30
	bhi	1f
	add	r0, r6, #24
	add	r1, r5, #\row
	mov	r2, #0
	mov	r3, r7
	BLA	\st_get
	cmp	r0, #0
	beq	cave + (\def - BASE)
	add	r0, r6, #24
	add	r1, r5, #\row
	mov	r2, r8
	mov	r3, r7
	BLA	\st_get
	b	cave + (\exit - BASE)
1:	cmp	r5, #13
	b	cave + (\back - BASE)
	.endm

@ Reset of a bank (r4 bank, r5 this): mark the six rows unwritten in both
@ copies, then the call the site made (lr still points back into the reset).
	FW	MP_OBJ, 0x40333D28
	.macro	URESET name, off
\name:	movw	r1, #0x70E
	mul	r1, r4, r1
	movw	r0, #\off
	add	r1, r1, r0
	add	r2, r5, #24
	ldr	r3, [r5, #0x10]
	mov	r0, #0
	mov	r12, #6
1:	strb	r0, [r2, r1]
	strb	r0, [r3, r1]
	add	r1, r1, #10
	subs	r12, r12, #1
	bne	1b
	b	MP_OBJ
	.endm

	USET	s_set, 0x407309E8, 0x407309EC, 0x40708C88, 0x40708CE0, 0x40730A5C, 0x40
	UGET	s_get, 0x40730A8C, 0x40730ABC, 0x40730B10, 0x40708CE0, 0x40
	URESET	s_reset, 0x880
	USET	s_mset, 0x40731254, 0x40731258, 0x40708D30, 0x40708D88, 0x407312C8, 0x38
	UGET	s_mget, 0x407312F8, 0x40731328, 0x4073137C, 0x40708D88, 0x38
	URESET	s_mreset, 0x8C4

@ HARUBENI shows the toning item in place of hue, as Muted (5) and Bleach
@ Bypass (7) do (K-1 II FUN_407394D8 and FUN_407193F0 test 5, 7 and 0x2C).
	FW	VIS_back, 0x4076C7D8	@ moveq r6, #1 (r1 = code is 7)
s_vis:	cmp	r1, #0x2C
	cmpne	r1, #7
	b	VIS_back
	FW	RVIS_back, 0x4087F11C	@ RAW development's grid: +0x4C code or CI type
s_rvis:	cmp	r0, #0x2C
	cmpne	r0, #14
	cmpne	r0, #7
	b	RVIS_back
	FW	SGU_back, 0x4074BDFC	@ cmpne r5, #7
s_sgu:	cmp	r5, #0x2C
	cmpne	r5, #5
	b	SGU_back

@ ---- B: master-preset getters: codes 0x2B..0x30 -> the cave nodes ----
@ Each getter is `cmp r1,#42; movgt r1,#42` at SITE, then bank 0
@ `ldr r0,[r0,r1,lsl#2]; b reader` or bank 1 `add ..; ldr r0,[r0,#0xac]; reader`.
@ CONT = the instruction that takes r0 = node.
	.macro	MP name, site, cont
\name:	cmp	r1, #0x2B
	blt	1f
	cmp	r1, #0x30
	bgt	1f
	ldr	r0, =nodetab_abs - 0x2B * 4
	ldr	r0, [r0, r1, lsl #2]
	b	cave + (\cont - BASE)
1:	cmp	r1, #42
	movgt	r1, #42
	b	cave + (\site + 8 - BASE)
	.endm
	MP	mp0_0, 0x40333d88, 0x40333d88 + 12
	MP	mp0_1, 0x40333dbc, 0x40333dbc + 12
	MP	mp0_2, 0x40333df0, 0x40333df0 + 12
	MP	mp0_3, 0x40333e24, 0x40333e24 + 12
	MP	mp0_4, 0x40333e58, 0x40333e58 + 12
	MP	mp0_5, 0x40333e8c, 0x40333e8c + 12
	MP	mp0_6, 0x40333ec0, 0x40333ec0 + 12
	MP	mp0_7, 0x40333ef4, 0x40333ef4 + 12
	MP	mp0_8, 0x40333f28, 0x40333f28 + 12
	MP	mp0_9, 0x40333f5c, 0x40333f5c + 12
	MP	mp0_10, 0x40333f90, 0x40333f90 + 12
	MP	mp0_11, 0x40333fc4, 0x40333fc4 + 12
	MP	mp0_12, 0x40333ff8, 0x40333ff8 + 12
	MP	mp0_13, 0x4033402c, 0x4033402c + 12
	MP	mp0_14, 0x40334060, 0x40334060 + 12
	MP	mp0_15, 0x40334094, 0x40334094 + 12
	MP	mp0_16, 0x403340c8, 0x403340c8 + 12
	MP	mp1_0, 0x40333d6c, 0x40333d6c + 16
	MP	mp1_1, 0x40333da0, 0x40333da0 + 16
	MP	mp1_2, 0x40333dd4, 0x40333dd4 + 16
	MP	mp1_3, 0x40333e08, 0x40333e08 + 16
	MP	mp1_4, 0x40333e3c, 0x40333e3c + 16
	MP	mp1_5, 0x40333e70, 0x40333e70 + 16
	MP	mp1_6, 0x40333ea4, 0x40333ea4 + 16
	MP	mp1_7, 0x40333ed8, 0x40333ed8 + 16
	MP	mp1_8, 0x40333f0c, 0x40333f0c + 16
	MP	mp1_9, 0x40333f40, 0x40333f40 + 16
	MP	mp1_10, 0x40333f74, 0x40333f74 + 16
	MP	mp1_11, 0x40333fa8, 0x40333fa8 + 16
	MP	mp1_12, 0x40333fdc, 0x40333fdc + 16
	MP	mp1_13, 0x40334010, 0x40334010 + 16
	MP	mp1_14, 0x40334044, 0x40334044 + 16
	MP	mp1_15, 0x40334078, 0x40334078 + 16
	MP	mp1_16, 0x403340ac, 0x403340ac + 16
	.ltorg

@ ---- data (read-only) ----
	.set	nodetab_abs, BASE + (nodetab - cave)
	.set	desctab_abs, BASE + (desctab - cave)
	.set	cimtab_abs, BASE + (cimtab - cave)
	.set	focustab_abs, BASE + (focustab - cave)
	.set	gridtab_abs, BASE + (gridtab - cave)
	.set	celltab_abs, BASE + (celltab - cave)
	.set	linktab_abs, BASE + (linktab - cave)
	.set	rcelltab_abs, BASE + (rcelltab - cave)
	.set	rpostab_abs, BASE + (rpostab - cave)
	.set	mnidtab_abs, BASE + (mnidtab - cave)
	.set	rcyctab_abs, BASE + (rcyctab - cave)
	.set	rlinktab_abs, BASE + (rlinktab - cave)

	.org	0x2000
@ D2 selector list (GuiSwitchState key 0x20): the KP's 13, then the K-1 II
@ grid order of the six. Fixed at BASE + 0x2000 (the module points at it).
sellist: .byte	0x0C, 0x01, 0x00, 0x02, 0x03, 0x04, 0x08, 0x05, 0x0A, 0x07, 0x06, 0x0B, 0x09
	.byte	0x2B, 0x30, 0x2C, 0x2D, 0x2E, 0x2F
@ control-panel cycle (panel indices; 12 stands for Cross Processing's
@ variants), the KP's 13 then the six in the same order. At BASE + 0x2013.
panlist: .byte	0x00, 0x01, 0x02, 0x03, 0x04, 0x05, 0x06, 0x07, 0x08, 0x09, 0x0A, 0x0B, 0x0C
	.byte	20, 25, 21, 22, 23, 24
cimtab:	.byte	0x0C, 0x0E, 0x0F, 0x10, 0x11, 0x0D

@ default records (13 bytes, K-1 II 2.51 FUN_40612B64): [9] = CI type
@ [1] [2] [3] [4] [5] [6] [7] [8], [10] [11]: the look's parameter defaults
rec:	.byte	0, 4, 4, 4, 4, 6, 4, 4, 0, 13, 0, 0, 0	@ SATOBI
	.byte	0, 4, 4, 3, 4, 6, 4, 2, 4, 14, 0, 1, 0	@ HARUBENI
	.byte	0, 4, 4, 5, 4, 8, 7, 1, 0, 15, 0, 1, 0	@ KATEN
	.byte	0, 4, 4, 4, 3, 5, 4, 3, 0, 16, 0, 1, 0	@ KYUSHU
	.byte	0, 4, 4, 5, 7, 8, 0, 8, 0, 17, 0, 1, 0	@ FUYUNO
	.byte	0, 4, 4, 1, 4, 4, 4, 4, 0, 18, 0, 0, 0	@ Gold

	.align	2
@ master-preset nodes, as the KP's own: {vtable, record, 6-byte record,
@ ROM table, block}; one set serves both banks (bank 1 = bank 0 on the KP)
nodetab: .irp	n, 0,1,2,3,4,5
	ABS	node\n
	.endr
	.irp	n, 0,1,2,3,4,5
node\n:	.word	0x40E1F6B8, BASE + (rec + 13 * \n - cave), 0x410038EC, 0x40B41B84, 0x41055484
	.endr

@ look descriptors = the KP Bright descriptor with +04 = the look's matrix;
@ HARUBENI's +28/+2C are the shifted hue tables Muted and Bleach use
desctab: .irp	n, 0,1,2,3,4,5
	ABS	desc\n
	.endr
	.irp	n, 0,1,2,3,4,5
desc\n:	.word	0x40B76610, DON + 18 * \n, 0x41003974, 0x40B766E8, 0x40B76708
	.word	0x01000000, 0x00000001, 0x00000001, 0x40B76738, 0x40B76738
	.if	\n == 1
	.word	0x40B7677E, 0x40B76790
	.else
	.word	0x40B7676C, 0x40B7676C
	.endif
	.word	0x40B7691C, 0x40B7692E, 0x40B76940, 0x40B76952
	.endr

@ Custom Image screen cells (D13): cell id low byte per code 0x2B..0x30,
@ code per cell 0x45..0x4A (grid order SATOBI, Gold, HARUBENI..FUYUNO)
focustab: .byte	0x45, 0x47, 0x48, 0x49, 0x4A, 0x46
gridtab: .byte	0x2B, 0x30, 0x2C, 0x2D, 0x2E, 0x2F
@ RAW development look item: icon position per code 0x2B..0x30, and the
@ dial's order (the KP's 12, then the six)
rpostab: .byte	19, 21, 22, 23, 24, 20
mnidtab: .byte	0x1C, 0x1D, 0x1E, 0x1F, 0x20, 0x21	@ maker-note look id per code
rcyctab: .byte	1, 0, 2, 3, 4, 8, 5, 10, 7, 6, 11, 9, 0x2B, 0x30, 0x2C, 0x2D, 0x2E, 0x2F
	.align	2
@ {id, layout 0 x, y, layout 1 x, y}: the K-1 II's cells 0x1207014..19
celltab: .word	0x1207045, 0x1C0, 0x80, 0x2D8, 0x90
	.word	0x1207046, 0x210, 0x80, 0x328, 0x90
	.word	0x1207047, 0x260, 0x80, 0x378, 0x90
	.word	0x1207048, 0x030, 0xC0, 0x148, 0xD0
	.word	0x1207049, 0x080, 0xC0, 0x198, 0xD0
	.word	0x120704A, 0x0D0, 0xC0, 0x1E8, 0xD0
@ focus links {cell, dir, next} (id low bytes; dir 4 left, 5 right, 6 up,
@ 7 down): the K-1 II builder FUN_40736230's links, its 0x14..0x19 read as
@ 0x45..0x4A, where they differ from the KP's. Ends with 0.
linktab: .byte	0x07, 4, 0x4A, 0x07, 6, 0x47, 0x08, 6, 0x48, 0x09, 6, 0x49, 0x0A, 6, 0x4A, 0x0C, 7, 0x45
	.byte	0x0D, 6, 0x45, 0x0D, 7, 0x46, 0x0E, 6, 0x46, 0x0E, 7, 0x47, 0x0F, 7, 0x48, 0x10, 7, 0x49
	.byte	0x11, 7, 0x4A, 0x13, 5, 0x45, 0x45, 4, 0x13, 0x45, 5, 0x46, 0x45, 6, 0x0C, 0x45, 7, 0x0D
	.byte	0x46, 4, 0x45, 0x46, 5, 0x47, 0x46, 6, 0x0D, 0x46, 7, 0x0E, 0x47, 4, 0x46, 0x47, 5, 0x48
	.byte	0x47, 6, 0x0E, 0x47, 7, 0x07, 0x48, 4, 0x47, 0x48, 5, 0x49, 0x48, 6, 0x0F, 0x48, 7, 0x08
	.byte	0x49, 4, 0x48, 0x49, 5, 0x4A, 0x49, 6, 0x10, 0x49, 7, 0x09, 0x4A, 4, 0x49, 0x4A, 5, 0x07
	.byte	0x4A, 6, 0x11, 0x4A, 7, 0x0A, 0
	.align	2
@ RAW development screen: {id, x, y}, the K-1 II's cells 0x1207015..1A
rcelltab: .word	0x1207044, 368, 128
	.word	0x1207045, 448, 128
	.word	0x1207046, 528, 128
	.word	0x1207047, 608, 128
	.word	0x1207048, 48, 192
	.word	0x1207049, 128, 192
@ its links (K-1 II FUN_4085DC1C, 0x15..0x1A read as 0x44..0x49)
rlinktab: .byte	0x09, 4, 0x49, 0x09, 6, 0x47, 0x0A, 6, 0x48, 0x0B, 6, 0x49, 0x0D, 7, 0x44, 0x0E, 6, 0x44
	.byte	0x0E, 7, 0x45, 0x0F, 6, 0x45, 0x0F, 7, 0x46, 0x10, 6, 0x46, 0x10, 7, 0x47, 0x11, 7, 0x48
	.byte	0x12, 7, 0x49, 0x14, 5, 0x44, 0x44, 4, 0x14, 0x44, 5, 0x45, 0x44, 6, 0x0D, 0x44, 7, 0x0E
	.byte	0x45, 4, 0x44, 0x45, 5, 0x46, 0x45, 6, 0x0E, 0x45, 7, 0x0F, 0x46, 4, 0x45, 0x46, 5, 0x47
	.byte	0x46, 6, 0x0F, 0x46, 7, 0x10, 0x47, 4, 0x46, 0x47, 5, 0x48, 0x47, 6, 0x10, 0x47, 7, 0x09
	.byte	0x48, 4, 0x47, 0x48, 5, 0x49, 0x48, 6, 0x11, 0x48, 7, 0x0A, 0x49, 4, 0x48, 0x49, 5, 0x09
	.byte	0x49, 6, 0x12, 0x49, 7, 0x0B, 0
