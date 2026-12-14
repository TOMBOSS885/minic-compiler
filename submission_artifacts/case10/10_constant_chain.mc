// 正确案例：链式常量传播
int a = 1;
int b = a + 2;
int c = b * 4;
bool matches = (c == 12) || false;

print(c);
print(matches);
