// Test Case 5 (Optimization Showcase): Constant Folding, Dead Code & Live Reg Allocation
int const_a = 10;
int const_b = 20;
int folded = const_a + const_b * 2; // Can be folded to 50!

int dead_x = 999;                   // Never used anywhere: dead code!
int dead_y = dead_x * 2;            // Dead code!

int loop_sum = 0;
int idx = 0;
while (idx < 5) {
    loop_sum = loop_sum + idx;
    idx = idx + 1;
}

print(folded);
print(loop_sum);
