"""验证共享流水线的阶段边界、错误保留、可观测性指标与重复调用行为。"""

import io
import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path

from src.pipeline.artifacts import export_artifacts
from src.pipeline.compiler import MiniCCompiler
from src.pipeline.models import Stage, StageStatus
from src.pipeline.runner import PipelineRunner


class TestPipeline(unittest.TestCase):
    def test_compile_only_export_drops_previous_vm_result(self):
        with tempfile.TemporaryDirectory() as directory:
            runner = PipelineRunner()
            path = Path(directory) / "demo.result.txt"
            export_artifacts(runner.run("print(42);"), directory, "demo")
            self.assertTrue(path.exists())
            export_artifacts(runner.compile("print(23);"), directory, "demo")
            self.assertFalse(path.exists())
            self.assertTrue((Path(directory) / "demo.asm").exists())

    def test_long_left_chain_keeps_associativity_and_condition_value(self):
        expr = "1200" + "-1" * 550
        source = f"int x; if ({expr} == 650) x = {expr}; print(x);"
        for optimize in (False, True):
            result = PipelineRunner().run(source, optimize=optimize)
            self.assertIsNone(result.failure)
            self.assertEqual(result.vm_result.stdout, "650")

    def test_long_expression_can_be_executed_and_exported(self):
        for n in (550, 1100):
            result = PipelineRunner().run("print(" + "+".join(["1"] * n) + ");", optimize=True)
            self.assertIsNone(result.failure)
            self.assertEqual(result.vm_result.stdout, str(n))
            with tempfile.TemporaryDirectory() as directory:
                export_artifacts(result, directory, "source")
                root = Path(directory)
                tree = (root / "source.ast.json").read_bytes()
                self.assertEqual(tree.count(b'"BinaryExpr"'), n - 1)
                self.assertEqual((root / "source.ast.dot").read_bytes().count(b"IntLiteral"), n)
                self.assertEqual((root / "source.ast.txt").read_bytes().count(b"IntLiteral"), n)
                if n == 550:
                    self.assertEqual(json.loads(tree)["node_type"], "Program")

    def test_successful_run_records_every_stage(self):
        result = PipelineRunner().run("int a = 1 + 2; print(a);", optimize=True)
        self.assertIsNone(result.failure)
        self.assertTrue(all(stage.status == StageStatus.PASSED for stage in result.stages.values()))
        assert result.vm_result is not None
        assert result.tac_raw is not None
        assert result.tac_opt is not None
        self.assertEqual(result.vm_result.stdout, "3")
        self.assertIn("1 + 2", result.tac_raw.to_string())
        self.assertNotIn("1 + 2", result.tac_opt.to_string())

    def test_optimized_pipeline_records_dual_cfgs_asm_and_cycle_reduction(self):
        code = """
        int const_a = 10;
        int const_b = 20;
        int folded = const_a + const_b * 2;
        int dead = 999;
        print(folded);
        """
        compiler = MiniCCompiler(code, optimize=True)
        self.assertEqual(compiler.execute(), "50")

        self.assertIsNotNone(compiler.cfg_raw)
        self.assertIsNotNone(compiler.cfg)
        self.assertIsNotNone(compiler.target_prog_raw)
        self.assertIsNotNone(compiler.target_prog)
        self.assertIsNotNone(compiler.raw_vm_cycles)

        report = compiler.opt_report
        assert report is not None
        assert compiler.vm_result is not None
        assert compiler.raw_vm_cycles is not None
        self.assertEqual(report.raw_cycles, compiler.raw_vm_cycles)
        self.assertEqual(report.opt_cycles, compiler.vm_result.cycles)
        self.assertGreater(compiler.raw_vm_cycles, compiler.vm_result.cycles)
        self.assertGreater(report.raw_asm_count or 0, report.opt_asm_count or 0)
        self.assertEqual(len(report.pass_stats), 6)
        self.assertEqual(report.pass_stats[-1].name, "目标汇编窥孔优化")
        self.assertIn("VM Cycles:", report.summary())

    def test_failures_keep_previous_outputs_and_skip_following_stages(self):
        cases = (
            ("int a = @;", Stage.LEXER),
            ("int a = ;", Stage.PARSER),
            ("int a = missing;", Stage.SEMANTIC),
            ("print(1 / 0);", Stage.VM),
        )
        stages = list(Stage)
        for source, failed_stage in cases:
            for optimize in (False, True):
                with self.subTest(stage=failed_stage, optimize=optimize):
                    result = PipelineRunner().run(source, optimize=optimize)
                    assert result.failure is not None
                    self.assertEqual(result.failure.stage, failed_stage)
                    position = stages.index(failed_stage)
                    for stage in stages[:position]:
                        self.assertEqual(result.stages[stage].status, StageStatus.PASSED)
                    for stage in stages[position + 1 :]:
                        self.assertEqual(result.stages[stage].status, StageStatus.PENDING)
                    if position > stages.index(Stage.PARSER):
                        self.assertIsNotNone(result.ast)
                    if failed_stage == Stage.VM:
                        self.assertIsNotNone(result.target_prog)
                        self.assertIsNone(result.raw_vm_cycles)

    def test_failed_recompile_does_not_keep_old_target_or_vm_result(self):
        compiler = MiniCCompiler("print(1);", optimize=True)
        self.assertEqual(compiler.execute(), "1")
        compiler.source_code = "int a = ;"
        with redirect_stderr(io.StringIO()):
            self.assertFalse(compiler.compile())
        self.assertIsNone(compiler.target_prog)
        self.assertIsNone(compiler.vm_result)
        self.assertIsNone(compiler.tac_opt)
        self.assertIsNone(compiler.raw_vm_cycles)

    def test_empty_program_still_exports_all_available_stages(self):
        compiler = MiniCCompiler("", optimize=True)
        self.assertEqual(compiler.execute(), "")
        with tempfile.TemporaryDirectory() as directory:
            compiler.export_artifacts(directory, "empty")
            self.assertEqual((Path(directory) / "empty.tac").read_text(), "\n")
            self.assertTrue((Path(directory) / "empty.opt.tac").is_file())
            self.assertTrue((Path(directory) / "empty.result.txt").is_file())

    def test_core_api_does_not_import_optional_web_dependencies(self):
        process = subprocess.run(
            [
                sys.executable,
                "-c",
                (
                    "import sys; from src.pipeline.runner import PipelineRunner; "
                    "assert 'streamlit' not in sys.modules"
                ),
            ],
            cwd=Path(__file__).resolve().parent.parent,
            capture_output=True,
            text=True,
        )
        self.assertEqual(process.returncode, 0, process.stderr)


if __name__ == "__main__":
    unittest.main()
