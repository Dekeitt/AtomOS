; Persistent counter 00-99, an independent application using only the ABI.
; Any key counts, Enter saves, Esc leaves. The count lives inside the program:
; saving the record saves the state, with the same power-cut guarantee.
    cld
draw:
    jsr ABI_CLEAR
    lda count
    jsr ABI_HEX
    jsr ABI_KEY
    cmp #$1b
    beq leave
    cmp #$0d
    beq keep
    sed
    lda count
    clc
    adc #$01
    sta count
    cld
    bra draw
keep:
    jsr ABI_SAVE
    bra draw
leave:
    rts
count:
    .byte $00
