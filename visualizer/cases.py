"""读取案例源码与统一清单；增加案例时无需修改界面代码。"""

import json
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def discover_cases(kind: str) -> dict[str, dict[str, str]]:
    """按正确或错误分类发现 .mc 文件，并读取中文描述。"""
    if kind not in ("correct", "error"):
        raise ValueError(f"未知案例类别：{kind}")
    catalog = json.loads((PROJECT_ROOT / "tests/cases.json").read_text(encoding="utf-8"))
    cases = {}
    for path in sorted((PROJECT_ROOT / "tests" / kind).glob("*.mc")):
        description = catalog[kind].get(path.name, {}).get("description", path.stem)
        cases[f"{path.stem} · {description}"] = {
            "path": str(path),
            "source": path.read_text(encoding="utf-8"),
            "description": description,
        }
    return cases
