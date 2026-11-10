const_a = 10
const_b = 20
$t0 = const_b * 2
$t1 = const_a + $t0
folded = $t1
dead_x = 999
$t2 = dead_x * 2
dead_y = $t2
loop_sum = 0
idx = 0
Label L0
$t3 = idx < 5
Cjmp ($t3, L1, L2)
Label L1
$t4 = loop_sum + idx
loop_sum = $t4
$t5 = idx + 1
idx = $t5
Jmp L0
Label L2
print folded
print loop_sum
