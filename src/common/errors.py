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
        """保留历史调用方式，格式化规则统一维护在诊断模块中。"""
        # 延迟导入可避免错误定义模块与诊断展示模块相互导入。
        from src.diagnostic import DiagnosticReporter

        return DiagnosticReporter.report(self, source_code, filename, use_color=False)


class LexicalError(CompilerError):
    def __init__(self, message: str, location: Optional[SourceLocation] = None):
        super().__init__(message, location, stage="Lexical")


class SyntaxError(CompilerError):
    def __init__(self, message: str, location: Optional[SourceLocation] = None):
        super().__init__(message, location, stage="Syntax")


class SemanticError(CompilerError):
    def __init__(self, message: str, location: Optional[SourceLocation] = None):
        super().__init__(message, location, stage="Semantic")
