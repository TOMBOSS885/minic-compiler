"""CLI 与可视化共享的阶段结果；本模块不依赖任何界面框架。"""

from dataclasses import dataclass, field
from enum import Enum

from src.codegen.target_instr import TargetProgram
from src.common.ast_nodes import Program
from src.common.symbol import SymbolTable
from src.common.tac import TACProgram
from src.common.token import Token
from src.optimizer.cfg import ControlFlowGraph
from src.optimizer.pass_manager import OptimizationReport
from src.vm.virtual_machine import ExecutionResult


class Stage(str, Enum):
    LEXER = "词法分析"
    PARSER = "语法分析"
    SEMANTIC = "语义分析"
    IR = "中间代码生成"
    OPTIMIZER = "优化与控制流图"
    CODEGEN = "目标代码生成"
    VM = "虚拟机执行"


class StageStatus(str, Enum):
    PENDING = "未执行"
    PASSED = "通过"
    FAILED = "失败"


@dataclass
class StageResult:
    status: StageStatus = StageStatus.PENDING
    detail: str = ""


@dataclass
class PipelineFailure:
    stage: Stage
    error: Exception


@dataclass
class PipelineResult:
    """保存各阶段快照；失败时保留已完成的输出，后续阶段维持未执行状态。"""

    source_code: str
    filename: str = "source.mc"
    optimize: bool = False
    stages: dict[Stage, StageResult] = field(
        default_factory=lambda: {stage: StageResult() for stage in Stage}
    )
    failure: PipelineFailure | None = None
    tokens: list[Token] | None = None
    ast: Program | None = None
    symbol_table: SymbolTable | None = None
    tac_raw: TACProgram | None = None
    tac_opt: TACProgram | None = None
    reg_map: dict[str, str] | None = None
    opt_report: OptimizationReport | None = None
    cfg: ControlFlowGraph | None = None
    target_prog: TargetProgram | None = None
    vm_result: ExecutionResult | None = None
    cfg_raw: ControlFlowGraph | None = None
    target_prog_raw: TargetProgram | None = None
    raw_vm_cycles: int | None = None
    partial_stdout: str = ""

    @property
    def active_tac(self) -> TACProgram | None:
        """显式判断 None，空 TAC 仍然是合法的编译结果。"""
        return self.tac_opt if self.tac_opt is not None else self.tac_raw
