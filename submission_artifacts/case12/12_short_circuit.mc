// 正确案例：&& 与 || 短路求值
int x = 0;
int y = 5;

// x 为 0，左侧已为假，右侧除法不会执行
bool safe_and = (x != 0) && (10 / x > 1);
// y 不为 0，左侧已为真，右侧除法不会执行
bool safe_or = (y != 0) || (10 / x > 1);
print(safe_and);
print(safe_or);

// 先判断边界再做除法：i 为 0 时跳过 12 / i
int i = 0;
int count = 0;
while (i < 4) {
    if (i != 0 && 12 / i >= 4) {
        count = count + 1;
    }
    i = i + 1;
}
print(count);
