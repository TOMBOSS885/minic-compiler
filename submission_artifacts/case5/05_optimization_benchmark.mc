// 正确案例：常量传播、死代码消除和寄存器分配
int const_a = 10;
int const_b = 20;
int folded = const_a + const_b * 2; // 可通过常量传播折叠为 50

int dead_x = 999;                   // 后续未使用，可删除的无用赋值
int dead_y = dead_x * 2;            // 无用赋值

int loop_sum = 0;
int idx = 0;
while (idx < 5) {
    loop_sum = loop_sum + idx;
    idx = idx + 1;
}

print(folded);
print(loop_sum);
