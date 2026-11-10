count = 7
f0 = 0
f1 = 1
next = 0
k = 2
print f0
print f1
Label L0
$t0 = k < count
Cjmp ($t0, L1, L2)
Label L1
$t1 = f0 + f1
next = $t1
print next
f0 = f1
f1 = next
$t2 = k + 1
k = $t2
Jmp L0
Label L2
