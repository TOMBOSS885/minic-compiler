"""目标代码生成器：将 TAC 映射为寄存器式虚拟机指令，支持可选汇编窥孔优化。"""

from typing import Dict, Optional

from src.codegen.target_instr import TargetInstruction, TargetProgram
from src.common.tac import Operand, TACOp, TACProgram
from src.optimizer.peephole import PeepholeOptimizer


class CodeGenerator:
    _BINARY_MNEMONICS = {
        "+": "ADD",
        "-": "SUB",
        "*": "MUL",
        "/": "DIV",
        "<": "CMP_LT",
        "<=": "CMP_LE",
        ">": "CMP_GT",
        ">=": "CMP_GE",
        "==": "CMP_EQ",
        "!=": "CMP_NE",
        "&&": "AND",
        "||": "OR",
    }
    _UNARY_MNEMONICS = {"-": "NEG", "!": "NOT"}

    def __init__(self, reg_map: Optional[Dict[str, str]] = None):
        """reg_map 将变量和临时量映射到虚拟寄存器；省略时保留虚拟寄存器名。"""
        self.reg_map = dict(reg_map) if reg_map else {}

    def _resolve(self, var_or_const: Optional[Operand]) -> Operand:
        if var_or_const is None:
            raise ValueError("TAC instruction is missing an operand")
        if isinstance(var_or_const, int):
            return var_or_const
        return self.reg_map.get(var_or_const, var_or_const)

    def generate(self, tac_prog: TACProgram, peephole: bool = True) -> TargetProgram:
        """将三地址码翻译为目标指令序列；默认启用汇编级窥孔优化以兼容既有调用方。"""
        prog = TargetProgram()

        for tac in tac_prog.instructions:
            if tac.op == TACOp.ASSIGN_CONST:
                dest = self._resolve(tac.result)
                prog.add(TargetInstruction("LOADI", dest, tac.arg1))

            elif tac.op == TACOp.ASSIGN_VAR:
                dest = self._resolve(tac.result)
                src = self._resolve(tac.arg1)
                prog.add(TargetInstruction("MOV", dest, src))

            elif tac.op == TACOp.BINARY:
                dest = self._resolve(tac.result)
                left = self._resolve(tac.arg1)
                right = self._resolve(tac.arg2)
                if tac.operator is None:
                    raise ValueError("Binary TAC instruction is missing an operator")
                mnemonic = self._BINARY_MNEMONICS.get(tac.operator)
                if mnemonic is None:
                    raise ValueError(f"Unsupported TAC binary operator: {tac.operator!r}")
                prog.add(TargetInstruction(mnemonic, dest, left, right))

            elif tac.op == TACOp.UNARY:
                dest = self._resolve(tac.result)
                operand = self._resolve(tac.arg1)
                if tac.operator is None:
                    raise ValueError("Unary TAC instruction is missing an operator")
                mnemonic = self._UNARY_MNEMONICS.get(tac.operator)
                if mnemonic is None:
                    raise ValueError(f"Unsupported TAC unary operator: {tac.operator!r}")
                prog.add(TargetInstruction(mnemonic, dest, operand))

            elif tac.op == TACOp.CJMP:
                cond = self._resolve(tac.result)
                prog.add(TargetInstruction("CJMP", cond, tac.label_true, tac.label_false))

            elif tac.op == TACOp.JMP:
                prog.add(TargetInstruction("JMP", tac.arg1))

            elif tac.op == TACOp.LABEL:
                prog.add(TargetInstruction("LABEL", tac.arg1))

            elif tac.op == TACOp.PRINT:
                val = self._resolve(tac.arg1)
                prog.add(TargetInstruction("PRINT", val))

            else:
                raise ValueError(f"Unsupported TAC operation: {tac.op!r}")

            prog.instructions[-1].location = tac.location
        prog.add(TargetInstruction("HALT"))
        return PeepholeOptimizer.optimize_asm(prog) if peephole else prog
