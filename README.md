# atari8-frob

Atari 2600 development on an Atari 800. A board in the 800's right
cartridge slot serves a 4K 2600 image to a 2732 EPROM board in the 2600
over a 24-pin DIP ribbon. The 800 assembles straight into that image,
and a debugger in the slot stops, steps and inspects the 2600 through an
8-bit mailbox, as the 1983 Frob did with an Apple II.

One RP2354B does it all: core 0 answers the 800 bus, core 1 the 2600.
USB is only for firmware updates (BOOTSEL, UF2).

Status: the software runs and is tested in emulation (atari800 + Stella,
joined by shared memory). The board (hardware/) is routed and passes its
gates (ERC, DRC, a netlist check against docs/design.md, a JLC package).
No board has been built, and the firmware has not run on an RP2354B.

## Screenshots

Stopped at a breakpoint: the code around the PC, the registers, and the
2600's RAM as it was at the stop.

![Stopped at a breakpoint](docs/screenshots/shot-2-breakpoint.png)

After a poke, a register change and a peek of INTIM:

![Poke, set register, peek](docs/screenshots/shot-7-poke-peek.png)

All eight are in docs/screenshots, from the rig (`tests/rig.sh shots`).

## Layout

    docs/design.md     the contract: pinouts, maps, registers, protocols, timing
    docs/debugger.md   the debugger's commands
    core/              the frob logic the RP and the rigs both run
    stub2600/          the 2600 monitor stub the frob serves on a break
    debugger/          the 800 debugger (ca65), the 8K the slot serves
    firmware/          RP2354B firmware (pico-sdk)
    hardware/          the board (KiCad)
    emu/               rig patches for atari800 and Stella, frobctl
    tests/             the 2600 demo/test image, the 800 self-test, rig.sh

## Build

Needs cc65 (ca65/ld65), Python 3, the pico-sdk, gcc, SDL2, and local
clones of atari800 and Stella for the rig.

    firmware/build.sh            # stub, debugger, demo image, then frob.uf2
    emu/stella/build.sh          # the rig's Stella
    emu/atari800/build.sh        # the rig's atari800
    gcc -O2 -Icore -Iemu core/frob.c core/frob_stub.c emu/frobshm.c \
        emu/frobctl.c -o emu/build/frobctl
    tests/rig.sh                 # 5 scenarios, 57 checks

The rig wants an OS-B ROM, the MAC/65 and Assembler Editor carts and a
DOS 2.5 disk; set FROB_OS, FROB_MAC65, FROB_ASMED, FROB_DOS25 if they are
elsewhere.

## First power-up

1. Flash frob.uf2 (hold BOOTSEL, plug in USB).
2. Ribbon from the frob's socket to the 2600 board's 2732 socket, pin 1
   to pin 1. The 2600 runs the demo image: rainbow bars.
3. Put tests/a8/selftest.xex on a DOS 2.5 disk, boot the 800, load it
   from DUP. It checks the slot, both maps, the header, and the 2600 link
   through the monitor, one line each.
