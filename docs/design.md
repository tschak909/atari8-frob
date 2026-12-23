# atari8-frob design

A board in the Atari 800's right cartridge slot. One RP2354B serves a 4K
Atari 2600 image to a 2732 EPROM board in a 2600 (over a 24-pin DIP
ribbon), lets the 800 write that image, and joins the two machines with
an 8-bit mailbox and a breakpoint monitor. 4K images only.

This file is the contract between `hardware/`, `firmware/`, `core/`,
`stub2600/`, `debugger/` and `emu/`.
The board's few departures from it (socket headers, extra pull-downs)
are listed in hardware/README.md.

## 1. The 800's right slot

Source: atarimania pinout FAQ 1.14, checked against the 800 Field
Service Manual, Figure 2-6 (800 Motherboard Schematic, J109 RIGHT lists
S4, RD4, phi2, A0-A12, VCC, VSS, D0-D7, RAS, R/W late).

    Pin  Signal               Pin  Signal
    1    R/W late             A    PHI2
    2    A3                   B    GND
    3    A2                   C    A4
    4    A1                   D    A5
    5    A0                   E    A6
    6    D4                   F    A7
    7    D5                   H    A8
    8    D2                   J    A9
    9    D1                   K    A12
    10   D0                   L    D3
    11   D6                   M    D7
    12   /S4 ($8000-$9FFF)    N    A11
    13   +5V                  P    A10
    14   RD4 (RAM off)        R    R/W early
    15   /CCTL                S    RASTIME (not phi2)

Edge: 15/30, 0.100" pitch. Which face carries pins 1-15 is taken from a
proven Atari 8-bit cart layout before routing (hardware/README.md).
The frob uses PHI2 (A), R/W early (R), /S4 (12), A0-A12, D0-D7.
RD4 is tied to the slot's +5 V, as a stock cart does, so the 800's RAM
at $8000-$9FFF is always off while the frob is in. Pins 1, 15 and S are
not connected. A left cart (MAC/65, the Assembler Editor) still fits.

## 2. The 2600 side: a 2732 socket

The user's 4K board holds a 2732 whose /CE comes from an inverter on
A12. The ribbon is a straight 24-pin DIP-plug cable, pin 1 to pin 1; the
frob's socket is wired as the EPROM itself.

    1  A7     24 VCC  (the 2600's +5 V)
    2  A6     23 A8
    3  A5     22 A9
    4  A4     21 A11
    5  A3     20 /OE  (tied on the 2600 board; frob leaves it open)
    6  A2     19 A10
    7  A1     18 /CE  (= not A12)
    8  A0     17 D7
    9  D0     16 D6
    10 D1     15 D5
    11 D2     14 D4
    12 GND    13 D3

The 2600 cart port carries no R/W, no clock and no reset. The frob sees
A0-A11 on every cycle, /CE says when A12 is high, and D0-D7 carry the
6507's data on writes.

## 3. RP2354B GPIO map

GPIO0-39 are 5 V-tolerant while IOVDD is up (3.3 V-failsafe unpowered).
GPIO40-47 are the ADC pins and are not 5 V-tolerant.

    GPIO0-12   800 A0-A12            (in)
    GPIO13-20  800 D0-D7             (in/out, 33 ohm series)
    GPIO21     800 /S4               (in)
    GPIO22     800 R/W               (in)
    GPIO23     800 PHI2              (in)
    GPIO24-31  2600 D0-D7            (in/out, 33 ohm series)
    GPIO32     2600 /CE              (in)
    GPIO33     2600 VCC sense        (in, 10k/20k divider)
    GPIO34     LED                   (out)
    GPIO35     spare (test pad)
    GPIO36-39  2600 A0-A3            (in)
    GPIO40-47  2600 A4-A11           (in, through a 74LVC541 at 3.3 V)

One `gpio_get_all()` gives the 800's address, data, /S4, R/W and PHI2.
One read of `GPIO_HI_IN` gives the 2600's /CE (bit 0) and A0-A11
(bits 4-15). Core 0 owns GPIO_OUT bits 13-20, core 1 bits 24-31; each
writes its own bits through the SIO XOR alias, so neither disturbs the
other's.

## 4. Power

The RP runs from a diode-OR of the 800's +5 V (slot pin 13), USB VBUS
and the 2600's VCC (socket pin 24), through a 3.3 V regulator. So it is
powered whenever either machine is on (its pins would otherwise see 5 V
unpowered), and no machine can feed another.

The RP drives 2600 data only while GPIO33 reads the 2600's VCC, and 800
data only in a PHI2-high read cycle with /S4 low. With the 800 off, PHI2
sits low, so it never drives there.

## 5. 800 memory map ($8000-$9FFF, /S4)

Two maps, switched by CTRL bit 0. Page $80 is the same in both, so the
code that switches maps runs from it.

    USER map (CTRL.0 = 0)                DEBUG map (CTRL.0 = 1)
    $8000-$80DF common code (ROM)        same
    $80E0-$80EF persistent RAM (16)      same
    $80F0-$80FF registers                same
    $8100-$8FFF reads $FF                $8100-$99FF debugger code (ROM)
    $9000-$9FFF 2600 image (R/W)         $9A00-$9FF9 debugger RAM
    $9FFA-$9FFF header (see below)       $9FFA-$9FFF header

The 6507 has no A13-A15, so code assembled at `*=$9000` runs on the 2600
as $1000 (and $F000): assemble straight into the image.

Header trap: the 2600's vectors sit at $9FFA-$9FFF, where the 800 OS
looks for a right cartridge ($9FFC = 0 means present; $9FFD flags;
$9FFE init; $9FFA run). The frob answers 800 reads of $9FFA-$9FFF with
its own header while the header is armed:

    $9FFA/B  run   -> common code
    $9FFC    $00   cartridge present
    $9FFD    $05   boot the disk, then run (a left cart's run wins)
    $9FFE/F  init  -> common code

Armed at power-up and by any write to $8000-$80DF (the OS memory test
writes $8000 on every reset, just before it checks the cartridges).
Disarmed by any 800 access to $9000-$9FF9 or to the registers. So the
OS sees the header, while DOS `K` (binary save) of $9000-$9FFF, which
reads $9000 first, gets the true vectors. Writes to $9FFA-$9FFF always
reach the image.

OS-B facts this relies on (from a disassembly of the user's ATARIOSB.ROM):
- Every reset (cold and warm) runs the same tail: memory test in 4K
  steps from $1000 by write/compare, handler and CIO init, then right
  cart init if RAMSIZ < $90 and $9FFC = 0, then left cart init, then
  boot/DOSINI, then the left cart's run, else the right cart's run.
- The memory test stops at the first page that is not RAM. $8000 must
  never act as RAM, or RAMSIZ passes $90 and the right cart is skipped.
- D: exists only after DOSINI, which runs after the cart inits.

Needs 32K or more of RAM (the arming write lands at $8000 only then).

Two more OS facts the build ran into:
- With no left cart, $A000-$BFFF may be RAM the memory test never
  reached (it stopped at the frob). A 0 at $BFFC there passes for a left
  cart, and the OS jumps through garbage. The right cart's init runs
  first, so the frob's init writes $FF to $BFFC when that is RAM.
- Opening E: (every reset, every GRAPHICS) clears 64 bytes past RAMTOP:
  $8000-$803F here. That lands on the common page's ROM and only re-arms
  the header; the persistent RAM and the registers start at $80E0.

## 6. Registers ($80F0-$80FF)

Every read with a side effect is single (use `LDA abs`, never indexed).

    $80F0 W CTRL    bit0 map (1 = DEBUG), bit1 game ports on,
                    bit2 breakpoints armed
          R STATUS  bit7 request busy, bit6 2600 stopped,
                    bit5 2600 powered, bit4 game byte waiting (2600->800),
                    bit3 room for a game byte (800->2600)
    $80F1 W ADRL    pointer into the frob space (section 7)
    $80F2 W ADRH
    $80F3 RW DATA   byte at the pointer, then pointer + 1
    $80F4 W REQ     start a request (section 9); args in ARG0-ARG2
          R REQST   0 idle/done, else the request still running
    $80F5 W ARG0
    $80F6 W ARG1
    $80F7 W ARG2
    $80F8 R GOUT    pop a byte the game sent (2600->800)
          W GIN     push a byte for the game (800->2600)
    $80F9 W PORTL   game port base, offset in the 4K ($FF0 default)
    $80FA W PORTH
    $80FC-$80FF R  "FROB" when the frob firmware is up

## 7. The frob space (ADR/DATA)

    $0000-$0FFF  2600 image, true bytes (vectors included)
    $1000-$1FFF  breakpoint flags, one byte per image byte
                 (bit0 user breakpoint, bit1 one-shot)
    $2000-$3FFF  trace ring: 4096 little-endian words, the 13-bit
                 addresses of the last cart accesses (read only)
    $4000-$40FF  monitor info (read only):
                 +0 A  +1 X  +2 Y  +3 S  +4 P  +5 PCL  +6 PCH
                 +7 stop reason (1 breakpoint, 2 BRK in the game,
                    3 stop request, 4 bad stack)
                 +8 last PEEK result
                 +9/+10 trace head (next slot)
                 +11 stop count (increments on each stop)
                 +$80-$FF 2600 RAM $80-$FF as dumped at the stop
                 (kept current by POKEs)

## 8. The 2600 side

### Image mode
The RP serves image bytes on cart reads. With game ports on (CTRL.1):

    base+0  STA: byte to the 800 (never driven)
    base+1  LDA: next byte from the 800 (0 if none)
    base+2  LDA: status, bit7 a byte from the 800 waits,
                 bit6 room to send
    (base = $FF0 default, so $1FF0-$1FF2 / $FFF0-$FFF2)

A write's byte is the last data sample before the address changes.

### Breakpoints
With CTRL.2 set, the RP returns BRK ($00) for a cart read of any offset
flagged in the breakpoint table; the image is untouched. A read of the
BRK vector ($FFE) while armed switches the RP to monitor mode and
returns the stub's entry address. A one-shot flag clears when it fires.

### Monitor mode
The RP serves the monitor stub (stub2600/) for every cart read. The stub
writes A, X, Y and S to its out port, then dumps RAM $80-$FF, then
polls its command port. P and PC come from the dump (BRK pushed them at
S+1..S+3). Some stub operands are served live by the RP (peek and poke
addresses, the A/X/Y immediates, the jump target), so the stub can
reach any address without RAM of its own. The stub changes no RAM but
the three bytes BRK pushed. Monitor mode ends after the dummy read that
follows the stub's RTI (or after the jump target's high byte), and the
next cart read is served from the image.

Resume: the RP pokes the stacked PC back to the stop address (or a new
PC), then RTI. The first fetch at that address skips its breakpoint
once, so the instruction runs.

### Soft reset and stop
The cart port has no reset line. The RP serves CLD ($D8) for every cart
read until it has seen four sequential addresses (the CPU is then
fetching a CLD slide), then serves JMP and the image's reset vector.
$D8 is chosen so that any stray operand ($D8D8, $D8) still points into
cart space or RAM. Stop does the same slide, then BRK into the monitor
(reason 3; the PC shown is in the slide).

### Trace
Each cart access in image mode (address change with /CE low) goes into
a 4096-entry ring in the frob space. Monitor-mode accesses are left
out, so the ring still shows the way into the stop.

## 9. Requests (REQ)

The 800 writes ARG0-ARG2, then the request code to REQ, then polls
REQST until 0. One request at a time.

    $01 STOP        break into the monitor now
    $02 GO          resume at the stop PC (or ARG0/ARG1 = new PC if
                    ARG2 = 1)
    $03 RESET       soft reset (from running or from the monitor)
    $04 PEEK        ARG0/ARG1 address -> info +8 (monitor only)
    $05 POKE        ARG0/ARG1 address, ARG2 value (monitor only)
    $06 SETREG      ARG0 index (0 A, 1 X, 2 Y, 4 P), ARG1 value

## 10. The 800 debugger

Lives in the slot (debugger/). The init entry runs on every reset:
it sets the USER map and, if SELECT is held, enters the debugger, which
then returns to the OS (RESET leaves the debugger the same way). The
run entry jumps to DOS if a disk booted, else enters the debugger. It
can also be called with `JSR $8003` (DOS `M`, BASIC `USR(32771)`).

It draws its own screen from debugger RAM and reads the keyboard from
POKEY, so it needs no E:, and saves the zero-page bytes it borrows.
Load and save use CIO D:; entered from a reset, it calls DOSINI first
if a disk booted. Commands: docs/debugger.md.

## 11. Firmware timing (firmware/src/main.c, 200 MHz)

800 side: the RP keeps the byte for the current address on its data
pins at all times (the maps make that one lookup), so a read only
switches the outputs on: a pass of the follow loop is 8 instructions,
about 55 ns, and the outputs come on within about 80 ns of PHI2 rising,
against roughly 180 ns before the 6502 samples. Side effects run after
PHI2 falls.

2600 side: an access is the address held still for 40 ns. Serving it
(frob_vcs_access) puts the byte out about 380 ns after the address moved,
against about 510 ns in the worst case. A write port's byte is the last
sample from 450 ns on. Requests run right after an access is served, or
every 2 us while the bus sits still, never during a write.

Both figures come from the built ELF and the 6502/6507 data sheets, not
a scope.

## 12. The rig (emu/, tests/rig.sh)

atari800 runs the 800 half of the core in its right slot (patched in a
local clone), Stella runs the 2600 half as a cart type (likewise), and
the two share frob_shared_t through POSIX shared memory, as the two RP
cores share SRAM. Stella is cycle-exact, so the core sees the 6507's
dummy reads; consecutive cycles at one address count as one access, as
on the board. Key scripts drive atari800 headless and dump screens.
FROB_LAG=N makes Stella look at requests only every N accesses.

## 13. Limits

- 4K images, no bank switching.
- Breakpoints only on cart-space code; code running from RAM can't
  break. BRK needs 3 free stack bytes in RAM ($80-$FF).
- The TV loses sync while the 2600 sits in the monitor.
- The 2600 must run code from the cart for stop and reset to take.
