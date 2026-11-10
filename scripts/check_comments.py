"""检查项目中的人工注释和文档字符串是否使用中文；保留工具指令和技术标识。"""

import ast
import io
import re
import tokenize
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHINESE = re.compile(r"[\u4e00-\u9fff]")
MACHINE_DIRECTIVES = ("#!", "# noqa", "# ruff:", "# type:", "# mypy:", "# coding:")


def main() -> int:
    problems = []
    paths = [ROOT / "minic_compiler.py", ROOT / "run_tests.py"]
    for directory in ("src", "visualizer", "tests", "scripts"):
        paths.extend((ROOT / directory).rglob("*.py"))
    for path in sorted(paths):
        source = path.read_text(encoding="utf-8")
        for token in tokenize.generate_tokens(io.StringIO(source).readline):
            if token.type != tokenize.COMMENT:
                continue
            if token.string.startswith(MACHINE_DIRECTIVES):
                continue
            if token.string.strip("# ").strip() and not CHINESE.search(token.string):
                problems.append(f"{path.relative_to(ROOT)}:{token.start[0]} 注释缺少中文")
        for node in ast.walk(ast.parse(source)):
            if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                doc = ast.get_docstring(node)
                if doc and not CHINESE.search(doc):
                    problems.append(
                        f"{path.relative_to(ROOT)}:{node.body[0].lineno} 文档字符串缺少中文"
                    )
    if problems:
        print("\n".join(problems))
        return 1
    print("中文注释检查通过。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
