"""顶部铭牌、六阶段全景流水线、核心指标卡与安全转义终端组件。"""

from __future__ import annotations

import html as html_lib
import re

import streamlit as st

from src.diagnostic import DiagnosticReporter
from src.pipeline.models import PipelineFailure, PipelineResult, Stage, StageStatus
from visualizer.inspector import DashboardMetrics, extract_dashboard_metrics

# 与干扰图节点填色完全对齐的物理寄存器调色板
REGISTER_PALETTE = ("#ff9999", "#99ccff", "#99ff99", "#ffcc99", "#cc99ff", "#ffff99")


def diagnostic_text(error: Exception, source_code: str, filename: str) -> str:
    """复用统一诊断器，生成带源码上下文与行列光标的纯文本诊断。"""
    return DiagnosticReporter.report_exception(error, source_code, filename)


def render_terminal(text: str, tone: str = "error") -> None:
    """在深色终端面板中逐行展示诊断或标准输出，严格先做 HTML 转义。"""
    # 先对用户源码与输出执行 HTML 实体转义，再包裹高亮标签，杜绝脚本或标签注入。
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
        # 每行使用独立块级容器并保留前置空格，确保列号光标精确对齐且不折行错位。
        lines.append(
            '<div class="terminal-line" '
            'style="display:block;white-space:pre;min-height:1.5em">'
            f"{escaped}</div>"
        )
    body = "".join(lines)
    title = "STDOUT · 虚拟机标准输出" if tone == "success" else "STDERR · 编译与运行诊断"
    # 使用专用 HTML 容器渲染，防止 Markdown 折叠连续空白或吞掉换行。
    st.html(
        f'<div class="terminal"><div class="terminal-head">{title}</div>'
        f'<div class="terminal-body">{body}</div></div>',
    )


def render_masthead(filename: str, optimize: bool, has_failure: bool) -> None:
    """渲染紧凑专业的编译器实验室顶部铭牌与运行状态徽章。"""
    esc_file = html_lib.escape(filename)
    opt_label = "-O 数据流优化开启" if optimize else "-O0 原始直译模式"
    opt_cls = "mc-pill accent" if optimize else "mc-pill"
    if has_failure:
        status_pill = '<span class="mc-pill fail">✕ 阶段诊断拦截</span>'
    else:
        status_pill = '<span class="mc-pill pass">✓ 全流水线就绪</span>'

    st.markdown(
        '<div class="minic-masthead">'
        '<div class="minic-masthead-main">'
        '<span class="minic-eyebrow">MINIC COMPILER LAB · 编译原理可视化工作台</span>'
        "<h1>MiniC 全栈编译流水线与数据流不动点实验室</h1>"
        "<p>源码编辑 → 词法/语法/语义前端 → 三地址码与到达定义/活跃变量不动点分析 → Kempe 图着色寄存器分配 → 虚拟机沙盒</p>"
        "</div>"
        '<div class="minic-badges">'
        f'<span class="mc-pill">{esc_file}</span>'
        f'<span class="{opt_cls}">{opt_label}</span>'
        f"{status_pill}"
        "</div>"
        "</div>",
        unsafe_allow_html=True,
    )


def _combined_backend_stage(outputs: PipelineResult) -> tuple[str, str]:
    """合并目标代码生成与虚拟机执行状态，适配全景六大阶段状态栏。"""
    cg = outputs.stages[Stage.CODEGEN]
    vm = outputs.stages[Stage.VM]
    if cg.status == StageStatus.FAILED:
        return StageStatus.FAILED.value, f"目标码失败：{cg.detail}"
    if vm.status == StageStatus.FAILED:
        return StageStatus.FAILED.value, f"运行异常：{vm.detail}"
    if cg.status == StageStatus.PASSED and vm.status == StageStatus.PASSED:
        asm_n = len(outputs.target_prog.instructions) if outputs.target_prog is not None else 0
        cyc_n = outputs.vm_result.cycles if outputs.vm_result is not None else 0
        return StageStatus.PASSED.value, f"{asm_n} 条汇编 · {cyc_n} 周期"
    if cg.status == StageStatus.PASSED:
        return StageStatus.PENDING.value, cg.detail
    return StageStatus.PENDING.value, cg.detail or "等待前置阶段通过"


def render_stage_overview(outputs: PipelineResult) -> None:
    """渲染顶部六大编译阶段通关状态条（词法→语法→语义→中间代码→数据流优化→目标码与虚拟机）。"""
    panoramic_stages: list[tuple[str, str, str, str]] = [
        (
            "01 · LEX",
            "词法分析",
            outputs.stages[Stage.LEXER].status.value,
            outputs.stages[Stage.LEXER].detail,
        ),
        (
            "02 · AST",
            "语法分析",
            outputs.stages[Stage.PARSER].status.value,
            outputs.stages[Stage.PARSER].detail,
        ),
        (
            "03 · SEM",
            "语义分析",
            outputs.stages[Stage.SEMANTIC].status.value,
            outputs.stages[Stage.SEMANTIC].detail,
        ),
        (
            "04 · TAC",
            "中间代码",
            outputs.stages[Stage.IR].status.value,
            outputs.stages[Stage.IR].detail,
        ),
        (
            "05 · OPT",
            "数据流优化",
            outputs.stages[Stage.OPTIMIZER].status.value,
            outputs.stages[Stage.OPTIMIZER].detail,
        ),
    ]
    backend_status, backend_detail = _combined_backend_stage(outputs)
    panoramic_stages.append(("06 · ASM/VM", "目标码与虚拟机", backend_status, backend_detail))

    badge_map = {
        "通过": ("ok", "✓ 通过"),
        "失败": ("fail", "✕ 失败"),
        "未执行": ("pending", "○ 待执行"),
    }
    cards = []
    for step_code, title, status_val, detail in panoramic_stages:
        cls_name, badge_label = badge_map.get(status_val, ("pending", status_val))
        cards.append(
            f'<div class="stage-card {cls_name}">'
            '<div class="stage-top">'
            f'<span class="stage-step">{html_lib.escape(step_code)}</span>'
            f'<span class="stage-badge {cls_name}">{html_lib.escape(badge_label)}</span>'
            "</div>"
            f'<div class="name">{html_lib.escape(title)}</div>'
            f'<div class="detail">{html_lib.escape(detail or "未执行")}</div>'
            "</div>"
        )
    st.markdown(f'<div class="pipeline-track">{"".join(cards)}</div>', unsafe_allow_html=True)


def render_kpi_dashboard(outputs: PipelineResult, metrics: DashboardMetrics | None = None) -> None:
    """渲染六宫格核心编译指标卡（不产生额外数据表，保持后续表格顺序稳定）。"""
    m = metrics if metrics is not None else extract_dashboard_metrics(outputs)

    # 1. Token 数量
    tok_val = str(m.token_count) if m.token_count is not None else "—"
    tok_sub = "已完成词法扫描（含 EOF）" if m.token_count is not None else "词法阶段未完成"

    # 2. AST 节点数
    ast_val = str(m.ast_node_count) if m.ast_node_count is not None else "—"
    ast_sub = (
        f"顶层语句 {m.top_stmt_count} 条 · 树高 {m.ast_depth} 层"
        if m.ast_node_count is not None
        else "语法阶段未完成"
    )

    # 3. 基本块数
    bb_val = str(m.block_count) if m.block_count is not None else "—"
    if m.block_count is not None and m.raw_block_count is not None and outputs.optimize:
        bb_sub = f"控制流基本块（原始 {m.raw_block_count} → 当前 {m.block_count}）"
    elif m.block_count is not None:
        bb_sub = f"共 {m.block_count} 个控制流基本块"
    else:
        bb_sub = "控制流图尚未生成"

    # 4. TAC 指令精简率
    tac_cls = "kpi-sub"
    if (
        m.opt_tac_count is not None
        and m.raw_tac_count is not None
        and m.tac_reduction_pct is not None
    ):
        tac_val = f"-{m.tac_reduction_pct:.1f}%" if m.tac_reduction_pct > 0 else "0.0%"
        tac_sub = f"{m.raw_tac_count} → {m.opt_tac_count} 条三地址指令"
        if m.tac_reduction_pct > 0:
            tac_cls = "kpi-sub gain"
    elif m.raw_tac_count is not None:
        tac_val = f"{m.raw_tac_count} 条"
        tac_sub = "当前未开启 -O 优化开关"
    else:
        tac_val = "—"
        tac_sub = "中间代码尚未生成"

    # 5. 寄存器压缩比
    reg_cls = "kpi-sub"
    if m.num_vars is not None and m.num_regs is not None and m.reg_compression_pct is not None:
        reg_val = f"{m.num_vars} → {m.num_regs}"
        reg_sub = f"虚拟变量→物理寄存器 (省 {m.reg_compression_pct:.1f}%)"
        if m.reg_compression_pct > 0:
            reg_cls = "kpi-sub gain"
    elif m.num_vars is not None:
        reg_val = f"{m.num_vars} 变量"
        reg_sub = "未启用 Kempe 图着色压缩"
    else:
        reg_val = "—"
        reg_sub = "寄存器分配未执行"

    # 6. VM 执行时钟周期
    vm_cls = "kpi-sub"
    if m.vm_cycles is not None:
        vm_val = f"{m.vm_cycles}"
        if m.saved_cycles is not None and m.cycle_reduction_pct is not None:
            if m.saved_cycles > 0:
                vm_sub = f"较未优化省 {m.saved_cycles} 周期 (-{m.cycle_reduction_pct:.1f}%)"
                vm_cls = "kpi-sub gain"
            elif m.saved_cycles == 0:
                vm_sub = f"与未优化基线同为 {m.raw_vm_cycles} 周期"
            else:
                vm_sub = f"未优化基线 {m.raw_vm_cycles} 周期"
        else:
            vm_sub = "字节码虚拟机指令周期数"
    else:
        vm_val = "—"
        vm_sub = "虚拟机尚未完成执行"

    items = [
        ("Token 数量", tok_val, tok_sub, "kpi-sub"),
        ("AST 节点数", ast_val, ast_sub, "kpi-sub"),
        ("CFG 基本块数", bb_val, bb_sub, "kpi-sub"),
        ("TAC 指令精简率", tac_val, tac_sub, tac_cls),
        ("寄存器压缩比", reg_val, reg_sub, reg_cls),
        ("VM 执行时钟周期", vm_val, vm_sub, vm_cls),
    ]
    cards_html = "".join(
        '<div class="kpi-card">'
        f'<div class="kpi-label">{html_lib.escape(label)}</div>'
        f'<div class="kpi-value">{html_lib.escape(val)}</div>'
        f'<div class="{sub_cls}">{html_lib.escape(sub)}</div>'
        "</div>"
        for label, val, sub, sub_cls in items
    )
    st.markdown(f'<div class="kpi-grid">{cards_html}</div>', unsafe_allow_html=True)


def render_register_legend(reg_map: dict[str, str]) -> None:
    """按物理寄存器分组渲染颜色图例卡片，直观展示变量活跃区间不重叠时的分时复用。"""
    if not reg_map:
        return
    grouped: dict[str, list[str]] = {}
    for var_name, reg_name in sorted(reg_map.items()):
        grouped.setdefault(reg_name, []).append(var_name)

    def reg_sort_key(r: str) -> tuple[int, str]:
        if r.startswith("R") and r[1:].isdigit():
            return (int(r[1:]), r)
        return (999, r)

    cards = []
    for reg_name in sorted(grouped, key=reg_sort_key):
        idx = int(reg_name[1:]) if reg_name.startswith("R") and reg_name[1:].isdigit() else 0
        swatch = REGISTER_PALETTE[idx % len(REGISTER_PALETTE)]
        vars_list = grouped[reg_name]
        reuse_note = f"复用 {len(vars_list)} 个变量" if len(vars_list) > 1 else "独占 1 个变量"
        vars_str = ", ".join(vars_list)
        cards.append(
            '<div class="reg-chip-card">'
            '<div class="reg-chip-head">'
            f'<span class="reg-swatch" style="background:{swatch}"></span>'
            f'<span class="reg-name">{html_lib.escape(reg_name)} · {reuse_note}</span>'
            "</div>"
            f'<div class="reg-vars">{html_lib.escape(vars_str)}</div>'
            "</div>"
        )
    st.markdown(f'<div class="reg-legend-grid">{"".join(cards)}</div>', unsafe_allow_html=True)


def show_blocked(
    stage: Stage,
    failure: PipelineFailure | None,
    source_code: str,
    filename: str,
) -> None:
    """展示当前阶段自身的诊断终端，或说明因前序阶段失败而跳过执行。"""
    if failure and failure.stage == stage:
        st.error(f"{stage.value}失败")
        render_terminal(diagnostic_text(failure.error, source_code, filename))
    else:
        st.info("该阶段尚未执行：前置编译阶段已拦截错误。")
