"""
Semantic Analyzer for MiniC.
Performs independent type checking, scope management, and symbol table construction based on AST.
"""

from typing import List
from src.common.ast_nodes import (
    ASTVisitor, Program, VarDeclStmt, AssignStmt, BlockStmt,
    IfStmt, WhileStmt, PrintStmt, BinaryExpr, UnaryExpr,
    VarExpr, IntLiteralExpr, BoolLiteralExpr
)
from src.common.symbol import Symbol, SymbolTable
from src.common.errors import SemanticError


class SemanticAnalyzer(ASTVisitor):
    def __init__(self):
        self.symbol_table = SymbolTable()
        self.errors: List[SemanticError] = []
        self.initialized: set[str] = set()

    def analyze(self, ast: Program) -> SymbolTable:
        """Runs static analysis over AST. Raises SemanticError on first fatal error or collects them."""
        # An analyzer instance is reusable.  Start each analysis with a fresh
        # scope tree and diagnostics so a second call cannot inherit symbols
        # or errors from the previous program.
        self.symbol_table = SymbolTable()
        self.errors = []
        self.initialized = set()
        self.visit_program(ast)
        if self.errors:
            raise self.errors[0]
        return self.symbol_table

    def visit_program(self, node: Program) -> None:
        for stmt in node.statements:
            stmt.accept(self)

    def visit_var_decl(self, node: VarDeclStmt) -> None:
        # Check valid type
        if node.var_type not in ("int", "bool"):
            err = SemanticError(f"Unknown type '{node.var_type}'", location=node.location)
            self.errors.append(err)
            return

        # Check redeclaration in the same scope
        if self.symbol_table.current_scope.lookup_current(node.name):
            prev = self.symbol_table.current_scope.lookup_current(node.name)
            err = SemanticError(
                f"Redeclaration of variable '{node.name}' in the same scope (first declared at line {prev.location.line}, col {prev.location.column})",
                location=node.location
            )
            self.errors.append(err)
            return

        is_init = False
        if node.init_expr is not None:
            node.init_expr.accept(self)
            init_type = node.init_expr.inferred_type
            if init_type and init_type != node.var_type:
                err = SemanticError(
                    f"Type mismatch in declaration of '{node.name}': cannot initialize variable of type '{node.var_type}' with expression of type '{init_type}'",
                    location=node.init_expr.location
                )
                self.errors.append(err)
                return
            is_init = True

        symbol = Symbol(
            name=node.name,
            type_name=node.var_type,
            scope_id=self.symbol_table.current_scope.scope_id,
            location=node.location,
            is_initialized=is_init
        )
        self.symbol_table.define(symbol)
        node.symbol = symbol
        if is_init:
            self.initialized.add(symbol.storage_name)

    def visit_assign(self, node: AssignStmt) -> None:
        symbol = self.symbol_table.lookup(node.name)
        if not symbol:
            err = SemanticError(
                f"Use of undeclared variable '{node.name}' in assignment",
                location=node.location
            )
            self.errors.append(err)
            return

        node.symbol = symbol

        node.expr.accept(self)
        expr_type = node.expr.inferred_type

        if expr_type and expr_type != symbol.type_name:
            err = SemanticError(
                f"Type mismatch: cannot assign expression of type '{expr_type}' to variable '{node.name}' of type '{symbol.type_name}'",
                location=node.expr.location
            )
            self.errors.append(err)
            return

        symbol.is_initialized = True
        self.initialized.add(symbol.storage_name)

    def visit_block(self, node: BlockStmt) -> None:
        self.symbol_table.enter_scope()
        try:
            for stmt in node.statements:
                stmt.accept(self)
        finally:
            # Names declared in a block do not remain definitely initialized
            # after the block has ended.
            local_names = {
                symbol.storage_name
                for symbol in self.symbol_table.current_scope.symbols.values()
            }
            self.initialized.difference_update(local_names)
            self.symbol_table.exit_scope()

    def visit_if(self, node: IfStmt) -> None:
        node.cond.accept(self)
        if node.cond.inferred_type and node.cond.inferred_type != "bool":
            err = SemanticError(
                f"Condition in 'if' statement must evaluate to 'bool', found '{node.cond.inferred_type}'",
                location=node.cond.location
            )
            self.errors.append(err)

        before_if = set(self.initialized)

        node.then_branch.accept(self)
        after_then = set(self.initialized)

        self.initialized = before_if
        if node.else_branch:
            node.else_branch.accept(self)
            after_else = set(self.initialized)
            self.initialized = after_then & after_else
        else:
            # The then branch may not execute, so only names initialized before
            # the if are definitely initialized afterwards.
            self.initialized = before_if & after_then

    def visit_while(self, node: WhileStmt) -> None:
        node.cond.accept(self)
        if node.cond.inferred_type and node.cond.inferred_type != "bool":
            err = SemanticError(
                f"Condition in 'while' statement must evaluate to 'bool', found '{node.cond.inferred_type}'",
                location=node.cond.location
            )
            self.errors.append(err)

        before_loop = set(self.initialized)
        node.body.accept(self)
        # A while body may execute zero times; assignments made only in the
        # body cannot be considered definitely initialized after the loop.
        self.initialized = before_loop

    def visit_print(self, node: PrintStmt) -> None:
        node.expr.accept(self)

    def visit_binary(self, node: BinaryExpr) -> None:
        node.left.accept(self)
        node.right.accept(self)

        left_type = node.left.inferred_type
        right_type = node.right.inferred_type

        if not left_type or not right_type:
            return

        op = node.op
        # 1. Arithmetic operators: + - * /
        if op in ("+", "-", "*", "/"):
            if left_type != "int" or right_type != "int":
                err = SemanticError(
                    f"Operator '{op}' requires 'int' operands, got '{left_type}' and '{right_type}'",
                    location=node.location
                )
                self.errors.append(err)
                return
            node.inferred_type = "int"

        # 2. Relational comparison: < <= > >=
        elif op in ("<", "<=", ">", ">="):
            if left_type != "int" or right_type != "int":
                err = SemanticError(
                    f"Relational operator '{op}' requires 'int' operands, got '{left_type}' and '{right_type}'",
                    location=node.location
                )
                self.errors.append(err)
                return
            node.inferred_type = "bool"

        # 3. Equality comparison: == !=
        elif op in ("==", "!="):
            if left_type != right_type:
                err = SemanticError(
                    f"Equality operator '{op}' requires operands of the same type, got '{left_type}' and '{right_type}'",
                    location=node.location
                )
                self.errors.append(err)
                return
            node.inferred_type = "bool"

        # 4. Logical operators: && ||
        elif op in ("&&", "||"):
            if left_type != "bool" or right_type != "bool":
                err = SemanticError(
                    f"Logical operator '{op}' requires 'bool' operands, got '{left_type}' and '{right_type}'",
                    location=node.location
                )
                self.errors.append(err)
                return
            node.inferred_type = "bool"

    def visit_unary(self, node: UnaryExpr) -> None:
        node.operand.accept(self)
        op_type = node.operand.inferred_type
        if not op_type:
            return

        if node.op == "-":
            if op_type != "int":
                err = SemanticError(f"Unary operator '-' requires 'int' operand, got '{op_type}'", location=node.location)
                self.errors.append(err)
                return
            node.inferred_type = "int"
        elif node.op == "!":
            if op_type != "bool":
                err = SemanticError(f"Logical not '!' requires 'bool' operand, got '{op_type}'", location=node.location)
                self.errors.append(err)
                return
            node.inferred_type = "bool"

    def visit_var(self, node: VarExpr) -> None:
        symbol = self.symbol_table.lookup(node.name)
        if not symbol:
            err = SemanticError(f"Use of undeclared variable '{node.name}'", location=node.location)
            self.errors.append(err)
            return
        if symbol.storage_name not in self.initialized:
            err = SemanticError(
                f"Variable '{node.name}' may be used before initialization",
                location=node.location,
            )
            self.errors.append(err)
            return
        node.symbol = symbol
        node.inferred_type = symbol.type_name

    def visit_int_literal(self, node: IntLiteralExpr) -> None:
        node.inferred_type = "int"

    def visit_bool_literal(self, node: BoolLiteralExpr) -> None:
        node.inferred_type = "bool"
