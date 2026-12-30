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
.include "oled_config.asm"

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

.include "glyph.asm"
