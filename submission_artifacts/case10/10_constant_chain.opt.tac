c = 12
$t2 = 1
Cjmp ($t2, L0, L1)
Label L0
$t3 = 1
Jmp L2
Label L1
$t3 = 0
Label L2
matches = $t3
print c
print matches
