"""只读编译指标提取、数据流迭代回退计算与内存级验收产物打包器。"""

from __future__ import annotations

import copy
import io
import zipfile
from dataclasses import dataclass, field
from typing import Any

from src.codegen.code_generator import CodeGenerator
from src.codegen.target_instr import TargetProgram
from src.common.ast_nodes import ASTNode
from src.common.tac import TACOp, TACProgram
from src.optimizer.cfg import ControlFlowGraph
from src.optimizer.live_variable import LiveVariableAnalyzer
from src.optimizer.peephole import PeepholeOptimizer
from src.optimizer.reaching_def import ReachingDefinitionsAnalyzer
from src.optimizer.reg_allocator import GraphColoringAllocator, InterferenceGraph
from src.parser.ast_printer import ASTPrinter
from src.pipeline.models import PipelineResult
from src.vm.virtual_machine import VirtualMachine


def _def_sort_key(label: str) -> tuple[int, str]:
    """按定义点编号数值排序，保证 d2 排在 d10 之前。"""
    if label.startswith("d") and label[1:].isdigit():
        return (int(label[1:]), label)
    return (999_999, label)


def _format_set(items: list[str] | set[str], is_def_id: bool = False) -> str:
    """将集合格式化为课堂板书风格的花括号或空集符号。"""
    if not items:
        return "∅"
    ordered = sorted(items, key=_def_sort_key) if is_def_id else sorted(items)
    return "{ " + ", ".join(ordered) + " }"


def count_ast_nodes(root: ASTNode | None) -> tuple[int, int]:
    """递归统计抽象语法树的总节点数与最大树深。"""
    if root is None:
        return 0, 0

    def walk(node: ASTNode) -> tuple[int, int]:
        children = ASTPrinter._get_children(node)
        if not children:
            return 1, 1
        total = 1
        max_child_depth = 0
        for child in children:
            child_count, child_depth = walk(child)
            total += child_count
            if child_depth > max_child_depth:
                max_child_depth = child_depth
        return total, 1 + max_child_depth

    return walk(root)


@dataclass
class DashboardMetrics:
    """顶部核心指标仪表盘所需的结构化编译度量数据。"""

    token_count: int | None = None
    ast_node_count: int | None = None
    ast_depth: int = 0
    top_stmt_count: int = 0
    scope_count: int | None = None
    symbol_count: int | None = None
    block_count: int | None = None
    raw_block_count: int | None = None
    raw_tac_count: int | None = None
    opt_tac_count: int | None = None
    tac_reduction_pct: float | None = None
    num_vars: int | None = None
    num_regs: int | None = None
    reg_compression_pct: float | None = None
    vm_cycles: int | None = None
    raw_vm_cycles: int | None = None
    saved_cycles: int | None = None
    cycle_reduction_pct: float | None = None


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
    """单轮不动点迭代中单个基本块或整轮状态的展示模型。"""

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


def _compute_baseline_cycles(outputs: PipelineResult) -> int | None:
    """读取或安全回退计算未优化基线程序的虚拟机执行时钟周期。"""
    opt_report: Any = outputs.opt_report
    reported_raw = getattr(outputs, "raw_vm_cycles", None)
    if isinstance(reported_raw, int):
        return reported_raw
    if opt_report is not None:
        report_cycles = getattr(opt_report, "raw_cycles", None)
        if isinstance(report_cycles, int):
            return report_cycles

    if (
        outputs.optimize
        and outputs.vm_result is not None
        and outputs.vm_result.halted_normally
        and outputs.tac_raw is not None
    ):
        try:
            raw_copy = copy.deepcopy(outputs.tac_raw)
            raw_target = CodeGenerator(None).generate(raw_copy)
            raw_exec = VirtualMachine().run(raw_target)
            if raw_exec.halted_normally:
                return raw_exec.cycles
        except (RuntimeError, TimeoutError, ValueError):
            return None
    return None


def extract_dashboard_metrics(outputs: PipelineResult) -> DashboardMetrics:
    """从流水线结果提取顶部 6 大核心 KPI 指标，缺失字段优雅降级。"""
    metrics = DashboardMetrics()
    if outputs.tokens is not None:
        metrics.token_count = len(outputs.tokens)
    if outputs.ast is not None:
        node_count, depth = count_ast_nodes(outputs.ast)
        metrics.ast_node_count = node_count
        metrics.ast_depth = depth
        metrics.top_stmt_count = len(outputs.ast.statements)
    if outputs.symbol_table is not None:
        metrics.scope_count = len(outputs.symbol_table.all_scopes)
        metrics.symbol_count = sum(len(scope.symbols) for scope in outputs.symbol_table.all_scopes)
    if outputs.cfg is not None:
        metrics.block_count = len(outputs.cfg.blocks)
    if outputs.tac_raw is not None:
        metrics.raw_tac_count = len(outputs.tac_raw.instructions)
        cfg_raw = extract_raw_cfg(outputs)
        if cfg_raw is not None:
            metrics.raw_block_count = len(cfg_raw.blocks)

    if outputs.tac_opt is not None and outputs.opt_report is not None:
        metrics.opt_tac_count = len(outputs.tac_opt.instructions)
        raw_c = outputs.opt_report.raw_count
        opt_c = outputs.opt_report.opt_count
        metrics.tac_reduction_pct = ((raw_c - opt_c) / raw_c * 100.0) if raw_c > 0 else 0.0
        metrics.num_vars = outputs.opt_report.num_vars
        metrics.num_regs = outputs.opt_report.num_regs
        metrics.reg_compression_pct = (
            ((metrics.num_vars - metrics.num_regs) / metrics.num_vars * 100.0)
            if metrics.num_vars > 0
            else 0.0
        )
    elif outputs.cfg is not None:
        ig = InterferenceGraph.build_from_cfg(outputs.cfg)
        metrics.num_vars = len(ig.nodes)

    if outputs.vm_result is not None:
        metrics.vm_cycles = outputs.vm_result.cycles
        raw_cycles = _compute_baseline_cycles(outputs)
        if raw_cycles is not None:
            metrics.raw_vm_cycles = raw_cycles
            metrics.saved_cycles = raw_cycles - outputs.vm_result.cycles
            metrics.cycle_reduction_pct = (
                (metrics.saved_cycles / raw_cycles * 100.0) if raw_cycles > 0 else 0.0
            )

    return metrics


def extract_raw_cfg(outputs: PipelineResult) -> ControlFlowGraph | None:
    """获取优化前原始控制流图；若核心未挂载则基于副本只读构建。"""
    cfg_raw: Any = getattr(outputs, "cfg_raw", None)
    if isinstance(cfg_raw, ControlFlowGraph):
        return cfg_raw
    if outputs.tac_raw is not None:
        return ControlFlowGraph.build(copy.deepcopy(outputs.tac_raw))
    return None


def extract_raw_target_program(outputs: PipelineResult) -> TargetProgram | None:
    """获取未优化基线目标汇编；若核心未挂载则在副本上只读生成。"""
    raw_prog: Any = getattr(outputs, "target_prog_raw", None)
    if isinstance(raw_prog, TargetProgram):
        return raw_prog
    if outputs.optimize and outputs.tac_raw is not None:
        return CodeGenerator(None).generate(copy.deepcopy(outputs.tac_raw))
    return None


def extract_reaching_def_view(outputs: PipelineResult) -> ReachingDefView | None:
    """提取前向到达定义分析追踪数据；优先读取报告字段，缺失时只读重演。"""
    if outputs.tac_raw is None:
        return None

    opt_report: Any = outputs.opt_report
    trace: Any = getattr(opt_report, "reaching_trace", None) if opt_report is not None else None
    if trace is not None:
        return _adapt_reaching_trace(trace, outputs)

    # 在副本上构建前向分析所需的控制流图，绝不污染原始中间代码
    working_tac = copy.deepcopy(outputs.tac_raw)
    if outputs.optimize:
        working_tac = PeepholeOptimizer.optimize_tac(working_tac)
    cfg = ControlFlowGraph.build(working_tac)
    return _compute_reaching_fallback(cfg)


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
                first_set=sorted(list(getattr(gk, "gen", [])), key=_def_sort_key),
                second_set=sorted(list(getattr(gk, "kill", [])), key=_def_sort_key),
            )
        )
        view.block_ids.append(bid)

    view.rpo_order = [int(x) for x in getattr(trace, "rpo_order", view.block_ids)]
    for it in getattr(trace, "iterations", []):
        b_in: dict[int, list[str]] = {}
        b_out: dict[int, list[str]] = {}
        for blk in getattr(it, "blocks", []):
            bid = int(getattr(blk, "block_id", 0))
            b_in[bid] = sorted(list(getattr(blk, "in_set", [])), key=_def_sort_key)
            b_out[bid] = sorted(list(getattr(blk, "out_set", [])), key=_def_sort_key)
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


def extract_liveness_view(outputs: PipelineResult) -> LivenessView | None:
    """提取后向活跃变量分析与死代码消除追踪数据；缺失时只读重演。"""
    if outputs.tac_raw is None:
        return None

    opt_report: Any = outputs.opt_report
    trace: Any = getattr(opt_report, "liveness_trace", None) if opt_report is not None else None
    if trace is not None:
        return _adapt_liveness_trace(trace, outputs)

    working_tac = copy.deepcopy(outputs.tac_raw)
    if outputs.optimize:
        tac_peep = PeepholeOptimizer.optimize_tac(working_tac)
        cfg1 = ControlFlowGraph.build(tac_peep)
        working_tac = ReachingDefinitionsAnalyzer(cfg1).optimize_constant_propagation()
    cfg_live = ControlFlowGraph.build(working_tac)
    return _compute_liveness_fallback(cfg_live, working_tac, outputs.optimize)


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


def format_set_display(items: list[str] | set[str], is_def_id: bool = False) -> str:
    """对外暴露的集合格式化辅助函数，供表格展示调用。"""
    return _format_set(items, is_def_id=is_def_id)


def collect_artifact_files(outputs: PipelineResult, base_name: str) -> dict[str, str]:
    """按课程设计验收标准收集当前已完成阶段的全部文本产物（未执行阶段绝不伪造）。"""
    safe_base = base_name.strip() or "program"
    files: dict[str, str] = {}

    if outputs.tokens is not None:
        header = f"{'Line':<4} | {'Col':<4} | {'TokenType':<16} | Value\n"
        files[f"{safe_base}.token"] = (
            header + "-" * 50 + "\n" + "\n".join(tok.format_tabular() for tok in outputs.tokens)
        )
    if outputs.ast is not None:
        files[f"{safe_base}.ast.txt"] = ASTPrinter.to_text_tree(outputs.ast)
        files[f"{safe_base}.ast.json"] = ASTPrinter.to_json(outputs.ast)
        files[f"{safe_base}.ast.dot"] = ASTPrinter.to_dot(outputs.ast)
    if outputs.symbol_table is not None:
        files[f"{safe_base}.symbols.txt"] = outputs.symbol_table.format_tabular()
    if outputs.tac_raw is not None:
        files[f"{safe_base}.tac"] = outputs.tac_raw.to_string()
    if outputs.tac_opt is not None:
        files[f"{safe_base}.opt.tac"] = outputs.tac_opt.to_string()
    if outputs.cfg is not None:
        files[f"{safe_base}.cfg.dot"] = outputs.cfg.to_dot()
    if outputs.target_prog is not None:
        files[f"{safe_base}.asm"] = outputs.target_prog.to_string()
    if outputs.vm_result is not None:
        execution = outputs.vm_result
        files[f"{safe_base}.result.txt"] = (
            "=== Virtual Machine Execution Result ===\n"
            f"Cycles Executed: {execution.cycles}\n"
            f"Halted Normally: {execution.halted_normally}\n"
            f"Final Registers / Variables: {execution.registers}\n"
            f"Standard Output:\n{execution.stdout}"
        )
    return files


def build_artifacts_zip(outputs: PipelineResult, base_name: str) -> tuple[bytes, list[str]]:
    """在内存中打包当前程序的全部课程设计验收产物为 .zip 字节流。"""
    files = collect_artifact_files(outputs, base_name)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, mode="w", compression=zipfile.ZIP_DEFLATED) as archive:
        for filename, content in files.items():
            archive.writestr(filename, content + "\n")
    return buffer.getvalue(), list(files.keys())
