    LOADI    count, 7
    LOADI    f0, 0
    LOADI    f1, 1
    LOADI    next, 0
    LOADI    k, 2
    PRINT    f0
    PRINT    f1
L0:
    CMP_LT   t0, k, count
    CJMP     t0, L1, L2
L1:
    ADD      t1, f0, f1
    MOV      next, t1
    PRINT    next
    MOV      f0, f1
    MOV      f1, next
    ADD      t2, k, 1
    MOV      k, t2
    JMP      L0
L2:
    HALT
