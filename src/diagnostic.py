"""
Diagnostic reporting engine for MiniC compiler.
Formats errors with ANSI color, line numbers, and caret/tilde underlines.
Accurately aligns gutters and visual columns (including tab expansion).
"""

from typing import Optional
from src.common.errors import CompilerError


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
    def report_exception(
        error: Exception,
        source_code: Optional[str] = None,
        filename: str = "source.mc",
        use_color: bool = False,
    ) -> str:
        """统一处理编译、执行及内部异常，供所有入口复用。"""
        if isinstance(error, CompilerError):
            return DiagnosticReporter.report(error, source_code, filename, use_color)
        stage = "runtime" if isinstance(error, (RuntimeError, TimeoutError)) else "internal"
        red = Colors.RED if use_color else ""
        reset = Colors.RESET if use_color else ""
        return f"{red}error[{stage}]{reset} in {filename}: {type(error).__name__}: {error}"

    @staticmethod
    def report(
        err: CompilerError,
        source_code: Optional[str] = None,
        filename: str = "source.mc",
        use_color: bool = True
    ) -> str:
        red = Colors.RED if use_color else ""
        blue = Colors.BLUE if use_color else ""
        bold = Colors.BOLD if use_color else ""
        reset = Colors.RESET if use_color else ""

        stage_badge = f"{red}{bold}error[{err.stage.lower()}]{reset}"
        title = f"{stage_badge}: {bold}{err.message}{reset}"

        if not source_code or not err.location:
            return title

        # 保留结尾空行，文件末尾缺括号等错误也能显示文件名、行列和指针。
        lines = source_code.split("\n")
        loc = err.location
        if 1 <= loc.line <= len(lines):
            line_content = lines[loc.line - 1]
            pad = max(len(str(loc.line)), 2)

            # Expand tabs to 4 spaces for visual alignment
            prefix = line_content[:max(0, loc.column - 1)]
            visual_col = len(prefix.expandtabs(4)) + 1
            pointer = " " * (visual_col - 1) + f"{red}{bold}^{reset}"

            bar_prefix = f"{blue}{' ' * pad} |{reset}"
            num_line   = f"{blue}{loc.line:>{pad}} |{reset} {line_content.expandtabs(4)}"
            ptr_line   = f"{blue}{' ' * pad} |{reset} {pointer}"

            formatted = (
                f"{title}\n"
                f"  {blue}-->{reset} {filename}:{loc.line}:{loc.column}\n"
                f"{bar_prefix}\n"
                f"{num_line}\n"
                f"{ptr_line}\n"
                f"{bar_prefix}"
            )
            return formatted

        return title
