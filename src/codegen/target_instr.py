"""目标指令与目标程序的数据结构及汇编文本输出。"""

from dataclasses import dataclass, replace
from typing import Any, List, Optional

from src.common.errors import SourceLocation


@dataclass
class TargetInstruction:
    mnemonic: str
    arg1: Optional[Any] = None
    arg2: Optional[Any] = None
    arg3: Optional[Any] = None

    location: Optional[SourceLocation] = None

    def clone(self) -> "TargetInstruction":
        """返回目标汇编指令的值拷贝。"""
        return replace(self)

    def __str__(self) -> str:
        if self.mnemonic == "LABEL":
            return f"{self.arg1}:"
        args = [str(a) for a in (self.arg1, self.arg2, self.arg3) if a is not None]
        arg_str = ", ".join(args)
        if arg_str:
            return f"    {self.mnemonic:<8} {arg_str}"
        return f"    {self.mnemonic}"


class TargetProgram:
    def __init__(self, instructions: Optional[List[TargetInstruction]] = None):
        self.instructions: List[TargetInstruction] = list(instructions) if instructions else []

    def add(self, instr: TargetInstruction) -> None:
        self.instructions.append(instr)

    def clone(self) -> "TargetProgram":
        """返回目标汇编程序的深层值拷贝。"""
        return TargetProgram([instr.clone() for instr in self.instructions])

    def to_string(self) -> str:
        return "\n".join(str(i) for i in self.instructions)
