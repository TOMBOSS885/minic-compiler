    LOADI    R0, 0
    LOADI    R1, 3
    LOADI    R2, 1
    CJMP     R2, L0, L2
L0:
    PRINT    R1
    JMP      L1
L2:
    PRINT    R0
L1:
    HALT
