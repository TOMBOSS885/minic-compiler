"""寄存器分配适配层：变量干扰图、Kempe 图着色映射与分阶段 Pass 贡献明细。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from src.optimizer.reg_allocator import GraphColoringAllocator, InterferenceGraph
from src.pipeline.models import PipelineResult
from visualizer.adapters.common import format_set_display


@dataclass
class PassContributionRow:
    """单个编译优化 Pass 的前后指令数与贡献说明。"""

    stage_name: str
    before_count: int
    after_count: int
    delta_text: str
    detail: str


@dataclass
class RegAllocView:
    """干扰图与 Kempe 图着色寄存器分配视图数据。"""

    interference_dot: str = ""
    nodes: list[str] = field(default_factory=list)
    edges: list[tuple[str, str]] = field(default_factory=list)
    simplify_stack: list[str] = field(default_factory=list)
    reg_map: dict[str, str] = field(default_factory=dict)
    is_preview_allocation: bool = False
    pass_rows: list[PassContributionRow] = field(default_factory=list)
    allocation_table_rows: list[dict[str, Any]] = field(default_factory=list)
    pass_table_rows: list[dict[str, Any]] = field(default_factory=list)


def _compute_kempe_simplify_stack(graph: InterferenceGraph) -> list[str]:
    """只读重演 Kempe 启发式化简压栈顺序，供寄存器分配教学展示。"""
    nodes = set(graph.nodes)
    adj = {n: set(graph.adj.get(n, set())) for n in nodes}
    k = max(len(nodes), 1)
    remaining = set(nodes)
    stack: list[str] = []
    while remaining:
        candidate = None
        for node in sorted(remaining):
            if len(adj[node] & remaining) < k:
                candidate = node
                break
        if candidate is None:
            candidate = min(remaining, key=lambda n: (len(adj[n] & remaining), n))
        remaining.remove(candidate)
        stack.append(candidate)
    return stack


def _build_allocation_table_rows(view: RegAllocView) -> list[dict[str, Any]]:
    """构造虚拟变量冲突度数、邻居集合与虚拟寄存器着色映射表行。"""
    if not view.nodes:
        return []
    adj_lookup: dict[str, list[str]] = {n: [] for n in view.nodes}
    for u, v in view.edges:
        adj_lookup.setdefault(u, []).append(v)
        adj_lookup.setdefault(v, []).append(u)
    pop_order = list(reversed(view.simplify_stack))
    order_map = {n: idx + 1 for idx, n in enumerate(pop_order)}
    return [
        {
            "虚拟变量": node,
            "虚拟寄存器": view.reg_map.get(node, "未分配"),
            "冲突度数": len(adj_lookup.get(node, [])),
            "同时活跃冲突邻居": format_set_display(adj_lookup.get(node, [])),
            "弹栈着色顺位": f"#{order_map.get(node, 0)}",
        }
        for node in view.nodes
    ]


def extract_reg_alloc_view(outputs: PipelineResult) -> RegAllocView | None:
    """提取干扰图、Kempe 着色映射与分阶段优化贡献统计。"""
    if outputs.cfg is None:
        return None

    view = RegAllocView()
    opt_report: Any = outputs.opt_report
    graph = InterferenceGraph.build_from_cfg(outputs.cfg)

    reg_trace: Any = (
        getattr(opt_report, "reg_alloc_trace", None) if opt_report is not None else None
    )
    if reg_trace is not None:
        view.nodes = sorted(list(getattr(reg_trace, "nodes", [])))
        raw_edges = getattr(reg_trace, "edges", [])
        view.edges = sorted(
            [(str(u), str(v)) if str(u) <= str(v) else (str(v), str(u)) for u, v in raw_edges]
        )
        view.simplify_stack = [str(n) for n in getattr(reg_trace, "simplify_stack", [])]
        view.reg_map = dict(getattr(reg_trace, "reg_map", outputs.reg_map or {}))
    else:
        view.nodes = sorted(graph.nodes)
        seen_edges: set[tuple[str, str]] = set()
        for u in sorted(graph.nodes):
            for v in sorted(graph.adj.get(u, set())):
                edge = (u, v) if u <= v else (v, u)
                seen_edges.add(edge)
        view.edges = sorted(seen_edges)
        view.simplify_stack = _compute_kempe_simplify_stack(graph)
        if outputs.reg_map is not None:
            view.reg_map = dict(outputs.reg_map)
        else:
            view.reg_map = GraphColoringAllocator(graph).allocate()
            view.is_preview_allocation = True

    reported_dot = (
        str(getattr(opt_report, "interference_dot", "")) if opt_report is not None else ""
    )
    view.interference_dot = reported_dot if reported_dot.strip() else graph.to_dot(view.reg_map)
    view.pass_rows = _extract_pass_contributions(outputs, len(view.nodes), view.reg_map)
    view.allocation_table_rows = _build_allocation_table_rows(view)
    view.pass_table_rows = [
        {
            "优化 Pass 阶段": row.stage_name,
            "输入规模": row.before_count,
            "输出规模": row.after_count,
            "优化收益": row.delta_text,
            "工程职责说明": row.detail,
        }
        for row in view.pass_rows
    ]
    return view


def _extract_pass_contributions(
    outputs: PipelineResult, num_vars: int, reg_map: dict[str, str]
) -> list[PassContributionRow]:
    """提取或只读计算优化流水线各个 Pass 的指令消减贡献。"""
    opt_report: Any = outputs.opt_report
    reported_stats: Any = (
        getattr(opt_report, "pass_stats", None) if opt_report is not None else None
    )
    if reported_stats:
        rows: list[PassContributionRow] = []
        for stat in reported_stats:
            s_name = str(getattr(stat, "name", "优化阶段"))
            before = int(getattr(stat, "before_count", 0))
            after = int(getattr(stat, "after_count", 0))
            diff = after - before
            if "着色" in s_name or "寄存器" in s_name:
                fallback_regs = len(set(reg_map.values())) if reg_map else 0
                n_vars = int(getattr(opt_report, "num_vars", num_vars))
                n_regs = int(getattr(opt_report, "num_regs", fallback_regs))
                before = n_vars
                after = n_regs
                delta_str = f"{n_vars} 变量 → {n_regs} 寄存器"
            else:
                delta_str = f"{diff:+d} 条" if diff != 0 else "结构改写 / 无增减"
            rows.append(
                PassContributionRow(
                    stage_name=s_name,
                    before_count=before,
                    after_count=after,
                    delta_text=delta_str,
                    detail=str(getattr(stat, "detail", "")),
                )
            )
        return rows

    # A1：pass_stats 是唯一事实源；缺失时返回空，不在适配层重跑优化器。
    return []
