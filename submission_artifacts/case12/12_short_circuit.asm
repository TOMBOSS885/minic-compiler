    LOADI    R1, 0
    LOADI    R0, 1
    PRINT    R1
    PRINT    R0
    LOADI    R0, 0
    LOADI    R1, 0
L4:
    CMP_LT   R2, R0, 4
    CJMP     R2, L5, L6
L5:
    CMP_NE   R2, R0, 0
    CJMP     R2, L7, L8
L7:
    DIV      R2, 12, R0
    CMP_GE   R2, R2, 4
L8:
    CJMP     R2, L9, L10
L9:
    ADD      R1, R1, 1
L10:
    ADD      R0, R0, 1
    JMP      L4
L6:
    PRINT    R1
    HALT
