"""后端与诊断数据适配层：三地址码/目标汇编对照、虚拟机状态快照与全阶段诊断审计。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from src.diagnostic import DiagnosticReporter
from src.pipeline.models import PipelineResult, Stage
from visualizer.adapters.common import extract_raw_target_program
from visualizer.adapters.dashboard import extract_dashboard_metrics


@dataclass
class ExecutionView:
    """目标代码对照与虚拟机沙盒执行结果的只读展示模型。"""

    raw_tac_text: str | None = None
    raw_tac_count: int = 0
    opt_tac_text: str | None = None
    opt_tac_count: int = 0
    opt_summary: str | None = None
    target_asm_text: str | None = None
    target_asm_count: int = 0
    raw_asm_text: str | None = None
    raw_asm_count: int = 0
    has_vm_result: bool = False
    vm_stdout: str = ""
    vm_cycles: int = 0
    saved_cycles: int | None = None
    vm_registers: dict[str, int] = field(default_factory=dict)
    register_rows: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class DiagnosticsView:
    """全阶段通关明细表与源码级行列诊断的展示模型。"""

    status_rows: list[dict[str, str]] = field(default_factory=list)
    has_failure: bool = False
    failed_stage_name: str | None = None
    diagnostic_output: str | None = None


def extract_execution_view(outputs: PipelineResult) -> ExecutionView:
    """提取 TAC、目标汇编对比文本以及虚拟机标准输出、周期与寄存器终值。"""
    view = ExecutionView()
    if outputs.tac_raw is not None:
        view.raw_tac_text = outputs.tac_raw.to_string()
        view.raw_tac_count = len(outputs.tac_raw.instructions)
    if outputs.tac_opt is not None:
        view.opt_tac_text = outputs.tac_opt.to_string()
        view.opt_tac_count = len(outputs.tac_opt.instructions)
    if outputs.opt_report is not None:
        view.opt_summary = outputs.opt_report.summary()
    if outputs.target_prog is not None:
        view.target_asm_text = outputs.target_prog.to_string()
        view.target_asm_count = len(outputs.target_prog.instructions)
    if outputs.tac_opt is not None and outputs.target_prog is not None:
        raw_target = extract_raw_target_program(outputs)
        if raw_target is not None:
            view.raw_asm_text = raw_target.to_string()
            view.raw_asm_count = len(raw_target.instructions)

    if outputs.vm_result is None and outputs.partial_stdout:
        view.has_vm_result = True
        view.vm_stdout = outputs.partial_stdout
    if outputs.vm_result is not None:
        metrics = extract_dashboard_metrics(outputs)
        view.has_vm_result = True
        view.vm_stdout = outputs.vm_result.stdout
        view.vm_cycles = outputs.vm_result.cycles
        view.saved_cycles = metrics.saved_cycles
        view.vm_registers = dict(outputs.vm_result.registers)
        view.register_rows = [
            {
                "寄存器 / 存储名": reg_k,
                "十进制终值": reg_v,
                "十六进制": hex(reg_v),
            }
            for reg_k, reg_v in sorted(outputs.vm_result.registers.items())
        ]
    return view


def extract_diagnostics_view(
    outputs: PipelineResult, source_code: str, filename: str
) -> DiagnosticsView:
    """提取全部七个阶段的通关明细以及阻断异常的格式化诊断文本。"""
    status_rows = [
        {
            "阶段": stage.value,
            "状态": outputs.stages[stage].status.value,
            "阶段摘要与诊断说明": outputs.stages[stage].detail,
        }
        for stage in Stage
    ]
    failure = outputs.failure
    if failure is None:
        return DiagnosticsView(status_rows=status_rows, has_failure=False)
    return DiagnosticsView(
        status_rows=status_rows,
        has_failure=True,
        failed_stage_name=failure.stage.value,
        diagnostic_output=DiagnosticReporter.report_exception(failure.error, source_code, filename),
    )
