    LOADI    R0, 0
    LOADI    R2, 3
    LOADI    R1, 1
    CJMP     R1, L0, L1
L0:
    LOADI    R1, 1
    JMP      L2
L1:
    LOADI    R1, 0
L2:
    CJMP     R1, L3, L4
L3:
    LOADI    R1, 1
    JMP      L5
L4:
    LOADI    R1, 0
L5:
    CJMP     R1, L6, L8
L6:
    PRINT    R2
    JMP      L7
L8:
    PRINT    R0
L7:
    HALT
