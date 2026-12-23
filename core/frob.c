/* frob core, see frob.h and docs/design.md. */
#include "frob.h"
#include <string.h>

#define BARRIER() __sync_synchronize()

enum { CAP_NONE, CAP_GAME, CAP_STUB };

#define DUMP_LEN 132    /* A X Y S + RAM $80-$FF */

/* ---------- FIFOs: uint8_t indices wrap on their own ---------- */

static int fifo_push(frob_fifo_t *f, uint8_t v)
{
    uint8_t h = f->head;
    if ((uint8_t)(h + 1) == f->tail)
        return 0;
    f->buf[h] = v;
    BARRIER();
    f->head = (uint8_t)(h + 1);
    return 1;
}

static int fifo_pop(frob_fifo_t *f)
{
    uint8_t t = f->tail;
    if (t == f->head)
        return -1;
    uint8_t v = f->buf[t];
    BARRIER();
    f->tail = (uint8_t)(t + 1);
    return v;
}

static int fifo_has(const frob_fifo_t *f) { return f->head != f->tail; }
static int fifo_room(const frob_fifo_t *f) { return (uint8_t)(f->head + 1) != f->tail; }

void frob_shared_init(frob_shared_t *sh)
{
    memset(sh, 0, sizeof *sh);
    memset(sh->image, 0xFF, sizeof sh->image);
    sh->port_base = 0xFF0;
    sh->magic = FROB_MAGIC;
}

/* ---------- the 800 side ---------- */

static void reg_set(frob_a8_t *a, uint8_t r, uint8_t v)
{
    a->umap[0xF0 + r] = v;
    a->dmap[0xF0 + r] = v;
}

/* the user map's $9FFA-$9FFF: our header while armed, else the vectors */
static void hdr_apply(frob_a8_t *a)
{
    for (int i = 0; i < 6; i++)
        a->umap[FROB_HDR_OFF + i] = a->hdr_armed ? a->dmap[FROB_HDR_OFF + i]
                                                 : a->sh->image[0xFFA + i];
}

static uint8_t space_read(const frob_a8_t *a, uint16_t p)
{
    const frob_shared_t *sh = a->sh;
    if (p < 0x1000)
        return sh->image[p];
    if (p < 0x2000)
        return sh->bp[p & 0xFFF];
    if (p < 0x4000) {
        uint16_t w = sh->trace[(p >> 1) & 0xFFF];
        return (p & 1) ? (uint8_t)(w >> 8) : (uint8_t)w;
    }
    if (p < 0x4100) {
        uint8_t r = (uint8_t)p;
        if (r == FROB_INFO_THEADL)
            return (uint8_t)sh->trace_head;
        if (r == FROB_INFO_THEADH)
            return (uint8_t)(sh->trace_head >> 8);
        return sh->info[r];
    }
    return 0xFF;
}

static void image_put(frob_a8_t *a, uint16_t i, uint8_t v)
{
    a->sh->image[i] = v;
    if (i < 0xFFA || !a->hdr_armed)
        a->umap[0x1000 + i] = v;
}

static void space_write(frob_a8_t *a, uint16_t p, uint8_t v)
{
    if (p < 0x1000)
        image_put(a, p, v);
    else if (p < 0x2000)
        a->sh->bp[p & 0xFFF] = v;
}

static uint8_t status(const frob_shared_t *sh)
{
    uint8_t s = 0;
    if (sh->req_seq != sh->done_seq) s |= FROB_ST_BUSY;
    if (sh->stopped) s |= FROB_ST_STOPPED;
    if (sh->vcs_power) s |= FROB_ST_POWER;
    if (fifo_has(&sh->gout)) s |= FROB_ST_GOUT;
    if (fifo_room(&sh->gin)) s |= FROB_ST_GINROOM;
    return s;
}

static void refresh(frob_a8_t *a, uint8_t r)
{
    const frob_shared_t *sh = a->sh;
    switch (r) {
    case 0x0: reg_set(a, 0, status(sh)); break;
    case 0x3: reg_set(a, 3, space_read(a, a->ptr)); break;
    case 0x4: reg_set(a, 4, sh->req_seq != sh->done_seq ? sh->req_op : 0); break;
    case 0x8: reg_set(a, 8, fifo_has(&sh->gout) ? sh->gout.buf[sh->gout.tail] : 0); break;
    default: break;
    }
}

void frob_a8_poll(frob_a8_t *a)
{
    static const uint8_t live[4] = { 0x0, 0x4, 0x3, 0x8 };
    refresh(a, live[a->poll_i++ & 3]);
}

void frob_a8_init(frob_a8_t *a, frob_shared_t *sh, const uint8_t *rom)
{
    memset(a, 0, sizeof *a);
    a->sh = sh;
    memcpy(a->dmap, rom, FROB_ROM_SIZE);
    memset(a->dmap + 0xE0, 0, 0x20);            /* PRAM; registers below */
    memset(a->dmap + FROB_DRAM_BASE, 0, FROB_DRAM_SIZE);
    memcpy(a->umap, a->dmap, 0x100);            /* the common page */
    memset(a->umap + 0x100, 0xFF, 0xF00);
    memcpy(a->umap + 0x1000, sh->image, 0x1000);
    for (uint8_t r = 0; r < 16; r++)
        reg_set(a, r, 0xFF);
    reg_set(a, 0xC, 'F'); reg_set(a, 0xD, 'R'); reg_set(a, 0xE, 'O'); reg_set(a, 0xF, 'B');
    for (uint8_t r = 0; r < 16; r++)
        refresh(a, r);
    a->hdr_armed = 1;                           /* power-up */
    hdr_apply(a);
    a->cur = (sh->ctrl & FROB_CTRL_DEBUG) ? a->dmap : a->umap;
}

void frob_a8_sync_image(frob_a8_t *a)
{
    memcpy(a->umap + 0x1000, a->sh->image, 0xFFA);
    hdr_apply(a);
}

static void reg_write(frob_a8_t *a, uint8_t r, uint8_t v)
{
    frob_shared_t *sh = a->sh;
    switch (r) {
    case 0x0:
        sh->ctrl = v;
        a->cur = (v & FROB_CTRL_DEBUG) ? a->dmap : a->umap;
        break;
    case 0x1: a->ptr = (uint16_t)((a->ptr & 0xFF00) | v); refresh(a, 3); break;
    case 0x2: a->ptr = (uint16_t)((a->ptr & 0x00FF) | (v << 8)); refresh(a, 3); break;
    case 0x3: space_write(a, a->ptr, v); a->ptr++; refresh(a, 3); break;
    case 0x4:
        if (sh->req_seq != sh->done_seq)
            break;              /* one at a time */
        sh->req_arg[0] = a->arg[0];
        sh->req_arg[1] = a->arg[1];
        sh->req_arg[2] = a->arg[2];
        sh->req_op = v;
        BARRIER();
        sh->req_seq = (uint8_t)(sh->req_seq + 1);
        refresh(a, 4);
        refresh(a, 0);
        break;
    case 0x5: a->arg[0] = v; break;
    case 0x6: a->arg[1] = v; break;
    case 0x7: a->arg[2] = v; break;
    case 0x8: fifo_push(&sh->gin, v); refresh(a, 0); break;
    case 0x9: sh->port_base = (uint16_t)((sh->port_base & 0xF00) | v); break;
    case 0xA: sh->port_base = (uint16_t)((sh->port_base & 0x0FF) | ((v & 0x0F) << 8)); break;
    default: break;
    }
}

void frob_a8_after_read(frob_a8_t *a, uint32_t off)
{
    if (off < 0x100) {
        if (off == 0xF3) {
            a->ptr++;
            refresh(a, 3);
        } else if (off == 0xF8) {
            fifo_pop(&a->sh->gout);
            refresh(a, 8);
            refresh(a, 0);
        }
        return;
    }
    if (a->hdr_armed && a->cur == a->umap && off >= 0x1000 && off < FROB_HDR_OFF) {
        a->hdr_armed = 0;
        hdr_apply(a);
    }
}

uint8_t frob_a8_read(frob_a8_t *a, uint16_t addr)
{
    uint32_t off = addr & 0x1FFFu;
    if (off >= 0xF0 && off < 0x100)
        refresh(a, (uint8_t)(off & 15));        /* the RP polls these all the time */
    uint8_t v = frob_a8_fast(a, off);
    frob_a8_after_read(a, off);
    return v;
}

uint8_t frob_a8_peek(const frob_a8_t *a, uint16_t addr)
{
    return frob_a8_fast(a, addr & 0x1FFFu);
}

void frob_a8_write(frob_a8_t *a, uint16_t addr, uint8_t v)
{
    uint16_t off = addr & 0x1FFF;
    if (off < 0x100) {
        if (off < 0xE0) {
            if (!a->hdr_armed) {        /* the OS memory test, every reset */
                a->hdr_armed = 1;
                hdr_apply(a);
            }
        } else if (off < 0xF0) {
            a->umap[off] = v;
            a->dmap[off] = v;
        } else {
            reg_write(a, off & 15, v);
        }
        return;
    }
    if (a->cur == a->dmap) {
        if (off >= FROB_DRAM_BASE && off < FROB_HDR_OFF)
            a->dmap[off] = v;
        return;
    }
    if (off < 0x1000)
        return;
    if (off < FROB_HDR_OFF && a->hdr_armed) {
        a->hdr_armed = 0;
        hdr_apply(a);
    }
    image_put(a, off & 0xFFF, v);
}

/* ---------- the 2600 side ---------- */

void frob_vcs_init(frob_vcs_t *v, frob_shared_t *sh, const uint8_t *stub,
                   const frob_stub_syms_t *sym)
{
    memset(v, 0, sizeof *v);
    v->sh = sh;
    v->stub = stub;
    v->sym = *sym;
    v->mode = FROB_M_IMAGE;
    v->last = 0xFFFF;
}

static void finish(frob_vcs_t *v)
{
    v->req_live = 0;
    v->uop_n = v->uop_i = 0;
    v->uop_sent = 0;
    BARRIER();
    v->sh->done_seq = v->sh->req_seq;
}

static void enter_monitor(frob_vcs_t *v)
{
    v->mode = FROB_M_MONITOR;
    if (v->force_mon)
        v->why = FROB_WHY_STOP;
    else
        v->why = v->bp_recent ? FROB_WHY_BP : FROB_WHY_BRK;
    v->force_mon = 0;
    v->bp_recent = 0;
    v->out_n = 0;
    v->p_dirty = 0;
    v->cmdq_n = v->cmdq_i = 0;
    v->uop_sent = 0;
}

static void leave_monitor(frob_vcs_t *v)
{
    v->mode = FROB_M_IMAGE;
    v->sh->stopped = 0;
    v->cmdq_n = v->cmdq_i = 0;
}

/* RIOT RAM: A12=0, A9=0, A7=1 */
static int ram_index(uint16_t addr)
{
    return (addr & 0x1280) == 0x0080 ? (int)(addr & 0xFF) | 0x80 : -1;
}

static void dump_done(frob_vcs_t *v)
{
    uint8_t *info = v->sh->info;
    uint8_t s = info[FROB_INFO_S];
    uint8_t i1 = (uint8_t)(s + 1), i2 = (uint8_t)(s + 2), i3 = (uint8_t)(s + 3);
    if (i1 < 0x80 || i2 < 0x80 || i3 < 0x80) {
        v->why = FROB_WHY_STACK;
        info[FROB_INFO_P] = info[FROB_INFO_PCL] = info[FROB_INFO_PCH] = 0;
        v->resume_pc = 0;
    } else {
        uint16_t pc = (uint16_t)(info[i2] | (info[i3] << 8));
        pc = (uint16_t)(pc - 2);      /* BRK pushed its address + 2 */
        info[FROB_INFO_P] = info[i1];
        info[FROB_INFO_PCL] = (uint8_t)pc;
        info[FROB_INFO_PCH] = (uint8_t)(pc >> 8);
        v->resume_pc = v->why == FROB_WHY_BRK ? (uint16_t)(pc + 2) : pc;
    }
    info[FROB_INFO_REASON] = v->why;
    info[FROB_INFO_STOPS]++;
    BARRIER();
    v->sh->stopped = 1;
    if (v->req_live && v->sh->req_op == FROB_REQ_STOP)
        finish(v);
}

static void uop_ack(frob_vcs_t *v, uint8_t d)
{
    if (!v->req_live || !v->uop_sent || v->uop_i >= v->uop_n)
        return;
    frob_uop_t *u = &v->uop[v->uop_i];
    if (u->kind == 1) {
        v->sh->info[FROB_INFO_PEEK] = d;
    } else if (u->kind == 2) {
        int r = ram_index(u->addr);
        if (r >= 0)
            v->sh->info[r] = u->val;
    } else {
        return;                 /* resume/jump end at the exit */
    }
    v->uop_i++;
    v->uop_sent = 0;
    if (v->uop_i >= v->uop_n)
        finish(v);
}

static void stub_out(frob_vcs_t *v, uint8_t d)
{
    if (v->out_n < DUMP_LEN) {
        uint8_t n = v->out_n++;
        if (n < 4)
            v->sh->info[n] = d;
        else
            v->sh->info[0x80 + (n - 4)] = d;
        if (v->out_n == DUMP_LEN)
            dump_done(v);
        return;
    }
    uop_ack(v, d);
}

static int monitor_access(frob_vcs_t *v, uint16_t off)
{
    const frob_stub_syms_t *s = &v->sym;
    const uint8_t *info = v->sh->info;
    if (off == s->out) {
        v->capture = CAP_STUB;
        return -1;
    }
    if (off == s->cmd)
        return v->cmdq_i < v->cmdq_n ? v->cmdq[v->cmdq_i++] : 0;
    if (off == s->peek_op)     return (uint8_t)v->dyn_peek;
    if (off == s->peek_op + 1) return (uint8_t)(v->dyn_peek >> 8);
    if (off == s->poke_op)     return (uint8_t)v->dyn_poke;
    if (off == s->poke_op + 1) return (uint8_t)(v->dyn_poke >> 8);
    if (off == s->imm_a)       return info[FROB_INFO_A];
    if (off == s->imm_x)       return info[FROB_INFO_X];
    if (off == s->imm_y)       return info[FROB_INFO_Y];
    if (off == s->jump_op)     return (uint8_t)v->dyn_jump;
    if (off == s->jump_op + 1) {
        leave_monitor(v);
        v->skip_live = 0;
        if (v->req_live)
            finish(v);
        return (uint8_t)(v->dyn_jump >> 8);
    }
    if (off == s->rti + 1) {    /* RTI's dummy read: the next fetch is the game's */
        leave_monitor(v);
        v->skip = v->resume_pc & 0xFFF;
        v->skip_live = 1;
        if (v->req_live)
            finish(v);
    }
    return v->stub[off];
}

static int port_access(frob_vcs_t *v, uint16_t d)
{
    frob_shared_t *sh = v->sh;
    if (d == 0) {
        v->capture = CAP_GAME;
        return -1;
    }
    if (d == 1) {
        int b = fifo_pop(&sh->gin);
        return b < 0 ? 0 : b;
    }
    return (fifo_has(&sh->gin) ? 0x80 : 0) | (fifo_room(&sh->gout) ? 0x40 : 0);
}

int frob_vcs_access(frob_vcs_t *v, uint16_t off)
{
    frob_shared_t *sh = v->sh;
    off &= 0xFFF;
    uint16_t prev = v->last;
    v->last = off;
    v->capture = CAP_NONE;

    switch (v->mode) {
    case FROB_M_IMAGE: {
        uint16_t h = sh->trace_head;
        sh->trace[h & 0xFFF] = (uint16_t)(0x1000 | off);
        sh->trace_head = (uint16_t)(h + 1);
        if (v->bp_recent)
            v->bp_recent--;
        if (off == 0xFFE && (v->force_mon || (sh->ctrl & FROB_CTRL_ARMED))) {
            enter_monitor(v);
            return v->stub[off];
        }
        if (v->skip_live) {
            v->skip_live = 0;
            if (off == v->skip)
                return sh->image[off];
        }
        if (sh->ctrl & FROB_CTRL_PORTS) {
            uint16_t d = (uint16_t)(off - sh->port_base);
            if (d < 3)
                return port_access(v, d);
        }
        uint8_t f = sh->bp[off];
        if (f && (sh->ctrl & FROB_CTRL_ARMED)) {
            if (f & FROB_BP_ONCE)
                sh->bp[off] = (uint8_t)(f & ~FROB_BP_ONCE);
            v->bp_recent = 3;
            return 0x00;        /* BRK */
        }
        return sh->image[off];
    }
    case FROB_M_MONITOR:
        return monitor_access(v, off);
    case FROB_M_SLIDE:
        if (v->slide_brk && v->seq >= 4) {
            /* BRK served: wait for its vector read */
            if (off == 0xFFE) {
                v->force_mon = 1;
                enter_monitor(v);
                return v->stub[off];
            }
            return 0xD8;
        }
        if (off == ((prev + 1) & 0xFFF)) {
            if (v->seq < 255)
                v->seq++;
        } else {
            v->seq = 0;
        }
        if (v->seq >= 4) {
            if (v->slide_brk)
                return 0x00;    /* BRK, then the vector read above */
            v->mode = FROB_M_SLIDE_JMP;
            v->slide_at = off;
            return 0x4C;        /* JMP (reset vector) */
        }
        return 0xD8;            /* CLD */
    case FROB_M_SLIDE_JMP:
        if (off == ((v->slide_at + 1) & 0xFFF))
            return sh->image[0xFFC];
        if (off == ((v->slide_at + 2) & 0xFFF)) {
            v->mode = FROB_M_IMAGE;
            if (v->req_live)
                finish(v);
            return sh->image[0xFFD];
        }
        v->mode = FROB_M_SLIDE;  /* lost it: slide again */
        v->seq = 0;
        return 0xD8;
    }
    return -1;
}

void frob_vcs_data(frob_vcs_t *v, uint8_t data)
{
    uint8_t c = v->capture;
    v->capture = CAP_NONE;
    if (c == CAP_GAME)
        fifo_push(&v->sh->gout, data);
    else if (c == CAP_STUB)
        stub_out(v, data);
}

static void add_uop(frob_vcs_t *v, uint8_t kind, uint16_t addr, uint8_t val)
{
    frob_uop_t *u = &v->uop[v->uop_n++];
    u->kind = kind;
    u->addr = addr;
    u->val = val;
}

static void start_request(frob_vcs_t *v)
{
    frob_shared_t *sh = v->sh;
    uint8_t op = sh->req_op;
    uint8_t a0 = sh->req_arg[0], a1 = sh->req_arg[1], a2 = sh->req_arg[2];
    v->req_live = 1;
    v->uop_n = v->uop_i = 0;
    v->uop_sent = 0;

    switch (op) {
    case FROB_REQ_STOP:
        if (sh->stopped) {
            finish(v);
        } else if (v->mode == FROB_M_IMAGE) {
            v->mode = FROB_M_SLIDE;
            v->slide_brk = 1;
            v->seq = 0;
        }
        return;                 /* else a slide is already running */
    case FROB_REQ_GO: {
        if (!sh->stopped || v->why == FROB_WHY_STACK) {
            finish(v);
            return;
        }
        uint16_t pc = a2 ? (uint16_t)(a0 | (a1 << 8)) : v->resume_pc;
        uint8_t s = sh->info[FROB_INFO_S];
        add_uop(v, 2, (uint8_t)(s + 2), (uint8_t)pc);
        add_uop(v, 2, (uint8_t)(s + 3), (uint8_t)(pc >> 8));
        if (v->p_dirty)
            add_uop(v, 2, (uint8_t)(s + 1), sh->info[FROB_INFO_P]);
        add_uop(v, 3, 0, 0);
        v->resume_pc = pc;
        return;
    }
    case FROB_REQ_RESET:
        if (sh->stopped) {
            add_uop(v, 4, (uint16_t)(sh->image[0xFFC] | (sh->image[0xFFD] << 8)), 0);
        } else if (v->mode == FROB_M_IMAGE) {
            v->mode = FROB_M_SLIDE;
            v->slide_brk = 0;
            v->seq = 0;
        } else {
            finish(v);
        }
        return;
    case FROB_REQ_PEEK:
        if (sh->stopped)
            add_uop(v, 1, (uint16_t)(a0 | (a1 << 8)), 0);
        else
            finish(v);
        return;
    case FROB_REQ_POKE:
        if (sh->stopped)
            add_uop(v, 2, (uint16_t)(a0 | (a1 << 8)), a2);
        else
            finish(v);
        return;
    case FROB_REQ_SETREG:
        if (a0 <= 2 || a0 == 4) {
            sh->info[a0] = a1;
            if (a0 == 4)
                v->p_dirty = 1;
        }
        finish(v);
        return;
    default:
        finish(v);
        return;
    }
}

static void issue_uop(frob_vcs_t *v)
{
    frob_uop_t *u = &v->uop[v->uop_i];
    switch (u->kind) {
    case 1: v->dyn_peek = u->addr; v->cmdq[0] = 1; v->cmdq_n = 1; break;
    case 2: v->dyn_poke = u->addr; v->cmdq[0] = 2; v->cmdq[1] = u->val; v->cmdq_n = 2; break;
    case 3: v->cmdq[0] = 3; v->cmdq_n = 1; break;
    case 4: v->dyn_jump = u->addr; v->cmdq[0] = 4; v->cmdq_n = 1; break;
    }
    v->cmdq_i = 0;
    v->uop_sent = 1;
}

void frob_vcs_idle(frob_vcs_t *v)
{
    frob_shared_t *sh = v->sh;
    if (!v->req_live) {
        if (sh->req_seq == sh->done_seq)
            return;
        start_request(v);
    }
    if (v->req_live && v->mode == FROB_M_MONITOR && v->out_n >= DUMP_LEN
        && !v->uop_sent && v->uop_i < v->uop_n)
        issue_uop(v);
}

void frob_vcs_power(frob_vcs_t *v, int on)
{
    frob_shared_t *sh = v->sh;
    if (!on) {
        v->mode = FROB_M_IMAGE;
        v->force_mon = 0;
        v->skip_live = 0;
        v->bp_recent = 0;
        v->capture = CAP_NONE;
        sh->stopped = 0;
        if (v->req_live || sh->req_seq != sh->done_seq)
            finish(v);
    }
    sh->vcs_power = (uint8_t)(on != 0);
}
