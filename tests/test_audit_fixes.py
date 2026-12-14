"""2026-12-14 审查报告修复回归：资源限额、部分输出、深度与词法边界。"""

import unittest

from src.common.limits import MAX_OUTPUT_LINES, MAX_SOURCE_CHARS
from src.diagnostic import DiagnosticReporter
from src.pipeline.runner import PipelineRunner


def run(src, optimize=False):
    return PipelineRunner().run(src, optimize=optimize)


class AuditFixes(unittest.TestCase):
    def test_integer_overflow_fast_error(self):
        # P0-1 原复现：大整数平方爆炸应在数步内报溢出而非挂死。
        for opt in (False, True):
            r = run("int x=9; int i=0; while(i<25){x=x*x; i=i+1;} print(1);", opt)
            self.assertIsNotNone(r.failure)
            self.assertIn("overflow", str(r.failure.error))
            self.assertIsNotNone(getattr(r.failure.error, "location", None))

    def test_partial_output_preserved(self):
        r = run("print(1); print(1/0); print(2);")
        self.assertIsNotNone(r.failure)
        self.assertEqual(r.partial_stdout, "1")

    def test_source_size_limit(self):
        r = run("x" * (MAX_SOURCE_CHARS + 1))
        self.assertIsNotNone(r.failure)
        self.assertIn("too large", str(r.failure.error))

    def test_large_program_optimized_completes(self):
        # P0-2 原复现规模：5000 条顺序赋值开优化应快速完成且结果正确。
        src = "int x=0;\n" + "x=x+1;\n" * 5000 + "print(x);"
        r = run(src, optimize=True)
        self.assertIsNone(r.failure)
        self.assertEqual(r.vm_result.stdout, "5000")

    def test_output_truncated(self):
        r = run("int i=0; while(i<100000){print(i); i=i+1;}")
        self.assertIsNone(r.failure)
        self.assertTrue(r.vm_result.output_truncated)
        self.assertLessEqual(len(r.vm_result.stdout.splitlines()), MAX_OUTPUT_LINES + 1)

    def test_deep_nesting_graceful(self):
        for src in (
            "print(" + "(" * 120 + "1" + ")" * 120 + ");",
            "{" * 200 + "}" * 200,
            "print(" + "!" * 200 + "true);",
        ):
            for opt in (False, True):
                r = run(src, opt)
                self.assertIsNotNone(r.failure)
                self.assertIn("too deep", str(r.failure.error))

    def test_sequential_ifs_optimize_consistent(self):
        # CFG 迭代化后，顺序 if 在优化开/关下可接受性一致。
        src = "int x=0;\n" + "if(x==0){x=1;}else{x=2;}\n" * 300 + "print(x);"
        for opt in (False, True):
            r = run(src, opt)
            self.assertIsNone(r.failure, msg=str(r.failure.error) if r.failure else "")
            self.assertEqual(r.vm_result.stdout, "2")

    def test_print_requires_parentheses(self):
        self.assertIsNotNone(run("print 1;").failure)
        self.assertEqual(run("print(1);").vm_result.stdout, "1")

    def test_non_ascii_digits_rejected(self):
        self.assertIsNotNone(run("print(١٢٣);").failure)
        self.assertIsNotNone(run("print(１２３);").failure)

    def test_huge_literal_rejected_cleanly(self):
        r = run("print(" + "9" * 5000 + ");")
        self.assertIsNotNone(r.failure)
        self.assertIn("too long", str(r.failure.error))
        self.assertLess(len(str(r.failure.error)), 200)

    def test_recursion_error_not_mislabeled(self):
        text = DiagnosticReporter.report_exception(RecursionError("deep"), "print(1);")
        self.assertIn("error[recursion]", text)
        self.assertNotIn("error[runtime]", text)


if __name__ == "__main__":
    unittest.main()
