// 正确案例：嵌套循环与条件控制流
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
