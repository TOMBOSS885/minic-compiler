    LOADI    R0, 10
    LOADI    R1, 1
    CJMP     R1, L0, L1
L0:
    LOADI    R1, 5
    PRINT    R1
L1:
    PRINT    R0
    HALT
