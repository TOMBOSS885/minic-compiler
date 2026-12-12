a = 12
b = 4
$t0 = b * 2
$t1 = a + $t0
$t2 = 8 / 4
$t3 = $t1 - $t2
c = $t3
$t4 = c > 15
Cjmp ($t4, L0, L1)
Label L0
$t6 = b == 4
$t5 = $t6
Jmp L2
Label L1
$t5 = 0
Label L2
flag1 = $t5
$t7 = ! flag1
Cjmp ($t7, L3, L4)
Label L3
$t8 = 1
Jmp L5
Label L4
$t9 = a <= 10
$t8 = $t9
Label L5
flag2 = $t8
print c
print flag1
print flag2
