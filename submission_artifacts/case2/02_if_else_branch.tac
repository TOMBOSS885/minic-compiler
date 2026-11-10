score = 85
grade = 0
$t0 = score >= 90
Cjmp ($t0, L0, L2)
Label L0
grade = 1
Jmp L1
Label L2
$t1 = score >= 80
Cjmp ($t1, L3, L5)
Label L3
grade = 2
Jmp L4
Label L5
$t2 = score >= 60
Cjmp ($t2, L6, L8)
Label L6
grade = 3
Jmp L7
Label L8
grade = 4
Label L7
Label L4
Label L1
print score
print grade
