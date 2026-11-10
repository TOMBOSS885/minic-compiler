low = 0
high = 3
$t0 = low <= high
$t1 = high >= 3
$t2 = $t0 && $t1
in_range = $t2
$t3 = low != high
different = $t3
$t4 = in_range && different
Cjmp ($t4, L0, L2)
Label L0
print high
Jmp L1
Label L2
print low
Label L1
