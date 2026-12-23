; frob 2600 monitor stub.
;
; The frob serves this 4K image for every cart read while the 2600 sits
; in the monitor (docs/design.md section 8). It owns no RAM: it changes
; nothing but the three bytes BRK pushed. Operands marked LIVE are not
; these bytes: the frob answers them as the 800 asks.

        .setcpu "6502"

OUT     = $1E00         ; STA: a byte to the frob (never driven)
CMD     = $1E01         ; LDA: next command byte, 0 if none

        .segment "STUB"

; BRK lands here. Send A, X, Y, S, then RAM $80-$FF.
entry:  sta OUT
        stx OUT
        sty OUT
        tsx
        stx OUT
        ldx #$80
dump:   lda $00,x
        sta OUT
        inx
        bne dump

idle:   lda CMD
        beq idle
        cmp #1
        beq peek
        cmp #2
        beq poke
        cmp #3
        beq resume
jump:   jmp $FFFF       ; LIVE: target (reset vector); leaves the monitor

peek:   lda $FFFF       ; LIVE: address
        sta OUT
        jmp idle

poke:   lda CMD         ; the value
poke_sta:
        sta $FFFF       ; LIVE: address
        sta OUT         ; ack
        jmp idle

resume: ldy #$00        ; LIVE: Y
resume_x:
        ldx #$00        ; LIVE: X
resume_a:
        lda #$00        ; LIVE: A
resume_rti:
        rti             ; the dummy read after it leaves the monitor
        .byte $FF

        .segment "VECTORS"
        .word entry     ; NMI
        .word entry     ; RESET
        .word entry     ; IRQ/BRK

        .export jump, peek, poke_sta, resume, resume_x, resume_a, resume_rti
