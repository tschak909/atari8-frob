/* The RP2354B pin map (docs/design.md section 3). */
#ifndef FROB_PINS_H
#define FROB_PINS_H

/* the 800's right slot: one gpio_in word */
#define A8_A0       0u          /* A0-A12: GPIO0-12 */
#define A8_D0       13u         /* D0-D7: GPIO13-20 */
#define A8_S4       21u         /* /S4 */
#define A8_RW       22u         /* R/W (early) */
#define A8_PHI2     23u
#define A8_ADDR     0x1FFFu
#define A8_DATA     (0xFFu << A8_D0)
#define A8_S4_M     (1u << A8_S4)
#define A8_RW_M     (1u << A8_RW)
#define A8_PHI2_M   (1u << A8_PHI2)

/* the 2732 socket: data in gpio_in, the rest in gpio_hi_in */
#define VCS_D0      24u         /* D0-D7: GPIO24-31 */
#define VCS_DATA    (0xFFu << VCS_D0)
#define VCS_CE      32u         /* /CE (= not A12) */
#define VCS_VCC     33u         /* the 2600's +5 V through 10k/20k */
#define FROB_LED    34u
#define VCS_A0      36u         /* A0-A3: GPIO36-39; A4-A11: GPIO40-47 via '541 */
#define HI_CE       (1u << (VCS_CE - 32))
#define HI_VCC      (1u << (VCS_VCC - 32))
#define HI_LED      (1u << (FROB_LED - 32))
#define HI_ADDR     (0xFFFu << (VCS_A0 - 32))
#define HI_SHIFT    (VCS_A0 - 32)

#endif
