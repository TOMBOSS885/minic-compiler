"""后端与诊断视图渲染层：三地址码/目标汇编对照、虚拟机沙盒与全阶段诊断审计。"""

from __future__ import annotations

import streamlit as st

from src.pipeline.models import PipelineResult, Stage
from visualizer.adapters.backend import extract_diagnostics_view, extract_execution_view
from visualizer.components import render_terminal, show_blocked
from visualizer.views._shared import render_strip


def show_tac(outputs: PipelineResult, source_code: str, filename: str, category: str) -> None:
    """展示原始与优化后三地址码对照视图（保留独立调用兼容接口）。"""
    exec_view = extract_execution_view(outputs)
    if exec_view.raw_tac_text is None:
        show_blocked(Stage.IR, outputs.failure, source_code, filename)
        return

    if exec_view.opt_tac_text is not None and exec_view.opt_summary is not None:
        raw_col, opt_col = st.columns(2)
        with raw_col:
            st.caption(f"原始 TAC（{exec_view.raw_tac_count} 条指令）")
            st.code(exec_view.raw_tac_text, language="text", line_numbers=True)
        with opt_col:
            st.caption(f"优化后 TAC（{exec_view.opt_tac_count} 条指令）")
            st.code(exec_view.opt_tac_text, language="text", line_numbers=True)
        st.info(exec_view.opt_summary)
    else:
        st.code(exec_view.raw_tac_text, language="text", line_numbers=True)


def show_assembly(outputs: PipelineResult, source_code: str, filename: str, category: str) -> None:
    """展示生成的目标机器汇编代码（保留独立调用兼容接口）。"""
    exec_view = extract_execution_view(outputs)
    if exec_view.target_asm_text is None:
        show_blocked(Stage.CODEGEN, outputs.failure, source_code, filename)
        return
    st.code(exec_view.target_asm_text, language="assembly", line_numbers=True)


def show_execution(outputs: PipelineResult, source_code: str, filename: str, category: str) -> None:
    """展示三地址码与目标汇编对照、以及寄存器式虚拟机运行沙盒。"""
    exec_view = extract_execution_view(outputs)

    # 第一部分：三地址码与目标汇编双栏/多栏对比（确保运行异常案例仍可审阅 DIV 等目标指令）
    if exec_view.raw_tac_text is not None or exec_view.target_asm_text is not None:
        render_strip(
            "<strong>中间表示与目标汇编对照</strong>",
            "对比三地址码精简与虚拟寄存器分配前后的目标指令序列",
        )
        if exec_view.raw_tac_text is not None and exec_view.target_asm_text is not None:
            if exec_view.opt_tac_text is not None:
                c_raw, c_opt, c_asm = st.columns(3)
                with c_raw:
                    st.caption(f"原始 TAC（{exec_view.raw_tac_count} 条）")
                    st.code(exec_view.raw_tac_text, language="text", line_numbers=True)
                with c_opt:
                    st.caption(f"优化后 TAC（{exec_view.opt_tac_count} 条）")
                    st.code(exec_view.opt_tac_text, language="text", line_numbers=True)
                with c_asm:
                    st.caption(f"目标机器汇编 ASM（{exec_view.target_asm_count} 条）")
                    st.code(exec_view.target_asm_text, language="assembly", line_numbers=True)
                if exec_view.raw_asm_text is not None:
                    with st.expander(
                        f"查看未优化基线目标汇编对照（未优化 {exec_view.raw_asm_count} 条 → "
                        f"优化后 {exec_view.target_asm_count} 条）"
                    ):
                        b_col1, b_col2 = st.columns(2)
                        with b_col1:
                            st.caption("未优化目标汇编（虚拟寄存器直译）")
                            st.code(exec_view.raw_asm_text, language="assembly", line_numbers=True)
                        with b_col2:
                            st.caption("优化后目标汇编（Kempe 虚拟寄存器分配 + 自移动消除）")
                            st.code(
                                exec_view.target_asm_text,
                                language="assembly",
                                line_numbers=True,
                            )
            else:
                c_tac, c_asm = st.columns(2)
                with c_tac:
                    st.caption(f"三地址码 TAC（{exec_view.raw_tac_count} 条）")
                    st.code(exec_view.raw_tac_text, language="text", line_numbers=True)
                with c_asm:
                    st.caption(f"目标机器汇编 ASM（{exec_view.target_asm_count} 条）")
                    st.code(exec_view.target_asm_text, language="assembly", line_numbers=True)
        elif exec_view.target_asm_text is not None:
            st.code(exec_view.target_asm_text, language="assembly", line_numbers=True)

    # 第二部分：寄存器式虚拟机运行沙盒
    st.markdown("#### 虚拟机运行沙盒与寄存器快照")
    if exec_view.has_vm_result:
        out_col, state_col = st.columns([1.1, 0.9])
        with out_col:
            st.caption("标准输出终端（STDOUT）")
            if exec_view.vm_stdout.strip():
                render_terminal(exec_view.vm_stdout, tone="success")
            else:
                st.info("程序已正常停机（HALT），本次运行未产生 print 标准输出。")
        with state_col:
            st.caption("执行步数与最终寄存器文件状态")
            delta_str = None
            if exec_view.saved_cycles is not None and exec_view.saved_cycles > 0:
                delta_str = f"较未优化节省 {exec_view.saved_cycles} 步"
            st.metric("虚拟机执行步数", exec_view.vm_cycles, delta=delta_str)
            if exec_view.register_rows:
                st.dataframe(exec_view.register_rows, width="stretch", hide_index=True)
            with st.expander("查看寄存器 JSON 快照"):
                # 浏览器对超出安全整数范围的 JSON 数字会进行舍入。
                st.json(
                    {
                        name: value if abs(value) < 2**53 else str(value)
                        for name, value in exec_view.vm_registers.items()
                    }
                )
    else:
        show_blocked(Stage.VM, outputs.failure, source_code, filename)


def show_diagnostics(
    outputs: PipelineResult, source_code: str, filename: str, category: str
) -> None:
    """展示全部编译阶段的通关明细表及源码级行列对齐错误诊断终端。"""
    diag_view = extract_diagnostics_view(outputs, source_code, filename)
    render_strip(
        "<strong>全阶段诊断审计表</strong>",
        "定位错误发生阶段，同时完整保留所有前置通过阶段的编译产物",
    )
    st.dataframe(diag_view.status_rows, width="stretch", hide_index=True)
    if diag_view.has_failure and diag_view.diagnostic_output is not None:
        st.subheader(f"阻断详情：{diag_view.failed_stage_name}")
        render_terminal(diag_view.diagnostic_output)
        if category == "错误案例":
            st.caption(
                "提示：错误案例专用于答辩现场演示编译器如何在对应阶段精准拦截并指示源码行列位置。"
            )
    else:
        st.success("全部七个内部编译与虚拟机阶段均已零错误通过。")
