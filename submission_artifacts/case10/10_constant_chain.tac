a = 1
$t0 = a + 2
b = $t0
$t1 = b * 4
c = $t1
$t3 = c == 12
$t2 = $t3
Cjmp ($t2, L1, L0)
Label L0
$t2 = 0
Label L1
matches = $t2
print c
print matches
