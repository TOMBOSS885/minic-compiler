"""前端三阶段视图渲染层：词法流、抽象语法树与静态作用域符号表。"""

from __future__ import annotations

import streamlit as st

from src.pipeline.models import PipelineResult, Stage
from visualizer.adapters.frontend import (
    extract_ast_view,
    extract_symbol_table_view,
    extract_token_view,
)
from visualizer.components import show_blocked
from visualizer.views._shared import render_strip


def show_tokens(outputs: PipelineResult, source_code: str, filename: str, category: str) -> None:
    """展示词法分析生成的 Token 流序列与类别分布（对应第一张数据表）。"""
    token_view = extract_token_view(outputs)
    if token_view is None:
        show_blocked(Stage.LEXER, outputs.failure, source_code, filename)
        return

    render_strip(
        f"<strong>词法单元流</strong> · 共识别 <strong>{token_view.total_count}</strong> 个 Token",
        f"关键字 {token_view.keyword_count} · 标识符 {token_view.identifier_count} · "
        f"字面量 {token_view.literal_count}",
    )
    st.dataframe(token_view.rows, width="stretch", hide_index=True, height=400)


def show_ast(outputs: PipelineResult, source_code: str, filename: str, category: str) -> None:
    """支持图形化语法树、结构化文本树与 JSON 抽象语法树多维切换查看。"""
    ast_view = extract_ast_view(outputs)
    if ast_view is None:
        show_blocked(Stage.PARSER, outputs.failure, source_code, filename)
        return

    render_strip(
        f"<strong>抽象语法树 (AST)</strong> · 总节点 <strong>{ast_view.node_count}</strong> 个",
        f"顶层语句 {ast_view.top_stmt_count} 条 · 最大深度 {ast_view.tree_depth} 层",
    )
    if not ast_view.dot_source:
        st.info("语法树过深，仅显示统计。可在其他标签页查看编译结果和执行输出。")
        return
    tab_graph, tab_text, tab_json, tab_dot = st.tabs(
        ["Graphviz 图形树", "结构化文本树", "JSON 语法树", "DOT 源码"]
    )
    with tab_graph:
        st.graphviz_chart(ast_view.dot_source, width="stretch")
    with tab_text:
        st.code(ast_view.text_tree, language="text")
    with tab_json:
        st.json(ast_view.ast_dict)
    with tab_dot:
        st.code(ast_view.dot_source, language="dot", line_numbers=True)


def show_symbols(outputs: PipelineResult, source_code: str, filename: str, category: str) -> None:
    """展示词法作用域层次与符号表条目（严格对应第二张数据表契约）。"""
    sym_view = extract_symbol_table_view(outputs)
    if sym_view is None:
        show_blocked(Stage.SEMANTIC, outputs.failure, source_code, filename)
        return

    render_strip(
        f"<strong>静态作用域符号表</strong> · 共 <strong>{sym_view.scope_count}</strong> 个作用域",
        f"登记符号 {sym_view.symbol_count} 个 · 内部存储名自动隔离同名遮蔽变量",
    )
    if sym_view.rows:
        st.dataframe(
            sym_view.rows,
            width="stretch",
            hide_index=True,
            height=360,
            column_config={
                "已初始化": st.column_config.CheckboxColumn("已初始化"),
            },
        )
    else:
        st.info("当前程序没有变量声明，符号表为空。")
