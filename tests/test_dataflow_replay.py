"""核对数据流演示与实际分析的块边界、回边时序、语句传递及删除批次。"""

import unittest
from pathlib import Path

from src.common.tac import TACInstruction, TACOp, TACProgram
from src.optimizer.cfg import ControlFlowGraph
from src.optimizer.live_variable import LiveVariableAnalyzer
from src.optimizer.reaching_def import ReachingDefinitionsAnalyzer
from src.optimizer.replay import explain_step
from src.optimizer.trace import ReachingDefTrace
from src.pipeline.runner import PipelineRunner
from visualizer.inspector import extract_liveness_view, extract_reaching_def_view

CASES = Path(__file__).parent / "correct"


class TestDataflowReplay(unittest.TestCase):
    def test_deletion_totals_cover_initial_and_joint_phases(self):
        for path in sorted(CASES.glob("*.mc")):
            with self.subTest(case=path.name):
                result = PipelineRunner().compile(path.read_text(encoding="utf-8"), optimize=True)
                trace = result.opt_report.liveness_trace
                self.assertEqual(trace.dce_rounds, len(trace.elimination_batches))
                self.assertEqual(len(trace.batch_sources), trace.dce_rounds)
                self.assertEqual(trace.converged_iterations, len(trace.iterations))
                self.assertEqual(
                    [item for batch in trace.elimination_batches for item in batch],
                    trace.eliminated_instructions,
                )
                if path.stem.startswith("12_"):
                    self.assertEqual(list(map(len, trace.elimination_batches)), [4, 2])
                    self.assertIn("初次消除", trace.batch_sources[0])
                    self.assertIn("联合迭代", trace.batch_sources[1])
                if path.stem.startswith("03_"):
                    self.assertEqual(trace.dce_rounds, 0)

    def test_round_sources_and_statement_boundaries_on_all_examples(self):
        for path in sorted(CASES.glob("*.mc")):
            for optimize in (False, True):
                with self.subTest(case=path.name, optimize=optimize):
                    result = PipelineRunner().compile(
                        path.read_text(encoding="utf-8"), optimize=optimize
                    )
                    self.assertIsNone(result.failure)
                    raw = result.tac_raw.to_string()
                    for view in (extract_reaching_def_view(result), extract_liveness_view(result)):
                        trace = view.trace
                        before = trace.to_dict()
                        forward = isinstance(trace, ReachingDefTrace)
                        for iteration in trace.iterations:
                            changed = False
                            for block in iteration.blocks:
                                step = explain_step(trace, iteration.iteration, block.block_id)
                                changed |= step.previous != block
                                merged = set().union(*(c.values for c in step.contributions))
                                self.assertEqual(
                                    merged, set(block.in_set if forward else block.out_set)
                                )
                                rows = sorted(step.statements, key=lambda row: row.index)
                                self.assertEqual(rows[0].in_set, set(block.in_set))
                                self.assertEqual(rows[-1].out_set, set(block.out_set))
                                for left, right in zip(rows, rows[1:]):
                                    self.assertEqual(left.out_set, right.in_set)
                            self.assertEqual(changed, iteration.changed)
                        self.assertFalse(trace.iterations[-1].changed)
                        self.assertEqual(trace.to_dict(), before)
                    self.assertEqual(result.tac_raw.to_string(), raw)

    def test_loop_reads_previous_round_and_marks_new_definitions(self):
        source = (CASES / "03_while_loop_sum.mc").read_text(encoding="utf-8")
        report = PipelineRunner().compile(source, optimize=True).opt_report
        reach = report.reaching_trace
        first, second, last = [explain_step(reach, i, 1) for i in (1, 2, 3)]
        self.assertEqual([(c.block_id, c.iteration) for c in first.contributions], [(0, 1), (2, 0)])
        self.assertEqual(first.contributions[1].values, ())
        self.assertEqual(second.contributions[1].iteration, 1)
        self.assertEqual(
            set(second.current.in_set) - set(second.previous.in_set), {"d4", "d5", "d6", "d7", "d8"}
        )
        self.assertEqual(last.previous, last.current)
        live = explain_step(report.liveness_trace, 2, 2)
        self.assertEqual(live.contributions[0].iteration, 1)
        self.assertEqual(live.statements[0].statement.text, "Jmp L0")
        self.assertEqual(set(live.current.in_set) - set(live.previous.in_set), {"n"})

    def test_folded_branch_uses_actual_stage_graph(self):
        source = (CASES / "02_if_else_branch.mc").read_text(encoding="utf-8")
        result = PipelineRunner().compile(source, optimize=True)
        reach = extract_reaching_def_view(result)
        live = extract_liveness_view(result)
        self.assertEqual(len(result.cfg.blocks), 1)
        self.assertEqual(len(live.trace.blocks), 10)
        self.assertEqual(reach.trace.blocks[0].successors, (1, 2))
        self.assertEqual(live.trace.blocks[0].successors, (2,))
        self.assertEqual(live.use_def_rows[0].neighbors, "BB2")
        self.assertEqual(live.use_def_rows[-1].neighbors, "无后继")

    def test_unoptimized_redefinition_preserves_gen_kill_and_self_loop(self):
        result = PipelineRunner().compile("int x = 1; x = 2; print(x);")
        reach = extract_reaching_def_view(result)
        self.assertEqual(reach.gen_kill_rows[0].first_set, ["d2"])
        self.assertEqual(reach.gen_kill_rows[0].second_set, ["d1"])
        self.assertEqual(explain_step(reach.trace, 1, 0).statements[1].killed, {"d1"})
        self.assertIsNone(result.opt_report)

        cfg = ControlFlowGraph.build(
            TACProgram(
                [
                    TACInstruction(TACOp.LABEL, arg1="loop"),
                    TACInstruction(TACOp.BINARY, result="x", arg1="x", arg2=1, operator="+"),
                    TACInstruction(TACOp.JMP, arg1="loop"),
                ]
            )
        )
        for analyzer in (ReachingDefinitionsAnalyzer(cfg), LiveVariableAnalyzer(cfg)):
            analyzer.run_fixed_point_analysis()
            trace = analyzer.last_trace
            self.assertEqual(explain_step(trace, 1, 0).contributions[0].values, ())
            self.assertEqual(explain_step(trace, 2, 0).contributions[0].iteration, 1)
            self.assertTrue(trace.iterations[1].changed)
            self.assertFalse(trace.iterations[2].changed)
            with self.assertRaises(ValueError):
                explain_step(trace, 0, 0)
            with self.assertRaises(ValueError):
                explain_step(trace, 1, 2)

    def test_deletion_batches_are_distinct_from_fixed_point_rounds(self):
        source = "int i = 0; while (i < 3) { i = i + 1; } int a = i + 1; int b = a; print(i);"
        trace = PipelineRunner().compile(source, optimize=True).opt_report.liveness_trace
        batches = trace.elimination_batches
        self.assertGreaterEqual(len(batches), 3)
        self.assertIn("b = a", batches[0][0])
        self.assertIn("a = ", batches[1][0])
        self.assertEqual(
            [item for batch in batches for item in batch], trace.eliminated_instructions
        )
