"""各阶段结果视图：表格、语法树、TAC、汇编和错误详情。"""

import streamlit as st

from src.parser.ast_printer import ASTPrinter
from src.pipeline.models import PipelineResult, Stage
from visualizer.components import diagnostic_text, render_terminal, show_blocked


def show_tokens(outputs: PipelineResult, source_code: str, filename: str, category: str) -> None:
    failure = outputs.failure
    if outputs.tokens is not None:
        rows = [
            {
                "行": token.location.line,
                "列": token.location.column,
                "类型": token.type.name,
                "值": str(token.value),
            }
            for token in outputs.tokens
        ]
        st.dataframe(rows, width="stretch", height=400)
    else:
        show_blocked(Stage.LEXER, failure, source_code, filename)


def show_ast(outputs: PipelineResult, source_code: str, filename: str, category: str) -> None:
    failure = outputs.failure
    if outputs.ast is not None:
        st.caption("可缩放的 AST 图形树")
        st.graphviz_chart(ASTPrinter.to_dot(outputs.ast))
        with st.expander("查看文本树"):
            st.code(ASTPrinter.to_text_tree(outputs.ast), language="text")
        with st.expander("查看 JSON 结构"):
            st.json(outputs.ast.to_dict())
    else:
        show_blocked(Stage.PARSER, failure, source_code, filename)


def show_symbols(outputs: PipelineResult, source_code: str, filename: str, category: str) -> None:
    failure = outputs.failure
    if outputs.symbol_table is not None:
        symbol_rows = []
        for scope in outputs.symbol_table.all_scopes:
            for symbol in scope.symbols.values():
                symbol_rows.append(
                    {
                        "作用域": symbol.scope_id,
                        "名称": symbol.name,
                        "内部存储名": symbol.storage_name,
                        "类型": symbol.type_name,
                        "已初始化": symbol.is_initialized,
                        "声明位置": str(symbol.location),
                    }
                )
        if symbol_rows:
            st.dataframe(
                symbol_rows,
                width="stretch",
                hide_index=True,
                height=360,
                column_config={
                    "已初始化": st.column_config.CheckboxColumn("已初始化"),
                },
            )
        else:
            st.info("当前程序没有变量声明，符号表为空。")
        st.caption("内部存储名用于区分嵌套作用域中的同名变量。")
    else:
        show_blocked(Stage.SEMANTIC, failure, source_code, filename)


def show_tac(outputs: PipelineResult, source_code: str, filename: str, category: str) -> None:
    failure = outputs.failure
    if outputs.tac_raw is not None:
        if outputs.tac_opt is not None:
            assert outputs.opt_report is not None
            raw_col, opt_col = st.columns(2)
            with raw_col:
                st.caption("原始 TAC")
                st.code(outputs.tac_raw.to_string(), language="text")
            with opt_col:
                st.caption("优化后 TAC")
                st.code(outputs.tac_opt.to_string(), language="text")
            st.info(outputs.opt_report.summary())
            st.caption(f"寄存器分配：{outputs.reg_map}")
        else:
            st.code(outputs.tac_raw.to_string(), language="text")
    else:
        show_blocked(Stage.IR, failure, source_code, filename)


def show_cfg(outputs: PipelineResult, source_code: str, filename: str, category: str) -> None:
    failure = outputs.failure
    if outputs.cfg is not None:
        st.caption("基本块控制流图")
        st.graphviz_chart(outputs.cfg.to_dot())
        with st.expander("查看 CFG DOT 源码"):
            st.code(outputs.cfg.to_dot(), language="dot")
    else:
        show_blocked(Stage.OPTIMIZER, failure, source_code, filename)


def show_assembly(outputs: PipelineResult, source_code: str, filename: str, category: str) -> None:
    failure = outputs.failure
    if outputs.target_prog is not None:
        st.code(outputs.target_prog.to_string(), language="assembly")
    else:
        show_blocked(Stage.CODEGEN, failure, source_code, filename)


def show_execution(outputs: PipelineResult, source_code: str, filename: str, category: str) -> None:
    failure = outputs.failure
    if outputs.vm_result is not None:
        st.markdown("### 🖥️ 标准输出")
        if outputs.vm_result.stdout.strip():
            render_terminal(outputs.vm_result.stdout, tone="success")
        else:
            st.info("程序正常结束，没有标准输出。")
        st.metric("执行时钟周期", outputs.vm_result.cycles)
        st.json(outputs.vm_result.registers)
    else:
        show_blocked(Stage.VM, failure, source_code, filename)


def show_diagnostics(
    outputs: PipelineResult, source_code: str, filename: str, category: str
) -> None:
    failure = outputs.failure
    status_rows = [
        {
            "阶段": stage.value,
            "状态": outputs.stages[stage].status.value,
            "说明": outputs.stages[stage].detail,
        }
        for stage in Stage
    ]
    st.dataframe(status_rows, width="stretch", hide_index=True)
    if failure:
        st.subheader(f"失败详情：{failure.stage.value}")
        render_terminal(diagnostic_text(failure.error, source_code, filename))
        if category == "错误案例":
            st.caption("错误案例用于演示编译器如何在对应阶段发现并定位问题。")
    else:
        st.success("未发现错误，源码已完整执行。")
