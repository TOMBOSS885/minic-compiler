// 正确案例：变量声明、算术和逻辑表达式
int a = 12;
int b = 4;
int c = a + b * 2 - 8 / 4;
bool flag1 = (c > 15) && (b == 4);
bool flag2 = !flag1 || (a <= 10);

print(c);
print(flag1);
print(flag2);
