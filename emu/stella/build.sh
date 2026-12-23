#!/bin/sh
# Build emu/build/stella (a local clone of ~/Workspace/stella at upstream
# master) with the FROB cart. Usage: emu/stella/build.sh
set -e
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../.." && pwd)
src=$root/emu/build/stella
[ -d "$src" ] || { git clone -q --local --no-checkout "$HOME/Workspace/stella" "$src"; git -C "$src" checkout -q -b frob 86f5ca800; }
mkdir -p "$src/src/emucore/frob"
cp "$here/CartFROB.hxx" "$here/CartFROB.cxx" "$src/src/emucore/"
cp "$root/core/frob.h" "$root/core/frob.c" "$root/core/frob_stub.c" \
   "$root/emu/frobshm.h" "$root/emu/frobshm.c" "$src/src/emucore/frob/"
cd "$src"
grep -q CartFROB src/emucore/module.mk || sed -i 's|\tsrc/emucore/Cart4K.o \\|\tsrc/emucore/Cart4K.o \\\n\tsrc/emucore/CartFROB.o \\\n\tsrc/emucore/frob/frob.o \\\n\tsrc/emucore/frob/frob_stub.o \\\n\tsrc/emucore/frob/frobshm.o \\|' src/emucore/module.mk
grep -q CartFROB src/emucore/CartCreator.cxx || {
  sed -i 's|#include "Cart4K.hxx"|#include "Cart4K.hxx"\n#include "CartFROB.hxx"|' src/emucore/CartCreator.cxx
  sed -i 's|^  unique_ptr<Cartridge> cartridge;$|  unique_ptr<Cartridge> cartridge;\n  if(const char* frob = std::getenv("FROB_SHM"); frob \&\& *frob)\n    return std::make_unique<CartridgeFROB>(image, md5, settings);|' src/emucore/CartCreator.cxx
}
[ -f config.mak ] || ./configure --disable-debugger >/dev/null
make -j"$(nproc)" 2>&1 | grep -E 'error|warning: unused|Error' | head -20 || true
test -x stella && echo "built $src/stella"
