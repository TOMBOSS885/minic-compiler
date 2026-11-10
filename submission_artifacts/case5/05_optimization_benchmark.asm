    LOADI    t0, 40
    ADD      t1, 10, t0
    MOV      R3, t1
    LOADI    R1, 0
    LOADI    R2, 0
L0:
    CMP_LT   R0, R2, 5
    CJMP     R0, L1, L2
L1:
    ADD      R0, R1, R2
    MOV      R1, R0
    ADD      R0, R2, 1
    MOV      R2, R0
    JMP      L0
L2:
    PRINT    R3
    PRINT    R1
    HALT
