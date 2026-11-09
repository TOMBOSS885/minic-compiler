"""
Target Machine Instructions definition for MiniC.
"""

from dataclasses import dataclass
from typing import Optional, List, Any


@dataclass
class TargetInstruction:
    mnemonic: str
    arg1: Optional[Any] = None
    arg2: Optional[Any] = None
    arg3: Optional[Any] = None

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
        self.instructions: List[TargetInstruction] = instructions or []

    def add(self, instr: TargetInstruction) -> None:
        self.instructions.append(instr)

    def to_string(self) -> str:
        return "\n".join(str(i) for i in self.instructions)
