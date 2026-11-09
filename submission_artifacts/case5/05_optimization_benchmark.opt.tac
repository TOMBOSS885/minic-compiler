t0 = 40
t1 = 10 + t0
folded = t1
t2 = 1998
loop_sum = 0
idx = 0
Label L0
t3 = idx < 5
Cjmp (t3, L1, L2)
Label L1
t4 = loop_sum + idx
loop_sum = t4
t5 = idx + 1
idx = t5
Jmp L0
Label L2
print folded
print loop_sum
