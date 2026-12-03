"""Port the K-1 Mark II's six extra Custom Image looks to the PENTAX KP.

Firmware: KP v1.31 (fwdc232b.bin), with data from the K-1 Mark II v2.51
(fwdc240b.bin) embedded at the end of this module:

    ./patch.py kp_v131.zip seasonal_custom_image

Looks: SATOBI, HARUBENI (spring), KATEN (summer), KYUSHU (autumn), FUYUNO
(winter) and Gold. They are the whole difference: the K-1 II has 17 look colour
matrices, the KP 11, and the six extra ones are exactly these looks (MIYABI is
only the K-1 II's label for Vibrant). The K-1 II's numbers are kept everywhere:
preset/UI code 0x2B..0x30, CI type 13..18, CiMode 0x0C 0x0E 0x0F 0x10 0x11 0x0D,
maker-note ImageTone 12..17.

Where the KP lacks them, and what the patch does
------------------------------------------------
All new code and data live in the zero run of image B at 0x40F64A00.. (mapped
read-only, so nothing can write to them unnoticed: a stray write data-aborts).
seasonal_custom_image.s holds the stubs and the KP-side data; armasm.py assembles
it to CODE_HEX (`armasm.py --check kp/seasonal_custom_image` reassembles and
compares). Each EDIT replaces one instruction at a switch with a branch to the
stub's entry; a stub handles the new values and otherwise re-executes the
instruction it replaced and branches back.

- Engine (ImageTuningService, CI type at develop struct +0x44):
  A1 0x40324ED8 CI type -> look descriptor (13..18 -> six new descriptors: the
  KP Bright descriptor with +04 = the look's matrix; HARUBENI also takes the
  shifted hue tables Muted/Bleach use at +28/+2C); A2 0x40324F74 HARUBENI takes
  the alternate tuning pointer (as 5/7/11 do); A3 0x40324C58 HARUBENI joins the
  5/7 toning path; A4 0x40325EBC level offset -1 for SATOBI and FUYUNO; A6
  0x4032D560 Gold's RGB
  tone curves (the K-1 II's FUN_40232D10 branch, ported to KP 0x4032D510: the
  three curve pointers into the filter loop's stack slots, then that loop).
  K-1 II counterparts: FUN_4022A734, FUN_4022A810, FUN_4022A2E0, FUN_4022B680,
  FUN_40627DC0, FUN_40232D10.
- Master preset (code -> node -> 13-byte default record): the KP's object
  0x4105495C has two banks of 43 node pointers (codes 0..0x2A) and no room to
  grow. Each of the 34 getters (`cmp r1,#42; movgt r1,#42` at 0x40333D6C..
  0x403340C8, 17 per bank) branches to a stub that sends 0x2B..0x30 to six
  read-only nodes in the cave (as the KP's own: {0x40E1F6B8, record,
  0x410038EC, 0x40B41B84, 0x41055484}; the KP's bank 1 equals bank 0) and keeps
  the clamp for every other code. The records are the K-1 II's (FUN_40612B64).
- Per-look user parameters (NAND settings bank, stride 0x70E): rows code+0x40
  of the 0x40708C88 store, i.e. bank +0x880..+0x8BB, inside the bank's unused
  +0x87A..+0x979 range, so the saved record keeps its size. C1 setter
  0x407309E4 (first write fills the row with the defaults), C2 getter
  0x40730A88 (a row whose p0 is 0 was never written: defaults), C3 reset
  0x40730CAC (marks the six rows unwritten). Settings saved by stock firmware
  load unchanged: their rows read 0, so the new looks start at defaults.
  Movie has its own block (+0x4E6, rows code+0x38, i.e. bank +0x8C4..
  +0x8FF) behind twins of the same three: C4 setter 0x40731250, C5 getter
  0x407312F4 (its defaults are master-preset bank 1), C6 reset 0x40731488.
  The other reset, 0x40730B9C, only selects a stock look per exposure mode
  and needs nothing.
- Maker note: ImageTone (tag 0x004F) CI type 13..18 -> 12..17, as the K-1
  II, at both KP writers (0x4032800C and the JPEG's 0x405D3558).
- Selectors: GuiSwitchState key 0x20 (setting 0xE6: the smart-function dial's
  Custom Image position with the setting dial) gets a 19-value list (the KP's
  13, then 2B 30 2C 2D 2E 2F, the K-1 II grid order); key 0x21 (setting
  0xEA, the movie Custom Image: the setting dial in movie mode walks it)
  gets the same list. The control panel has
  its own index space (0..19: Auto, the looks, Cross Processing's variants):
  GetCustomImagePanel 0x4071ACEC / SetCustomImagePanel 0x4071AE34 map the new
  codes to 20..25, and its cycle list (GetNextValue at 0x4079F37C, movie
  0x407A7084) gets them after Cross Processing (the store of 12 that shared
  the count register moves to a stub). The smart-function dial's display
  state (GetSmartFunctionDisplayState 0x406E268C, keyed by the look's CI type)
  gives them states 0x6C..0x71. D4 GetCiMode 0x406A105C maps the new codes (its
  default asserts); D6 the RAW-develop CiMode row buffer is allocated with 18
  rows (0x406A0288).
- Custom Image screen (CustomImageMode, 13 cells in two rows on the KP, 19 in
  three on the K-1 II): its builder FUN_40769C4C is unrolled, so D13 hooks its
  last call (0x4076BCB0) and, with the frame live, creates six 64x48 icon
  cells 0x1207045..4A (after the KP's last id; a copy of the component table
  0x40A64A64 with their entries, literal 0x4076A0F0) at the K-1 II's grid
  places for both layouts, registers them and rewrites the focus links
  (+0x128) to the K-1 II builder FUN_40736230's order (in place where a link
  exists: +0x128 asserts on a duplicate). D9 HandleInitialFocus 0x4076BCDC
  (code -> cell, asserts on an unknown code), OnFocus 0x4076CEE8 (cell ->
  code) and SetCode 0x4076CD7C take the new cells and codes.
  CustomImageParameterMode: RestrictionArrangeParameter's default (0x40770008)
  gives the new codes the K-1 II's rows (FUN_4073CE54: HARUBENI +52 +57, the
  others the plain looks' case); its per-code default table (9 bytes at
  +0x5E + 9 * code, codes 0..12) gets rows for the new codes past the object's
  end (allocation 0x108 -> 0x140 at 0x406EBC50): the fill loop runs on
  through 0x2B..0x30 and the 21 `code * 9` sites call a stub.
- RAW development: its Custom Image screen (RawDevelopmentCustomImageSetMode,
  builder 0x4087F3F0, 12 cells) gets the K-1 II's 18-cell grid the same way
  (0x40880DAC: cells 0x1207044..49 under container 0x1207001, grown from
  720x208 to the K-1 II's 720x256 at 0x4087F540; its component table copied
  with the cells; HandleInitialFocus 0x40880DE4, OnFocus 0x40880EF4). Its
  per-CiMode parameter rows are filled for 18 CiModes (0x406A19A8); the
  CiMode -> code maps 0x406A0F9C and 0x406A1774 (row fill) take CiMode
  0x0C..0x11 (K-1 II FUN_405C07A8). The look item of RawDevelopmentParameter-
  SetMode: icon position 19..24 for the new codes (0x4089E140; its list
  0x40A88FD0 gets their icons) and the dial cycle after Cross Processing
  (0x408A0B8C). Its Parameter Adj. (RawDevelopmentCustomImageParameter-
  SetMode) keys everything by the row's CI type (13..18 for the new looks):
  restriction 0x40879AEC and the switches 0x40879428, 0x4087CD18,
  0x4087D044, 0x4087DA28, 0x4087DE84 treat them as plain looks, its
  per-look default table gets rows past the object's end (0xF4 -> 0x130 at
  0x406ECA90; fill loop 0x4087A21C, 18 readers), and its write-back
  (0x4087CDAC, byte 0 = byte 1) stores the code; GetCiMode takes the CI type
  as an alias. The playback info list 0x40A8172C (ImageTone + 1) gets the
  icons.
- Reading a file's look back: four switches map a file's ImageTone 0..11 to
  the CI type and assert or fall back to 0 otherwise (ExtractImageTouchup
  0x404F816C, the extractors 0x4031FA58 / 0x405780A0, RAW development's file
  look 0x40337140); ImageTone 12..17 -> CI type 13..18.
- F2 maker note tag 0x021A, the RAW-development parameter entry (a 13-u16
  block per code, led by the look's id): size 0x47A -> 0x516 (buffer
  0x405D2180, tag count 0x404AF948), codes 43 -> 49 (0x405D22E8, 0x405D22F8,
  loop 0x405D2C10), the new codes' ids 0x1C..0x21 and layouts from the K-1
  II's FUN_404E5FE4 (0x405D23AC; HARUBENI takes Bleach Bypass's block,
  0x405D28D0), without the K-1 II's seasonal gate.
- Labels: six 20-language string blocks in the cave, every language the
  romaji (the K-1 II's Japanese labels add kanji the KP font lacks), added to
  copies of the code-keyed name lists (Custom Image screen 0x40A649F4, RAW
  development 0x40A84B3C) and the panel-index ones (0x40A68BEC, movie
  0x40A6A2FC).
- Icons: the K-1 II's six icons (its Icon.bin ids 60 43 59 57 56 39; same
  codec) appended to the KP's Icon.bin as ids 1241..1246 (1240, the GUI's
  list terminator id, gets a dummy), the directory moved to the cave (its
  pointer at 0x4100FD48), IconDecoder's count, slot and buffer constants
  raised, the palette entries 206..235 the K-1 II added for them copied, and
  the icons added to copies of the {key, icon} lists keyed by code, CI type,
  control-panel index and smart-function state. apply.py rebuilds the resource
  package with the new Icon.bin (respkg.rebuild).

K-1 II data (build()): the six 3x3 look matrices (K-1 II 0x40B1BAD4, 108 bytes),
Gold's three 256-entry u16 curves (0x40AEAB5C, 0x600 bytes), the six icons
(compressed, as in the K-1 II's Icon.bin) and palette entries 206..235 were
extracted once from the K-1 II 2.51 and are embedded at the end of this module
(K1_*, 7.9 KB); the label names are their romaji text; the 13-byte records and the KP descriptor/node
words are short numeric facts kept in the .s.

Verified on the stock emulator (launch.sh, KP DNG and colour bars): the
Custom Image screen shows the 19 cells with their icons, the cursor walks
them in the K-1 II's order, each new cell shows its label and parameters,
Parameter Adj. edits them (KYUSHU saturation +2 kept over a power cycle,
the next still has ImageTone 15 and Saturation High) and the screen opens on
the selected new look's cell; in RAW development (a PEF the patched KP took)
the 18-cell grid shows each new look with its label and its parameters, the
main screen shows the chosen look's icon, and the developed JPEG has the
look's ImageTone (FUYUNO: 16, its contrast and sharpness; HARUBENI after
Parameter Adj. saturation +1: 13, Saturation High), the dial on the look item
cycles through the new looks, and the playback menu's Digital Filter opens on
the developed JPEG without asserting; the emulator does
not decode the RAW, so its pixels are the board's flat stand-in; each look
is selected with the smart-function dial and from the control panel (label
and icon there, on the dial and on the status screen; English and Japanese),
a still with each is written with ImageTone 12..17 and the K-1 II's contrast/
sharpness defaults in the maker note, its colour shift against Bright has the
K-1 II's direction for most looks (the same colour bars through both bodies;
saturation change within a few units, Gold +35 on both), the selected look
survives a power cycle, a stock NAND boots without asserts, and a Bright still
is pixel-identical to stock firmware's (deterministic keys= runs).

HARUBENI has a toning parameter where the plain looks have hue, as Muted
and Bleach Bypass do: the Custom Image screen's item visibility (0x4076C7D4,
K-1 II FUN_407394D8), the USER-mode guide (0x4074BDF8, K-1 II FUN_407193F0),
RAW development's grid (0x4087F118) and its Parameter Adj. (switches
0x40879428 / 0x4087D044 / 0x4087DA28 / 0x4087DE84 take CI type 14 into the
toning group; item pickers 0x40877944 / 0x40878380 / 0x408795BC take it as
7), and the maker note writes the toning tag (Bleach Bypass Toning) and no
hue for it (0x40327C40 / 0x40327F88 still, 0x405D3130 / 0x405D34D4 JPEG).
RAW development's grid opened on a file's look holds the CI type, which
HandleInitialFocus (0x40880DE4) now takes as the code.
A PEF taken with SATOBI opens in RAW development with SATOBI and develops
to ImageTone 12; its tag 0x021A is 1302 bytes with blocks 0x1C..0x21 (CI
types 13..18). A deterministic Bright still (keys=, sleep=off) has the
stock firmware's pixels; its maker note differs only in tag 0x021A.
Movie: the setting dial in movie mode and the movie control panel's Custom
Image screen select the six (verified: KATEN, HARUBENI, Gold on the dial),
a movie look's parameters are its own (KYUSHU saturation +2 in movie, still
KYUSHU unchanged) and survive a power cycle with the movie look, and a clip
recorded with Gold has ImageTone 17 in its maker note. Live view previews
each look as its still develops (the colour bars' bar colours in LV equal
the still's within a few levels for every look), so the 10-slot block at
0x403DC424.. is not the live-view path. Every look's still now has the
K-1 II's maker-note Hue / Bleach Bypass Toning / Saturation / Contrast /
Sharpness / ImageTone values (same colour bars on both bodies).
Downgrading: stock firmware asserts on a saved Custom Image of 0x2B..0x30;
select a stock look before flashing stock firmware.
"""
from pathlib import Path

NAME = "seasonal-custom-image"
MODEL = b"PENTAX KP"
DESCRIPTION = "The K-1 Mark II's SATOBI, seasonal and Gold Custom Image looks on the KP"

VA = 0x40000000
BASE = 0x40F64A00            # seasonal_custom_image.s: entry table at BASE
SELLIST = BASE + 0x2000      # 19-byte selector list (.org 0x2000 in the .s)
PANLIST = BASE + 0x2013      # 19-byte control-panel cycle, right after it
DON = 0x40F68000             # K-1 II matrices; Gold curves at DON + 0x100


def _b(site, target, cond=0xE, link=0):
    return (cond << 28) | ((0xA | link) << 24) | (((target - site - 8) >> 2) & 0xFFFFFF)


# (site VA, original word, cond, link), in the .s entry-table order
_A = [(0x40324ED8, 0xE351000C, 0xE, 0),   # A1 descriptor
      (0x40324F74, 0xE352000C, 0xE, 0),   # A2 alternate tuning
      (0x40324C58, 0xE3500007, 0xE, 0),   # A3 toning
      (0x40325EBC, 0xE3550009, 0xE, 0),   # A4 level offset
      (0x4032800C, 0xE350000C, 0xE, 0),   # A5 ImageTone
      (0x4032D560, 0x0A000064, 0x0, 0),   # A6 Gold (beq)
      (0x406A105C, 0xE351000C, 0xE, 0),   # D4 GetCiMode
      (0x4076BCDC, 0xE350000D, 0xE, 0),   # D9 CI screen focus
      (0x407309E4, 0xE354000D, 0xE, 0),   # C1 user parameter set
      (0x40730A88, 0xE355000D, 0xE, 0),   # C2 user parameter get
      (0x40730CAC, _b(0x40730CAC, 0x40333D28, 0xE, 1), 0xE, 1)]   # C3 bank reset (bl)
_MP0 = [0x40333d88 + 0x34 * i for i in range(17)]   # cmp r1,#42 (bank 0)
_MP1 = [0x40333d6c + 0x34 * i for i in range(17)]   # cmp r1,#42 (bank 1)

_X = [(0x406E268C, 0xE350000D, 0xE, 0),   # smart-function dial state
      (0x405D3558, 0xE350000C, 0xE, 0),   # JPEG maker-note ImageTone
      (0x4071ACEC, 0xE356000D, 0xE, 0),   # GetCustomImagePanel
      (0x4071AE34, 0xE3510014, 0xE, 0),   # SetCustomImagePanel
      (0x4079F394, 0x95C41048, 0x9, 0),   # panel cycle: strbls -> bls stub
      (0x407A709C, 0x95C41045, 0x9, 0),   # (movie panel)
      (0x4076BCB0, 0xE59D1040, 0xE, 0),   # D13 Custom Image screen builder
      (0x4076CEE8, 0xE350000D, 0xE, 0),   # its OnFocus (cell -> code)
      (0x4076CD7C, 0xE351000D, 0xE, 0),   # its SetCode
      (0x40770008, 0xEA00001D, 0xE, 0),   # RestrictionArrangeParameter default
      (0x407701A0, 0xE0861186, 0xE, 1),   # its default table: writer slot (bl)
      (0x40880DAC, 0xE28DDF67, 0xE, 0),   # RAW-development CI screen builder end
      (0x40880DE4, 0xE350000C, 0xE, 0),   # its HandleInitialFocus
      (0x40880EF4, 0xE351000C, 0xE, 0),   # its OnFocus
      (0x4087F540, 0xE88D0011, 0xE, 1),   # its cell container's size (bl)
      (0x406A0F9C, 0xE351000C, 0xE, 0),   # D5 CiMode -> code
      (0x406A1774, 0xE351000C, 0xE, 0),   # CiMode row fill: CiMode -> code
      (0x4089E140, 0xE351000C, 0xE, 0),   # RAW development look icon position
      (0x408A0B8C, 0xE355000C, 0xE, 0),   # RAW development look dial cycle
      (0x40879AEC, 0xE352000C, 0xE, 0),   # RAW Parameter Adj.: restriction
      (0x40879428, 0xE350000C, 0xE, 0),   # RAW Parameter Adj.: code switches
      (0x4087CD18, 0xE350000C, 0xE, 0),
      (0x4087D044, 0xE350000C, 0xE, 0),
      (0x4087DA28, 0xE350000C, 0xE, 0),
      (0x4087DE84, 0xE352000C, 0xE, 0),
      (0x4087A150, 0xE0861186, 0xE, 1),   # its default table: writer slot (bl)
      (0x4087A21C, 0xE356000D, 0xE, 0),   # its fill loop end
      (0x404F816C, 0xE350000C, 0xE, 0),   # ExtractImageTouchup
      (0x4087CDAC, 0xE5CD0000, 0xE, 1),   # RAW Parameter Adj. write-back (bl)
      (0x405D23AC, 0xE3560029, 0xE, 0),   # maker note RAW-development entry: id
      (0x405D28D0, 0xE3560007, 0xE, 0),   # ... HARUBENI's layout
      (0x4031FA58, 0xE350000C, 0xE, 0),   # ImageTone -> CI type
      (0x40337140, 0xE353000C, 0xE, 0),
      (0x405780A0, 0xE350000C, 0xE, 0)] + [  # readers (bl)
      (a, 0xE0800180, 0xE, 1) for a in (
          0x40877F94, 0x40878404, 0x40878600, 0x408787FC, 0x40878C08, 0x40878ECC,
          0x408790EC, 0x40879218, 0x40879688, 0x408797B4, 0x4087D9FC, 0x4087DA64,
          0x4087DA7C, 0x4087DAA8, 0x4087DAC4, 0x4087DAE0, 0x4087DAFC, 0x4087DB18)] + [
      (0x4077026C, 0xE356000D, 0xE, 0)] + [  # fill loop end; readers (bl)
      (a, 0xE0800180, 0xE, 1) for a in (
          0x4076E7F4, 0x4076ECCC, 0x4076EF20, 0x4076F16C, 0x4076F3A8, 0x4076F618,
          0x4076F870, 0x4076FA24, 0x4076FC68, 0x4076FDE4, 0x407744DC, 0x40774508,
          0x40774544, 0x40774570, 0x4077458C, 0x407745A8, 0x407745C4, 0x407745E0,
          0x407745FC, 0x40774618)] + [
      (0x40731250, 0xE354000D, 0xE, 0),   # C4 movie user parameter set
      (0x407312F4, 0xE355000D, 0xE, 0),   # C5 movie user parameter get
      (0x40731488, _b(0x40731488, 0x40333D28, 0xE, 1), 0xE, 1),   # C6 movie reset (bl)
      (0x4076C7D4, 0xE3510007, 0xE, 0),   # Custom Image screen: HARUBENI's toning item
      (0x4074BDF8, 0xE3550005, 0xE, 0),   # USER-mode guide: the same
      (0x40877944, 0xE350000B, 0xE, 0),   # RAW Parameter Adj.: HARUBENI's items
      (0x40878380, 0xE3500007, 0xE, 0),
      (0x408795BC, 0xE3500007, 0xE, 0),
      (0x4087F118, 0xE3500007, 0xE, 0)] + [   # RAW development CI screen: toning item
      (a, 0xE3500007, 0xE, 0) for a in (   # maker note toning / hue tags for HARUBENI
          0x40327C40, 0x40327F88, 0x405D3130, 0x405D34D4)]

EDITS = {}
for i, (site, orig, cond, link) in enumerate(
        _A + [(s, 0xE351002A, 0xE, 0) for s in _MP0 + _MP1] + _X):
    EDITS[site - VA] = (orig, _b(site, BASE + 4 * i, cond, link))
EDITS.update({
    0xA5E264: (0x0000000D, 19),           # key 0x20 (setting 0xE6): 19 values
    0xA5E268: (0x40A5DE38, SELLIST),      # ... from the cave list
    0xA5E280: (0x0000000D, 19),           # key 0x21 (setting 0xEA): the same
    0xA5E284: (0x40A5DE38, SELLIST),
    0x6A0288: (0xE3A0100C, 0xE3A01012),   # D6 CiMode rows: mov r1,#12 -> #18
    0x6EBC50: (0xE3000108, 0xE3000140),   # CustomImageParameterMode object size
    0x6A19A8: (0xE354000C, 0xE3540012),   # RAW development: fill 18 CiMode rows
    0x6ECA90: (0xE3A000F4, 0xE3A00E13),   # its Parameter Adj. object: 0xF4 -> 0x130
    # F2 maker note RAW-development entry: size, count, running count, loop end
    0x5D2180: (0xE300047A, 0xE3000516), 0x5D22E8: (0xE3A0202B, 0xE3A02031),
    0x5D22F8: (0xE3A0702B, 0xE3A07031), 0x5D2C10: (0xE356002B, 0xE3560031),
    0x4AF948: (0xE300347A, 0xE3003516),   # ... its maker-note tag 0x021A count
    # control panel (still, movie): the cycle list GetNextValue walks, and
    # its last index (mov r1,#12 -> #18)
    0x7A0028: (0x40A69FFC, PANLIST), 0x79F384: (0xE3A0100C, 0xE3A01012),
    0x7A77C4: (0x40A6B0D0, PANLIST), 0x7A708C: (0xE3A0100C, 0xE3A01012),
})

# the assembled .s (armasm.py kp/seasonal_custom_image.s > kp/seasonal_custom_image.hex)
CODE_HEX = Path(__file__).with_suffix(".hex").read_text().strip()
BLOBS = {BASE - VA: (bytes(len(CODE_HEX) // 2), bytes.fromhex(CODE_HEX))}


# ---- icons (icons.md work: Icon.bin codec, directory, IconDecoder sizes) ----
# The six looks' icons (K1_ICONS, K-1 II ids 60 43 59 57 56 39, CI-type order
# 13..18) become KP ids 1241..1246 (1240, the GUI's list terminator id, gets a
# dummy).
_KP_DIR, _KP_N = 0x40D90970, 0x4D7          # KP directory, icon count
DIR = 0x40F69000                            # moved directory (cave)
LISTS = 0x40F68800                          # extended icon lists (to DIR)
# IconDecoder constants: movw sites and their value as a function of N
_MOVW = ([(a, lambda n: n - 1) for a in (0x4099CDA4, 0x4099CDC8, 0x4099CDE8,
          0x4099CE28, 0x4099CF84, 0x4099CFB8, 0x4099CFEC, 0x4099D014, 0x4099D04C)] +
         [(0x4099D040, lambda n: n), (0x4099C734, lambda n: n + 1),
          (0x4099C6F0, lambda n: (n + 1) * 8), (0x4096B460, lambda n: 0x28 + (n + 1) * 8 + 0xC)] +
         [(a, lambda n: 0x28 + (n + 1) * 8) for a in (0x4099C724, 0x4099C75C,
          0x4099C78C, 0x4099C7B4, 0x4099CC04, 0x4099CCA8)])
_CODES = (0x2B, 0x2C, 0x2D, 0x2E, 0x2F, 0x30)   # CI-type order 13..18
_PANEL = tuple(c - 23 for c in _CODES)           # control-panel index 20..25
# {u16 key, u16 icon} lists ended by {0, 0x4D8}: (list, pointer words, new keys
# in CI-type order 13..18)
_LISTS = [
    (0x40A5EC1C, (0x40A60390, 0x40A61C04, 0x40A65054, 0x40A8AAF4, 0x40A8CD04),
     (13, 14, 15, 16, 17, 18)),                                  # by CI type
    (0x40A60F1C, (0x40A613A8,), _CODES),   # by code
    (0x40A73B7C, (0x40A73FF8,), _CODES),
    (0x40A84018, (0x40A8431C,), _CODES),
    (0x40A5F090, (0x40A60310, 0x40A61ED4, 0x40A91A0C, 0x40A92218),
     (0x6C, 0x6D, 0x6E, 0x6F, 0x70, 0x71)),      # by smart-function dial state
    (0x40A68784, (0x40A69664, 0x40A69CC4), _PANEL),   # by control-panel index
    (0x40A6A17C, (0x40A6AC18, 0x40A6AF18), _PANEL),   # (movie panel)
    (0x40A88FD0, (0x40A893F8,), (19, 21, 22, 23, 24, 20)),   # RAW development look item
    (0x40A8172C, (0x40A81D70,), (13, 14, 15, 16, 17, 18)),   # playback info, ImageTone + 1
]


# ---- labels: 20-language string blocks {u32 0x100 | length; u32 string} ----
# Strings are stored as (char - 0x1E), 8-bit except languages 9..12 (u16).
# The K-1 II's labels of the six looks are romaji in every language but
# Japanese (12: kanji, then the romaji in brackets), and the KP font has no
# glyphs for those kanji, so every language gets the romaji.
_NAMES = ("SATOBI", "HARUBENI", "KATEN", "KYUSHU", "FUYUNO", "Gold")   # CI-type order
LABELS = 0x40F6F200                         # 6 blocks of 0xA0, then strings
_WIDE = (9, 10, 11, 12)
# {u32 key, u32 block} lists ended by {0, 0x40ECED4C}: (list, pointer, keys)
_LABEL_LISTS = [(0x40A649F4, 0x40A64ABC, _CODES),     # Custom Image screen
                (0x40A84B3C, 0x40A84C1C, _CODES),     # RAW development
                (0x40A68BEC, 0x40A68DD4, _PANEL),     # control panel
                (0x40A6A2FC, 0x40A6A4B8, _PANEL)]     # movie control panel
LABEL_LISTS = 0x40F6F800
CITAB = 0x40F70000            # Custom Image screens' component tables (D13)
# their new cells {id, type 0x105 (icon cell), icon, 2}, grid order SATOBI,
# Gold, HARUBENI..FUYUNO: (table, literal, first new id)
_CI_ICONS = (1241, 1246, 1242, 1243, 1244, 1245)
_CITABS = [(0x40A64A64, 0x4076A0F0, 0x1207045),     # CustomImageMode
           (0x40A84BA4, 0x4087FF9C, 0x1207044)]     # RawDevelopmentCustomImageSetMode


def _citab(factory, out):
    """Copies of the Custom Image screens' component tables (16-byte entries
    {id, type, param, 2} ended by id 0) with the six new icon cells."""
    import struct
    kp, dst = factory.flat, CITAB
    for tab, lit, first in _CITABS:
        o = end = tab - VA
        while struct.unpack_from("<I", kp, end)[0]:
            end += 16
        body = bytearray(kp[o:end])
        for a, (_, new) in out.items():       # entries already repointed (labels)
            if o <= a < end:
                body[a - o:a - o + len(new)] = new
        body = bytes(body) + b"".join(struct.pack("<4I", first + i, 0x105, ic, 2)
                                      for i, ic in enumerate(_CI_ICONS)) + bytes(16)
        out[dst - VA] = (bytes(len(body)), body)
        out[lit - VA] = (kp[lit - VA:lit - VA + 4], struct.pack("<I", dst))
        dst += len(body)


def _labels(factory, out):
    import struct
    names = _NAMES
    blocks, strs = b"", b""
    sbase = LABELS + 0xA0 * len(names)
    for n in names:
        narrow = bytes(ord(c) - 0x1E for c in n) + b"\0"
        wide = b"".join(struct.pack("<H", ord(c) - 0x1E) for c in n) + b"\0\0"
        pn, pw = sbase + len(strs), sbase + len(strs) + len(narrow) + (len(narrow) & 1)
        strs += narrow + bytes(len(narrow) & 1) + wide
        blocks += b"".join(struct.pack("<II", 0x100 | len(n) + 1, pw if L in _WIDE else pn)
                           for L in range(20))
    data = blocks + strs
    assert LABELS + len(data) <= LABEL_LISTS
    out[LABELS - VA] = (bytes(len(data)), data)
    kp, dst = factory.flat, LABEL_LISTS
    for lst, ptr, keys in _LABEL_LISTS:
        o, ents = lst - VA, []
        while True:
            ents.append(kp[o:o + 8])
            o += 8
            if ents[-1] == struct.pack("<II", 0, 0x40ECED4C):
                break
        body = b"".join(ents[:-1] + [struct.pack("<II", k, LABELS + 0xA0 * i)
                                     for i, k in enumerate(keys)] + ents[-1:])
        out[dst - VA] = (bytes(len(body)), body)
        out[ptr - VA] = (kp[ptr - VA:ptr - VA + 4], struct.pack("<I", dst))
        dst += len(body)
    assert dst <= CITAB


def _icons(factory, out):
    import struct
    import icontool
    kp = factory.flat
    items = [(w, h, b, rl, n) for w, h, rl, n, b in K1_ICONS]   # same codec
    ic, ents = icontool.append(kp, factory.file("A:\\Icon\\Icon.bin"), items)
    n = ents[-1][0]                          # new icon count (0x4DE)
    old = kp[_KP_DIR - VA:_KP_DIR - VA + 20 * (_KP_N + 1)]
    new = old + b"".join(struct.pack("<4I2H", *e) for _, e in ents)
    out[DIR - VA] = (bytes(len(new)), new)
    w = lambda a, v: out.__setitem__(a - VA, (kp[a - VA:a - VA + 4], struct.pack("<I", v)))
    w(0x4100FD48, DIR)                                   # directory pointer
    w(0x4099C9A4, len(ic))                               # Icon.bin buffer
    w(0x40D96A74, ents[-1][1][3] + ents[-1][1][2])       # decoded total
    for a, f in _MOVW:
        word = struct.unpack_from("<I", kp, a - VA)[0]
        imm = (word >> 4 & 0xF000) | (word & 0xFFF)
        assert word & 0x0FF00000 == 0x03000000 and imm == f(_KP_N), hex(a)
        v = f(n)
        out[a - VA] = (kp[a - VA:a - VA + 4], struct.pack(
            "<I", word & 0xFFF0F000 | (v & 0xF000) << 4 | v & 0xFFF))
    # palette 206..235: the colours the K-1 II added for its new icons
    for base, k1, step, off, nb in ((0x40D97954, K1_PAL_RGBA, 8, 4, 4),
                                    (0x40D98AB4, K1_PAL_YCC, 4, 1, 3)):
        for j in range(30):
            a = base + step * (206 + j) + off - VA
            out[a] = (kp[a:a + nb], k1[nb * j:nb * (j + 1)])
    # GUI icon lists, extended in the cave
    ids, dst = [e[0] for e in ents[1:]], LISTS
    for lst, ptrs, keys in _LISTS:
        o, pairs = lst - VA, []
        while True:
            pairs.append(kp[o:o + 4])
            o += 4
            if kp[o - 2:o] == struct.pack("<H", _KP_N + 1):
                break
        body = b"".join(pairs[:-1] + [struct.pack("<HH", c, i) for c, i in zip(keys, ids)]
                        + pairs[-1:])
        out[dst - VA] = (bytes(len(body)), body)
        for p in ptrs:
            w(p, dst)
        dst += len(body)
    assert dst <= DIR
    return {"A:\\Icon\\Icon.bin": ic}


def build(factory):
    out = {DON - VA: (bytes(len(K1_MATRICES)), K1_MATRICES),
           DON + 0x100 - VA: (bytes(len(K1_GOLD_CURVES)), K1_GOLD_CURVES)}
    _labels(factory, out)
    _citab(factory, out)
    return out, _icons(factory, out)


# ---- K-1 II 2.51 data, extracted once (fwdc240b.bin sha1 41b9f53f4b1c9b1520bec1ce098b4f60233675bf) ----
# look matrices m11..m16 (VA 0x40B1BAD4, 3x3 int16 s2.13 each)
K1_MATRICES = bytes.fromhex(
    "1e1c87045bff5f04f217af032a033406a2160923f20305f921fd4c2793fb2afb970a3f1a"
    "dc2482fca2fe9a00252541faba01cbfc7b21eb2296f97f03df041b170604390075085217"
    "2417d0070c014501861b35039101bd08b215381e810147008aff4b1f2b0146ffaf000b20"
)
# Gold's R, G, B tone curves (VA 0x40AEAB5C, 3 x 256 u16)
K1_GOLD_CURVES = bytes.fromhex(
    "00000000000000000000000000000000000000000000000000000000000000004000c000"
    "00018001c0014002800200034003c00300048004c0044005800500064006800600074007"
    "c00700088008c00840098009c009400a800a000b400bc00b000c400cc00c000d400dc00d"
    "000e800ec00e000f800fc00f00108010c01040118011c01140128012c01240138013c013"
    "00148014c01400158015c01500168016c01600174017c017001840188018001940198019"
    "c019401a801ac01a001b801bc01b001c401c801c001d401d801dc01d001e801ec01e001f"
    "401f801fc01f40208020c020002140218021c02140228022c022002340238023c0230024"
    "4024c024002540258025c025002640268026c026002740278027c02700284028c0280029"
    "40298029c029002a402a802ac02a002b402b802bc02b002c402c802cc02c002d402d802d"
    "802dc02d002e402e802ec02e002f402f802fc02f003040308030c0300031003140318031"
    "c031003240328032c032c032003340338033c0330034403440348034c034003540358035"
    "8035c0350036403680368036c0360037403780378037c0370038403880388038c0380039"
    "403940398039c039c039003a403a803a803ac03a003b403b403b803bc03bc03b003c403c"
    "403c803cc03cc03c003d403d403d803dc03dc03d003e403e403e803e803ec03e003f003f"
    "403f803f803fff3f000040008000c00040018001c001000240028002c00240038003c003"
    "000440048004c00440058005c005000640068006c00640078007c007000840088008c008"
    "40098009c009000a400a800ac00a400b800bc00b000c400c800cc00c400d800dc00d000e"
    "400e800ec00e400f800fc00f001040108010c01040118011c011001240128012c0124013"
    "8013c0130014001440148014c014c014001540158015c015c015001640168016c016c016"
    "001740178017c017c017001840188018c0180019001940198019c019001a001a401a801a"
    "c01a001b401b801b801bc01b001c401c801cc01cc01c001d401d801dc01d001e401e401e"
    "801ec01e001f401f801fc01f0020002040208020c020002140218021c021c02100224022"
    "8022c022002340238023c023c023002440248024c024002540258025c025002640268026"
    "8026c026002740278027c027002840288028c028002940298029c029c029002a402a802a"
    "c02a002b402b802bc02b002c402c802cc02c002d402d802dc02d002e402e802ec02e002f"
    "402f802fc02f003040308030c030003140318031c031003240328032c03200338033c033"
    "003440348034c034003540358035c03540368036c036003740378037c037003840388038"
    "003940398039c039003a403a803ac03a003b403bc03b003c403c803cc03c003d403d803d"
    "c03d003e803ec03e003f403f803fff3f00064006400680068006c006c006000740074007"
    "80078007c007c00700084008400880088008c008000900094009400980098009c009000a"
    "000a400a400a800a800ac00a000b000b400b400b800b800bc00b000c000c400c400c800c"
    "c00cc00c000d000d400d400d800dc00dc00d000e000e400e400e800ec00ec00e000f000f"
    "400f400f800fc00fc00f00100010401040108010c010c01000110011401180118011c011"
    "c01100120012401280128012c012c0120013001340134013401340134013401380138013"
    "8013801380138013c013c013c013c01300140014401440144014401480148014c014c014"
    "c014c014001500154015401580158015c015c015001600164016801680168016c0160017"
    "001740178017c017c01700180018401880188018c018001940198019c019c019001a401a"
    "801ac01ac01a001b401b801bc01b001c401c801cc01c001d401d801dc01d001e401e801e"
    "c01e001f401f801fc01f00208020c020002140218021c02140228022c02200238023c023"
    "002440248024c024002540258025c02500264026802600278027c0274028802800294029"
    "c029002a802ac02a402b802b002c802cc02c402dc02d402e802e002f802fc02f4030c030"
    "00318031003280320033803300348034c0344035c0354036c0364037c037403800398039"
    "c039403ac03a403b003c803c003d803d003e803e003fff3f"
)
# palette 206..235: RGBA (VA 0x40D179B8 + 8i + 4), then YCbCr (0x40D18B18 + 4i + 1)
K1_PAL_RGBA = bytes.fromhex(
    "993e39ffc6ae64ffb09087ff6e95b1ffc8e5fdff184ddcff1746b8ff184acaffb72f29ff"
    "bb3a2bffd16f3fffe6a254ffffca70ffaeb5bbffc2c8ccffd7daddffebeceeff4a2828ff"
    "776d71ff918183ff988585ffff3b86ffff6aa3ffff9ec3fffdb2ceffd7e6ffffecf3ffff"
    "f7faffffdacea9ffb59850ff"
)
K1_PAL_YCC = bytes.fromhex(
    "586dadac56919875908c946adf906f4dd05944c05f49c85c5665c45e62c18657b4ad4da8"
    "cf49a1b3847cc6827cd9817eeb807f327a91708084867e878a7c897e84db9d83c5bf81ad"
    "cb81a3e48e76f2867bf9827ecd6b88985694"
)
# icons, CI-type order 13..18 (K-1 II ids [60, 43, 59, 57, 56, 39]): (w, h, rlen, dsize, Icon.bin bytes)
K1_ICONS = [
    (64, 48, 0x3e8, 0xc00, bytes.fromhex(
        "001698096000061300014b000604c0d96d6812c0000513036565da61b42d1ad4"
        "25800004013065741b6e1d30da10eafce35a89601300055f0db7896b56cabc6a"
        "f5fe4c38992c09800004f95aaa1627ad41b2af30b0cc389604c4700003088bd9"
        "5f8a80331b0b21c2d2c0988e00030111bd3535900001173da5a692c0988e0003"
        "0111bd1a2c00011b95a692c0988e3e507517ab0001ea8f5c0ea2f567356f368c"
        "000106e66994b026238f941d45eac03aa3d703a8bd59cd57a59400011745ad2c"
        "0988e3e507517ab00ea8f5c0ea2f56761c4ef4b28002e8b5a581311c7ca0ea2f"
        "5601d51eb81d45eacec389ef268d000106e76984b026238f941d44f5603aa1eb"
        "87513d59d8713de2d1c00001dd0d2e9604c4717cf5c7511eac07543d70ea27ab"
        "3b0e27bc753d980001175da7a5d2c0988e2f9eb8ea23d581d507ac8c8bd4c7ab"
        "761c4ef25f709006798c16a4b026238f908d15d4c7ab07541eb2322f531eacec"
        "389e6b9da0c1b0906799740c43052581311c7c807533d587541eb01d4c7ab3b0"
        "e2795fa2e94dadaeb16653b0b55369e258189604c471f201d4c7ab1d507ac075"
        "31eac75cc619b673041aa5b5608311c0c4b00988e3e403a98f5b151ba91eb007"
        "533d6c546ea51aa715653b175436ae1f8184b004c471f20001ea67ad1d48f580"
        "3a99eb475243513313cb2a54d8999562a9600988e3e401d4deb43a91eb000175"
        "33d687527ac75cc5c32ba6b0444b00014c471f200ea6f5a0ea5eb001d4fd683a"
        "93d60eb9314f8f1112c01311c7c803a9bd683a97ac0001753f5a0ea4f5807371"
        "112c01311c7c803a9bd683a97ac00753f5a0ea4f5807371112c01311c7c803a9"
        "bd683a97ac0001753f5a0ea4f5807371112c01311c7c803a9bd687523d600ea6"
        "7ad0ea4f5807371112c01311c7c803a99eb47523d60001ea67ad1d48f5807371"
        "112c01311c7c807531eb6141d48f5803a99eb6141d487ac07371112c01311c7c"
        "807531eb87511eb01d4c7ae1d447ac07371112c01311c7c807533d707511eb01"
        "d4c7ae0ea27ac07371112c01311c7c8410ba98f5c0ea23d64087a98f5c0ea23d"
        "62085cdc444b00014c4717cf567541eb80ea23d64087a98f5c07511eacea9631"
        "112c01311c5f3d59d507ae01d44f563aa1eb807511eacea9631112c01311c7c7"
        "0ea87ae01d44f563aa1eb807513d587381112c01311c7c70ea8f5c01d45eac1d"
        "51eb803a8bd587381112c01311c7c70ea8f5c01d45eac1d51eb803a8bd587381"
        "112c01311c000501112c01311c000501112c01311c000501112c0130000612c0"
        "130006012c00183f"
    )),
    (64, 48, 0x44f, 0xc00, bytes.fromhex(
        "001698096000061300014b000604c0d96d6812c000051303ede9cd30da1beb92"
        "04b00005260cae836dc3a61b421d5ff27920960130000405f0db7b93923655e3"
        "57aff261c4c9604c000407cad550b72f2407dbd0f0b0cc389604c4700003088b"
        "d9f039200331b0b21c2d2c0988e00003111bd3535900010173da5a692c0988e0"
        "0003111bd1a2c001b95a692c0988e3f10001080001410c0001748c4f79b46000"
        "0137334ca581311c7e21c74fc4080208504300013a46277a594001745ad2c098"
        "8e3f11c77f171dfc5c77f1082180104304300747c52f4b2800012e8b5a581311"
        "c7e21c747e220860224130400747c5379346800373b4c2581311c7e238efe2e3"
        "bf8904240865409b16121803a3e29bc5a38001ba1a5d2c0988e3f10e3bf8b8ef"
        "e2928dcf7e325c104282199001d1f14de3a9ecc00001baed3d2e9604c471f880"
        "4a810c9e89f04821821990430001747c52f25f709006798c16a4b026238fc308"
        "825a084468a086343003a545c4fe869f41836120cf32e818860a4b026238fc48"
        "2124a1021808264300010a4ea58a657e9ba336b6bac5994ec2d54da789606258"
        "1311c7e143042971618212180218e821805aaeb6aabe9b8c336ce608354b6ac1"
        "06238189601311c7e12181cebe0843042821821434f55002d575ea9e83a9628c"
        "a762ea86d5c3f030960001988e3f0821a49c430422000182348a916a0baf419f"
        "89e59e91d6f1332ac552c01311c7e1021890410820860410c10c75a975ea9eaf"
        "aa796ed3eae9a374fc4c6574d60889600988e3f0839d7c28042080410c684b55"
        "d6d4769f5682082d3d81231e22258026238fc209610c10904301023c2b55d56a"
        "05d62881c88444b004c471f82112e0860844282140204784b5769f57d53d594d"
        "5116182187900889600988e3f0a086966a108604302181023465a8badaaea8a4"
        "2407211112c01311c7e0850428b160844300014c821805aaebd53cb769f57041"
        "04282180e4422258026238fc30218218b1218218618a099005aaeb6abada8ba4"
        "080208791088960001988e3f0c10c10c1162c30c6862c510431c2d575b53b4f9"
        "65d51600018218391888960001988e3ebaa61821821410c0970c08609552b55d"
        "6d45d421e77f060104307231112c01311c7de863410c10c0214b821410c716ab"
        "a8202282085c88444b00014c471f7618f4bd17e142025c3325a3808b0c304020"
        "0821e4422258026238fbb0c3161851a004108116185160861204020861721111"
        "2c01311c7dd2182186100001820410c3161823410a010a0c2735e44222580262"
        "38fba218234205aaeab55d504586000184212020391088960001988e3ee84322"
        "aa016abadaaea414f510410c010a04220107231112c01311c7dd01190daaeb6a"
        "5d515043000108d14428020e4622258026238000052225802623800005222580"
        "26238000052225802600060258026000062580001707"
    )),
    (64, 48, 0x3ea, 0xc00, bytes.fromhex(
        "001698096000061300014b000604c0d96d6812c0000513036565da61b42d1ad4"
        "25800004013065741b6e1d30da10eafce35a89601300055f0db7896b56cabc6a"
        "f5fe4c38992c09800004f95aaa1627ad41b2af30b0cc389604c4700003088bd9"
        "5f8a80331b0b21c2d2c0988e00030111bd3535900001173da5a692c0988e0003"
        "0111bd1a2c00011b95a692c0988e3e70410c0003e5ede6d1800001dccd329604"
        "c471f3230410c10c0002072f5e965000015d16b4b026238f9d1630410c10c000"
        "010218397af4b28002e8b5a581311c7cc8d1630001eb955e5bafc1e8c0860430"
        "43cb9bc9a34001b9da612c0988e3e646458c1d6e86c619af9843043021410b97"
        "378b470001037434ba581311c7cc23458c45e9f63032bf470430428211cb9bc7"
        "53d9800175da7a5d2c0988e3e611a2c68b1ba758803776df4203972f25f70900"
        "016798c16a4b026238f9811a2ba7d8c03e54c00764c25f434fa0c1b090679974"
        "0c43052581311c7cc01ccc0001f9764bf0458d163763c2995fa6e8cdadaeb166"
        "53b0b55369e258189604c471bbb6f6a1dbc8d15d3ec600012f95fe863458d163"
        "4543d6f1366d9cc106a96d5820c470312c026238f9823456a1d5d6200001655e"
        "922a3458d148797994ec5d50dab87e0612c01311c7ccd43b7a369fdbcebb8a80"
        "017cf602345468a8dd9309659e91d6f1332ac552c01311c7cc046e6200010195"
        "7a48a23456a1dbc766c2432ba6b0444b00014c4717bf63a876f6a1dc1d1ed200"
        "010195fa18da7f6f46d3fb7b50ede6a1dbc766c259263c444b00014c471bb9b7"
        "ba4fb675dc540001032af45a876fea0dbc46d3fb78d42d4e5a4444b004c47176"
        "db1a9fdb749f6da87488000105f2353ed8dbcd43b79d3b69b5386d7d24222580"
        "26238bb1b60d590d8c0001017caed89b79a84d4e1b5cd2422258026238bb03da"
        "f34000012f8f5fd42c6bb6d86a706d7106931112c01311c6ed3543daf3400001"
        "5f3d7839a66b600dae101a4c444b00014c471bb46bcc5400015f2c77cf5e039a"
        "5d9b5c1006931112c01311c6ec21d87d3c017cf5e001a84200013545a8444b00"
        "014c471bb06c4e9e01f2c00001d410c06c4bdf343e5f495a8444b004c471bb06"
        "bdc5407cb000011a806c4e9e07cbe6822258026238ba9b5d846145f3d7ba87af"
        "00010164d76d89d3c0022258026238ba83db750f5e00020b2764b50001022258"
        "026238f607643cddec00020769c28001112c01311c66adf62f6000020e680001"
        "0889600988e3350f2c000339a00001444b00014c470006444b00014c47000644"
        "4b00014c470006444b00014c000604b004c000064b00180f"
    )),
    (64, 48, 0x3df, 0xc00, bytes.fromhex(
        "001698096000061300014b000604c0d96d6812c0000513036565da61b42d1ad4"
        "25800004013065741b6e1d30da10eafce35a89601300055f0db7896b56cabc6a"
        "f5fe4c38992c09800004f95aaa1627ad41b2af30b0cc389604c4700003088bd9"
        "5f8a80331b0b21c2d2c0988e00030111bd3535900001173da5a692c0988e0003"
        "0111bd1a2c00011b95a692c0988e3e7810c208a0000172d6f368c000016e6699"
        "4b026238f9f0c2082000021cb57a594001745ad2c0988e2f9ed5040001861011"
        "401d6713bd2ca00001ba2d69604c471f42010c208200021d6713de4d1a00010d"
        "ced309604c471f3d0c3cb9f4608000023ace27bc5a3800011ba1a5d2c0988e3e"
        "843cb9f462800002eb389ef1d4f66000015d769e974b0262381f462800012180"
        "01d6713bc97dc24019e6305a92c0988e0fa316182181191410c78900018429bb"
        "0e27f434fa0c1b0906799740c43052581311c1f460102346448047862c521821"
        "82182183ace2795fa6e8cdadaeb16653b0b55369e258189604c4703e80410c72"
        "0888d1904421010777d6acdb39820d52dab04188e0625804c471f47971f46020"
        "4c10458e411084010759c4d94ec5d50dab87e0612c01311c7d043cb8fa30208f"
        "0804b42001ddf5a32cf48eb78999562a960001988e3e8085cb8fa28c02088840"
        "0001eedad432ba6b0444b004c4717cf6d14085180458b08000013bb5854f8f11"
        "12c01311c7d2e923dac010c604100810c10c10c10c10c10c10c10c10f2e1112c"
        "01311c7d086042218400014546e587d1410c10c10c10c10c10c1cbc444b004c4"
        "71f460850218c00110430f2d1f4e29043043043043cb8444b004c471f4482181"
        "0c601022c304304282146e587d38a01cb8444b00014c471f44410c0430c30411"
        "9150c10c3cb1f4e28430f2c7d382000172e1112c01311c7d10100431a0820860"
        "84e5c7d38a11b961f4e2872e1112c01311c7d10001043148408dcb1f4e288dcb"
        "0fa71472e1112c01311c7d1000012084043046e587d111b961f4e29cb8444b00"
        "014c471f46182182182180000110c0430f2c7d2410b968fa30c1cb8444b004c4"
        "71f4a08608608608482180842084811b963e9410c11b960fa5043cb4444b0001"
        "4c471f46182120850428212086042810a1e58fa7000187961f4e2c2e5a222580"
        "26238fa4208482108210072d3e9c082187961f4e01cb4444b004c471f4800002"
        "e5a7d3401cb4fa70072d1112c01311c7d2000221e583e9c0087961f4e0072d11"
        "12c01311c000051112c01311c000051112c01311c000051112c0130006012c01"
        "30000612c0001703"
    )),
    (64, 48, 0x418, 0xc00, bytes.fromhex(
        "001698096000061300014b000604c0d96d6812c000051303ede9cd30da1beb92"
        "04b00005260cae836dc3a61b421d5ff27920960130000405f0db7b93923655e3"
        "57aff261c4c9604c000407cad550b72f2407dbd0f0b0cc389604c4700003088b"
        "d9f039200331b0b21c2d2c0988e00003111bd3535900010173da5a692c0988e0"
        "0003111bd1a2c001b95a692c0988e3ea010a3a2c100002ea989ef368c000016e"
        "66994b026238fa80428e8b1442821800013aa6277a594001745ad2c0988e3ea0"
        "21413116290a7459700001754c4ef4b28002e8b5a581311c7d410f2a3ea4c458"
        "20853208d248600754c4f79346800373b4c2581311c7d4218dca3ebf28fb711c"
        "9feb22cc47930431b947d78b0001ea989ef168e000016e86974b026238fa88d0"
        "f28fafca1f6e2393bea4c4b850c3ca3eb88a8dd4314de3a9ecc00001baed3d2e"
        "9604c471f52383947d981046812e380e51f5c750c52f25f70900016798c16a4b"
        "026238fae728fae2340113957d700001e915389fd0d3e8306c2419e65d0310c1"
        "49604c471f5d1608e728fb300891803947db9610751c532bf4dd19b5b5d62cca"
        "7616aa6d3c4b0312c0988e3eba2c789188445840119121083a6e30cdb39820d5"
        "2dab04188e0625804c471f5a1468204118891904304304282343121410c10c10"
        "f47a8c5594ec5d50dab87e0612c01311c7d78218b1e3cb893081043043042893"
        "218b043010c043074b9f89e59e91d6f1332ac552c01311c7d6428d0449b14820"
        "0853224315010c043010c11fa7e2632ba6b0444b00014c471f58230468900860"
        "8f0468840002e8f366a463c444b004c471f544332288f28433220851a4420001"
        "01ca8444b004c471f560850a3097188b300430441043042821821821821e5422"
        "258026238fa82186308132210ca8f00808000272b1112c01311c7d4086389730"
        "4795040003395888960001988e3eb08624c02344394007d7e51f5f947d7e51f5"
        "f947d7e51f5f947d7e51f5f940444b00014c471f5f947d7e50fb300432f953eb"
        "f28fae728fafca3eb9ca3ebf28fafca3ebf28fafca3ebf28fafca3ebf28fafca"
        "0444b004c471f5c210971c00030e5022258026238fae22c71161000301ca0444"
        "b004c471f5e0851e288082182182182182182182182182182182182182182182"
        "1e5022258026238fac8508862c0004394888960001988e3eb104711a24000439"
        "4888960001988e3eac29b104b8c8218218218218218218218218218218218218"
        "2182182183950889600988e3eac30c68044860000301ca8444b004c471f56182"
        "384114000303950889600988e000050889600988e000050889600988e0000508"
        "8960098000069600019800060960001701"
    )),
    (64, 48, 0x4f5, 0xc00, bytes.fromhex(
        "001698096000061300014b000604c0d96d6812c000051303ede9cd30da1beb92"
        "04b00005260cae836dc3a61b421d5ff27920960130000405f0db7b93923655e3"
        "57aff261c4c9604c000407cad550b72f2407dbd0f0b0cc389604c4700003088b"
        "d9f039200331b0b21c2d2c0988e00003111bd3535900010173da5a692c0988e0"
        "0003111bd1a2c001b95a692c0988e3f2000307186f368c000106e66994b02623"
        "8f9000031d8313bd2ca00001ba2d69604c471f8c00033a2e277a594001745ad2"
        "c0988e2fbf1b9cfc6e73f1b9cfc6e73f1b9cfc6e73f1b9cfc6e73f1b9cfc6e73"
        "f1b9cfc6e73f1b9cfc6e735989ef268d000106e76984b026238be0000356629b"
        "c5a38001ba1a5d2c0988e2f9e3bb8f8eee3e3bb8f8eee3e3bb8f8eee3e3bb8f8"
        "eee3e3bb8f8eee3e3bb8f8eee3e3bb8f8eee35b89ef1d4f66000015d769e974b"
        "026238f540000201df714bc97dc24019e6305a92c0988e3d5673836738367383"
        "6738367383673836738367383673836738367383673836738367383663d3713f"
        "a1a7d060d84833ccba06218292c0988e3f1800033aa5062795fa6e8cdadaeb16"
        "653b0b55369e258189604c471f22f764bdd92f764bdd92f764bdd92f764bdd92"
        "f764bdd92f764bdd92f764bdd92f764edf6dc599b673041aa5b5608311c0c4b0"
        "0988e3e400045f3a1e28ca762ea86d5c3f0309600988e3e45f2c77cb1df2c77c"
        "b1df2c77cb1df2c77cb1df2c77cb1df2c77cb1df2c77cb1df2c77cb1df2c7d72"
        "6627967a475bc4ccab154b00014c471f9020e382fbeaef8001071cfc7080b1f5"
        "99f898cae9ac1112c01311c65bedfa47b7e6f635f1635f2e3edfa47b7e91edfa"
        "47b7e91edfa47b7e91edb8e7e3e93edfa47b7e91edfa47b7b1f37fadd3e3a9f1"
        "e22258026238cb4f6dc73f1597b23cddeb8efe3e9200013db71cfc7d24079be6"
        "f7db81890889600988e32d2df62fc7d2479bea9f1ba4879b5f3a40f6dc73f1f4"
        "90f36ec9e6f9bdf6e062422258026238cb4c49f23b2003cddeb8e9f8fa49edb8"
        "e7e3e9279bea7635f3e3f1cbedc0c48444b004c471969893e476400f37cddf8b"
        "9cd8df8fa4bdb71cfc7d24b758d7cb197db8189088960001988e32d3127c8ec8"
        "b787c7e91edb8e7e3e92f37cddf93a47b6e39f8fa4bdbf1b7e4e90b758efb703"
        "121112c01311c65a624f91d918907c8ec9ed78efe4e905bec5f23b27b6e39f8f"
        "a4bcdf37be5c4f37cdefb703121112c01311c65a624f91d91e6ce6ef91d93126"
        "5a2df62f91d93db71cfc7d25e6f9bdf6e079be6f7db8189088960001988e32d3"
        "daf1df91d903127e4e918932d16fb17c8ec9edb8e7e3e92f37cdefb703cdf37b"
        "edc0c48444b004c4719696fb17e3e923cdf37fc5d296eb1fe4e905bec5f23b27"
        "b6e39f8fa4bcdf37be5c4f37cdefb703121112c01311c65a79be6efc70ac77ae"
        "3bf8fa4bdb71cbedc1e6f9bb2d7b6e39f8fa4bdbf1b7c8ec9edf9c58afb70312"
        "1112c01311c65a3db71c05f6e07b78bc743f1f4979be6e65ab7d8817db818908"
        "89600988e32d0f37d4ec6be7c7e921edf9c5897cf8fd247b6e38cb4b7d897df5"
        "7cdefb703121112c01311c65a000040c48444b00014c471968000403121112c0"
        "1311c000051112c01311c000051112c01311c000051112c0130006012c013000"
        "0612c0001703"
    )),
]
