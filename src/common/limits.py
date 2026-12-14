"""资源限额：公网部署与本地 CLI 共用的统一边界（审查报告 P0/P1）。"""

# 整数语义定界：不再宣称任意精度。4096 位约 1233 位十进制，
# 远超课程案例需要，又能在平方爆炸时于数步内快速报错而非挂死。
MAX_INT_BITS = 4096
# 词法层字面量十进制位数上限（< MAX_INT_BITS 对应的位数，避免触发 Python 4300 位转换限制）。
MAX_LITERAL_DIGITS = 1000
# 源码大小上限（字符数），Web 编辑器 max_chars 与流水线共用。
MAX_SOURCE_CHARS = 65_536
# VM 输出上限：行数与字节数任一超限即截断并标注。
MAX_OUTPUT_LINES = 1000
MAX_OUTPUT_BYTES = 65_536
# 语句/表达式嵌套深度上限：超限报带行列的语法错误，而非 RecursionError 裸奔。
MAX_NESTING_DEPTH = 100


class IntegerOverflowError(RuntimeError):
    """整数超出 MAX_INT_BITS 位长上限（带源码位置由调用方附加）。"""


def check_int_range(value: int) -> int:
    """校验整数位长，超限抛 IntegerOverflowError。"""
    if value.bit_length() > MAX_INT_BITS:
        raise IntegerOverflowError(
            f"Runtime error: integer overflow (exceeds {MAX_INT_BITS}-bit limit)"
        )
    return value


def int_in_range(value: int) -> bool:
    return value.bit_length() <= MAX_INT_BITS
