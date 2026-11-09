    LOADI    score, 85
    LOADI    grade, 0
    CMP_GE   t0, score, 90
    CJMP     t0, L0, L2
L0:
    LOADI    grade, 1
    JMP      L1
L2:
    CMP_GE   t1, score, 80
    CJMP     t1, L3, L5
L3:
    LOADI    grade, 2
    JMP      L4
L5:
    CMP_GE   t2, score, 60
    CJMP     t2, L6, L8
L6:
    LOADI    grade, 3
    JMP      L7
L8:
    LOADI    grade, 4
L7:
L4:
L1:
    PRINT    score
    PRINT    grade
    HALT
