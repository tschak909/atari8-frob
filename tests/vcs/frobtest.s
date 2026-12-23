; frob test and demo image for the 2600 (the firmware's power-up image),
; assembled at $9000 as the 800 would:
; the 6507 has no A13-A15, so it runs as $1000.
;
; RAM $80 = $5A marker (set at reset), $81 = frame count,
; $82 = last byte from the 800 (game port), $83 = bytes received,
; $84 = calls of sub.
; Each frame it sends the frame count to the 800 through the port.

        .setcpu "6502"

VSYNC   = $00
VBLANK  = $01
WSYNC   = $02
COLUBK  = $09
TIM64T  = $296
INTIM   = $284

PORT_OUT  = $9FF0       ; STA: byte to the 800
PORT_IN   = $9FF1       ; LDA: byte from the 800
PORT_STAT = $9FF2       ; bit7: a byte from the 800 waits

        .segment "CODE"

reset:  sei
        cld
        ldx #$FF
        txs
        lda #0
clear:  sta $00,x       ; clears TIA and RAM ($FF down to $01), as games do
        dex
        bne clear
        lda #$5A
        sta $80

        .export frame
frame:  lda #2
        sta WSYNC
        sta VSYNC       ; 3 lines of VSYNC
        sta WSYNC
        sta WSYNC
        sta WSYNC
        lda #0
        sta VSYNC
        lda #43         ; 37 lines of VBLANK
        sta TIM64T

        inc $81
        lda $81
        sta PORT_OUT
        lda PORT_STAT
        bpl nobyte
        lda PORT_IN
        sta $82
        inc $83
nobyte:

vbwait: lda INTIM
        bne vbwait
        sta WSYNC
        lda #0
        sta VBLANK

        ldx #192        ; picture: rainbow bars, shifted by the last byte received
        .export kernel
kernel: txa
        eor $82
        sta COLUBK
        sta WSYNC
        dex
        bne kernel

        lda #2
        sta VBLANK
        ldx #30
over:   sta WSYNC
        dex
        bne over
        .export callsub
callsub:
        jsr sub
        jmp frame

        .export sub
sub:    inc $84         ; RAM $84 counts calls
        rts

        .segment "VECTORS"
        .word reset
        .word reset
        .word reset
