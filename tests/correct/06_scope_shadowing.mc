// 正确案例：嵌套作用域和变量遮蔽
int value = 10;
bool enabled = true;

if (enabled) {
    int value = 3;
    value = value + 2;
    print(value);
}

print(value);
