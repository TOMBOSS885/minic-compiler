    LOADI    R0, 1
    CJMP     R0, L0, L1
L0:
    LOADI    R0, 1
    JMP      L2
L1:
    LOADI    R0, 0
L2:
    CJMP     R0, L3, L4
L3:
    LOADI    R0, 1
    JMP      L5
L4:
    LOADI    R0, 0
L5:
    MOV      R1, R0
    LOADI    R0, -1
    PRINT    R1
    PRINT    R0
    HALT
