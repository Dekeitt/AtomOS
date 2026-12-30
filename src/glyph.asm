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
