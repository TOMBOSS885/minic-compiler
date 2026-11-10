// Correct Case 6: Nested scopes and variable shadowing
int value = 10;
bool enabled = true;

if (enabled) {
    int value = 3;
    value = value + 2;
    print(value);
}

print(value);
