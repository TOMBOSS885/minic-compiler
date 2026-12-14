"""前端三阶段数据适配层：词法流、抽象语法树与静态作用域符号表。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from src.common.token import TokenType
from src.parser.ast_printer import ASTPrinter
from src.pipeline.models import PipelineResult
from visualizer.adapters.common import count_ast_nodes

_LITERAL_TOKEN_TYPES = (
    TokenType.INT_CONST,
    TokenType.BOOL_CONST,
    TokenType.KEYWORD_TRUE,
    TokenType.KEYWORD_FALSE,
)


@dataclass
class TokenView:
    """词法分析阶段的只读展示数据模型。"""

    total_count: int = 0
    keyword_count: int = 0
    identifier_count: int = 0
    literal_count: int = 0
    rows: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class ASTView:
    """语法分析阶段的多维抽象语法树展示数据模型。"""

    node_count: int = 0
    tree_depth: int = 0
    top_stmt_count: int = 0
    dot_source: str = ""
    text_tree: str = ""
    ast_dict: dict[str, Any] = field(default_factory=dict)


@dataclass
class SymbolTableView:
    """语义分析阶段的静态作用域符号表展示数据模型。"""

    scope_count: int = 0
    symbol_count: int = 0
    rows: list[dict[str, Any]] = field(default_factory=list)


def extract_token_view(outputs: PipelineResult) -> TokenView | None:
    """提取词法分析 Token 统计及表格行数据。"""
    if outputs.tokens is None:
        return None
    tokens = outputs.tokens
    return TokenView(
        total_count=len(tokens),
        keyword_count=sum(1 for t in tokens if t.type.name.startswith("KEYWORD_")),
        identifier_count=sum(1 for t in tokens if t.type == TokenType.IDENTIFIER),
        literal_count=sum(1 for t in tokens if t.type in _LITERAL_TOKEN_TYPES),
        rows=[
            {
                "行": token.location.line,
                "列": token.location.column,
                "类型": token.type.name,
                "值": str(token.value),
            }
            for token in tokens
        ],
    )


def extract_ast_view(outputs: PipelineResult) -> ASTView | None:
    """提取抽象语法树的统计指标与图形/文本/JSON 多维表示。"""
    if outputs.ast is None:
        return None
    node_count, tree_depth = count_ast_nodes(outputs.ast)
    # 深树的缩进文本会按深度平方增长，浏览器也难以展开这种图形。
    if tree_depth > 256:
        return ASTView(node_count, tree_depth, len(outputs.ast.statements))
    return ASTView(
        node_count=node_count,
        tree_depth=tree_depth,
        top_stmt_count=len(outputs.ast.statements),
        dot_source=ASTPrinter.to_dot(outputs.ast),
        text_tree=ASTPrinter.to_text_tree(outputs.ast),
        ast_dict=outputs.ast.to_dict(),
    )


def extract_symbol_table_view(outputs: PipelineResult) -> SymbolTableView | None:
    """提取静态作用域层次与符号表展示行数据。"""
    if outputs.symbol_table is None:
        return None
    rows: list[dict[str, Any]] = []
    for scope in outputs.symbol_table.all_scopes:
        for symbol in scope.symbols.values():
            rows.append(
                {
                    "作用域": symbol.scope_id,
                    "名称": symbol.name,
                    "内部存储名": symbol.storage_name,
                    "类型": symbol.type_name,
                    "已初始化": symbol.is_initialized,
                    "声明位置": str(symbol.location),
                }
            )
    return SymbolTableView(
        scope_count=len(outputs.symbol_table.all_scopes),
        symbol_count=len(rows),
        rows=rows,
    )
