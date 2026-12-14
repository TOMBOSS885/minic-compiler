"""词法分析器：逐字符扫描，维护行列位置，跳过注释并检测非法字符或单词。"""

from typing import List

from src.common.errors import LexicalError, SourceLocation
from src.common.limits import MAX_LITERAL_DIGITS
from src.common.token import KEYWORDS, Token, TokenType

# 仅把符号类 Token 放入映射；扫描时先匹配双字符，遵循最长匹配规则。
SYMBOLS = {
    token.value: token
    for token in (
        TokenType.PLUS,
        TokenType.MINUS,
        TokenType.STAR,
        TokenType.SLASH,
        TokenType.LT,
        TokenType.GT,
        TokenType.LE,
        TokenType.GE,
        TokenType.EQ,
        TokenType.NE,
        TokenType.AND,
        TokenType.OR,
        TokenType.NOT,
        TokenType.ASSIGN,
        TokenType.SEMICOLON,
        TokenType.COMMA,
        TokenType.LPAREN,
        TokenType.RPAREN,
        TokenType.LBRACE,
        TokenType.RBRACE,
    )
}


class Lexer:
    def __init__(self, source_code: str):
        self.source = source_code
        self.length = len(source_code)
        self.pos = 0
        self.line = 1
        self.column = 1

    def _peek(self, offset: int = 0) -> str:
        idx = self.pos + offset
        if idx < self.length:
            return self.source[idx]
        return ""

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
                # 跳过单行注释
                while self.pos < self.length and self._peek() != "\n":
                    self._advance()
            elif ch == "/" and self._peek(1) == "*":
                # 跳过多行注释
                start_loc = SourceLocation(self.line, self.column)
                self._advance()  # 跳过注释起始斜杠
                self._advance()  # 跳过注释起始星号
                closed = False
                while self.pos < self.length:
                    if self._peek() == "*" and self._peek(1) == "/":
                        self._advance()
                        self._advance()
                        closed = True
                        break
                    self._advance()
                if not closed:
                    raise LexicalError(
                        "Unterminated multi-line comment '/* ... */'", location=start_loc
                    )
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

            # 识别标识符和关键字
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

            # 识别整数常量
            if "0" <= ch <= "9":
                num_chars = []
                while self.pos < self.length and "0" <= self._peek() <= "9":
                    num_chars.append(self._advance())

                # 数字后紧接标识符字符时，整体判为非法数字串，在词法阶段报告。
                if self.pos < self.length and (self._peek().isalpha() or self._peek() == "_"):
                    malformed = "".join(num_chars)
                    while self.pos < self.length and (
                        self._peek().isalnum() or self._peek() == "_"
                    ):
                        malformed += self._advance()
                    shown = malformed[:32] + ("..." if len(malformed) > 32 else "")
                    raise LexicalError(
                        f"Invalid numeric literal '{shown}'",
                        location=loc,
                    )

                literal = "".join(num_chars)
                if len(literal) > MAX_LITERAL_DIGITS:
                    raise LexicalError(
                        f"Integer literal too long ({len(literal)} digits, "
                        f"limit {MAX_LITERAL_DIGITS})",
                        location=loc,
                    )
                num_val = int(literal)
                tokens.append(Token(TokenType.INT_CONST, num_val, loc))
                continue

            # 运算符与界符集中查表，避免每个符号重复编写推进和构造逻辑。
            lexeme = ch + self._peek(1)
            if lexeme not in SYMBOLS:
                lexeme = ch
            token_type = SYMBOLS.get(lexeme)
            if token_type is None:
                raise LexicalError(f"Unexpected or illegal character '{ch}'", location=loc)
            for _ in lexeme:
                self._advance()
            tokens.append(Token(token_type, lexeme, loc))

        tokens.append(Token(TokenType.EOF, "", SourceLocation(self.line, self.column)))
        return tokens
