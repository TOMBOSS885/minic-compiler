"""MiniC 控制流图、数据流不动点追踪、无副作用优化与图着色寄存器分配测试。"""

import unittest

from src.codegen.code_generator import CodeGenerator
from src.common.tac import TACInstruction, TACOp, TACProgram
from src.ir.ir_generator import IRGenerator
from src.lexer.lexer import Lexer
from src.optimizer.cfg import ControlFlowGraph
from src.optimizer.live_variable import LiveVariableAnalyzer
from src.optimizer.pass_manager import OptimizationReport, Optimizer
from src.optimizer.reaching_def import ReachingDefinitionsAnalyzer
from src.parser.parser import Parser
from src.semantic.analyzer import SemanticAnalyzer
from src.vm.virtual_machine import VirtualMachine


class TestOptimizer(unittest.TestCase):
    def test_joint_fixed_point_requires_an_unchanged_pass(self):
        source = "int x=1;" + "if(x==1){x=1;}else{x=2;}" * 12 + "print(x);"
        tac = self._compile_to_tac(source)
        optimized, _, report = Optimizer().optimize(tac)
        self.assertTrue(report.joint_converged)
        self.assertGreater(report.joint_rounds, 10)
        self.assertEqual(optimized.to_string(), "x = 1\nprint x")
        self.assertEqual(Optimizer().optimize(optimized)[0].instructions, optimized.instructions)

    def test_joint_iteration_budget_does_not_imply_convergence(self):
        optimizer = Optimizer()
        optimizer._MAX_EXTRA_ROUNDS = 1
        tac = self._compile_to_tac("int x=1;" + "if(x==1)x=1;else x=2;" * 4 + "print(x);")
        partial, _, report = optimizer.optimize(tac)
        self.assertFalse(report.joint_converged)
        self.assertEqual(report.joint_rounds, 1)
        self.assertIn("达到轮数上限", report.pass_stats[3].detail)
        self.assertIn("limit reached", report.summary())
        self.assertGreater(
            len(partial.instructions), len(Optimizer().optimize(partial)[0].instructions)
        )
        self.assertTrue(optimizer.optimize(self._compile_to_tac("print(1);"))[2].joint_converged)

    def test_entry_reachability_removes_only_unreachable_cycles(self):
        dead = self._compile_to_tac("if(false){while(true){print(99);}}print(1);")
        self.assertEqual(Optimizer().optimize(dead)[0].to_string(), "print 1")
        loop = self._compile_to_tac("while(true){print(1);}print(99);")
        active = Optimizer().optimize(loop)[0].to_string()
        self.assertIn("print 1", active)
        self.assertIn("Jmp", active)
        self.assertNotIn("print 99", active)

    def _compile_to_tac(self, source_code: str) -> TACProgram:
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
        int dead = 999; // 无用赋值
        int b = a + 20; // 可常量折叠为 30
        print(b);
        """
        tac = self._compile_to_tac(code)
        opt = Optimizer()
        opt_tac, reg_map, report = opt.optimize(tac)

        opt_tac_str = opt_tac.to_string()
        # 验证无用赋值已被删除
        self.assertNotIn("999", opt_tac_str)
        # 验证报告记录指令数减少
        self.assertGreater(report.raw_count, report.opt_count)
        self.assertIsInstance(reg_map, dict)

    def test_dead_code_elimination_removes_dead_chains(self):
        code = "int dead_x = 999; int dead_y = dead_x * 2; print(1);"
        tac = self._compile_to_tac(code)
        opt_tac, _, _ = Optimizer().optimize(tac)

        self.assertNotIn("dead_x", opt_tac.to_string())
        self.assertNotIn("dead_y", opt_tac.to_string())
        self.assertNotIn("1998", opt_tac.to_string())

    def test_multi_round_dce_tracks_all_eliminated_instructions(self):
        # 循环后的动态表达式无法被常量传播折叠，需多轮后向活跃分析级联剔除死定义链
        code = """
        int n = 1;
        while (n < 3) {
            n = n + 1;
        }
        int step1 = n + 10;
        int step2 = step1 + 20;
        print(n);
        """
        tac = self._compile_to_tac(code)
        opt_tac, _, report = Optimizer().optimize(tac)

        self.assertNotIn("step1", opt_tac.to_string())
        self.assertNotIn("step2", opt_tac.to_string())
        assert report.liveness_trace is not None
        self.assertGreaterEqual(report.liveness_trace.dce_rounds, 2)
        eliminated_joined = "\n".join(report.liveness_trace.eliminated_instructions)
        self.assertIn("step1", eliminated_joined)
        self.assertIn("step2", eliminated_joined)

    def test_dead_division_is_preserved_as_a_trapping_instruction(self):
        tac = self._compile_to_tac("int dead = 1 / 0; print(1);")
        opt_tac, reg_map, _ = Optimizer().optimize(tac)

        self.assertIn("/", opt_tac.to_string())
        asm = CodeGenerator(reg_map=reg_map).generate(opt_tac)
        with self.assertRaisesRegex(RuntimeError, "Division by zero"):
            VirtualMachine().run(asm)

    def test_unreferenced_label_starts_a_basic_block(self):
        tac = TACProgram(
            [
                TACInstruction(TACOp.ASSIGN_CONST, result="x", arg1=1),
                TACInstruction(TACOp.LABEL, arg1="unused"),
                TACInstruction(TACOp.PRINT, arg1="x"),
            ]
        )
        cfg = ControlFlowGraph.build(tac)
        self.assertEqual(len(cfg.blocks), 2)

    def test_constant_condition_folds_branch_and_removes_dead_arm(self):
        code = """
        int k = 0;
        while (false) { k = 99; }
        if (true) { print(1); } else { print(2); }
        print(k);
        """
        opt_tac, _, _ = Optimizer().optimize(self._compile_to_tac(code))
        text = opt_tac.to_string()
        # 常量条件折叠为无条件跳转后，死分支、无引用标号与跳转本身都被清理
        self.assertNotIn("Cjmp", text)
        self.assertNotIn("99", text)
        self.assertNotIn("print 2", text)
        self.assertIn("print 1", text)

    def test_short_circuit_result_is_folded_after_branch_cleanup(self):
        code = "int c = 12; bool m = (c == 12) || false; print(m);"
        opt_tac, _, _ = Optimizer().optimize(self._compile_to_tac(code))
        # 分支清理后再做一轮常量传播，m 直接得到常量 1，短路临时量被消除
        self.assertIn("m = 1", opt_tac.to_string())
        self.assertNotIn("$t", opt_tac.to_string())

    def test_constant_propagation_continues_through_folded_definitions(self):
        code = "int a = 1; int b = a + 2; int c = b + 3; print(c);"
        tac = self._compile_to_tac(code)
        opt_tac, _, _ = Optimizer().optimize(tac)

        self.assertIn("c = 6", opt_tac.to_string())
        self.assertNotIn("b =", opt_tac.to_string())

    def test_reaching_definitions_avoids_monkey_patch_and_in_place_mutation(self):
        tac = self._compile_to_tac("int a = 1; int b = a + 2; a = 5; print(b);")
        before_snapshot = tac.to_string()
        cfg = ControlFlowGraph.build(tac)
        cfg_before = [str(instr) for bb in cfg.blocks for instr in bb.instructions]

        analyzer = ReachingDefinitionsAnalyzer(cfg)
        # 验证原始指令与 CFG 指令均未被挂载动态私有属性
        for instr in tac.instructions:
            self.assertFalse(hasattr(instr, "_def_id"))
        for bb in cfg.blocks:
            for instr in bb.instructions:
                self.assertFalse(hasattr(instr, "_def_id"))

        # 验证同一基本块内先定义后重定义时，gen 与 kill 严格互斥
        gen_bb, kill_bb = analyzer.compute_gen_kill()
        for bid in gen_bb:
            self.assertTrue(gen_bb[bid].isdisjoint(kill_bb[bid]))

        propagated = analyzer.optimize_constant_propagation()
        self.assertEqual(tac.to_string(), before_snapshot)
        self.assertEqual(
            [str(instr) for bb in cfg.blocks for instr in bb.instructions],
            cfg_before,
        )
        self.assertIn("b = 3", propagated.to_string())

    def test_reaching_and_liveness_fixed_point_traces_on_loop(self):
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
        _, reg_map, report = Optimizer().optimize(tac)

        # 验证前向到达定义追踪：循环回边至少经历两轮有效传播加一轮收敛验证
        rt = report.reaching_trace
        self.assertIsNotNone(rt)
        assert rt is not None
        self.assertGreaterEqual(len(rt.definitions), 4)
        self.assertEqual(rt.definitions[0].label, "d1")
        self.assertGreaterEqual(rt.converged_iterations, 3)
        self.assertEqual(len(rt.iterations), rt.converged_iterations)
        self.assertTrue(rt.iterations[0].changed)
        self.assertFalse(rt.iterations[-1].changed)

        # 验证后向活跃变量追踪：use 与 def 互斥，且最后一轮收敛标志为 False
        lt = report.liveness_trace
        self.assertIsNotNone(lt)
        assert lt is not None
        self.assertGreaterEqual(lt.converged_iterations, 2)
        self.assertFalse(lt.iterations[-1].changed)
        for bud in lt.block_use_def:
            self.assertTrue(set(bud.uses).isdisjoint(set(bud.defs)))

        # 验证干扰图与图着色追踪：冲突边两端变量绝不分配同一虚拟寄存器
        ra = report.reg_alloc_trace
        self.assertIsNotNone(ra)
        assert ra is not None
        self.assertEqual(set(ra.nodes), set(reg_map.keys()))
        self.assertEqual(len(ra.simplify_stack), len(ra.nodes))
        for u, v in ra.edges:
            self.assertNotEqual(reg_map[u], reg_map[v])
        self.assertIn("graph InterferenceGraph", report.interference_dot)
        self.assertIn("fillcolor=", report.interference_dot)

    def test_live_variable_use_before_redef_is_disjoint(self):
        # 检验课堂重点：同一基本块内 x = x + 1 先使用后定义时，x 属于 use 而不放入 def
        tac = TACProgram(
            [
                TACInstruction(TACOp.BINARY, result="x", arg1="x", arg2=1, operator="+"),
                TACInstruction(TACOp.PRINT, arg1="x"),
            ]
        )
        cfg = ControlFlowGraph.build(tac)
        use_bb, def_bb = LiveVariableAnalyzer(cfg).compute_use_def()
        self.assertIn("x", use_bb[0])
        self.assertNotIn("x", def_bb[0])

    def test_graph_coloring_register_sharing(self):
        # 循环变量不能全部化为常量，适合验证寄存器分配。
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
        _opt_tac, reg_map, report = opt.optimize(tac)

        # 验证循环变量已分配寄存器
        self.assertIn("a", reg_map)
        self.assertIn("b", reg_map)
        self.assertGreater(report.num_vars, 0)
        self.assertGreater(report.num_regs, 0)
        self.assertEqual(len(report.pass_stats), 5)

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

        # 运行未优化程序
        asm_raw = CodeGenerator().generate(tac)
        res_raw = VirtualMachine().run(asm_raw)

        # 运行优化与寄存器分配后的程序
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

    def test_report_backward_compatibility_and_empty_program(self):
        # 验证四参数旧构造签名与空程序边界行为完全向后兼容
        legacy_report = OptimizationReport(10, 4, 6, 3)
        self.assertAlmostEqual(legacy_report.tac_reduction_pct, 60.0)
        self.assertAlmostEqual(legacy_report.reg_reduction_pct, 50.0)
        self.assertIsNone(legacy_report.cycle_reduction_pct)
        self.assertIn("10 -> 4", legacy_report.summary())

        empty_opt, reg_map, empty_report = Optimizer().optimize(TACProgram([]))
        self.assertEqual(empty_opt.instructions, [])
        self.assertEqual(reg_map, {})
        self.assertEqual(empty_report.raw_count, 0)
        self.assertEqual(empty_report.opt_count, 0)


if __name__ == "__main__":
    unittest.main()
