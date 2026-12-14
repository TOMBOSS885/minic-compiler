low = 0
high = 3
$t1 = low <= high
$t0 = $t1
Cjmp ($t0, L0, L1)
Label L0
$t2 = high >= 3
$t0 = $t2
Label L1
in_range = $t0
$t3 = low != high
different = $t3
$t4 = in_range
Cjmp ($t4, L2, L3)
Label L2
$t4 = different
Label L3
Cjmp ($t4, L4, L6)
Label L4
print high
Jmp L5
Label L6
print low
Label L5
