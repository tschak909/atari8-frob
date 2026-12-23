#!/bin/sh
# Build emu/build/atari800 (a local clone of ~/Workspace/atari800) with the
# frob in the 800's right slot. Usage: emu/atari800/build.sh
set -e
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../.." && pwd)
src=$root/emu/build/atari800
[ -d "$src" ] || git clone -q --local "$HOME/Workspace/atari800" "$src"
mkdir -p "$src/src/frob"
cp "$here/frob_glue.c" "$here/frob_glue.h" "$here/frob_all.c" "$src/src/"
cp "$root/core/frob.h" "$root/core/frob.c" "$root/core/frob_stub.c" \
   "$root/emu/frobshm.h" "$root/emu/frobshm.c" "$src/src/frob/"
cd "$src/src"
grep -q frob_all.c Makefile.am || sed -i 's|\tcartridge.c cartridge.h \\|\tcartridge.c cartridge.h \\\n\tfrob_all.c frob_glue.h \\|' Makefile.am
grep -q frob_glue.h memory.c || {
  sed -i 's|#include "memory.h"|#include "memory.h"\n#include "frob_glue.h"|' memory.c
  # the CPU's path into the right slot
  sed -i 's|^UBYTE MEMORY_HwGetByte(UWORD addr, int no_side_effects)\n{|&|' memory.c
  python3 -I - <<'PY'
import re, pathlib
p = pathlib.Path("memory.c"); t = p.read_text()
t = t.replace("UBYTE MEMORY_HwGetByte(UWORD addr, int no_side_effects)\n{\n\tUBYTE byte = 0xff;\n",
  "UBYTE MEMORY_HwGetByte(UWORD addr, int no_side_effects)\n{\n\tUBYTE byte = 0xff;\n"
  "\tif (FROB_active && (addr & 0xe000) == 0x8000)\n\t\treturn FROB_GetByte(addr, no_side_effects);\n", 1)
t = re.sub(r"(void MEMORY_HwPutByte\(UWORD addr, UBYTE byte\)\n\{\n)",
  r"\1\tif (FROB_active && (addr & 0xe000) == 0x8000) {\n\t\tFROB_PutByte(addr, byte);\n\t\treturn;\n\t}\n", t, count=1)
for fn in ("void MEMORY_Cart809fDisable(void)\n{\n", "void MEMORY_Cart809fEnable(void)\n{\n"):
    i = t.index(fn); j = t.index("\n}\n", i)
    t = t[:j] + "\n\tFROB_Map();" + t[j:]
p.write_text(t)
PY
}
grep -q frob_glue.h atari.c || python3 -I - <<'PY'
import pathlib
p = pathlib.Path("atari.c"); t = p.read_text()
t = t.replace('#include "atari.h"\n', '#include "atari.h"\n#include "frob_glue.h"\n', 1)
t = t.replace("\t\t|| !CARTRIDGE_Initialise(argc, argv)\n", "\t\t|| !CARTRIDGE_Initialise(argc, argv)\n\t\t|| !FROB_Initialise()\n", 1)
t = t.replace("void Atari800_Frame(void)\n{\n", "void Atari800_Frame(void)\n{\n\tFROB_Frame();\n", 1)
p.write_text(t)
PY
cd "$src"
[ -f configure ] || ./autogen.sh >/dev/null 2>&1
[ -f Makefile ] || ./configure --target=default >/dev/null
make -j"$(nproc)" 2>&1 | grep -E 'error|Error' | head -20 || true
test -x src/atari800 && echo "built $src/src/atari800"
