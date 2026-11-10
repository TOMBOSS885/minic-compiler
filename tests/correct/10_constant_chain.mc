// Correct Case 10: Transitive constant propagation
int a = 1;
int b = a + 2;
int c = b * 4;
bool matches = (c == 12) || false;

print(c);
print(matches);
