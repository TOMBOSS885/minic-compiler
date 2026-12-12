"""寄存器分配适配层：变量干扰图、Kempe 图着色映射与分阶段 Pass 贡献明细。"""

from __future__ import annotations

import copy
from dataclasses import dataclass, field
from typing import Any

from src.optimizer.cfg import ControlFlowGraph
from src.optimizer.live_variable import LiveVariableAnalyzer
from src.optimizer.peephole import PeepholeOptimizer
from src.optimizer.reaching_def import ReachingDefinitionsAnalyzer
from src.optimizer.reg_allocator import GraphColoringAllocator, InterferenceGraph
from src.pipeline.models import PipelineResult
from visualizer.adapters.common import extract_raw_target_program, format_set_display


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
    """构造虚拟变量冲突度数、邻居集合与物理寄存器着色映射表行。"""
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
            "物理寄存器": view.reg_map.get(node, "未分配"),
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

    if outputs.tac_raw is None or not outputs.optimize:
        return []

    raw_tac = copy.deepcopy(outputs.tac_raw)
    c0 = len(raw_tac.instructions)
    tac1 = PeepholeOptimizer.optimize_tac(raw_tac)
    c1 = len(tac1.instructions)
    tac2 = ReachingDefinitionsAnalyzer(ControlFlowGraph.build(tac1)).optimize_constant_propagation()
    c2 = len(tac2.instructions)
    tac3 = LiveVariableAnalyzer(ControlFlowGraph.build(tac2)).eliminate_dead_code()
    while True:
        nxt = LiveVariableAnalyzer(ControlFlowGraph.build(tac3)).eliminate_dead_code()
        if len(nxt.instructions) >= len(tac3.instructions):
            break
        tac3 = nxt
    c3 = len(tac3.instructions)
    tac4 = PeepholeOptimizer.optimize_tac(tac3)
    c4 = len(tac4.instructions)
    num_regs = len(set(reg_map.values())) if reg_map else 0

    def fmt_delta(before: int, after: int, unit: str = "条") -> str:
        diff = after - before
        return f"{diff:+d} {unit}" if diff != 0 else "结构改写 / 无增减"

    rows = [
        PassContributionRow(
            stage_name="1. 代数化简与强度削弱 (Peephole)",
            before_count=c0,
            after_count=c1,
            delta_text=fmt_delta(c0, c1),
            detail="消除恒等运算（如 x+0, x*1）并削弱乘幂运算强度",
        ),
        PassContributionRow(
            stage_name="2. 到达定义与常量传播折叠 (Reaching Defs)",
            before_count=c1,
            after_count=c2,
            delta_text=fmt_delta(c1, c2),
            detail="基于前向不动点传播唯一确定常量并编译期折叠算术/关系表达式",
        ),
        PassContributionRow(
            stage_name="3. 活跃变量与链式死代码消除 (Live Vars + DCE)",
            before_count=c2,
            after_count=c3,
            delta_text=fmt_delta(c2, c3),
            detail="基于后向不动点多轮迭代剔除出口不活跃的无副作用死赋值链",
        ),
        PassContributionRow(
            stage_name="4. 二次局部冗余清理 (Post-DCE Peephole)",
            before_count=c3,
            after_count=c4,
            delta_text=fmt_delta(c3, c4),
            detail="清理死代码删除后暴露的相邻冗余跳转与多余拷贝",
        ),
        PassContributionRow(
            stage_name="5. 干扰图构造与 Kempe 图着色分配",
            before_count=num_vars,
            after_count=num_regs,
            delta_text=f"{num_vars} 变量 → {num_regs} 寄存器",
            detail="按活跃冲突边构建干扰图，分时复用物理寄存器 R0..Rk",
        ),
    ]
    if outputs.target_prog is not None:
        raw_asm = extract_raw_target_program(outputs)
        before_asm = len(raw_asm.instructions) if raw_asm is not None else c4
        after_asm = len(outputs.target_prog.instructions)
        rows.append(
            PassContributionRow(
                stage_name="6. 目标汇编生成与后端自移动消除",
                before_count=before_asm,
                after_count=after_asm,
                delta_text=fmt_delta(before_asm, after_asm),
                detail="映射目标机器指令集并消除 MOV Ri, Ri 等寄存器自拷贝",
            )
        )
    return rows
