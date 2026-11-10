#!/usr/bin/env python3
"""兼容原有启动命令与 MiniCCompiler 导入路径，具体实现位于 src。"""

from src.cli import main
from src.pipeline.compiler import MiniCCompiler

__all__ = ["MiniCCompiler", "main"]

if __name__ == "__main__":
    main()
