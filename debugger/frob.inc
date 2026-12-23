; frob registers and the OS locations the debugger uses (docs/design.md)

CTRL     = $80F0        ; W: bit0 DEBUG map, bit1 game ports, bit2 armed
STATUS   = $80F0        ; R
ADRL     = $80F1        ; frob space pointer
ADRH     = $80F2
DATA     = $80F3        ; byte at the pointer, pointer + 1
REQ      = $80F4        ; W: start a request   R: 0 when done
ARG0     = $80F5
ARG1     = $80F6
ARG2     = $80F7
GOUT     = $80F8        ; R: a byte from the game
GIN      = $80F8        ; W: a byte for the game
PORTL    = $80F9
PORTH    = $80FA

PRAM_CTRL  = $80E0      ; CTRL bits to keep in the user map
PRAM_FROM  = $80E1      ; 1: entered from a reset (D: not set up yet)
PRAM_MAGIC = $80E2      ; $A5 once the debugger has set PRAM up

C_DEBUG  = $01
C_PORTS  = $02
C_ARMED  = $04

S_BUSY   = $80
S_STOP   = $40
S_POWER  = $20
S_GOUT   = $10
S_GROOM  = $08

R_STOP   = 1
R_GO     = 2
R_RESET  = 3
R_PEEK   = 4
R_POKE   = 5
R_SETREG = 6

I_A      = 0
I_S      = 3
I_PCL    = 5
I_WHY    = 7
I_PEEK   = 8
I_THEADL = 9
I_THEADH = 10
I_STOPS  = 11
I_RAM    = $80

BP_USER  = $01
BP_ONCE  = $02

; OS
WARMST   = $08
BOOT     = $09
DOSVEC   = $0A
DOSINI   = $0C
ATRACT   = $4D
SDMCTL   = $022F
SDLSTL   = $0230
SSKCTL   = $0232
COLOR1   = $02C5
COLOR2   = $02C6
COLOR4   = $02C8
CHBAS    = $02F4
CH       = $02FC
ICCOM    = $0342
ICSTA    = $0343
ICBAL    = $0344
ICBAH    = $0345
ICBLL    = $0348
ICBLH    = $0349
ICAX1    = $034A
ICAX2    = $034B
COLPF1   = $D017
COLPF2   = $D018
COLBK    = $D01A
CONSOL   = $D01F
KBCODE   = $D209
SKSTAT   = $D20F
SKCTL    = $D20F
DMACTL   = $D400
DLISTL   = $D402
CHBASE   = $D409
CIOV     = $E456
