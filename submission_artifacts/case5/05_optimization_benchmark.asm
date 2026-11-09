    LOADI    t0, 40
    ADD      t1, 10, t0
    MOV      R0, t1
    LOADI    R1, 1998
    LOADI    R2, 0
    LOADI    R3, 0
L0:
    CMP_LT   R1, R3, 5
    CJMP     R1, L1, L2
L1:
    ADD      R1, R2, R3
    MOV      R2, R1
    ADD      R1, R3, 1
    MOV      R3, R1
    JMP      L0
L2:
    PRINT    R0
    PRINT    R2
    HALT
