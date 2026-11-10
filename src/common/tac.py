"""三地址码定义：常量赋值、数据移动、二元和一元运算、条件跳转、无条件跳转、标号及输出。"""

from enum import Enum
from dataclasses import dataclass
from typing import Optional, List, Any, Set


class TACOp(Enum):
    ASSIGN_CONST = "ASSIGN_CONST"  # 示例：x = n
    ASSIGN_VAR = "ASSIGN_VAR"      # 示例：x = y
    BINARY = "BINARY"              # 示例：x = y op z
    UNARY = "UNARY"                # 示例：x = op y
    CJMP = "CJMP"                  # 条件跳转：按真假转向两个标号
    JMP = "JMP"                    # 无条件跳转
    LABEL = "LABEL"                # 标号定义
    PRINT = "PRINT"                # 扩展输出指令


@dataclass
class TACInstruction:
    op: TACOp
    result: Optional[str] = None
    arg1: Optional[Any] = None
    arg2: Optional[Any] = None
    operator: Optional[str] = None  # 算术、关系及逻辑运算符
    label_true: Optional[str] = None
    label_false: Optional[str] = None

    def __str__(self) -> str:
        if self.op == TACOp.ASSIGN_CONST:
            return f"{self.result} = {self.arg1}"
        elif self.op == TACOp.ASSIGN_VAR:
            return f"{self.result} = {self.arg1}"
        elif self.op == TACOp.BINARY:
            return f"{self.result} = {self.arg1} {self.operator} {self.arg2}"
        elif self.op == TACOp.UNARY:
            return f"{self.result} = {self.operator} {self.arg1}"
        elif self.op == TACOp.CJMP:
            return f"Cjmp ({self.result}, {self.label_true}, {self.label_false})"
        elif self.op == TACOp.JMP:
            return f"Jmp {self.arg1}"
        elif self.op == TACOp.LABEL:
            return f"Label {self.arg1}"
        elif self.op == TACOp.PRINT:
            return f"print {self.arg1}"
        return f"UNKNOWN_TAC({self.op})"

    def get_def(self) -> Optional[str]:
        """返回当前指令定义的变量；不产生定义时返回 None。"""
        if self.op in (TACOp.ASSIGN_CONST, TACOp.ASSIGN_VAR, TACOp.BINARY, TACOp.UNARY):
            return self.result
        return None

    def get_uses(self) -> Set[str]:
        """返回当前指令读取的变量集合，供数据流分析使用。"""
        uses = set()
        if self.op == TACOp.ASSIGN_VAR:
            if isinstance(self.arg1, str) and not self.arg1.startswith('"'):
                uses.add(self.arg1)
        elif self.op == TACOp.BINARY:
            for a in (self.arg1, self.arg2):
                if isinstance(a, str) and not a.startswith('"'):
                    uses.add(a)
        elif self.op == TACOp.UNARY:
            if isinstance(self.arg1, str):
                uses.add(self.arg1)
        elif self.op == TACOp.CJMP:
            if self.result:
                uses.add(self.result)
        elif self.op == TACOp.PRINT:
            if isinstance(self.arg1, str):
                uses.add(self.arg1)
        return uses

    def may_trap(self) -> bool:
        """判断删除当前指令是否可能掩盖运行时错误。"""
        return self.op == TACOp.BINARY and self.operator == "/"


class TACProgram:
    def __init__(self, instructions: Optional[List[TACInstruction]] = None):
        self.instructions: List[TACInstruction] = instructions or []

    def add(self, instr: TACInstruction) -> None:
        self.instructions.append(instr)

    def to_string(self) -> str:
        return "\n".join(str(instr) for instr in self.instructions)
