// Test Case 4 (Bonus): Fibonacci sequence generation
int count = 7;
int f0 = 0;
int f1 = 1;
int next = 0;
int k = 2;

print(f0);
print(f1);

while (k < count) {
    next = f0 + f1;
    print(next);
    f0 = f1;
    f1 = next;
    k = k + 1;
}
