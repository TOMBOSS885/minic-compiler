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

    def format_diagnostic(self, source_code: Optional[str] = None) -> str:
        loc_str = str(self.location) if self.location else "unknown"
        header = f"[{self.stage} Error] at line {self.location.line}, col {self.location.column}: {self.message}" if self.location else f"[{self.stage} Error]: {self.message}"
        if not source_code or not self.location:
            return header

        lines = source_code.splitlines()
        if 1 <= self.location.line <= len(lines):
            line_str = lines[self.location.line - 1]
            pad = len(str(self.location.line))
            pointer = " " * (self.location.column - 1) + "^"
            return (
                f"{header}\n"
                f"  {self.location.line:>{pad}} | {line_str}\n"
                f"  {' ' * pad} | {pointer}"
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
