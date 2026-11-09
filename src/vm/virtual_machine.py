"""
Virtual Machine execution engine for MiniC target instructions.
"""

from typing import Dict, List, Any, Optional
from dataclasses import dataclass
from src.codegen.target_instr import TargetProgram, TargetInstruction


@dataclass
class ExecutionResult:
    stdout: str
    registers: Dict[str, int]
    cycles: int
    halted_normally: bool


class VirtualMachine:
    def __init__(self, max_instructions: int = 100000):
        self.max_instructions = max_instructions
        self.registers: Dict[str, int] = {}
        self.label_map: Dict[str, int] = {}
        self.output_buffer: List[str] = []
        self.pc = 0
        self.cycles = 0

    def _val(self, operand: Any) -> int:
        if operand is None:
            return 0
        if isinstance(operand, int):
            return operand
        s = str(operand)
        if s.isdigit() or (s.startswith("-") and s[1:].isdigit()):
            return int(s)
        if s.lower() == "true":
            return 1
        if s.lower() == "false":
            return 0
        return self.registers.get(s, 0)

    def run(self, program: TargetProgram) -> ExecutionResult:
        instructions = program.instructions
        self.registers.clear()
        self.label_map.clear()
        self.output_buffer.clear()
        self.pc = 0
        self.cycles = 0

        # Pass 1: Build label map
        for idx, instr in enumerate(instructions):
            if instr.mnemonic == "LABEL":
                self.label_map[str(instr.arg1)] = idx

        # Pass 2: Execution loop
        while self.pc < len(instructions) and self.cycles < self.max_instructions:
            instr = instructions[self.pc]
            self.cycles += 1
            op = instr.mnemonic

            if op == "HALT":
                return ExecutionResult(
                    stdout="\n".join(self.output_buffer),
                    registers=dict(self.registers),
                    cycles=self.cycles,
                    halted_normally=True
                )

            elif op == "LOADI":
                dest = str(instr.arg1)
                self.registers[dest] = int(instr.arg2)
                self.pc += 1

            elif op == "MOV":
                dest = str(instr.arg1)
                self.registers[dest] = self._val(instr.arg2)
                self.pc += 1

            elif op == "ADD":
                dest = str(instr.arg1)
                self.registers[dest] = self._val(instr.arg2) + self._val(instr.arg3)
                self.pc += 1

            elif op == "SUB":
                dest = str(instr.arg1)
                self.registers[dest] = self._val(instr.arg2) - self._val(instr.arg3)
                self.pc += 1

            elif op == "MUL":
                dest = str(instr.arg1)
                self.registers[dest] = self._val(instr.arg2) * self._val(instr.arg3)
                self.pc += 1

            elif op == "DIV":
                dest = str(instr.arg1)
                divisor = self._val(instr.arg3)
                if divisor == 0:
                    raise RuntimeError("Runtime error: Division by zero")
                self.registers[dest] = int(self._val(instr.arg2) / divisor)
                self.pc += 1

            elif op == "CMP_LT":
                dest = str(instr.arg1)
                self.registers[dest] = 1 if self._val(instr.arg2) < self._val(instr.arg3) else 0
                self.pc += 1

            elif op == "CMP_LE":
                dest = str(instr.arg1)
                self.registers[dest] = 1 if self._val(instr.arg2) <= self._val(instr.arg3) else 0
                self.pc += 1

            elif op == "CMP_GT":
                dest = str(instr.arg1)
                self.registers[dest] = 1 if self._val(instr.arg2) > self._val(instr.arg3) else 0
                self.pc += 1

            elif op == "CMP_GE":
                dest = str(instr.arg1)
                self.registers[dest] = 1 if self._val(instr.arg2) >= self._val(instr.arg3) else 0
                self.pc += 1

            elif op == "CMP_EQ":
                dest = str(instr.arg1)
                self.registers[dest] = 1 if self._val(instr.arg2) == self._val(instr.arg3) else 0
                self.pc += 1

            elif op == "CMP_NE":
                dest = str(instr.arg1)
                self.registers[dest] = 1 if self._val(instr.arg2) != self._val(instr.arg3) else 0
                self.pc += 1

            elif op == "NOT":
                dest = str(instr.arg1)
                self.registers[dest] = 0 if self._val(instr.arg2) != 0 else 1
                self.pc += 1

            elif op == "NEG":
                dest = str(instr.arg1)
                self.registers[dest] = - self._val(instr.arg2)
                self.pc += 1

            elif op == "AND":
                dest = str(instr.arg1)
                v1 = self._val(instr.arg2)
                v2 = self._val(instr.arg3)
                self.registers[dest] = 1 if (v1 != 0 and v2 != 0) else 0
                self.pc += 1

            elif op == "OR":
                dest = str(instr.arg1)
                v1 = self._val(instr.arg2)
                v2 = self._val(instr.arg3)
                self.registers[dest] = 1 if (v1 != 0 or v2 != 0) else 0
                self.pc += 1

            elif op == "CJMP":
                cond_val = self._val(instr.arg1)
                if cond_val != 0:
                    self.pc = self.label_map[str(instr.arg2)]
                else:
                    self.pc = self.label_map[str(instr.arg3)]

            elif op == "JMP":
                self.pc = self.label_map[str(instr.arg1)]

            elif op == "LABEL":
                self.pc += 1

            elif op == "PRINT":
                val = self._val(instr.arg1)
                self.output_buffer.append(str(val))
                self.pc += 1

            else:
                raise RuntimeError(f"Unknown target instruction mnemonic: {op}")

        if self.cycles >= self.max_instructions:
            raise TimeoutError("Execution exceeded maximum instruction limit (infinite loop detected)")

        return ExecutionResult(
            stdout="\n".join(self.output_buffer),
            registers=dict(self.registers),
            cycles=self.cycles,
            halted_normally=True
        )
