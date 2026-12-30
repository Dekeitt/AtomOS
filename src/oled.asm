; AtomOS H03: SSD1306 128x64, page-addressed, write-only.
; Default: 8080 parallel bus, two MMIO registers CMD/DATA.
; SPI alternative: W65C22 PB0=MOSI, PB1=SCLK, PB2=D/C#, PB3=RES#.
; Both use identical UI and font. No framebuffer in CPU RAM.
oled_init:
.if SPI
    stz VIA                 ; reset low, clock low
    lda #$0f
    sta DDRB
    ldx #$ff
oled_reset_delay:
    dex
    bne oled_reset_delay
    lda #$08
    sta VIA
    sta MODE
    ldx #$ff
oled_release_delay:
    dex
    bne oled_release_delay
.endif
    ldx #$00
oled_init_loop:
    lda oled_config,x
.if SPI
    jsr spi_send
.else
    sta OLED_CMD
.endif
    inx
    cpx #$19
    bne oled_init_loop
.if DESKTOP
    rts                      ; desktop clears/draws once before display-on
.else
    ldy #$00
oled_clear_all:
    jsr oled_clear_page
    iny
    cpy #$08
    bne oled_clear_all
    ; Screen off while clearing. Enable after writing static UI.
    ldy #$00
    ldx #$00
    jsr oled_text
    ldy #$01
    ldx #$0c
    jsr oled_text
    ldy #$02
    ldx #$27
    jsr oled_text
    ldy #$05
    ldx #$2c
    jsr oled_text
    lda #$af
.if SPI
    ldx #$08
    stx MODE
    jmp spi_send
.else
    sta OLED_CMD
    rts
.endif
.endif
oled_config:
    .byte $ae,$d5,$80,$a8,$3f,$d3,$00,$40,$8d,$14,$20,$02,$a1,$c8,$da,$12,$81,$7f,$d9,$f1,$db,$40,$a4,$a6,$2e

; X = string offset, Y = page. Stream each character at col 0.
oled_text:
    phx
    ldx #$00
    jsr oled_pos
    plx
oled_text_next:
    lda oled_strings,x
    beq oled_text_done
    jsr oled_glyph
    inx
    bra oled_text_next
oled_text_done:
    rts
.if DESKTOP
.else
oled_strings:
    ; "ATOMOS 8BIT", then 0, "E EDIT R READ S SAVE X RUN", then 0,
    ; then "NOTE", "OUTPUT". Offsets checked by tests.
    .byte $41,$54,$4f,$4d,$4f,$53,$20,$38,$42,$49,$54,$00
    .byte $45,$20,$45,$44,$49,$54,$20,$52,$20,$52,$45,$41,$44,$20,$53,$20,$53,$41,$56,$45,$20,$58,$20,$52,$55,$4e,$00
    .byte $4e,$4f,$54,$45,$00,$4f,$55,$54,$50,$55,$54,$00

.endif

; Y=page. Clear exact page, never allocate screen mirror.
oled_clear_page:
    ldx #$00
    jsr oled_pos
    ldx #$80
clear_byte:
    lda #$00
.if SPI
    jsr spi_send
.else
    sta OLED_DATA
.endif
    dex
    bne clear_byte
    rts

oled_restore:
    ldx #$00
restore_cell:
    cpx LEN
    beq restored_screen
    lda NOTE,x
    jsr oled_note_cell
    inx
    bra restore_cell
restored_screen:
.if DESKTOP
    lda DIRTY
.else
    lda #$2b
.endif
    jmp oled_indicator

.if DESKTOP
.else
oled_edit:
    ldy #$03
    jsr oled_clear_page
    iny
    jsr oled_clear_page
    lda #$2a
    jmp oled_indicator

 .endif
oled_run:
    stz OUTPOS
    ldy #$06
    jsr oled_clear_page
    iny
    jmp oled_clear_page

; Indicator lives at top-right; + saved/boot, * dirty.
oled_indicator:
    ldx #$1f
    ldy #$00
    bra oled_cell
oled_note_cell:
    ldy #$03
    bra oled_cell

; Preserve X used by the script interpreter. Send all bytes to UART.
; OLED holds first 64 output characters; nonprintables become '?'.
oled_output:
.if DESKTOP
.else
    jsr putc
.endif
    phx
    ldx OUTPOS
    cpx #$40
    bcs output_done
    inc OUTPOS
    ldy #$06
    jsr oled_cell
output_done:
    plx
    rts

; A=character, X=linear cell 0..63, Y=base page; preserves X.
oled_cell:
    pha
    phx
    txa
    and #$20
    beq cell_row
    iny
cell_row:
    txa
    and #$1f
    asl a
    asl a
    tax
    jsr oled_pos
    plx
    pla
    jmp oled_glyph

; Y=page, X=pixel column. Send Bn, low nibble, high nibble.
; After positioning, MODE selects data until next command.
oled_pos:
.if SPI
    lda #$08
    sta MODE
.endif
    tya
    ora #$b0
.if SPI
    jsr spi_send
.else
    sta OLED_CMD
.endif
    txa
    and #$0f
.if SPI
    jsr spi_send
.else
    sta OLED_CMD
.endif
    txa
    lsr a
    lsr a
    lsr a
    lsr a
    ora #$10
.if SPI
    jsr spi_send
.else
    sta OLED_CMD
.endif
    .if SPI
    lda #$0c
    sta MODE
    .endif
    rts

; Original 3x5 font: 64 glyphs x 15 bits stored in 2 bytes; fourth blank column.
; Lowercase is uppercase on display; underlying note stays ASCII.
oled_glyph:
    phx
    cmp #$61
    bcc glyph_range
    cmp #$7b
    bcs glyph_bad
    and #$df
glyph_range:
    cmp #$20
    bcc glyph_bad
    cmp #$60
    bcc glyph_ok
glyph_bad:
    lda #$3f
glyph_ok:
    sec
    sbc #$20
    asl a
    tax
    lda oled_font,x
    sta GLYPH
    lda oled_font+1,x
    sta GLYPH+1
    ldy #$03
glyph_col:
    lda GLYPH
    and #$1f
    asl a
.if SPI
    jsr spi_send
.else
    sta OLED_DATA
.endif
    dey
    beq glyph_done
    ldx #$05
glyph_shift:
    lsr GLYPH+1
    ror GLYPH
    dex
    bne glyph_shift
    bra glyph_col
glyph_done:
    lda #$00
.if SPI
    jsr spi_send
.else
    sta OLED_DATA
.endif
    plx
    rts

; MSB first, clock idles low, D/C stable for each 8-bit word.
; Preserve X and Y. A and flags destroyed.
 .if SPI
spi_send:
    phx
    sta SHIFT
    ldx #$08
spi_bit:
    asl SHIFT
    lda MODE
    adc #$00
    sta VIA
    ora #$02
    sta VIA
    dex
    bne spi_bit
    lda MODE
    sta VIA
    plx
    rts

.endif
oled_font:
    .byte $00,$00 ; 20
    .byte $e0,$02 ; 21
    .byte $03,$0c ; 22
    .byte $5f,$7d ; 23
    .byte $f2,$27 ; 24
    .byte $89,$48 ; 25
    .byte $aa,$6a ; 26
    .byte $60,$00 ; 27
    .byte $c0,$45 ; 28
    .byte $d1,$01 ; 29
    .byte $d5,$55 ; 2A
    .byte $c4,$11 ; 2B
    .byte $10,$01 ; 2C
    .byte $84,$10 ; 2D
    .byte $00,$02 ; 2E
    .byte $98,$0c ; 2F
    .byte $3f,$7e ; 30
    .byte $f2,$43 ; 31
    .byte $bd,$5e ; 32
    .byte $b5,$7e ; 33
    .byte $87,$7c ; 34
    .byte $b7,$76 ; 35
    .byte $bf,$76 ; 36
    .byte $a1,$0f ; 37
    .byte $bf,$7e ; 38
    .byte $b7,$7e ; 39
    .byte $40,$01 ; 3A
    .byte $50,$01 ; 3B
    .byte $44,$45 ; 3C
    .byte $4a,$29 ; 3D
    .byte $51,$11 ; 3E
    .byte $a1,$0e ; 3F
    .byte $3f,$5e ; 40
    .byte $be,$78 ; 41
    .byte $bf,$2a ; 42
    .byte $2e,$46 ; 43
    .byte $3f,$3a ; 44
    .byte $bf,$46 ; 45
    .byte $bf,$04 ; 46
    .byte $2e,$76 ; 47
    .byte $9f,$7c ; 48
    .byte $f1,$47 ; 49
    .byte $08,$3e ; 4A
    .byte $9f,$6c ; 4B
    .byte $1f,$42 ; 4C
    .byte $df,$7c ; 4D
    .byte $57,$75 ; 4E
    .byte $2e,$3a ; 4F
    .byte $bf,$08 ; 50
    .byte $2e,$79 ; 51
    .byte $bf,$68 ; 52
    .byte $b2,$26 ; 53
    .byte $e1,$07 ; 54
    .byte $1f,$7e ; 55
    .byte $0f,$3e ; 56
    .byte $9f,$7d ; 57
    .byte $9b,$6c ; 58
    .byte $83,$0f ; 59
    .byte $b9,$4e ; 5A
    .byte $e0,$47 ; 5B
    .byte $83,$60 ; 5C
    .byte $f1,$03 ; 5D
    .byte $22,$08 ; 5E
    .byte $10,$42 ; 5F
