    LOADI    n, 10
    LOADI    sum, 0
    LOADI    i, 1
L0:
    CMP_LE   t0, i, n
    CJMP     t0, L1, L2
L1:
    ADD      t1, sum, i
    MOV      sum, t1
    ADD      t2, i, 1
    MOV      i, t2
    JMP      L0
L2:
    PRINT    n
    PRINT    sum
    HALT
