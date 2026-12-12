left = 1
Cjmp (left, L0, L1)
Label L0
$t0 = 1
Jmp L2
Label L1
$t0 = 0
Label L2
Cjmp ($t0, L3, L4)
Label L3
$t2 = 1
Jmp L5
Label L4
$t2 = 0
Label L5
result = $t2
score = -1
print result
print score
