"""寄存器分配视图渲染层：变量干扰图、Kempe 图着色虚拟寄存器映射表与 Pass 贡献。"""

from __future__ import annotations

import html as html_lib

import streamlit as st

from src.pipeline.models import PipelineResult, Stage
from visualizer.adapters.regalloc import extract_reg_alloc_view
from visualizer.components import render_register_legend, show_blocked


def show_interference_and_regalloc(
    outputs: PipelineResult, source_code: str, filename: str, category: str
) -> None:
    """渲染变量干扰图、Kempe 图着色虚拟寄存器映射表与各优化 Pass 贡献明细。"""
    reg_view = extract_reg_alloc_view(outputs)
    if reg_view is None:
        show_blocked(Stage.OPTIMIZER, outputs.failure, source_code, filename)
        return

    num_vars = len(reg_view.nodes)
    num_edges = len(reg_view.edges)
    num_regs = len(set(reg_view.reg_map.values())) if reg_view.reg_map else 0
    mode_tag = (
        "预览着色方案（当前未开启 -O）"
        if reg_view.is_preview_allocation
        else f"Kempe 图着色已生效：{num_vars} 虚拟变量 → {num_regs} 虚拟寄存器"
    )

    st.markdown(
        '<div class="theory-card">'
        '<div class="theory-header">'
        '<span class="theory-title">活跃区间冲突建模 · 干扰图与 Kempe 图着色寄存器分配</span>'
        f'<span class="theory-meta">{html_lib.escape(mode_tag)} · 冲突边 {num_edges} 条</span>'
        "</div>"
        '<div class="equation-grid">'
        '<div class="equation-box">'
        '<div class="equation-label">哪些变量之间需要连边？</div>'
        '<div class="equation-expr">同属一条指令的 IN 或同属 OUT 的不同变量互相冲突。'
        "写入的变量也与 OUT 中的其他变量冲突。</div>"
        "</div>"
        '<div class="equation-box">'
        '<div class="equation-label">Kempe 着色复用准则（不相邻节点可以共享同一颜色）</div>'
        '<div class="equation-expr">(u, v) ∉ E ⇒ Color(u) 可等于 Color(v) = R_k</div>'
        "</div>"
        "</div>"
        "</div>",
        unsafe_allow_html=True,
    )

    col_graph, col_detail = st.columns([1.15, 0.85])
    with col_graph:
        st.caption("彩色节点变量干扰图（相同颜色表示分时复用同一虚拟寄存器）")
        st.graphviz_chart(reg_view.interference_dot, width="stretch")
        with st.expander("查看干扰图 DOT 源码"):
            st.code(reg_view.interference_dot, language="dot", line_numbers=True)

    with col_detail:
        st.caption("虚拟寄存器分时复用分组（活性区间互不相交的变量共享寄存器）")
        if reg_view.reg_map:
            render_register_legend(reg_view.reg_map)
        else:
            st.info("当前程序没有需要分配寄存器的虚拟变量。")

        if reg_view.simplify_stack:
            stack_str = " → ".join(reg_view.simplify_stack)
            pop_str = " → ".join(reversed(reg_view.simplify_stack))
            st.caption("Kempe 启发式化简与贪心着色顺序")
            st.code(
                f"化简压栈次序: {stack_str}\n弹栈着色次序: {pop_str}",
                language="text",
            )

    if reg_view.allocation_table_rows:
        st.caption("虚拟变量冲突度数与虚拟寄存器着色映射表")
        st.dataframe(reg_view.allocation_table_rows, width="stretch", hide_index=True)

    if reg_view.pass_table_rows:
        st.caption("多阶段优化流水线各 Pass 逐步贡献明细")
        st.dataframe(reg_view.pass_table_rows, width="stretch", hide_index=True)
