"""从真实命令行验证入口、退出码与导出文件，避免仅测试内部接口。"""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class TestCLI(unittest.TestCase):
    def run_cli(self, *arguments):
        # 中文 Windows 控制台默认 GBK 输出；强制子进程使用 UTF-8，与下方解码方式一致
        env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
        return subprocess.run(
            [sys.executable, str(ROOT / "minic_compiler.py"), *map(str, arguments)],
            cwd=ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            env=env,
        )

    def test_unicode_path(self):
        with tempfile.TemporaryDirectory(prefix="中文 路径") as folder:
            path = Path(folder) / "演示 文件.mc"
            path.write_bytes("int x=6;\r\nprint(x*7);".encode("utf-8-sig"))
            result = self.run_cli(path, "--run", "-O", "--export-dir", folder)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("42", result.stdout)
            self.assertTrue(path.read_bytes().startswith(b"\xef\xbb\xbf"))

    def test_export_creates_complete_artifacts(self):
        source = ROOT / "tests/correct/01_var_and_expr.mc"
        with tempfile.TemporaryDirectory() as directory:
            result = self.run_cli(source, "-O", "--export-dir", directory)
            self.assertEqual(result.returncode, 0, result.stderr)
            expected = {
                ".token",
                ".ast.txt",
                ".ast.json",
                ".ast.dot",
                ".symbols.txt",
                ".tac",
                ".opt.tac",
                ".cfg.dot",
                ".asm",
                ".result.txt",
            }
            for suffix in expected:
                artifact = Path(directory) / f"{source.stem}{suffix}"
                self.assertTrue(artifact.is_file(), suffix)
            output = (Path(directory) / f"{source.stem}.result.txt").read_text(encoding="utf-8")
            self.assertIn("18\n1\n0", output)

    def test_export_replaces_only_the_same_programs_optional_output(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "demo.mc"
            other = root / "demo.extra.opt.tac"
            other.write_text("keep", encoding="utf-8")
            for number, options in ((42, ["-O"]), (23, [])):
                source.write_text(f"print({number});", encoding="utf-8")
                result = self.run_cli(source, *options, "--export-dir", root)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual((root / "demo.opt.tac").exists(), bool(options))
                self.assertEqual((root / "demo.tac").read_text().strip(), f"print {number}")
            self.assertEqual(other.read_text(), "keep")

    def test_runtime_failure_exits_without_python_traceback(self):
        result = self.run_cli(ROOT / "tests/error/err_14_runtime_div_zero.mc", "--run")
        self.assertEqual(result.returncode, 1)
        self.assertIn("error[runtime]", result.stderr)
        self.assertNotIn("Traceback", result.stderr)


if __name__ == "__main__":
    unittest.main()
