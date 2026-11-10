"""
Unit and integration tests for MiniC CodeGen and Virtual Machine.
"""

import unittest
from src.lexer.lexer import Lexer
from src.parser.parser import Parser
from src.semantic.analyzer import SemanticAnalyzer
from src.ir.ir_generator import IRGenerator
from src.codegen.code_generator import CodeGenerator
from src.codegen.target_instr import TargetInstruction, TargetProgram
from src.common.tac import TACInstruction, TACOp, TACProgram
from src.vm.virtual_machine import VirtualMachine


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
        # c = 10 * 2 + 20 / 4 = 20 + 5 = 25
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
        tac = TACProgram([
            TACInstruction(TACOp.BINARY, result="t0", arg1=1, arg2=2, operator="??")
        ])
        with self.assertRaises(ValueError):
            CodeGenerator().generate(tac)

    def test_vm_rejects_unknown_instruction(self):
        program = TargetProgram([TargetInstruction("NOT_A_REAL_OPCODE")])
        with self.assertRaises(RuntimeError):
            VirtualMachine().run(program)


if __name__ == "__main__":
    unittest.main()
