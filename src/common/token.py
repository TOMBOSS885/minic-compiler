"""词法单元类型、关键字映射及带位置的 Token 数据结构。"""

from dataclasses import dataclass
from enum import Enum
from typing import Any

from src.common.errors import SourceLocation


class TokenType(Enum):
    # 关键字
    KEYWORD_INT = "int"
    KEYWORD_BOOL = "bool"
    KEYWORD_TRUE = "true"
    KEYWORD_FALSE = "false"
    KEYWORD_IF = "if"
    KEYWORD_ELSE = "else"
    KEYWORD_WHILE = "while"
    KEYWORD_PRINT = "print"  # 扩展输出语句，便于观察执行结果

    # 标识符与字面量
    IDENTIFIER = "IDENTIFIER"
    INT_CONST = "INT_CONST"
    BOOL_CONST = "BOOL_CONST"

    # 算术运算符
    PLUS = "+"
    MINUS = "-"
    STAR = "*"
    SLASH = "/"

    # 关系运算符
    LT = "<"
    GT = ">"
    LE = "<="
    GE = ">="
    EQ = "=="
    NE = "!="

    # 逻辑运算符
    AND = "&&"
    OR = "||"
    NOT = "!"

    # 赋值符号
    ASSIGN = "="

    # 界符
    SEMICOLON = ";"
    COMMA = ","
    LPAREN = "("
    RPAREN = ")"
    LBRACE = "{"
    RBRACE = "}"

    # 文件结束标记
    EOF = "EOF"


KEYWORDS = {
    "int": TokenType.KEYWORD_INT,
    "bool": TokenType.KEYWORD_BOOL,
    "true": TokenType.KEYWORD_TRUE,
    "false": TokenType.KEYWORD_FALSE,
    "if": TokenType.KEYWORD_IF,
    "else": TokenType.KEYWORD_ELSE,
    "while": TokenType.KEYWORD_WHILE,
    "print": TokenType.KEYWORD_PRINT,
}


@dataclass
class Token:
    type: TokenType
    value: Any
    location: SourceLocation

    def __repr__(self) -> str:
        return f"Token({self.type.name}, {repr(self.value)}, line={self.location.line}, col={self.location.column})"

    def format_tabular(self) -> str:
        return f"{self.location.line:<4} | {self.location.column:<4} | {self.type.name:<16} | {str(self.value)}"
