"""兼容既有 MiniCCompiler 接口；执行工作委托给共享流水线。"""

import sys

from src.codegen.target_instr import TargetProgram
from src.common.ast_nodes import Program
from src.common.symbol import SymbolTable
from src.common.tac import TACProgram
from src.common.token import Token
from src.diagnostic import DiagnosticReporter
from src.optimizer.cfg import ControlFlowGraph
from src.optimizer.pass_manager import OptimizationReport
from src.pipeline.artifacts import export_artifacts
from src.pipeline.models import PipelineResult
from src.pipeline.runner import PipelineRunner
from src.vm.virtual_machine import ExecutionResult


class MiniCCompiler:
    """面向脚本调用的门面，保留 compile、execute 和 export_artifacts 接口。"""

    def __init__(self, source_code: str, optimize: bool = False, filename: str = "source.mc"):
        self.source_code = source_code
        self.optimize = optimize
        self.filename = filename
        self._runner = PipelineRunner()
        self.result = PipelineResult(source_code, filename, optimize)

    def compile(self) -> bool:
        self.result = self._runner.compile(self.source_code, self.filename, self.optimize)
        if self.result.failure is not None:
            error = self.result.failure.error
            print(
                DiagnosticReporter.report_exception(error, self.source_code, self.filename),
                file=sys.stderr,
            )
            return False
        return True

    def execute(self) -> str | None:
        if self.target_prog is None and not self.compile():
            return None
        self._runner.execute(self.result)
        if self.result.failure is not None:
            raise self.result.failure.error
        assert self.vm_result is not None
        return self.vm_result.stdout

    def export_artifacts(self, output_dir: str, base_name: str) -> None:
        export_artifacts(self.result, output_dir, base_name)

    # 只读属性延续旧接口，阶段结果仅由流水线写入，避免入口间相互覆盖。
    @property
    def tokens(self) -> list[Token] | None:
        return self.result.tokens

    @property
    def ast(self) -> Program | None:
        return self.result.ast

    @property
    def symbol_table(self) -> SymbolTable | None:
        return self.result.symbol_table

    @property
    def tac_raw(self) -> TACProgram | None:
        return self.result.tac_raw

    @property
    def tac_opt(self) -> TACProgram | None:
        return self.result.tac_opt

    @property
    def reg_map(self) -> dict[str, str] | None:
        return self.result.reg_map

    @property
    def opt_report(self) -> OptimizationReport | None:
        return self.result.opt_report

    @property
    def cfg(self) -> ControlFlowGraph | None:
        return self.result.cfg

    @property
    def cfg_raw(self) -> ControlFlowGraph | None:
        return self.result.cfg_raw

    @property
    def target_prog(self) -> TargetProgram | None:
        return self.result.target_prog

    @property
    def target_prog_raw(self) -> TargetProgram | None:
        return self.result.target_prog_raw

    @property
    def vm_result(self) -> ExecutionResult | None:
        return self.result.vm_result

    @property
    def raw_vm_cycles(self) -> int | None:
        return self.result.raw_vm_cycles
