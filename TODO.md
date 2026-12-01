# TODO

Progress of the [PENTAX Firmware RE Project](README.md). It is grouped by processor generation. A new emulated architecture plugs into the root [`launch.sh`](launch.sh) as `<arch>/emulator/launch-<arch>.sh` (it already recognises the K-3 II, K-5 II and K10D update files). Details and evidence are in [EMULATION.md](prime-iv/emulator/EMULATION.md) and [ARCHITECTURE.md](prime-iv/firmware/ARCHITECTURE.md) for PRIME IV, in [ARCHITECTURE.md](prime-iii/firmware/ARCHITECTURE.md) for PRIME III, in [ARCHITECTURE.md](prime-ii/firmware/ARCHITECTURE.md) for PRIME II, and in [ARCHITECTURE.md](prime/firmware/ARCHITECTURE.md) for PRIME.

## PRIME IV (K-1 Mark II, KP)

### Firmware analysis

- [x] Decompress the update files ([`pdecomp.py`](prime-iv/firmware/pdecomp.py)) and extract the A:/B:/E: drive files ([`respkg.py`](prime-iv/firmware/respkg.py))
- [x] Map images A and B, the boot, REALOS, the AMP split and the inter-core mailboxes (K-1 II 2.51)
- [x] Map the memory map, the peripheral windows and the imaging pipeline hardware
- [x] Document the KP 1.31 differences
- [x] Explain the `E000` warning (adjustment record ADJUST_GENERAL not marked "adjusted")
- [x] Find how exposure reaches the hardware (the image sensor's register link on each body)
- [x] Factory adjustment records: all 74 (K-1 II) / 64 (KP) records and their 177 / 165 items mapped (record, offset, size, RAM address, template, readers); AE sensor, AF (AfAdjustData: the +0xB4 / +0xB8 per-pixel tables are CPU-core items 4 / 5, uniform gain 0xFF and dark 0, [AF calibration](prime-iv/firmware/ARCHITECTURE.md#4f-autofocus-hardware-m100-phase-detection-sensor-and-lens-k-1-ii)), black level and defect readers traced: unadjusted they use built-in values or uniform templates, so `mknand.py` still writes only ADJUST_GENERAL ([Factory adjust records](prime-iv/firmware/ARCHITECTURE.md#factory-adjust-records), [What the adjust data covers](prime-iv/emulator/EMULATION.md#what-the-adjust-data-covers-and-whether-defaults-are-adequate))
- [x] Field-level formats of the remaining adjust records (manufacturing, block control, LCD, shading, K-1 II SENSOR_* maps, KP PLANE maps) and their KP readers: SENSOR_* (0x1A header words, validation code at both ends, 0x1D0 x 0x26A u16 maps centred on 0x2000), KP PLANE1-9 (Version / Temperature / ExposureTime / BaseGain / Offset / OB header, 0x17A x 0x1F8 maps; frame subtract and black base readers), V_SHADING header fields (the correction itself uses ROM tables) and the KP readers of every item (constant-id scan) documented; manufacturing (except 0x18), block control, LCD and the KP H/V shading items have no reader beyond FlashMemoryService's per-id loops, so the firmware never interprets their contents ([Field formats](prime-iv/firmware/ARCHITECTURE.md#field-formats), [`adjust_items_kp.txt`](prime-iv/firmware/notes/adjust_items_kp.txt))
- [x] Trace who advances the boot-stage words at 0x416A0000 / 0x416A3000: each core's RootFactory phase handlers store 1/2/(3/4)/5 through a pointer literal right before the "... is started" console line (A: System, BasicFactory, RootFactory; B adds FileSystem = 3 and Service initialized = 4), confirmed by a store watch on the K-1 II ([Core-1 release and boot handshake](prime-iv/firmware/ARCHITECTURE.md#2-core-1-release-and-boot-handshake))
- [x] Work out the meaning of the board ID and what a real KP reads: a 4-bit strap the firmware calls `BoardVer`. K-1 II 10 and KP 0 both mean a development board with no AE sensor and no mirror or shutter. On the KP, 1, 2/3 and 4 and up are successive revisions (port tables, FrontEnd ports, DSP-core handshake). A real KP most likely reads 4 or more (inferred). The exact value needs a body (its `BoardVer` console line) ([Board ID](prime-iv/firmware/ARCHITECTURE.md#board-id-boardver))
- [ ] KP with a production board ID (4 or more): the capture drive events still need hooking (PermitMirrorUp / PermitExposure / PermitMirrorDown), and the blank exposure values after LV need fixing ([Open problems (KP)](prime-iv/emulator/EMULATION.md#open-problems-kp))

### Emulator: shared core

- [x] QEMU 11 machines `pentax-k1ii` and `pentax-kp` on one shared core, body differences as data in `PentaxBody`
- [x] Both cores boot their RTOS; console on the emulated UART
- [x] Rear LCD scan-out (main layer and OSD planes)
- [x] Host keyboard as body buttons and dials; QMP `sendkey`
- [x] Body sub-MCU link (start-up information, switches, power monitor)
- [x] SD card (SDHCI/ADMA2), mounted by the firmware; card writes
- [x] JPEG decode and encode, RAW (PEF/DNG) encode
- [x] Playback with the photo, overlay and info views
- [x] Live view from a mock sensor (colour bars or `sensor-raw`)
- [x] Still capture: release, development, Exif, card file, instant review
- [x] `sensor-raw`: a body's DNG raw frame as the sensor readout; RAW captures byte-identical to the camera's own
- [x] Development (B2Y) from the programmed registers: WB, Custom Image, tone, gamma; stills and live view
- [x] AE/AWB statistics (PWCH6) computed from the raw, exact against the camera's own
- [x] Exposure-following sensor: shutter, gain, aperture, EV compensation, LV AE settles (`sensor-raw-exposure`)
- [x] Live-view and playback histograms
- [x] NAND chip model: `E000` cleared, settings persist (sparse, inverted image file)
- [x] Main switch (Q) runs the firmware's shutdown; "Camera off" screen
- [x] High-ISO noise-reduction engines (IO_ELA, SPR) complete, so ISO 3200+ stills finish
- [x] Auto power off skipped so long sessions stay up
- [x] One-line launcher ([`launch.sh`](launch.sh), at the root for every architecture; PRIME IV part in [`launch-prime-iv.sh`](prime-iv/emulator/launch-prime-iv.sh)) from a firmware zip and a DNG
- [x] Firmware time at wall-clock speed (0.98-0.995, was 0.47-0.79): precise main-loop waits on macOS, cached `sensor-raw` LV development, faster card writes and still development ([Performance](prime-iv/emulator/EMULATION.md#performance))
- [x] Shake-reduction IC (SRIC / SAMBA-Z) device model on the K-1 II: boot commands, upload checksums (sum of big-endian words), Mtor/Rtom handshake, Mrhs/Rshs frames with idle `'Y'` replies; `SAMBA-Z BOOT NG` and `SRIC Handshake NG!!` gone, the plugin no longer forces the result there ([SRIC (K-1 II)](prime-iv/emulator/EMULATION.md#sric-k-1-ii))
- [ ] SRIC: the KP's pins (its plugin result rewrite stays); replies to B's commands (shake data, the information record behind Exif tag 0x241, sensor-shift moves: SR, pixel shift, AA filter simulation)
- [x] PPU accelerator chip: a register file (writes read back under the body's replies; requests framed by the HDMAC source, no more 8-byte-header guess); the K-1 II's reads are 0x4 and 0x50, the KP's add 0x1024, 0x1108-0x111C, 0x3F016-0x3F020 ([What the board models](prime-iv/emulator/EMULATION.md#what-the-board-models))
- [ ] PPU: register side effects (status, write-1-to-clear, start bits) and the K-1 II's 0xDA (`Hs`) line: its listeners (PPU driver, CapturePreProcesserService) exist, but no run shows a request or wait that needs it
- [x] K-1 II viewfinder AE sensor: its VSYNC (no more `[ASS] AFE VSYNC ERROR`), AFE registers and metering frames from `sensor-raw` ([AE metering sensor](prime-iv/emulator/EMULATION.md#ae-metering-sensor-k-1-ii)); image A's `WaitNormalAdEnd` explained (its ADC averaging, ends since the tick fix)
- [x] K-1 II AE metering that follows the scene: P / Av / Tv / Sv track `scene-ev` about 1:1, calibrated to the as-shot EV ([AE metering sensor](prime-iv/emulator/EMULATION.md#ae-metering-sensor-k-1-ii))
- [x] K-1 II AE sensor frames no longer reach the `sensor-raw` still copy (its `readout 152x40 pitch 608 ... not copied` line every ~30 s)
- [x] K-1 II AE sensor per-readout-mode factor: the firmware is self-consistent with its table 1 / 4 / 8 / 40 (the split divides the gain by it; the wave detection normalises every type to the same mean), so the fitted 2.07 / 5.38 / 8.44 were the error: each step from a dim mode into mode 0 metered 1 EV too bright (night DNG `scene-ev` 0 -> +3: ISO 3200 -> 200). Now 1 / 4 / 8 / 40 x 2.07: 6400 -> 1600 -> 200 at -2 / 0 / +3, on both clocks ([AE metering sensor (K-1 II)](prime-iv/emulator/EMULATION.md#ae-metering-sensor-k-1-ii))
- [ ] K-1 II AE sensor frame period: the board runs it on the 67 ms VD; the firmware's tables count 40 / 33.4 ms periods (50 / 60 Hz), so the real sensor runs at 25 / 30 fps. A separate grid must keep the VSYNC away from the frame end (see the `ICOUNT=on` CANCEL fix)
- [ ] K-1 II night DNG: `scene-ev` +3 -> +5 meters only +1.3 EV in mode 0 (INF: the photometry's absolute-Bv weighting, FUN_404B85E0; check against a real body's meter on the same scene)
- [x] KP AE metering sensor: started with a non-zero board ID for its services (`k1hle` BID), its wave detection read from the PPU on INT0 (EXIU ch 7); P / Av / Tv follow `scene-ev` about 1:1, the P still takes the metered exposure ([AE metering sensor (KP)](prime-iv/emulator/EMULATION.md#ae-metering-sensor-kp))
- [x] KP AE: decode the PPU's AEWD window registers 0x2400-0x2418 and read a real KP's `AEMeteringSegments`: the window is the AE sensor's picture area (H 36 + 256 = 32 cells, V 40 + 360 = 45 rows, 8 x 8 each; columns 30-31 the black cells), which the model already uses; a real KP's segments are three 30 x 45 planes in scene order, plane 0 the brightness ([AE metering sensor (KP)](prime-iv/emulator/EMULATION.md#ae-metering-sensor-kp))
- [ ] KP AE grid vs a real KP: on the same raw the emulated segments' plane 0 anti-correlates with the scene (-0.48, the real one +0.20) and grid rows 2-3 read zero signal (47); check the cell mapping (`pentax_aewd_frame`: grid row = scene column from the right, cell column = scene row), and whether the firmware's BV shading (ROM 0x40A4E73D) expects the AE sensor's vignetting, which the model does not apply
- [x] AF groundwork behind `af=1` (default off): the M100 AF sensor link (presence, register writes, link test), image A's 1 ms AF tick, and a K-AF lens from the firmware's own F 50mm F1.4 ROM vector, so the status screen shows AF.S and the AF engine runs ([Autofocus](prime-iv/emulator/EMULATION.md#autofocus-af1-in-progress))
- [x] AF line-sensor readout (UDC1 pixel count, ADC to HDMAC1 ch5/ch6, compare IRQ 0x5D) and a phase-difference picture that follows `scene-focus`: image A computes per-area defocus from it ([Autofocus](prime-iv/emulator/EMULATION.md#autofocus-af1-in-progress))
- [x] Body AF motor: PWM H-bridge, pulse counters (timer ch2 event count, UDC3), AfMotor's control tick (timer ch5), gear backlash; no `PWM_DRIVE_ERROR`
- [x] `EX_LIGHT_COM_ERROR` gone: an empty hot shoe reads 0 on MFS ch0 (the flash shares the lens channel)
- [x] The body AF/MF lever: J (K-1 II DPU row 1 bit 2, KP row 1 bit 5, `sw_afmode`); MF shown, no AF drive
- [x] AF motor runs AfControl's whole drives: encoder edges on EXIU ch 0x10 (AfMotor's stall check), UDC3 counting towards zero, a timer that never reads the same value twice ([Autofocus](prime-iv/emulator/EMULATION.md#autofocus-af1-in-progress))
- [x] AF line-sensor picture in the firmware's block layout (18-pixel blocks = 2 halves x 9 sub-lines, one column per block, FUN_40087FD0; pairs between segments 3 / 7, 4 / 8, ...), the lens latched at readout start: the Spot defocus is linear, about 330 per block, and a half-press first drives the lens towards the subject ([Autofocus](prime-iv/emulator/EMULATION.md#autofocus-af1-in-progress))
- [x] AF defocus below one block: the picture's texture had half its pixels saturated (an unsigned-arithmetic bug); fixed, the Spot defocus is linear through 0 (about 300 per block), every area agrees in sign; the phase scale follows A's own pulse conversion (AfPulse +0x62) and its in-focus offset; the thermistor reads 25 C (it read 400 C, which skewed the AF temperature correction) ([Autofocus](prime-iv/emulator/EMULATION.md#autofocus-af1-in-progress))
- [x] AF-S that focuses: the AF motor has inertia, turns its encoder at each pulse and raises EXIU ch 0x10's interrupt, a PWM trigger sets IRQF; A's sequence runs to its end and the lens ends within 2-13 pulses of `scene-focus` (150-1100, centre point, one QEMU on the host; measured without the NAND); MF (J) still drives nothing ([Autofocus](prime-iv/emulator/EMULATION.md#autofocus-af1-in-progress))
- [x] AF focus confirmation: A's selected-point result was never valid with the old line texture (a knot every 6 blocks); with 3 A confirms, B plays the AF beep (a `pentax-audio:` line per play transfer) ([Autofocus](prime-iv/emulator/EMULATION.md#autofocus-af1-in-progress))
- [x] AF through `launch.sh` (with its NAND): AF-S searched to a hard stop (16 of 21 half-presses at subject 800), AF-C hit the stops, no focus-priority release; not the NAND (no-NAND launcher runs failed too, the AF adjust items read the same) but the drive-time readouts, which read the Spot defocus far off because the board ignored the M100 pixel clock that A stops and restarts around each zone; the count now follows PWM 0x2C012C20 (27 MHz, I): 9 of 9 AF-S half-presses beep within 2-10 pulses (150-1100), focus priority releases, AF-C 400 / 900 / 250 with no hard stop ([Autofocus](prime-iv/emulator/EMULATION.md#autofocus-af1-in-progress))
- [x] AF: the VF in-focus indicator: A's StatusLcdDriver bit-bangs a serial segment LCD driver (GPIO 0xD0002034 bits 6/7, CE on DPU reg 4 bit 2) and AfAccessor FUN_40029AE0 sets segment image byte 13 bit 7 while in focus; the board decodes the frames and logs `pentax-vf: ... in focus on|off` (on with the AF beep, off at the half-press end) ([Autofocus](prime-iv/emulator/EMULATION.md#autofocus-af1-in-progress))
- [ ] Segment LCDs (K-1 II top panel and VF bar): the board latches A's four 72-bit frames but draws nothing; the rest of the segment map is not traced; the KP's VF driver not looked at
- [x] AF stopped after the first still of a session (S and the AF button started nothing, also after MF -> capture -> AF): A's AF stays in its release sequence until B's drive task sets the shared release phase to 6 and ends the sequence (phase 0, 0x71 / 0), and `k1hle` skipped that task; it now plays both ([Autofocus](prime-iv/emulator/EMULATION.md#autofocus-af1-in-progress))
- [x] AF runs with several QEMUs at once see AfMotor stalls (its 1 ms loops on the virtual clock): `ICOUNT=on` runs the deterministic clock (`-icount`); three QEMUs at once, no stall, no read error ([Clock](prime-iv/emulator/EMULATION.md#clock-icount))
- [x] `ICOUNT=on`: K-1 II viewfinder P with a bright `sensor-raw` scene cancelled every AE-sensor frame (`CANCEL ExcuteWaveDetectExposure`) and took no still: the AE VSYNC and the VD ran on two timers re-armed from their callbacks, which drifted apart (about 10 us a frame under icount) until the VSYNC came 1.2 ms after the frame end, inside the exposure computation, every frame; both now fire on the VD's 67 ms grid, the VSYNC at the frame start: 4 of 4 stills at `scene-ev` -2 to +5 ([AE metering sensor (K-1 II)](prime-iv/emulator/EMULATION.md#ae-metering-sensor-k-1-ii))
- [x] Exact replay with keys: QEMU record / replay refuses two CPUs, so the board takes a key script on the virtual clock (`keys=FILE`, lines `MS KEY [down|up]`) and logs live keys in that format (`keys-log=FILE`); with `ICOUNT=shift=3,sleep=off` two K-1 II runs with a still gave byte-identical consoles and SD images ([Clock](prime-iv/emulator/EMULATION.md#clock-icount))
- [x] `AF_SENSOR_READ_ERROR` / `AF_DMAC_TRANSFER_ERROR` (0-3 per half-press) and `AfSensorReadout.cpp:337` assertions (0-2): two host-latency windows let the count run on: A clears the compare flag before its handler stops the pixel clock (the count now holds until the clock stop), and at a readout start the count passed the first compare before A set it (the count now advances at most 10 us of pixels in A's set-up windows) ([Autofocus](prime-iv/emulator/EMULATION.md#autofocus-af1-in-progress))
- [x] AF: 2 `AF_SENSOR_READ_ERROR` (with `AF_DMAC_TRANSFER_ERROR`) outside a half-press (boot, menu) and 0-2 `SKIP_READ_UDC_COUNT_OVER` per run, host clock only: closed as host latency (`ICOUNT=off`). Under the launcher default `ICOUNT=on` none of them, nor `VMS_CHANGE_TIME_OVER_ERROR` / `TimeUp`, in a run of boot, MENU twice, 3 half-presses (3 beeps) and a still, nor in 16 earlier half-presses ([Autofocus](prime-iv/emulator/EMULATION.md#autofocus-af1-in-progress))
- [x] KP AF readout: every readout asserted at `AfSensorReadout.cpp:1138` (`WaitAdEnd`). The KP's PPU converts the AF lines, and A reads them over MFS ch1 with its own chip select. A start (PPU register 0x100010 bit 0) now raises the PPU's INT1 line (GPIO 0xD0002000 bit 4, EXIU ch 0x1C) for AD1 and drops it for AD0, and the PPU answers reads of the line buffers. With `af=1` on the KP: no assertion, no `AF_SENSOR_READ_ERROR`, and AF drives ([Autofocus](prime-iv/emulator/EMULATION.md#autofocus-af1-in-progress))
- [ ] KP AF: the KP's own line picture. The PPU's lines show the K-1 II's layout (`af_pixel`), so a half-press searches to a hard stop and never beeps. Next: decode which KP zones pair up (AD0 holds 5 zones of 0x4A4 bytes, AD1 holds 7 of 0x268, FUN_400A22EC; the K-1 II's block reader FUN_40087FD0 has no byte-equal KP twin), then give the KP its own `af_pixel`
- [x] AF-C follows `scene-focus` changes (400, 900, 250 -> 409, 896, 264 in one half-press; same cause as the confirmation) ([Autofocus](prime-iv/emulator/EMULATION.md#autofocus-af1-in-progress))
- [x] AF-C drove past the subject and searched to a hard stop now and then: the drive-time readouts above (fixed with the pixel clock)
- [x] Focus-priority release: `k1hle` forces A's release-lock bit only while A has no AF; with `af=1` B releases once A focuses ([Autofocus](prime-iv/emulator/EMULATION.md#autofocus-af1-in-progress))
- [ ] Live-view contrast AF: the PRO contrast AF detect unit 0x20042000 is modelled (`af=1`; windows, AFINTFLG on GIC 0x40, per-window contrast / V contrast / Y from the LV picture with a defocus blur), the firmware services it every frame ([Autofocus](prime-iv/emulator/EMULATION.md#autofocus-af1-in-progress)). Left: a half-press in LV waits about 3 s and then drives a fixed far / near / far pattern to the hard stop whatever the contrast and `scene-focus`, no beep (the build before did the same): trace what the 3 s waits for and why the scan ignores the contrast (ContrastAfService's state machine IDLE / TRIGGER / INTEGRAL_FWHM_COMP / CALC_FWHM_COMP / DRIVE_LENS_COMP, FUN_404C4A10; its flags +0x58 0x3E00 in FUN_404DCC1C; lens events 0x1150000-0x1150006 in FUN_404D694C; B's own UDC3 count FUN_404C1E00); then the KP; the result units and filters
- [ ] Lens: contacts, lens ROM, aperture and AF motor. Done (`af=1`): contacts (C = 0x10), the 16-byte ROM (the firmware's F 50mm F1.4 test vector), the body AF motor ([Autofocus](prime-iv/emulator/EMULATION.md#autofocus-af1-in-progress)). Aperture: sub-MCU command 7 decoded as SendApertureControlInfo(value, mode) (0xFF mode 2 opens; a lens with LensInfo item 0x13 set gets its aperture over the lens link instead) and logged (`pentax-lens:` line); in one K-1 II run LV sent `ff 02` at entry and `26 02` at an LV still, none on the KP. Left: (1) aperture position from the command (value to f-number, from the lens ROM) used for stills: k1hle skips the release drive task, so a viewfinder still sends no command 7 today; (2) a `lens=` option with other ROMs (an A lens without `af=1`, a DA zoom for focal length / LensLrom3rd, an SDM lens for LensSdm's in-lens motor, a KAF4 lens for the lens-link aperture, FUN_4027693c); real ROM bytes need a lens dump or the firmware's other test vectors
- [ ] GPS: the K-1 II GPS button (H, sub-MCU switch byte 0 bit 6) reaches B, and the sub-MCU replies are mapped (0x5E position and status, 0x5F log record, 0x7E GpsControl; [GPS](prime-iv/emulator/EMULATION.md#gps)). Left: decode the latitude/longitude units and the status codes (from the Exif GPS writer, `SetGpsLatitude` etc.) and answer 0x5E with a fix from a machine option, then check the Exif GPS IFD and the status-screen icon; why the GPS button changes nothing on screen (GPS off in the menu, or a module check); the KP's O-GPS1 path (hot shoe)
- [x] Sub-MCU commands 0x01/0x02/0x05/0x06 and byte-mode CpuCom: B's RX table gives 0x01, 0x05 and the 64-byte, five-segment 0x06 an empty ack, now sent after the last segment; 0x02 expects none; byte mode is never selected ([Sub-MCU](prime-iv/emulator/EMULATION.md#sub-mcu-commands))
- [ ] Sub-MCU 0x06 (CpuSilcdControlInformationService, 64 bytes): likely the K-1 II top LCD's content; not decoded
- [x] B: and E: FAT drives in the NAND image: `mknand.py` maps partitions 2/3 as FAT12/FAT16 volumes (boot sector at the partition start) holding the update package's B/ and E/ files; the firmware mounts them, the camera-log / WiFi read errors are gone, the adjust restore reads its E: backups and B: writes work; screens and stills unchanged ([NAND](prime-iv/emulator/EMULATION.md#nand-nand-image))
- [ ] Factory data beyond ADJUST_GENERAL: the E: backups are the package's unadjusted templates, so every other record stays unadjusted; real values need a camera's own records (`E:\*.bin` or partition 0), which the project does not copy. Blocked without a self-made calibration (for example the black base offset or defect maps measured on the emulated sensor)
- [ ] Still shutter speed and aperture from modelled hardware instead of the plugin's report. Traced (K-1 II, static): both reach hardware only through B's drive task, which `k1hle` skips: Tv code to reload-timer ch4 (IRQ 0x84) count at 27 MHz / 32 (FUN_4057DA34, tables decoded), Av as sub-MCU command 7 from PermitMirrorUp's request FUN_4057B5DC ([Exposure](prime-iv/emulator/EMULATION.md#exposure)). Left: run the drive task (drop job 5's mirror-up / exposure posts), model ch4 with its prescaler and the magnet / encoder GPIOs it waits on, take t and F from them; then the KP (board ID 0 skips the mechanics)
- [ ] Sharpness, noise-reduction and chroma-suppression stages of the development. Found: the edge (EE1/EE2) and colour-LPF units' registers and tables, enabled in every still on both bodies, the Sharpness setting scaling the edge gain curves; the board logs their controls on each develop line ([ARCHITECTURE.md 4b](prime-iv/firmware/ARCHITECTURE.md#4b-development-of-a-still-pro-read-and-b2y-k-1-ii)). Remaining: the filter kernels and curve units (a pixel model needs a camera JPEG pair at two Sharpness settings to fit), luma NR, and SPR's chroma suppression (its +0x80..+0x2FC fields)
- [ ] Remaining development brightness gap to the camera's own JPEG. Found: not a missing stage. The reference shots used Highlight Correction (D-Range Expansion applied: K-1 II DNG MakerNote `1 2 0 0`), which records the raw about 1 EV under; the board's development of that DNG with the firmware's own ISO 400 Flat registers, times 2, gives the camera preview's mean (117/103/105 against 113/101/104; without the x2 88/76/79). In the emulator the firmware never applies it (MakerNote `Off; Enabled` with the setting on, FUN_40339fd4 decides), so it never programs the lift ([ARCHITECTURE.md 4b](prime-iv/firmware/ARCHITECTURE.md#4b-development-of-a-still-pro-read-and-b2y-k-1-ii)). Remaining: which of FUN_40339fd4's conditions fails on the board, then which register carries the x2 once it is applied; a camera JPEG + DNG pair shot without Highlight Correction would check the plain development
- [x] Blue cast on bright high-ISO stills. Not highlight clipping: a black offset. The firmware sets the post-ELF offset PZSFTA2 to -16 up to ISO 800, -32 at ISO 1600 and -64 at ISO 3200 (the real black doubles with the ISO), and the board's readout keeps the raw file's black 16 (12-bit), so up to 48 levels came off every sample: R went to about 0 (K-1 II ISO 3200 JPEG mean 2/115/160) and the pictures came out cyan and blue. The board now never subtracts more than the file's black (ISO 1600 still: natural colours); the `develop` log line shows PZSFTA2 and the WB gains, offsets and clips. Open: what raises the real black (INF: a PRO digital gain that scales the black too), and the WB offsets 0x20060040/44 (written, 0 so far, not modelled)
- [x] RGB playback histogram. Cause: the YCbCr-to-RGB job (IZA 1DLoader0 + Store2 + Csc0, list 0x20080A0C, write port format 1) was only completed, so the XCH histogram binned stale memory. The board now converts with the firmware's JFIF matrix (bytes R, G, B, the order the GUI draws); colour bars give the right peaks on both bodies ([Histograms](prime-iv/emulator/EMULATION.md#histograms))
- [x] Raw-only sensor: `sensor-raw` is the only input (no `sensor-image`, `scene-exposure` or host-scene code); without a file the board makes colour bars as the body's raw frame, so every feature runs on the raw on both bodies ([Raw-only sensor](prime-iv/emulator/EMULATION.md#raw-only-sensor))
- [x] Face frame shown end-to-end on raw, on both bodies (on the owner's private DNGs; a freely licensed K-1 II or KP DNG with a face would let others reproduce it)
- [x] Live-view zoom: OK magnifies, the IZA crop and the zoom readout modes' frame timing are followed, the 4-way pad pans; KP x2-x16 ([Live-view zoom](prime-iv/emulator/EMULATION.md#live-view-zoom))
- [x] K-1 II LV zoom beyond x2; the KP's x8/x16 band origin: the K-1 II's rear dial (`.`) steps x2, x4, x8, x10, x16 in P (one run; it did). x8 and up read a 1:1 band whose first line is CIS regs 8/9 (K-1 II) or 0x0A/0x0B (KP); the board now places the band from them (`PentaxCis.band_reg` / `band_top`, the picture's top line inferred from the centred first band), so a vertical pan past the band's edge follows the firmware ([Live-view zoom](prime-iv/emulator/EMULATION.md#live-view-zoom)). Left: the K-1 II 1:1 mode's (0x44) frame timing (its exposure takes LV's); the `DefectPixelCorrectHardware.cpp:2415` assertion at each K-1 II band change (no factory defect map)
- [ ] K-1 II LV still: in two runs of lane C's smoke (P, LV, zoom x16 or not, OK, Space 500 ms, 12 s) no JPEG came and the console stayed silent after LV entry (k1hle `pentax-lens` showed `24 02`); the viewfinder still in the same run wrote its JPEG. Not traced (the change then was the zoom window only, which these runs did not reach in one of them)
- [x] AHIP unit (GIC 0x50): live-view face detection gets a frame each LV frame, no more `[FDS] FD ERROR! (-6)` ([Face detection (AHIP)](prime-iv/emulator/EMULATION.md#face-detection-ahip))
- [x] Faces in live view: the AHIP search engine's candidate list decoded, the capture's histograms; `scene-faces` rectangles are reported, the firmware verifies them on the picture and draws the face frame (`af=1`) ([Face detection (AHIP)](prime-iv/emulator/EMULATION.md#face-detection-ahip))
- [x] Face detection from the picture itself: the AHIP search runs the AHFD library's own frontal classifier (stage 0, read from the firmware image) over the captured Y; `scene-faces` overrides it ([Face detection (AHIP)](prime-iv/emulator/EMULATION.md#face-detection-ahip))
- [ ] Faithful AHIP search: model the engine from its own table RAM (4 binarised detectors, layout decoded in ARCHITECTURE.md, AHIP search engine set-up and tables); score formula and the +0x3000 arrays inferred from the tables (a binarised soft cascade: sum += D when the bin's mask bit is set, reject below the running total of C; two C sets per detector, INF the per-frame alternation), not yet run; still open: the +0x3C/+0x40 masks, the rotation / mirror remapping, the stride, the second count +0x5C. Estimate 1-2 weeks, with a real risk of a plausible but wrong engine (no hardware trace to compare). Cheaper steps first: roll and profile candidates from the library's other classifiers, the +0x1C-0x30 search windows
- [ ] The 160 x 240 AHIP capture set-up (portrait search?): in the detector runs it came only while the LV picture was not set up (IZA output size 0, before LV); the capture's 160 x 104 planes
- [ ] KP `[FDS] FD ERROR! (-6)` when zooming in LV: the stop's 40 ms wait for an idle capture times out on the zoom's longer frames; with `af=1` it also comes now and then on entering LV, with or without `scene-faces` (3 of 16 KP runs) and with or without the detector (6 and 5 of 13 K-1 II and KP runs; 8 of 28 and 15 of 22 in a second set), also on the KP colour bars (1 of 3), cause not traced
- [ ] Face detector misses: 4 of 7 upright faces drawn in a second test set (tilted heads, a 40-pixel face next to a found smaller one, a 3/4 KP face); one 27-pixel face is rejected by the library even from `scene-faces` rectangles, cause not traced ([Face detection (AHIP)](prime-iv/emulator/EMULATION.md#face-detection-ahip))
- [ ] Live-view grid display and highlight alert: test
- [x] Movie live view on both bodies: V is the K-1 II's still/movie lever and the KP's `sw_movie`; the 16:9 band in the firmware's output window; AudioMacro DMA on HDMAC0, so a record start reaches the H.264 codec ([Movie](prime-iv/emulator/EMULATION.md#movie))
- [x] Movie recording on both bodies: the H.264 codec CPU's protocol (mailbox, status, RB_Fifo queues, RB_InfoTable records, stream ring) answered by the board, a minimal intra encoder (16 x 16 mosaic), the IZA encoder input, the AXI handshakes of the stop and of the next start (several recordings per session), the K-1 II's SRIC date overflow in the movie MakerNote; the MOV plays ([Movie](prime-iv/emulator/EMULATION.md#movie))
- [ ] Movie: a fuller encoder (the 16 luma DCs per macroblock, or I_PCM); playback's movie thumbnail colours (4:2:0 CbCr read as 4:2:2); the occasional 2 s `Audio Comlete Wait` at the stop; H.264 decode (playing a movie); 60i / 50i and 720p not tested
- [ ] Movie live-view modes' timing; the sensor's latch delay
- [ ] IZA jobs beyond playback's (180° rotation, flips, free angles); JPEG decode-time scaling
- [ ] Second card slot
- [ ] Shell input on the serial console: blocked. Cause: it has nothing to do with `cmd_dc.txt`. B's shell (0x406788A4) reads only when DebugService's stored "serial input" flag is set (0x4050785C), and only the factory mode-set service ("SERIAL INPUT : %s", 0x409050A8) sets that flag. That service reads an authenticated factory file from the card, and we don't bypass or forge it. Without the flag, the console is output only
- [x] Launcher SD-card step on Linux (it uses macOS `hdiutil` today): off macOS, `mksd.sh` runs `mksd.py`, a python FAT32 writer with diskutil's layout (no root, no mtools). Checked on macOS: `fsck_msdos` clean, files byte-identical, and both bodies boot with its card and write a JPEG on Space. Not yet run on a Linux host.
- [x] Board source files in the repository: QEMU is a submodule, `qemu/`, the project's [fork](https://github.com/hcarvalhoalves/qemu/tree/pentax) (was one patch, `prime-iv/qemu/pentax.patch`)
- [ ] Host CPU: image A spins a core in menus, LV and capture; lock-free timer and B2YFLAG reads; JPEG encode and per-block card writes ([Performance](prime-iv/emulator/EMULATION.md#performance))

### PENTAX K-1 Mark II 2.51

- [x] Boot to the status screen and menus; buttons and dials
- [x] Fix the 19.5 s self-shutdown (card-door switch, modelled sub-MCU)
- [x] Live view, and resume after a shot
- [x] Viewfinder and live-view capture
- [x] Fix the live-view freeze (aperture-ack race)
- [x] Fix the ISO 3200+ still hang
- [x] Viewfinder stills in P mode (the release waited for the AE sensor's metering)
- [x] Image A's own release sequence (its 0x71 reply): A ends it itself on the drive task's phase 6 and 0x71 / 0 (which `k1hle` plays), clears the flag and replies 0x71, so the tick hook that hid the flag is gone; three stills, playback and back give the same GUI modes as with it (af=0), and AF runs after a still (af=1)
- [ ] Release gate, mirror, exposure and ShootingInformation as device models instead of plugin jobs. Done: the DspState timeout and the ShootingInformation NULL guard are dropped on the K-1 II (traced: the flag comes with no timeout, the pointer is never NULL). Left: the release gate (+0xF0 while A has no AF; +0xF1, the live-view bit, read 0 at every viewfinder still), the posted drive events (mirror up, exposure, readout, mirror down) and the sequence end, which need the drive task's motors, encoders and reload-timer IRQs; the two `IsPowerHoldOn()` assertions per shot (power hold off again by PermitExposure / mirror down) are a lead on what the skipped drive task holds
- [ ] LCD switch-off after a shot (event 0x3F7's source; not A's `WaitNormalAdEnd`, not the AE sensor)
- [x] Live view at 15 passes a second, no `FRAME DROP` every pass (B2Y busy window; it was 7/s on both bodies)
- [x] Name the mode-dial positions (A's `emulate Mode Dial` table FUN_400BE1D0: the KP's codes; 12 is X; keys 1-9, 0 = P, Sv, Tv, Av, TAv, M, B, X, USER1, USER2)

### PENTAX KP 1.31

- [x] Boot to the status screen and menus; keys, mode, function and setting dials
- [x] Playback
- [x] Live view (timer IRQ, PPU training reply, frame pulse, aperture ack)
- [x] Capture from the viewfinder and live view; Fx1 Check no longer hangs
- [x] `sensor-raw` with a KP DNG: two-channel interleaved readout, development, statistics, RAW files byte-identical
- [x] LCD switch-off after a viewfinder shot explained (firmware behaviour)
- [ ] `m_PpuObReadComp` assertion on a capture from live view under host load
- [x] Check whether the KP uses the same high-ISO NR engines: yes, statically (same drivers, registers, masks, GIC 0x43 / 0x4F ISRs and events; the board's model is body-agnostic, so a KP ISO 3200+ still will find them). Not run: the emulated KP cannot reach a high ISO ([KP high-ISO NR](prime-iv/emulator/EMULATION.md#kp-high-iso-nr))
- [ ] KP: a way to set the ISO (neither e-dial in Sv, nor Up, changes it; P runs at the fixed ISO 100), then one ISO 3200+ still to confirm the NR engines at run time
- [x] Movie (`sw_movie` on V): movie live view and recording (common items above)
- [x] `Fx1 Check` shows a green background instead of the check picture: fixed by the still development. Check takes a check exposure and develops it with the setting under the cursor; the screen now shows the DNG's scene, or the colour bars without one ([Buttons (KP)](prime-iv/emulator/EMULATION.md#buttons-kp))
- [x] Shots-remaining line on the status screen with a card: shown since the launcher's NAND clears `E000` (inferred: its warning took the bottom row); with the launcher's empty card it reads `JPEG [card] 16` ([Boot and screens (KP)](prime-iv/emulator/EMULATION.md#boot-and-screens-kp))
- [x] Menus in English although the Japanese language files are loaded: not a fault. `LE_*`/`RT_*` are per-script fonts that load when text needs them (JP when the menu opens, on the K-1 II too); the menu language is the Language setting, English ([Boot and screens (KP)](prime-iv/emulator/EMULATION.md#boot-and-screens-kp))
- [x] What `sw_afmdsel` (F) and `sw_flpop` (X) do: F is the AF mode button (held, the status screen highlights AF mode and AF area for the dials; B's GUI reads key 0xB, e.g. FUN_405D7698 for the AF-area display); X is the flash pop-up switch, which the KP lacks; B reads it only in a factory release test (FUN_408D20A4, `RELEASE_TIMES`) ([Buttons (KP)](prime-iv/emulator/EMULATION.md#buttons-kp))
- [ ] KP e-dials change nothing on the status screen in M (launch.sh, both clocks, `af=1`), so F + dial cannot change the AF mode or area; `[` changed the shutter speed in an earlier session
- [x] Keys for USER3-5 on the mode dial: Shift+3, 4, 5 (codes 11, 9, 8); Shift+3 and Shift+5 draw `USER3` / `USER5` ([Buttons (KP)](prime-iv/emulator/EMULATION.md#buttons-kp))
- [x] `Frame Drop by Process` every LV pass (same B2Y timing fix as the K-1 II)
- [x] Occasional KP boot with no console output: a host-clock race (`ICOUNT=off`, 3 of 21 boots): core A writes its log ring before B has set the ring's buffer, faults at address 0 and stalls B; the default deterministic clock does not lose it ([Clock](prime-iv/emulator/EMULATION.md#clock-icount))
- [x] Byte 4 of the sub-MCU 0x41 reply: the cable switch / microphone jack (0 none, 1 a plug, 2 cable switch, 3 microphone; B switch ids 0x1B/0x3E/0x3D); machine option `jack`, the status screen shows the icon
- [ ] KP cable switch: its half-press and release signals through the jack (not traced)

### More PRIME IV bodies

- [ ] Another Milbeaut PRIME IV body (K-70, KF, ...): body description from its firmware, plugin table
  - Blocked: no other body's update file is in the working tree (only `k1II_v251.zip`, `kp_v131.zip`). Needed, one of: K-70 1.16, `k70_v116.zip` (holds `Fwdc234b.bin`, 8.1 MB), from <https://www.ricoh-imaging.co.jp/english/support/digital/k-70.html>; KF 1.33, `kf_v133.zip` (holds `Fwdc245b.bin`, 8.2 MB), from <https://www.ricoh-imaging.co.jp/english/support/digital/kf.html> (both pages as of 2026-11-30). Put the zip next to the others in the working tree.
  - Check first: both files are under half the size of the KP's and K-1 II's 18.9 MB `fwdcNNNb.bin`, and Ricoh markets the K-70 and KF with PRIME MII, not PRIME IV, so they may need their own decryption and machine rather than a body description on this board. The remaining PRIME IV body would then be the original K-1 (Mark I); its update file is listed on Ricoh's download index, <https://www.ricoh-imaging.co.jp/english/support/download_digital.html>

## PRIME III (K-3 II)

- [x] Decrypt the 1.12 update file ([`pcrypt.py`](prime-iii/firmware/pcrypt.py)); re-encrypting gives back the original byte for byte
- [x] Split the decrypted image into its segments with a manifest ([`split.py`](prime-iii/firmware/split.py))
- [x] First notes: header, segment map, CPU set-up, T-Kernel/T-Monitor ([ARCHITECTURE.md](prime-iii/firmware/ARCHITECTURE.md))
- [ ] Identify the SoC (part number or SDK path)
- [ ] Memory map: decode the MMU table, the peripheral windows and the IRQ numbers
- [ ] The second core and the body-control sub-image
- [ ] Boot to a console (find the T-Monitor debug UART)
- [ ] A QEMU machine for the K-3 II

## PRIME II (K-5 II)

- [x] Check whether the PRIME III tools read the 1.07 update file: `pcrypt.py` refuses it; the same keyed XOR works on big-endian words, with three IVs (main, second CPU, SR MCU trailer)
- [x] Decrypt, check and split the update file with a manifest ([`split.py`](prime-ii/firmware/split.py)): model, markers and word sums pass, re-encryption and reassembly give back the input byte for byte
- [x] First notes: header, IVs, segment map, FR main and second CPU, Cortex-M SR MCU, `INT #0x40` pattern, debug tokens ([ARCHITECTURE.md](prime-ii/firmware/ARCHITECTURE.md))
- [ ] Confirm the OS from code: decode the `INT #0x40` handler 0x100F9442 and its 44 r12 targets
- [ ] The extension at 0x800000: its header and the high-entropy blob
- [ ] SR MCU: which Cortex-M, its link to the other CPUs
- [ ] Header words: 0x14 (0x00012F70), the version's low half, the second header's +0x68
- [ ] Where the `MODSET.TXT` name is stored
- [ ] Other PRIME II bodies (K-5, K-7, K-r): same scheme?
- [ ] Emulation: an FR machine, shared with the K10D work

## PRIME (K10D)

- [x] Check whether the PRIME III tools read the 1.31 update file: no, it is plain (not obfuscated), big-endian, with its own header and checksum
- [x] Check and split the update file with a manifest ([`split.py`](prime/firmware/split.py)): updater checks pass, the segments give back the original byte for byte
- [x] First notes: header, checks, segment map, the two FR CPUs, prior work ([ARCHITECTURE.md](prime/firmware/ARCHITECTURE.md))
- [x] Integrate the Pentax Hacking Community pages: chip and ADC, model numbers, MODSET tokens (plain and XOR 0x29), SYSPARAM.TXT, the AUTORUN interpreter's tables, the K20D/GX20 encryption note, the contradictions ([ARCHITECTURE.md](prime/firmware/ARCHITECTURE.md))
- [x] Boot RAM copies: boot-block stub, the three blocks from 04 and 05's initialised data, with sizes and destinations
- [x] Vector table against pentax-hack's: 214 of 256 slots equal, handler stubs +0x3A and data tables +0x1C in 1.31
- [x] `INT #0x40`: handler 0x1000D268; 67 of 77 calls pass a routine address in 04 in r12
- [ ] Re-check what we take from Penth4x: the memory map, the CPU link protocol, the update path
- [ ] Confirm the OS (REALOS/FR 4.0 per pentax-hack) from code: decode 0x1000D268 and the 42 r12 targets
- [ ] Chip part: MB91680 (pentax-hack) or MB91683 (Penth4x)
- [ ] Header words: 0x14, the version's low half, the second header's +0x68
- [ ] What writes the sectors at 0x7D0000 / 0x7E0000
- [ ] Second CPU ISA: which FR core, and whether one FR decoder runs both images
- [ ] Ghidra project for both images (needs an FR processor module)
- [ ] Emulation: evaluate Penth4x's QEMU fork ([qemu, `frn-publish` branch](https://github.com/Penth4x/qemu/tree/frn-publish), FR target and `k10d` machine) as the starting point before writing an FR target of our own
- [ ] Emulation: the second CPU (not emulated anywhere yet; today a behavioural model answers the link)
- [ ] Emulation: use `AUTORUN.421` (`PRINT`, `FILEOUT` to `CHKDAT.421`, enabled by `[SCRIPT_EN_MODE EN]` in `MODSET.TXT`) as a trace channel once the card works
- [ ] K20D / GX20: encrypted update files (XOR from 0x100, per pentax-hack); a decryptor needs one of those files

## Other generations

- [ ] Older and newer PENTAX generations
