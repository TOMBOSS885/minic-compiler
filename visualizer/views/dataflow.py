"""中端数据流分析视图渲染层：控制流图对照、到达定义不动点与活跃变量/DCE。"""

from __future__ import annotations

import html as html_lib

import streamlit as st

from src.pipeline.models import PipelineResult, Stage
from visualizer.adapters.dataflow import (
    extract_cfg_view,
    extract_liveness_view,
    extract_reaching_def_view,
)
from visualizer.components import show_blocked
from visualizer.views._shared import render_strip


def show_cfg(outputs: PipelineResult, source_code: str, filename: str, category: str) -> None:
    """展示控制流图（支持优化前后对照）及课堂核心前向/后向数据流不动点迭代实验室。"""
    if outputs.cfg is None:
        show_blocked(Stage.OPTIMIZER, outputs.failure, source_code, filename)
        return

    tab_cfg, tab_reach, tab_live = st.tabs(
        [
            "控制流图 (CFG)",
            "前向：到达定义不动点",
            "后向：活跃变量与死代码消除",
        ]
    )

    with tab_cfg:
        _render_cfg_subview(outputs)
    with tab_reach:
        _render_reaching_subview(outputs)
    with tab_live:
        _render_liveness_subview(outputs)


def _render_cfg_subview(outputs: PipelineResult) -> None:
    """渲染基本块控制流图及优化前后拓扑对比。"""
    cfg_view = extract_cfg_view(outputs)
    if cfg_view is None:
        return

    if cfg_view.has_comparison and cfg_view.raw_dot is not None:
        render_strip(
            f"<strong>基本块控制流图</strong> · 当前 <strong>{cfg_view.block_count}</strong> 个基本块",
            f"已开启 -O 优化（原始 {cfg_view.raw_block_count} 块 → 优化后 {cfg_view.block_count} 块）",
        )
        mode_opt, mode_compare, mode_raw, mode_dot = st.tabs(
            ["优化后活跃 CFG", "优化前后双图对比", "优化前原始 CFG", "CFG DOT 源码"]
        )
        with mode_opt:
            st.graphviz_chart(cfg_view.active_dot, width="stretch")
        with mode_compare:
            col_before, col_after = st.columns(2)
            with col_before:
                st.caption(
                    f"优化前原始 CFG（{cfg_view.raw_block_count} 个基本块 / "
                    f"{cfg_view.raw_instr_count} 条指令）"
                )
                st.graphviz_chart(cfg_view.raw_dot, width="stretch")
            with col_after:
                st.caption(
                    f"优化后活跃 CFG（{cfg_view.block_count} 个基本块 / "
                    f"{cfg_view.active_instr_count} 条指令）"
                )
                st.graphviz_chart(cfg_view.active_dot, width="stretch")
        with mode_raw:
            st.graphviz_chart(cfg_view.raw_dot, width="stretch")
        with mode_dot:
            st.code(cfg_view.active_dot, language="dot", line_numbers=True)
    else:
        render_strip(
            f"<strong>基本块控制流图</strong> · 共 <strong>{cfg_view.block_count}</strong> 个基本块",
            "未开启 -O 优化，直接展示原始三地址码控制流",
        )
        st.graphviz_chart(cfg_view.active_dot, width="stretch")
        with st.expander("查看 CFG DOT 源码"):
            st.code(cfg_view.active_dot, language="dot", line_numbers=True)

    if cfg_view.topology_rows:
        st.caption("基本块前驱/后继拓扑结构表")
        st.dataframe(cfg_view.topology_rows, width="stretch", hide_index=True)


def _render_reaching_subview(outputs: PipelineResult) -> None:
    """渲染课堂前向到达定义分析：传递方程、定义点编号、gen/kill 表及每轮 IN/OUT 不动点表。"""
    reach = extract_reaching_def_view(outputs)
    if reach is None:
        st.info("当前阶段尚未生成三地址码，无法执行到达定义分析。")
        return

    rpo_text = " → ".join(f"BB{b}" for b in reach.rpo_order) if reach.rpo_order else "无基本块"
    st.markdown(
        '<div class="theory-card">'
        '<div class="theory-header">'
        '<span class="theory-title">前向数据流分析 · 到达定义（Reaching Definitions）</span>'
        f'<span class="theory-meta">逆后序 RPO: {html_lib.escape(rpo_text)} · '
        f"共 {reach.converged_iterations} 轮收敛至不动点</span>"
        "</div>"
        '<div class="equation-grid">'
        '<div class="equation-box">'
        '<div class="equation-label">多前驱汇合方程（沿控制流正向取并集）</div>'
        '<div class="equation-expr">IN[B] = ⋃_{P ∈ pred(B)} OUT[P]</div>'
        "</div>"
        '<div class="equation-box">'
        '<div class="equation-label">传递函数（生成新定义并杀死同名旧定义）</div>'
        '<div class="equation-expr">OUT[B] = gen[B] ∪ (IN[B] − kill[B])</div>'
        "</div>"
        "</div>"
        "</div>",
        unsafe_allow_html=True,
    )

    if not reach.definitions:
        st.info("当前程序不包含任何变量定义指令，所有基本块的 gen/kill 与 IN/OUT 均为空集 ∅。")
        return

    col_defs, col_gk = st.columns([1.05, 0.95])
    with col_defs:
        st.caption(f"1. 全局定义点编号表（共 {len(reach.definitions)} 个定义点 d_i）")
        st.dataframe(reach.definition_table_rows, width="stretch", hide_index=True)

    with col_gk:
        st.caption("2. 各基本块 gen[B]（生成集合）与 kill[B]（杀死集合）")
        st.dataframe(reach.gen_kill_table_rows, width="stretch", hide_index=True)

    st.caption(
        "3. 前向不动点迭代收敛过程表（初始为空集 ∅，包含循环回边传播与最终无变化的不动点验证轮）"
    )
    st.dataframe(reach.iteration_table_rows, width="stretch", hide_index=True)


def _render_liveness_subview(outputs: PipelineResult) -> None:
    """渲染课堂后向活跃变量分析：逆向传递方程、use/def 表、每轮 OUT/IN 收敛表及死代码消除。"""
    live = extract_liveness_view(outputs)
    if live is None:
        st.info("当前阶段尚未生成三地址码，无法执行活跃变量分析。")
        return

    po_text = " → ".join(f"BB{b}" for b in live.po_order) if live.po_order else "无基本块"
    st.markdown(
        '<div class="theory-card">'
        '<div class="theory-header">'
        '<span class="theory-title">后向数据流分析 · 活跃变量（Live Variable Analysis）</span>'
        f'<span class="theory-meta">后序逆向 PO: {html_lib.escape(po_text)} · '
        f"共 {live.converged_iterations} 轮逆向收敛至不动点</span>"
        "</div>"
        '<div class="equation-grid">'
        '<div class="equation-box">'
        '<div class="equation-label">多后继汇合方程（从下往上先求出口 OUT）</div>'
        '<div class="equation-expr">OUT[B] = ⋃_{S ∈ succ(B)} IN[S]</div>'
        "</div>"
        '<div class="equation-box">'
        '<div class="equation-label">逆向传递函数（先用变量加入，重定义变量截断活性）</div>'
        '<div class="equation-expr">IN[B] = use[B] ∪ (OUT[B] − def[B])</div>'
        "</div>"
        "</div>"
        "</div>",
        unsafe_allow_html=True,
    )

    st.caption("1. 各基本块 use[B]（重定义前先使用）与 def[B]（块内重定义）集合表")
    if live.use_def_table_rows:
        st.dataframe(live.use_def_table_rows, width="stretch", hide_index=True)

    if live.iteration_table_rows:
        st.caption("2. 后向不动点逆向收敛过程表（每轮先合并后继计算 OUT[B]，再回推入口 IN[B]）")
        st.dataframe(live.iteration_table_rows, width="stretch", hide_index=True)

    if outputs.optimize:
        if live.eliminated_instructions:
            items_html = "".join(
                f'<span class="dce-item">✂ {html_lib.escape(item)}</span>'
                for item in live.eliminated_instructions
            )
            st.markdown(
                '<div class="dce-panel">'
                f'<div class="dce-title">链式死代码消除（DCE）已安全剔除 {len(live.eliminated_instructions)} 条无用赋值'
                f"（经 {live.dce_rounds} 轮不动点清理，自动保护潜在除零指令）</div>"
                f"{items_html}</div>",
                unsafe_allow_html=True,
            )
        else:
            st.success(
                "死代码检测完毕：当前程序所有无副作用定义均在后续活跃使用（或属于受保护的除法指令），无需剔除。"
            )
    else:
        st.info(
            "提示：当前处于未优化模式（-O0）；开启左侧「数据流优化 (-O)」即可查看链式死代码消除成果。"
        )
