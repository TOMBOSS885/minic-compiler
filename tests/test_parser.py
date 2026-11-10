"""
Unit tests for MiniC Parser and AST generation.
"""

import unittest
from src.lexer.lexer import Lexer
from src.parser.parser import Parser
from src.parser.ast_printer import ASTPrinter
from src.common.ast_nodes import (
    Program, VarDeclStmt, AssignStmt, WhileStmt, BinaryExpr
)
from src.common.errors import SyntaxError


class TestParser(unittest.TestCase):
    def test_simple_program(self):
        code = "int a = 10; bool flag = true; a = a + 5;"
        tokens = Lexer(code).tokenize()
        ast = Parser(tokens, code).parse()

        self.assertIsInstance(ast, Program)
        self.assertEqual(len(ast.statements), 3)
        self.assertIsInstance(ast.statements[0], VarDeclStmt)
        self.assertIsInstance(ast.statements[1], VarDeclStmt)
        self.assertIsInstance(ast.statements[2], AssignStmt)

    def test_operator_precedence(self):
        # a + b * c -> '+' is root, right is '*'
        code = "int res = a + b * c;"
        tokens = Lexer(code).tokenize()
        ast = Parser(tokens, code).parse()
        decl = ast.statements[0]
        self.assertIsInstance(decl.init_expr, BinaryExpr)
        self.assertEqual(decl.init_expr.op, "+")
        self.assertIsInstance(decl.init_expr.right, BinaryExpr)
        self.assertEqual(decl.init_expr.right.op, "*")

    def test_if_while_nesting(self):
        code = """
        int i = 0;
        while (i < 10) {
            if (i == 5) {
                print(i);
            } else {
                i = i + 1;
            }
        }
        """
        tokens = Lexer(code).tokenize()
        ast = Parser(tokens, code).parse()
        self.assertEqual(len(ast.statements), 2)
        while_stmt = ast.statements[1]
        self.assertIsInstance(while_stmt, WhileStmt)

    def test_syntax_error_missing_semicolon(self):
        code = "int a = 10"
        tokens = Lexer(code).tokenize()
        with self.assertRaises(SyntaxError) as ctx:
            Parser(tokens, code).parse()
        self.assertIn("Expected ';'", ctx.exception.message)
        self.assertEqual(ctx.exception.location.line, 1)
        self.assertEqual(ctx.exception.location.column, 11)

    def test_syntax_error_missing_semicolon_multiline(self):
        code = "int a = 10\nint b = 20;"
        tokens = Lexer(code).tokenize()
        with self.assertRaises(SyntaxError) as ctx:
            Parser(tokens, code).parse()
        self.assertIn("missing ';'", ctx.exception.message)
        self.assertEqual(ctx.exception.location.line, 1)
        self.assertEqual(ctx.exception.location.column, 11)

    def test_ast_printer_formats(self):
        code = "int a = 1 + 2;"
        tokens = Lexer(code).tokenize()
        ast = Parser(tokens, code).parse()
        tree_text = ASTPrinter.to_text_tree(ast)
        json_text = ASTPrinter.to_json(ast)

        self.assertIn("Program", tree_text)
        self.assertIn("VarDecl: int a", tree_text)
        self.assertIn('"node_type": "Program"', json_text)

        dot_text = ASTPrinter.to_dot(ast)
        self.assertIn("digraph AST", dot_text)
        self.assertIn("Program (1 stmts)", dot_text)
        self.assertIn("->", dot_text)


if __name__ == "__main__":
    unittest.main()
