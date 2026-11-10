"""MiniC TAC 和汇编局部优化测试。"""

import unittest

from src.codegen.target_instr import TargetInstruction, TargetProgram
from src.common.tac import TACInstruction, TACOp, TACProgram
from src.optimizer.peephole import PeepholeOptimizer


class TestPeepholeOptimizer(unittest.TestCase):
    def test_algebraic_simplifications(self):
        tac = TACProgram(
            [
                TACInstruction(TACOp.BINARY, result="t1", arg1="a", arg2=0, operator="+"),
                TACInstruction(TACOp.BINARY, result="t2", arg1="b", arg2=1, operator="*"),
                TACInstruction(TACOp.BINARY, result="t3", arg1="c", arg2=0, operator="*"),
                TACInstruction(
                    TACOp.BINARY, result="t4", arg1="d", arg2=2, operator="*"
                ),  # 强度削弱
                TACInstruction(TACOp.BINARY, result="t5", arg1="e", arg2=1, operator="/"),
            ]
        )
        opt_tac = PeepholeOptimizer.optimize_tac(tac)
        instrs = opt_tac.instructions

        # 验证加零化为变量移动
        self.assertEqual(instrs[0].op, TACOp.ASSIGN_VAR)
        self.assertEqual(instrs[0].arg1, "a")

        # 验证乘一化为变量移动
        self.assertEqual(instrs[1].op, TACOp.ASSIGN_VAR)
        self.assertEqual(instrs[1].arg1, "b")

        # 验证乘零化为常量零
        self.assertEqual(instrs[2].op, TACOp.ASSIGN_CONST)
        self.assertEqual(instrs[2].arg1, 0)

        # 验证乘二化为自身相加
        self.assertEqual(instrs[3].op, TACOp.BINARY)
        self.assertEqual(instrs[3].operator, "+")
        self.assertEqual(instrs[3].arg1, "d")
        self.assertEqual(instrs[3].arg2, "d")

        # 验证除一化为变量移动
        self.assertEqual(instrs[4].op, TACOp.ASSIGN_VAR)
        self.assertEqual(instrs[4].arg1, "e")

    def test_asm_self_move_elimination(self):
        asm = TargetProgram(
            [
                TargetInstruction("LOADI", "R0", 10),
                TargetInstruction("MOV", "R0", "R0"),  # 冗余自移动
                TargetInstruction("MOV", "R1", "R0"),
                TargetInstruction("MOV", "R2", "R2"),  # 冗余自移动
                TargetInstruction("HALT"),
            ]
        )
        opt_asm = PeepholeOptimizer.optimize_asm(asm)
        mnemonics = [i.mnemonic for i in opt_asm.instructions]
        self.assertEqual(mnemonics, ["LOADI", "MOV", "HALT"])
        self.assertEqual(opt_asm.instructions[1].arg1, "R1")

    def test_redundant_jump_elimination(self):
        asm = TargetProgram(
            [
                TargetInstruction("JMP", "L0"),
                TargetInstruction("LABEL", "L0"),  # 跳转目标紧接当前指令
                TargetInstruction("HALT"),
            ]
        )
        opt_asm = PeepholeOptimizer.optimize_asm(asm)
        mnemonics = [i.mnemonic for i in opt_asm.instructions]
        self.assertEqual(mnemonics, ["LABEL", "HALT"])


if __name__ == "__main__":
    unittest.main()
