"""课堂数据流推演。轮次或基本块变化时，仅刷新所选分析的推演区域。"""

from __future__ import annotations

from hashlib import sha256
from html import escape

import streamlit as st

from src.optimizer.replay import BlockStep, explain_step
from src.optimizer.trace import LivenessTrace, ReachingDefTrace
from src.pipeline.models import PipelineResult
from visualizer.inspector import format_set_display

Trace = ReachingDefTrace | LivenessTrace


def _focus_graph(trace: Trace, step: BlockStep, iteration: int) -> str:
    """所有边均沿控制流方向绘制，强调本次读取的前驱或后继。"""
    forward = isinstance(trace, ReachingDefTrace)
    bid = step.block.block_id
    sources = {c.block_id: c.iteration for c in step.contributions}
    lines = [
        "digraph Flow {",
        'graph [rankdir=TB, nodesep=0.25, ranksep=0.35, bgcolor="transparent"];',
        'node [shape=box, style="rounded,filled", fontname="Consolas", fontsize=14, '
        'width=0.85, height=0.4, color="#cbd5e1", fillcolor="#f1f5f9", fontcolor="#334155"];',
        'edge [color="#94a3b8", arrowsize=0.7];',
    ]
    for block in trace.blocks:
        n = block.block_id
        style = ""
        if n == bid:
            style = ', fillcolor="#0f4c81", color="#0f4c81", fontcolor="white"'
        elif n in sources:
            style = (
                ', fillcolor="#d8f5ef", color="#087469"'
                if sources[n] == iteration
                else ', fillcolor="#fff2d8", color="#a45a09"'
            )
        lines.append(f'B{n} [label="BB{n}"{style}];')
        for succ in block.successors:
            attrs = ""
            origin, target = (n, succ) if forward else (succ, n)
            if target == bid:
                color = "#087469" if sources[origin] == iteration else "#a45a09"
                attrs = f' [penwidth=2.4, color="{color}"]'
            lines.append(f"B{n} -> B{succ}{attrs};")
    return "\n".join([*lines, "}"])


def _marked_set(values: list[str], previous: list[str]) -> str:
    """保留分析器给出的编号顺序，使用下划线和底色区分较上轮新增的元素。"""
    old = set(previous)
    items = [escape(v) if v in old else f"<mark>{escape(v)}</mark>" for v in values]
    return "{ " + ", ".join(items) + " }" if items else "∅"


def _derivation(trace: Trace, step: BlockStep, iteration: int) -> str:
    """把实际读取的邻块版本代入汇合方程，区分局部不变与全图收敛。"""
    bid = step.block.block_id
    if isinstance(trace, ReachingDefTrace):
        gk = next(row for row in trace.block_gen_kill if row.block_id == bid)
        gen, kill = gk.gen, gk.kill
        src, dst, first, second = "IN", "OUT", "gen", "kill"
        merged, result = step.current.in_set, step.current.out_set
        old_merged, old_result = step.previous.in_set, step.previous.out_set
        direction = "合并前驱的 OUT"
    else:
        ud = next(row for row in trace.block_use_def if row.block_id == bid)
        gen, kill = ud.uses, ud.defs
        src, dst, first, second = "OUT", "IN", "use", "def"
        merged, result = step.current.out_set, step.current.in_set
        old_merged, old_result = step.previous.out_set, step.previous.in_set
        direction = "合并后继的 IN"

    def show(values: list[str] | tuple[str, ...]) -> str:
        return escape(format_set_display(list(values), isinstance(trace, ReachingDefTrace)))

    parts = ['<div class="df-board">', f'<div class="df-action">{direction}</div>']
    for c in step.contributions:
        version = "本轮" if c.iteration == iteration else f"第 {c.iteration} 轮"
        if not c.iteration:
            version = "初始值"
        tone = "now" if c.iteration == iteration else "prior"
        parts.append(
            f'<div class="df-source"><span class="df-tag {tone}">{version}</span>'
            f"<b>{dst}[BB{c.block_id}]</b><span>{show(c.values)}</span></div>"
        )
    if not step.contributions:
        parts.append(
            f'<div class="df-empty">没有{"前驱" if src == "IN" else "后继"}，取空集 ∅</div>'
        )
    parts.append(
        f'<div class="df-result"><b>{src}[BB{bid}]</b><span>= {_marked_set(merged, old_merged)}</span></div>'
        f'<div class="df-action">块内传递 · {first} ∪ ({src} − {second})</div>'
        f'<div class="df-local"><span>{first} = {show(gen)}</span><span>{second} = {show(kill)}</span></div>'
        f'<div class="df-result"><b>{dst}[BB{bid}]</b><span>= {_marked_set(result, old_result)}</span></div>'
    )
    if not trace.iterations[iteration - 1].changed:
        note = "全图 IN 和 OUT 均不变，已达到不动点"
    elif step.current == step.previous:
        note = "此块不变，其他基本块仍有更新"
    else:
        count_in = len(set(step.current.in_set) - set(step.previous.in_set))
        count_out = len(set(step.current.out_set) - set(step.previous.out_set))
        note = f"与{'初始值' if iteration == 1 else '上一轮'}相比，IN 新增 {count_in} 项，OUT 新增 {count_out} 项"
    parts.append(f'<div class="df-note">{note}</div>')
    if isinstance(trace, ReachingDefTrace):
        added = set(merged) - set(old_merged)
        # 循环头自身生成的定义可能沿回边重新进入 IN，却早已在 OUT 中。
        existing = added.intersection(old_result, result)
        if added:
            labels = "　".join(
                f'<span title="{escape(d.instr_text)}">{escape(d.label)} → {escape(d.variable)}</span>'
                for d in trace.definitions
                if d.label in added
            )
            parts.append(f'<div class="df-labels"><b>IN 新增</b>　{labels}</div>')
        if existing:
            parts.append(f'<div class="df-labels">{show(sorted(existing))} 已在上轮 OUT 中。</div>')
    parts.append("</div>")
    return "".join(parts)


def _statement_table(step: BlockStep, forward: bool) -> str:
    """语句以实际传递方向排列，长集合换行，保留块内原始行号。"""
    headers = ("gen", "kill", "IN", "OUT") if forward else ("use", "def", "OUT", "IN")
    parts = [
        '<div class="df-table" tabindex="0" role="region" aria-label="逐条 TAC 推演">'
        "<table><thead><tr><th>行</th><th>三地址码</th>",
        *(f"<th>{name}</th>" for name in headers),
        "</tr></thead><tbody>",
    ]
    for row in step.statements:
        a, b = (row.in_set, row.out_set) if forward else (row.out_set, row.in_set)
        text = escape(row.statement.text)
        if not forward and row.statement.may_trap:
            text += '<span class="df-warning">保留除零检查</span>'
        parts.append(f"<tr><td>{row.index}</td><td>{text}</td>")
        for values in (row.generated, row.killed, a, b):
            content = escape(format_set_display(list(values), forward))
            parts.append(f"<td>{content}</td>")
        parts.append("</tr>")
    return "".join([*parts, "</tbody></table></div>"])


@st.fragment
def render_replay(trace: Trace, outputs: PipelineResult) -> None:
    """按程序和分析方向隔离控件，切换源码后从第一轮重新开始。"""
    if not getattr(trace, "blocks", None) or not trace.iterations:
        return
    forward = isinstance(trace, ReachingDefTrace)
    direction = "前向" if forward else "后向"
    order = trace.rpo_order if isinstance(trace, ReachingDefTrace) else trace.po_order
    blocks = {b.block_id: b for b in trace.blocks}
    prefix = "reach" if forward else "live"
    digest = sha256(outputs.source_code.encode("utf-8")).hexdigest()[:12]
    key = f"{prefix}_{outputs.optimize}_{digest}"
    # 优先定位下一轮仍会收到信息的块，便于固定在循环头观察回边。
    positions = {bid: index for index, bid in enumerate(order)}
    focus = order[0]
    for bid in order:
        neighbors = blocks[bid].predecessors if forward else blocks[bid].successors
        if any(positions[n] >= positions[bid] for n in neighbors):
            focus = bid
            break
        if len(neighbors) > 1 and focus == order[0]:
            focus = bid
    stage = "局部化简后 · 常量传播前" if forward else "常量传播后 · 首次死代码消除前"
    if not outputs.optimize:
        stage = "原始 TAC · 仅分析"
    method = "逆后序 RPO" if forward else "后序 PO"
    phase, rounds = st.columns([0.44, 0.56], vertical_alignment="bottom")
    with phase:
        bid = st.selectbox(
            f"{direction}基本块",
            order,
            index=order.index(focus),
            format_func=lambda n: f"BB{n}  ·  {len(blocks[n].statements)} 条 TAC",
            key=f"{key}_block",
        )
    with rounds:
        options = list(range(1, len(trace.iterations) + 1))
        if len(options) <= 4:
            selected = st.segmented_control(
                f"{direction}迭代轮次",
                options,
                default=1,
                required=True,
                format_func=lambda i: f"第 {i} 轮",
                key=f"{key}_round",
                width="stretch",
            )
            iteration = selected if isinstance(selected, int) else 1
        else:
            iteration = st.slider(f"{direction}迭代轮次", 1, len(options), key=f"{key}_round")
    step = explain_step(trace, iteration, bid)
    sequence = " → ".join(f"<strong>BB{n}</strong>" if n == bid else f"BB{n}" for n in order)
    st.html(f'<div class="df-order"><span>{stage}</span><span>{method}　{sequence}</span></div>')
    graph, calculation = st.columns([0.33, 0.67])
    with graph:
        st.graphviz_chart(_focus_graph(trace, step, iteration), width="stretch", height=235)
        st.caption(
            "深蓝表示选中块。箭头沿控制流方向，粗线标出本次汇合所用的边。下划线表示新增元素。"
        )
    with calculation:
        st.html(_derivation(trace, step, iteration))
    instruction_order = "从上到下，先算 IN" if forward else "从下到上，先算 OUT"
    st.html(
        f'<div class="df-heading"><strong>BB{bid} 逐条推演</strong>'
        f"<span>第 {iteration} 轮 · {instruction_order}，行号按块内原顺序</span></div>"
        + _statement_table(step, forward)
    )
