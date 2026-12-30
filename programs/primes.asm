; Primes below $32 by trial division: the native twin of primes.txt.
N = $56
D = $57
    cld
    lda #$02
    sta N
number:
    lda N
    sta D
divisor:
    dec D
    lda N
    sec
subtract:
    sbc D
    beq divides
    bcs subtract
    bra divisor
divides:
    lda D
    dec a
    bne next
    lda N
    jsr ABI_HEX
    lda #' '
    jsr ABI_OUT
next:
    inc N
    lda N
    cmp #$32
    bne number
    rts
