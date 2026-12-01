@ kp_custom_image_k1: stubs and look data in the KP 1.31 image-B cave.
@ Assembled by armasm.py at BASE; kp_custom_image_k1.py holds the result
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
s_cim:	cmp	r1, #0x2B
	blo	1f
	cmp	r1, #0x30
	bhi	1f
	ldr	r4, =cimtab_abs - 0x2B
	ldrb	r4, [r4, r1]
	b	D4_exit
1:	cmp	r1, #12
	b	D4_back

@ D9 Custom Image screen initial focus: the new codes focus the Auto cell
	FW	D9_back, 0x4076BCE0
	FW	D9_auto, 0x4076BD1C
s_focus: cmp	r0, #0x2B
	blo	1f
	cmp	r0, #0x30
	bls	D9_auto
1:	cmp	r0, #13
	b	D9_back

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

@ ---- C: per-look user parameters, rows code + 0x40 (bank +0x880..+0x8BB) ----
	.set	ST_SET, 0x40708C88	@ (obj, row, idx, value, [sp] bank)
	.set	ST_GET, 0x40708CE0	@ (obj, row, idx, bank)
	.set	UP_GET, 0x40730A5C	@ (this, code, idx, bank): user value or default

@ C1 setter (r4 code, r5 bank, r6 this, r7 value, r8 idx; r9 free).
@ A row whose p0 (base CI type) is 0 has never been written: fill it with the
@ defaults first (p9..p1, then p0, so UP_GET keeps returning defaults).
	FW	C1_back, 0x407309E8
	FW	C1_write, 0x407309EC
s_set:	cmp	r4, #0x2B
	blo	1f
	cmp	r4, #0x30
	bhi	1f
	sub	sp, sp, #8		@ [sp] bank argument, [sp+4] value
	add	r0, r6, #24
	add	r1, r4, #0x40
	mov	r2, #0
	mov	r3, r5
	BLA	ST_GET
	cmp	r0, #0
	bne	3f
	mov	r9, #9
2:	mov	r0, r6
	mov	r1, r4
	mov	r2, r9
	mov	r3, r5
	BLA	UP_GET
	str	r0, [sp, #4]
	mov	r3, r0
	str	r5, [sp]
	add	r0, r6, #24
	add	r1, r4, #0x40
	mov	r2, r9
	BLA	ST_SET
	ldr	r3, [sp, #4]
	str	r5, [sp]
	ldr	r0, [r6, #0x10]
	add	r1, r4, #0x40
	mov	r2, r9
	BLA	ST_SET
	subs	r9, r9, #1
	bpl	2b
3:	add	sp, sp, #8
	add	r4, r4, #0x40
	b	C1_write
1:	cmp	r4, #13
	b	C1_back

@ C2 getter (r5 code, r6 this, r7 bank, r8 idx): the row, or the defaults
	FW	C2_back, 0x40730A8C
	FW	C2_def, 0x40730ABC	@ master-preset defaults for r5
	FW	C2_exit, 0x40730B10	@ mov r4, r0 ...
s_get:	cmp	r5, #0x2B
	blo	1f
	cmp	r5, #0x30
	bhi	1f
	add	r0, r6, #24
	add	r1, r5, #0x40
	mov	r2, #0
	mov	r3, r7
	BLA	ST_GET
	cmp	r0, #0
	beq	C2_def
	add	r0, r6, #24
	add	r1, r5, #0x40
	mov	r2, r8
	mov	r3, r7
	BLA	ST_GET
	b	C2_exit
1:	cmp	r5, #13
	b	C2_back

@ C3 reset of a bank (r4 bank, r5 this): mark the six rows unwritten in both
@ copies, then the call the site made (lr still points back into the reset).
	FW	MP_OBJ, 0x40333D28
s_reset: movw	r1, #0x70E
	mul	r1, r4, r1
	add	r1, r1, #0x880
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

	.org	0x1000
@ D2 selector list (GuiSwitchState key 0x20): the KP's 13, then the K-1 II
@ grid order of the six. Fixed at BASE + 0x1000 (the module points at it).
sellist: .byte	0x0C, 0x01, 0x00, 0x02, 0x03, 0x04, 0x08, 0x05, 0x0A, 0x07, 0x06, 0x0B, 0x09
	.byte	0x2B, 0x30, 0x2C, 0x2D, 0x2E, 0x2F
@ control-panel cycle (panel indices; 12 stands for Cross Processing's
@ variants), the KP's 13 then the six in the same order. At BASE + 0x1013.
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
