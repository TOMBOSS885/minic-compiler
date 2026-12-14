"""MiniC 目标代码与虚拟机集成及异常边界测试。"""

import unittest

from src.codegen.code_generator import CodeGenerator
from src.codegen.target_instr import TargetInstruction, TargetProgram
from src.common.tac import TACInstruction, TACOp, TACProgram
from src.ir.ir_generator import IRGenerator
from src.lexer.lexer import Lexer
from src.parser.parser import Parser
from src.semantic.analyzer import SemanticAnalyzer
from src.vm.virtual_machine import OP_ADD, OP_HALT, Opcode, VirtualMachine


class TestBackend(unittest.TestCase):
    def _compile_and_run(self, source_code: str):
        tokens = Lexer(source_code).tokenize()
        ast = Parser(tokens, source_code).parse()
        SemanticAnalyzer().analyze(ast)
        tac = IRGenerator().generate(ast)
        asm = CodeGenerator().generate(tac)
        result = VirtualMachine().run(asm)
        return result

    def test_arithmetic_computation(self):
        code = """
        int a = 10;
        int b = 20;
        int c = a * 2 + b / 4;
        """
        res = self._compile_and_run(code)
        # 示例：c = 10 * 2 + 20 / 4 = 20 + 5 = 25
        self.assertEqual(res.registers.get("c"), 25)

    def test_if_else_branching(self):
        code = """
        int x = 5;
        int y = 0;
        if (x > 3) {
            y = 100;
        } else {
            y = 200;
        }
        """
        res = self._compile_and_run(code)
        self.assertEqual(res.registers.get("y"), 100)

    def test_while_loop_summation(self):
        code = """
        int sum = 0;
        int i = 1;
        while (i <= 10) {
            sum = sum + i;
            i = i + 1;
        }
        print(sum);
        """
        res = self._compile_and_run(code)
        self.assertEqual(res.registers.get("sum"), 55)
        self.assertEqual(res.stdout.strip(), "55")

    def test_integer_division_truncates_toward_zero(self):
        code = "int a = -7 / 2; int b = 7 / -2; print(a); print(b);"
        res = self._compile_and_run(code)
        self.assertEqual(res.stdout.splitlines(), ["-3", "-3"])

    def test_nested_scope_shadowing_keeps_outer_value(self):
        code = """
        int value = 10;
        if (true) {
            int value = 3;
            value = value + 2;
            print(value);
        }
        print(value);
        """
        res = self._compile_and_run(code)
        self.assertEqual(res.stdout.splitlines(), ["5", "10"])

    def test_backend_rejects_unknown_tac_operator(self):
        tac = TACProgram([TACInstruction(TACOp.BINARY, result="t0", arg1=1, arg2=2, operator="??")])
        with self.assertRaises(ValueError):
            CodeGenerator().generate(tac)

    def test_codegen_peephole_toggle(self):
        # 验证 peephole=False 保留原始自移动指令，peephole=True 自动剔除
        tac = TACProgram([TACInstruction(TACOp.ASSIGN_VAR, result="x", arg1="x")])
        raw_asm = CodeGenerator({"x": "R0"}).generate(tac, peephole=False)
        opt_asm = CodeGenerator({"x": "R0"}).generate(tac, peephole=True)
        self.assertEqual([i.mnemonic for i in raw_asm.instructions], ["MOV", "HALT"])
        self.assertEqual([i.mnemonic for i in opt_asm.instructions], ["HALT"])

    def test_vm_rejects_unknown_instruction(self):
        program = TargetProgram([TargetInstruction("NOT_A_REAL_OPCODE")])
        with self.assertRaises(RuntimeError):
            VirtualMachine().run(program)

    def test_vm_rejects_malformed_operands_without_corrupting_registers(self):
        # 验证缺失目标寄存器、非法立即数或缺失标号均抛出明确的 RuntimeError
        self.assertEqual(OP_HALT, int(Opcode.HALT))
        self.assertEqual(OP_ADD, int(Opcode.ADD))

        invalid_programs = (
            TargetProgram([TargetInstruction("LOADI", None, 42), TargetInstruction("HALT")]),
            TargetProgram([TargetInstruction("ADD", "", 1, 2), TargetInstruction("HALT")]),
            TargetProgram([TargetInstruction("LOADI", "R0", "bad_int"), TargetInstruction("HALT")]),
            TargetProgram([TargetInstruction("JMP", None)]),
            TargetProgram([TargetInstruction("CJMP", 1, "L0", None)]),
            TargetProgram([TargetInstruction("LABEL", "")]),
        )
        for prog in invalid_programs:
            with self.subTest(instr=prog.instructions[0]):
                with self.assertRaises(RuntimeError):
                    VirtualMachine().run(prog)

    def test_user_names_cannot_collide_with_generated_operands(self):
        from src.pipeline.runner import PipelineRunner

        source = "int t0 = 10; int TRUE = 7; int R0 = 5; int a = 1 + 2;"
        source += "print(t0); print(TRUE); print(R0); print(a);"
        for optimize in (False, True):
            with self.subTest(optimize=optimize):
                result = PipelineRunner().run(source, optimize=optimize)
                self.assertIsNone(result.failure)
                assert result.vm_result is not None
                self.assertEqual(result.vm_result.stdout, "10\n7\n5\n3")

    def test_constant_conditions_work_with_optimization(self):
        from src.pipeline.runner import PipelineRunner

        result = PipelineRunner().run(
            "int a = 2; if (true) { print(a); } while (false) { print(99); }",
            optimize=True,
        )
        self.assertIsNone(result.failure)
        assert result.vm_result is not None
        self.assertEqual(result.vm_result.stdout, "2")

    def test_halt_at_exact_instruction_limit_is_successful(self):
        result = VirtualMachine(max_instructions=1).run(TargetProgram([TargetInstruction("HALT")]))
        self.assertTrue(result.halted_normally)
        self.assertEqual(result.cycles, 1)

    def test_large_integer_division_agrees_with_constant_folding(self):
        from src.pipeline.runner import PipelineRunner

        number = 10**100 + 123
        for optimize in (False, True):
            with self.subTest(optimize=optimize):
                result = PipelineRunner().run(f"print(-{number} / 3);", optimize=optimize)
                self.assertIsNone(result.failure)
                assert result.vm_result is not None
                self.assertEqual(result.vm_result.stdout, str(-(number // 3)))

    def test_short_circuit_and_or_skip_division_by_zero(self):
        """验证 && 与 || 在开启或关闭优化时均按 C 语义短路跳过右侧除零求值。"""
        from src.pipeline.runner import PipelineRunner

        source = """
        int x = 0;
        bool f = (x != 0) && (10 / x > 1);
        bool g = (x == 0) || (10 / x > 1);
        int y = 2;
        bool h = (y != 0) && (10 / y > 1);
        bool k = (y == 0) || (10 / y == 5);
        bool m = (y == 0) || (10 / y == 4);
        print(f);
        print(g);
        print(h);
        print(k);
        print(m);
        """
        for optimize in (False, True):
            with self.subTest(optimize=optimize):
                result = PipelineRunner().run(source, optimize=optimize)
                self.assertIsNone(result.failure)
                assert result.vm_result is not None
                self.assertEqual(result.vm_result.stdout, "0\n1\n1\n1\n0")


if __name__ == "__main__":
    unittest.main()
