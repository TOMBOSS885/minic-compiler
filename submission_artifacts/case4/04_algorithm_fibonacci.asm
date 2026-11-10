    LOADI    R3, 0
    LOADI    R2, 1
    LOADI    R1, 2
    PRINT    R3
    PRINT    R2
L0:
    CMP_LT   R0, R1, 7
    CJMP     R0, L1, L2
L1:
    ADD      R0, R3, R2
    PRINT    R0
    MOV      R3, R2
    MOV      R2, R0
    ADD      R0, R1, 1
    MOV      R1, R0
    JMP      L0
L2:
    HALT
