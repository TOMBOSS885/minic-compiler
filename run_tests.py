#!/usr/bin/env python3
"""测试入口：自动发现并执行 tests 目录中的单元测试与集成测试。"""

import unittest
import sys
from pathlib import Path

if __name__ == "__main__":
    loader = unittest.TestLoader()
    suite = loader.discover(str(Path(__file__).resolve().parent / "tests"))
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    if not result.wasSuccessful():
        sys.exit(1)
    print("\n[ALL TESTS PASSED SUCCESSFULLY!]")
