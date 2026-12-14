x = 0
y = 5
$t1 = x != 0
$t0 = $t1
Cjmp ($t0, L0, L1)
Label L0
$t2 = 10 / x
$t3 = $t2 > 1
$t0 = $t3
Label L1
safe_and = $t0
$t5 = y != 0
$t4 = $t5
Cjmp ($t4, L3, L2)
Label L2
$t6 = 10 / x
$t7 = $t6 > 1
$t4 = $t7
Label L3
safe_or = $t4
print safe_and
print safe_or
i = 0
count = 0
Label L4
$t8 = i < 4
Cjmp ($t8, L5, L6)
Label L5
$t10 = i != 0
$t9 = $t10
Cjmp ($t9, L7, L8)
Label L7
$t11 = 12 / i
$t12 = $t11 >= 4
$t9 = $t12
Label L8
Cjmp ($t9, L9, L10)
Label L9
$t13 = count + 1
count = $t13
Label L10
$t14 = i + 1
i = $t14
Jmp L4
Label L6
print count
