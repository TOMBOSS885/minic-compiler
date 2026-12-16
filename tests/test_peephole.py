"""MiniC TAC 和汇编局部窥孔优化测试。"""

import unittest

from src.codegen.target_instr import TargetInstruction, TargetProgram
from src.common.tac import TACInstruction, TACOp, TACProgram
from src.optimizer.pass_manager import Optimizer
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
        before_text = tac.to_string()
        opt_tac = PeepholeOptimizer.optimize_tac(tac)
        self.assertEqual(tac.to_string(), before_text)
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

    def test_constant_identity_simplifies_to_assign_const_for_propagation(self):
        # 验证 5 + 0 等常量恒等式化为 ASSIGN_CONST，使后续到达定义能继续传播常量
        tac = TACProgram(
            [
                TACInstruction(TACOp.BINARY, result="x", arg1=5, arg2=0, operator="+"),
                TACInstruction(TACOp.BINARY, result="y", arg1="x", arg2=1, operator="+"),
                TACInstruction(TACOp.PRINT, arg1="y"),
            ]
        )
        peephole_tac = PeepholeOptimizer.optimize_tac(tac)
        self.assertEqual(peephole_tac.instructions[0].op, TACOp.ASSIGN_CONST)
        self.assertEqual(peephole_tac.instructions[0].arg1, 5)

        opt_tac, _, _ = Optimizer().optimize(tac)
        self.assertIn("y = 6", opt_tac.to_string())

    def test_unreferenced_labels_and_unreachable_code_are_removed(self):
        # Jmp 之后到下一标号前的指令不可达；没有跳转引用的标号可以删除
        tac = TACProgram(
            [
                TACInstruction(TACOp.JMP, arg1="L1"),
                TACInstruction(TACOp.LABEL, arg1="L0"),
                TACInstruction(TACOp.ASSIGN_CONST, result="x", arg1=1),
                TACInstruction(TACOp.LABEL, arg1="L1"),
                TACInstruction(TACOp.PRINT, arg1=2),
            ]
        )
        self.assertEqual(PeepholeOptimizer.optimize_tac(tac).to_string(), "print 2")

    def test_loop_labels_referenced_by_jumps_are_kept(self):
        tac = TACProgram(
            [
                TACInstruction(TACOp.LABEL, arg1="L0"),
                TACInstruction(TACOp.CJMP, result="c", label_true="L1", label_false="L2"),
                TACInstruction(TACOp.LABEL, arg1="L1"),
                TACInstruction(TACOp.JMP, arg1="L0"),
                TACInstruction(TACOp.LABEL, arg1="L2"),
            ]
        )
        self.assertEqual(PeepholeOptimizer.optimize_tac(tac).to_string(), tac.to_string())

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

    def test_asm_unreachable_removal_cascades_with_fallthrough_jump_and_preserves_backedge(self):
        # 剔除不可达代码后暴露出的紧邻跳转同样应被清除，同时保留向前回跳的循环跳转
        asm = TargetProgram(
            [
                TargetInstruction("JMP", "L_entry"),
                TargetInstruction("LOADI", "R0", 999),  # 不可达死指令
                TargetInstruction("LABEL", "L_entry"),
                TargetInstruction("LOADI", "R0", 1),
                TargetInstruction("JMP", "L_entry"),  # 循环回边跳转不可误删
                TargetInstruction("LABEL", "L_exit"),
                TargetInstruction("HALT"),
            ]
        )
        opt_asm = PeepholeOptimizer.optimize_asm(asm)
        mnemonics = [i.mnemonic for i in opt_asm.instructions]
        self.assertEqual(mnemonics, ["LABEL", "LOADI", "JMP", "LABEL", "HALT"])


if __name__ == "__main__":
    unittest.main()
