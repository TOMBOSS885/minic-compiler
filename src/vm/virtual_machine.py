"""寄存器式虚拟机：预解码指令和标签，使用整数操作码枚举与寄存器数组高效解释执行目标代码。"""

from dataclasses import dataclass
from enum import IntEnum
from typing import Any, Dict, List, Tuple

from src.codegen.target_instr import TargetProgram
from src.common.arithmetic import trunc_div
from src.common.limits import MAX_OUTPUT_BYTES, MAX_OUTPUT_LINES, check_int_range


@dataclass
class ExecutionResult:
    stdout: str
    registers: Dict[str, int]
    cycles: int
    halted_normally: bool
    output_truncated: bool = False


class Opcode(IntEnum):
    """目标虚拟机整数操作码定义，消除裸整型魔数并减少主循环字符串比较。"""

    HALT = 0
    LOADI = 1
    MOV = 2
    ADD = 3
    SUB = 4
    MUL = 5
    DIV = 6
    CMP_LT = 7
    CMP_LE = 8
    CMP_GT = 9
    CMP_GE = 10
    CMP_EQ = 11
    CMP_NE = 12
    NOT = 13
    NEG = 14
    AND = 15
    OR = 16
    CJMP = 17
    JMP = 18
    LABEL = 19
    PRINT = 20


# 保留模块级操作码常量别名，确保外部引用完全向后兼容。
OP_HALT = int(Opcode.HALT)
OP_LOADI = int(Opcode.LOADI)
OP_MOV = int(Opcode.MOV)
OP_ADD = int(Opcode.ADD)
OP_SUB = int(Opcode.SUB)
OP_MUL = int(Opcode.MUL)
OP_DIV = int(Opcode.DIV)
OP_CMP_LT = int(Opcode.CMP_LT)
OP_CMP_LE = int(Opcode.CMP_LE)
OP_CMP_GT = int(Opcode.CMP_GT)
OP_CMP_GE = int(Opcode.CMP_GE)
OP_CMP_EQ = int(Opcode.CMP_EQ)
OP_CMP_NE = int(Opcode.CMP_NE)
OP_NOT = int(Opcode.NOT)
OP_NEG = int(Opcode.NEG)
OP_AND = int(Opcode.AND)
OP_OR = int(Opcode.OR)
OP_CJMP = int(Opcode.CJMP)
OP_JMP = int(Opcode.JMP)
OP_LABEL = int(Opcode.LABEL)
OP_PRINT = int(Opcode.PRINT)

OPCODE_MAP: Dict[str, int] = {member.name: int(member) for member in Opcode}

_BINARY_OPCODES = frozenset(
    {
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
    }
)
_UNARY_OPCODES = frozenset({OP_NOT, OP_NEG})
_DEST_OPCODES = frozenset({OP_LOADI, OP_MOV}) | _BINARY_OPCODES | _UNARY_OPCODES


@dataclass(frozen=True)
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
    def __init__(self, max_instructions: int = 1_000_000):
        if max_instructions <= 0:
            raise ValueError("max_instructions must be positive")
        self.max_instructions = max_instructions
        self.registers: Dict[str, int] = {}
        self.output_buffer: List[str] = []
        self.cycles = 0

    @staticmethod
    def _parse_const_or_reg(val: Any, reg_to_id: Dict[str, int]) -> Tuple[int, bool]:
        """解析操作数为立即数或寄存器索引；布尔标记为真时返回寄存器槽位。"""
        if val is None:
            return 0, False
        if isinstance(val, int):
            return int(val), False
        s = str(val)
        if s.isdecimal() or (s.startswith("-") and s[1:].isdecimal()):
            return int(s), False
        # 布尔字面量在 IR 阶段已转为整数 0/1，因此 TRUE/False 等仍视作合法变量名。
        if not isinstance(val, str) or not (
            (s.isidentifier() or (s[0].isalpha() or s[0] == "_") and s.replace("_", "a").isalnum())
            or (s.startswith("$") and s[1:].replace(":", "a").replace("_", "a").isalnum())
        ):
            raise RuntimeError(f"Invalid register {s!r}")
        if s not in reg_to_id:
            reg_to_id[s] = len(reg_to_id)
        return reg_to_id[s], True

    @staticmethod
    def _eval_binary_opcode(op: int, v1: int, v2: int) -> int:
        """统一执行双操作数算术、关系与逻辑指令求值。"""
        if op == OP_ADD:
            return v1 + v2
        if op == OP_SUB:
            return v1 - v2
        if op == OP_MUL:
            return v1 * v2
        if op == OP_DIV:
            if v2 == 0:
                raise RuntimeError("Runtime error: Division by zero")
            return trunc_div(v1, v2)
        if op == OP_CMP_LT:
            return 1 if v1 < v2 else 0
        if op == OP_CMP_LE:
            return 1 if v1 <= v2 else 0
        if op == OP_CMP_GT:
            return 1 if v1 > v2 else 0
        if op == OP_CMP_GE:
            return 1 if v1 >= v2 else 0
        if op == OP_CMP_EQ:
            return 1 if v1 == v2 else 0
        if op == OP_CMP_NE:
            return 1 if v1 != v2 else 0
        if op == OP_AND:
            return 1 if (v1 != 0 and v2 != 0) else 0
        return 1 if (v1 != 0 or v2 != 0) else 0

    def _compile_to_bytecode(
        self, program: TargetProgram
    ) -> Tuple[List[DecodedInstruction], Dict[int, str], int]:
        reg_to_id: Dict[str, int] = {}
        label_to_pc: Dict[str, int] = {}
        instructions = program.instructions

        # 第一遍扫描：建立标号到指令计数的映射
        for idx, instr in enumerate(instructions):
            if instr.mnemonic == "LABEL":
                if not isinstance(instr.arg1, str) or not instr.arg1.isidentifier():
                    raise RuntimeError(f"LABEL instruction {idx} has an invalid label name")
                if str(instr.arg1) in label_to_pc:
                    raise RuntimeError(f"Duplicate label {instr.arg1}")
                label_to_pc[str(instr.arg1)] = idx

        # 第二遍扫描：校验操作数完整性并预解码为整数槽位字节码
        decoded: List[DecodedInstruction] = []
        for idx, instr in enumerate(instructions):
            try:
                op_code = OPCODE_MAP[instr.mnemonic]
            except KeyError as exc:
                raise RuntimeError(
                    f"Unknown target instruction mnemonic: {instr.mnemonic!r}"
                ) from exc

            # 按指令类别校验参数个数，避免缺失的源寄存器被解释成零。
            count = (
                3
                if op_code in _BINARY_OPCODES or op_code == OP_CJMP
                else 2
                if op_code in _DEST_OPCODES
                else 0
                if op_code == OP_HALT
                else 1
            )
            args = (instr.arg1, instr.arg2, instr.arg3)
            if any(x is None or x == "" for x in args[:count]) or any(
                x is not None for x in args[count:]
            ):
                raise RuntimeError(f"Invalid operands at instruction {idx}: {instr.mnemonic}")
            if op_code in _DEST_OPCODES and (
                not isinstance(instr.arg1, str) or instr.arg1.lstrip("-").isdigit()
            ):
                raise RuntimeError(f"Invalid register at instruction {idx}")
            dest_id = -1
            if op_code in _DEST_OPCODES:
                if instr.arg1 is None or str(instr.arg1) == "":
                    raise RuntimeError(
                        f"{instr.mnemonic} instruction {idx} is missing a destination register"
                    )
                s_dest = str(instr.arg1)
                self._parse_const_or_reg(s_dest, reg_to_id)
                dest_id = reg_to_id[s_dest]

            a1_val, a1_is_reg = 0, False
            a2_val, a2_is_reg = 0, False
            t_pc1, t_pc2 = -1, -1

            if op_code == OP_LOADI:
                if not isinstance(instr.arg2, (int, str)):
                    raise RuntimeError(f"LOADI instruction {idx} has an invalid immediate value")
                try:
                    a1_val = int(instr.arg2)
                except (TypeError, ValueError) as exc:
                    raise RuntimeError(
                        f"LOADI instruction {idx} has invalid immediate value {instr.arg2!r}"
                    ) from exc
            elif op_code == OP_MOV:
                a1_val, a1_is_reg = self._parse_const_or_reg(instr.arg2, reg_to_id)
            elif op_code in _BINARY_OPCODES:
                a1_val, a1_is_reg = self._parse_const_or_reg(instr.arg2, reg_to_id)
                a2_val, a2_is_reg = self._parse_const_or_reg(instr.arg3, reg_to_id)
            elif op_code in _UNARY_OPCODES:
                a1_val, a1_is_reg = self._parse_const_or_reg(instr.arg2, reg_to_id)
            elif op_code == OP_CJMP:
                a1_val, a1_is_reg = self._parse_const_or_reg(instr.arg1, reg_to_id)
                if instr.arg2 is None or instr.arg3 is None:
                    raise RuntimeError(f"CJMP instruction {idx} is missing branch target labels")
                try:
                    t_pc1 = label_to_pc[str(instr.arg2)]
                    t_pc2 = label_to_pc[str(instr.arg3)]
                except KeyError as exc:
                    raise RuntimeError(
                        f"Unknown conditional jump target in instruction {idx}"
                    ) from exc
            elif op_code == OP_JMP:
                if instr.arg1 is None:
                    raise RuntimeError(f"JMP instruction {idx} is missing target label")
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
        """执行目标程序并返回独立的结果快照，局部变量驱动主循环避免残留状态干扰。"""
        self.output_buffer = []
        self.registers = {}
        self.cycles = 0
        decoded, id_to_reg, num_regs = self._compile_to_bytecode(program)
        regs: List[int] = [0] * max(num_regs, 1)
        output_lines: List[str] = []
        output_bytes = 0
        output_truncated = False
        cycles = 0

        pc = 0
        n_instr = len(decoded)
        max_cyc = self.max_instructions
        halted = False

        try:
            while pc < n_instr and cycles < max_cyc:
                inst = decoded[pc]
                cycles += 1
                op = inst.op

                if op == OP_HALT:
                    halted = True
                    break

                if op == OP_LOADI:
                    regs[inst.dest] = check_int_range(inst.arg1_val)
                    pc += 1
                elif op == OP_MOV:
                    regs[inst.dest] = check_int_range(
                        regs[inst.arg1_val] if inst.arg1_is_reg else inst.arg1_val
                    )
                    pc += 1
                elif op in _BINARY_OPCODES:
                    v1 = regs[inst.arg1_val] if inst.arg1_is_reg else inst.arg1_val
                    v2 = regs[inst.arg2_val] if inst.arg2_is_reg else inst.arg2_val
                    regs[inst.dest] = check_int_range(self._eval_binary_opcode(op, v1, v2))
                    pc += 1
                elif op == OP_NOT:
                    v1 = regs[inst.arg1_val] if inst.arg1_is_reg else inst.arg1_val
                    regs[inst.dest] = 0 if v1 != 0 else 1
                    pc += 1
                elif op == OP_NEG:
                    v1 = regs[inst.arg1_val] if inst.arg1_is_reg else inst.arg1_val
                    regs[inst.dest] = check_int_range(-v1)
                    pc += 1
                elif op == OP_CJMP:
                    cond_val = regs[inst.arg1_val] if inst.arg1_is_reg else inst.arg1_val
                    pc = inst.target_pc1 if cond_val != 0 else inst.target_pc2
                elif op == OP_JMP:
                    pc = inst.target_pc1
                elif op == OP_LABEL:
                    pc += 1
                elif op == OP_PRINT:
                    val = regs[inst.arg1_val] if inst.arg1_is_reg else inst.arg1_val
                    if not output_truncated:
                        text = str(val)
                        if (
                            len(output_lines) >= MAX_OUTPUT_LINES
                            or output_bytes + len(text) + 1 > MAX_OUTPUT_BYTES
                        ):
                            output_truncated = True
                            output_lines.append(
                                f"[output truncated: exceeded {MAX_OUTPUT_LINES} lines / "
                                f"{MAX_OUTPUT_BYTES} bytes limit]"
                            )
                        else:
                            output_lines.append(text)
                            output_bytes += len(text) + 1
                    pc += 1
                else:
                    raise RuntimeError(f"Unknown target instruction opcode: {op}")
        except RuntimeError as error:
            setattr(error, "location", program.instructions[pc].location)
            setattr(error, "partial_stdout", "\n".join(output_lines))
            raise
        finally:
            self.cycles = cycles
            self.output_buffer = list(output_lines)

        if not halted and pc < n_instr and cycles >= max_cyc:
            timeout = TimeoutError(
                "Execution exceeded maximum instruction limit (infinite loop detected)"
            )

            setattr(timeout, "location", program.instructions[pc].location)
            setattr(timeout, "partial_stdout", "\n".join(output_lines))
            raise timeout
        final_registers = {id_to_reg[i]: regs[i] for i in range(num_regs)}
        self.registers = dict(final_registers)

        return ExecutionResult(
            stdout="\n".join(output_lines),
            registers=final_registers,
            cycles=cycles,
            halted_normally=halted,
            output_truncated=output_truncated,
        )
