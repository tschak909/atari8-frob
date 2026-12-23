# atari8-frob firmware for the RP2354B (docs/design.md).
# Build: firmware/build.sh  ->  build/frob.uf2
cmake_minimum_required(VERSION 3.13)

set(PICO_BOARD frob_rev0)
set(PICO_BOARD_HEADER_DIRS ${CMAKE_CURRENT_LIST_DIR}/boards)
set(PICO_PLATFORM rp2350-arm-s)
include(pico_sdk_import.cmake)

project(frob C CXX ASM)
pico_sdk_init()

set(ROOT ${CMAKE_CURRENT_LIST_DIR}/..)
set(IMAGES ${CMAKE_BINARY_DIR}/frob_images.c)
add_custom_command(OUTPUT ${IMAGES}
    COMMAND python3 -I ${CMAKE_CURRENT_LIST_DIR}/tools/bin2c.py ${IMAGES}
            frob_dbg_rom=${ROOT}/debugger/frobdbg.bin
            frob_demo_image=${ROOT}/tests/vcs/frobtest.bin
    DEPENDS ${ROOT}/debugger/frobdbg.bin ${ROOT}/tests/vcs/frobtest.bin
            ${CMAKE_CURRENT_LIST_DIR}/tools/bin2c.py)

add_executable(frob src/main.c ${ROOT}/core/frob.c ${ROOT}/core/frob_stub.c ${IMAGES})
target_include_directories(frob PRIVATE ${ROOT}/core src)
target_compile_options(frob PRIVATE -O2 -Wall -Wextra)
target_link_libraries(frob pico_stdlib pico_multicore hardware_vreg hardware_clocks)
# everything runs from SRAM: no flash fetch in a bus loop
pico_set_binary_type(frob copy_to_ram)
pico_enable_stdio_usb(frob 0)
pico_enable_stdio_uart(frob 0)
pico_add_extra_outputs(frob)
