"""顶部全景总览适配层：提取六阶段通关状态卡与六项核心编译 KPI 指标。"""

from __future__ import annotations

import copy
from dataclasses import dataclass
from typing import Any

from src.codegen.code_generator import CodeGenerator
from src.optimizer.reg_allocator import InterferenceGraph
from src.pipeline.models import PipelineResult, Stage, StageStatus
from src.vm.virtual_machine import VirtualMachine
from visualizer.adapters.common import count_ast_nodes, extract_raw_cfg


@dataclass
class StageCardView:
    """顶部六阶段进度条中的单张阶段状态卡片数据模型。"""

    step_code: str
    title: str
    status_value: str
    detail: str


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


def _combined_backend_stage(outputs: PipelineResult) -> tuple[str, str]:
    """合并目标代码生成与虚拟机执行状态，适配全景六大阶段状态栏。"""
    cg = outputs.stages[Stage.CODEGEN]
    vm = outputs.stages[Stage.VM]
    if cg.status == StageStatus.FAILED:
        return StageStatus.FAILED.value, f"目标码失败：{cg.detail}"
    if vm.status == StageStatus.FAILED:
        return StageStatus.FAILED.value, f"运行异常：{vm.detail}"
    if cg.status == StageStatus.PASSED and vm.status == StageStatus.PASSED:
        asm_n = len(outputs.target_prog.instructions) if outputs.target_prog is not None else 0
        cyc_n = outputs.vm_result.cycles if outputs.vm_result is not None else 0
        return StageStatus.PASSED.value, f"{asm_n} 条汇编 · {cyc_n} 步"
    if cg.status == StageStatus.PASSED:
        return StageStatus.PENDING.value, cg.detail
    return StageStatus.PENDING.value, cg.detail or "等待前置阶段通过"


def extract_stage_cards(outputs: PipelineResult) -> list[StageCardView]:
    """提取顶部六大编译阶段的展示卡片数据。"""
    backend_status, backend_detail = _combined_backend_stage(outputs)
    return [
        StageCardView(
            step_code="01 · LEX",
            title="词法分析",
            status_value=outputs.stages[Stage.LEXER].status.value,
            detail=outputs.stages[Stage.LEXER].detail,
        ),
        StageCardView(
            step_code="02 · AST",
            title="语法分析",
            status_value=outputs.stages[Stage.PARSER].status.value,
            detail=outputs.stages[Stage.PARSER].detail,
        ),
        StageCardView(
            step_code="03 · SEM",
            title="语义分析",
            status_value=outputs.stages[Stage.SEMANTIC].status.value,
            detail=outputs.stages[Stage.SEMANTIC].detail,
        ),
        StageCardView(
            step_code="04 · TAC",
            title="中间代码",
            status_value=outputs.stages[Stage.IR].status.value,
            detail=outputs.stages[Stage.IR].detail,
        ),
        StageCardView(
            step_code="05 · OPT",
            title="数据流优化",
            status_value=outputs.stages[Stage.OPTIMIZER].status.value,
            detail=outputs.stages[Stage.OPTIMIZER].detail,
        ),
        StageCardView(
            step_code="06 · ASM/VM",
            title="目标码与虚拟机",
            status_value=backend_status,
            detail=backend_detail,
        ),
    ]


def _compute_baseline_cycles(outputs: PipelineResult) -> int | None:
    """读取或安全回退计算未优化基线程序的虚拟机执行步数。"""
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
            raw_target = CodeGenerator(None).generate(raw_copy, peephole=False)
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
