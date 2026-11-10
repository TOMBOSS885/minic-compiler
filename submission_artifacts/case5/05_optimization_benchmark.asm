    LOADI    R2, 50
    LOADI    R0, 0
    LOADI    R1, 0
L0:
    CMP_LT   R3, R1, 5
    CJMP     R3, L1, L2
L1:
    ADD      R0, R0, R1
    ADD      R1, R1, 1
    JMP      L0
L2:
    PRINT    R2
    PRINT    R0
    HALT
