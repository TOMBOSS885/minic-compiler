left = 1
right = 0
Cjmp (left, L0, L1)
Label L0
$t1 = ! right
$t0 = $t1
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
$t3 = 3 * 2
$t4 = - $t3
$t5 = 10 / 2
$t6 = $t4 + $t5
score = $t6
print result
print score
