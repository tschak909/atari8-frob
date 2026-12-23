/* frob core: the logic both RP cores run, also built for the host rigs.
 *
 * The 800 side (core 0) answers the right slot; the 2600 side (core 1)
 * answers the 2732 socket. They share only frob_shared_t: each field has
 * one writer, and every FIFO index is a uint8_t that wraps by itself.
 * Nothing here divides, allocates or blocks. See docs/design.md.
 */
#ifndef FROB_H
#define FROB_H

#include <stdint.h>

#define FROB_MAGIC     0x424F5246u   /* "FROB" */
#define FROB_IMG_SIZE  0x1000
#define FROB_ROM_SIZE  0x2000        /* debugger image, $8000-$9FFF */
#define FROB_DRAM_BASE 0x1A00        /* debugger RAM at $9A00 */
#define FROB_DRAM_SIZE 0x05FA        /* $9A00-$9FF9 */
#define FROB_HDR_OFF   0x1FFA        /* header at $9FFA-$9FFF */

/* CTRL bits ($80F0 write) */
#define FROB_CTRL_DEBUG  0x01
#define FROB_CTRL_PORTS  0x02
#define FROB_CTRL_ARMED  0x04

/* STATUS bits ($80F0 read) */
#define FROB_ST_BUSY     0x80
#define FROB_ST_STOPPED  0x40
#define FROB_ST_POWER    0x20
#define FROB_ST_GOUT     0x10
#define FROB_ST_GINROOM  0x08

/* requests ($80F4) */
#define FROB_REQ_STOP    0x01
#define FROB_REQ_GO      0x02
#define FROB_REQ_RESET   0x03
#define FROB_REQ_PEEK    0x04
#define FROB_REQ_POKE    0x05
#define FROB_REQ_SETREG  0x06

/* info block (frob space $4000) */
#define FROB_INFO_A      0
#define FROB_INFO_X      1
#define FROB_INFO_Y      2
#define FROB_INFO_S      3
#define FROB_INFO_P      4
#define FROB_INFO_PCL    5
#define FROB_INFO_PCH    6
#define FROB_INFO_REASON 7
#define FROB_INFO_PEEK   8
#define FROB_INFO_THEADL 9
#define FROB_INFO_THEADH 10
#define FROB_INFO_STOPS  11
#define FROB_INFO_RAM    0x80

#define FROB_WHY_BP      1
#define FROB_WHY_BRK     2
#define FROB_WHY_STOP    3
#define FROB_WHY_STACK   4

/* breakpoint flags (frob space $1000) */
#define FROB_BP_USER     0x01
#define FROB_BP_ONCE     0x02

typedef struct {
    volatile uint8_t head;            /* producer's */
    volatile uint8_t tail;            /* consumer's */
    uint8_t buf[256];
} frob_fifo_t;

typedef struct frob_shared {
    uint32_t magic;
    uint8_t image[FROB_IMG_SIZE];     /* 800 side writes */
    uint8_t bp[FROB_IMG_SIZE];        /* 800 side writes; 2600 side clears ONCE */
    uint16_t trace[FROB_IMG_SIZE];    /* 2600 side */
    volatile uint16_t trace_head;     /* 2600 side */
    uint8_t info[256];                /* 2600 side, but SETREG via the request */
    frob_fifo_t gin;                  /* 800 -> 2600 game bytes */
    frob_fifo_t gout;                 /* 2600 -> 800 game bytes */
    volatile uint8_t ctrl;            /* 800 side */
    volatile uint16_t port_base;      /* 800 side, offset in the 4K */
    volatile uint8_t req_op;          /* 800 side */
    volatile uint8_t req_arg[3];      /* 800 side */
    volatile uint8_t req_seq;         /* 800 side bumps to post */
    volatile uint8_t done_seq;        /* 2600 side copies when done */
    volatile uint8_t stopped;         /* 2600 side */
    volatile uint8_t vcs_power;       /* platform (GPIO33, or the emulator) */
} frob_shared_t;

/* The 800 side answers reads from one of two 8K maps (offset = addr &
 * $1FFF), so a read is one lookup: the RP keeps that byte on its pins
 * and only switches the outputs on when PHI2 rises. Side effects happen
 * after the cycle (frob_a8_after_read). The register page ($F0-$FF) in
 * both maps holds what a read would return now; frob_a8_poll keeps it
 * current a little at a time. */
typedef struct frob_a8 {
    frob_shared_t *sh;
    const uint8_t *cur;               /* umap or dmap */
    uint8_t umap[FROB_ROM_SIZE];      /* user map: common, $FF, image */
    uint8_t dmap[FROB_ROM_SIZE];      /* debug map: debugger ROM + RAM */
    uint8_t arg[3];
    uint16_t ptr;                     /* frob space pointer */
    uint8_t hdr_armed;
    uint8_t poll_i;
} frob_a8_t;

/* monitor stub symbols, offsets in the 4K (stub2600/stub_syms.h) */
typedef struct frob_stub_syms {
    uint16_t out, cmd;
    uint16_t peek_op, poke_op, jump_op;
    uint16_t imm_a, imm_x, imm_y;
    uint16_t rti;
} frob_stub_syms_t;

enum { FROB_M_IMAGE, FROB_M_MONITOR, FROB_M_SLIDE, FROB_M_SLIDE_JMP };

typedef struct frob_uop {             /* one stub command in a request */
    uint8_t kind;                     /* 1 peek, 2 poke, 3 resume, 4 jump */
    uint8_t val;
    uint16_t addr;
} frob_uop_t;

typedef struct frob_vcs {
    frob_shared_t *sh;
    const uint8_t *stub;              /* FROB_IMG_SIZE bytes */
    frob_stub_syms_t sym;
    uint8_t mode;
    uint8_t capture;                  /* what the next data sample is for */
    uint16_t last;                    /* last cart offset seen */
    uint8_t seq;                      /* slide: sequential addresses seen */
    uint8_t slide_brk;                /* slide ends in BRK (stop), else JMP */
    uint16_t slide_at;                /* where the slide's JMP/BRK went */
    uint8_t force_mon;                /* next $FFE read enters the monitor */
    uint8_t bp_recent;                /* accesses left since a breakpoint BRK */
    uint8_t why;
    uint16_t skip;                    /* offset whose breakpoint skips once */
    uint8_t skip_live;
    uint8_t out_n;                    /* stub out bytes since entry */
    uint8_t p_dirty;
    uint16_t resume_pc;
    /* request in progress */
    uint8_t req_live;
    frob_uop_t uop[4];
    uint8_t uop_n, uop_i;
    uint8_t uop_sent;                 /* current uop's command bytes issued */
    uint8_t cmdq[2], cmdq_n, cmdq_i;
    uint16_t dyn_peek, dyn_poke, dyn_jump;
} frob_vcs_t;

extern const frob_stub_syms_t frob_stub_syms;    /* core/frob_stub.c */
extern const uint8_t frob_stub_image[FROB_IMG_SIZE];

void frob_shared_init(frob_shared_t *sh);

void frob_a8_init(frob_a8_t *a, frob_shared_t *sh, const uint8_t *rom);
uint8_t frob_a8_read(frob_a8_t *a, uint16_t addr);    /* addr $8000-$9FFF */
void frob_a8_write(frob_a8_t *a, uint16_t addr, uint8_t v);
uint8_t frob_a8_peek(const frob_a8_t *a, uint16_t addr); /* no side effects */
/* the RP's split of frob_a8_read: the byte, then what the read did */
static inline uint8_t frob_a8_fast(const frob_a8_t *a, uint32_t off) { return a->cur[off]; }
void frob_a8_after_read(frob_a8_t *a, uint32_t off);
/* refresh one register byte per call (STATUS, REQST, DATA, GOUT) */
void frob_a8_poll(frob_a8_t *a);
/* copy the shared image into the user map (another writer changed it) */
void frob_a8_sync_image(frob_a8_t *a);

void frob_vcs_init(frob_vcs_t *v, frob_shared_t *sh, const uint8_t *stub,
                   const frob_stub_syms_t *sym);
/* A new cart access (A12 high); off = A0-A11. Returns the byte to drive,
 * or -1 to leave the bus alone (a write port). */
int frob_vcs_access(frob_vcs_t *v, uint16_t off);
/* The data on the bus during the access just finished. */
void frob_vcs_data(frob_vcs_t *v, uint8_t data);
/* Background work between accesses (requests). */
void frob_vcs_idle(frob_vcs_t *v);
void frob_vcs_power(frob_vcs_t *v, int on);

#endif
