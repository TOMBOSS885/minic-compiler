"""中端数据流分析视图渲染层：控制流图对照、到达定义不动点与活跃变量/DCE。"""

from __future__ import annotations

import html as html_lib

import streamlit as st

from src.pipeline.models import PipelineResult, Stage
from visualizer.adapters.dataflow import (
    LivenessView,
    ReachingDefView,
    extract_cfg_view,
    extract_liveness_view,
    extract_reaching_def_view,
)
from visualizer.components import show_blocked
from visualizer.views._shared import render_strip
from visualizer.views.regalloc import show_interference_and_regalloc
from visualizer.views.replay import render_replay


def show_cfg(
    outputs: PipelineResult, source_code: str, filename: str, category: str, *, demo: bool = False
) -> None:
    """展示控制流图（支持优化前后对照）及课堂核心前向/后向数据流不动点迭代实验室。"""
    failure = outputs.failure
    if outputs.cfg is None:
        show_blocked(Stage.OPTIMIZER, failure, source_code, filename)
        return

    if outputs.opt_report and outputs.opt_report.joint_converged is False:
        st.warning(
            f"联合优化已达到 {outputs.opt_report.joint_rounds} 轮上限，尚未确认收敛。"
            "下方推演只说明各次数据流分析的收敛情况。"
        )

    labels = ["控制流图 (CFG)", "前向 · 到达定义", "后向 · 活跃变量与死代码消除"]
    if demo:
        labels.append("干扰图与寄存器")
    tabs = st.tabs(labels, default=labels[1] if demo else labels[0])
    tab_cfg, tab_reach, tab_live = tabs[:3]
    if demo:
        with tabs[3]:
            show_interference_and_regalloc(outputs, source_code, filename, category)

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

    if not reach.block_ids:
        st.info("当前程序没有三地址码，无法划分基本块。")
        return
    if reach.trace is not None:
        render_replay(reach.trace, outputs)

    with st.expander("到达定义方程、定义点与各轮全集合"):
        st.markdown("IN[B] = ⋃_{P ∈ pred(B)} OUT[P]　　OUT[B] = gen[B] ∪ (IN[B] − kill[B])")
        st.caption("集合元素是定义点编号。同一变量在块内被多次赋值时，只有末次定义进入 gen。")
        _render_reaching_tables(reach)


def _render_reaching_tables(reach: ReachingDefView) -> None:
    """保留定义字典和完整的轮次矩阵用于横向核对。"""
    col_defs, col_gk = st.columns([1.05, 0.95])
    with col_defs:
        st.caption(f"1. 全局定义点编号表（共 {len(reach.definitions)} 个定义点 d_i）")
        if reach.definition_table_rows:
            st.dataframe(reach.definition_table_rows, width="stretch", hide_index=True)
        else:
            st.caption("没有变量定义，所有到达定义集合均为空。")
    with col_gk:
        st.caption("2. 各基本块 gen[B] 与 kill[B]")
        st.dataframe(reach.gen_kill_table_rows, width="stretch", hide_index=True)
    st.caption("3. 前向迭代过程（包含集合不再变化的最后一轮）")
    st.dataframe(reach.iteration_table_rows, width="stretch", hide_index=True)


def _render_liveness_subview(outputs: PipelineResult) -> None:
    """渲染课堂后向活跃变量分析：逆向传递方程、use/def 表、每轮 OUT/IN 收敛表及死代码消除。"""
    live = extract_liveness_view(outputs)
    if live is None:
        st.info("当前阶段尚未生成三地址码，无法执行活跃变量分析。")
        return

    if not live.block_ids:
        st.info("当前程序没有三地址码，无法划分基本块。")
        return
    if live.trace is not None:
        render_replay(live.trace, outputs)
    _render_eliminations(live, outputs.optimize)
    with st.expander("活跃变量方程、局部集合与各轮全集合"):
        st.markdown("OUT[B] = ⋃_{S ∈ succ(B)} IN[S]　　IN[B] = use[B] ∪ (OUT[B] − def[B])")
        st.caption("集合元素是变量。块级 def 记录读取前写入的变量，语句级 def 列出当前写入的变量。")
        _render_liveness_tables(live)


def _render_liveness_tables(live: LivenessView) -> None:
    """展示各基本块的活性摘要和全部逆向扫描结果。"""
    st.caption("1. 各基本块 use[B]（重定义前先使用）与 def[B]（块内重定义）集合表")
    st.dataframe(live.use_def_table_rows, width="stretch", hide_index=True)
    if live.iterations:
        st.caption("2. 后向迭代过程（先合并后继计算 OUT[B]，再回推入口 IN[B]）")
        st.dataframe(live.iteration_table_rows, width="stretch", hide_index=True)


def _render_eliminations(live: LivenessView, optimize: bool) -> None:
    """按实际发生的删除批次分组，与一次活跃变量分析中的迭代轮次分开。"""
    if not optimize:
        st.caption("仅分析原始 TAC。开启数据流优化后可查看死代码消除记录。")
        return
    if not live.eliminated_instructions:
        st.caption("没有可删除的无用赋值。潜在除零指令会保留。")
        return
    batches = getattr(live.trace, "elimination_batches", []) or [live.eliminated_instructions]
    st.markdown(
        f"**死代码消除**　共删除 {len(live.eliminated_instructions)} 条赋值，分 {len(batches)} 批"
    )
    st.caption(
        f"上方推演展示首次活跃分析的 {live.converged_iterations} 轮扫描。"
        "下方每批只记录实际删除的赋值，基本块按当时的控制流图编号。"
    )
    sources = getattr(live.trace, "batch_sources", [])
    for i, batch in enumerate(batches, start=1):
        source = f" · {html_lib.escape(sources[i - 1])}" if i <= len(sources) else ""
        items_html = "".join(
            f'<span class="dce-item">{html_lib.escape(item)}</span>' for item in batch
        )
        st.markdown(
            '<div class="dce-panel">'
            f'<div class="dce-title">第 {i} 批 · {len(batch)} 条{source}</div>'
            f"{items_html}</div>",
            unsafe_allow_html=True,
        )
