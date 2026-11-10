"""寄存器式虚拟机：预解码指令和标签，使用整数寄存器索引解释执行目标代码。"""

from dataclasses import dataclass
from typing import Any, Dict, List, Tuple

from src.codegen.target_instr import TargetProgram
from src.common.arithmetic import trunc_div


@dataclass
class ExecutionResult:
    stdout: str
    registers: Dict[str, int]
    cycles: int
    halted_normally: bool


# 整数操作码，减少执行循环中的字符串比较
OP_HALT = 0
OP_LOADI = 1
OP_MOV = 2
OP_ADD = 3
OP_SUB = 4
OP_MUL = 5
OP_DIV = 6
OP_CMP_LT = 7
OP_CMP_LE = 8
OP_CMP_GT = 9
OP_CMP_GE = 10
OP_CMP_EQ = 11
OP_CMP_NE = 12
OP_NOT = 13
OP_NEG = 14
OP_AND = 15
OP_OR = 16
OP_CJMP = 17
OP_JMP = 18
OP_LABEL = 19
OP_PRINT = 20

OPCODE_MAP = {
    "HALT": OP_HALT,
    "LOADI": OP_LOADI,
    "MOV": OP_MOV,
    "ADD": OP_ADD,
    "SUB": OP_SUB,
    "MUL": OP_MUL,
    "DIV": OP_DIV,
    "CMP_LT": OP_CMP_LT,
    "CMP_LE": OP_CMP_LE,
    "CMP_GT": OP_CMP_GT,
    "CMP_GE": OP_CMP_GE,
    "CMP_EQ": OP_CMP_EQ,
    "CMP_NE": OP_CMP_NE,
    "NOT": OP_NOT,
    "NEG": OP_NEG,
    "AND": OP_AND,
    "OR": OP_OR,
    "CJMP": OP_CJMP,
    "JMP": OP_JMP,
    "LABEL": OP_LABEL,
    "PRINT": OP_PRINT,
}


@dataclass
class DecodedInstruction:
    op: int
    dest: int
    arg1_val: int
    arg1_is_reg: bool
    arg2_val: int
    arg2_is_reg: bool
    target_pc1: int = -1
    target_pc2: int = -1


class VirtualMachine:
    def __init__(self, max_instructions: int = 1000000):
        if max_instructions <= 0:
            raise ValueError("max_instructions must be positive")
        self.max_instructions = max_instructions
        self.registers: Dict[str, int] = {}
        self.output_buffer: List[str] = []
        self.cycles = 0

    def _parse_const_or_reg(self, val: Any, reg_to_id: Dict[str, int]) -> Tuple[int, bool]:
        """返回数值及寄存器标记；标记为真时数值为寄存器索引，否则为立即数。"""
        if val is None:
            return 0, False
        if isinstance(val, int):
            return val, False
        s = str(val)
        if s.isdigit():
            return int(s), False
        if s.startswith("-") and s[1:].isdigit():
            return int(s), False
        # 布尔常量已在 IR 阶段变为整数；TRUE、False 等仍是合法的用户变量名。

        # 将寄存器名称映射为数组索引
        if s not in reg_to_id:
            reg_to_id[s] = len(reg_to_id)
        return reg_to_id[s], True

    def _compile_to_bytecode(
        self, program: TargetProgram
    ) -> Tuple[List[DecodedInstruction], Dict[int, str], int]:
        reg_to_id: Dict[str, int] = {}
        label_to_pc: Dict[str, int] = {}
        instructions = program.instructions

        # 第一遍扫描：建立标号到指令位置的映射
        for idx, instr in enumerate(instructions):
            if instr.mnemonic == "LABEL":
                label_to_pc[str(instr.arg1)] = idx

        # 第二遍扫描：解码为使用寄存器索引的指令结构
        decoded: List[DecodedInstruction] = []
        for idx, instr in enumerate(instructions):
            try:
                op_code = OPCODE_MAP[instr.mnemonic]
            except KeyError as exc:
                raise RuntimeError(
                    f"Unknown target instruction mnemonic: {instr.mnemonic!r}"
                ) from exc

            dest_id = -1
            if instr.arg1 is not None and op_code not in (OP_JMP, OP_LABEL, OP_PRINT, OP_CJMP):
                s_dest = str(instr.arg1)
                if s_dest not in reg_to_id:
                    reg_to_id[s_dest] = len(reg_to_id)
                dest_id = reg_to_id[s_dest]

            a1_val, a1_is_reg = 0, False
            a2_val, a2_is_reg = 0, False
            t_pc1, t_pc2 = -1, -1

            if op_code == OP_LOADI:
                if instr.arg2 is None:
                    raise RuntimeError(f"LOADI instruction {idx} is missing an immediate value")
                a1_val = int(instr.arg2)
            elif op_code == OP_MOV:
                a1_val, a1_is_reg = self._parse_const_or_reg(instr.arg2, reg_to_id)
            elif op_code in (
                OP_ADD,
                OP_SUB,
                OP_MUL,
                OP_DIV,
                OP_CMP_LT,
                OP_CMP_LE,
                OP_CMP_GT,
                OP_CMP_GE,
                OP_CMP_EQ,
                OP_CMP_NE,
                OP_AND,
                OP_OR,
            ):
                a1_val, a1_is_reg = self._parse_const_or_reg(instr.arg2, reg_to_id)
                a2_val, a2_is_reg = self._parse_const_or_reg(instr.arg3, reg_to_id)
            elif op_code in (OP_NOT, OP_NEG):
                a1_val, a1_is_reg = self._parse_const_or_reg(instr.arg2, reg_to_id)
            elif op_code == OP_CJMP:
                a1_val, a1_is_reg = self._parse_const_or_reg(instr.arg1, reg_to_id)
                try:
                    t_pc1 = label_to_pc[str(instr.arg2)]
                    t_pc2 = label_to_pc[str(instr.arg3)]
                except KeyError as exc:
                    raise RuntimeError(
                        f"Unknown conditional jump target in instruction {idx}"
                    ) from exc
            elif op_code == OP_JMP:
                try:
                    t_pc1 = label_to_pc[str(instr.arg1)]
                except KeyError as exc:
                    raise RuntimeError(
                        f"Unknown jump target {instr.arg1!r} in instruction {idx}"
                    ) from exc
            elif op_code == OP_PRINT:
                a1_val, a1_is_reg = self._parse_const_or_reg(instr.arg1, reg_to_id)

            decoded.append(
                DecodedInstruction(
                    op=op_code,
                    dest=dest_id,
                    arg1_val=a1_val,
                    arg1_is_reg=a1_is_reg,
                    arg2_val=a2_val,
                    arg2_is_reg=a2_is_reg,
                    target_pc1=t_pc1,
                    target_pc2=t_pc2,
                )
            )

        id_to_reg = {v: k for k, v in reg_to_id.items()}
        return decoded, id_to_reg, len(reg_to_id)

    def run(self, program: TargetProgram) -> ExecutionResult:
        decoded, id_to_reg, num_regs = self._compile_to_bytecode(program)
        regs: List[int] = [0] * max(num_regs, 1)
        self.output_buffer.clear()
        self.cycles = 0

        pc = 0
        n_instr = len(decoded)
        max_cyc = self.max_instructions
        halted = False

        while pc < n_instr and self.cycles < max_cyc:
            inst = decoded[pc]
            self.cycles += 1
            op = inst.op

            if op == OP_HALT:
                halted = True
                break

            elif op == OP_LOADI:
                regs[inst.dest] = inst.arg1_val
                pc += 1

            elif op == OP_MOV:
                regs[inst.dest] = regs[inst.arg1_val] if inst.arg1_is_reg else inst.arg1_val
                pc += 1

            elif op == OP_ADD:
                v1 = regs[inst.arg1_val] if inst.arg1_is_reg else inst.arg1_val
                v2 = regs[inst.arg2_val] if inst.arg2_is_reg else inst.arg2_val
                regs[inst.dest] = v1 + v2
                pc += 1

            elif op == OP_SUB:
                v1 = regs[inst.arg1_val] if inst.arg1_is_reg else inst.arg1_val
                v2 = regs[inst.arg2_val] if inst.arg2_is_reg else inst.arg2_val
                regs[inst.dest] = v1 - v2
                pc += 1

            elif op == OP_MUL:
                v1 = regs[inst.arg1_val] if inst.arg1_is_reg else inst.arg1_val
                v2 = regs[inst.arg2_val] if inst.arg2_is_reg else inst.arg2_val
                regs[inst.dest] = v1 * v2
                pc += 1

            elif op == OP_DIV:
                v1 = regs[inst.arg1_val] if inst.arg1_is_reg else inst.arg1_val
                v2 = regs[inst.arg2_val] if inst.arg2_is_reg else inst.arg2_val
                if v2 == 0:
                    raise RuntimeError("Runtime error: Division by zero")
                # 整数除法向零截断，全程使用整数计算，避免浮点精度损失。
                regs[inst.dest] = trunc_div(v1, v2)
                pc += 1

            elif op == OP_CMP_LT:
                v1 = regs[inst.arg1_val] if inst.arg1_is_reg else inst.arg1_val
                v2 = regs[inst.arg2_val] if inst.arg2_is_reg else inst.arg2_val
                regs[inst.dest] = 1 if v1 < v2 else 0
                pc += 1

            elif op == OP_CMP_LE:
                v1 = regs[inst.arg1_val] if inst.arg1_is_reg else inst.arg1_val
                v2 = regs[inst.arg2_val] if inst.arg2_is_reg else inst.arg2_val
                regs[inst.dest] = 1 if v1 <= v2 else 0
                pc += 1

            elif op == OP_CMP_GT:
                v1 = regs[inst.arg1_val] if inst.arg1_is_reg else inst.arg1_val
                v2 = regs[inst.arg2_val] if inst.arg2_is_reg else inst.arg2_val
                regs[inst.dest] = 1 if v1 > v2 else 0
                pc += 1

            elif op == OP_CMP_GE:
                v1 = regs[inst.arg1_val] if inst.arg1_is_reg else inst.arg1_val
                v2 = regs[inst.arg2_val] if inst.arg2_is_reg else inst.arg2_val
                regs[inst.dest] = 1 if v1 >= v2 else 0
                pc += 1

            elif op == OP_CMP_EQ:
                v1 = regs[inst.arg1_val] if inst.arg1_is_reg else inst.arg1_val
                v2 = regs[inst.arg2_val] if inst.arg2_is_reg else inst.arg2_val
                regs[inst.dest] = 1 if v1 == v2 else 0
                pc += 1

            elif op == OP_CMP_NE:
                v1 = regs[inst.arg1_val] if inst.arg1_is_reg else inst.arg1_val
                v2 = regs[inst.arg2_val] if inst.arg2_is_reg else inst.arg2_val
                regs[inst.dest] = 1 if v1 != v2 else 0
                pc += 1

            elif op == OP_NOT:
                v1 = regs[inst.arg1_val] if inst.arg1_is_reg else inst.arg1_val
                regs[inst.dest] = 0 if v1 != 0 else 1
                pc += 1

            elif op == OP_NEG:
                v1 = regs[inst.arg1_val] if inst.arg1_is_reg else inst.arg1_val
                regs[inst.dest] = -v1
                pc += 1

            elif op == OP_AND:
                v1 = regs[inst.arg1_val] if inst.arg1_is_reg else inst.arg1_val
                v2 = regs[inst.arg2_val] if inst.arg2_is_reg else inst.arg2_val
                regs[inst.dest] = 1 if (v1 != 0 and v2 != 0) else 0
                pc += 1

            elif op == OP_OR:
                v1 = regs[inst.arg1_val] if inst.arg1_is_reg else inst.arg1_val
                v2 = regs[inst.arg2_val] if inst.arg2_is_reg else inst.arg2_val
                regs[inst.dest] = 1 if (v1 != 0 or v2 != 0) else 0
                pc += 1

            elif op == OP_CJMP:
                v = regs[inst.arg1_val] if inst.arg1_is_reg else inst.arg1_val
                pc = inst.target_pc1 if v != 0 else inst.target_pc2

            elif op == OP_JMP:
                pc = inst.target_pc1

            elif op == OP_LABEL:
                pc += 1

            elif op == OP_PRINT:
                val = regs[inst.arg1_val] if inst.arg1_is_reg else inst.arg1_val
                self.output_buffer.append(str(val))
                pc += 1

            else:
                raise RuntimeError(f"Unknown target instruction opcode: {op}")

        if not halted and pc < n_instr and self.cycles >= max_cyc:
            raise TimeoutError(
                "Execution exceeded maximum instruction limit (infinite loop detected)"
            )

        # 把寄存器数组恢复为便于查看的名称到数值映射
        final_registers = {id_to_reg[i]: regs[i] for i in range(num_regs)}
        self.registers = final_registers

        return ExecutionResult(
            stdout="\n".join(self.output_buffer),
            registers=final_registers,
            cycles=self.cycles,
            halted_normally=halted,
        )
