    LOADI    t0, 40
    ADD      t1, 10, t0
    MOV      R3, t1
    LOADI    R0, 1998
    LOADI    R2, 0
    LOADI    R0, 0
L0:
    CMP_LT   R1, R0, 5
    CJMP     R1, L1, L2
L1:
    ADD      R1, R2, R0
    MOV      R2, R1
    ADD      R0, R0, 1
    MOV      R0, R0
    JMP      L0
L2:
    PRINT    R3
    PRINT    R2
    HALT
