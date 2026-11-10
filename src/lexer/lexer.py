"""
Lexical Analyzer (Lexer) for MiniC.
Implements scanning with precise line and column tracking, comment stripping,
and illegal character detection.
"""

from typing import List, Optional
from src.common.token import Token, TokenType, KEYWORDS
from src.common.errors import SourceLocation, LexicalError


class Lexer:
    def __init__(self, source_code: str):
        self.source = source_code
        self.length = len(source_code)
        self.pos = 0
        self.line = 1
        self.column = 1

    def _peek(self, offset: int = 0) -> Optional[str]:
        idx = self.pos + offset
        if idx < self.length:
            return self.source[idx]
        return None

    def _advance(self) -> str:
        ch = self.source[self.pos]
        self.pos += 1
        if ch == "\n":
            self.line += 1
            self.column = 1
        else:
            self.column += 1
        return ch

    def _skip_whitespace_and_comments(self) -> None:
        while self.pos < self.length:
            ch = self._peek()
            if ch in (" ", "\t", "\r", "\n"):
                self._advance()
            elif ch == "/" and self._peek(1) == "/":
                # Single-line comment
                while self.pos < self.length and self._peek() != "\n":
                    self._advance()
            elif ch == "/" and self._peek(1) == "*":
                # Multi-line comment
                start_loc = SourceLocation(self.line, self.column)
                self._advance()  # /
                self._advance()  # *
                closed = False
                while self.pos < self.length:
                    if self._peek() == "*" and self._peek(1) == "/":
                        self._advance()
                        self._advance()
                        closed = True
                        break
                    self._advance()
                if not closed:
                    raise LexicalError("Unterminated multi-line comment '/* ... */'", location=start_loc)
            else:
                break

    def tokenize(self) -> List[Token]:
        tokens: List[Token] = []
        while self.pos < self.length:
            self._skip_whitespace_and_comments()
            if self.pos >= self.length:
                break

            start_line = self.line
            start_col = self.column
            loc = SourceLocation(start_line, start_col)
            ch = self._peek()

            # 1. Identifiers and keywords
            if ch.isalpha() or ch == "_":
                ident_chars = []
                while self.pos < self.length and (self._peek().isalnum() or self._peek() == "_"):
                    ident_chars.append(self._advance())
                ident = "".join(ident_chars)

                if ident in KEYWORDS:
                    kw_type = KEYWORDS[ident]
                    if kw_type == TokenType.KEYWORD_TRUE:
                        tokens.append(Token(TokenType.BOOL_CONST, True, loc))
                    elif kw_type == TokenType.KEYWORD_FALSE:
                        tokens.append(Token(TokenType.BOOL_CONST, False, loc))
                    else:
                        tokens.append(Token(kw_type, ident, loc))
                else:
                    tokens.append(Token(TokenType.IDENTIFIER, ident, loc))
                continue

            # 2. Integer constants
            if ch.isdigit():
                num_chars = []
                while self.pos < self.length and self._peek().isdigit():
                    num_chars.append(self._advance())

                # A digit sequence cannot be immediately followed by an
                # identifier character.  Treat this as one malformed lexical
                # unit so the error is reported by the lexer (rather than as
                # a confusing syntax error on the next token).
                if self.pos < self.length and (
                    self._peek().isalpha() or self._peek() == "_"
                ):
                    malformed = "".join(num_chars)
                    while self.pos < self.length and (
                        self._peek().isalnum() or self._peek() == "_"
                    ):
                        malformed += self._advance()
                    raise LexicalError(
                        f"Invalid numeric literal '{malformed}'",
                        location=loc,
                    )

                num_val = int("".join(num_chars))
                tokens.append(Token(TokenType.INT_CONST, num_val, loc))
                continue

            # 3. Two-character operators
            next_ch = self._peek(1)
            two_chars = ch + (next_ch if next_ch else "")
            if two_chars == "==":
                self._advance()
                self._advance()
                tokens.append(Token(TokenType.EQ, "==", loc))
                continue
            elif two_chars == "!=":
                self._advance()
                self._advance()
                tokens.append(Token(TokenType.NE, "!=", loc))
                continue
            elif two_chars == "<=":
                self._advance()
                self._advance()
                tokens.append(Token(TokenType.LE, "<=", loc))
                continue
            elif two_chars == ">=":
                self._advance()
                self._advance()
                tokens.append(Token(TokenType.GE, ">=", loc))
                continue
            elif two_chars == "&&":
                self._advance()
                self._advance()
                tokens.append(Token(TokenType.AND, "&&", loc))
                continue
            elif two_chars == "||":
                self._advance()
                self._advance()
                tokens.append(Token(TokenType.OR, "||", loc))
                continue

            # 4. Single-character operators & delimiters
            if ch == "+":
                self._advance()
                tokens.append(Token(TokenType.PLUS, "+", loc))
            elif ch == "-":
                self._advance()
                tokens.append(Token(TokenType.MINUS, "-", loc))
            elif ch == "*":
                self._advance()
                tokens.append(Token(TokenType.STAR, "*", loc))
            elif ch == "/":
                self._advance()
                tokens.append(Token(TokenType.SLASH, "/", loc))
            elif ch == "=":
                self._advance()
                tokens.append(Token(TokenType.ASSIGN, "=", loc))
            elif ch == "<":
                self._advance()
                tokens.append(Token(TokenType.LT, "<", loc))
            elif ch == ">":
                self._advance()
                tokens.append(Token(TokenType.GT, ">", loc))
            elif ch == "!":
                self._advance()
                tokens.append(Token(TokenType.NOT, "!", loc))
            elif ch == ";":
                self._advance()
                tokens.append(Token(TokenType.SEMICOLON, ";", loc))
            elif ch == ",":
                self._advance()
                tokens.append(Token(TokenType.COMMA, ",", loc))
            elif ch == "(":
                self._advance()
                tokens.append(Token(TokenType.LPAREN, "(", loc))
            elif ch == ")":
                self._advance()
                tokens.append(Token(TokenType.RPAREN, ")", loc))
            elif ch == "{":
                self._advance()
                tokens.append(Token(TokenType.LBRACE, "{", loc))
            elif ch == "}":
                self._advance()
                tokens.append(Token(TokenType.RBRACE, "}", loc))
            else:
                # Illegal character
                self._advance()
                raise LexicalError(f"Unexpected or illegal character '{ch}'", location=loc)

        tokens.append(Token(TokenType.EOF, "", SourceLocation(self.line, self.column)))
        return tokens
