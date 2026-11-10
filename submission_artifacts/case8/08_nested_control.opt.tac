i = 0
total = 0
Label L0
$t0 = i < 4
Cjmp ($t0, L1, L2)
Label L1
$t1 = i == 2
Cjmp ($t1, L3, L5)
Label L3
$t2 = total + 10
total = $t2
Jmp L4
Label L5
$t3 = total + i
total = $t3
Label L4
$t4 = i + 1
i = $t4
Jmp L0
Label L2
print total
print i
