// Correct Case 8: Nested while and if-else control flow
int i = 0;
int total = 0;

while (i < 4) {
    if (i == 2) {
        total = total + 10;
    } else {
        total = total + i;
    }
    i = i + 1;
}

print(total);
print(i);
