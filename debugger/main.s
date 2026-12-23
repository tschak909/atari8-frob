; frob 2600 debugger for the Atari 800 (docs/design.md section 10).
;
; Runs in the debug map: code at $8100-$97FF, its RAM (screen, display
; list, variables) at $9800-$9FF9, all served by the frob. It borrows
; zero page $F0-$FF and puts it back, draws its own screen and reads the
; keyboard from POKEY, so it needs no E:.

        .setcpu "6502"
        .include "frob.inc"
        .macpack longbranch
        .export dbg_main, screen, putc_y, rowlo, rowhi
        .import gotoxy, putc, space, prints, puthex, puthex16

zptr    = $F0           ; screen cursor
zsrc    = $F2           ; string pointer
znum    = $F4           ; parsed number / address
zadr    = $F6           ; working 2600 address
zt0     = $F8
zt1     = $F9
zt2     = $FA
zt3     = $FB
zinv    = $FC           ; $80: print inverse
zmode   = $FD
zlen    = $FE
zop     = $FF

ROWS    = 24
WTOP    = 3             ; window rows 3-12
WROWS   = 10
RAMROW  = 14            ; RAM rows 14-21
GAMEROW = 22
CMDROW  = 23

        .segment "DRAM"
screen:   .res 960
dlist:    .res 32
zpsave:   .res 16
osave:    .res 8
keydown:  .res 1
lbuf:     .res 38
llen:     .res 1
lpos:     .res 1
laststops:.res 1
lastst:   .res 1
regs:     .res 8        ; A X Y S P PCL PCH why
vbase:    .res 1
wmode:    .res 1        ; 0 code 1 dump 2 help 3 trace 4 breaks
wadr:     .res 2
bplist:   .res 32       ; 16 breakpoints, lo/hi
nbp:      .res 1
once:     .res 4        ; one-shots a step set
nonce:    .res 1
stepfail: .res 1
sflag:    .res 1
gbytes:   .res 8
quit:     .res 1
dosok:    .res 1
rqa:      .res 3
putc_y:   .res 1
wrow:     .res 1
wasstep:  .res 1
discard:  .res 1
fname:    .res 24
iolen:    .res 2
iobuf:    .res 256

        .segment "CODE"

; ---------------------------------------------------------------- entry

dbg_main:
        ldx #15
@zs:    lda $F0,x
        sta zpsave,x
        dex
        bpl @zs
        lda SDLSTL
        sta osave
        lda SDLSTL+1
        sta osave+1
        lda SDMCTL
        sta osave+2
        lda CHBAS
        sta osave+3
        lda COLOR1
        sta osave+4
        lda COLOR2
        sta osave+5
        lda COLOR4
        sta osave+6

        lda PRAM_MAGIC          ; first time since the frob powered up?
        cmp #$A5
        beq @known
        lda #$A5
        sta PRAM_MAGIC
        lda #C_PORTS|C_ARMED
        sta PRAM_CTRL
        lda #0
        sta nbp
        sta wmode
        sta wadr
        lda #$90
        sta vbase
        sta wadr+1
@known: lda PRAM_CTRL
        ora #C_DEBUG
        sta CTRL
        lda #0
        sta quit
        sta llen
        sta keydown
        sta dosok
        sta nonce
        sta zinv
        lda #$FF
        sta laststops
        sta lastst
        sta CH
        jsr screen_on
        jsr draw_all

@loop:  jsr poll
        jsr getkey
        bcc @loop
        jsr edit
        lda quit
        beq @loop

        jsr screen_off
        ldx #15
@zr:    lda zpsave,x
        sta $F0,x
        dex
        bpl @zr
        lda #$FF
        sta CH
        rts

; ---------------------------------------------------------------- screen

screen_on:
        lda #$70
        sta dlist
        sta dlist+1
        sta dlist+2
        lda #$42
        sta dlist+3
        lda #<screen
        sta dlist+4
        lda #>screen
        sta dlist+5
        ldx #6
        lda #$02
@d:     sta dlist,x
        inx
        cpx #29
        bne @d
        lda #$41
        sta dlist+29
        lda #<dlist
        sta dlist+30
        lda #>dlist
        sta dlist+31
        jsr cls
        lda #0
        sta SDMCTL
        sta DMACTL
        lda #<dlist
        sta SDLSTL
        sta DLISTL
        lda #>dlist
        sta SDLSTL+1
        sta DLISTL+1
        lda #$E0
        sta CHBAS
        sta CHBASE
        lda #$0E
        sta COLOR1
        sta COLPF1
        lda #$94
        sta COLOR2
        sta COLPF2
        lda #$00
        sta COLOR4
        sta COLBK
        lda #$22
        sta SDMCTL
        sta DMACTL
        lda SSKCTL
        ora #$03
        sta SSKCTL
        sta SKCTL
        rts

screen_off:
        lda #0
        sta SDMCTL
        sta DMACTL
        lda osave
        sta SDLSTL
        sta DLISTL
        lda osave+1
        sta SDLSTL+1
        sta DLISTL+1
        lda osave+3
        sta CHBAS
        sta CHBASE
        lda osave+4
        sta COLOR1
        sta COLPF1
        lda osave+5
        sta COLOR2
        sta COLPF2
        lda osave+6
        sta COLOR4
        sta COLBK
        lda osave+2
        sta SDMCTL
        sta DMACTL
        rts

cls:    lda #<screen
        sta zptr
        lda #>screen
        sta zptr+1
        ldx #4                  ; 4 x 240 = 960
@p:     ldy #239
        lda #0
@b:     sta (zptr),y
        dey
        cpy #$FF
        bne @b
        clc
        lda zptr
        adc #240
        sta zptr
        bcc @n
        inc zptr+1
@n:     dex
        bne @p
        rts

; Y = row: blank it, cursor at its start
clrrow: ldx #0
        jsr gotoxy
        lda #0
        ldy #39
@c:     sta (zptr),y
        dey
        bpl @c
        rts

; message line: blank it, then print the string after the JSR
msgs:   ldy #2
        jsr clrrow
        jmp prints

; ---------------------------------------------------------------- keyboard

; C=1 and A = ATASCII when a key went down
getkey: lda SKSTAT
        and #$04
        beq @down
        lda #0
        sta keydown
@none:  clc
        rts
@down:  lda keydown
        bne @none
        inc keydown
        lda #0
        sta ATRACT
        lda KBCODE
        and #$7F
        cmp #$40
        bcs @sh
        tax
        lda keytab,x
        sec
        rts
@sh:    and #$3F
        tax
        lda shtab,x
        sec
        rts

; the command line
edit:   cmp #$9B
        beq @ret
        cmp #$7E
        beq @bs
        cmp #$1B
        beq @esc
        cmp #0
        beq @x
        ldx llen
        cpx #36
        bcs @x
        sta lbuf,x
        inc llen
        jmp draw_line
@bs:    lda llen
        beq @x
        dec llen
        jmp draw_line
@esc:   lda #0
        sta llen
        jmp draw_line
@ret:   jsr exec
        lda #0
        sta llen
        jmp draw_line
@x:     rts

draw_line:
        ldy #CMDROW
        jsr clrrow
        lda #'>'
        jsr putc
        jsr space
        ldx #0
@c:     cpx llen
        beq @cur
        lda lbuf,x
        jsr putc
        inx
        bne @c
@cur:   lda #$80
        sta zinv
        jsr space
        lda #0
        sta zinv
        rts

; ---------------------------------------------------------------- parsing

peekc:  ldx lpos
        cpx llen
        bcs @end
        lda lbuf,x
        rts
@end:   lda #0
        rts

getc:   jsr peekc
        beq @r
        inc lpos
@r:     rts

skipsp: jsr peekc
        cmp #' '
        bne @r
        inc lpos
        bne skipsp
@r:     rts

; up to 4 hex digits -> znum; C=1 if there was one
gethex: jsr skipsp
        lda #0
        sta znum
        sta znum+1
        sta zt3
@l:     jsr peekc
        jsr hexval
        bcc @done
        inc lpos
        ldx #4
@sh:    asl znum
        rol znum+1
        dex
        bne @sh
        ora znum
        sta znum
        inc zt3
        bne @l
@done:  lda zt3
        cmp #1
        rts

hexval: cmp #'0'
        bcc @no
        cmp #'9'+1
        bcc @dig
        cmp #'A'
        bcc @no
        cmp #'F'+1
        bcs @no
        sbc #'A'-11             ; C=0: A - 'A' + 10
        sec
        rts
@dig:   sbc #'0'-1              ; C=0: A - '0'
        sec
        rts
@no:    clc
        rts

exec:   lda #0
        sta lpos
        jsr skipsp
        jsr getc
        beq @none
        sta zop
        jsr peekc
        sta zt1                 ; the second letter
        ldx #0
@find:  lda cmdtab,x
        beq @bad
        cmp zop
        beq @hit
        inx
        inx
        inx
        bne @find
@hit:   lda cmdtab+2,x
        pha
        lda cmdtab+1,x
        pha
@none:  rts
@bad:   jsr msgs
        .byte "WHAT? H FOR HELP", 0
        rts

        .macro cmd c, label
        .byte c
        .word label-1
        .endmacro

cmdtab: cmd 'G', cmd_go
        cmd 'S', cmd_s
        cmd 'N', cmd_next
        cmd 'X', cmd_stop
        cmd 'R', cmd_r
        cmd 'B', cmd_bp
        cmd 'K', cmd_kill
        cmd 'D', cmd_dis
        cmd 'M', cmd_mem
        cmd 'E', cmd_enter
        cmd 'P', cmd_peek
        cmd 'W', cmd_poke
        cmd 'T', cmd_trace
        cmd 'C', cmd_send
        cmd 'O', cmd_port
        cmd 'A', cmd_arm
        cmd 'L', cmd_load
        cmd 'Q', cmd_quit
        cmd 'H', cmd_help
        cmd '?', cmd_help
        .byte 0

; ---------------------------------------------------------------- frob

; A = high, X = low
setptr: stx ADRL
        sta ADRH
        rts

; A = the image byte at 2600 address zadr
imgrd:  lda zadr+1
        and #$0F
        sta ADRH
        lda zadr
        sta ADRL
        lda DATA
        rts

; X = info index -> A
info_rd:
        stx ADRL
        lda #$40
        sta ADRH
        lda DATA
        rts

; A = the breakpoint flags at 2600 address znum
bpget:  lda znum+1
        and #$0F
        ora #$10
        sta ADRH
        lda znum
        sta ADRL
        lda DATA
        rts

; A = new flags for znum
bpput:  pha
        lda znum+1
        and #$0F
        ora #$10
        sta ADRH
        lda znum
        sta ADRL
        pla
        sta DATA
        rts

; A = request, args in rqa; C=1 if the 2600 never answered
request:
        pha
        lda rqa
        sta ARG0
        lda rqa+1
        sta ARG1
        lda rqa+2
        sta ARG2
        pla
        sta REQ
        lda #0
        sta zt0
        sta zt1
        lda #8
        sta zt2
@w:     lda REQ
        beq @ok
        dec zt0
        bne @w
        dec zt1
        bne @w
        dec zt2
        bne @w
        jsr msgs
        .byte "NO ANSWER FROM THE 2600", 0
        sec
        rts
@ok:    clc
        rts

; C=1 (with a message) unless the 2600 sits in the monitor
need_stop:
        lda STATUS
        and #S_STOP
        beq @no
        clc
        rts
@no:    jsr msgs
        .byte "THE 2600 IS NOT STOPPED", 0
        sec
        rts

fetch_regs:
        ldx #0
        lda #$40
        jsr setptr
        ldx #0
@r:     lda DATA
        sta regs,x
        inx
        cpx #8
        bne @r
        rts

; ---------------------------------------------------------------- polling

poll:   lda STATUS
        sta zt3
        cmp lastst
        beq @same
        sta lastst
        jsr draw_state
@same:  ldx #I_STOPS
        jsr info_rd
        cmp laststops
        beq @nostop
        sta laststops
        lda zt3
        and #S_STOP
        beq @nostop
        jsr on_stop
@nostop:
        lda STATUS
        and #S_GOUT
        beq @r
        lda GOUT
        jsr game_byte
@r:     rts

on_stop:
        jsr fetch_regs
        lda regs+6              ; a PC in the cart sets the address base
        and #$10
        beq @nob
        lda regs+6
        and #$F0
        sta vbase
@nob:
        lda nonce               ; a step's one-shot, or a breakpoint?
        sta wasstep
        jsr clear_once
        lda regs+5
        sta wadr
        lda regs+6
        sta wadr+1
        lda #0
        sta wmode
        jsr draw_regs
        jsr draw_ram
        jsr draw_window
        jsr msgs
        .byte "STOPPED: ", 0
        lda wasstep
        beq @why
        jsr prints
        .byte "STEP", 0
        rts
@why:   lda regs+7
        cmp #1
        bne @n1
        jsr prints
        .byte "BREAKPOINT", 0
        rts
@n1:    cmp #2
        bne @n2
        jsr prints
        .byte "BRK IN THE GAME", 0
        rts
@n2:    cmp #3
        bne @n3
        jsr prints
        .byte "STOP (PC IN THE SLIDE)", 0
        rts
@n3:    jsr prints
        .byte "BAD STACK (RESET ONLY)", 0
        rts

game_byte:
        sta zt0
        ldx #0
@s:     lda gbytes+1,x
        sta gbytes,x
        inx
        cpx #7
        bne @s
        lda zt0
        sta gbytes+7
draw_game:
        ldy #GAMEROW
        jsr clrrow
        jsr prints
        .byte "GAME:", 0
        ldx #0
@b:     jsr space
        lda gbytes,x
        jsr puthex
        inx
        cpx #8
        bne @b
        rts

; ---------------------------------------------------------------- drawing

draw_all:
        jsr cls
        ldx #0
        ldy #0
        jsr gotoxy
        lda #$80
        sta zinv
        jsr prints
        .byte " FROB 2600 DEBUGGER     H=HELP ", 0
        lda #0
        sta zinv
        jsr draw_state
        jsr fetch_regs
        jsr draw_regs
        ldx #0
        ldy #RAMROW-1
        jsr gotoxy
        jsr prints
        .byte "RAM AT THE LAST STOP", 0
        jsr draw_ram
        jsr draw_window
        jsr draw_game
        jmp draw_line

draw_state:
        ldx #32
        ldy #0
        jsr gotoxy
        lda #$80
        sta zinv
        lda STATUS
        and #S_STOP
        beq @nst
        jsr prints
        .byte " STOP   ", 0
        jmp @done
@nst:   lda STATUS
        and #S_POWER
        beq @off
        jsr prints
        .byte " RUN    ", 0
        jmp @done
@off:   jsr prints
        .byte " NO 2600", 0
@done:  lda #0
        sta zinv
        rts

draw_regs:
        ldx #0
        ldy #1
        jsr gotoxy
        jsr prints
        .byte "A=", 0
        lda regs
        jsr puthex
        jsr prints
        .byte " X=", 0
        lda regs+1
        jsr puthex
        jsr prints
        .byte " Y=", 0
        lda regs+2
        jsr puthex
        jsr prints
        .byte " S=", 0
        lda regs+3
        jsr puthex
        jsr prints
        .byte " P=", 0
        lda regs+4
        sta zt0
        ldx #0
@f:     asl zt0
        lda flagch,x
        bcs @set
        lda #'.'
@set:   jsr putc
        inx
        cpx #8
        bne @f
        jsr prints
        .byte " PC=", 0
        lda regs+6
        ldx regs+5
        jmp puthex16

flagch: .byte "NV-BDIZC"

draw_ram:
        ldx #I_RAM
        lda #$40
        jsr setptr
        lda #$80
        sta zt0
        lda #RAMROW
        sta zt1
@row:   ldx #0
        ldy zt1
        jsr gotoxy
        lda zt0
        jsr puthex
        jsr space
        lda #16
        sta zt2
@b:     lda DATA
        jsr puthex
        dec zt2
        beq @eol
        lda zt2
        and #3
        bne @b
        jsr space
        jmp @b
@eol:   clc
        lda zt0
        adc #16
        sta zt0
        inc zt1
        lda zt1
        cmp #RAMROW+8
        bne @row
        rts

draw_window:
        ldy #WTOP
@c:     sty zt0
        jsr clrrow
        ldy zt0
        iny
        cpy #WTOP+WROWS
        bne @c
        lda wmode
        beq win_code
        cmp #1
        bne @n1
        jmp win_dump
@n1:    cmp #2
        bne @n2
        jmp win_help
@n2:    cmp #3
        bne @n3
        jmp win_trace
@n3:    jmp win_breaks

win_code:
        lda wadr
        sta zadr
        lda wadr+1
        sta zadr+1
        lda #WTOP
        sta wrow
@l:     ldx #0
        ldy wrow
        jsr gotoxy
        jsr dis1
        inc wrow
        lda wrow
        cmp #WTOP+WROWS
        bne @l
        rts

win_dump:
        lda wadr
        sta zadr
        lda wadr+1
        sta zadr+1
        lda #WTOP
        sta zt2
@l:     ldx #0
        ldy zt2
        jsr gotoxy
        lda zadr+1
        ldx zadr
        jsr puthex16
        lda #8
        sta zt1
@b:     jsr space
        jsr imgrd
        jsr puthex
        inc zadr
        bne @nc
        inc zadr+1
@nc:    dec zt1
        bne @b
        inc zt2
        lda zt2
        cmp #WTOP+WROWS
        bne @l
        rts

win_help:
        lda #<helptxt
        sta zsrc
        lda #>helptxt
        sta zsrc+1
        lda #WTOP
        sta wrow
@l:     ldx #0
        ldy wrow
        jsr gotoxy
        ldy #0
@c:     lda (zsrc),y
        beq @eol
        jsr putc
        iny
        bne @c
@eol:   iny
        tya
        clc
        adc zsrc
        sta zsrc
        bcc @nc
        inc zsrc+1
@nc:    inc wrow
        lda wrow
        cmp #WTOP+WROWS
        bne @l
        rts

helptxt:
        .byte "G [A] GO   S STEP  N NEXT  X STOP     ", 0
        .byte "R RESET THE 2600   RA/RX/RY/RP V  SET", 0
        .byte "B A  BREAK ON/OFF  B  LIST  K  KILL ALL", 0
        .byte "A  BREAKS ARMED ON/OFF", 0
        .byte "D [A] CODE  M A DUMP  T TRACE", 0
        .byte "E A B B..  ENTER BYTES IN THE IMAGE", 0
        .byte "P A  PEEK   W A V  POKE (WHEN STOPPED)", 0
        .byte "C V  SEND TO THE GAME  O [A] GAME PORT", 0
        .byte "L D:FILE LOAD  SV D:FILE SAVE  Q QUIT", 0
        .byte "SELECT+RESET ENTERS FROM ANYWHERE", 0

win_trace:
        ; p = $2000 + ((head - 1) & $FFF) * 2, newest first
        ldx #I_THEADL
        jsr info_rd
        sta zadr
        ldx #I_THEADH
        jsr info_rd
        sta zadr+1
        lda zadr
        bne @d
        dec zadr+1
@d:     dec zadr
        lda zadr+1
        and #$0F
        sta zadr+1
        asl zadr
        rol zadr+1
        lda zadr+1
        ora #$20
        sta zadr+1
        lda #WTOP
        sta zt2
@l:     ldx #0
        ldy zt2
        jsr gotoxy
        lda #7
        sta zt1
@e:     lda zadr+1
        sta ADRH
        lda zadr
        sta ADRL
        lda DATA
        tax
        lda DATA
        and #$0F
        ora vbase
        jsr puthex16
        jsr space
        sec                     ; p -= 2, wrapping inside $2000-$3FFF
        lda zadr
        sbc #2
        sta zadr
        lda zadr+1
        sbc #0
        cmp #$20
        bcs @ok
        lda #$3F
@ok:    sta zadr+1
        dec zt1
        bne @e
        inc zt2
        lda zt2
        cmp #WTOP+WROWS
        bne @l
        rts

win_breaks:
        ldx #0
        ldy #WTOP
        jsr gotoxy
        jsr prints
        .byte "BREAKS:", 0
        ldx #0
@b:     cpx nbp
        bcs @r
        jsr space
        lda bplist+1,x
        sta zt0
        lda bplist,x
        stx zt1
        tax
        lda zt0
        jsr puthex16
        ldx zt1
        inx
        inx
        bne @b
@r:     rts

; ---------------------------------------------------------------- disassembly

; one line for zadr at the cursor; zadr moves to the next instruction
dis1:   lda zadr
        sta znum
        lda zadr+1
        sta znum+1
        jsr bpget
        and #BP_USER
        beq @nob
        lda #'*'
        bne @m
@nob:   lda #' '
@m:     jsr putc
        lda STATUS
        and #S_STOP
        beq @nopc
        lda zadr
        cmp regs+5
        bne @nopc
        lda zadr+1
        cmp regs+6
        bne @nopc
        lda #'>'
        bne @pc
@nopc:  lda #' '
@pc:    jsr putc
        lda zadr+1
        ldx zadr
        jsr puthex16
        jsr space
        jsr imgrd
        sta zop
        tax
        lda op_mode,x
        sta zmode
        tax
        lda mode_len,x
        sta zlen
        ; operand bytes
        jsr adr_inc
        jsr imgrd
        sta zt0
        jsr adr_inc
        jsr imgrd
        sta zt1
        jsr adr_dec
        jsr adr_dec
        ; the bytes, padded to 9 columns
        lda zop
        jsr puthex
        jsr space
        lda zlen
        cmp #2
        bcc @pad2
        lda zt0
        jsr puthex
        jsr space
        lda zlen
        cmp #3
        bcc @pad1
        lda zt1
        jsr puthex
        jsr space
        jmp @mn
@pad2:  jsr prints
        .byte "   ", 0
@pad1:  jsr prints
        .byte "   ", 0
@mn:    jsr space
        ldx zop
        lda op_name,x
        sta zt2
        asl a
        clc
        adc zt2
        tax
        lda mnemonics,x
        jsr putc
        lda mnemonics+1,x
        jsr putc
        lda mnemonics+2,x
        jsr putc
        jsr space
        jsr operand
        ; next instruction
        clc
        lda zadr
        adc zlen
        sta zadr
        bcc @r
        inc zadr+1
@r:     rts

adr_inc:
        inc zadr
        bne @r
        inc zadr+1
@r:     rts

adr_dec:
        lda zadr
        bne @n
        dec zadr+1
@n:     dec zadr
        rts

operand:
        lda zmode
        asl a
        tax
        lda optab+1,x
        pha
        lda optab,x
        pha
        rts

optab:  .word op_none-1, op_acc-1, op_imm-1, op_zp-1, op_zpx-1, op_zpy-1
        .word op_abs-1, op_abx-1, op_aby-1, op_ind-1, op_izx-1, op_izy-1
        .word op_rel-1, op_none-1

op_none:
        rts
op_acc: lda #'A'
        jmp putc
op_imm: lda #'#'
        jsr putc
        lda #'$'
        jsr putc
        lda zt0
        jmp puthex
op_zp:  jmp zpname
op_zpx: jsr zpname
        jmp comma_x
op_zpy: jsr zpname
        jmp comma_y
op_abs: jmp absname
op_abx: jsr absname
        jmp comma_x
op_aby: jsr absname
        jmp comma_y
op_ind: lda #'('
        jsr putc
        jsr abs_hex
        lda #')'
        jmp putc
op_izx: lda #'('
        jsr putc
        jsr zp_hex
        jsr comma_x
        lda #')'
        jmp putc
op_izy: lda #'('
        jsr putc
        jsr zp_hex
        lda #')'
        jsr putc
        jmp comma_y
op_rel: lda #'$'
        jsr putc
        ; zadr + 2 + signed zt0
        lda zt0
        ldx #0
        cmp #$80
        bcc @p
        dex
@p:     stx zt1
        clc
        adc zadr
        sta zt2
        lda zt1
        adc zadr+1
        sta zt3
        clc
        lda zt2
        adc #2
        tax
        lda zt3
        adc #0
        jmp puthex16

comma_x:
        lda #','
        jsr putc
        lda #'X'
        jmp putc
comma_y:
        lda #','
        jsr putc
        lda #'Y'
        jmp putc

zp_hex: lda #'$'
        jsr putc
        lda zt0
        jmp puthex

abs_hex:
        lda #'$'
        jsr putc
        lda zt1
        ldx zt0
        jmp puthex16

zpname: lda zt0
        sta znum
        lda #0
        sta znum+1
        jsr try_name
        bcs @r
        jmp zp_hex
@r:     rts

absname:
        lda zt0
        sta znum
        lda zt1
        sta znum+1
        jsr try_name
        bcs @r
        jmp abs_hex
@r:     rts

; print the TIA/RIOT name of address znum if it has one (C=1)
try_name:
        lda znum+1
        and #$10
        bne @no                 ; cart space
        lda znum
        and #$80
        bne @riot
        ; TIA: write names for stores, read names otherwise
        ldx zop
        lda op_name,x
        cmp #N_STA
        beq @w
        cmp #N_STX
        beq @w
        cmp #N_STY
        beq @w
        lda znum
        and #$0F
        cmp #TIA_R_N
        bcs @no
        ldx #<tia_r
        ldy #>tia_r
        jmp name6
@w:     lda znum
        and #$3F
        cmp #TIA_W_N
        bcs @no
        ldx #<tia_w
        ldy #>tia_w
        jmp name6
@riot:  lda znum+1
        and #$02
        beq @no                 ; RAM
        lda znum
        and #$1F
        cmp #$18
        bcs @no
        ldx #<riot
        ldy #>riot
        jmp name6
@no:    clc
        rts

; A = index, X/Y = table: print its 6-character name; C=1 if not blank
name6:  stx zsrc
        sty zsrc+1
        sta zt2
        asl a                   ; index * 6 = index * 4 + index * 2
        sta zt3
        lda #0
        rol a
        sta zmode               ; (high of index*2; dis1 is done with zmode)
        lda zt3
        asl a
        tax
        lda zmode
        rol a
        tay                     ; Y:X = index * 4
        clc
        txa
        adc zt3
        tax
        tya
        adc zmode
        tay                     ; Y:X = index * 6
        clc
        txa
        adc zsrc
        sta zsrc
        tya
        adc zsrc+1
        sta zsrc+1
        ldy #0
        lda (zsrc),y
        cmp #' '
        beq @blank
@c:     lda (zsrc),y
        cmp #' '
        beq @done
        jsr putc
        iny
        cpy #6
        bne @c
@done:  sec
        rts
@blank: clc
        rts

; ---------------------------------------------------------------- commands

cmd_go: jsr need_stop
        bcs @r
        jsr gethex
        lda #0
        rol a
        sta rqa+2               ; 1 when a new PC was given
        lda znum
        sta rqa
        lda znum+1
        sta rqa+1
        lda #R_GO
        jsr request
        bcs @r
        jsr msgs
        .byte "RUNNING", 0
@r:     rts

cmd_stop:
        lda STATUS
        and #S_STOP
        beq @go
        jsr msgs
        .byte "ALREADY STOPPED", 0
        rts
@go:    lda #R_STOP
        jmp request

cmd_r:  lda zt1                 ; RA RX RY RP: set a register
        ldx #0
        cmp #'A'
        beq @reg
        inx
        cmp #'X'
        beq @reg
        inx
        cmp #'Y'
        beq @reg
        ldx #4
        cmp #'P'
        beq @reg
        lda #R_RESET
        jsr request
        bcs @r
        jsr msgs
        .byte "2600 RESET", 0
@r:     rts
@reg:   stx rqa
        inc lpos
        jsr need_stop
        bcs @r
        jsr gethex
        bcc @r
        lda znum
        sta rqa+1
        lda #R_SETREG
        jsr request
        jsr fetch_regs
        jmp draw_regs

cmd_bp: jsr gethex
        bcs @set
        lda #4
        sta wmode
        jmp draw_window
@set:   jsr bpget
        eor #BP_USER
        jsr bpput
        and #BP_USER
        beq @off
        ldx nbp                 ; add to the list
        cpx #32
        bcs @full
        lda znum
        sta bplist,x
        lda znum+1
        sta bplist+1,x
        inx
        inx
        stx nbp
        jsr draw_window
        jsr msgs
        .byte "BREAK SET", 0
        rts
@full:  jsr msgs
        .byte "16 BREAKS ALREADY", 0
        rts
@off:   ldx #0                  ; drop from the list
@f:     cpx nbp
        bcs @gone
        lda bplist,x
        cmp znum
        bne @nx
        lda bplist+1,x
        cmp znum+1
        beq @del
@nx:    inx
        inx
        bne @f
@del:   lda bplist+2,x
        sta bplist,x
        lda bplist+3,x
        sta bplist+1,x
        inx
        inx
        cpx nbp
        bcc @del
        dec nbp
        dec nbp
@gone:  jsr draw_window
        jsr msgs
        .byte "BREAK CLEARED", 0
        rts

cmd_kill:
        ldx #0
@k:     cpx nbp
        bcs @done
        lda bplist,x
        sta znum
        lda bplist+1,x
        sta znum+1
        stx zt0
        jsr bpget
        and #<~BP_USER
        jsr bpput
        ldx zt0
        inx
        inx
        bne @k
@done:  lda #0
        sta nbp
        jsr draw_window
        jsr msgs
        .byte "ALL BREAKS CLEARED", 0
        rts

cmd_dis:
        jsr gethex
        bcc @pc
        lda znum
        sta wadr
        lda znum+1
        sta wadr+1
        jmp @show
@pc:    lda regs+5
        sta wadr
        lda regs+6
        sta wadr+1
@show:  lda #0
        sta wmode
        jmp draw_window

cmd_mem:
        jsr gethex
        bcc @keep
        lda znum
        sta wadr
        lda znum+1
        sta wadr+1
@keep:  lda #1
        sta wmode
        jmp draw_window

cmd_enter:
        jsr gethex
        bcc @r
        lda znum
        sta zadr
        lda znum+1
        sta zadr+1
@b:     jsr gethex
        bcc @done
        lda zadr+1
        and #$0F
        sta ADRH
        lda zadr
        sta ADRL
        lda znum
        sta DATA
        jsr adr_inc
        jmp @b
@done:  jsr draw_window
@r:     rts

cmd_peek:
        jsr need_stop
        bcs @r
        jsr gethex
        bcc @r
        lda znum
        sta rqa
        lda znum+1
        sta rqa+1
        lda #R_PEEK
        jsr request
        bcs @r
        jsr msgs
        .byte "PEEK ", 0
        lda rqa+1
        ldx rqa
        jsr puthex16
        jsr prints
        .byte " = ", 0
        ldx #I_PEEK
        jsr info_rd
        jsr puthex
@r:     rts

cmd_poke:
        jsr need_stop
        bcs @r
        jsr gethex
        bcc @r
        lda znum
        sta rqa
        lda znum+1
        sta rqa+1
        jsr gethex
        bcc @r
        lda znum
        sta rqa+2
        lda #R_POKE
        jsr request
        bcs @r
        jsr draw_ram
        jsr msgs
        .byte "POKED", 0
@r:     rts

cmd_trace:
        lda #3
        sta wmode
        jmp draw_window

cmd_send:
        jsr gethex
        bcc @r
        lda znum
        sta GIN
        jsr msgs
        .byte "SENT TO THE GAME", 0
@r:     rts

cmd_port:
        jsr gethex
        bcc @toggle
        lda znum
        sta PORTL
        lda znum+1
        and #$0F
        sta PORTH
        lda PRAM_CTRL
        ora #C_PORTS
        bne @set
@toggle:
        lda PRAM_CTRL
        eor #C_PORTS
@set:   sta PRAM_CTRL
        ora #C_DEBUG
        sta CTRL
        lda PRAM_CTRL
        and #C_PORTS
        beq @off
        jsr msgs
        .byte "GAME PORT ON", 0
        rts
@off:   jsr msgs
        .byte "GAME PORT OFF", 0
        rts

cmd_arm:
        lda PRAM_CTRL
        eor #C_ARMED
        sta PRAM_CTRL
        ora #C_DEBUG
        sta CTRL
        lda PRAM_CTRL
        and #C_ARMED
        beq @off
        jsr msgs
        .byte "BREAKS ARMED", 0
        rts
@off:   jsr msgs
        .byte "BREAKS OFF", 0
        rts

cmd_quit:
        lda #1
        sta quit
        rts

cmd_help:
        lda #2
        sta wmode
        jmp draw_window

; S: step; SV: save
cmd_s:  lda zt1
        cmp #'V'
        bne @step
        inc lpos
        jmp cmd_save
@step:  lda #0
        sta sflag
        jmp step

cmd_next:
        lda #1
        sta sflag
        ; fall through

; one instruction: one-shot breaks on every place it can go next
step:   jsr need_stop
        bcc @ok
        rts
@ok:    lda #0
        sta nonce
        sta stepfail
        lda regs+5
        sta zadr
        lda regs+6
        sta zadr+1
        jsr imgrd
        sta zop
        tax
        lda op_mode,x
        sta zmode
        tax
        lda mode_len,x
        sta zlen
        jsr adr_inc
        jsr imgrd
        sta zt0
        jsr adr_inc
        jsr imgrd
        sta zt1
        jsr adr_dec
        jsr adr_dec
        lda zop
        cmp #$4C
        beq @jmp
        cmp #$20
        beq @jsr
        cmp #$60
        beq @rts
        cmp #$40
        jeq @rti
        cmp #$6C
        bne @n6c
        jmp @jind
@n6c:   cmp #$00
        bne @n00
        jsr msgs
        .byte "CAN'T STEP A BRK", 0
        rts
@n00:   lda zmode
        cmp #M_REL
        beq @rel
@next:  clc
        lda zadr
        adc zlen
        sta znum
        lda zadr+1
        adc #0
        sta znum+1
        jsr addonce
        jmp @go
@jsr:   lda sflag
        bne @next
@jmp:   lda zt0
        sta znum
        lda zt1
        sta znum+1
        jsr addonce
        jmp @go
@rel:   clc                     ; not taken
        lda zadr
        adc #2
        sta znum
        lda zadr+1
        adc #0
        sta znum+1
        jsr addonce
        lda zt0                 ; taken
        ldx #0
        cmp #$80
        bcc @p
        dex
@p:     clc
        adc znum
        sta znum
        txa
        adc znum+1
        sta znum+1
        jsr addonce
        jmp @go
@rts:   ldx regs+3              ; return = stack + 1
        inx
        jsr ram_at
        bcs @bad
        sta znum
        inx
        jsr ram_at
        bcs @bad
        sta znum+1
        inc znum
        bne @rt
        inc znum+1
@rt:    jsr addonce
        jmp @go
@rti:   ldx regs+3
        inx
        inx
        jsr ram_at
        bcs @bad
        sta znum
        inx
        jsr ram_at
        bcs @bad
        sta znum+1
        jsr addonce
        jmp @go
@bad:   jsr msgs
        .byte "THE STACK IS NOT IN RAM", 0
        rts
@jind:  lda zt1                 ; the pointer must be in the cart
        and #$10
        beq @cant
        lda zt0
        sta zadr
        lda zt1
        sta zadr+1
        jsr imgrd
        sta znum
        inc zadr                ; the 6502 wraps inside the page
        jsr imgrd
        sta znum+1
        jsr addonce
        jmp @go
@cant:  jsr msgs
        .byte "CAN'T STEP THAT JMP ()", 0
        rts
@go:    lda stepfail
        beq @run
        jmp clear_once
@run:   lda #0
        sta rqa+2
        lda #R_GO
        jsr request
        bcs @r
        jsr msgs
        .byte "STEP", 0
@r:     rts

; X = RAM address (8 bits) -> A from the stop's RAM copy; C=1 if not RAM
ram_at: cpx #$80
        bcc @no
        stx ADRL
        lda #$40
        sta ADRH
        lda DATA
        clc
        rts
@no:    sec
        rts

; a one-shot break at znum
addonce:
        lda znum+1
        and #$10
        bne @cart
        jsr msgs
        .byte "CAN'T STEP OUT OF THE CART", 0
        lda #1
        sta stepfail
        rts
@cart:  ldx nonce
        cpx #4
        bcs @r
        lda znum
        sta once,x
        lda znum+1
        sta once+1,x
        inx
        inx
        stx nonce
        jsr bpget
        ora #BP_ONCE
        jsr bpput
@r:     rts

clear_once:
        ldx #0
@c:     cpx nonce
        bcs @done
        lda once,x
        sta znum
        lda once+1,x
        sta znum+1
        stx zt0
        jsr bpget
        and #<~BP_ONCE
        jsr bpput
        ldx zt0
        inx
        inx
        bne @c
@done:  lda #0
        sta nonce
        rts

; ---------------------------------------------------------------- disk

; the rest of the line -> fname with an EOL; C=1 if none
getname:
        jsr skipsp
        ldy #0
@c:     jsr getc
        beq @end
        sta fname,y
        iny
        cpy #22
        bcc @c
@end:   cpy #0
        beq @none
        lda #$9B
        sta fname,y
        clc
        rts
@none:  jsr msgs
        .byte "WHICH FILE?", 0
        sec
        rts

; entered from a reset, D: comes only with DOSINI: run it once here
dos_ready:
        lda PRAM_FROM
        beq @ok
        lda dosok
        bne @ok
        lda BOOT
        and #1
        beq @nodos
        jsr @ini
        lda #1
        sta dosok
@ok:    clc
        rts
@ini:   jmp (DOSINI)
@nodos: jsr msgs
        .byte "NO DISK BOOTED", 0
        sec
        rts

; IOCB 1 ($10): open fname with ICAX1 = Y
cio_open:
        sty zt3
        ldx #$10
        lda #12                 ; close first
        sta ICCOM,x
        jsr CIOV
        ldx #$10
        lda #3
        sta ICCOM,x
        lda #<fname
        sta ICBAL,x
        lda #>fname
        sta ICBAH,x
        lda zt3
        sta ICAX1,x
        lda #0
        sta ICAX2,x
        jsr CIOV
        cpy #128
        rts                     ; C=1 on error, code in Y

cio_close:
        ldx #$10
        lda #12
        sta ICCOM,x
        jmp CIOV

; read A bytes (1-255, 0 = 256) into iobuf; C=1 on error/EOF, code in Y
cio_get:
        ldx #$10
        sta ICBLL,x
        ldy #0
        cmp #0
        bne @lo
        iny                     ; 0 means 256
@lo:    tya
        sta ICBLH,x
        lda #<iobuf
        sta ICBAL,x
        lda #>iobuf
        sta ICBAH,x
        lda #7
        sta ICCOM,x
        jsr CIOV
        cpy #128
        rts

; write A bytes from iobuf (0 = 256)
cio_put:
        ldx #$10
        sta ICBLL,x
        ldy #0
        cmp #0
        bne @lo
        iny
@lo:    tya
        sta ICBLH,x
        lda #<iobuf
        sta ICBAL,x
        lda #>iobuf
        sta ICBAH,x
        lda #11
        sta ICCOM,x
        jsr CIOV
        cpy #128
        rts

io_error:
        tya
        pha
        jsr cio_close
        jsr msgs
        .byte "DISK ERROR ", 0
        pla
        jmp puthex

; L D:FILE: an Atari DOS binary (segments go to their address & $FFF),
; or a raw 4K image
cmd_load:
        jsr getname
        jcs @r
        jsr dos_ready
        jcs @r
        ldx #$10
        ldy #4
        jsr cio_open
        jcs @err
        lda #2
        jsr cio_get
        jcs @err
        lda iobuf
        and iobuf+1
        cmp #$FF
        beq @seg
        ; raw: those two bytes, then 4094 more
        lda #0
        sta discard
        sta ADRL
        sta ADRH
        lda iobuf
        sta DATA
        lda iobuf+1
        sta DATA
        lda #$FE
        sta iolen
        lda #$0F
        sta iolen+1
        jsr copy_in
        jcs @err
        jmp @done
@seg:   lda #2                  ; start (or another $FFFF)
        jsr cio_get
        jcs @eof
        lda iobuf
        and iobuf+1
        cmp #$FF
        beq @seg
        lda iobuf
        sta zadr
        lda iobuf+1
        sta zadr+1
        lda #2
        jsr cio_get
        jcs @err
        sec                     ; length = end - start + 1
        lda iobuf
        sbc zadr
        sta iolen
        lda iobuf+1
        sbc zadr+1
        sta iolen+1
        inc iolen
        bne @nc
        inc iolen+1
@nc:    lda #1                  ; not cart space (RUNAD, INITAD): skip it
        sta discard
        lda zadr+1
        and #$10
        beq @put
        dec discard
        clc                     ; offset + length must fit the 4K
        lda zadr
        adc iolen
        lda zadr+1
        and #$0F
        adc iolen+1
        cmp #$11
        bcs @big
        bne @put
        lda zadr                ; exactly $1000 is fine only at offset 0
        adc iolen
        bne @big
@put:   lda zadr+1
        and #$0F
        sta ADRH
        lda zadr
        sta ADRL
        jsr copy_in
        bcs @err
        jmp @seg
@big:   jsr cio_close
        jsr msgs
        .byte "SEGMENT RUNS PAST THE 4K", 0
        rts
@eof:   cpy #136
        bne @err
@done:  jsr cio_close
        jsr draw_window
        jsr msgs
        .byte "LOADED", 0
@r:     rts
@err:   jmp io_error

; iolen bytes from IOCB 1 into the image at the pointer
copy_in:
        lda iolen+1
        beq @last
        lda #0
        jsr cio_get
        bcs @r
        ldy #0
@c:     lda iobuf,y
        ldx discard
        bne @c1
        sta DATA
@c1:    iny
        bne @c
        dec iolen+1
        jmp copy_in
@last:  lda iolen
        beq @ok
        jsr cio_get
        bcs @r
        ldy #0
@d:     lda iobuf,y
        ldx discard
        bne @d1
        sta DATA
@d1:    iny
        cpy iolen
        bne @d
@ok:    clc
@r:     rts

; SV D:FILE: the image as an Atari DOS binary at vbase ($9000)
cmd_save:
        jsr getname
        bcs @r
        jsr dos_ready
        bcs @r
        ldx #$10
        ldy #8
        jsr cio_open
        bcs @err
        lda #$FF
        sta iobuf
        sta iobuf+1
        lda #0
        sta iobuf+2
        lda vbase
        sta iobuf+3
        lda #$FF
        sta iobuf+4
        lda vbase
        ora #$0F
        sta iobuf+5
        lda #6
        jsr cio_put
        bcs @err
        lda #0
        sta ADRL
        sta ADRH
        lda #16
        sta zt2
@blk:   ldy #0
@c:     lda DATA
        sta iobuf,y
        iny
        bne @c
        lda #0
        jsr cio_put
        bcs @err
        dec zt2
        bne @blk
        jsr cio_close
        jsr msgs
        .byte "SAVED", 0
@r:     rts
@err:   jmp io_error

; ---------------------------------------------------------------- tables

        .segment "RODATA"

rowlo:
        .repeat ROWS, I
        .byte <(screen + I * 40)
        .endrepeat
rowhi:
        .repeat ROWS, I
        .byte >(screen + I * 40)
        .endrepeat

        .include "tables.inc"
