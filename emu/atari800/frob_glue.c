/* atari800 side of the frob rig: the 800's right slot answered by the
 * frob core's 800 half (atari8-frob core/frob.c), sharing its state with
 * the rig's Stella through POSIX shared memory (emu/frobshm.c).
 *
 * Environment:
 *   FROB_SHM   shared memory name; set it to put the frob in the slot
 *   FROB_ROM   the debugger image (8K, debugger/frobdbg.bin)
 *   FROB_KEYS  a key script for headless tests (see run_script below)
 *
 * The CPU reaches $8000-$9FFF through MEMORY_HwGetByte/PutByte; ANTIC
 * reads MEMORY_mem directly, so a copy of what the frob serves is kept
 * there and refreshed once a frame and on every CTRL write.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "atari.h"
#include "akey.h"
#include "antic.h"
#include "input.h"
#include "memory.h"
#include "screen.h"

#include "frob/frob.h"
#include "frob/frobshm.h"
#include "frob_glue.h"

int FROB_active;
static frob_a8_t a8;
static uint8_t rom[FROB_ROM_SIZE];
static int dirty;

void FROB_Map(void)
{
    if (!FROB_active)
        return;
    MEMORY_SetHARDWARE(0x8000, 0x9fff);
    for (int i = 0; i < 0x2000; i++)
        MEMORY_mem[0x8000 + i] = frob_a8_peek(&a8, (UWORD)(0x8000 + i));
    dirty = 0;
}

static long trace_left;

UBYTE FROB_GetByte(UWORD addr, int no_side_effects)
{
    if (no_side_effects)
        return frob_a8_peek(&a8, addr);
    UBYTE v = frob_a8_read(&a8, addr);
    if (trace_left > 0 && trace_left--)
        fprintf(stderr, "frob R %04X = %02X\n", addr, v);
    return v;
}

void FROB_PutByte(UWORD addr, UBYTE byte)
{
    if (trace_left > 0 && trace_left--)
        fprintf(stderr, "frob W %04X = %02X\n", addr, byte);
    frob_a8_write(&a8, addr, byte);
    if (addr == 0x80F0)
        FROB_Map();     /* the map may have changed under ANTIC */
    else
        dirty = 1;
}

/* ---------- headless test scripts ---------- */

static char *script;
static size_t script_pos;
static int hold_frames, gap_frames, wait_frames;
static int cur_key = AKEY_NONE;
static int consol_hold;
static long frame_no;

static int ascii_akey(int c)
{
    static const char digits[] = { 0x32, 0x1f, 0x1e, 0x1a, 0x18, 0x1d, 0x1b, 0x33, 0x35, 0x30 };
    static const char letters[] = {
        0x3f, 0x15, 0x12, 0x3a, 0x2a, 0x38, 0x3d, 0x39, 0x0d, 0x01, 0x05, 0x00, 0x25,
        0x23, 0x08, 0x0a, 0x2f, 0x28, 0x3e, 0x2d, 0x0b, 0x10, 0x2e, 0x16, 0x2b, 0x17 };
    if (c >= 'a' && c <= 'z') return letters[c - 'a'];
    if (c >= 'A' && c <= 'Z') return letters[c - 'A'];
    if (c >= '0' && c <= '9') return digits[c - '0'];
    switch (c) {
    case ' ': return 0x21;
    case ':': return 0x42;
    case '.': return 0x22;
    case ',': return 0x20;
    case '$': return 0x58;
    case '-': return 0x0e;
    case '/': return 0x26;
    case '?': return 0x66;
    case '=': return 0x0f;
    case '+': return 0x06;
    case '*': return 0x07;
    case '#': return 0x5a;
    }
    return AKEY_NONE;
}

/* The text of the screen the display list shows: first LMS, 24 x 40. */
static void dump_screen(const char *path)
{
    UWORD dl = ANTIC_dlist, scr = 0;
    for (int i = 0; i < 16; i++) {
        UBYTE ins = MEMORY_SafeGetByte((UWORD)(dl + i));
        if ((ins & 0x0f) >= 2 && (ins & 0x40)) {
            scr = (UWORD)(MEMORY_SafeGetByte((UWORD)(dl + i + 1)) |
                          (MEMORY_SafeGetByte((UWORD)(dl + i + 2)) << 8));
            break;
        }
    }
    FILE *f = fopen(path, "w");
    if (!f)
        return;
    for (int r = 0; r < 24; r++) {
        for (int c = 0; c < 40; c++) {
            UBYTE b = MEMORY_SafeGetByte((UWORD)(scr + r * 40 + c)) & 0x7f;
            int ch = b < 0x40 ? b + 0x20 : (b < 0x60 ? '.' : b);
            if (ch < 0x20 || ch > 0x7e)
                ch = '.';
            fputc(ch, f);
        }
        fputc('\n', f);
    }
    fclose(f);
}

/* Script tokens, separated by blanks:
 *   wait:N      wait N frames          "TEXT"  type it (no blanks inside;
 *   RET SPC BS ESC  one key                    use _ for a space)
 *   SELRESET    SELECT held + RESET    RESET   warm start
 *   text:FILE   dump the screen text   shot:FILE  PNG screenshot
 *   quit        leave atari800
 */
static void run_script(void)
{
    frame_no++;
    if (consol_hold > 0 && --consol_hold == 0)
        INPUT_key_consol = INPUT_CONSOL_NONE;
    if (hold_frames > 0) {
        INPUT_key_code = cur_key;
        if (--hold_frames == 0)
            gap_frames = 3;
        return;
    }
    if (gap_frames > 0) {
        gap_frames--;
        return;
    }
    if (wait_frames > 0) {
        wait_frames--;
        return;
    }
    static const char *typing;
    if (typing && *typing) {
        int c = *typing++ == '_' ? ' ' : typing[-1];
        cur_key = ascii_akey(c);
        hold_frames = 3;
        INPUT_key_code = cur_key;
        return;
    }
    while (script[script_pos] == ' ' || script[script_pos] == '\n' || script[script_pos] == '\t')
        script_pos++;
    if (!script[script_pos])
        return;
    char tok[256];
    size_t n = 0;
    while (script[script_pos] && script[script_pos] != ' ' && script[script_pos] != '\n'
           && n < sizeof tok - 1)
        tok[n++] = script[script_pos++];
    tok[n] = 0;
    if (!strncmp(tok, "wait:", 5)) {
        wait_frames = atoi(tok + 5);
    } else if (tok[0] == '"') {
        static char buf[256];
        snprintf(buf, sizeof buf, "%s", tok + 1);
        char *q = strchr(buf, '"');
        if (q)
            *q = 0;
        typing = buf;
    } else if (!strcmp(tok, "RET") || !strcmp(tok, "SPC") || !strcmp(tok, "BS") || !strcmp(tok, "ESC")) {
        cur_key = tok[0] == 'R' ? 0x0c : tok[0] == 'S' ? 0x21 : tok[0] == 'B' ? 0x34 : 0x1c;
        hold_frames = 3;
        INPUT_key_code = cur_key;
    } else if (!strcmp(tok, "SELRESET")) {
        INPUT_key_consol = INPUT_CONSOL_NONE & ~INPUT_CONSOL_SELECT;
        consol_hold = 40;
        INPUT_key_code = AKEY_WARMSTART;
        wait_frames = 2;
    } else if (!strcmp(tok, "RESET")) {
        INPUT_key_code = AKEY_WARMSTART;
        wait_frames = 2;
    } else if (!strncmp(tok, "text:", 5)) {
        dump_screen(tok + 5);
    } else if (!strncmp(tok, "shot:", 5)) {
        Screen_SaveScreenshot(tok + 5, FALSE);
    } else if (!strcmp(tok, "quit")) {
        INPUT_key_code = AKEY_EXIT;
    } else {
        fprintf(stderr, "frob: unknown script token %s\n", tok);
    }
}

void FROB_Frame(void)
{
    if (!FROB_active)
        return;
    frob_a8_sync_image(&a8);    /* frobctl may have written the image */
    if (MEMORY_attrib[0x8000] != MEMORY_HARDWARE || dirty || 1)
        FROB_Map();
    if (script)
        run_script();
}

int FROB_Initialise(void)
{
    const char *name = getenv("FROB_SHM");
    if (!name || !*name)
        return TRUE;
    frob_shared_t *sh = frobshm_attach(name);
    if (!sh)
        return FALSE;
    const char *rp = getenv("FROB_ROM");
    memset(rom, 0xff, sizeof rom);
    if (rp && *rp) {
        FILE *f = fopen(rp, "rb");
        if (!f || fread(rom, 1, sizeof rom, f) != sizeof rom) {
            fprintf(stderr, "frob: can't read an 8K debugger image from %s\n", rp);
            if (f)
                fclose(f);
            return FALSE;
        }
        fclose(f);
    }
    frob_a8_init(&a8, sh, rom);
    FROB_active = 1;
    const char *tr = getenv("FROB_TRACE");
    trace_left = tr ? atol(tr) : 0;
    const char *kp = getenv("FROB_KEYS");
    if (kp && *kp) {
        FILE *f = fopen(kp, "r");
        if (f) {
            fseek(f, 0, SEEK_END);
            long n = ftell(f);
            fseek(f, 0, SEEK_SET);
            script = calloc(1, (size_t)n + 1);
            if (script && fread(script, 1, (size_t)n, f) != (size_t)n)
                script[0] = 0;
            fclose(f);
        }
    }
    return TRUE;
}
