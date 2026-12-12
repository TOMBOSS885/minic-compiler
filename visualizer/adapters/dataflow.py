"""中端数据流分析适配层：控制流图对照、前向到达定义与后向活跃变量/DCE 追踪。"""

from __future__ import annotations

import copy
from dataclasses import dataclass, field
from typing import Any

from src.common.tac import TACOp, TACProgram
from src.optimizer.cfg import ControlFlowGraph
from src.optimizer.live_variable import LiveVariableAnalyzer
from src.optimizer.peephole import PeepholeOptimizer
from src.optimizer.reaching_def import ReachingDefinitionsAnalyzer
from src.pipeline.models import PipelineResult
from visualizer.adapters.common import def_sort_key, extract_raw_cfg, format_set_display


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


def extract_reaching_def_view(outputs: PipelineResult) -> ReachingDefView | None:
    """提取前向到达定义分析追踪数据；优先读取报告字段，缺失时只读重演。"""
    if outputs.tac_raw is None:
        return None

    opt_report: Any = outputs.opt_report
    trace: Any = getattr(opt_report, "reaching_trace", None) if opt_report is not None else None
    if trace is not None:
        return _populate_reaching_tables(_adapt_reaching_trace(trace, outputs))

    # 在副本上构建前向分析所需的控制流图，绝不污染原始中间代码
    working_tac = copy.deepcopy(outputs.tac_raw)
    if outputs.optimize:
        working_tac = PeepholeOptimizer.optimize_tac(working_tac)
    cfg = ControlFlowGraph.build(working_tac)
    return _populate_reaching_tables(_compute_reaching_fallback(cfg))


def _adapt_reaching_trace(trace: Any, outputs: PipelineResult) -> ReachingDefView:
    """适配核心优化器暴露的到达定义追踪对象。"""
    view = ReachingDefView()
    raw_cfg = extract_raw_cfg(outputs)
    pred_map: dict[int, set[int]] = {}
    if raw_cfg is not None:
        pred_map = {bb.block_id: set(bb.predecessors) for bb in raw_cfg.blocks}

    for item in getattr(trace, "definitions", []):
        def_id = int(getattr(item, "def_id", 0))
        label = str(getattr(item, "label", f"d{def_id}"))
        view.definitions.append(
            DefinitionRow(
                label=label,
                variable=str(getattr(item, "variable", "")),
                block_id=int(getattr(item, "block_id", 0)),
                instr_text=str(getattr(item, "instr_text", getattr(item, "instr", ""))),
                constant_val=getattr(item, "constant_val", None),
            )
        )

    for gk in getattr(trace, "block_gen_kill", []):
        bid = int(getattr(gk, "block_id", 0))
        preds = sorted(pred_map.get(bid, set()))
        pred_str = ", ".join(f"BB{p}" for p in preds) if preds else "入口 (无前驱)"
        view.gen_kill_rows.append(
            BlockSetRow(
                block_id=bid,
                neighbors=pred_str,
                first_set=sorted(list(getattr(gk, "gen", [])), key=def_sort_key),
                second_set=sorted(list(getattr(gk, "kill", [])), key=def_sort_key),
            )
        )
        view.block_ids.append(bid)

    view.rpo_order = [int(x) for x in getattr(trace, "rpo_order", view.block_ids)]
    for it in getattr(trace, "iterations", []):
        b_in: dict[int, list[str]] = {}
        b_out: dict[int, list[str]] = {}
        for blk in getattr(it, "blocks", []):
            bid = int(getattr(blk, "block_id", 0))
            b_in[bid] = sorted(list(getattr(blk, "in_set", [])), key=def_sort_key)
            b_out[bid] = sorted(list(getattr(blk, "out_set", [])), key=def_sort_key)
            if bid not in view.block_ids:
                view.block_ids.append(bid)
        view.iterations.append(
            IterationSnapshotRow(
                iteration=int(getattr(it, "iteration", len(view.iterations) + 1)),
                changed=bool(getattr(it, "changed", False)),
                block_in=b_in,
                block_out=b_out,
            )
        )
    view.converged_iterations = int(getattr(trace, "converged_iterations", len(view.iterations)))
    view.block_ids.sort()
    return view


def _compute_reaching_fallback(cfg: ControlFlowGraph) -> ReachingDefView:
    """使用显式位置索引映射纯函数式计算到达定义全过程（不修改任何指令对象）。"""
    view = ReachingDefView()
    loc_to_def: dict[tuple[int, int], int] = {}
    var_to_defs: dict[str, set[int]] = {}
    def_to_var: dict[int, str] = {}

    next_id = 1
    for bb in cfg.blocks:
        view.block_ids.append(bb.block_id)
        for idx, instr in enumerate(bb.instructions):
            defined = instr.get_def()
            if defined:
                cval = (
                    instr.arg1
                    if instr.op == TACOp.ASSIGN_CONST and isinstance(instr.arg1, int)
                    else None
                )
                label = f"d{next_id}"
                loc_to_def[(bb.block_id, idx)] = next_id
                def_to_var[next_id] = defined
                var_to_defs.setdefault(defined, set()).add(next_id)
                view.definitions.append(
                    DefinitionRow(
                        label=label,
                        variable=defined,
                        block_id=bb.block_id,
                        instr_text=str(instr),
                        constant_val=cval,
                    )
                )
                next_id += 1

    gen_bb: dict[int, set[int]] = {}
    kill_bb: dict[int, set[int]] = {}
    for bb in cfg.blocks:
        gen: set[int] = set()
        kill: set[int] = set()
        for idx, _instr in enumerate(bb.instructions):
            did = loc_to_def.get((bb.block_id, idx))
            if did is not None:
                var = def_to_var[did]
                other_defs = var_to_defs.get(var, set()) - {did}
                kill.update(other_defs)
                gen = (gen - other_defs) | {did}
        gen_bb[bb.block_id] = gen
        kill_bb[bb.block_id] = kill
        preds = sorted(bb.predecessors)
        pred_str = ", ".join(f"BB{p}" for p in preds) if preds else "入口 (无前驱)"
        view.gen_kill_rows.append(
            BlockSetRow(
                block_id=bb.block_id,
                neighbors=pred_str,
                first_set=[f"d{d}" for d in sorted(gen)],
                second_set=[f"d{d}" for d in sorted(kill)],
            )
        )

    rpo_blocks = cfg.get_rpo()
    view.rpo_order = [bb.block_id for bb in rpo_blocks]
    in_bb: dict[int, set[int]] = {bb.block_id: set() for bb in cfg.blocks}
    out_bb: dict[int, set[int]] = {bb.block_id: set() for bb in cfg.blocks}

    changed = True
    iteration = 0
    while changed and cfg.blocks:
        changed = False
        iteration += 1
        for bb in rpo_blocks:
            bid = bb.block_id
            new_in: set[int] = set()
            for pid in bb.predecessors:
                new_in.update(out_bb[pid])
            if new_in != in_bb[bid]:
                in_bb[bid] = new_in
            new_out = gen_bb[bid] | (new_in - kill_bb[bid])
            if new_out != out_bb[bid]:
                out_bb[bid] = new_out
                changed = True

        view.iterations.append(
            IterationSnapshotRow(
                iteration=iteration,
                changed=changed,
                block_in={
                    b.block_id: [f"d{d}" for d in sorted(in_bb[b.block_id])] for b in cfg.blocks
                },
                block_out={
                    b.block_id: [f"d{d}" for d in sorted(out_bb[b.block_id])] for b in cfg.blocks
                },
            )
        )

    view.converged_iterations = len(view.iterations)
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


def extract_liveness_view(outputs: PipelineResult) -> LivenessView | None:
    """提取后向活跃变量分析与死代码消除追踪数据；缺失时只读重演。"""
    if outputs.tac_raw is None:
        return None

    opt_report: Any = outputs.opt_report
    trace: Any = getattr(opt_report, "liveness_trace", None) if opt_report is not None else None
    if trace is not None:
        return _populate_liveness_tables(_adapt_liveness_trace(trace, outputs))

    working_tac = copy.deepcopy(outputs.tac_raw)
    if outputs.optimize:
        tac_peep = PeepholeOptimizer.optimize_tac(working_tac)
        cfg1 = ControlFlowGraph.build(tac_peep)
        working_tac = ReachingDefinitionsAnalyzer(cfg1).optimize_constant_propagation()
    cfg_live = ControlFlowGraph.build(working_tac)
    return _populate_liveness_tables(
        _compute_liveness_fallback(cfg_live, working_tac, outputs.optimize)
    )


def _adapt_liveness_trace(trace: Any, outputs: PipelineResult) -> LivenessView:
    """适配核心优化器暴露的活跃变量分析追踪对象。"""
    view = LivenessView()
    succ_map: dict[int, set[int]] = {}
    if outputs.cfg is not None:
        succ_map = {bb.block_id: set(bb.successors) for bb in outputs.cfg.blocks}

    for ud in getattr(trace, "block_use_def", []):
        bid = int(getattr(ud, "block_id", 0))
        succs = sorted(succ_map.get(bid, set()))
        succ_str = ", ".join(f"BB{s}" for s in succs) if succs else "出口 (无后继)"
        uses = getattr(ud, "uses", getattr(ud, "use", []))
        defs = getattr(ud, "defs", getattr(ud, "def_set", []))
        view.use_def_rows.append(
            BlockSetRow(
                block_id=bid,
                neighbors=succ_str,
                first_set=sorted(list(uses)),
                second_set=sorted(list(defs)),
            )
        )
        view.block_ids.append(bid)

    view.po_order = [int(x) for x in getattr(trace, "po_order", view.block_ids)]
    for it in getattr(trace, "iterations", []):
        b_in: dict[int, list[str]] = {}
        b_out: dict[int, list[str]] = {}
        for blk in getattr(it, "blocks", []):
            bid = int(getattr(blk, "block_id", 0))
            b_in[bid] = sorted(list(getattr(blk, "in_set", [])))
            b_out[bid] = sorted(list(getattr(blk, "out_set", [])))
            if bid not in view.block_ids:
                view.block_ids.append(bid)
        view.iterations.append(
            IterationSnapshotRow(
                iteration=int(getattr(it, "iteration", len(view.iterations) + 1)),
                changed=bool(getattr(it, "changed", False)),
                block_in=b_in,
                block_out=b_out,
            )
        )
    view.converged_iterations = int(getattr(trace, "converged_iterations", len(view.iterations)))
    view.eliminated_instructions = [
        str(item) for item in getattr(trace, "eliminated_instructions", [])
    ]
    view.dce_rounds = int(getattr(trace, "dce_rounds", 0))
    view.block_ids.sort()
    return view


def _compute_liveness_fallback(
    cfg: ControlFlowGraph, tac_before_dce: TACProgram, run_dce: bool
) -> LivenessView:
    """只读计算基本块 use/def、后向 PO 不动点迭代及链式死代码消除明细。"""
    view = LivenessView()
    use_bb: dict[int, set[str]] = {}
    def_bb: dict[int, set[str]] = {}

    for bb in cfg.blocks:
        view.block_ids.append(bb.block_id)
        bb_use: set[str] = set()
        bb_def: set[str] = set()
        for instr in bb.instructions:
            for u in instr.get_uses():
                if u not in bb_def:
                    bb_use.add(u)
            defined = instr.get_def()
            if defined and defined not in bb_use:
                bb_def.add(defined)
        use_bb[bb.block_id] = bb_use
        def_bb[bb.block_id] = bb_def
        succs = sorted(bb.successors)
        succ_str = ", ".join(f"BB{s}" for s in succs) if succs else "出口 (无后继)"
        view.use_def_rows.append(
            BlockSetRow(
                block_id=bb.block_id,
                neighbors=succ_str,
                first_set=sorted(bb_use),
                second_set=sorted(bb_def),
            )
        )

    po_blocks = cfg.get_post_order()
    view.po_order = [bb.block_id for bb in po_blocks]
    in_bb: dict[int, set[str]] = {bb.block_id: set() for bb in cfg.blocks}
    out_bb: dict[int, set[str]] = {bb.block_id: set() for bb in cfg.blocks}

    changed = True
    iteration = 0
    while changed and cfg.blocks:
        changed = False
        iteration += 1
        for bb in po_blocks:
            bid = bb.block_id
            new_out: set[str] = set()
            for sid in bb.successors:
                new_out.update(in_bb[sid])
            if new_out != out_bb[bid]:
                out_bb[bid] = new_out
                changed = True
            new_in = use_bb[bid] | (new_out - def_bb[bid])
            if new_in != in_bb[bid]:
                in_bb[bid] = new_in
                changed = True

        view.iterations.append(
            IterationSnapshotRow(
                iteration=iteration,
                changed=changed,
                block_in={b.block_id: sorted(in_bb[b.block_id]) for b in cfg.blocks},
                block_out={b.block_id: sorted(out_bb[b.block_id]) for b in cfg.blocks},
            )
        )

    view.converged_iterations = len(view.iterations)

    if run_dce:
        current_tac = copy.deepcopy(tac_before_dce)
        rounds = 0
        eliminated: list[str] = []
        while True:
            rounds += 1
            round_cfg = ControlFlowGraph.build(current_tac)
            analyzer = LiveVariableAnalyzer(round_cfg)
            stmt_liveness = analyzer.compute_statement_liveness()
            instr_to_block: dict[int, int] = {}
            for bb in round_cfg.blocks:
                for ins in bb.instructions:
                    instr_to_block[id(ins)] = bb.block_id

            kept = []
            removed_this_round = 0
            for instr, _in_v, out_v in stmt_liveness:
                defined = instr.get_def()
                if (
                    defined
                    and defined not in out_v
                    and not instr.may_trap()
                    and instr.op
                    in (TACOp.ASSIGN_CONST, TACOp.ASSIGN_VAR, TACOp.BINARY, TACOp.UNARY)
                ):
                    bid = instr_to_block.get(id(instr), 0)
                    eliminated.append(f"第 {rounds} 轮 · BB{bid}: {instr}")
                    removed_this_round += 1
                else:
                    kept.append(instr)
            current_tac = TACProgram(kept)
            if removed_this_round == 0:
                break
        view.dce_rounds = rounds
        view.eliminated_instructions = eliminated

    return view
