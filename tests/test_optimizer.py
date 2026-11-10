"""
Unit and integration tests for MiniC Optimization Pipeline:
CFG, Reaching Definitions, Live Variables, and Graph Coloring Register Allocation.
"""

import unittest
from src.lexer.lexer import Lexer
from src.parser.parser import Parser
from src.semantic.analyzer import SemanticAnalyzer
from src.ir.ir_generator import IRGenerator
from src.optimizer.cfg import ControlFlowGraph
from src.optimizer.pass_manager import Optimizer
from src.codegen.code_generator import CodeGenerator
from src.vm.virtual_machine import VirtualMachine


class TestOptimizer(unittest.TestCase):
    def _compile_to_tac(self, source_code: str):
        tokens = Lexer(source_code).tokenize()
        ast = Parser(tokens, source_code).parse()
        SemanticAnalyzer().analyze(ast)
        return IRGenerator().generate(ast)

    def test_cfg_construction(self):
        code = """
        int x = 10;
        if (x > 5) {
            x = x - 1;
        } else {
            x = x + 1;
        }
        print(x);
        """
        tac = self._compile_to_tac(code)
        cfg = ControlFlowGraph.build(tac)
        self.assertGreaterEqual(len(cfg.blocks), 3)

        dot = cfg.to_dot()
        self.assertIn("digraph CFG", dot)

    def test_constant_propagation_and_dead_code_elimination(self):
        code = """
        int a = 10;
        int dead = 999; // Dead code!
        int b = a + 20; // Constant folded to 30!
        print(b);
        """
        tac = self._compile_to_tac(code)
        opt = Optimizer()
        opt_tac, reg_map, report = opt.optimize(tac)

        opt_tac_str = opt_tac.to_string()
        # Verify dead variable assignment was eliminated
        self.assertNotIn("999", opt_tac_str)
        # Verify report tracked reduction
        self.assertGreater(report.raw_count, report.opt_count)

    def test_dead_code_elimination_removes_dead_chains(self):
        code = "int dead_x = 999; int dead_y = dead_x * 2; print(1);"
        tac = self._compile_to_tac(code)
        opt_tac, _, _ = Optimizer().optimize(tac)

        self.assertNotIn("dead_x", opt_tac.to_string())
        self.assertNotIn("dead_y", opt_tac.to_string())
        self.assertNotIn("1998", opt_tac.to_string())

    def test_dead_division_is_preserved_as_a_trapping_instruction(self):
        tac = self._compile_to_tac("int dead = 1 / 0; print(1);")
        opt_tac, reg_map, _ = Optimizer().optimize(tac)

        self.assertIn("/", opt_tac.to_string())
        asm = CodeGenerator(reg_map=reg_map).generate(opt_tac)
        with self.assertRaisesRegex(RuntimeError, "Division by zero"):
            VirtualMachine().run(asm)

    def test_unreferenced_label_starts_a_basic_block(self):
        from src.common.tac import TACInstruction, TACOp, TACProgram

        tac = TACProgram([
            TACInstruction(TACOp.ASSIGN_CONST, result="x", arg1=1),
            TACInstruction(TACOp.LABEL, arg1="unused"),
            TACInstruction(TACOp.PRINT, arg1="x"),
        ])
        cfg = ControlFlowGraph.build(tac)
        self.assertEqual(len(cfg.blocks), 2)

    def test_constant_propagation_continues_through_folded_definitions(self):
        code = "int a = 1; int b = a + 2; int c = b + 3; print(c);"
        tac = self._compile_to_tac(code)
        opt_tac, _, _ = Optimizer().optimize(tac)

        self.assertIn("c = 6", opt_tac.to_string())
        self.assertNotIn("b =", opt_tac.to_string())

    def test_graph_coloring_register_sharing(self):
        # Variables inside a loop cannot be fully folded, so they require register allocation
        code = """
        int a = 1;
        int b = 2;
        while (a < 5) {
            a = a + 1;
            b = b + a;
        }
        print(b);
        """
        tac = self._compile_to_tac(code)
        opt = Optimizer()
        opt_tac, reg_map, report = opt.optimize(tac)

        # Registers assigned
        self.assertIn("a", reg_map)
        self.assertIn("b", reg_map)
        self.assertGreater(report.num_vars, 0)
        self.assertGreater(report.num_regs, 0)

    def test_semantic_equivalence_after_optimization(self):
        code = """
        int sum = 0;
        int i = 1;
        while (i <= 5) {
            sum = sum + i;
            i = i + 1;
        }
        print(sum);
        """
        tac = self._compile_to_tac(code)

        # Run unoptimized
        asm_raw = CodeGenerator().generate(tac)
        res_raw = VirtualMachine().run(asm_raw)

        # Run optimized with register allocation
        opt = Optimizer()
        opt_tac, reg_map, _ = opt.optimize(tac)
        asm_opt = CodeGenerator(reg_map=reg_map).generate(opt_tac)
        res_opt = VirtualMachine().run(asm_opt)

        self.assertEqual(res_raw.stdout.strip(), "15")
        self.assertEqual(res_opt.stdout.strip(), "15")

    def test_optimization_does_not_mutate_raw_tac(self):
        tac = self._compile_to_tac("int a = 1; int b = a + 2; print(b);")
        raw_before = tac.to_string()

        opt_tac, _, _ = Optimizer().optimize(tac)

        self.assertEqual(tac.to_string(), raw_before)
        self.assertNotEqual(opt_tac.to_string(), raw_before)


if __name__ == "__main__":
    unittest.main()
