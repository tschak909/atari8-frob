# The frob debugger

A 2600 debugger that lives in the frob, in the 800's right slot. It uses
no 800 RAM but 16 zero-page bytes it puts back, so MAC/65 or DOS keeps
its work.

## Getting in and out

- SELECT held + RESET: from anywhere (MAC/65, DOS, BASIC, a game).
- `JSR $8003`: DOS `M` at 8003, or BASIC `X=USR(32771)`.
- With no left cart and no disk, the 800 boots into it.
- `Q` leaves. Entered from a reset, the 800 then finishes the reset
  (MAC/65 comes back with its source). RESET also leaves.

## Writing a 2600 program

Assemble to `*=$9000` (the 6507 has no A13-A15, so $9xxx runs as
$1xxx/$Fxxx); put the vectors at $9FFC. MAC/65 writes the object straight
into the 2600 image. DOS `L` loads a binary there and DOS `K` saves
$9000-$9FFF with its true vectors.

## The screen

    row 0   title, and RUN / STOP / NO 2600
    row 1   registers at the last stop
    row 2   messages
    3-12    code, dump, trace, breaks or help
    14-21   2600 RAM $80-$FF at the last stop
    22      the last 8 bytes the game sent
    23      the command line (RETURN runs it, ESC clears it)

## Commands (numbers are hex)

    G [A]      go (from A)                S     step into
    N          step over a JSR            X     stop now
    R          reset the 2600             RA/RX/RY/RP V   set a register
    B A        breakpoint on/off          B     list them
    K          clear all breakpoints      A     breakpoints armed on/off
    D [A]      code from A (or the PC)    M A   dump the image
    T          trace: the last cart reads, newest first
    E A B B..  enter bytes in the image
    P A        peek a 2600 address        W A V poke one (stopped only)
    C V        send a byte to the game    O [A] game port on/off (base A)
    L D:FILE   load (DOS binary or 4K)    SV D:FILE   save ($9000-$9FFF)
    Q          quit                       H     help

## The game port

With it on, the game sees three addresses at $1FF0 (moved with `O A`):

    $1FF0  STA: a byte to the 800 (shown on row 22)
    $1FF1  LDA: the next byte from the 800 (`C V`), 0 if none
    $1FF2  LDA: bit 7 a byte waits, bit 6 room to send

Use `LDA abs` on them, never an indexed read.

## Limits

- Breakpoints work only on code in the cart; code in RAM can't break.
- BRK needs 3 free bytes of stack in RAM ($80-$FF).
- `X` stops mid-instruction: the PC shown is in the stop's CLD slide.
  Look at RAM, then reset or `G A` to a known place.
- The TV loses sync while the 2600 sits stopped.
