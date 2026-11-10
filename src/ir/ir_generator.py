"""
Intermediate Code Generator: transforms AST into Three-Address Code (TAC).
Strictly adheres to the unified TAC instruction specification:
  x = n
  x = y ⊕ z
  x = θ y
  x = y
  Cjmp (x, L1, L2)
  Jmp L
  Label L
  print x
"""

from typing import List
from src.common.ast_nodes import (
    ASTVisitor, Program, VarDeclStmt, AssignStmt, BlockStmt,
    IfStmt, WhileStmt, PrintStmt, BinaryExpr, UnaryExpr,
    VarExpr, IntLiteralExpr, BoolLiteralExpr
)
from src.common.tac import TACInstruction, TACOp, TACProgram


class IRGenerator(ASTVisitor):
    def __init__(self):
        self.instructions: List[TACInstruction] = []
        self.temp_count = 0
        self.label_count = 0

    def new_temp(self) -> str:
        name = f"t{self.temp_count}"
        self.temp_count += 1
        return name

    def new_label(self) -> str:
        name = f"L{self.label_count}"
        self.label_count += 1
        return name

    def emit(self, instr: TACInstruction) -> None:
        self.instructions.append(instr)

    @staticmethod
    def _storage_name(node: object, fallback: str) -> str:
        """Use semantic symbol resolution when available, with a safe fallback."""
        symbol = getattr(node, "symbol", None)
        return symbol.storage_name if symbol is not None else fallback

    def generate(self, ast: Program) -> TACProgram:
        # Keep generation deterministic when the same generator is reused.
        self.instructions.clear()
        self.temp_count = 0
        self.label_count = 0
        self.visit_program(ast)
        # Return a snapshot; a later reuse of this generator must not mutate
        # an already returned TAC program when its internal list is reset.
        return TACProgram(list(self.instructions))

    # ---------------- Visitor Implementation ----------------
    def visit_program(self, node: Program) -> None:
        for stmt in node.statements:
            stmt.accept(self)

    def visit_var_decl(self, node: VarDeclStmt) -> None:
        target = self._storage_name(node, node.name)
        if node.init_expr is not None:
            expr_res = node.init_expr.accept(self)
            # If literal, emit x = n
            if isinstance(node.init_expr, (IntLiteralExpr, BoolLiteralExpr)):
                self.emit(TACInstruction(
                    op=TACOp.ASSIGN_CONST,
                    result=target,
                    arg1=expr_res
                ))
            else:
                self.emit(TACInstruction(
                    op=TACOp.ASSIGN_VAR,
                    result=target,
                    arg1=expr_res
                ))

    def visit_assign(self, node: AssignStmt) -> None:
        target = self._storage_name(node, node.name)
        expr_res = node.expr.accept(self)
        if isinstance(node.expr, (IntLiteralExpr, BoolLiteralExpr)):
            self.emit(TACInstruction(
                op=TACOp.ASSIGN_CONST,
                result=target,
                arg1=expr_res
            ))
        else:
            self.emit(TACInstruction(
                op=TACOp.ASSIGN_VAR,
                result=target,
                arg1=expr_res
            ))

    def visit_block(self, node: BlockStmt) -> None:
        for stmt in node.statements:
            stmt.accept(self)

    def visit_if(self, node: IfStmt) -> None:
        cond_res = node.cond.accept(self)
        label_then = self.new_label()
        label_end = self.new_label()

        if node.else_branch:
            label_else = self.new_label()
            self.emit(TACInstruction(
                op=TACOp.CJMP,
                result=cond_res,
                label_true=label_then,
                label_false=label_else
            ))
            self.emit(TACInstruction(op=TACOp.LABEL, arg1=label_then))
            node.then_branch.accept(self)
            self.emit(TACInstruction(op=TACOp.JMP, arg1=label_end))

            self.emit(TACInstruction(op=TACOp.LABEL, arg1=label_else))
            node.else_branch.accept(self)
            self.emit(TACInstruction(op=TACOp.LABEL, arg1=label_end))
        else:
            self.emit(TACInstruction(
                op=TACOp.CJMP,
                result=cond_res,
                label_true=label_then,
                label_false=label_end
            ))
            self.emit(TACInstruction(op=TACOp.LABEL, arg1=label_then))
            node.then_branch.accept(self)
            self.emit(TACInstruction(op=TACOp.LABEL, arg1=label_end))

    def visit_while(self, node: WhileStmt) -> None:
        label_start = self.new_label()
        label_body = self.new_label()
        label_exit = self.new_label()

        self.emit(TACInstruction(op=TACOp.LABEL, arg1=label_start))
        cond_res = node.cond.accept(self)
        self.emit(TACInstruction(
            op=TACOp.CJMP,
            result=cond_res,
            label_true=label_body,
            label_false=label_exit
        ))
        self.emit(TACInstruction(op=TACOp.LABEL, arg1=label_body))
        node.body.accept(self)
        self.emit(TACInstruction(op=TACOp.JMP, arg1=label_start))
        self.emit(TACInstruction(op=TACOp.LABEL, arg1=label_exit))

    def visit_print(self, node: PrintStmt) -> None:
        expr_res = node.expr.accept(self)
        self.emit(TACInstruction(op=TACOp.PRINT, arg1=expr_res))

    def visit_binary(self, node: BinaryExpr) -> str:
        left_res = node.left.accept(self)
        right_res = node.right.accept(self)
        temp = self.new_temp()
        self.emit(TACInstruction(
            op=TACOp.BINARY,
            result=temp,
            arg1=left_res,
            arg2=right_res,
            operator=node.op
        ))
        return temp

    def visit_unary(self, node: UnaryExpr) -> str:
        operand_res = node.operand.accept(self)
        temp = self.new_temp()
        self.emit(TACInstruction(
            op=TACOp.UNARY,
            result=temp,
            arg1=operand_res,
            operator=node.op
        ))
        return temp

    def visit_var(self, node: VarExpr) -> str:
        return self._storage_name(node, node.name)

    def visit_int_literal(self, node: IntLiteralExpr) -> int:
        return node.value

    def visit_bool_literal(self, node: BoolLiteralExpr) -> int:
        # In TAC constants, represent boolean true as 1, false as 0
        return 1 if node.value else 0
