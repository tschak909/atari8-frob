# atari8-frob Rev0 board

The board that sits in the Atari 800's right cartridge slot: one RP2354B serves the 800's $8000-$9FFF window and a
4K Atari 2600 image to a 2732 EPROM board in the 2600, over a straight 24-pin DIP-plug ribbon. The contract is
[`../docs/design.md`](../docs/design.md) sections 1-4 (slot pinout, 2732 socket, GPIO map, power); this board keeps
it, bar the deviations listed below.

Everything here is generated: edit `tools/design.py` (parts, nets), `tools/gen_sch.py` (the drawing) or
`tools/gen_pcb.py` (placement), then run `tools/build_all.sh`.

## Board

- 4 layers, 1.6 mm: F.Cu (parts and signals), In1.Cu solid GND plane, In2.Cu signals with a +3V3 pour, B.Cu
  signals with a GND pour. All parts on F.Cu.
- Outline: a 53.8 x 50.0 mm body over a 39.8 x 21.0 mm tab (71 mm overall), the tab's tip corners chamfered 0.5 mm.
- The tab carries the Atari 8-bit cartridge edge: 15 positions at 2.54 mm per face, fingers 1.524 mm wide, copper
  0.6-7.0 mm in from the tip. Hard gold, bevelled. No copper pour, plane or via within 8.5 mm of the tip.
- RP2354B (U1) at the body's centre, turned 90 degrees so its 800-bus side faces the tab and its 2600-bus sides face
  the socket. Its supply rings and Raspberry Pi's regulator corner (minimal design) as on FujiNet-ZX Rev0; the
  crystal in XOUT's lane (R_XOUT 0402).
- The 2732 socket along the top edge: J2 (socket pins 1-12) and J3 (13-24), 600 mil apart. The 74LVC541 (U2) and
  its 100k pull-downs sit between the rows, under the plug.
- USB-C top left (firmware: hold BOOTSEL, press RUN, a UF2 drive appears), the OR diodes and the 3.3 V LDO below
  it, the RUN / BOOTSEL buttons on the west edge, SWD pads (SWCLK, SWDIO, RUN, GND) on the east edge, the LED
  (GPIO34) and the GPIO35 test pad under the socket.

## Edge face

Seen from F.Cu (the component side) with the tab down, finger position 1 (A / 1) is at the right (east) end, and
F.Cu carries the letters A-S. That face goes toward the 800's keyboard (silkscreen: "THIS FACE (A-S) TOWARD THE
KEYBOARD"; B.Cu: "1-15 FACE: TOWARD THE BACK OF THE 800").

Proof:
1. A8PicoCart's XL/XE board (`~/Workspace/A8PicoCart/pcbs/XL or XE version (fits case)`, measured, not copied):
   its edge footprint puts A-S on F.Cu and 1-15 on B.Cu, letter k over number k, with A at the right seen from
   F.Cu, fingers 1.524 x 6.477 mm, centred 3.81 mm from the tip, the tab 39.8 x 21 mm. Its README, from a board
   used in real machines: insert it with the "S..A" side (not "1..15") facing you (XL).
2. The same cartridge fits an XL and the 800's left slot label-forward, so the row facing the user is the same in
   both machines.
3. The 800 Field Service Manual (1982), Figure 2-5 (800 motherboard silkscreen): the left and right cartridge jacks
   (J108, J109) are the same part, side by side, in the same orientation, with their 1-15 markings on the same side.
   So the right slot takes a cartridge the same way round as the left.
4. A cart edge has no key: turned the other way, the board would swap faces and ends together. Face is therefore the
   only thing that can be wrong, and the silkscreen says which face goes forward.

The pinout itself (`../docs/design.md` section 1) is atarimania FAQ 1.14's right-slot table, checked against the FSM
Figure 2-6 J109 signal list. `tools/check_nets.py` checks the netlist against that table.

## Socket and ribbon

The socket is wired as the 2732 itself: socket pin n carries 2732 pin n. J2's header pin k is socket pin k; J3's
header pin k is socket pin 12 + k. J3 is turned round so that the pads form the 600-mil DIP-24 pattern with DIP
numbering (pins 1-12 west to east along the south row, 13-24 east to west along the north row, 24 opposite 1).
The silkscreen marks pins 1, 12, 13 and 24.

The ribbon must be a straight DIP-plug cable: both plugs crimped so that plug pin 1 is wire 1 at both ends (a
standard DIP jumper). Then 2732 pin n on the 2600 board meets socket pin n here. `tools/check_nets.py` proves the
pad geometry and numbering from the .kicad_pcb (the TRS-80 header came out mirrored once: this check would catch
it, and `tools/audit/check_nets_mutants.py` shows it does).

## Gates (2026-12-23, `tools/build_all.sh`, exit 0)

- Schematic: one wired A2 sheet (every signal a wire, rails as power symbols, a local label naming each net), signal
  flow left to right: slot -> 33R -> RP2354B -> 33R / 74LVC541 -> socket; power in and the RP core below.
  Netlist parity with `tools/design.py`: 96 nets, ok.
- ERC: 0 violations (all severities).
- DRC: 0 violations (all severities), 0 unconnected, 0 schematic-parity issues.
- `tools/check_nets.py`: ok, reading docs/design.md's own tables (30 slot pins, 24 socket pins, 46 GPIO signals),
  the RP2354B's GPIO pin numbers from KiCad's symbol, KiCad's netlist and the pad positions: every slot and socket
  signal reaches its GPIO (data through one 33R element, A4-A11 through one '541 channel, VCC through the 10k/20k
  divider), RD4 tied to the slot's +5V, unused pins open, socket on the DIP-24 pattern.
- `tools/audit/check_nets_mutants.py`: 5/5 broken boards caught (socket D0/D1 swapped, R/W on the late pin, 800
  A0/A1 swapped, J3 turned round, J2 shifted a pin).
- `tools/audit/truth541.py`, the 74LVC541's enables:

      /OE1 /OE2 | Y          | reachable
        0    0  | A (driven) | yes
        0    1  | Z (off)    | -
        1    0  | Z (off)    | -
        1    1  | Z (off)    | -

  Both enables are on GND, so the only reachable row drives. VCC is +3V3. Each input is a socket line with a 100k
  pull-down, and each output's net holds the buffer and one RP GPIO, nothing else.
- JLC package (`tools/export.py`): `exports/jlcpcb/BOM-JLCPCB.csv` (30 lines, 60 parts),
  `CPL-JLCPCB.csv` (60 placements, rotations and origins from `tools/audit/jlc/jlc_rotations.json`, measured
  against each LCSC part's EasyEDA footprint), `Frob-Rev0-gerbers.zip` (4 copper layers, masks, paste, silk,
  outline, PTH / NPTH drill).
- Stock (`tools/audit/sourcing.py`, `docs/sourcing.md`): every line in stock at JLCPCB for 5 boards. The thinnest:
  RP2354B 4,479, ABM8 crystal 4,555, AOTA inductor 6,307, the 1x12 header 10,517.

## Ordering (JLCPCB)

4 layers, 1.6 mm, ENIG (0.4 mm-pitch QFN), gold fingers with a 30-degree bevel on the tab. Gold fingers force
Standard PCBA (Economic refuses them). J2 / J3 are through-hole: JLC fits them as THT assembly, or leave them off
and solder a real 600-mil DIP-24 socket on the same holes.

In JLC's placement preview, check these before paying:
- U4 XC6206P332MR-G (C5446): rotation 180 by pad geometry. EasyEDA's symbol names its pins differently from the
  Torex datasheet; the datasheet (SOT-23: 1 VSS, 2 VOUT, 3 VIN) matches this board.
- J2 / J3 (C2905419): 270 degrees, EasyEDA origin at the header's centre (13.97 mm from our pin 1).
- J4 USB-C (C165948), L1 (C42411119), SW1 / SW2 (C318884): medium-confidence rows in the rotation table.

No order has been placed.

## Deviations from docs/design.md

1. Socket = two 1x12 female headers (J2, J3) on the DIP-24 600-mil hole pattern, not a one-piece socket: JLCPCB
   stocks no 600-mil DIP-24 socket (one narrow 7.62 mm part, 16 pieces). The netlist and the pad geometry are a
   2732 socket's; a real DIP-24 socket fits the same holes.
2. Added two 4 x 100k pull-down arrays (RN5, RN6) on the 74LVC541's inputs (2600 A4-A11), so its CMOS inputs never
   float with the 2600 off or the ribbon out.
3. Added a 10k VBUS pull-down (R13): it holds VBUS low against the OR diode's leakage with no USB cable in.
4. Layers: In2 is a routing layer with a +3V3 pour, not a solid +3V3 plane. With both inner layers as planes,
   Freerouting left 26 connections open on F / B alone; In1 stays a solid GND plane.

## Open risks

- Not built, not fitted in an 800. The edge's face rests on the proof above. The body is A8PicoCart's width (which
  fits a stock cartridge shell), so it should stand beside a left cartridge. The plug and ribbon rise above it, and
  the 800's door is the user's call.
- RP2354B 5 V-tolerance needs IOVDD up. The diode-OR powers the RP whenever either machine is on, so the RP's
  3.3 V ramps with the bus that powers it. Nothing has measured that ramp.
- A DIP plug's flat pins in square-hole female headers make a looser contact than a machined DIP socket.
- The 2600 sees 3.3 V data highs through 33R and the ribbon (NMOS TTL threshold 2.0 V): fine on paper, untested.
- XC6206 LDO: 200 mA. The board's draw is estimated at about 60 mA (not measured).
- Routing varies run to run (`LAYOUT=1` re-routes); the committed board is the run that passed every gate.

## Firmware notes (for firmware/)

- Enable the RP's pull-downs on the 800 and 2600 input GPIOs: with one machine off, its lines float.
- Drive 2600 data (GPIO24-31) only while GPIO33 (VCC sense, 3.33 V at 5 V) reads high, and 800 data only in a
  PHI2-high read with /S4 low (design.md section 4).
- LED (GPIO34) is active high (680R, about 2 mA). RUN and BOOTSEL are the usual RP2350 buttons.

## Files

- `Frob-Rev0.kicad_pro`, `.kicad_sch`, `.kicad_pcb`, `.kicad_dru`, `Frob.kicad_sym`, `Frob.pretty/`, `3d/`,
  `fp-lib-table`, `sym-lib-table`
- `tools/`: `design.py`, `symbols.py`, `gen_sch.py`, `make_fp.py`, `gen_pcb.py`, `rp_escape.py`, `route.py`,
  `postroute.py`, `check_nets.py`, `export.py`, `build_all.sh`, `sexpr.py`, `pcb_header.sexpr`,
  `rpi_core_graft.sexpr`, `RPI-MINIMAL-LICENSE.txt`, `symcache.sexpr`; `tools/audit/`: `check_nets_mutants.py`,
  `truth541.py`, `sourcing.py`, `jlc/measure_rotations.py`, `jlc/jlc_rotations.json`, `jlc/easyeda_cache/`
- `exports/jlcpcb/`: BOM, CPL, gerbers zip (`exports/` also holds Freerouting's last DSN / SES / log)
- `docs/`: schematic PDF, layout SVGs, assembly drawing, renders, `sourcing.md`; `analysis/`: raw stock answers

## Provenance

- The board tooling (generator style, the RP2354B rings, escape fans, rotation measurement, routing driver) is adapted
  from the user's FujiNet hardware boards (fujinet-hardware, CERN-OHL-S-2.0), mainly FujiNet-ZX Rev0. This repo has
  no licence yet: that is the owner's choice.
- The RP2350 regulator corner (`tools/rpi_core_graft.sexpr`): Raspberry Pi's RP2350A minimal design, MIT
  (`tools/RPI-MINIMAL-LICENSE.txt`).
- Stock KiCad footprints, symbols and 3D models: KiCad libraries (CC-BY-SA 4.0 with the KiCad exception).
- Edge geometry: measured from A8PicoCart (unlicensed: dimensions only, no files copied).
