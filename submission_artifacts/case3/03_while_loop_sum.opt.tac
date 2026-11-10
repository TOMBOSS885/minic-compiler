n = 10
sum = 0
i = 1
Label L0
$t0 = i <= 10
Cjmp ($t0, L1, L2)
Label L1
$t1 = sum + i
sum = $t1
$t2 = i + 1
i = $t2
Jmp L0
Label L2
print n
print sum
