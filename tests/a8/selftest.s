; frob self-test for the Atari 800: one pass over everything the board
; does, for its first power-up. Run it from DOS (DUP's L, or as
; AUTORUN.SYS). It replaces the 2600 image with the demo image.
;
; Prints one line per check, then ALL PASSED or the number that failed,
; then waits for a key.

        .setcpu "6502"
        .include "../../debugger/frob.inc"
        .macpack longbranch

RTCLOK  = $14           ; frame counter, low byte at $14
ICPTL   = $0346
CIOV_   = CIOV
CONSOLE = $00           ; IOCB 0: E:

ptr     = $CB           ; zero page the OS and DOS leave alone
cnt     = $CD
tmp     = $CE
fails   = $CF

        .segment "CODE"

start:  lda #0
        sta fails
        jsr print
        .byte $7D, "FROB SELF-TEST", $9B, 0

; ---------------------------------------------------------------- slot
        jsr label
        .byte "SLOT ANSWERS (FROB ID)   ", 0
        lda $80FC
        cmp #'F'
        bne @idf
        lda $80FD
        cmp #'R'
        bne @idf
        lda $80FE
        cmp #'O'
        bne @idf
        lda $80FF
        cmp #'B'
        bne @idf
        jsr pass
        jmp image
@idf:   jsr fail
        jsr print
        .byte "NO FROB IN THE RIGHT SLOT", $9B, 0
        jmp done

; ---------------------------------------------------------------- image
; through $9800 (the window) back through DATA, and the other way
image:  lda PRAM_CTRL
        and #<~C_DEBUG
        sta CTRL
        jsr label
        .byte "IMAGE WINDOW <-> DATA    ", 0
        ldx #0
@w1:    txa
        eor #$5A
        sta $9800,x
        inx
        bne @w1
        lda #$00
        sta ADRL
        lda #$08
        sta ADRH
        ldx #0
@r1:    txa
        eor #$5A
        cmp DATA
        bne @bad
        inx
        bne @r1
        lda #$00
        sta ADRL
        lda #$09
        sta ADRH
        ldx #0
@w2:    txa
        eor #$A5
        sta DATA
        inx
        bne @w2
        ldx #0
@r2:    txa
        eor #$A5
        cmp $9900,x
        bne @bad
        inx
        bne @r2
        jsr pass
        jmp header
@bad:   jsr fail

; ---------------------------------------------------------------- header
; a write to $8000 arms it; a read of $9000-$9FF9 disarms it
header: jsr label
        .byte "CART HEADER ON RESET     ", 0
        lda #$12                ; a known vector in the image
        ldx #$FC
        jsr putimg
        sta $8000               ; arm, as the OS memory test does
        lda $9FFC
        cmp #$00
        bne @bad
        lda $9FFD
        cmp #$05
        bne @bad
        lda $9FFF
        cmp #$80
        bne @bad
        lda $9000               ; disarm, as any program would
        lda $9FFC
        cmp #$12
        bne @bad
        jsr pass
        jmp maps
@bad:   jsr fail

; ---------------------------------------------------------------- maps
maps:   jsr label
        .byte "DEBUG MAP AND ITS RAM    ", 0
        ldx #15                 ; user map: $8100 reads $FF
@u:     lda $8100,x
        cmp #$FF
        bne @bad
        dex
        bpl @u
        sei
        lda PRAM_CTRL
        ora #C_DEBUG
        sta CTRL
        ldx #15                 ; debug map: debugger code there
        lda #$FF
@d:     and $8100,x
        dex
        bpl @d
        sta tmp
        ldx #0                  ; and RAM at $9A00
@dw:    txa
        eor #$3C
        sta $9A00,x
        inx
        bne @dw
        ldx #0
@dr:    txa
        eor #$3C
        cmp $9A00,x
        bne @dbad
        inx
        bne @dr
        jsr user_map
        cli
        lda tmp
        cmp #$FF
        beq @bad
        jsr pass
        jmp link
@dbad:  jsr user_map
        cli
@bad:   jsr fail

; ---------------------------------------------------------------- 2600
link:   jsr label
        .byte "2600 POWERED             ", 0
        lda STATUS
        and #S_POWER
        bne @on
        jsr fail
        jsr print
        .byte "TURN THE 2600 ON AND RUN THIS AGAIN", $9B, 0
        jmp done
@on:    jsr pass

        ; the demo image, then a reset
        lda #0
        sta ADRL
        sta ADRH
        lda #<demo
        sta ptr
        lda #>demo
        sta ptr+1
        ldx #16
@pg:    ldy #0
@by:    lda (ptr),y
        sta DATA
        iny
        bne @by
        inc ptr+1
        dex
        bne @pg
        lda PRAM_CTRL
        ora #C_PORTS|C_ARMED
        and #<~C_DEBUG
        sta PRAM_CTRL
        sta CTRL
        jsr setbp_off
        jsr label
        .byte "SOFT RESET               ", 0
        lda #R_RESET
        jsr request
        jcs fail_rest
        jsr pass

        jsr label
        .byte "BYTES FROM THE 2600      ", 0
        lda #30
        jsr wait
@drain: lda STATUS              ; take what's queued, then two fresh ones
        and #S_GOUT
        beq @fresh
        lda GOUT
        jmp @drain
@fresh: jsr gbyte
        bcs @gb
        sta tmp
        jsr gbyte
        bcs @gb
        sec
        sbc tmp
        cmp #1
        bne @gb
        jsr pass
        jmp brk1
@gb:    jsr fail

brk1:   jsr label
        .byte "BREAKPOINT AT $9010      ", 0
        jsr setbp_on
        jsr wstop
        jcs fail_rest
        ldx #I_WHY
        jsr info
        cmp #1
        bne @bad
        ldx #I_PCL
        jsr info
        cmp #$10
        bne @bad
        ldx #I_PCL+1
        jsr info
        cmp #$90
        bne @bad
        jsr pass
        jmp peek1
@bad:   jsr fail

peek1:  jsr label
        .byte "PEEK 2600 RAM            ", 0
        lda #$80
        jsr peek
        jcs fail_rest
        cmp #$5A
        bne @bad
        jsr pass
        jmp poke1
@bad:   jsr fail

poke1:  jsr label
        .byte "POKE 2600 RAM            ", 0
        lda #$80
        sta ARG0
        lda #0
        sta ARG1
        lda #$33
        sta ARG2
        lda #R_POKE
        jsr request
        jcs fail_rest
        lda #$80
        jsr peek
        jcs fail_rest
        cmp #$33
        bne @bad
        jsr pass
        jmp send1
@bad:   jsr fail

send1:  jsr label
        .byte "BYTE TO THE 2600         ", 0
        lda #$44
        sta GIN
        lda #0
        sta ARG2
        lda #R_GO
        jsr request
        jcs fail_rest
        jsr wstop               ; the breakpoint again, a frame later
        jcs fail_rest
        lda #$82
        jsr peek
        jcs fail_rest
        cmp #$44
        bne @bad
        jsr pass
        jmp reset2
@bad:   jsr fail

reset2: jsr label
        .byte "RESET FROM THE MONITOR   ", 0
        lda #R_RESET
        jsr request
        jcs fail_rest
        jsr wstop
        jcs fail_rest
        lda #$80                ; the demo set its marker again
        jsr peek
        jcs fail_rest
        cmp #$5A
        bne @bad
        jsr pass
        jmp finish
@bad:   jsr fail

finish: jsr setbp_off
        lda #0
        sta ARG2
        lda #R_GO
        jsr request
        jmp done

fail_rest:
        jsr fail
        jsr print
        .byte "THE 2600 STOPPED ANSWERING", $9B, 0

done:   lda fails
        bne @some
        jsr print
        .byte "ALL PASSED", $9B, 0
        jmp @key
@some:  jsr hexout
        jsr print
        .byte " FAILED", $9B, 0
@key:   jsr print
        .byte "PRESS A KEY", $9B, 0
        lda #$FF
        sta CH
@k:     lda CH
        cmp #$FF
        beq @k
        lda #$FF
        sta CH
        rts

; ---------------------------------------------------------------- helpers

user_map:
        lda PRAM_CTRL
        and #<~C_DEBUG
        sta CTRL
        rts

; A = byte, X = offset $0Fxx in the image
putimg: pha
        stx ADRL
        lda #$0F
        sta ADRH
        pla
        sta DATA
        rts

setbp_on:
        lda #1
        bne setbp
setbp_off:
        lda #0
setbp:  pha
        lda #$10
        sta ADRL
        sta ADRH                ; $1010: the flag for offset $010
        pla
        sta DATA
        rts

; X = info index -> A
info:   stx ADRL
        lda #$40
        sta ADRH
        lda DATA
        rts

; A = zero-page address -> A = its value; C=1 if no answer
peek:   sta ARG0
        lda #0
        sta ARG1
        lda #R_PEEK
        jsr request
        bcs @r
        ldx #I_PEEK
        jsr info
        clc
@r:     rts

; A = request (args already written); C=1 after a second with no answer
request:
        sta REQ
        lda RTCLOK
        clc
        adc #60
        sta tmp
@w:     lda REQ
        beq @ok
        lda RTCLOK
        cmp tmp
        bne @w
        sec
        rts
@ok:    clc
        rts

; wait for the 2600 to stop, up to a second; C=1 if it doesn't
wstop:  lda RTCLOK
        clc
        adc #60
        sta tmp
@w:     lda STATUS
        and #S_STOP
        bne @ok
        lda RTCLOK
        cmp tmp
        bne @w
        sec
        rts
@ok:    clc
        rts

; the next byte from the 2600 within a second; C=1 if none
gbyte:  lda RTCLOK
        clc
        adc #60
        sta cnt
@w:     lda STATUS
        and #S_GOUT
        bne @got
        lda RTCLOK
        cmp cnt
        bne @w
        sec
        rts
@got:   lda GOUT
        clc
        rts

; A frames
wait:   clc
        adc RTCLOK
@w:     cmp RTCLOK
        bne @w
        rts

; print the label after the JSR (no line end)
label:  jmp print

; print the string after the JSR (it carries its own $9B)
print:  pla
        sta ptr
        pla
        sta ptr+1
        jsr putstr
        lda ptr+1
        pha
        lda ptr
        pha
        rts

putstr: inc ptr
        bne @g
        inc ptr+1
@g:     ldy #0
        lda (ptr),y
        beq @r
        jsr putch
        jmp putstr
@r:     rts

pass:   jsr print
        .byte "OK", $9B, 0
        rts

fail:   inc fails
        jsr print
        .byte "FAIL", $9B, 0
        rts

hexout: pha
        lsr a
        lsr a
        lsr a
        lsr a
        jsr @d
        pla
        and #$0F
@d:     cmp #10
        bcc @n
        adc #6
@n:     adc #'0'

; one character to E: through CIO (put characters, length 0 = A)
putch:  ldx #CONSOLE
        pha
        lda #11
        sta ICCOM,x
        lda #0
        sta ICBLL,x
        sta ICBLH,x
        pla
        jmp CIOV

        .segment "RODATA"
demo:   .incbin "../vcs/frobtest.bin"
