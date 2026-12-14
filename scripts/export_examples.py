"""通过共享流水线一键生成正确案例的提交产物，并校验预期输出。"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# 直接运行脚本时先补充仓库路径；编译行为仍由共享流水线负责。
from src.diagnostic import DiagnosticReporter  # noqa: E402
from src.pipeline.artifacts import export_artifacts  # noqa: E402
from src.pipeline.runner import PipelineRunner  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="批量导出并校验全部正确案例")
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=ROOT / "submission_artifacts",
        help="产物保存目录，默认使用仓库的 submission_artifacts",
    )
    arguments = parser.parse_args()
    catalog = json.loads((ROOT / "tests/cases.json").read_text(encoding="utf-8"))
    for index, (filename, expectation) in enumerate(sorted(catalog["correct"].items()), 1):
        path = ROOT / "tests/correct" / filename
        result = PipelineRunner().run(path.read_text(encoding="utf-8"), str(path), optimize=True)
        if result.failure is not None:
            print(
                DiagnosticReporter.report_exception(
                    result.failure.error, result.source_code, result.filename
                ),
                file=sys.stderr,
            )
            return 1
        assert result.vm_result is not None
        if result.vm_result.stdout != expectation["stdout"]:
            print(f"{filename} 的运行输出与案例清单不一致，停止导出。", file=sys.stderr)
            return 1
        export_artifacts(result, arguments.output_dir / f"case{index}", path.stem)
        (arguments.output_dir / f"case{index}" / filename).write_text(
            result.source_code, encoding="utf-8", newline="\n"
        )
        print(f"已导出 {filename}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
