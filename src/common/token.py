"""
Token definition and TokenTypes for MiniC.
"""

from enum import Enum, auto
from dataclasses import dataclass
from typing import Any
from src.common.errors import SourceLocation


class TokenType(Enum):
    # Keywords
    KEYWORD_INT = "int"
    KEYWORD_BOOL = "bool"
    KEYWORD_TRUE = "true"
    KEYWORD_FALSE = "false"
    KEYWORD_IF = "if"
    KEYWORD_ELSE = "else"
    KEYWORD_WHILE = "while"
    KEYWORD_PRINT = "print"  # Language extension for observable output

    # Identifiers & Literals
    IDENTIFIER = "IDENTIFIER"
    INT_CONST = "INT_CONST"
    BOOL_CONST = "BOOL_CONST"

    # Arithmetic Operators
    PLUS = "+"
    MINUS = "-"
    STAR = "*"
    SLASH = "/"

    # Relational Operators
    LT = "<"
    GT = ">"
    LE = "<="
    GE = ">="
    EQ = "=="
    NE = "!="

    # Logical Operators
    AND = "&&"
    OR = "||"
    NOT = "!"

    # Assignment
    ASSIGN = "="

    # Delimiters
    SEMICOLON = ";"
    COMMA = ","
    LPAREN = "("
    RPAREN = ")"
    LBRACE = "{"
    RBRACE = "}"

    # End of File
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
