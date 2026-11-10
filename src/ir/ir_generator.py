"""中间代码生成器：独立遍历 AST，生成表达式临时量、赋值、Label、Cjmp、Jmp 和 print 指令。"""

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
        """优先使用语义分析解析出的符号存储名，独立调用时退回源码名称。"""
        symbol = getattr(node, "symbol", None)
        return symbol.storage_name if symbol is not None else fallback

    def generate(self, ast: Program) -> TACProgram:
        # 重置计数器，使生成器重复调用时仍产生确定结果。
        self.instructions.clear()
        self.temp_count = 0
        self.label_count = 0
        self.visit_program(ast)
        # 返回独立列表快照，避免生成器复用时清空已返回的 TAC。
        return TACProgram(list(self.instructions))

    # AST 访问者实现
    def visit_program(self, node: Program) -> None:
        for stmt in node.statements:
            stmt.accept(self)

    def visit_var_decl(self, node: VarDeclStmt) -> None:
        target = self._storage_name(node, node.name)
        if node.init_expr is not None:
            expr_res = node.init_expr.accept(self)
            # 字面量直接生成常量赋值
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
        # TAC 中布尔真值表示为 1，假值表示为 0
        return 1 if node.value else 0
