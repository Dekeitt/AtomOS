; AtomOS H05, W65C02. 2 KiB: eight records, ROM and loadable applications,
; one calling convention (ABI), and a structured, bounded interpreter.
; Shares keyboard, glyphs and font with H04; everything else is its own.
OLED_CMD = $6000
OLED_DATA = $6001
.include "via.asm"
NOTES = 8                  ; records, 128 B of NVRAM each (two copies)
MAX = $3c                  ; bytes per record
MAGIC = $d8                ; CLD: first byte of a native program

PTR = $00                  ; NVRAM copy in use
TXT = $02                  ; text to draw; the entry of an application
REC = $04                  ; RAM image of a record: published marker,
GEN = $05                  ; generation,
LEN = $06                  ; length,
SUM = $07                  ; checksum
NOTE = $08                 ; and MAX bytes of contents
OUTPOS = $44               ; next output cell, 0..63
GLYPH = $45
K_MASK = $47
KEY = $48
DIRTY = $49                ; '+' saved, '*' modified
ACTIVE = $4a               ; low address of the copy in force
CUR = $4b                  ; record in RAM, 0..7
ACC = $4c                  ; accumulator / left operand
RIGHT = $4d                ; right operand
C_OP = $4e
C_RES = $4f
C_FLAG = $50               ; 0 typing, 1 result, 2 error
IP = $51
RUN_SP = $52
STEP = $53
START = $55
VARS = $56                 ; A..Z

; Low-power profile only; see power.asm.
IDLE = $70                 ; 65 ms shots left with the display lit, 16 bits;
REST = $02                 ; from REST*256, 33.6 s at 1 MHz. High byte 0: dark
SLEEP = $03                ; bytes of display_table that switch it off,
CONFIG = $1b               ; that configure it dark,
WAKE = $1c                 ; and that also light it

.org ROM_BASE
reset:
    sei
    cld
    ldx #$ff
    txs
    jsr keyboard_init
.if POWER
    ldy #CONFIG
    jsr display_send
.else
    ldx #$00
display_init:
    lda oled_config,x
    sta OLED_CMD
    inx
    cpx #$19
    bne display_init
.endif
    ldy #$02               ; the only page not drawn below; display still off
    jsr clear_page
    lda #$00
    jsr load

; -------- shell: the note stays on screen while applications change --------
home:
    lda #$00
    jsr title
    lda #$03
home_menu:
    pha
    jsr header
    pla
    pha
    clc
    adc #$04
    tay
    jsr line
    pla
    dec a
    bne home_menu
    lda #$af
    sta OLED_CMD
home_key:
    jsr keyboard_get
    sec
    sbc #'1'
    cmp #$03
    bcc launch
    sbc #$10               ; 'A' - '1'
    cmp #NOTES
    bcs home_key
    jsr select
    bra home_key
launch:
    inc a
    jsr title
    ldy #$05
    jsr line
    jsr out_clear
    jsr enter
    bra home
enter:
    jmp (TXT)

; Table entry -> three texts, immediately followed by the code. Home has two.
apps:
    .word app_home,app_notes,app_run,app_calc
app_home:
    .text "ATOMOS 8BIT"
    .text "1-3 OPEN  A-H SELECT NOTE"
header:
    asl a
    tax
    lda apps,x
    sta TXT
    lda apps+1,x
    sta TXT+1
    rts
title:
    jsr header
    ldy #$00
    jsr line
    ldy #$01
    jsr line
status:
    ldy #$00
    ldx #$78
    jsr oled_pos
    lda CUR
    clc
    adc #'A'
    jsr oled_glyph
    lda DIRTY
    jmp oled_glyph

; -------- records: two copies each, publish last. Record A is H01/H04's --------
.if POWER
; C=1: nothing left to save.
commit:
    lda DIRTY
    lsr a
    bcs commit_end
    jsr save
    lda DIRTY
    lsr a
commit_end:
    rts
.endif
; A = record. Unsaved work is committed before the buffer is replaced.
; POWER: if it cannot be committed, the buffer and the selection stay.
select:
    pha
.if POWER
    jsr commit
    pla
    bcc commit_end
.else
    lda DIRTY
    lsr a
    bcs select_clean
    jsr save
select_clean:
    pla
.endif
    cmp CUR
    beq select_end
load:
    sta CUR
    lsr a
    ora #$80
    sta PTR+1
    lda #$00
    ror a
    ora #$40
    sta PTR                ; second copy first, so that the first one can win
    sta ACTIVE
    stz REC
    stz GEN
    stz LEN
load_copy:
    jsr valid
    bne load_next
    lda REC
    beq load_take          ; nothing better yet
    ldy #$01
    lda GEN                ; second copy wins only if 1..127 ahead, as in H01
    sec
    sbc (PTR),y
    beq load_take
    bpl load_next
load_take:
    lda PTR
    sta ACTIVE
    ldy #$02
    lda (PTR),y
    clc
    adc #$03
    tay
load_byte:
    lda (PTR),y
    sta REC,y
    dey
    bpl load_byte
load_next:
    lda PTR
    eor #$40
    sta PTR
    and #$40
    beq load_copy
    lda #'+'
    sta DIRTY
draw_note:
    ldy #$03
    jsr clear_page
    iny
    jsr clear_page
    ldx #$00
draw_cell:
    cpx LEN
.if POWER
    bcs save_status        ; status itself is out of reach
.else
    bcs status
.endif
    lda NOTE,x
    jsr note_cell
    inx
    bra draw_cell

; Z=1 if the copy at PTR is published, bounded and its XOR is zero.
valid:
    lda (PTR)
    cmp #$a5
    bne valid_end
    ldy #$02
    lda (PTR),y
    cmp #$3d
    bcs valid_long
    adc #$03
    tay
    lda #$00
valid_byte:
    eor (PTR),y
    dey
    bne valid_byte
    tax
valid_end:
    rts
valid_long:
    lda #$01
select_end:
    rts

; Invalidate the other copy, write it whole, publish: LEN+5 byte writes.
; POWER: every byte is read back; the copy in force changes only at the end.
save:
    lda ACTIVE
    eor #$40
.if POWER
.else
    sta ACTIVE
.endif
    sta PTR
    inc GEN
    stz SUM
    lda LEN
    clc
    adc #$03
    tax
    tay
    lda #$00
    sta (PTR)
save_sum:
    eor REC,y
    dey
    bne save_sum
    sta SUM
    txa
    tay
save_byte:
    lda REC,y
    sta (PTR),y
.if POWER
    cmp (PTR),y
    bne save_failed
.endif
    dey
    bne save_byte
    lda #$a5
    sta (PTR)
.if POWER
    cmp (PTR)
    bne save_failed
    lda PTR
    sta ACTIVE
.endif
    lda #'+'
save_end:
    sta DIRTY
save_status:
    jmp status
.if POWER
save_failed:
    dec GEN
    lda #'X'
    bra save_end
.endif

; Z=1 if the buffer holds a native program. Not typable: keys are below $60.
native:
    lda LEN
    beq native_no
    lda NOTE
    cmp #MAGIC
    rts
native_no:
    inc a
    rts

; -------- 1 NOTES --------
app_notes:
    .text "1 NOTES"
    .text "ENTER SAVE  ESC HOME"
    .text "BKSP ERASE  DEL CLEAR"
notes_key:
    jsr keyboard_get
    cmp #$1b
    beq notes_end
    cmp #$0d
    beq notes_save
    cmp #$7f
    beq notes_clear
    jsr native
    beq notes_key          ; only DEL may touch machine code
    ldx LEN
    lda KEY
    cmp #$08
    beq notes_erase
    cpx #MAX
    bcs notes_key
    sta NOTE,x
    inc LEN
    bra notes_cell
notes_erase:
    dex
    bmi notes_key
    stx LEN
    lda #' '
notes_cell:
    jsr note_cell
notes_dirty:
    lda #'*'
    cmp DIRTY
    beq notes_key
    sta DIRTY
    jsr status
    bra notes_key
notes_clear:
    stz LEN
    jsr draw_note
    bra notes_dirty
notes_save:
    jsr save
    bra notes_key
notes_end:
    rts

; -------- 2 RUN --------
app_run:
    .text "2 RUN"
    .text "ENTER RUN  ESC HOME"
    .text "=A []+-*/< $HH 'C .!? "T" @N"
run_key:
    jsr keyboard_get
    cmp #$1b
    beq notes_end
    cmp #$0d
    bne run_key
    jsr run
    bra run_key

run:
    jsr out_clear
    tsx
    stx RUN_SP
    lda CUR
    sta START
    stz STEP
    stz STEP+1
    ldx #$1a
run_zero:
    stz VARS-1,x
    dex
    bne run_zero
    stz ACC
    bra run_record
; Continue in record A, text or native; A..Z are kept. Never returns to the
; caller: when the last record ends, control goes back to RUN.
chain:
    jsr select
.if POWER
    lda DIRTY
    lsr a
    bcc stop               ; could not leave this record
.endif
run_record:
    ldx RUN_SP             ; forget open loops and any caller
    txs
    stz IP
    jsr native
    bne step
    jsr NOTE               ; runs in place, no copy
    bra stop

; Characters are instructions. Bounded: 65,536 steps without reading a key,
; no access to memory other than A..Z, any error stops and shows its place.
run_budget:
    stz STEP
    stz STEP+1
step:
    inc STEP
    bne step_go
    ldx K_ORB              ; any key held stops a long run
    inx
    bne stop
    inc STEP+1
    beq error_time
step_go:
    jsr fetch
    bcs finish
    tay
    eor #$30
    cmp #$0a
    bcc set_acc            ; 0..9
    tya
    jsr letter
    bcs step_symbol
    lda VARS,x             ; A..Z
set_acc:
    sta ACC
    bra step
step_symbol:
    tya
    ldx #$0a
step_find:
    cmp symbols,x
    beq step_found
    dex
    bpl step_find
    jsr operand            ; + - * / < take a variable, or 1
    sta RIGHT
    tya
    jsr arith
    bcc set_acc
    bra error
step_found:
    txa
    asl a
    tax
    jmp (handlers,x)
symbols:
    .byte ' ','@','"','$',$27,'?','!','[',']','=','.'
handlers:
    .word step,op_chain,op_text,op_number,op_quote,op_key,op_char,op_open,op_close,op_store,op_hex

finish:
    tsx
    cpx RUN_SP
    bne error_syntax       ; '[' without ']'
stop:
    ldx RUN_SP
    txs
    lda START
    cmp CUR
    beq run_end
    jmp load               ; back to the record that was started
error_time:
    lda #'T'
    bra error
error_syntax:
    lda #'S'
error:                     ; the failing record stays selected and visible
    ldx RUN_SP
    txs
    pha
    lda OUTPOS
    cmp #$39               ; keep "ERR X HH" whole: eight cells or a new page
    bcc error_fits
    jsr out_clear
error_fits:
    jsr out_err
    pla
    jsr out
    jsr space
    lda IP
    dec a
    jmp hex
run_end:
    rts

op_hex:
    lda ACC
    jsr hex
    bra step_near
op_char:
    lda ACC
    jsr out
    bra step_near
op_key:
    jsr keyboard_get
    cmp #$1b
    beq stop
    sta ACC
    jmp run_budget
op_quote:
    jsr fetch
    bcs error_syntax
    sta ACC
    bra step_near
op_store:
    jsr variable
    bcs error_syntax
    lda ACC
    sta VARS,x
    bra step_near
op_open:
    lda ACC
    beq skip
    lda IP
    pha
    bra step_near
op_close:
    tsx
    cpx RUN_SP
    beq error_syntax       ; ']' without '['
    pla
    ldx ACC
    beq step_near
    sta IP
    pha
step_near:
    jmp step
skip:
    ldy #$01               ; ACC is zero: go past the matching ']'
skip_next:
    jsr fetch
    bcs error_far
    cmp #$27               ; brackets inside 'C and "TEXT" are not brackets
    bne skip_quote
    jsr fetch
    bcc skip_next
    bra error_far
skip_quote:
    cmp #'"'
    bne skip_open
skip_text:
    jsr fetch
    bcs error_far
    cmp #'"'
    bne skip_text
    bra skip_next
skip_open:
    cmp #'['
    bne skip_close
    iny
skip_close:
    cmp #']'
    bne skip_next
    dey
    bne skip_next
    bra step_near
op_text:
    jsr fetch
    bcs error_far
    cmp #'"'
    beq step_near
    jsr out
    bra op_text
op_number:
    jsr op_digit
    jsr op_digit
    bra step_near
op_digit:
    jsr fetch
    bcs error_far
    jsr hexval
    bcs error_far
    ldx #ACC
    jmp shift
op_chain:                  ; continue in another record; A..Z are kept
    jsr variable
    bcs error_far
    cpx #NOTES
    bcs error_far
    txa
    jmp chain
error_far:
    jmp error_syntax

; A = next character, C=1 past the end. Always advances. X destroyed.
fetch:
    ldx IP
    inc IP
    cpx LEN
    lda NOTE,x
    rts
; Next character as a variable: X = 0..25, C=1 if it is not one.
variable:
    jsr fetch
    bcs letter_end
letter:
    sec
    sbc #'A'
    cmp #$1a
    tax
letter_end:
    rts
operand:
    jsr variable
    lda VARS,x
    bcc operand_end
    dec IP                 ; not a letter: leave it for the next step
    lda #$01
operand_end:
    rts

; ACC <A> RIGHT, A one of + - * / <. C=0, A = result; C=1, A = 'Z' or 'S'.
arith:
    cmp #'+'
    beq add
    cmp #'-'
    beq subtract
    cmp #'*'
    beq multiply
    cmp #'/'
    beq divide
    cmp #'<'
    bne arith_unknown
    lda ACC
    cmp RIGHT
    lda #$00
    rol a
    eor #$01
    rts
add:
    lda ACC
    clc
    adc RIGHT
    clc
    rts
subtract:
    lda ACC
    sec
    sbc RIGHT
    clc
    rts
multiply:                  ; shift and add, eight rounds; ACC and RIGHT survive
    lda RIGHT
    sta GLYPH
    lda #$00
    ldx #$08
multiply_bit:
    asl a
    asl GLYPH
    bcc multiply_next
    clc
    adc ACC
multiply_next:
    dex
    bne multiply_bit
    clc
    rts
divide:                    ; by subtraction: smaller, and faster on average
    lda RIGHT
    beq divide_zero
    ldx #$ff
    lda ACC
    sec
divide_next:
    inx
    sbc RIGHT
    bcs divide_next
    txa
    rts
divide_zero:
    lda #'Z'
    sec
    rts
arith_unknown:
    lda #'S'
    sec
    rts

; Hexadecimal digit in A: C=0 and its value, C=1 if it is not one.
hexval:
    sec
    sbc #'0'
    cmp #$0a
    bcc hexval_end
    sbc #$07
    cmp #$0a
    bcc hexval_bad
    cmp #$10
hexval_end:
    rts
hexval_bad:
    sec
    rts
; Shift the digit in A into the page zero byte at X.
shift:
    asl $00,x
    asl $00,x
    asl $00,x
    asl $00,x
    ora $00,x
    sta $00,x
    rts

; -------- 3 CALCULATOR --------
app_calc:
    .text "3 CALCULATOR HEX"
    .text "ENTER =  DEL CLEAR  ESC HOME"
    .text "0-9 A-F  + - * / <"
calc_clear:
    jsr calc_reset
calc_key:
    jsr keyboard_get
    cmp #$1b
    beq calc_end
    cmp #$7f
    beq calc_clear
    cmp #$0d
    beq calc_equal
    cmp #'='
    beq calc_equal
    jsr hexval
    bcc calc_digit
    lda KEY
    jsr arith              ; is it an operator?
    bcc calc_operator
    cmp #'S'
    beq calc_key
calc_operator:
    lda C_FLAG
    bne calc_chain
    jsr calc_result        ; a pending operation is applied first
calc_chain:
    lda C_FLAG
    lsr a
    bcc calc_key           ; after an error only a digit or DEL goes on
    lda C_RES
    ldx KEY
    jsr calc_draw
    bra calc_key
calc_equal:
    jsr calc_result
    bra calc_key
calc_digit:
    pha
    lda C_FLAG
    beq calc_append
    jsr calc_reset
calc_append:
    pla
    ldx #RIGHT
    jsr shift
    ldx #$05               ; only the two cells that change
    stx OUTPOS
    jsr hex
    bra calc_key
calc_end:
    rts

calc_reset:
    lda #$00
    ldx #'+'
calc_draw:                 ; A = left operand, X = operator
    sta ACC
    stx C_OP
    stz RIGHT
    stz C_FLAG
    jsr out_clear
    lda ACC
    jsr hex
    jsr space
    lda C_OP
    jsr out
    jsr space
    lda RIGHT
    bra hex
calc_result:
    lda #$07
    sta OUTPOS
    jsr space
    lda #'='
    jsr out
    jsr space
    lda C_OP
    jsr arith
    bcs calc_error
    sta C_RES
    ldx #$01
    stx C_FLAG
    bra hex
calc_error:
    lda #$02
    sta C_FLAG
out_err:
    lda #'E'
    jsr out
    lda #'R'
    jsr out
    lda #'R'
    jsr out
space:
    lda #' '
    bra out

; -------- output: 64 cells on pages 6 and 7, cleared when full --------
hex:
    pha
    lsr a
    lsr a
    lsr a
    lsr a
    jsr nibble
    pla
    and #$0f
nibble:
    cmp #$0a
    bcc digit
    adc #$06
digit:
    adc #'0'
out:
    ldx OUTPOS
    cpx #$40
    bcc out_cell
    pha
    jsr out_clear
    pla
    ldx #$00
out_cell:
    inc OUTPOS
    ldy #$06
    bra cell
out_clear:
    stz OUTPOS
    ldy #$06
    jsr clear_page
    iny
    bra clear_page

; -------- display: each byte of a row is written once --------
note_cell:
    ldy #$03
; A = character, X = cell 0..63 from page Y. X is preserved.
cell:
    pha
    phx
    txa
    and #$20
    beq cell_row
    iny
cell_row:
    txa
    asl a
    asl a
    and #$7f
    tax
    jsr oled_pos
    plx
    pla
    bra oled_glyph
; Text at TXT on page Y, padded with blanks. TXT ends after the text.
line:
    ldx #$00
    jsr oled_pos
    ldx #$80
line_next:
    lda (TXT)
    pha
    inc TXT
    bne line_glyph
    inc TXT+1
line_glyph:
    and #$7f
    jsr oled_glyph
    dex
    dex
    dex
    dex
    pla
    bpl line_next
    bra clear_byte
clear_page:                ; Y is preserved
    ldx #$00
    jsr oled_pos
    ldx #$80
clear_byte:
    stz OLED_DATA
    dex
    bne clear_byte
    rts

.include "glyph.asm"
.if POWER
.include "power.asm"
.else
.include "oled_config.asm"
.include "keyboard.asm"
.endif
body_end:

; -------- ABI v1: fixed addresses, independent of the size of the ROM --------
; A in, A out. A, X, Y and flags are destroyed. New calls go below ABI_KEY.
.org $ffe5
ABI:
ABI_KEY:
    jmp keyboard_get       ; wait for a key: A = ASCII
ABI_OUT:
    jmp out                ; draw A in the output area, at OUTPOS
ABI_HEX:
    jmp hex                ; the same, A as two digits
ABI_CLEAR:
    jmp out_clear          ; empty the output area
ABI_SAVE:
    jmp save               ; commit LEN bytes of NOTE to this record
ABI_CHAIN:
    jmp chain              ; A = record 0..7: run it instead, does not return
ABI_ARITH:
    jmp arith              ; ACC <A> RIGHT: C=0 result, C=1 error
    .word reset,reset,reset
