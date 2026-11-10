// 正确案例：多层 if-else 分支
int score = 85;
int grade = 0; // 等级编码：1 为 A，2 为 B，3 为 C，4 为 D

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
