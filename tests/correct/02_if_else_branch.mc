// Test Case 2: Multi-level nested if-else conditional branches
int score = 85;
int grade = 0; // 1: A, 2: B, 3: C, 4: D

if (score >= 90) {
    grade = 1;
} else {
    if (score >= 80) {
        grade = 2;
    } else {
        if (score >= 60) {
            grade = 3;
        } else {
            grade = 4;
        }
    }
}

print(score);
print(grade);
