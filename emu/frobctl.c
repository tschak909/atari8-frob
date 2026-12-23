/* frobctl: drive the frob's 800-side registers from the host, through
 * the same core the RP runs (frob_a8_read/write on $80F0-$80FF), with
 * the 2600 half running in the rig's Stella. For tests and bring-up.
 *
 *   frobctl 'load tests/vcs/frobtest.bin; ctrl 7; bp 9010; wait-stop; info'
 *
 * Commands (separated by ';' or newlines; numbers are hex):
 *   load FILE          write a 4K image through ADR/DATA
 *   ctrl N             write CTRL
 *   port N             game port base (offset in the 4K)
 *   bp ADDR [once]     set a breakpoint flag; clrbp ADDR clears it
 *   stop | go [PC] | reset | peek ADDR | poke ADDR VAL | setreg I VAL
 *   wait-stop [MS]     wait for the 2600 to stop (default 3000 ms)
 *   wait-run [MS]      wait for it to be running
 *   info               print the monitor info
 *   gout               print the game bytes waiting
 *   gin VAL            send a game byte
 *   sleep MS
 *   expect WHAT VAL    fail unless WHAT (a x y s p pc why peek stops
 *                      ram:ADDR gout-any status) equals VAL
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#include "frob.h"
#include "frobshm.h"

static frob_a8_t A;
static uint8_t rom[FROB_ROM_SIZE];
static int failures;

static void wr(uint8_t r, uint8_t v) { frob_a8_write(&A, 0x80F0 + r, v); }
static uint8_t rd(uint8_t r) { return frob_a8_read(&A, 0x80F0 + r); }

static void msleep(int ms)
{
    struct timespec ts = { ms / 1000, (ms % 1000) * 1000000L };
    nanosleep(&ts, NULL);
}

static void setptr(uint16_t p) { wr(1, p & 0xFF); wr(2, p >> 8); }

static uint8_t info(uint8_t i) { setptr(0x4000 + i); return rd(3); }

static int request(uint8_t op, uint8_t a0, uint8_t a1, uint8_t a2)
{
    for (int i = 0; i < 300 && (rd(0) & FROB_ST_BUSY); i++)
        msleep(10);
    wr(5, a0); wr(6, a1); wr(7, a2);
    wr(4, op);
    for (int i = 0; i < 300; i++) {
        if (!(rd(0) & FROB_ST_BUSY))
            return 0;
        msleep(10);
    }
    fprintf(stderr, "frobctl: request %02X timed out\n", op);
    failures++;
    return -1;
}

static int wait_status(uint8_t mask, uint8_t want, int ms)
{
    for (int t = 0; t < ms; t += 5) {
        if ((rd(0) & mask) == want)
            return 0;
        msleep(5);
    }
    fprintf(stderr, "frobctl: status %02X never matched %02X/%02X\n", rd(0), want, mask);
    failures++;
    return -1;
}

static unsigned hex(const char *s) { return s ? (unsigned)strtoul(s, NULL, 16) : 0; }

static unsigned what(const char *w)
{
    if (!strcmp(w, "a")) return info(FROB_INFO_A);
    if (!strcmp(w, "x")) return info(FROB_INFO_X);
    if (!strcmp(w, "y")) return info(FROB_INFO_Y);
    if (!strcmp(w, "s")) return info(FROB_INFO_S);
    if (!strcmp(w, "p")) return info(FROB_INFO_P);
    if (!strcmp(w, "pc")) return info(FROB_INFO_PCL) | info(FROB_INFO_PCH) << 8;
    if (!strcmp(w, "why")) return info(FROB_INFO_REASON);
    if (!strcmp(w, "peek")) return info(FROB_INFO_PEEK);
    if (!strcmp(w, "stops")) return info(FROB_INFO_STOPS);
    if (!strcmp(w, "status")) return rd(0);
    if (!strcmp(w, "gout-any")) return (rd(0) & FROB_ST_GOUT) ? 1 : 0;
    if (!strncmp(w, "ram:", 4)) return info((uint8_t)(0x80 | hex(w + 4)));
    if (!strncmp(w, "img:", 4)) { setptr(hex(w + 4) & 0xFFF); return rd(3); }
    fprintf(stderr, "frobctl: unknown %s\n", w);
    failures++;
    return 0xFFFFFFFF;
}

static void run(char *line)
{
    char *argv[8];
    int argc = 0;
    for (char *t = strtok(line, " \t"); t && argc < 8; t = strtok(NULL, " \t"))
        argv[argc++] = t;
    if (!argc || argv[0][0] == '#')
        return;
    const char *c = argv[0];
    if (!strcmp(c, "load")) {
        FILE *f = fopen(argv[1], "rb");
        uint8_t img[4096];
        if (!f || fread(img, 1, 4096, f) != 4096) {
            fprintf(stderr, "frobctl: can't read a 4K image from %s\n", argv[1]);
            failures++;
            if (f) fclose(f);
            return;
        }
        fclose(f);
        setptr(0);
        for (int i = 0; i < 4096; i++)
            wr(3, img[i]);
    } else if (!strcmp(c, "ctrl")) {
        wr(0, (uint8_t)hex(argv[1]));
    } else if (!strcmp(c, "port")) {
        unsigned p = hex(argv[1]);
        wr(9, p & 0xFF); wr(10, (p >> 8) & 0x0F);
    } else if (!strcmp(c, "bp") || !strcmp(c, "clrbp")) {
        setptr(0x1000 + (hex(argv[1]) & 0xFFF));
        wr(3, !strcmp(c, "clrbp") ? 0 : (argc > 2 ? FROB_BP_ONCE : FROB_BP_USER));
    } else if (!strcmp(c, "stop")) {
        request(FROB_REQ_STOP, 0, 0, 0);
    } else if (!strcmp(c, "go")) {
        unsigned pc = hex(argv[1]);
        request(FROB_REQ_GO, pc & 0xFF, pc >> 8, argc > 1);
    } else if (!strcmp(c, "reset")) {
        request(FROB_REQ_RESET, 0, 0, 0);
    } else if (!strcmp(c, "peek")) {
        unsigned a = hex(argv[1]);
        request(FROB_REQ_PEEK, a & 0xFF, a >> 8, 0);
        printf("peek %04X = %02X\n", a, info(FROB_INFO_PEEK));
    } else if (!strcmp(c, "poke")) {
        unsigned a = hex(argv[1]);
        request(FROB_REQ_POKE, a & 0xFF, a >> 8, (uint8_t)hex(argv[2]));
    } else if (!strcmp(c, "setreg")) {
        request(FROB_REQ_SETREG, (uint8_t)hex(argv[1]), (uint8_t)hex(argv[2]), 0);
    } else if (!strcmp(c, "wait-stop")) {
        wait_status(FROB_ST_STOPPED, FROB_ST_STOPPED, argc > 1 ? atoi(argv[1]) : 3000);
    } else if (!strcmp(c, "wait-run")) {
        wait_status(FROB_ST_STOPPED, 0, argc > 1 ? atoi(argv[1]) : 3000);
    } else if (!strcmp(c, "info")) {
        printf("A=%02X X=%02X Y=%02X S=%02X P=%02X PC=%04X why=%u stops=%u status=%02X\n",
               info(0), info(1), info(2), info(3), info(4), what("pc"),
               info(FROB_INFO_REASON), info(FROB_INFO_STOPS), rd(0));
        printf("RAM:");
        for (int i = 0; i < 16; i++)
            printf(" %02X", info((uint8_t)(0x80 + i)));
        printf("\n");
    } else if (!strcmp(c, "gout")) {
        printf("gout:");
        for (int i = 0; i < 300 && (rd(0) & FROB_ST_GOUT); i++)
            printf(" %02X", rd(8));
        printf("\n");
    } else if (!strcmp(c, "gin")) {
        wr(8, (uint8_t)hex(argv[1]));
    } else if (!strcmp(c, "sleep")) {
        msleep(atoi(argv[1]));
    } else if (!strcmp(c, "expect")) {
        unsigned got = what(argv[1]), want = hex(argv[2]);
        if (got != want) {
            fprintf(stderr, "FAIL expect %s: got %X, want %X\n", argv[1], got, want);
            failures++;
        } else {
            printf("ok %s = %X\n", argv[1], got);
        }
    } else {
        fprintf(stderr, "frobctl: unknown command %s\n", c);
        failures++;
    }
}

int main(int argc, char **argv)
{
    frob_shared_t *sh = frobshm_attach(NULL);
    if (!sh)
        return 2;
    frob_a8_init(&A, sh, rom);
    for (int i = 1; i < argc; i++) {
        char *save = NULL;
        for (char *l = strtok_r(argv[i], ";\n", &save); l; l = strtok_r(NULL, ";\n", &save)) {
            char buf[256];
            snprintf(buf, sizeof buf, "%s", l);
            run(buf);
        }
    }
    if (failures)
        fprintf(stderr, "frobctl: %d failure(s)\n", failures);
    return failures ? 1 : 0;
}
