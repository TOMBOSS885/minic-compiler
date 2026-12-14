"""MiniC 中间代码生成测试。"""

import unittest

from src.common.tac import TACOp
from src.ir.ir_generator import IRGenerator
from src.lexer.lexer import Lexer
from src.parser.parser import Parser
from src.pipeline.runner import PipelineRunner
from src.semantic.analyzer import SemanticAnalyzer


class TestIRGenerator(unittest.TestCase):
    def test_arithmetic_tac(self):
        code = "int a = 1; int b = 2; int c = a + b * 3;"
        tokens = Lexer(code).tokenize()
        ast = Parser(tokens, code).parse()
        SemanticAnalyzer().analyze(ast)
        tac_prog = IRGenerator().generate(ast)

        instructions = tac_prog.instructions
        # 预期三地址码如下：
        # 示例：a = 1
        # 示例：b = 2
        # 示例：t0 = b * 3
        # 示例：t1 = a + t0
        # 示例：c = t1
        ops = [i.op for i in instructions]
        self.assertIn(TACOp.ASSIGN_CONST, ops)
        self.assertIn(TACOp.BINARY, ops)
        self.assertIn(TACOp.ASSIGN_VAR, ops)

        tac_str = tac_prog.to_string()
        self.assertIn("a = 1", tac_str)
        self.assertIn("b = 2", tac_str)
        self.assertIn("* 3", tac_str)

    def test_if_else_tac(self):
        code = """
        int x = 5;
        if (x > 0) {
            x = x - 1;
        } else {
            x = x + 1;
        }
        """
        ast = Parser(Lexer(code).tokenize(), code).parse()
        SemanticAnalyzer().analyze(ast)
        tac_prog = IRGenerator().generate(ast)

        instructions = tac_prog.instructions
        ops = [i.op for i in instructions]
        self.assertIn(TACOp.CJMP, ops)
        self.assertIn(TACOp.LABEL, ops)
        self.assertIn(TACOp.JMP, ops)

    def test_while_tac(self):
        code = """
        int i = 0;
        while (i < 5) {
            i = i + 1;
        }
        """
        ast = Parser(Lexer(code).tokenize(), code).parse()
        SemanticAnalyzer().analyze(ast)
        tac_prog = IRGenerator().generate(ast)

        tac_str = tac_prog.to_string()
        self.assertIn("Cjmp", tac_str)
        self.assertIn("Label", tac_str)
        self.assertIn("Jmp", tac_str)

    @staticmethod
    def _tac_of(code: str) -> str:
        ast = Parser(Lexer(code).tokenize(), code).parse()
        SemanticAnalyzer().analyze(ast)
        return IRGenerator().generate(ast).to_string()

    def test_logical_and_short_circuits_with_cjmp(self):
        tac = self._tac_of("bool a = true; bool b = false; bool c = a && b;")
        # 短路求值不再生成 x = y && z，而是先赋左值，再按左值真假跳过右值
        self.assertNotIn("&&", tac)
        self.assertEqual(
            tac.splitlines()[2:],
            ["$t0 = a", "Cjmp ($t0, L0, L1)", "Label L0", "$t0 = b", "Label L1", "c = $t0"],
        )

    def test_logical_or_jumps_to_end_when_left_is_true(self):
        tac = self._tac_of("bool a = true; bool b = false; bool c = a || b;")
        self.assertNotIn("||", tac)
        self.assertIn("Cjmp ($t0, L1, L0)", tac)

    def test_short_circuit_skips_division_by_zero(self):
        code = "int x = 0; bool f = (x != 0) && (10 / x > 1); print(f);"
        for optimize in (False, True):
            with self.subTest(optimize=optimize):
                result = PipelineRunner().run(code, optimize=optimize)
                self.assertIsNone(result.failure)
                self.assertEqual(result.vm_result.stdout, "0")

    def test_short_circuit_evaluated_rhs_keeps_location(self):
        """右侧必须执行时，优化前后都将除零定位到原始除号。"""
        for left in ("true &&", "false ||"):
            line = f"bool a = {left} (10 / x > 1);"
            for optimize in (False, True):
                with self.subTest(left=left, optimize=optimize):
                    result = PipelineRunner().run("int x = 0;\n" + line, optimize=optimize)
                    self.assertIsNotNone(result.failure)
                    error = result.failure.error
                    self.assertIn("Division by zero", str(error))
                    self.assertEqual(
                        (error.location.line, error.location.column), (2, line.index("/") + 1)
                    )

    def test_generator_reuse_starts_a_fresh_program(self):
        generator = IRGenerator()
        first = Parser(Lexer("int a = 1;").tokenize()).parse()
        second = Parser(Lexer("int b = 2;").tokenize()).parse()

        first_program = generator.generate(first)
        first_tac = first_program.to_string()
        second_tac = generator.generate(second).to_string()

        self.assertEqual(first_tac, "a = 1")
        self.assertEqual(second_tac, "b = 2")
        self.assertEqual(first_program.to_string(), first_tac)

    def test_logical_short_circuit_generates_control_flow_jumps(self):
        """验证 && 与 || 在中间代码阶段采用 Cjmp + Label 控制流实现短路求值。"""
        code = "int x = 0; bool a = (x != 0) && (10 / x > 1); bool b = (x == 0) || (10 / x > 1);"
        ast = Parser(Lexer(code).tokenize(), code).parse()
        SemanticAnalyzer().analyze(ast)
        tac_prog = IRGenerator().generate(ast)

        ops = [instr.op for instr in tac_prog.instructions]
        self.assertEqual(ops.count(TACOp.CJMP), 2)
        self.assertEqual(ops.count(TACOp.LABEL), 4)
        self.assertNotIn(TACOp.JMP, ops)
        self.assertTrue(all(instr.location is not None for instr in tac_prog.instructions))
        targets = {
            label
            for instr in tac_prog.instructions
            if instr.op == TACOp.CJMP
            for label in (instr.label_true, instr.label_false)
        }
        self.assertEqual(targets, {i.arg1 for i in tac_prog.instructions if i.op == TACOp.LABEL})
        # 短路翻译不应直接生成求值两侧的 && / || 二元指令
        self.assertNotIn("&&", tac_prog.to_string())
        self.assertNotIn("||", tac_prog.to_string())


if __name__ == "__main__":
    unittest.main()
