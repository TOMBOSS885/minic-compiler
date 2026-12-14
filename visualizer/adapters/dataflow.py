"""中端数据流分析适配层：控制流图对照、前向到达定义与后向活跃变量/DCE 追踪。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from src.optimizer.live_variable import LiveVariableAnalyzer
from src.optimizer.pass_manager import Optimizer
from src.optimizer.reaching_def import ReachingDefinitionsAnalyzer
from src.optimizer.trace import DataflowIteration, LivenessTrace, ReachingDefTrace
from src.pipeline.models import PipelineResult
from visualizer.adapters.common import extract_raw_cfg, format_set_display


@dataclass
class CFGView:
    """基本块控制流图及优化前后拓扑对比的展示模型。"""

    block_count: int = 0
    active_instr_count: int = 0
    active_dot: str = ""
    has_comparison: bool = False
    raw_block_count: int | None = None
    raw_instr_count: int | None = None
    raw_dot: str | None = None
    topology_rows: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class DefinitionRow:
    """到达定义分析中单条定义点的展示模型。"""

    label: str
    variable: str
    block_id: int
    instr_text: str
    constant_val: int | None = None


@dataclass
class BlockSetRow:
    """基本块局部属性集合（gen/kill 或 use/def）的展示模型。"""

    block_id: int
    neighbors: str
    first_set: list[str]
    second_set: list[str]


@dataclass
class IterationSnapshotRow:
    """单轮不动点迭代中各基本块 IN/OUT 状态的展示模型。"""

    iteration: int
    changed: bool
    block_in: dict[int, list[str]]
    block_out: dict[int, list[str]]


@dataclass
class ReachingDefView:
    """前向到达定义分析的完整教学追踪视图数据。"""

    definitions: list[DefinitionRow] = field(default_factory=list)
    gen_kill_rows: list[BlockSetRow] = field(default_factory=list)
    rpo_order: list[int] = field(default_factory=list)
    iterations: list[IterationSnapshotRow] = field(default_factory=list)
    converged_iterations: int = 0
    block_ids: list[int] = field(default_factory=list)
    definition_table_rows: list[dict[str, str]] = field(default_factory=list)
    gen_kill_table_rows: list[dict[str, str]] = field(default_factory=list)
    iteration_table_rows: list[dict[str, str]] = field(default_factory=list)
    trace: ReachingDefTrace | None = None


@dataclass
class LivenessView:
    """后向活跃变量分析与死代码消除的完整教学追踪视图数据。"""

    use_def_rows: list[BlockSetRow] = field(default_factory=list)
    po_order: list[int] = field(default_factory=list)
    iterations: list[IterationSnapshotRow] = field(default_factory=list)
    converged_iterations: int = 0
    eliminated_instructions: list[str] = field(default_factory=list)
    dce_rounds: int = 0
    block_ids: list[int] = field(default_factory=list)
    use_def_table_rows: list[dict[str, str]] = field(default_factory=list)
    iteration_table_rows: list[dict[str, str]] = field(default_factory=list)
    trace: LivenessTrace | None = None


def extract_cfg_view(outputs: PipelineResult) -> CFGView | None:
    """提取当前控制流图、优化前后对照及基本块前驱/后继拓扑表。"""
    if outputs.cfg is None:
        return None
    active_cfg = outputs.cfg
    raw_cfg = extract_raw_cfg(outputs)
    has_comparison = outputs.tac_opt is not None and raw_cfg is not None

    topology_rows = [
        {
            "基本块": f"BB{bb.block_id}",
            "前驱 pred(B)": (
                ", ".join(f"BB{p}" for p in sorted(bb.predecessors))
                if bb.predecessors
                else "∅ (入口)"
            ),
            "后继 succ(B)": (
                ", ".join(f"BB{s}" for s in sorted(bb.successors)) if bb.successors else "∅ (出口)"
            ),
            "指令数": len(bb.instructions),
            "首指令 (Leader)": str(bb.get_leader()) if bb.get_leader() else "—",
            "尾指令 (Terminator)": str(bb.get_terminator()) if bb.get_terminator() else "—",
        }
        for bb in active_cfg.blocks
    ]

    return CFGView(
        block_count=len(active_cfg.blocks),
        active_instr_count=sum(len(b.instructions) for b in active_cfg.blocks),
        active_dot=active_cfg.to_dot(),
        has_comparison=has_comparison,
        raw_block_count=len(raw_cfg.blocks) if raw_cfg is not None else None,
        raw_instr_count=(
            sum(len(b.instructions) for b in raw_cfg.blocks) if raw_cfg is not None else None
        ),
        raw_dot=raw_cfg.to_dot() if has_comparison and raw_cfg is not None else None,
        topology_rows=topology_rows,
    )


def _populate_reaching_tables(view: ReachingDefView) -> ReachingDefView:
    """将到达定义结构化数据装配为直接可供视图渲染的表格行。"""
    view.definition_table_rows = [
        {
            "编号": d.label,
            "变量": d.variable,
            "基本块": f"BB{d.block_id}",
            "定义语句": d.instr_text,
            "常量值": str(d.constant_val) if d.constant_val is not None else "非常量表达式",
        }
        for d in view.definitions
    ]
    view.gen_kill_table_rows = [
        {
            "基本块": f"BB{row.block_id}",
            "前驱 pred(B)": row.neighbors,
            "gen[B]": format_set_display(row.first_set, is_def_id=True),
            "kill[B]": format_set_display(row.second_set, is_def_id=True),
        }
        for row in view.gen_kill_rows
    ]
    iter_rows: list[dict[str, str]] = []
    for snap in view.iterations:
        row_dict: dict[str, str] = {
            "迭代轮次": f"第 {snap.iteration} 轮",
            "收敛状态": "🔄 集合更新" if snap.changed else "✅ 不动点收敛",
        }
        for bid in view.block_ids:
            row_dict[f"BB{bid} · IN"] = format_set_display(
                snap.block_in.get(bid, []), is_def_id=True
            )
            row_dict[f"BB{bid} · OUT"] = format_set_display(
                snap.block_out.get(bid, []), is_def_id=True
            )
        iter_rows.append(row_dict)
    view.iteration_table_rows = iter_rows
    return view


def _populate_liveness_tables(view: LivenessView) -> LivenessView:
    """将活跃变量分析结构化数据装配为直接可供视图渲染的表格行。"""
    view.use_def_table_rows = [
        {
            "基本块": f"BB{row.block_id}",
            "后继 succ(B)": row.neighbors,
            "use[B] (生成活性)": format_set_display(row.first_set),
            "def[B] (截断活性)": format_set_display(row.second_set),
        }
        for row in view.use_def_rows
    ]
    iter_rows: list[dict[str, str]] = []
    for snap in view.iterations:
        row_dict: dict[str, str] = {
            "迭代轮次": f"第 {snap.iteration} 轮",
            "收敛状态": "🔄 活性回传" if snap.changed else "✅ 不动点收敛",
        }
        for bid in view.block_ids:
            row_dict[f"BB{bid} · OUT"] = format_set_display(snap.block_out.get(bid, []))
            row_dict[f"BB{bid} · IN"] = format_set_display(snap.block_in.get(bid, []))
        iter_rows.append(row_dict)
    view.iteration_table_rows = iter_rows
    return view


def _iteration_rows(iterations: list[DataflowIteration]) -> list[IterationSnapshotRow]:
    """直接使用核心分析器已排序的轮末结果，不在 UI 重新求不动点。"""
    return [
        IterationSnapshotRow(
            it.iteration,
            it.changed,
            {b.block_id: list(b.in_set) for b in it.blocks},
            {b.block_id: list(b.out_set) for b in it.blocks},
        )
        for it in iterations
    ]


def _neighbors(ids: tuple[int, ...] | None, empty: str) -> str:
    """旧版追踪没有边信息时明确标为未知，避免误用其他阶段的控制流图。"""
    if ids is None:
        return "未记录"
    return ", ".join(f"BB{bid}" for bid in ids) or empty


def extract_reaching_def_view(outputs: PipelineResult) -> ReachingDefView | None:
    """读取首轮常量传播前的分析图。未优化时在原始 CFG 上只运行分析。"""
    if outputs.tac_raw is None:
        return None
    trace = outputs.opt_report.reaching_trace if outputs.opt_report else None
    if trace is None:
        if outputs.optimize:
            trace = Optimizer().optimize(outputs.tac_raw)[2].reaching_trace
        else:
            cfg = extract_raw_cfg(outputs)
            assert cfg is not None
            analyzer = ReachingDefinitionsAnalyzer(cfg)
            analyzer.run_fixed_point_analysis()
            trace = analyzer.last_trace
    assert trace is not None
    preds = {b.block_id: b.predecessors for b in getattr(trace, "blocks", [])}
    return _populate_reaching_tables(
        ReachingDefView(
            trace=trace,
            definitions=[
                DefinitionRow(d.label, d.variable, d.block_id, d.instr_text, d.constant_val)
                for d in trace.definitions
            ],
            gen_kill_rows=[
                BlockSetRow(
                    row.block_id,
                    _neighbors(preds.get(row.block_id), "无前驱"),
                    list(row.gen),
                    list(row.kill),
                )
                for row in trace.block_gen_kill
            ],
            block_ids=[b.block_id for b in trace.block_gen_kill],
            rpo_order=list(trace.rpo_order),
            iterations=_iteration_rows(trace.iterations),
            converged_iterations=trace.converged_iterations,
        )
    )


def extract_liveness_view(outputs: PipelineResult) -> LivenessView | None:
    """使用首次 DCE 时的分析图和所有删除记录，避免误用最终 CFG 的后继关系。"""
    if outputs.tac_raw is None:
        return None
    trace = outputs.opt_report.liveness_trace if outputs.opt_report else None
    if trace is None:
        if outputs.optimize:
            trace = Optimizer().optimize(outputs.tac_raw)[2].liveness_trace
        else:
            cfg = extract_raw_cfg(outputs)
            assert cfg is not None
            analyzer = LiveVariableAnalyzer(cfg)
            analyzer.run_fixed_point_analysis()
            trace = analyzer.last_trace
    assert trace is not None
    successors = {b.block_id: b.successors for b in getattr(trace, "blocks", [])}
    return _populate_liveness_tables(
        LivenessView(
            trace=trace,
            use_def_rows=[
                BlockSetRow(
                    row.block_id,
                    _neighbors(successors.get(row.block_id), "无后继"),
                    list(row.uses),
                    list(row.defs),
                )
                for row in trace.block_use_def
            ],
            block_ids=[b.block_id for b in trace.block_use_def],
            po_order=list(trace.po_order),
            iterations=_iteration_rows(trace.iterations),
            converged_iterations=trace.converged_iterations,
            eliminated_instructions=list(trace.eliminated_instructions),
            dce_rounds=trace.dce_rounds,
        )
    )
