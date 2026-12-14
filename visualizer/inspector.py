"""只读编译指标提取、数据流追踪适配与内存级验收产物打包器。"""

from __future__ import annotations

import copy
import io
import zipfile
from dataclasses import dataclass, field
from typing import Any

from src.codegen.code_generator import CodeGenerator
from src.codegen.target_instr import TargetProgram
from src.common.ast_nodes import ASTNode
from src.optimizer.cfg import ControlFlowGraph
from src.optimizer.live_variable import LiveVariableAnalyzer
from src.optimizer.pass_manager import Optimizer
from src.optimizer.reaching_def import ReachingDefinitionsAnalyzer
from src.optimizer.reg_allocator import GraphColoringAllocator, InterferenceGraph
from src.optimizer.trace import DataflowIteration, LivenessTrace, ReachingDefTrace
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
    trace: LivenessTrace | None = None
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
    return ReachingDefView(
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
    return LivenessView(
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


def extract_reg_alloc_view(outputs: PipelineResult) -> RegAllocView | None:
    """提取干扰图、Kempe 着色映射与分阶段优化贡献统计。"""
    if outputs.cfg is None:
        return None

    view = RegAllocView()
    opt_report: Any = outputs.opt_report
    reg_trace = opt_report.reg_alloc_trace if opt_report else None
    if reg_trace is None:
        graph = InterferenceGraph.build_from_cfg(outputs.cfg)
        _, reg_trace = GraphColoringAllocator(graph).allocate_with_trace()
        view.is_preview_allocation = outputs.reg_map is None
        view.reg_map = dict(reg_trace.reg_map if outputs.reg_map is None else outputs.reg_map)
        view.interference_dot = graph.to_dot(view.reg_map)
    else:
        view.reg_map = dict(reg_trace.reg_map)
        view.interference_dot = opt_report.interference_dot
    view.nodes = list(reg_trace.nodes)
    view.edges = list(reg_trace.edges)
    view.simplify_stack = list(reg_trace.simplify_stack)
    if not view.interference_dot:
        graph = InterferenceGraph()
        for node in view.nodes:
            graph.add_node(node)
        for u, v in view.edges:
            graph.add_edge(u, v)
        view.interference_dot = graph.to_dot(view.reg_map)
    view.pass_rows = _extract_pass_contributions(outputs, len(view.nodes), view.reg_map)
    return view


def _extract_pass_contributions(
    outputs: PipelineResult, num_vars: int, reg_map: dict[str, str]
) -> list[PassContributionRow]:
    """提取或只读计算优化流水线各个 Pass 的指令消减贡献。"""
    opt_report: Any = outputs.opt_report
    if (
        not getattr(opt_report, "pass_stats", None)
        and outputs.optimize
        and outputs.tac_raw is not None
    ):
        _, _, opt_report = Optimizer().optimize(outputs.tac_raw)
    reported_stats = getattr(opt_report, "pass_stats", None)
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

    return []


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
