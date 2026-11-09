    LOADI    a, 12
    LOADI    b, 4
    MUL      t0, b, 2
    ADD      t1, a, t0
    DIV      t2, 8, 4
    SUB      t3, t1, t2
    MOV      c, t3
    CMP_GT   t4, c, 15
    CMP_EQ   t5, b, 4
    AND      t6, t4, t5
    MOV      flag1, t6
    NOT      t7, flag1
    CMP_LE   t8, a, 10
    OR       t9, t7, t8
    MOV      flag2, t9
    PRINT    c
    PRINT    flag1
    PRINT    flag2
    HALT
