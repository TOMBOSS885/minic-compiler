"""
Common error hierarchy and diagnostic formatting for MiniC Compiler.
"""

from dataclasses import dataclass
from typing import Optional


@dataclass
class SourceLocation:
    line: int
    column: int

    def __str__(self) -> str:
        return f"{self.line}:{self.column}"


class CompilerError(Exception):
    def __init__(self, message: str, location: Optional[SourceLocation] = None, stage: str = "Compile"):
        super().__init__(message)
        self.message = message
        self.location = location
        self.stage = stage

    def format_diagnostic(self, source_code: Optional[str] = None, filename: str = "source.mc") -> str:
        loc_str = str(self.location) if self.location else "unknown"
        header = f"[{self.stage} Error] at line {self.location.line}, col {self.location.column}: {self.message}" if self.location else f"[{self.stage} Error]: {self.message}"
        if not source_code or not self.location:
            return header

        lines = source_code.splitlines()
        if 1 <= self.location.line <= len(lines):
            line_str = lines[self.location.line - 1]
            pad = max(len(str(self.location.line)), 2)
            prefix = line_str[:max(0, self.location.column - 1)]
            visual_col = len(prefix.expandtabs(4)) + 1
            pointer = " " * (visual_col - 1) + "^"
            bar_prefix = " " * pad + " |"
            return (
                f"{header}\n"
                f"  --> {filename}:{self.location.line}:{self.location.column}\n"
                f"{bar_prefix}\n"
                f"  {self.location.line:>{pad}} | {line_str.expandtabs(4)}\n"
                f"  {' ' * pad} | {pointer}\n"
                f"{bar_prefix}"
            )
        return header


class LexicalError(CompilerError):
    def __init__(self, message: str, location: Optional[SourceLocation] = None):
        super().__init__(message, location, stage="Lexical")


class SyntaxError(CompilerError):
    def __init__(self, message: str, location: Optional[SourceLocation] = None):
        super().__init__(message, location, stage="Syntax")


class SemanticError(CompilerError):
    def __init__(self, message: str, location: Optional[SourceLocation] = None):
        super().__init__(message, location, stage="Semantic")
