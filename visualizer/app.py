"""Streamlit 启动入口，兼容在任意工作目录执行原启动命令。"""

from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

# 直接启动脚本时，先补充项目路径，再导入应用模块。
from visualizer.workbench import main  # noqa: E402

if __name__ == "__main__":
    main()
