; AtomOS H01, W65C02. Native ROM; no external firmware.
; All mutable state is in zero page except the hardware stack.
ACIA = $4000
DATA = $4001
PORT = $8000
MAX = $3c
LEN = $00
ACTIVE = $01
GEN = $02
PTR = $03
SUM = $05
COUNT = $06
ACC = $07
NOTE = $08

.if OLED
OUTPOS = $44
GLYPH = $45
.if SPI
VIA = $6000
DDRB = $6002
MODE = $47
SHIFT = $48
.else
OLED_CMD = $6000
OLED_DATA = $6001
.endif
.endif

.if DESKTOP
K_ORB = $7000
K_ORA = $7001
K_DDRB = $7002
K_DDRA = $7003
K_T1CL = $7004
K_T1CH = $7005
K_IFR = $700d
K_ACR = $700b
K_PCR = $700c
K_IER = $700e
K_MASK = $47
KEY = $48
DIRTY = $49
C_LEFT = $4a
C_RIGHT = $4b
C_OP = $4c
C_RES = $4d
C_FLAG = $4e
.endif

.org ROM_BASE
reset:
    sei
    cld
    ldx #$ff
    txs
.if DESKTOP
    jsr keyboard_init
.else
    lda #$03
    sta ACIA
    lda #$95
    sta ACIA
.endif
    stz LEN
    stz GEN
    lda #$ff
    sta ACTIVE
    stz PTR
    lda #$80
    sta PTR+1
.if OLED
    jsr oled_init
.endif
    jsr valid
    bcc second
    jsr restore
second:
    lda #$40
    sta PTR
    jsr valid
    bcc ready
    lda ACTIVE
    bmi use_second
    ldy #$01
    lda (PTR),y
    sec
    sbc GEN
    beq ready
    bmi ready
use_second:
    jsr restore

ready:
.if DESKTOP
    jmp desk_boot
.else
.if OLED
    jsr oled_restore
.endif
prompt:
    jsr newline
    lda #$3e
    jsr putc
    jsr getc
    cmp #$65
    beq edit
    cmp #$72
    beq read
    cmp #$73
.if OLED
    bne not_save
    jmp save_cmd
not_save:
    cmp #$78
    bne not_exec
    jmp execute_cmd
not_exec:
.else
    beq save_cmd
    cmp #$78
    beq execute_cmd
.endif
    cmp #$3f
    bne prompt
    ldx #$00
help_loop:
    lda help,x
    beq prompt
    jsr putc
    inx
    bra help_loop
help:
    .byte $65,$20,$72,$20,$73,$20,$78,$20,$3f,$00

edit:
    jsr newline
    stz LEN
.if OLED
    jsr oled_edit
.endif
edit_next:
    jsr getc
    cmp #$0d
    beq prompt
    cmp #$08
    beq erase
    cmp #$7f
    beq erase
    cmp #$20
    bcc edit_next
    cmp #$7f
    bcs edit_next
    ldx LEN
    cpx #MAX
    bcs edit_next
    sta NOTE,x
    inc LEN
    jsr putc
.if OLED
    jsr oled_note_cell
.endif
    bra edit_next
erase:
    lda LEN
    beq edit_next
    dec LEN
.if OLED
    ldx LEN
    lda #$20
    jsr oled_note_cell
.endif
    lda #$08
    jsr putc
    lda #$20
    jsr putc
    lda #$08
    jsr putc
    bra edit_next

read:
    jsr newline
    ldx #$00
read_next:
    cpx LEN
    bne read_byte
    jmp prompt
read_byte:
    lda NOTE,x
    jsr putc
    inx
    bra read_next
save_cmd:
    jsr save
.if OLED
    lda #$2b
    jsr oled_indicator
.endif
    lda #$2b
    jsr putc
    jmp prompt
execute_cmd:
    jsr newline
.if OLED
    jsr oled_run
.endif
    jsr execute
    jmp prompt

.endif

; Check the record at PTR: marker, length, XOR generation/len/payload.
; C=1 means valid. Requires PTR high = $80. No RAM note is modified.
valid:
    ldy #$00
    lda (PTR),y
    cmp #$a5
    bne invalid
    iny
    lda (PTR),y
    sta SUM
    iny
    lda (PTR),y
    cmp #$3d
    bcs invalid
    clc
    adc #$04
    sta COUNT
    lda (PTR),y
    eor SUM
    iny
    iny
valid_next:
    cpy COUNT
    beq valid_sum
    eor (PTR),y
    iny
    bra valid_next
valid_sum:
    ldy #$03
    cmp (PTR),y
    bne invalid
    sec
    rts
invalid:
    clc
    rts

restore:
    lda PTR
    sta ACTIVE
    ldy #$01
    lda (PTR),y
    sta GEN
    iny
    lda (PTR),y
    sta LEN
    ldy #$04
    ldx #$00
restore_next:
    cpx LEN
    beq restored
    lda (PTR),y
    sta NOTE,x
    iny
    inx
    bra restore_next
restored:
    rts

; Commit order: invalidate other slot, generation, length, payload,
; checksum, publish marker. Old slot never written.
save:
    lda ACTIVE
    eor #$40
    and #$40
    sta PTR
    ldy #$00
    lda #$00
    sta (PTR),y
    inc GEN
    iny
    lda GEN
    sta (PTR),y
    iny
    eor LEN
    sta SUM
    lda LEN
    sta (PTR),y
    ldy #$04
    ldx #$00
save_next:
    cpx LEN
    beq save_sum
    lda NOTE,x
    sta (PTR),y
    eor SUM
    sta SUM
    iny
    inx
    bra save_next
save_sum:
    ldy #$03
    lda SUM
    sta (PTR),y
    ldy #$00
    lda #$a5
    sta (PTR),y
    lda PTR
    sta ACTIVE
    rts

; Bounded straight-line accumulator language. 0-9 set, + and - wrap,
; '.' emits two hex digits, '!' emits ASCII accumulator; others ignored.
execute:
    stz ACC
    ldx #$00
exec_next:
    cpx LEN
    beq exec_done
    lda NOTE,x
    cmp #$2b
    beq exec_inc
    cmp #$2d
    beq exec_dec
    cmp #$2e
    beq exec_hex
    cmp #$21
    beq exec_char
    sec
    sbc #$30
    cmp #$0a
    bcs exec_step
    sta ACC
exec_step:
    inx
    bra exec_next
exec_inc:
    inc ACC
    bra exec_step
exec_dec:
    dec ACC
    bra exec_step
exec_hex:
    lda ACC
    lsr a
    lsr a
    lsr a
    lsr a
    jsr nibble
    lda ACC
    and #$0f
    jsr nibble
    bra exec_step
exec_char:
    lda ACC
.if OLED
    jsr oled_output
.else
    jsr putc
.endif
    bra exec_step
exec_done:
    rts
nibble:
    cmp #$0a
    bcc digit
    adc #$06
digit:
    adc #$30
.if OLED
    jmp oled_output
.else
    jmp putc
.endif

.if DESKTOP
.include "desktop.asm"
.else
; Receive IRQ wakes WAI with I=1; no context save, no periodic tick.
getc:
    lda ACIA
    lsr a
    bcs received
    wai
    bra getc
received:
    lda DATA
    rts
; Preserve A and X; Y untouched. TX polling only during output.
putc:
    pha
tx_wait:
    lda ACIA
    and #$02
    beq tx_wait
    pla
    sta DATA
    rts
newline:
    lda #$0d
    jsr putc
    lda #$0a
    jmp putc
.endif
.if OLED
.include "oled.asm"
.endif
body_end:
.org $fffa
    .word reset,reset,reset
