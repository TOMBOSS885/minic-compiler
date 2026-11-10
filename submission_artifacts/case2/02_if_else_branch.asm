    LOADI    R0, 85
    LOADI    R1, 0
    CJMP     R1, L0, L2
L0:
    LOADI    R1, 1
    JMP      L1
L2:
    LOADI    R1, 1
    CJMP     R1, L3, L5
L3:
    LOADI    R1, 2
    JMP      L4
L5:
    LOADI    R1, 1
    CJMP     R1, L6, L8
L6:
    LOADI    R1, 3
    JMP      L7
L8:
    LOADI    R1, 4
L7:
L4:
L1:
    PRINT    R0
    PRINT    R1
    HALT
