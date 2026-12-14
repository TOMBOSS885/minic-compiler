"""MiniC 编译原理可视化工作台主布局；导入本模块不会自动启动服务。"""

from __future__ import annotations

from pathlib import Path

import streamlit as st

from src.common.limits import MAX_SOURCE_CHARS
from src.pipeline.runner import PipelineRunner
from visualizer.adapters import extract_dashboard_metrics
from visualizer.cases import PROJECT_ROOT, discover_cases
from visualizer.components import (
    render_kpi_dashboard,
    render_masthead,
    render_stage_overview,
)
from visualizer.views import (
    show_ast,
    show_cfg,
    show_diagnostics,
    show_execution,
    show_interference_and_regalloc,
    show_symbols,
    show_tokens,
)


def main() -> None:
    """组装侧边栏控制台、顶部全景仪表盘及双栏源码与多维可视化实验室。"""
    st.set_page_config(
        page_title="MiniC 编译原理可视化工作台",
        layout="wide",
        page_icon="⚡",
        initial_sidebar_state="expanded",
    )
    st.html(Path(__file__).with_name("styles.css"))

    correct_cases = discover_cases("correct")
    error_cases = discover_cases("error")

    with st.sidebar:
        st.markdown("### 编译实验控制台")
        category = st.radio("案例类型", ["正确案例", "错误案例"], horizontal=True)
        case_map = correct_cases if category == "正确案例" else error_cases
        if not case_map:
            st.error("没有发现测试案例文件。")
            st.stop()
        selected_label = st.selectbox("选择案例", list(case_map))
        selected_case = case_map[selected_label]
        enable_opt = st.checkbox("开启数据流优化 (-O)", value=True)
        wide_mode = st.checkbox("宽屏上下叠放模式", value=False)

        rel_path = Path(selected_case["path"]).relative_to(PROJECT_ROOT)
        st.caption(f"文件：`{rel_path}`")
        st.caption(f"说明：{selected_case['description']}")
        st.markdown("---")
        st.caption(
            "**答辩演示建议**\n"
            "- `05_optimization_benchmark`：常量折叠、链式死代码消除与 Kempe 图着色\n"
            "- `03_while_loop_sum`：循环回边触发多轮不动点收敛\n"
            "- 切换「错误案例」或改写源码：演示行列级精准诊断"
        )

    # 预留顶部容器，待读取编辑器实时源码并运行流水线后再回填顶部状态条与指标卡
    top_dashboard = st.container()

    if wide_mode:
        editor_pane = st.container()
        lab_pane = st.container()
    else:
        editor_pane, lab_pane = st.columns([0.33, 0.67], gap="medium")

    case_stem = Path(selected_case["path"]).stem
    with editor_pane:
        source_code = st.text_area(
            "MiniC 源代码编辑器",
            value=selected_case["source"],
            height=265,
            max_chars=MAX_SOURCE_CHARS,
            key=f"source_{category}_{case_stem}",
        )

    # 按源码哈希缓存同一会话的流水线结果，避免每次 rerun 同步重跑；
    # 输入已由 max_chars 与流水线限额双重封顶，单次运行有界。
    import hashlib

    cache_key = hashlib.sha256(
        f"{enable_opt}\0{selected_case['path']}\0{source_code}".encode()
    ).hexdigest()
    cache = st.session_state.setdefault("_pipeline_cache", {})
    if cache_key not in cache:
        if len(cache) >= 8:
            cache.pop(next(iter(cache)))
        cache[cache_key] = PipelineRunner().run(
            source_code,
            Path(selected_case["path"]).name,
            enable_opt,
        )
    outputs = cache[cache_key]
    metrics = extract_dashboard_metrics(outputs)
    failure = outputs.failure

    with top_dashboard:
        render_masthead(
            filename=Path(selected_case["path"]).name,
            optimize=enable_opt,
            has_failure=failure is not None,
        )
        render_stage_overview(outputs)
        render_kpi_dashboard(outputs, metrics)

    with editor_pane:
        if failure:
            st.error(f"流水线在【{failure.stage.value}】阶段停止：{type(failure.error).__name__}")
        else:
            st.success("流水线已完成：全部编译与虚拟机执行阶段通过。")

    with lab_pane:
        view_functions = [
            show_tokens,
            show_ast,
            show_symbols,
            show_cfg,
            show_interference_and_regalloc,
            show_execution,
            show_diagnostics,
        ]
        labels = [
            "1. 词法流",
            "2. 语法树",
            "3. 符号表",
            "4. CFG与数据流",
            "5. 干扰图着色",
            "6. 目标码与VM",
            "7. 阶段诊断",
        ]
        for tab, view in zip(st.tabs(labels), view_functions):
            with tab:
                view(outputs, source_code, selected_case["path"], category)
