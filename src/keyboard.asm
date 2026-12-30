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
