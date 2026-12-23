/* atari8-frob firmware: one RP2354B between an Atari 800's right slot and
 * a 2600's 2732 socket (docs/design.md).
 *
 * Core 0 answers the 800 bus, core 1 the 2600 socket; both run the frob
 * core (core/frob.c) the rigs test, from SRAM, with no interrupts and no
 * division. USB is only for UF2 updates (BOOTSEL).
 *
 * The 800 side has PHI2: the byte for the current address is kept on the
 * data pins all the time, and a read only switches the outputs on while
 * PHI2 is high; side effects happen once PHI2 falls.
 *
 * The 2600 side has no clock, so an access is "the address held still for
 * VCS_SETTLE": that keeps skew on the ribbon from looking like accesses
 * (which would pop a port or fire a breakpoint). A write's byte is the last
 * sample taken from VCS_WRITE_AT on, before the address moves.
 */
#include "pico/stdlib.h"
#include "pico/multicore.h"
#include "hardware/clocks.h"
#include "hardware/gpio.h"
#include "hardware/vreg.h"
#include "hardware/structs/sio.h"

#include "frob.h"
#include "pins.h"

#define SYS_KHZ        200000u
#define CYC_PER_US     (SYS_KHZ / 1000u)
#define VCS_SETTLE     (40u * CYC_PER_US / 1000u)     /* 40 ns */
#define VCS_WRITE_AT   (450u * CYC_PER_US / 1000u)    /* 450 ns into the access */
#define VCS_POWER_DEB  (CYC_PER_US * 2000u)           /* 2 ms of VCC before "on" */
#define VCS_TICK       (CYC_PER_US * 2u)              /* idle work while the bus sits */

/* the M33's cycle counter, one per core */
#define DEMCR          (*(volatile uint32_t *)0xE000EDFCu)
#define DWT_CTRL       (*(volatile uint32_t *)0xE0001000u)
#define DWT_CYCCNT     (*(volatile uint32_t *)0xE0001004u)

extern const uint8_t frob_dbg_rom[FROB_ROM_SIZE];
extern const uint8_t frob_demo_image[FROB_IMG_SIZE];

static frob_shared_t sh;
static frob_a8_t a8;
static frob_vcs_t vcs;

static void cycle_counter_on(void)
{
    DEMCR |= 1u << 24;          /* TRCENA */
    DWT_CYCCNT = 0;
    DWT_CTRL |= 1u;             /* CYCCNTENA */
}

/* ---------------------------------------------------------------- 800 */

static void __not_in_flash_func(bus800)(void)
{
    frob_a8_t *a = &a8;
    uint32_t out = 0;           /* our data bits as last written */
    bool did_work = false;

    for (;;) {
        if (!did_work)
            frob_a8_poll(a);    /* one register byte; PHI2 is low here */
        did_work = false;

        /* follow the address until PHI2 rises; the data pins always hold
         * the byte for the address in the same sample */
        uint32_t g;
        do {
            g = sio_hw->gpio_in;
            uint32_t want = (uint32_t)frob_a8_fast(a, g & A8_ADDR) << A8_D0;
            sio_hw->gpio_togl = (want ^ out) & A8_DATA;
            out = want;
        } while (!(g & A8_PHI2_M));

        if (g & A8_S4_M) {      /* not our cycle */
            while (sio_hw->gpio_in & A8_PHI2_M)
                ;
            continue;
        }
        uint32_t off = g & A8_ADDR;
        if (g & A8_RW_M) {
            sio_hw->gpio_oe_set = A8_DATA;
            while (sio_hw->gpio_in & A8_PHI2_M)
                ;
            sio_hw->gpio_oe_clr = A8_DATA;
            frob_a8_after_read(a, off);
        } else {
            uint32_t last = g;
            for (;;) {
                uint32_t h = sio_hw->gpio_in;
                if (!(h & A8_PHI2_M))
                    break;
                last = h;
            }
            frob_a8_write(a, (uint16_t)(0x8000u | off), (uint8_t)(last >> A8_D0));
        }
        did_work = true;
    }
}

/* ---------------------------------------------------------------- 2600 */

static void __not_in_flash_func(bus2600)(void)
{
    frob_vcs_t *v = &vcs;
    uint32_t last = 0xFFFFFFFFu, t0 = 0, out = 0;
    uint32_t vcc_since = 0;
    bool powered = false, vcc_seen = false;
    int phase = 0;              /* 0 settling, 1 served, 2 sampling a write, 3 idle */
    bool want_cap = false;
    uint8_t sample = 0;

    cycle_counter_on();
    for (;;) {
        uint32_t h = sio_hw->gpio_hi_in;
        uint32_t now = DWT_CYCCNT;

        /* the 2600's power: never drive into an unpowered console */
        bool vcc = (h & HI_VCC) != 0;
        if (vcc != vcc_seen) {
            vcc_seen = vcc;
            vcc_since = now;
        }
        if (!vcc && powered) {
            sio_hw->gpio_oe_clr = VCS_DATA;
            powered = false;
            want_cap = false;
            frob_vcs_power(v, 0);
        } else if (vcc && !powered && now - vcc_since >= VCS_POWER_DEB) {
            powered = true;
            last = 0xFFFFFFFFu;
            frob_vcs_power(v, 1);
        }
        if (!powered) {
            sio_hw->gpio_hi_clr = HI_LED;
            frob_vcs_idle(v);
            continue;
        }

        uint32_t at = h & (HI_CE | HI_ADDR);
        if (at != last) {
            if (h & HI_CE)
                sio_hw->gpio_oe_clr = VCS_DATA;     /* A12 low: let go now */
            if (want_cap) {
                frob_vcs_data(v, sample);
                want_cap = false;
            }
            last = at;
            t0 = now;
            phase = 0;
            continue;
        }
        if (phase == 0) {
            if (now - t0 < VCS_SETTLE)
                continue;
            phase = 1;
            if (at & HI_CE)
                continue;                           /* not a cart access */
            int d = frob_vcs_access(v, (uint16_t)((at >> HI_SHIFT) & 0xFFFu));
            if (d >= 0) {
                uint32_t want = (uint32_t)d << VCS_D0;
                sio_hw->gpio_togl = (want ^ out) & VCS_DATA;
                out = want;
                sio_hw->gpio_oe_set = VCS_DATA;
            } else {
                sio_hw->gpio_oe_clr = VCS_DATA;     /* a write port */
                want_cap = v->capture != 0;
                if (want_cap) {
                    phase = 2;
                    sample = (uint8_t)(sio_hw->gpio_in >> VCS_D0);
                }
            }
            continue;
        }
        if (phase == 2) {       /* a write: no other work until it's in */
            if (now - t0 >= VCS_WRITE_AT)
                sample = (uint8_t)(sio_hw->gpio_in >> VCS_D0);
            continue;
        }
        /* Requests: right after an access is served (the next one is
         * ~400 ns away), and every VCS_TICK while the address sits still
         * (WSYNC, code in RAM). The ones that can start while the game
         * runs (STOP, RESET) are a few stores. */
        if (phase == 1 || now - t0 >= VCS_TICK) {
            frob_vcs_idle(v);
            if (sh.stopped)
                sio_hw->gpio_hi_clr = HI_LED;
            else
                sio_hw->gpio_hi_set = HI_LED;
            phase = 3;
            if (now - t0 >= VCS_TICK)
                t0 = now - VCS_SETTLE;  /* next tick in VCS_TICK */
        }
    }
}

static void core1_main(void)
{
    bus2600();
}

/* ---------------------------------------------------------------- boot */

static void pins_init(void)
{
    for (uint pin = 0; pin <= 47; pin++) {
        if (pin == 35)
            continue;           /* the spare test pad stays as it is */
        gpio_init(pin);
        gpio_set_input_hysteresis_enabled(pin, true);
        /* Inputs that float with a machine off get pull-downs: PHI2 then
         * reads low, so the 800 side never drives. The data buses get
         * none (the 2600's undriven bits must float as on a real cart);
         * GPIO33 has its divider, GPIO40-47 the '541 (pulled on the board). */
        bool pull = pin <= 12 || (pin >= 21 && pin <= 23) || pin == 32
                    || (pin >= 36 && pin <= 39);
        if (pull)
            gpio_pull_down(pin);
        else
            gpio_disable_pulls(pin);
    }
    for (uint pin = A8_D0; pin < A8_D0 + 8; pin++) {
        gpio_set_drive_strength(pin, GPIO_DRIVE_STRENGTH_8MA);
        gpio_set_slew_rate(pin, GPIO_SLEW_RATE_FAST);
    }
    for (uint pin = VCS_D0; pin < VCS_D0 + 8; pin++) {
        gpio_set_drive_strength(pin, GPIO_DRIVE_STRENGTH_8MA);
        gpio_set_slew_rate(pin, GPIO_SLEW_RATE_FAST);
    }
    gpio_set_dir(FROB_LED, GPIO_OUT);
    gpio_put(FROB_LED, 0);
}

int main(void)
{
    vreg_set_voltage(VREG_VOLTAGE_1_15);
    sleep_ms(2);
    set_sys_clock_khz(SYS_KHZ, true);

    pins_init();
    frob_shared_init(&sh);
    for (int i = 0; i < FROB_IMG_SIZE; i++)
        sh.image[i] = frob_demo_image[i];       /* what a fresh 2600 runs */
    frob_a8_init(&a8, &sh, frob_dbg_rom);
    frob_vcs_init(&vcs, &sh, frob_stub_image, &frob_stub_syms);

    multicore_launch_core1(core1_main);
    cycle_counter_on();
    bus800();
}
