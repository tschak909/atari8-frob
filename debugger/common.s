; The page both maps share ($8000-$80DF). The OS calls init on every
; reset and run when no left cart runs; JSR $8003 enters from DOS (M) or
; BASIC (USR(32771)). Map switches happen only here.

        .setcpu "6502"
        .include "frob.inc"
        .import dbg_main, putc_y, rowlo, rowhi
        .export gotoxy, putc, space, prints, puthex, puthex16

zptr    = $F0
zsrc    = $F2
zinv    = $FC

        .segment "COMMON"

        jmp init                ; $8000
        jmp call                ; $8003
        jmp run                 ; $8006

; every reset: back to the user map; SELECT held enters the debugger
init:   lda PRAM_CTRL
        and #<~C_DEBUG
        sta CTRL
        ; With no left cart, $A000-$BFFF may be RAM the OS never tested (the
        ; test stopped at us): a 0 at $BFFC would pass for a left cart. The
        ; OS checks the left slot after this, so make that RAM say no.
        lda $BFFC
        eor #$FF
        sta $BFFC
        cmp $BFFC
        bne @rom                ; ROM: a real left cart
        lda #$FF
        sta $BFFC
@rom:
        lda CONSOL
        and #$02
        bne @out
        lda #1
        sta PRAM_FROM
        jsr enter
@out:   rts

call:   lda #0
        sta PRAM_FROM
enter:  lda PRAM_CTRL
        ora #C_DEBUG
        sta CTRL
        jsr dbg_main            ; in the debug map
        lda PRAM_CTRL
        and #<~C_DEBUG
        sta CTRL
        rts

; no left cart: DOS if a disk booted, else the debugger, then memo pad
run:    lda #0
        sta PRAM_FROM
        lda BOOT
        and #1
        beq @nodos
        jmp (DOSVEC)
@nodos: jsr enter
        jmp (DOSVEC)

; print helpers: here because the debug map's code area is full

; X = column, Y = row
gotoxy: clc
        txa
        adc rowlo,y
        sta zptr
        lda rowhi,y
        adc #0
        sta zptr+1
        rts

; A = ATASCII, printed at the cursor; keeps X and Y
putc:   sty putc_y
        cmp #$20
        bcc @ctl
        cmp #$60
        bcs @put
        sbc #$1F                ; C=0 here: A - $20
        jmp @put
@ctl:   ora #$40
@put:   ora zinv
        ldy #0
        sta (zptr),y
        inc zptr
        bne @r
        inc zptr+1
@r:     ldy putc_y
        rts

space:  lda #' '
        jmp putc

; print the zero-terminated string after the JSR
prints: pla
        sta zsrc
        pla
        sta zsrc+1
@l:     inc zsrc
        bne @g
        inc zsrc+1
@g:     ldy #0
        lda (zsrc),y
        beq @end
        jsr putc
        jmp @l
@end:   lda zsrc+1
        pha
        lda zsrc
        pha
        rts

puthex: pha
        lsr a
        lsr a
        lsr a
        lsr a
        jsr hexdig
        pla
        and #$0F
hexdig: cmp #10
        bcc @d
        adc #6
@d:     adc #'0'
        jmp putc

; A = high byte, X = low byte
puthex16:
        jsr puthex
        txa
        jmp puthex

        .segment "HEADER"       ; served at $9FFA-$9FFF while armed
        .word $8006             ; run
        .byte $00               ; a cartridge is present
        .byte $05               ; boot the disk, then run
        .word $8000             ; init
