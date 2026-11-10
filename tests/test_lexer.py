"""MiniC 词法分析测试。"""

import unittest

from src.common.errors import LexicalError
from src.common.token import TokenType
from src.lexer.lexer import Lexer


class TestLexer(unittest.TestCase):
    def test_basic_tokens(self):
        code = "int a = 123; bool flag = true;"
        lexer = Lexer(code)
        tokens = lexer.tokenize()

        expected_types = [
            TokenType.KEYWORD_INT,
            TokenType.IDENTIFIER,
            TokenType.ASSIGN,
            TokenType.INT_CONST,
            TokenType.SEMICOLON,
            TokenType.KEYWORD_BOOL,
            TokenType.IDENTIFIER,
            TokenType.ASSIGN,
            TokenType.BOOL_CONST,
            TokenType.SEMICOLON,
            TokenType.EOF,
        ]
        self.assertEqual([t.type for t in tokens], expected_types)
        self.assertEqual(tokens[3].value, 123)
        self.assertEqual(tokens[8].value, True)

    def test_comments(self):
        code = """
        // 单行注释
        int x = 10; /* 多行注释
        结束 */
        while (x > 0) { x = x - 1; }
        """
        lexer = Lexer(code)
        tokens = lexer.tokenize()
        types = [t.type for t in tokens]
        self.assertIn(TokenType.KEYWORD_WHILE, types)
        self.assertIn(TokenType.GT, types)
        self.assertIn(TokenType.MINUS, types)
        self.assertEqual(tokens[-1].type, TokenType.EOF)

    def test_operators(self):
        code = "== != <= >= && || ! + - * /"
        lexer = Lexer(code)
        tokens = lexer.tokenize()
        expected = [
            TokenType.EQ,
            TokenType.NE,
            TokenType.LE,
            TokenType.GE,
            TokenType.AND,
            TokenType.OR,
            TokenType.NOT,
            TokenType.PLUS,
            TokenType.MINUS,
            TokenType.STAR,
            TokenType.SLASH,
            TokenType.EOF,
        ]
        self.assertEqual([t.type for t in tokens], expected)

    def test_lexical_error(self):
        code = "int a = 10 @ 5;"
        lexer = Lexer(code)
        with self.assertRaises(LexicalError) as ctx:
            lexer.tokenize()
        self.assertEqual(ctx.exception.location.line, 1)
        self.assertEqual(ctx.exception.location.column, 12)

    def test_malformed_numeric_literal_is_lexical_error(self):
        lexer = Lexer("int value = 123abc;")
        with self.assertRaises(LexicalError) as ctx:
            lexer.tokenize()
        self.assertIn("Invalid numeric literal '123abc'", ctx.exception.message)
        self.assertEqual(ctx.exception.location.column, 13)


if __name__ == "__main__":
    unittest.main()
