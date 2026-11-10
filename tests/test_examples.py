"""按统一案例清单验证源码、输出和失败阶段，避免与界面描述各自维护。"""

import json
from pathlib import Path
import unittest

from src.common.errors import CompilerError
from src.pipeline.runner import PipelineRunner

ROOT = Path(__file__).parent
CATALOG = json.loads((ROOT / "cases.json").read_text(encoding="utf-8"))


class TestExamplePrograms(unittest.TestCase):
    def test_catalog_covers_every_source_file(self):
        for kind in ("correct", "error"):
            self.assertEqual(
                set(CATALOG[kind]),
                {path.name for path in (ROOT / kind).glob("*.mc")},
            )

    def test_all_correct_examples_execute_with_expected_output(self):
        for filename, expected in CATALOG["correct"].items():
            for optimize in (False, True):
                with self.subTest(filename=filename, optimize=optimize):
                    path = ROOT / "correct" / filename
                    result = PipelineRunner().run(
                        path.read_text(encoding="utf-8"), str(path), optimize
                    )
                    self.assertIsNone(result.failure)
                    self.assertEqual(result.vm_result.stdout, expected["stdout"])

    def test_error_examples_stop_in_expected_stage(self):
        for filename, expected in CATALOG["error"].items():
            for optimize in (False, True):
                with self.subTest(filename=filename, optimize=optimize):
                    path = ROOT / "error" / filename
                    result = PipelineRunner().run(
                        path.read_text(encoding="utf-8"), str(path), optimize
                    )
                    self.assertIsNotNone(result.failure)
                    error = result.failure.error
                    if expected["stage"] == "Runtime":
                        self.assertIsInstance(error, RuntimeError)
                        self.assertIsNotNone(result.target_prog)
                    else:
                        self.assertIsInstance(error, CompilerError)
                        self.assertEqual(error.stage, expected["stage"])


if __name__ == "__main__":
    unittest.main()
