"""
Unit tests for MiniC Semantic Analyzer and Symbol Table.
"""

import unittest
from src.lexer.lexer import Lexer
from src.parser.parser import Parser
from src.semantic.analyzer import SemanticAnalyzer
from src.common.errors import SemanticError


class TestSemanticAnalyzer(unittest.TestCase):
    def test_valid_program(self):
        code = """
        int a = 10;
        bool b = true;
        if (b) {
            int a = 20; // Shadowing in inner scope is permitted
            a = a + 5;
        }
        a = a + 1;
        """
        ast = Parser(Lexer(code).tokenize(), code).parse()
        analyzer = SemanticAnalyzer()
        symtab = analyzer.analyze(ast)

        self.assertIsNotNone(symtab.lookup("a"))
        self.assertIsNotNone(symtab.lookup("b"))

    def test_undeclared_variable(self):
        code = "int a = 10; b = a + 1;"
        ast = Parser(Lexer(code).tokenize(), code).parse()
        analyzer = SemanticAnalyzer()
        with self.assertRaises(SemanticError) as ctx:
            analyzer.analyze(ast)
        self.assertIn("undeclared variable 'b'", ctx.exception.message.lower())

    def test_redeclared_variable_in_same_scope(self):
        code = "int a = 10; bool a = false;"
        ast = Parser(Lexer(code).tokenize(), code).parse()
        analyzer = SemanticAnalyzer()
        with self.assertRaises(SemanticError) as ctx:
            analyzer.analyze(ast)
        self.assertIn("Redeclaration of variable 'a'", ctx.exception.message)

    def test_type_mismatch_assignment(self):
        code = "int a = 10; a = true;"
        ast = Parser(Lexer(code).tokenize(), code).parse()
        analyzer = SemanticAnalyzer()
        with self.assertRaises(SemanticError) as ctx:
            analyzer.analyze(ast)
        self.assertIn("Type mismatch", ctx.exception.message)

    def test_invalid_if_condition(self):
        code = "int a = 10; if (a) { a = 5; }"
        ast = Parser(Lexer(code).tokenize(), code).parse()
        analyzer = SemanticAnalyzer()
        with self.assertRaises(SemanticError) as ctx:
            analyzer.analyze(ast)
        self.assertIn("Condition in 'if' statement must evaluate to 'bool'", ctx.exception.message)

    def test_use_before_initialization(self):
        code = "int value; print(value);"
        ast = Parser(Lexer(code).tokenize(), code).parse()
        with self.assertRaises(SemanticError) as ctx:
            SemanticAnalyzer().analyze(ast)
        self.assertIn("before initialization", ctx.exception.message)

    def test_branch_only_initialization_is_not_definite(self):
        code = "int value; if (true) { value = 1; } print(value);"
        ast = Parser(Lexer(code).tokenize(), code).parse()
        with self.assertRaises(SemanticError) as ctx:
            SemanticAnalyzer().analyze(ast)
        self.assertIn("before initialization", ctx.exception.message)


if __name__ == "__main__":
    unittest.main()
