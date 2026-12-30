; Keyboard and display power, H07. Same matrix, scan and debounce as
; keyboard.asm, plus a dark display after REST*256 idle shots of the VIA timer.
; Lit and idle, the CPU wakes every 65 ms to count; dark, only a key wakes it.

; T1 stays enabled for good: it is armed only to count or to debounce.
keyboard_init:
    lda #$7f
    sta K_IER
    stz K_ACR
    stz K_PCR
    stz K_DDRB
    stz K_ORA
    lda #$ff
    sta K_DDRA
    lda #$c2
    sta K_IER
    rts

keyboard_get:
    stz IDLE
    lda #REST
    sta IDLE+1
key_wait:
    stz K_ORA                ; all columns low, clear old CA1 flag
    jsr key_rows
    bne key_down
    ldx IDLE+1
    beq key_sleep            ; already dark: no timer
    sta K_T1CH               ; A = $ff: one 65 ms shot; clears its flag
key_sleep:
    wai                      ; latched CA1 holds masked IRQ until wake
    bit K_IFR
    bvc key_wait
    lda K_T1CL               ; acknowledge T1: nothing may rearm it
    dec IDLE
    bne key_wait
    dec IDLE+1
    bne key_wait
    jsr commit               ; no unsaved work behind a dark display
    ldy #SLEEP
    jsr display_send
    bra key_wait
key_down:
    jsr debounce
    beq key_wait
    lda #$fe
    sta K_MASK
    ldx #$00
scan_col:
    lda K_MASK
    sta K_ORA
    jsr key_rows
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
    lda IDLE+1
    bne key_awake
    ldy #WAKE                ; every register again, in case one was lost
    jsr display_send
key_awake:
    stz K_ORA
    lda #$01
    sta K_PCR                ; CA1 rising edge on release
key_release:
    lda #$02
    sta K_IFR                ; acknowledge before checking level (no lost wake)
    jsr key_rows
    beq release_debounce
    wai
    bra key_release
release_debounce:
    jsr debounce
    bne key_release
    stz K_PCR                ; restore falling edge for next key
    lda IDLE+1
    bne key_done
    jmp keyboard_get         ; the key that lit the display does nothing else
key_done:
    lda KEY
    rts
; ~10 ms at 1 MHz using the one-shot timer; CA1 latches but cannot wake.
; Then the rows, as below.
debounce:
    lda #$02
    sta K_IER
    lda #$10
    sta K_T1CL
    lda #$27
    sta K_T1CH
debounce_wait:
    wai
    bit K_IFR
    bvc debounce_wait
    lda K_T1CL               ; acknowledge T1 interrupt
    lda #$82
    sta K_IER
; A = rows; Z=1 if no key is down.
key_rows:
    lda K_ORB
    cmp #$ff
    rts

; First Y bytes of display_table. X and A destroyed.
display_send:
    ldx #$00
display_next:
    lda display_table,x
    sta OLED_CMD
    inx
    dey
    bne display_next
    rts
; Off and charge pump off; then as oled_config; then on.
display_table:
    .byte $ae,$8d,$10
    .byte $d5,$80,$a8,$3f,$d3,$00,$40,$8d,$14,$20,$02,$a1,$c8,$da,$12,$81,$7f,$d9,$f1,$db,$40,$a4,$a6,$2e
    .byte $af
.include "keymap.asm"
