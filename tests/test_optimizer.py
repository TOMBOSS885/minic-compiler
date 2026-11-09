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


if __name__ == "__main__":
    unittest.main()
