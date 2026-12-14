"""中间代码生成器：独立遍历 AST，生成表达式临时量、赋值、Label、Cjmp、Jmp 和 print 指令。

逻辑运算 && 与 || 按短路求值翻译为条件跳转，其余二元运算翻译为 x = y op z。
"""

from typing import List

from src.common.ast_nodes import (
    AssignStmt,
    ASTVisitor,
    BinaryExpr,
    BlockStmt,
    BoolLiteralExpr,
    Expr,
    IfStmt,
    IntLiteralExpr,
    PrintStmt,
    Program,
    UnaryExpr,
    VarDeclStmt,
    VarExpr,
    WhileStmt,
)
from src.common.tac import Operand, TACInstruction, TACOp, TACProgram


class IRGenerator(ASTVisitor):
    def __init__(self) -> None:
        self.instructions: List[TACInstruction] = []
        self.temp_count = 0
        self.label_count = 0

    def new_temp(self) -> str:
        # 源码标识符不能含 $，因此临时量不会覆盖用户声明的 t0、t1 等名称。
        name = f"$t{self.temp_count}"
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
        if node.init_expr is not None:
            self._emit_assignment(self._storage_name(node, node.name), node.init_expr)

    def visit_assign(self, node: AssignStmt) -> None:
        self._emit_assignment(self._storage_name(node, node.name), node.expr)

    def _emit_assignment(self, target: str, expression: Expr) -> None:
        """声明初始化与普通赋值使用相同的指令选择规则。"""
        operand = expression.accept(self)
        op = TACOp.ASSIGN_CONST if isinstance(operand, int) else TACOp.ASSIGN_VAR
        self.emit(TACInstruction(op, location=expression.location, result=target, arg1=operand))

    def visit_block(self, node: BlockStmt) -> None:
        for stmt in node.statements:
            stmt.accept(self)

    def visit_if(self, node: IfStmt) -> None:
        cond_res = node.cond.accept(self)
        label_then = self.new_label()
        label_end = self.new_label()

        if node.else_branch:
            label_else = self.new_label()
            self.emit(
                TACInstruction(
                    location=node.location,
                    op=TACOp.CJMP,
                    result=cond_res,
                    label_true=label_then,
                    label_false=label_else,
                )
            )
            self.emit(TACInstruction(location=node.location, op=TACOp.LABEL, arg1=label_then))
            node.then_branch.accept(self)
            self.emit(TACInstruction(location=node.location, op=TACOp.JMP, arg1=label_end))

            self.emit(TACInstruction(location=node.location, op=TACOp.LABEL, arg1=label_else))
            node.else_branch.accept(self)
            self.emit(TACInstruction(location=node.location, op=TACOp.LABEL, arg1=label_end))
        else:
            self.emit(
                TACInstruction(
                    location=node.location,
                    op=TACOp.CJMP,
                    result=cond_res,
                    label_true=label_then,
                    label_false=label_end,
                )
            )
            self.emit(TACInstruction(location=node.location, op=TACOp.LABEL, arg1=label_then))
            node.then_branch.accept(self)
            self.emit(TACInstruction(location=node.location, op=TACOp.LABEL, arg1=label_end))

    def visit_while(self, node: WhileStmt) -> None:
        label_start = self.new_label()
        label_body = self.new_label()
        label_exit = self.new_label()

        self.emit(TACInstruction(location=node.location, op=TACOp.LABEL, arg1=label_start))
        cond_res = node.cond.accept(self)
        self.emit(
            TACInstruction(
                location=node.location,
                op=TACOp.CJMP,
                result=cond_res,
                label_true=label_body,
                label_false=label_exit,
            )
        )
        self.emit(TACInstruction(location=node.location, op=TACOp.LABEL, arg1=label_body))
        node.body.accept(self)
        self.emit(TACInstruction(location=node.location, op=TACOp.JMP, arg1=label_start))
        self.emit(TACInstruction(location=node.location, op=TACOp.LABEL, arg1=label_exit))

    def visit_print(self, node: PrintStmt) -> None:
        expr_res = node.expr.accept(self)
        self.emit(TACInstruction(location=node.location, op=TACOp.PRINT, arg1=expr_res))

    def visit_binary(self, node: BinaryExpr) -> str:
        if node.op in ("&&", "||"):
            return self._emit_short_circuit(node)
        chain = node.left_chain()
        left_res: Operand = chain[0].left.accept(self)
        for part in chain:
            right_res = part.right.accept(self)
            temp = self.new_temp()
            self.emit(
                TACInstruction(
                    location=part.location,
                    op=TACOp.BINARY,
                    result=temp,
                    arg1=left_res,
                    arg2=right_res,
                    operator=part.op,
                )
            )
            left_res = temp
        return temp

    def _emit_short_circuit(self, node: BinaryExpr) -> str:
        """按 C 语义短路翻译 && 与 ||：左操作数已能决定结果时不再计算右操作数。

        a && b 翻译为：
            t = a
            Cjmp (t, L_rhs, L_end)    // a 为假时结果已确定为假
            Label L_rhs
            t = b
            Label L_end
        a || b 仅交换 Cjmp 的两个目标：a 为真时直接跳到 L_end。
        这样 (x != 0) && (10 / x > 1) 在 x 为 0 时不会执行除法。
        """
        result = self.new_temp()
        self._emit_assignment(result, node.left)
        label_rhs = self.new_label()
        label_end = self.new_label()
        if node.op == "&&":
            true_target, false_target = label_rhs, label_end
        else:
            true_target, false_target = label_end, label_rhs
        self.emit(
            TACInstruction(
                location=node.location,
                op=TACOp.CJMP,
                result=result,
                label_true=true_target,
                label_false=false_target,
            )
        )
        self.emit(TACInstruction(location=node.location, op=TACOp.LABEL, arg1=label_rhs))
        self._emit_assignment(result, node.right)
        self.emit(TACInstruction(location=node.location, op=TACOp.LABEL, arg1=label_end))
        return result

    def visit_unary(self, node: UnaryExpr) -> str:
        operand_res = node.operand.accept(self)
        temp = self.new_temp()
        self.emit(
            TACInstruction(
                location=node.location,
                op=TACOp.UNARY,
                result=temp,
                arg1=operand_res,
                operator=node.op,
            )
        )
        return temp

    def visit_var(self, node: VarExpr) -> str:
        return self._storage_name(node, node.name)

    def visit_int_literal(self, node: IntLiteralExpr) -> int:
        return node.value

    def visit_bool_literal(self, node: BoolLiteralExpr) -> int:
        # TAC 中布尔真值表示为 1，假值表示为 0
        return 1 if node.value else 0
