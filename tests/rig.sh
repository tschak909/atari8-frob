#!/bin/sh
# The frob rig: Stella (2600 half) and atari800 (800 half + debugger),
# joined by shared memory, driven by key scripts. Each scenario dumps
# screens; the checks grep them. Usage: tests/rig.sh [scenario...]
set -u
root=$(cd "$(dirname "$0")/.." && pwd)
cd "$root"
out=${RIG_OUT:-/tmp/frob-rig}
mkdir -p "$out"
os="${FROB_OS:-$HOME/Vintage/Atari 8-bit/ATARIOSB.ROM}"
mac65="${FROB_MAC65:-$HOME/Vintage/Atari 8-bit/Carts/MAC-65.car}"
asmed="${FROB_ASMED:-$HOME/Vintage/Atari 8-bit/Carts/Assembler Editor.car}"
dos25="${FROB_DOS25:-$HOME/Workspace/DOS/Atari DOS 2.5.atr}"
stella=emu/build/stella/stella
a800=emu/build/atari800/src/atari800
fails=0

cat > "$out/rig.cfg" <<CFG
Atari 800 Emulator, Version 5.2.0
ROM_OS_B_NTSC=$os
OS_400/800_VERSION=B-NTSC
MACHINE_TYPE=Atari 400/800
RAM_SIZE=48
DEFAULT_TV_MODE=NTSC
DISABLE_BASIC=1
CFG

check() {   # file, text
    if grep -q -e "$2" "$out/$1.txt"; then echo "  ok   $1: $2"
    else echo "  FAIL $1: $2"; fails=$((fails + 1)); fi
}

disk() {    # a DOS 2.5 disk with FROBTEST.BIN
    d=$out/disk; rm -rf "$d"; mkdir -p "$d"
    tools=$HOME/Workspace/atari-tools/atr
    "$tools" "$dos25" get dos.sys "$d/DOS.SYS" >/dev/null
    "$tools" "$dos25" get dup.sys "$d/DUP.SYS" >/dev/null
    python3 -I -c 'import sys; open(sys.argv[2],"wb").write(bytes([255,255,0,0x90,255,0x9f])+open(sys.argv[1],"rb").read())' \
        tests/vcs/frobtest.bin "$d/FROBTEST.BIN"
    dir2atr -b Dos25 720 "$out/rig.atr" "$d" >/dev/null 2>&1
}

run() {     # name, keyscript, extra atari800 args...
    name=$1; keys=$2; shift 2
    shm=/frob-rig-$name
    rm -f /dev/shm/${shm#/}
    FROB_SHM=$shm FROB_LAG=${FROB_LAG:-1} SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy timeout 200 \
        $stella -fullscreen 0 tests/vcs/frobtest.bin > "$out/$name.stella.log" 2>&1 &
    spid=$!
    sleep 2
    FROB_SHM=$shm emu/build/frobctl 'load tests/vcs/frobtest.bin; reset' > "$out/$name.ctl.log" 2>&1
    sed "s|@OUT@|$out|g" "$keys" > "$out/$name.keys"
    FROB_SHM=$shm FROB_ROM=debugger/frobdbg.bin FROB_KEYS="$out/$name.keys" \
        SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy timeout 190 \
        $a800 -config "$out/rig.cfg" -nojoystick -nosound "$@" > "$out/$name.a8.log" 2>&1
    kill $spid 2>/dev/null; wait $spid 2>/dev/null
    rm -f /dev/shm/${shm#/}
}

scen_debug() {
    echo "debug: breakpoints, peek, step, trace, go, stop, help"
    run debug tests/keys/debug.txt
    check debug.t0 "RUN"
    check debug.t1 "STOPPED: BREAKPOINT"
    check debug.t1 "\*>9010 A9 02     LDA #\$02"
    check debug.t2 "PEEK 0284 = "
    check debug.t3 "PC=9012"
    check debug.t3 "STOPPED: STEP"
    check debug.t4 "PC=9016"
    check debug.t5 "9FFE 9017 9016"
    check debug.t6 "RUNNING"
    check debug.t7 "STOP (PC IN THE SLIDE)"
    check debug.t8 "SELECT+RESET ENTERS FROM ANYWHERE"
}

scen_mac65() {
    echo "mac65: assemble into \$9000, SELECT+RESET, reset the 2600, load/save, back"
    disk
    cp "$out/rig.atr" "$out/mac65.atr"
    run mac65 tests/keys/mac65.txt -cart "$mac65" "$out/mac65.atr"
    check mac65.m1 "ASSEMBLY ERRORS: 0"
    check mac65.m2 "FROB 2600 DEBUGGER"
    check mac65.m2 "900B 4C 04 90  JMP \$9004"
    check mac65.m4 "2600 RESET"
    check mac65.m5 "LOADED"
    check mac65.m5 "9009 CA        DEX"
    check mac65.m6 "SAVED"
    check mac65.m7 "30 ST    LDA #\$5A"
    "$HOME/Workspace/atari-tools/atr" "$out/mac65.atr" get out.bin "$out/OUT.BIN" >/dev/null 2>&1
    if cmp -s "$out/OUT.BIN" "$out/disk/FROBTEST.BIN"; then echo "  ok   OUT.BIN = FROBTEST.BIN"
    else echo "  FAIL OUT.BIN differs from FROBTEST.BIN"; fails=$((fails + 1)); fi
    # DOS's own binary save reads $9000 first, so it gets the true vectors
    check mac65.m8 "DISK OPERATING SYSTEM"
    "$HOME/Workspace/atari-tools/atr" "$out/mac65.atr" get k.bin "$out/K.BIN" >/dev/null 2>&1
    if cmp -s "$out/K.BIN" "$out/disk/FROBTEST.BIN"; then echo "  ok   DOS K save = FROBTEST.BIN (true vectors)"
    else echo "  FAIL DOS K save differs from FROBTEST.BIN"; fails=$((fails + 1)); fi
}

scen_cmds() {
    echo "cmds: next over JSR, step into, registers, poke, enter, dump, kill, port, arm, send, quit"
    run cmds tests/keys/cmds.txt
    check cmds.c0 "PC=905A"
    check cmds.c1 "PC=905D"
    check cmds.c1 "STOPPED: STEP"
    check cmds.c2 "PC=9060"
    check cmds.c3 "A=77"
    check cmds.c4 "POKED"
    check cmds.c4 "^80 [0-9A-F]\{8\} [0-9A-F]\{2\}42"
    check cmds.c5 "9FF8 AB CD"
    check cmds.c6 "ALL BREAKS CLEARED"
    check cmds.c7 "^80 5A[0-9A-F]\{2\}55"
    check cmds.c8 "GAME PORT OFF"
    check cmds.c9 "GAME PORT ON"
    check cmds.c10 "BREAKS OFF"
    check cmds.c11 "BREAKS ARMED"
    check cmds.c12 "MEMO PAD"
}

scen_asmed() {
    echo "asmed: the Assembler Editor cart assembles into \$9000 too"
    run asmed tests/keys/asmed.txt -cart "$asmed"
    check asmed.a0 "EDIT"
    check asmed.a2 "FROB 2600 DEBUGGER"
    check asmed.a2 "9000 A9 5A     LDA #\$5A"
    check asmed.a2 "900B 4C 04 90  JMP \$9004"
    check asmed.a3 "9FF8 [0-9A-F][0-9A-F] [0-9A-F][0-9A-F] [0-9A-F][0-9A-F] [0-9A-F][0-9A-F] 00 90 00 90"
    check asmed.a4 "2600 RESET"
    check asmed.a5 "EDIT"
}

scen_shots() {   # not a test: debugger screenshots, 3x, into docs/screenshots
    echo "shots: debugger screenshots"
    run shots tests/keys/shots.txt
    mkdir -p docs/screenshots
    for f in "$out"/shot-*.png; do
        magick "$f" -filter point -resize 300% "docs/screenshots/$(basename "$f")"
    done
    ls docs/screenshots
}

scen_selftest() {
    echo "selftest: the 800 self-test (AUTORUN.SYS) against the rig"
    make -C tests/a8 >/dev/null
    disk
    cp tests/a8/selftest.xex "$out/disk/AUTORUN.SYS"
    dir2atr -b Dos25 720 "$out/selftest.atr" "$out/disk" >/dev/null 2>&1
    run selftest tests/keys/selftest.txt "$out/selftest.atr"
    for c in "SLOT ANSWERS (FROB ID)   OK" "IMAGE WINDOW <-> DATA    OK" \
             "CART HEADER ON RESET     OK" "DEBUG MAP AND ITS RAM    OK" \
             "2600 POWERED             OK" "SOFT RESET               OK" \
             "BYTES FROM THE 2600      OK" "BREAKPOINT AT \$9010      OK" \
             "PEEK 2600 RAM            OK" "POKE 2600 RAM            OK" \
             "BYTE TO THE 2600         OK" "RESET FROM THE MONITOR   OK" \
             "ALL PASSED"; do
        check selftest.s0 "$c"
    done
}

for s in ${*:-debug cmds mac65 asmed selftest}; do scen_$s; done
echo "rig: $fails failure(s)"
[ $fails -eq 0 ]
