"""MiniC 整数与布尔运算求值约定；优化器与虚拟机共享同一套语义规则。"""

from typing import Optional

ARITHMETIC_OPS = frozenset({"+", "-", "*", "/"})
RELATIONAL_OPS = frozenset({"<", "<=", ">", ">="})
EQUALITY_OPS = frozenset({"==", "!="})
LOGICAL_BINARY_OPS = frozenset({"&&", "||"})
UNARY_OPS = frozenset({"-", "!"})


def trunc_div(left: int, right: int) -> int:
    """整数除法向零截断，避免经过浮点数后损失大整数精度。"""
    if right == 0:
        raise ZeroDivisionError("Division by zero")
    quotient = abs(left) // abs(right)
    return -quotient if (left < 0) != (right < 0) else quotient


def eval_binary_op(op: str, left: int, right: int) -> Optional[int]:
    """按 MiniC 语义求值二元整数或布尔常量表达式；除零或未知算符返回 None。"""
    if op == "+":
        return left + right
    if op == "-":
        return left - right
    if op == "*":
        return left * right
    if op == "/":
        if right == 0:
            return None
        return trunc_div(left, right)
    if op == "<":
        return 1 if left < right else 0
    if op == "<=":
        return 1 if left <= right else 0
    if op == ">":
        return 1 if left > right else 0
    if op == ">=":
        return 1 if left >= right else 0
    if op == "==":
        return 1 if left == right else 0
    if op == "!=":
        return 1 if left != right else 0
    if op == "&&":
        return 1 if (left != 0 and right != 0) else 0
    if op == "||":
        return 1 if (left != 0 or right != 0) else 0
    return None


def eval_unary_op(op: str, operand: int) -> Optional[int]:
    """按 MiniC 语义求值一元常量表达式；未知算符返回 None。"""
    if op == "-":
        return -operand
    if op == "!":
        return 0 if operand != 0 else 1
    return None
