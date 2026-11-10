"""工作台页面布局；导入本模块不会自动启动应用。"""

from pathlib import Path

import streamlit as st

from src.pipeline.runner import PipelineRunner
from visualizer.cases import PROJECT_ROOT, discover_cases
from visualizer.components import render_stage_overview
from visualizer.views import (
    show_assembly,
    show_ast,
    show_cfg,
    show_diagnostics,
    show_execution,
    show_symbols,
    show_tac,
    show_tokens,
)


def main() -> None:
    st.set_page_config(page_title="MiniC Compiler Explorer", layout="wide", page_icon="⚡")
    st.html(Path(__file__).with_name("styles.css"))
    st.markdown(
        '<div class="minic-hero"><h1>⚡ MiniC Compiler Explorer</h1>'
        "<p>从源码、Token、AST 到 TAC、CFG、目标代码和虚拟机执行的可视化编译流水线</p></div>",
        unsafe_allow_html=True,
    )

    correct_cases = discover_cases("correct")
    error_cases = discover_cases("error")

    with st.sidebar:
        st.header("📁 测试案例")
        category = st.radio("案例类型", ["正确案例", "错误案例"], horizontal=True)
        case_map = correct_cases if category == "正确案例" else error_cases
        if not case_map:
            st.error("没有发现测试案例文件。")
            st.stop()
        selected_label = st.selectbox("选择案例", list(case_map))
        selected_case = case_map[selected_label]
        enable_opt = st.checkbox("开启数据流优化 (-O)", value=True)
        st.caption(f"文件：{Path(selected_case['path']).relative_to(PROJECT_ROOT)}")
        st.caption(f"说明：{selected_case['description']}")
        st.info("切换案例或修改源码后，页面会自动重新运行流水线。")

    source_code = st.text_area(
        "MiniC 源代码编辑器",
        value=selected_case["source"],
        height=430,
        key=f"source_{category}_{Path(selected_case['path']).stem}",
    )

    outputs = PipelineRunner().run(
        source_code,
        Path(selected_case["path"]).name,
        enable_opt,
    )
    failure = outputs.failure

    if failure:
        st.error(f"流水线在【{failure.stage.value}】阶段停止：{type(failure.error).__name__}")
    else:
        st.success("流水线已完成：所有阶段通过。")
    render_stage_overview(outputs)

    view_functions = [
        show_tokens,
        show_ast,
        show_symbols,
        show_tac,
        show_cfg,
        show_assembly,
        show_execution,
        show_diagnostics,
    ]
    labels = [
        "1. Token 流",
        "2. AST 语法树",
        "3. 符号表",
        "4. 三地址码 TAC",
        "5. 控制流图 CFG",
        "6. 目标代码 ASM",
        "7. 虚拟机执行",
        "8. 阶段诊断",
    ]
    for tab, view in zip(st.tabs(labels), view_functions):
        with tab:
            view(outputs, source_code, selected_case["path"], category)
