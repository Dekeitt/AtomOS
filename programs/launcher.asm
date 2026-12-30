; Start another record with one key: A-H runs it, anything else leaves.
; Shows ABI_CHAIN: this program is replaced in memory, so it cannot return.
    cld
    jsr ABI_CLEAR
    lda #'>'
    jsr ABI_OUT
    jsr ABI_KEY
    sec
    sbc #'A'
    cmp #$08
    bcs leave
    jmp ABI_CHAIN
leave:
    rts
