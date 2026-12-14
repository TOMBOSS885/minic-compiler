"""独立语义分析：访问 AST，管理作用域、符号解析、类型和确定性初始化状态。"""

from typing import List

from src.common.arithmetic import eval_binary_op, eval_unary_op
from src.common.ast_nodes import (
    AssignStmt,
    ASTVisitor,
    BinaryExpr,
    BlockStmt,
    BoolLiteralExpr,
    IfStmt,
    IntLiteralExpr,
    PrintStmt,
    Program,
    UnaryExpr,
    VarDeclStmt,
    VarExpr,
    WhileStmt,
)
from src.common.errors import SemanticError
from src.common.symbol import Symbol, SymbolTable


def constant(node: object) -> int | None:
    """只推导纯常量及短路结果，变量保持未知。"""
    if isinstance(node, (BoolLiteralExpr, IntLiteralExpr)):
        return int(node.value)
    if isinstance(node, UnaryExpr):
        value = constant(node.operand)
        return None if value is None else eval_unary_op(node.op, value)
    if isinstance(node, BinaryExpr):
        chain = node.left_chain()
        value = constant(chain[0].left)
        for part in chain:
            right = constant(part.right)
            if part.op == "&&" and 0 in (value, right):
                value = 0
            elif part.op == "||" and 1 in (value, right):
                value = 1
            elif value is not None and right is not None:
                value = eval_binary_op(part.op, value, right)
            else:
                value = None
        return value
    return None


class SemanticAnalyzer(ASTVisitor):
    def __init__(self) -> None:
        self.symbol_table = SymbolTable()
        self.errors: List[SemanticError] = []
        self.initialized: set[str] = set()
        self.reachable = True

    def analyze(self, ast: Program) -> SymbolTable:
        """重新初始化分析状态，检查整棵 AST，并报告首个语义错误。"""
        # 每次分析重建作用域和诊断状态，避免复用实例时残留上一程序的信息。
        self.symbol_table = SymbolTable()
        self.errors = []
        self.initialized = set()
        self.reachable = True
        self.visit_program(ast)
        self._snapshot()
        if self.errors:
            raise self.errors[0]
        return self.symbol_table

    def _snapshot(self) -> None:
        """离开作用域时把汇合后的事实写入展示用符号表。"""
        for item in self.symbol_table.current_scope.symbols.values():
            item.is_initialized = item.storage_name in self.initialized

    def visit_program(self, node: Program) -> None:
        for stmt in node.statements:
            stmt.accept(self)

    def visit_var_decl(self, node: VarDeclStmt) -> None:
        # 检查声明类型
        if node.var_type not in ("int", "bool"):
            err = SemanticError(f"Unknown type '{node.var_type}'", location=node.location)
            self.errors.append(err)
            return

        # 检查同一作用域的重复声明
        prev = self.symbol_table.current_scope.lookup_current(node.name)
        if prev is not None:
            err = SemanticError(
                f"Redeclaration of variable '{node.name}' in the same scope (first declared at line {prev.location.line}, col {prev.location.column})",
                location=node.location,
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
                    location=node.init_expr.location,
                )
                self.errors.append(err)
                return
            is_init = True

        symbol = Symbol(
            name=node.name,
            type_name=node.var_type,
            scope_id=self.symbol_table.current_scope.scope_id,
            location=node.location,
            is_initialized=is_init,
        )
        self.symbol_table.define(symbol)
        node.symbol = symbol
        if is_init:
            self.initialized.add(symbol.storage_name)

    def visit_assign(self, node: AssignStmt) -> None:
        symbol = self.symbol_table.lookup(node.name)
        if not symbol:
            err = SemanticError(
                f"Use of undeclared variable '{node.name}' in assignment", location=node.location
            )
            self.errors.append(err)
            return

        node.symbol = symbol

        node.expr.accept(self)
        expr_type = node.expr.inferred_type

        if expr_type and expr_type != symbol.type_name:
            err = SemanticError(
                f"Type mismatch: cannot assign expression of type '{expr_type}' to variable '{node.name}' of type '{symbol.type_name}'",
                location=node.expr.location,
            )
            self.errors.append(err)
            return

        self.initialized.add(symbol.storage_name)

    def visit_block(self, node: BlockStmt) -> None:
        self.symbol_table.enter_scope()
        try:
            for stmt in node.statements:
                stmt.accept(self)
        finally:
            # 退出代码块时移除局部变量的初始化状态，避免作用域泄漏。
            self._snapshot()
            local_names = {
                symbol.storage_name for symbol in self.symbol_table.current_scope.symbols.values()
            }
            self.initialized.difference_update(local_names)
            self.symbol_table.exit_scope()

    def visit_if(self, node: IfStmt) -> None:
        node.cond.accept(self)
        if node.cond.inferred_type and node.cond.inferred_type != "bool":
            err = SemanticError(
                f"Condition in 'if' statement must evaluate to 'bool', found '{node.cond.inferred_type}'",
                location=node.cond.location,
            )
            self.errors.append(err)

        before = self.initialized.copy()
        live = self.reachable
        condition = constant(node.cond)
        exits = []
        for value, branch in ((1, node.then_branch), (0, node.else_branch)):
            self.initialized = before.copy()
            self.reachable = live and condition in (None, value)
            if branch:
                branch.accept(self)
            if self.reachable:
                exits.append(self.initialized)
        self.reachable = bool(exits)
        self.initialized = set.intersection(*exits) if exits else before

    def visit_while(self, node: WhileStmt) -> None:
        node.cond.accept(self)
        if node.cond.inferred_type and node.cond.inferred_type != "bool":
            err = SemanticError(
                f"Condition in 'while' statement must evaluate to 'bool', found '{node.cond.inferred_type}'",
                location=node.cond.location,
            )
            self.errors.append(err)

        before_loop = set(self.initialized)
        live = self.reachable
        condition = constant(node.cond)
        self.reachable = live and condition != 0
        node.body.accept(self)
        self.reachable = live and condition != 1
        # 循环可能执行零次，仅在循环体赋值不能保证循环结束后已初始化。
        self.initialized = before_loop

    def visit_print(self, node: PrintStmt) -> None:
        node.expr.accept(self)

    def visit_binary(self, node: BinaryExpr) -> None:
        chain = node.left_chain()
        chain[0].left.accept(self)
        for part in chain:
            self._check_binary_right(part)

    def _check_binary_right(self, node: BinaryExpr) -> None:
        """左侧已完成类型推断，按短路可达性检查右侧并回填当前节点。"""
        live = self.reachable
        if node.op in ("&&", "||") and constant(node.left) == int(node.op == "||"):
            self.reachable = False
        node.right.accept(self)
        self.reachable = live

        left_type = node.left.inferred_type
        right_type = node.right.inferred_type

        if not left_type or not right_type:
            return

        op = node.op
        # 算术运算：加减乘除
        if op in ("+", "-", "*", "/"):
            if left_type != "int" or right_type != "int":
                err = SemanticError(
                    f"Operator '{op}' requires 'int' operands, got '{left_type}' and '{right_type}'",
                    location=node.location,
                )
                self.errors.append(err)
                return
            node.inferred_type = "int"

        # 关系比较：小于、小于等于、大于、大于等于
        elif op in ("<", "<=", ">", ">="):
            if left_type != "int" or right_type != "int":
                err = SemanticError(
                    f"Relational operator '{op}' requires 'int' operands, got '{left_type}' and '{right_type}'",
                    location=node.location,
                )
                self.errors.append(err)
                return
            node.inferred_type = "bool"

        # 相等性比较：等于和不等于
        elif op in ("==", "!="):
            if left_type != right_type:
                err = SemanticError(
                    f"Equality operator '{op}' requires operands of the same type, got '{left_type}' and '{right_type}'",
                    location=node.location,
                )
                self.errors.append(err)
                return
            node.inferred_type = "bool"

        # 逻辑运算：与和或
        elif op in ("&&", "||"):
            if left_type != "bool" or right_type != "bool":
                err = SemanticError(
                    f"Logical operator '{op}' requires 'bool' operands, got '{left_type}' and '{right_type}'",
                    location=node.location,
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
                err = SemanticError(
                    f"Unary operator '-' requires 'int' operand, got '{op_type}'",
                    location=node.location,
                )
                self.errors.append(err)
                return
            node.inferred_type = "int"
        elif node.op == "!":
            if op_type != "bool":
                err = SemanticError(
                    f"Logical not '!' requires 'bool' operand, got '{op_type}'",
                    location=node.location,
                )
                self.errors.append(err)
                return
            node.inferred_type = "bool"

    def visit_var(self, node: VarExpr) -> None:
        symbol = self.symbol_table.lookup(node.name)
        if not symbol:
            err = SemanticError(f"Use of undeclared variable '{node.name}'", location=node.location)
            self.errors.append(err)
            return
        if self.reachable and symbol.storage_name not in self.initialized:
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
