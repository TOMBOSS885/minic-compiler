#!/usr/bin/env python3
"""
Test runner for MiniC Compiler test suite.
Runs all unit tests and integration tests.
"""

import unittest
import sys

if __name__ == "__main__":
    loader = unittest.TestLoader()
    suite = loader.discover("tests")
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    if not result.wasSuccessful():
        sys.exit(1)
    print("\n[ALL TESTS PASSED SUCCESSFULLY!]")
