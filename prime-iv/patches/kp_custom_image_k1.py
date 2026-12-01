"""Port the K-1 Mark II's six extra Custom Image looks to the PENTAX KP.

Firmware: KP v1.31 (fwdc232b.bin), with data from the K-1 Mark II v2.51 zip
(fwdc240b.bin) given as --donor:

    apply.py kp_v131.zip kp_custom_image_k1 --donor k1II_v251.zip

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
kp_custom_image_k1.s holds the stubs and the KP-side data; armasm.py assembles
it to CODE_HEX (`armasm.py --check kp_custom_image_k1` reassembles and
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

Donor data (build()): the six 3x3 look matrices (K-1 II 0x40B1BAD4, 108 bytes),
Gold's three 256-entry u16 curves (0x40AEAB5C, 0x600 bytes), the six icons,
palette entries 206..235 and the label names are taken from the K-1 II zip at
build time, each checked against a SHA-1 (names against their text), so the
repo holds no firmware bytes; the 13-byte records and the KP descriptor/node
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
import hashlib
from pathlib import Path

NAME = "kp-custom-image-k1"
MODEL = b"PENTAX KP"
DESCRIPTION = "The K-1 Mark II's SATOBI, seasonal and Gold Custom Image looks on the KP"
DONOR = (b"PENTAX K-1 Mark II", "41b9f53f4b1c9b1520bec1ce098b4f60233675bf")

VA = 0x40000000
BASE = 0x40F64A00            # kp_custom_image_k1.s: entry table at BASE
SELLIST = BASE + 0x2000      # 19-byte selector list (.org 0x2000 in the .s)
PANLIST = BASE + 0x2013      # 19-byte control-panel cycle, right after it
DON = 0x40F68000             # donor matrices; Gold curves at DON + 0x100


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

# the assembled .s (armasm.py kp_custom_image_k1.s > kp_custom_image_k1.hex)
CODE_HEX = Path(__file__).with_suffix(".hex").read_text().strip()
BLOBS = {BASE - VA: (bytes(len(CODE_HEX) // 2), bytes.fromhex(CODE_HEX))}

# donor (K-1 II 2.51) ranges: VA, size, SHA-1, cave VA
_DONOR_DATA = [
    (0x40B1BAD4, 108, "5aa590edec1da413da0a1d276c6327edbbe094c8", DON),          # m11..m16
    (0x40AEAB5C, 0x600, None, DON + 0x100),                                       # Gold R G B
]
_GOLD_SHA = ["98560e86c89ac69d2def4e695f4162edcef259b1",
             "b4e22bb382cb6d113861025eb6424ae39a761e7e",
             "96b6b0dea8f5d2cc0001c7dc57da4a91333136e4"]


# ---- icons (icons.md work: Icon.bin codec, directory, IconDecoder sizes) ----
# K-1 II Icon.bin ids of the six looks, in CI-type order 13..18; they become
# KP ids 1241..1246 (1240, the GUI's list terminator id, gets a dummy).
_K1_ICONS = [60, 43, 59, 57, 56, 39]
_ICON_SHA = "27b728eb49c4d835acdcfac4d0716401209616da"   # the six, compressed
_PAL_SHA = "1ab95677a6deee55c03b4df35edefebf546599f1"    # palette 206..235 RGBA + YCbCr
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
_K1_LABELS = (0x40F123F4, 0x40F12534, 0x40F125D4, 0x40F12674, 0x40F12714,
              0x40F12494)                   # K-1 II blocks, CI-type order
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


def _labels(donor, factory, out):
    import struct
    names = []
    for b in _K1_LABELS:                     # language 0 (English) string
        f, ptr = struct.unpack_from("<II", donor.flat, b - VA)
        raw = donor.flat[ptr - VA:ptr - VA + (f & 0xFF)]
        names.append(bytes(c + 0x1E for c in raw[:-1]).decode())
    assert names == ["SATOBI", "HARUBENI", "KATEN", "KYUSHU", "FUYUNO", "Gold"], names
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


def _icons(donor, factory, out):
    import struct
    import icontool
    kp = factory.flat
    k1dir = icontool.directory(donor.flat)
    k1ic = donor.file("A:\\Icon\\Icon.bin")
    items = []
    for i in _K1_ICONS:                      # same codec: copy the bytes
        so, rl, n, _, w, h = k1dir[i]
        items.append((w, h, k1ic[so:icontool.unrle(k1ic, so, rl)[1]], rl, n))
    got = hashlib.sha1(b"".join(x[2] for x in items)).hexdigest()
    assert got == _ICON_SHA, "donor icons " + got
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
    pal = b""
    for base, k1base, step, off, nb in ((0x40D97954, 0x40D179B8, 8, 4, 4),
                                        (0x40D98AB4, 0x40D18B18, 4, 1, 3)):
        for i in range(206, 236):
            a, b = base + step * i + off, k1base + step * i + off
            pal += donor.flat[b - VA:b - VA + nb]
            out[a - VA] = (kp[a - VA:a - VA + nb], donor.flat[b - VA:b - VA + nb])
    assert hashlib.sha1(pal).hexdigest() == _PAL_SHA, "donor palette"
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


def build(donor, factory):
    out = {}
    for va, n, sha, dst in _DONOR_DATA:
        data = donor.flat[va - VA:va - VA + n]
        shas = [sha] if sha else _GOLD_SHA
        parts = [data] if sha else [data[i:i + 512] for i in (0, 512, 1024)]
        for p, h in zip(parts, shas):
            assert hashlib.sha1(p).hexdigest() == h, "donor data at 0x%08x" % va
        out[dst - VA] = (bytes(n), data)
    _labels(donor, factory, out)
    _citab(factory, out)
    return out, _icons(donor, factory, out)
