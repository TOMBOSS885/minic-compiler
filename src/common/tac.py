"""三地址码定义：常量赋值、数据移动、二元和一元运算、条件跳转、无条件跳转、标号及输出。"""

from dataclasses import dataclass, replace
from enum import Enum
from typing import List, Optional, Set, Union

from src.common.errors import SourceLocation

# 字符串表示变量或标号，整数表示立即数；不把整数常量加入活跃变量集合。
Operand = Union[str, int]


class TACOp(Enum):
    ASSIGN_CONST = "ASSIGN_CONST"  # 示例：x = n
    ASSIGN_VAR = "ASSIGN_VAR"  # 示例：x = y
    BINARY = "BINARY"  # 示例：x = y op z
    UNARY = "UNARY"  # 示例：x = op y
    CJMP = "CJMP"  # 条件跳转：按真假转向两个标号
    JMP = "JMP"  # 无条件跳转
    LABEL = "LABEL"  # 标号定义
    PRINT = "PRINT"  # 扩展输出指令


@dataclass
class TACInstruction:
    op: TACOp
    result: Optional[Operand] = None
    arg1: Optional[Operand] = None
    arg2: Optional[Operand] = None
    operator: Optional[str] = None  # 算术、关系及逻辑运算符
    label_true: Optional[str] = None
    label_false: Optional[str] = None

    location: Optional[SourceLocation] = None

    def clone(self) -> "TACInstruction":
        """返回当前指令的值拷贝，确保各优化阶段不原地篡改上游指令。"""
        return replace(self)

    def __str__(self) -> str:
        if self.op == TACOp.ASSIGN_CONST:
            return f"{self.result} = {self.arg1}"
        if self.op == TACOp.ASSIGN_VAR:
            return f"{self.result} = {self.arg1}"
        if self.op == TACOp.BINARY:
            return f"{self.result} = {self.arg1} {self.operator} {self.arg2}"
        if self.op == TACOp.UNARY:
            return f"{self.result} = {self.operator} {self.arg1}"
        if self.op == TACOp.CJMP:
            return f"Cjmp ({self.result}, {self.label_true}, {self.label_false})"
        if self.op == TACOp.JMP:
            return f"Jmp {self.arg1}"
        if self.op == TACOp.LABEL:
            return f"Label {self.arg1}"
        if self.op == TACOp.PRINT:
            return f"print {self.arg1}"
        return f"UNKNOWN_TAC({self.op})"

    def get_def(self) -> Optional[str]:
        """返回当前指令定义的变量；不产生定义时返回 None。"""
        if self.op in (TACOp.ASSIGN_CONST, TACOp.ASSIGN_VAR, TACOp.BINARY, TACOp.UNARY):
            return self.result if isinstance(self.result, str) else None
        return None

    def get_uses(self) -> Set[str]:
        """返回当前指令读取的变量集合，供数据流分析使用。"""
        operands: tuple[Optional[Operand], ...]
        if self.op == TACOp.CJMP:
            operands = (self.result,)
        elif self.op == TACOp.BINARY:
            operands = (self.arg1, self.arg2)
        elif self.op in (TACOp.ASSIGN_VAR, TACOp.UNARY, TACOp.PRINT):
            operands = (self.arg1,)
        else:
            operands = ()
        return {operand for operand in operands if isinstance(operand, str)}

    def may_trap(self) -> bool:
        """判断删除当前指令是否可能掩盖运行时错误。"""
        return self.op == TACOp.BINARY and self.operator == "/"


class TACProgram:
    def __init__(self, instructions: Optional[List[TACInstruction]] = None):
        self.instructions: List[TACInstruction] = list(instructions) if instructions else []

    def add(self, instr: TACInstruction) -> None:
        self.instructions.append(instr)

    def clone(self) -> "TACProgram":
        """返回指令序列的深层值拷贝，保障原始中间代码不被后续优化污染。"""
        return TACProgram([instr.clone() for instr in self.instructions])

    def to_string(self) -> str:
        return "\n".join(str(instr) for instr in self.instructions)
