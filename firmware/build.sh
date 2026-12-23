#!/bin/sh
# Build the debugger, the stub, the demo image, then the firmware.
set -e
here=$(cd "$(dirname "$0")" && pwd)
make -C "$here/../stub2600" >/dev/null
make -C "$here/../debugger" >/dev/null
make -C "$here/../tests/vcs" >/dev/null
export PICO_SDK_PATH=${PICO_SDK_PATH:-/usr/share/pico-sdk}
cmake -S "$here" -B "$here/build" -DCMAKE_BUILD_TYPE=Release >/dev/null
cmake --build "$here/build" -j"$(nproc)"
ls -la "$here/build/frob.uf2"
