// 正确案例：关系运算边界
int low = 0;
int high = 3;
bool in_range = (low <= high) && (high >= 3);
bool different = low != high;

if (in_range && different) {
    print(high);
} else {
    print(low);
}
