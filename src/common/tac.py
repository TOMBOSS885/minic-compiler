"""
Three-Address Code (TAC) instruction representations for MiniC.
Strictly conforms to the task requirements:
  x = n
  x = y ⊕ z
  x = θ y
  x = y
  Cjmp (x, L1, L2)
  Jmp L
  Label L
  print x (extension)
"""

from enum import Enum
from dataclasses import dataclass
from typing import Optional, List, Any, Set


class TACOp(Enum):
    ASSIGN_CONST = "ASSIGN_CONST"  # x = n
    ASSIGN_VAR = "ASSIGN_VAR"      # x = y
    BINARY = "BINARY"              # x = y op z
    UNARY = "UNARY"                # x = op y
    CJMP = "CJMP"                  # Cjmp (x, L1, L2)
    JMP = "JMP"                    # Jmp L
    LABEL = "LABEL"                # Label L
    PRINT = "PRINT"                # print x


@dataclass
class TACInstruction:
    op: TACOp
    result: Optional[str] = None
    arg1: Optional[Any] = None
    arg2: Optional[Any] = None
    operator: Optional[str] = None  # '+', '-', '*', '/', '<', '==', etc.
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
        """Returns the variable defined by this instruction (if any)."""
        if self.op in (TACOp.ASSIGN_CONST, TACOp.ASSIGN_VAR, TACOp.BINARY, TACOp.UNARY):
            return self.result
        return None

    def get_uses(self) -> Set[str]:
        """Returns the set of variables used (read) by this instruction."""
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
        """Return whether removing this instruction can hide a runtime error."""
        return self.op == TACOp.BINARY and self.operator == "/"


class TACProgram:
    def __init__(self, instructions: Optional[List[TACInstruction]] = None):
        self.instructions: List[TACInstruction] = instructions or []

    def add(self, instr: TACInstruction) -> None:
        self.instructions.append(instr)

    def to_string(self) -> str:
        return "\n".join(str(instr) for instr in self.instructions)
