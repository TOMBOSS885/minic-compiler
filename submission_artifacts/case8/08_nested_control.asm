    LOADI    R1, 0
    LOADI    R0, 0
L0:
    CMP_LT   R2, R1, 4
    CJMP     R2, L1, L2
L1:
    CMP_EQ   R2, R1, 2
    CJMP     R2, L3, L5
L3:
    ADD      R0, R0, 10
    JMP      L4
L5:
    ADD      R0, R0, R1
L4:
    ADD      R1, R1, 1
    JMP      L0
L2:
    PRINT    R0
    PRINT    R1
    HALT
