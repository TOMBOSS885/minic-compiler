"""Streamlit workbench for exploring every MiniC compilation stage."""

from pathlib import Path
import html as html_lib
import re
import sys
from typing import Any, Dict, Optional, Tuple

import streamlit as st

# Allow the app to be started from any working directory.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
# Imports intentionally follow the path setup above for direct Streamlit runs.
# ruff: noqa: E402

from src.codegen.code_generator import CodeGenerator
from src.common.errors import CompilerError
from src.diagnostic import DiagnosticReporter
from src.ir.ir_generator import IRGenerator
from src.lexer.lexer import Lexer
from src.optimizer.cfg import ControlFlowGraph
from src.optimizer.pass_manager import Optimizer
from src.parser.ast_printer import ASTPrinter
from src.parser.parser import Parser
from src.semantic.analyzer import SemanticAnalyzer
from src.vm.virtual_machine import VirtualMachine


st.set_page_config(
    page_title="MiniC Compiler Explorer",
    layout="wide",
    page_icon="⚡",
)

st.markdown(
    """
    <style>
    .stApp { background: var(--background-color); }
    [data-testid="stSidebar"] { background: var(--secondary-background-color); }
    .minic-hero { padding: 1.25rem 1.5rem; border-radius: 18px; color: #f8fafc;
        background: linear-gradient(120deg, #172554 0%, #1e3a8a 55%, #2563eb 100%);
        box-shadow: 0 10px 28px rgba(30, 64, 175, 0.22); margin-bottom: 1rem; }
    .minic-hero h1 { margin: 0; font-size: 1.8rem; color: #f8fafc; }
    .minic-hero p { margin: 0.35rem 0 0; color: #dbeafe; }
    .stage-grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr));
        gap: 0.55rem; margin: 0.9rem 0 1rem; }
    .stage-card { padding: 0.7rem 0.8rem; border-radius: 12px; background: var(--secondary-background-color);
        border: 1px solid #e2e8f0; min-height: 4.2rem; }
    .stage-card .name { font-weight: 700; color: var(--text-color); font-size: 0.86rem; }
    .stage-card .detail { color: var(--text-color); opacity: 0.75; font-size: 0.74rem;
        margin-top: 0.25rem; overflow-wrap: anywhere; }
    .stage-card.ok { border-left: 4px solid #16a34a; }
    .stage-card.fail { border-left: 4px solid #dc2626; }
    .stage-card.pending { border-left: 4px solid #94a3b8; }
    .terminal { background: #0b1220; color: #d1d5db; border: 1px solid #263247;
        border-radius: 12px; padding: 0.95rem 1rem; overflow-x: auto;
        box-shadow: inset 0 1px 0 rgba(255,255,255,0.04), 0 8px 18px rgba(15,23,42,0.12); }
    .terminal-body { font-family: ui-monospace, SFMono-Regular, Menlo, Consolas,
        "Liberation Mono", monospace; font-size: 0.86rem; line-height: 1.5;
        font-variant-ligatures: none; tab-size: 4; }
    .terminal-head { font-size: 0.75rem; color: #94a3b8; border-bottom: 1px solid #263247;
        padding-bottom: 0.65rem; margin-bottom: 0.75rem; letter-spacing: 0.03em; }
    .terminal-error { color: #f87171; font-weight: 700; }
    .terminal-location { color: #67e8f9; }
    .terminal-caret { color: #fb7185; font-weight: 700; }
    .terminal-success { color: #86efac; }
    @media (max-width: 900px) { .stage-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
    </style>
    """,
    unsafe_allow_html=True,
)

CASE_DESCRIPTIONS = {
    "01_var_and_expr": "变量声明、算术和逻辑表达式",
    "02_if_else_branch": "多层 if-else 分支",
    "03_while_loop_sum": "while 循环累加",
    "04_algorithm_fibonacci": "斐波那契数列",
    "05_optimization_benchmark": "常量传播、死代码消除和寄存器分配",
    "06_scope_shadowing": "嵌套作用域和变量遮蔽",
    "07_boolean_unary": "布尔运算和一元算术",
    "08_nested_control": "嵌套循环与条件控制流",
    "09_division_edges": "整数除法边界",
    "10_constant_chain": "链式常量传播",
    "11_comparison_boundaries": "关系运算边界",
    "err_01_illegal_char": "非法字符",
    "err_02_syntax_missing_semi": "缺少分号",
    "err_03_type_mismatch": "表达式类型不匹配",
    "err_04_undeclared_var": "赋值使用未声明变量",
    "err_05_unterminated_comment": "多行注释未闭合",
    "err_06_malformed_numeric": "非法数字串",
    "err_07_missing_paren": "条件缺少右括号",
    "err_08_missing_brace": "代码块缺少右花括号",
    "err_09_redeclaration": "同作用域重复声明",
    "err_10_invalid_condition": "条件表达式类型错误",
    "err_11_declaration_type_mismatch": "声明初始化类型错误",
    "err_12_undeclared_expression": "表达式使用未声明变量",
    "err_13_invalid_unary_operand": "一元逻辑运算类型错误",
    "err_14_runtime_div_zero": "运行时除零",
    "err_15_illegal_ampersand": "非法单字符运算符",
    "err_16_uninitialized_var": "变量未初始化",
}

STAGES = [
    "词法分析",
    "语法分析",
    "语义分析",
    "中间代码生成",
    "优化与控制流图",
    "目标代码生成",
    "虚拟机执行",
]


def discover_cases(kind: str) -> Dict[str, Dict[str, str]]:
    """Discover source files so adding a case does not require UI changes."""
    case_dir = PROJECT_ROOT / "tests" / kind
    cases: Dict[str, Dict[str, str]] = {}
    for path in sorted(case_dir.glob("*.mc")):
        stem = path.stem
        description = CASE_DESCRIPTIONS.get(stem, "自定义测试案例")
        label = f"{stem} · {description}"
        cases[label] = {
            "path": str(path),
            "source": path.read_text(encoding="utf-8"),
            "description": description,
        }
    return cases


def diagnostic_text(error: Exception, source_code: str, filename: str) -> str:
    """Format compiler errors with source context and runtime errors plainly."""
    if isinstance(error, CompilerError):
        return DiagnosticReporter.report(
            error,
            source_code,
            filename=filename,
            use_color=False,
        )
    return f"{type(error).__name__}: {error}"


def render_terminal(text: str, tone: str = "error") -> None:
    """Render diagnostics or stdout in a compact colored terminal panel."""
    # Escape user-controlled source before adding our own color spans.  A
    # MiniC comment containing HTML must remain plain text in the terminal.
    lines = []
    for index, line in enumerate(text.split("\n")):
        escaped = html_lib.escape(line)
        color_class = ""
        if tone == "success":
            color_class = "terminal-success"
        elif index == 0:
            color_class = "terminal-error"
        elif line.lstrip().startswith("-->"):
            color_class = "terminal-location"
        elif re.fullmatch(r"[\s|^~]+", line) and "^" in line:
            color_class = "terminal-caret"
        if color_class:
            escaped = f'<span class="{color_class}">{escaped}</span>'
        # One explicit block per line: neither Markdown nor a browser's
        # whitespace collapsing can merge the source and its caret.  Keep
        # long paths on one line and allow the panel to scroll horizontally.
        lines.append(
            '<div class="terminal-line" '
            'style="display:block;white-space:pre;min-height:1.5em">'
            f'{escaped}</div>'
        )
    body = "".join(lines)
    title = "STDOUT · 程序输出" if tone == "success" else "STDERR · 错误诊断"
    # st.markdown processes raw HTML through the Markdown renderer; use the
    # dedicated HTML renderer to preserve terminal layout and indentation.
    st.html(
        f'<div class="terminal"><div class="terminal-head">{title}</div>'
        f'<div class="terminal-body">{body}</div></div>',
    )


def render_stage_overview(outputs: Dict[str, Any]) -> None:
    """Show compact colored cards before the detailed tabs."""
    cards = []
    for stage in STAGES:
        status = outputs["status"][stage]
        status_name = status["状态"]
        card_class = {"通过": "ok", "失败": "fail", "未执行": "pending"}.get(
            status_name, "pending"
        )
        cards.append(
            f'<div class="stage-card {card_class}">'
            f'<div class="name">{html_lib.escape(stage)} · {html_lib.escape(status_name)}</div>'
            f'<div class="detail">{html_lib.escape(status["说明"])}</div>'
            "</div>"
        )
    st.markdown(f'<div class="stage-grid">{"".join(cards)}</div>', unsafe_allow_html=True)


def show_blocked(
    stage: str,
    failure: Optional[Tuple[str, Exception]],
    source_code: str,
    filename: str,
) -> None:
    """Explain why a stage has no output instead of leaving a blank tab."""
    if failure and failure[0] == stage:
        st.error(f"{stage}失败")
        render_terminal(diagnostic_text(failure[1], source_code, filename))
    else:
        st.info("该阶段尚未执行：前面的阶段已经失败。")


def run_pipeline(source_code: str, filename: str, enable_opt: bool) -> Dict[str, Any]:
    """Run stages independently so the first failing stage is retained."""
    outputs: Dict[str, Any] = {
        "status": {stage: {"状态": "未执行", "说明": ""} for stage in STAGES},
        "failure": None,
        "tokens": None,
        "ast": None,
        "symtab": None,
        "tac_raw": None,
        "tac_opt": None,
        "opt_report": None,
        "reg_map": None,
        "cfg": None,
        "target_prog": None,
        "vm_res": None,
    }

    def passed(stage: str, detail: str) -> None:
        outputs["status"][stage] = {"状态": "通过", "说明": detail}

    def failed(stage: str, error: Exception) -> None:
        outputs["failure"] = (stage, error)
        outputs["status"][stage] = {
            "状态": "失败",
            "说明": f"{type(error).__name__}: {error}",
        }

    def skip_remaining() -> None:
        failure = outputs["failure"]
        if failure is None:
            return
        failed_index = STAGES.index(failure[0])
        for stage in STAGES[failed_index + 1 :]:
            outputs["status"][stage] = {
                "状态": "未执行",
                "说明": f"等待{failure[0]}通过",
            }

    try:
        outputs["tokens"] = Lexer(source_code).tokenize()
        passed("词法分析", f"识别 {len(outputs['tokens'])} 个 Token")
    except Exception as error:
        failed("词法分析", error)
        skip_remaining()
        return outputs

    try:
        outputs["ast"] = Parser(outputs["tokens"], source_code).parse()
        passed("语法分析", f"构造 {len(outputs['ast'].statements)} 个顶层语句")
    except Exception as error:
        failed("语法分析", error)
        skip_remaining()
        return outputs

    try:
        outputs["symtab"] = SemanticAnalyzer().analyze(outputs["ast"])
        passed("语义分析", f"建立 {len(outputs['symtab'].all_scopes)} 个作用域")
    except Exception as error:
        failed("语义分析", error)
        skip_remaining()
        return outputs

    try:
        outputs["tac_raw"] = IRGenerator().generate(outputs["ast"])
        passed("中间代码生成", f"生成 {len(outputs['tac_raw'].instructions)} 条 TAC")
    except Exception as error:
        failed("中间代码生成", error)
        skip_remaining()
        return outputs

    active_tac = outputs["tac_raw"]
    if enable_opt:
        try:
            (
                outputs["tac_opt"],
                outputs["reg_map"],
                outputs["opt_report"],
            ) = Optimizer().optimize(outputs["tac_raw"])
            active_tac = outputs["tac_opt"]
            outputs["cfg"] = ControlFlowGraph.build(active_tac)
            passed(
                "优化与控制流图",
                f"{len(active_tac.instructions)} 条 TAC，{len(outputs['cfg'].blocks)} 个基本块",
            )
        except Exception as error:
            failed("优化与控制流图", error)
            skip_remaining()
            return outputs
    else:
        try:
            outputs["cfg"] = ControlFlowGraph.build(active_tac)
            passed("优化与控制流图", f"已跳过优化，构造 {len(outputs['cfg'].blocks)} 个基本块")
        except Exception as error:
            failed("优化与控制流图", error)
            skip_remaining()
            return outputs

    try:
        outputs["target_prog"] = CodeGenerator(reg_map=outputs["reg_map"]).generate(active_tac)
        passed("目标代码生成", f"生成 {len(outputs['target_prog'].instructions)} 条目标指令")
    except Exception as error:
        failed("目标代码生成", error)
        skip_remaining()
        return outputs

    try:
        outputs["vm_res"] = VirtualMachine().run(outputs["target_prog"])
        passed("虚拟机执行", f"执行 {outputs['vm_res'].cycles} 个时钟周期")
    except Exception as error:
        failed("虚拟机执行", error)
        skip_remaining()

    return outputs


st.markdown(
    '<div class="minic-hero"><h1>⚡ MiniC Compiler Explorer</h1>'
    '<p>从源码、Token、AST 到 TAC、CFG、目标代码和虚拟机执行的可视化编译流水线</p></div>',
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

outputs = run_pipeline(
    source_code,
    Path(selected_case["path"]).name,
    enable_opt,
)
failure = outputs["failure"]

if failure:
    st.error(f"流水线在【{failure[0]}】阶段停止：{type(failure[1]).__name__}")
else:
    st.success("流水线已完成：所有阶段通过。")
render_stage_overview(outputs)

(
    tab_token,
    tab_ast,
    tab_sym,
    tab_tac,
    tab_cfg,
    tab_asm,
    tab_vm,
    tab_diag,
) = st.tabs([
    "1. Token 流",
    "2. AST 语法树",
    "3. 符号表",
    "4. 三地址码 TAC",
    "5. 控制流图 CFG",
    "6. 目标代码 ASM",
    "7. 虚拟机执行",
    "8. 阶段诊断",
])

with tab_token:
    if outputs["tokens"] is not None:
        rows = [
            {
                "行": token.location.line,
                "列": token.location.column,
                "类型": token.type.name,
                "值": str(token.value),
            }
            for token in outputs["tokens"]
        ]
        st.dataframe(rows, width="stretch", height=400)
    else:
        show_blocked("词法分析", failure, source_code, selected_case["path"])

with tab_ast:
    if outputs["ast"] is not None:
        st.caption("可缩放的 AST 图形树")
        st.graphviz_chart(ASTPrinter.to_dot(outputs["ast"]))
        with st.expander("查看文本树"):
            st.code(ASTPrinter.to_text_tree(outputs["ast"]), language="text")
        with st.expander("查看 JSON 结构"):
            st.json(outputs["ast"].to_dict())
    else:
        show_blocked("语法分析", failure, source_code, selected_case["path"])

with tab_sym:
    if outputs["symtab"] is not None:
        symbol_rows = []
        for scope in outputs["symtab"].all_scopes:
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
        show_blocked("语义分析", failure, source_code, selected_case["path"])

with tab_tac:
    if outputs["tac_raw"] is not None:
        if enable_opt and outputs["tac_opt"] is not None:
            raw_col, opt_col = st.columns(2)
            with raw_col:
                st.caption("原始 TAC")
                st.code(outputs["tac_raw"].to_string(), language="text")
            with opt_col:
                st.caption("优化后 TAC")
                st.code(outputs["tac_opt"].to_string(), language="text")
            st.info(outputs["opt_report"].summary())
            st.caption(f"寄存器分配：{outputs['reg_map']}")
        else:
            st.code(outputs["tac_raw"].to_string(), language="text")
    else:
        show_blocked("中间代码生成", failure, source_code, selected_case["path"])

with tab_cfg:
    if outputs["cfg"] is not None:
        st.caption("基本块控制流图")
        st.graphviz_chart(outputs["cfg"].to_dot())
        with st.expander("查看 CFG DOT 源码"):
            st.code(outputs["cfg"].to_dot(), language="dot")
    else:
        show_blocked("优化与控制流图", failure, source_code, selected_case["path"])

with tab_asm:
    if outputs["target_prog"] is not None:
        st.code(outputs["target_prog"].to_string(), language="assembly")
    else:
        show_blocked("目标代码生成", failure, source_code, selected_case["path"])

with tab_vm:
    if outputs["vm_res"] is not None:
        st.markdown("### 🖥️ 标准输出")
        if outputs["vm_res"].stdout.strip():
            render_terminal(outputs["vm_res"].stdout, tone="success")
        else:
            st.info("程序正常结束，没有标准输出。")
        st.metric("执行时钟周期", outputs["vm_res"].cycles)
        st.json(outputs["vm_res"].registers)
    else:
        show_blocked("虚拟机执行", failure, source_code, selected_case["path"])

with tab_diag:
    status_rows = [
        {"阶段": stage, **outputs["status"][stage]}
        for stage in STAGES
    ]
    st.dataframe(status_rows, width="stretch", hide_index=True)
    if failure:
        st.subheader(f"失败详情：{failure[0]}")
        render_terminal(diagnostic_text(failure[1], source_code, selected_case["path"]))
        if category == "错误案例":
            st.caption("错误案例用于演示编译器如何在对应阶段发现并定位问题。")
    else:
        st.success("未发现错误，源码已完整执行。")
