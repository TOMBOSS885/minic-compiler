    LOADI    R2, 18
    LOADI    R0, 1
    CJMP     R0, L0, L1
L0:
    LOADI    R0, 1
    JMP      L2
L1:
    LOADI    R0, 0
L2:
    MOV      R1, R0
    NOT      R0, R1
    CJMP     R0, L3, L4
L3:
    LOADI    R0, 1
    JMP      L5
L4:
    LOADI    R0, 0
L5:
    PRINT    R2
    PRINT    R1
    PRINT    R0
    HALT
