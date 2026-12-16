left = 1
right = 0
$t1 = left
Cjmp ($t1, L0, L1)
Label L0
$t2 = ! right
$t1 = $t2
Label L1
$t0 = $t1
Cjmp ($t0, L3, L2)
Label L2
$t0 = 0
Label L3
result = $t0
$t3 = 3 * 2
$t4 = - $t3
$t5 = 10 / 2
$t6 = $t4 + $t5
score = $t6
print result
print score
