HOME_TITLE = $00
HOME_NOTES = $13
HOME_CALC = $1c
HOME_RUN = $2a
NOTES_TITLE = $35
NOTES_HELP = $3b
NOTES_HELP2 = $50
PROGRAM_TITLE = $66
PROGRAM_HELP = $6e
PROGRAM_TOKENS = $82
PROGRAM_OUTPUT = $8e
CALC_TITLE = $95
CALC_HELP = $a4
CALC_HELP2 = $b5
; AtomOS H04: native desktop and passive keyboard, no ACIA in this profile.
; VIA port A selects columns, port B reads rows; CA1 falling any-row signal.
keyboard_init:
    lda #$7f
    sta K_IER
    stz K_ACR
    stz K_PCR
    stz K_DDRB
    stz K_ORA
    lda #$ff
    sta K_DDRA
    lda #$82
    sta K_IER
    rts

keyboard_get:
key_wait:
    stz K_ORA                ; all columns low, clear old CA1 flag
    lda K_ORB
    cmp #$ff
    bne key_down
    wai                      ; latched CA1 holds masked IRQ until wake
    bra key_wait
key_down:
    jsr debounce
    lda K_ORB
    cmp #$ff
    beq key_wait
    lda #$fe
    sta K_MASK
    ldx #$00
scan_col:
    lda K_MASK
    sta K_ORA
    nop
    lda K_ORB
    cmp #$ff
    bne scan_row
    txa
    clc
    adc #$08
    tax
    sec
    rol K_MASK
    bcs scan_col
    bra key_wait
scan_row:
    lsr a
    bcc key_found
    inx
    bra scan_row
key_found:
    lda keymap,x
    sta KEY
    stz K_ORA
    lda #$01
    sta K_PCR                ; CA1 rising edge on release
key_release:
    lda #$02
    sta K_IFR                ; acknowledge before checking level (no lost wake)
    lda K_ORB
    cmp #$ff
    beq release_debounce
    wai
    bra key_release
release_debounce:
    jsr debounce
    lda K_ORB
    cmp #$ff
    bne key_release
    stz K_PCR                ; restore falling edge for next key
    lda KEY
    rts
; ~10 ms at 1 MHz using a one-shot VIA T1, no busy loop or scheduler tick.
; Only T1 IRQ is enabled while debouncing; CA1 latches but cannot wake.
debounce:
    lda #$02
    sta K_IER
    lda #$c0
    sta K_IER
    lda #$10
    sta K_T1CL
    lda #$27
    sta K_T1CH
debounce_wait:
    wai
    lda K_IFR
    and #$40
    beq debounce_wait
    lda K_T1CL               ; acknowledge T1 interrupt
    lda #$40
    sta K_IER
    lda #$82
    sta K_IER
    rts
keymap:
    .byte $31,$32,$33,$34,$35,$36,$37,$38
    .byte $39,$30,$41,$42,$43,$44,$45,$46
    .byte $47,$48,$49,$4a,$4b,$4c,$4d,$4e
    .byte $4f,$50,$51,$52,$53,$54,$55,$56
    .byte $57,$58,$59,$5a,$20,$2e,$2c,$3f
    .byte $2b,$2d,$2a,$2f,$3d,$21,$3a,$3b
    .byte $5b,$5d,$28,$29,$3c,$3e,$23,$24
    .byte $40,$5f,$22,$27,$1b,$0d,$08,$7f

; -------- desktop shells: all views use the same direct OLED primitives --------
desk_boot:
    lda #$2b
    sta DIRTY
    jsr desk_home_draw
    lda #$af
    sta OLED_CMD
    bra home_wait
desk_home:
    jsr desk_home_draw
    bra home_wait
desk_home_draw:
    jsr desk_clear
    ldy #$00
    ldx #HOME_TITLE
    jsr oled_text
    ldy #$02
    ldx #HOME_NOTES
    jsr oled_text
    ldy #$03
    ldx #HOME_CALC
    jsr oled_text
    ldy #$04
    ldx #HOME_RUN
    jmp oled_text
home_wait:
    jsr keyboard_get
    cmp #$31
    bne home_not_notes
    jmp desk_notes
home_not_notes:
    cmp #$32
    bne home_not_calc
    jmp desk_calc
home_not_calc:
    cmp #$33
    bne home_wait
    jmp desk_program

desk_clear:
    ldy #$00
desk_clear_next:
    jsr oled_clear_page
    iny
    cpy #$08
    bne desk_clear_next
    rts

desk_notes:
    jsr desk_clear
    ldy #$00
    ldx #NOTES_TITLE
    jsr oled_text
    ldy #$01
    ldx #NOTES_HELP
    jsr oled_text
    ldy #$02
    ldx #NOTES_HELP2
    jsr oled_text
    jsr oled_restore
notes_wait:
    jsr keyboard_get
    cmp #$1b
    bne notes_not_home
    jmp desk_home
notes_not_home:
    cmp #$0d
    beq notes_save
    cmp #$08
    beq notes_backspace
    cmp #$7f
    beq notes_delete
    cmp #$20
    bcc notes_wait
    ldx LEN
    cpx #MAX
    bcs notes_wait
    sta NOTE,x
    inc LEN
    jsr oled_note_cell
    jsr mark_dirty
    bra notes_wait
notes_backspace:
    lda LEN
    beq notes_wait
    dec LEN
    ldx LEN
    lda #$20
    jsr oled_note_cell
    jsr mark_dirty
    bra notes_wait
notes_delete:
    lda LEN
    beq notes_wait
    stz LEN
    ldy #$03
    jsr oled_clear_page
    iny
    jsr oled_clear_page
    jsr mark_dirty
    bra notes_wait
notes_save:
    jsr save
    lda #$2b
    sta DIRTY
    jsr oled_indicator
    bra notes_wait
mark_dirty:
    lda DIRTY
    cmp #$2a
    beq already_dirty
    lda #$2a
    sta DIRTY
    jmp oled_indicator
already_dirty:
    rts

desk_program:
    jsr desk_clear
    ldy #$00
    ldx #PROGRAM_TITLE
    jsr oled_text
    ldy #$01
    ldx #PROGRAM_HELP
    jsr oled_text
    ldy #$02
    ldx #PROGRAM_TOKENS
    jsr oled_text
    ldy #$05
    ldx #PROGRAM_OUTPUT
    jsr oled_text
    jsr oled_restore
program_wait:
    jsr keyboard_get
    cmp #$1b
    bne program_not_home
    jmp desk_home
program_not_home:
    cmp #$0d
    bne program_wait
    jsr oled_run
    jsr execute
    bra program_wait

; -------- hexadecimal calculator, bounded 8-bit operations --------
desk_calc:
    jsr desk_clear
    ldy #$00
    ldx #CALC_TITLE
    jsr oled_text
    ldy #$01
    ldx #CALC_HELP
    jsr oled_text
    ldy #$02
    ldx #CALC_HELP2
    jsr oled_text
calc_clear:
    stz C_LEFT
    stz C_RIGHT
    stz C_RES
    stz C_FLAG
    lda #$20
    sta C_OP
calc_refresh:
    jsr calc_draw
calc_wait:
    jsr keyboard_get
    cmp #$1b
    bne calc_not_home
    jmp desk_home
calc_not_home:
    cmp #$7f
    beq calc_clear
    cmp #$0d
    beq calc_equal
    cmp #$3d
    beq calc_equal
    cmp #$2b
    beq calc_operator
    cmp #$2d
    beq calc_operator
    cmp #$2a
    beq calc_operator
    cmp #$2f
    beq calc_operator
    ; Decode an input hex digit.
    cmp #$30
    bcc calc_wait
    cmp #$3a
    bcc calc_numeric
    cmp #$41
    bcc calc_wait
    cmp #$47
    bcs calc_wait
    sec
    sbc #$37
    bra calc_digit
calc_numeric:
    sec
    sbc #$30
calc_digit:
    sta KEY
    lda C_FLAG
    beq calc_append
    stz C_FLAG
    stz C_LEFT
    stz C_RIGHT
    lda #$20
    sta C_OP
calc_append:
    lda C_RIGHT
    asl a
    asl a
    asl a
    asl a
    ora KEY
    sta C_RIGHT
    bra calc_refresh
calc_operator:
    pha
    lda C_FLAG
    cmp #$01
    bne calc_op_right
    lda C_RES
    bra calc_op_move
calc_op_right:
    lda C_RIGHT
calc_op_move:
    sta C_LEFT
    stz C_RIGHT
    stz C_FLAG
    pla
    sta C_OP
    bra calc_refresh
calc_equal:
    lda C_OP
    cmp #$2b
    beq calc_add
    cmp #$2d
    beq calc_sub
    cmp #$2a
    beq calc_mul
    cmp #$2f
    beq calc_div
    lda C_RIGHT
    bra calc_publish
calc_add:
    lda C_LEFT
    clc
    adc C_RIGHT
    bra calc_publish
calc_sub:
    lda C_LEFT
    sec
    sbc C_RIGHT
    bra calc_publish
calc_mul:
    ldx C_RIGHT
    lda #$00
mul_test:
    cpx #$00
    beq calc_publish
    clc
    adc C_LEFT
    dex
    bra mul_test
calc_div:
    lda C_RIGHT
    beq calc_div_zero
    ldx #$00
    lda C_LEFT
div_next:
    cmp C_RIGHT
    bcc div_done
    sbc C_RIGHT
    inx
    bra div_next
div_done:
    txa
calc_publish:
    sta C_RES
    lda #$01
    sta C_FLAG
    jmp calc_refresh
calc_div_zero:
    lda #$02
    sta C_FLAG
    jmp calc_refresh

; Redraw only the expression and result cells; not the entire display.
calc_draw:
    ldy #$04
    ldx #$00
    jsr oled_pos
    lda C_LEFT
    jsr desk_hex
    lda #$20
    jsr oled_glyph
    lda C_OP
    jsr oled_glyph
    lda #$20
    jsr oled_glyph
    lda C_RIGHT
    jsr desk_hex
    ldy #$05
    ldx #$00
    jsr oled_pos
    lda #$3d
    jsr oled_glyph
    lda #$20
    jsr oled_glyph
    lda C_FLAG
    beq calc_blank
    cmp #$02
    beq calc_error
    lda C_RES
    jsr desk_hex
    lda #$20
    jmp oled_glyph
calc_blank:
    lda #$20
    jsr oled_glyph
    lda #$20
    jsr oled_glyph
    lda #$20
    jmp oled_glyph
calc_error:
    lda #$45
    jsr oled_glyph
    lda #$52
    jsr oled_glyph
    lda #$52
    jmp oled_glyph
desk_hex:
    pha
    lsr a
    lsr a
    lsr a
    lsr a
    jsr desk_nibble
    pla
    and #$0f
desk_nibble:
    cmp #$0a
    bcc desk_digit
    adc #$06
desk_digit:
    adc #$30
    jmp oled_glyph

oled_strings:
    .byte $41,$54,$4f,$4d,$4f,$53,$20,$38,$42,$49,$54,$20,$2f,$20,$48,$4f,$4d,$45,$00 ; ATOMOS 8BIT / HOME
    .byte $31,$20,$20,$4e,$4f,$54,$45,$53,$00 ; 1  NOTES
    .byte $32,$20,$20,$43,$41,$4c,$43,$55,$4c,$41,$54,$4f,$52,$00 ; 2  CALCULATOR
    .byte $33,$20,$20,$50,$52,$4f,$47,$52,$41,$4d,$00 ; 3  PROGRAM
    .byte $4e,$4f,$54,$45,$53,$00 ; NOTES
    .byte $45,$4e,$54,$45,$52,$20,$53,$41,$56,$45,$20,$20,$45,$53,$43,$20,$48,$4f,$4d,$45,$00 ; ENTER SAVE  ESC HOME
    .byte $42,$4b,$53,$50,$20,$45,$52,$41,$53,$45,$20,$20,$44,$45,$4c,$20,$43,$4c,$45,$41,$52,$00 ; BKSP ERASE  DEL CLEAR
    .byte $50,$52,$4f,$47,$52,$41,$4d,$00 ; PROGRAM
    .byte $45,$4e,$54,$45,$52,$20,$52,$55,$4e,$20,$20,$45,$53,$43,$20,$48,$4f,$4d,$45,$00 ; ENTER RUN  ESC HOME
    .byte $30,$2d,$39,$20,$2b,$20,$2d,$20,$2e,$20,$21,$00 ; 0-9 + - . !
    .byte $4f,$55,$54,$50,$55,$54,$00 ; OUTPUT
    .byte $43,$41,$4c,$43,$55,$4c,$41,$54,$4f,$52,$20,$48,$45,$58,$00 ; CALCULATOR HEX
    .byte $30,$2d,$39,$20,$41,$2d,$46,$20,$20,$2b,$20,$2d,$20,$2a,$20,$2f,$00 ; 0-9 A-F  + - * /
    .byte $45,$4e,$54,$45,$52,$20,$3d,$20,$44,$45,$4c,$20,$43,$4c,$52,$20,$45,$53,$43,$00 ; ENTER = DEL CLR ESC
