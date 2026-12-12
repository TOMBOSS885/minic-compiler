low = 0
high = 3
$t0 = 1
Cjmp ($t0, L0, L1)
Label L0
$t1 = 1
Jmp L2
Label L1
$t1 = 0
Label L2
in_range = $t1
Cjmp (in_range, L3, L4)
Label L3
$t4 = 1
Jmp L5
Label L4
$t4 = 0
Label L5
Cjmp ($t4, L6, L8)
Label L6
print high
Jmp L7
Label L8
print low
Label L7
