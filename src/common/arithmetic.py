"""MiniC 整数运算约定；优化器与虚拟机必须使用相同的求值规则。"""


def trunc_div(left: int, right: int) -> int:
    """整数除法向零截断，避免经过浮点数后损失大整数精度。"""
    if right == 0:
        raise ZeroDivisionError("Division by zero")
    quotient = abs(left) // abs(right)
    return -quotient if (left < 0) != (right < 0) else quotient
