"""验证共享流水线的阶段边界、错误保留和重复调用行为。"""

import io
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path

from src.pipeline.compiler import MiniCCompiler
from src.pipeline.models import Stage, StageStatus
from src.pipeline.runner import PipelineRunner


class TestPipeline(unittest.TestCase):
    def test_successful_run_records_every_stage(self):
        result = PipelineRunner().run("int a = 1 + 2; print(a);", optimize=True)
        self.assertIsNone(result.failure)
        self.assertTrue(all(stage.status == StageStatus.PASSED for stage in result.stages.values()))
        self.assertEqual(result.vm_result.stdout, "3")
        self.assertIn("1 + 2", result.tac_raw.to_string())
        self.assertNotIn("1 + 2", result.tac_opt.to_string())

    def test_failures_keep_previous_outputs_and_skip_following_stages(self):
        cases = (
            ("int a = @;", Stage.LEXER),
            ("int a = ;", Stage.PARSER),
            ("int a = missing;", Stage.SEMANTIC),
            ("print(1 / 0);", Stage.VM),
        )
        stages = list(Stage)
        for source, failed_stage in cases:
            with self.subTest(stage=failed_stage):
                result = PipelineRunner().run(source)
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

    def test_failed_recompile_does_not_keep_old_target_or_vm_result(self):
        compiler = MiniCCompiler("print(1);", optimize=True)
        self.assertEqual(compiler.execute(), "1")
        compiler.source_code = "int a = ;"
        with redirect_stderr(io.StringIO()):
            self.assertFalse(compiler.compile())
        self.assertIsNone(compiler.target_prog)
        self.assertIsNone(compiler.vm_result)
        self.assertIsNone(compiler.tac_opt)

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
