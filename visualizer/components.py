"""阶段状态和终端组件；只负责展示，不调用编译器。"""

import html as html_lib
import re

import streamlit as st

from src.diagnostic import DiagnosticReporter
from src.pipeline.models import PipelineFailure, PipelineResult, Stage

def diagnostic_text(error: Exception, source_code: str, filename: str) -> str:
    """Format compiler errors with source context and runtime errors plainly."""
    return DiagnosticReporter.report_exception(error, source_code, filename)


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


def render_stage_overview(outputs: PipelineResult) -> None:
    """Show compact colored cards before the detailed tabs."""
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
    """Explain why a stage has no output instead of leaving a blank tab."""
    if failure and failure.stage == stage:
        st.error(f"{stage.value}失败")
        render_terminal(diagnostic_text(failure.error, source_code, filename))
    else:
        st.info("该阶段尚未执行：前面的阶段已经失败。")
