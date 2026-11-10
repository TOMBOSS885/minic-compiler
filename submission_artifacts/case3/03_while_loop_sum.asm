    LOADI    R1, 10
    LOADI    R0, 0
    LOADI    R2, 1
L0:
    CMP_LE   R3, R2, 10
    CJMP     R3, L1, L2
L1:
    ADD      R0, R0, R2
    ADD      R2, R2, 1
    JMP      L0
L2:
    PRINT    R1
    PRINT    R0
    HALT
