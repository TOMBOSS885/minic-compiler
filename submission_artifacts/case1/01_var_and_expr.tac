a = 12
b = 4
$t0 = b * 2
$t1 = a + $t0
$t2 = 8 / 4
$t3 = $t1 - $t2
c = $t3
$t5 = c > 15
$t4 = $t5
Cjmp ($t4, L0, L1)
Label L0
$t6 = b == 4
$t4 = $t6
Label L1
flag1 = $t4
$t8 = ! flag1
$t7 = $t8
Cjmp ($t7, L3, L2)
Label L2
$t9 = a <= 10
$t7 = $t9
Label L3
flag2 = $t7
print c
print flag1
print flag2
