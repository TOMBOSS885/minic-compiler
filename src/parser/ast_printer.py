"""AST 展示与序列化：输出文本树、JSON 和自上而下的 Graphviz 图形树。"""

import json
from typing import List, Sequence

from src.common.ast_nodes import (
    AssignStmt,
    ASTNode,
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


class ASTPrinter:
    @staticmethod
    def to_json(node: ASTNode) -> str:
        """将 AST 导出为带缩进的 JSON 文本。"""
        tree = node.to_dict()
        try:
            return json.dumps(tree, indent=2, ensure_ascii=False)
        except RecursionError:
            # 深树沿用相同字段，改用显式栈写紧凑 JSON，字符串转义仍交给标准库。
            pieces: List[str] = []
            pending: list[tuple[str, object] | str] = [("", tree)]
            while pending:
                event = pending.pop()
                if isinstance(event, str):
                    pieces.append(event)
                    continue
                prefix, item = event
                pieces.append(prefix)
                if isinstance(item, dict):
                    pieces.append("{")
                    pending.append("}")
                    for index, (key, value) in reversed(list(enumerate(item.items()))):
                        pending.append((("," if index else "") + json.dumps(key) + ":", value))
                elif isinstance(item, list):
                    pieces.append("[")
                    pending.append("]")
                    for index, value in reversed(list(enumerate(item))):
                        pending.append(("," if index else "", value))
                else:
                    pieces.append(json.dumps(item, ensure_ascii=False))
            return "".join(pieces)

    @staticmethod
    def to_text_tree(node: ASTNode) -> str:
        """使用树枝连接符和缩进显示 AST 的父子结构。"""
        lines = [ASTPrinter._node_summary(node)]
        pending = [(node, "", True)]
        while pending:
            current, prefix, is_last = pending.pop()
            branch = "└── " if is_last else "├── "
            if current is not node:
                lines.append(f"{prefix}{branch}{ASTPrinter._node_summary(current)}")
                prefix += "    " if is_last else "│   "
            children = ASTPrinter._get_children(current)
            for i in reversed(range(len(children))):
                pending.append((children[i], prefix, i == len(children) - 1))

        return "\n".join(lines)

    @staticmethod
    def to_dot(node: ASTNode) -> str:
        """将 AST 导出为自上而下的 Graphviz 图形树。"""
        lines = [
            "digraph AST {",
            "    graph [rankdir=TB, nodesep=0.35, ranksep=0.55];",
            '    node [shape=box, style="rounded,filled", fillcolor="#EEF5FF", '
            'fontname="Microsoft YaHei", fontsize=10];',
            '    edge [color="#6B7280", arrowsize=0.7];',
        ]
        next_id = 0

        def escape_label(label: str) -> str:
            return label.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")

        # 退出子树时再写父子边，保持原导出文件的顺序。
        pending: list[tuple[ASTNode, str] | str] = [(node, "")]
        while pending:
            event = pending.pop()
            if isinstance(event, str):
                lines.append(event)
                continue
            current, parent = event
            node_id = f"n{next_id}"
            next_id += 1
            label = escape_label(ASTPrinter._node_summary(current))
            lines.append(f'    {node_id} [label="{label}"];')

            if parent:
                pending.append(f"    {parent} -> {node_id};")
            for child in reversed(ASTPrinter._get_children(current)):
                pending.append((child, node_id))
        lines.append("}")
        return "\n".join(lines)

    @staticmethod
    def _node_summary(node: ASTNode) -> str:
        if isinstance(node, Program):
            return f"Program ({len(node.statements)} stmts)"
        elif isinstance(node, VarDeclStmt):
            init_info = " [with init]" if node.init_expr else ""
            return f"VarDecl: {node.var_type} {node.name}{init_info} (line {node.location.line})"
        elif isinstance(node, AssignStmt):
            return f"Assign: {node.name} = ... (line {node.location.line})"
        elif isinstance(node, BlockStmt):
            return f"Block ({len(node.statements)} stmts)"
        elif isinstance(node, IfStmt):
            has_else = " [with else]" if node.else_branch else ""
            return f"IfStmt{has_else} (line {node.location.line})"
        elif isinstance(node, WhileStmt):
            return f"WhileStmt (line {node.location.line})"
        elif isinstance(node, PrintStmt):
            return f"PrintStmt (line {node.location.line})"
        elif isinstance(node, BinaryExpr):
            type_info = f" -> {node.inferred_type}" if node.inferred_type else ""
            return f"BinaryExpr ('{node.op}'){type_info}"
        elif isinstance(node, UnaryExpr):
            type_info = f" -> {node.inferred_type}" if node.inferred_type else ""
            return f"UnaryExpr ('{node.op}'){type_info}"
        elif isinstance(node, VarExpr):
            type_info = f" -> {node.inferred_type}" if node.inferred_type else ""
            return f"Var: {node.name}{type_info}"
        elif isinstance(node, IntLiteralExpr):
            return f"IntLiteral: {node.value}"
        elif isinstance(node, BoolLiteralExpr):
            return f"BoolLiteral: {str(node.value).lower()}"
        return f"{node.__class__.__name__}"

    @staticmethod
    def _get_children(node: ASTNode) -> Sequence[ASTNode]:
        if isinstance(node, Program):
            return node.statements
        elif isinstance(node, VarDeclStmt):
            return [node.init_expr] if node.init_expr else []
        elif isinstance(node, AssignStmt):
            return [node.expr]
        elif isinstance(node, BlockStmt):
            return node.statements
        elif isinstance(node, IfStmt):
            res = [node.cond, node.then_branch]
            if node.else_branch:
                res.append(node.else_branch)
            return res
        elif isinstance(node, WhileStmt):
            return [node.cond, node.body]
        elif isinstance(node, PrintStmt):
            return [node.expr]
        elif isinstance(node, BinaryExpr):
            return [node.left, node.right]
        elif isinstance(node, UnaryExpr):
            return [node.operand]
        return []
