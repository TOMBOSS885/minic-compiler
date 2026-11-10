"""阶段状态和终端组件；只负责展示，不调用编译器。"""

import html as html_lib
import re

import streamlit as st

from src.diagnostic import DiagnosticReporter
from src.pipeline.models import PipelineFailure, PipelineResult, Stage

def diagnostic_text(error: Exception, source_code: str, filename: str) -> str:
    """复用统一诊断器，生成带源码上下文的可读错误文本。"""
    return DiagnosticReporter.report_exception(error, source_code, filename)


def render_terminal(text: str, tone: str = "error") -> None:
    """在彩色终端面板中逐行展示诊断或程序输出。"""
    # 先转义用户源码，再添加颜色标签，防止源码中的 HTML 被执行。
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
        # 每行使用独立块并保留空格，避免诊断源码与指针合并到同一行。
        # 长路径不折行，由外层面板提供横向滚动。
        lines.append(
            '<div class="terminal-line" '
            'style="display:block;white-space:pre;min-height:1.5em">'
            f'{escaped}</div>'
        )
    body = "".join(lines)
    title = "STDOUT · 程序输出" if tone == "success" else "STDERR · 错误诊断"
    # 使用专用 HTML 渲染器，避免 Markdown 压缩换行与缩进。
    st.html(
        f'<div class="terminal"><div class="terminal-head">{title}</div>'
        f'<div class="terminal-body">{body}</div></div>',
    )


def render_stage_overview(outputs: PipelineResult) -> None:
    """在详细标签页前显示各阶段的状态卡片。"""
    cards = []
    for stage in Stage:
        status = outputs.stages[stage]
        status_name = status.status.value
        card_class = {"通过": "ok", "失败": "fail", "未执行": "pending"}.get(
            status_name, "pending"
        )
        cards.append(
            f'<div class="stage-card {card_class}">'
            f'<div class="name">{html_lib.escape(stage.value)} · {html_lib.escape(status_name)}</div>'
            f'<div class="detail">{html_lib.escape(status.detail)}</div>'
            "</div>"
        )
    st.markdown(f'<div class="stage-grid">{"".join(cards)}</div>', unsafe_allow_html=True)


def show_blocked(
    stage: Stage,
    failure: PipelineFailure | None,
    source_code: str,
    filename: str,
) -> None:
    """说明当前阶段失败或因前序错误未执行的原因。"""
    if failure and failure.stage == stage:
        st.error(f"{stage.value}失败")
        render_terminal(diagnostic_text(failure.error, source_code, filename))
    else:
        st.info("该阶段尚未执行：前面的阶段已经失败。")
