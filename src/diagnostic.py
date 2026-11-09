"""
Diagnostic reporting engine for MiniC compiler.
Formats errors with ANSI color, line numbers, and caret/tilde underlines.
"""

import sys
from typing import Optional
from src.common.errors import CompilerError, SourceLocation


class Colors:
    RED = "\033[91m"
    GREEN = "\033[92m"
    YELLOW = "\033[93m"
    BLUE = "\033[94m"
    MAGENTA = "\033[95m"
    CYAN = "\033[96m"
    BOLD = "\033[1m"
    RESET = "\033[0m"


class DiagnosticReporter:
    @staticmethod
    def report(err: CompilerError, source_code: Optional[str] = None, use_color: bool = True) -> str:
        red = Colors.RED if use_color else ""
        yellow = Colors.YELLOW if use_color else ""
        blue = Colors.BLUE if use_color else ""
        bold = Colors.BOLD if use_color else ""
        reset = Colors.RESET if use_color else ""

        loc_str = str(err.location) if err.location else "unknown"
        stage_badge = f"{red}{bold}error[{err.stage.lower()}]{reset}"
        title = f"{stage_badge}: {bold}{err.message}{reset}"

        if not source_code or not err.location:
            return title

        lines = source_code.splitlines()
        loc = err.location
        if 1 <= loc.line <= len(lines):
            line_content = lines[loc.line - 1]
            line_num_str = f"{loc.line:>4}"
            pointer = " " * (loc.column - 1) + f"{red}{bold}^{reset}"

            formatted = (
                f"{title}\n"
                f"  {blue}-->{reset} source.mc:{loc.line}:{loc.column}\n"
                f"   {blue}|{reset}\n"
                f"{blue}{line_num_str} |{reset} {line_content}\n"
                f"   {blue}|{reset} {pointer}\n"
                f"   {blue}|{reset}"
            )
            return formatted

        return title
