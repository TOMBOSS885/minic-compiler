"""
Unit tests for MiniC IR Generator and TAC.
"""

import unittest
from src.lexer.lexer import Lexer
from src.parser.parser import Parser
from src.semantic.analyzer import SemanticAnalyzer
from src.ir.ir_generator import IRGenerator
from src.common.tac import TACOp


class TestIRGenerator(unittest.TestCase):
    def test_arithmetic_tac(self):
        code = "int a = 1; int b = 2; int c = a + b * 3;"
        tokens = Lexer(code).tokenize()
        ast = Parser(tokens, code).parse()
        SemanticAnalyzer().analyze(ast)
        tac_prog = IRGenerator().generate(ast)

        instructions = tac_prog.instructions
        # We expect:
        # a = 1
        # b = 2
        # t0 = b * 3
        # t1 = a + t0
        # c = t1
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


if __name__ == "__main__":
    unittest.main()
