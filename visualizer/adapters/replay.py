"""从优化器快照选取课堂推演的基本块，生成带传播方向的控制流图。"""

from __future__ import annotations

from src.optimizer.replay import BlockStep as BlockStep
from src.optimizer.replay import explain_step as explain_step
from src.optimizer.trace import LivenessTrace
from src.optimizer.trace import ReachingDefTrace as ReachingDefTrace

Trace = ReachingDefTrace | LivenessTrace


def focus_graph(trace: Trace, step: BlockStep, iteration: int) -> str:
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


def default_block(trace: Trace) -> int:
    """优先选取含回边的基本块，其次是汇合点。"""
    forward = isinstance(trace, ReachingDefTrace)
    order = trace.rpo_order if isinstance(trace, ReachingDefTrace) else trace.po_order
    blocks = {b.block_id: b for b in trace.blocks}
    positions = {bid: index for index, bid in enumerate(order)}
    focus = order[0]
    for bid in order:
        neighbors = blocks[bid].predecessors if forward else blocks[bid].successors
        if any(positions[n] >= positions[bid] for n in neighbors):
            focus = bid
            break
        if len(neighbors) > 1 and focus == order[0]:
            focus = bid
    return focus
