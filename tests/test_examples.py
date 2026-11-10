"""Regression tests for every source file shown in the visualizer."""

from pathlib import Path
import unittest

from minic_compiler import MiniCCompiler
from src.common.errors import CompilerError
from src.ir.ir_generator import IRGenerator
from src.lexer.lexer import Lexer
from src.parser.parser import Parser
from src.semantic.analyzer import SemanticAnalyzer


ROOT = Path(__file__).parent

EXPECTED_OUTPUTS = {
    "01_var_and_expr.mc": "18\n1\n0",
    "02_if_else_branch.mc": "85\n2",
    "03_while_loop_sum.mc": "10\n55",
    "04_algorithm_fibonacci.mc": "0\n1\n1\n2\n3\n5\n8",
    "05_optimization_benchmark.mc": "50\n10",
    "06_scope_shadowing.mc": "5\n10",
    "07_boolean_unary.mc": "1\n-1",
    "08_nested_control.mc": "14\n4",
    "09_division_edges.mc": "-3\n-3\n-2",
    "10_constant_chain.mc": "12\n1",
    "11_comparison_boundaries.mc": "3",
}

EXPECTED_ERROR_STAGES = {
    "err_01_illegal_char.mc": "Lexical",
    "err_02_syntax_missing_semi.mc": "Syntax",
    "err_03_type_mismatch.mc": "Semantic",
    "err_04_undeclared_var.mc": "Semantic",
    "err_05_unterminated_comment.mc": "Lexical",
    "err_06_malformed_numeric.mc": "Lexical",
    "err_07_missing_paren.mc": "Syntax",
    "err_08_missing_brace.mc": "Syntax",
    "err_09_redeclaration.mc": "Semantic",
    "err_10_invalid_condition.mc": "Semantic",
    "err_11_declaration_type_mismatch.mc": "Semantic",
    "err_12_undeclared_expression.mc": "Semantic",
    "err_13_invalid_unary_operand.mc": "Semantic",
    "err_16_uninitialized_var.mc": "Semantic",
    "err_15_illegal_ampersand.mc": "Lexical",
}


class TestExamplePrograms(unittest.TestCase):
    def test_all_correct_examples_execute_with_expected_output(self):
        for filename, expected in EXPECTED_OUTPUTS.items():
            with self.subTest(filename=filename):
                path = ROOT / "correct" / filename
                compiler = MiniCCompiler(
                    path.read_text(encoding="utf-8"),
                    optimize=True,
                    filename=str(path),
                )
                self.assertTrue(compiler.compile())
                self.assertEqual(compiler.execute(), expected)

    def test_all_compile_time_error_examples_stop_in_expected_stage(self):
        for filename, expected_stage in EXPECTED_ERROR_STAGES.items():
            with self.subTest(filename=filename):
                path = ROOT / "error" / filename
                source = path.read_text(encoding="utf-8")
                actual_stage = None
                try:
                    tokens = Lexer(source).tokenize()
                    ast = Parser(tokens, source).parse()
                    SemanticAnalyzer().analyze(ast)
                    IRGenerator().generate(ast)
                except CompilerError as error:
                    actual_stage = error.stage
                self.assertEqual(actual_stage, expected_stage)

    def test_runtime_error_example_reaches_vm(self):
        path = ROOT / "error" / "err_14_runtime_div_zero.mc"
        compiler = MiniCCompiler(path.read_text(encoding="utf-8"), filename=str(path))
        self.assertTrue(compiler.compile())
        with self.assertRaisesRegex(RuntimeError, "Division by zero"):
            compiler.execute()


if __name__ == "__main__":
    unittest.main()
