"""统一流水线调度：只调用编译模块，不打印、不绘图、不写文件。"""

from collections.abc import Callable

from src.codegen.code_generator import CodeGenerator
from src.ir.ir_generator import IRGenerator
from src.lexer.lexer import Lexer
from src.optimizer.cfg import ControlFlowGraph
from src.optimizer.pass_manager import Optimizer
from src.parser.parser import Parser
from src.pipeline.models import (
    PipelineFailure,
    PipelineResult,
    Stage,
    StageResult,
    StageStatus,
)
from src.semantic.analyzer import SemanticAnalyzer
from src.vm.virtual_machine import VirtualMachine


class PipelineRunner:
    """让 CLI、网页和测试使用同一套阶段顺序、结果模型和失败规则。"""

    def __init__(self, max_instructions: int = 1_000_000):
        self.max_instructions = max_instructions

    @staticmethod
    def _step(result: PipelineResult, stage: Stage, action: Callable[[], str]) -> bool:
        try:
            detail = action()
        except Exception as error:
            # 边界层统一记录异常；具体展示由 CLI 或网页决定。
            result.failure = PipelineFailure(stage, error)
            result.stages[stage] = StageResult(StageStatus.FAILED, str(error))
            stages = list(Stage)
            for next_stage in stages[stages.index(stage) + 1 :]:
                result.stages[next_stage] = StageResult(detail=f"等待{stage.value}通过")
            return False
        result.stages[stage] = StageResult(StageStatus.PASSED, detail)
        return True

    def compile(
        self, source_code: str, filename: str = "source.mc", optimize: bool = False
    ) -> PipelineResult:
        # 每次创建新结果，避免第二次编译失败后仍可执行上一次的目标代码。
        result = PipelineResult(source_code, filename, optimize)

        def lex() -> str:
            result.tokens = Lexer(source_code).tokenize()
            return f"识别 {len(result.tokens)} 个 Token"

        def parse() -> str:
            assert result.tokens is not None
            result.ast = Parser(result.tokens, source_code).parse()
            return f"构造 {len(result.ast.statements)} 个顶层语句"

        def analyze() -> str:
            assert result.ast is not None
            result.symbol_table = SemanticAnalyzer().analyze(result.ast)
            return f"建立 {len(result.symbol_table.all_scopes)} 个作用域"

        def generate_ir() -> str:
            assert result.ast is not None
            result.tac_raw = IRGenerator().generate(result.ast)
            return f"生成 {len(result.tac_raw.instructions)} 条 TAC"

        def optimize_ir() -> str:
            assert result.tac_raw is not None
            if optimize:
                result.tac_opt, result.reg_map, result.opt_report = Optimizer().optimize(
                    result.tac_raw
                )
            active = result.active_tac
            assert active is not None
            result.cfg = ControlFlowGraph.build(active)
            prefix = "" if optimize else "已跳过优化，"
            return f"{prefix}{len(active.instructions)} 条 TAC，{len(result.cfg.blocks)} 个基本块"

        def generate_target() -> str:
            active = result.active_tac
            assert active is not None
            result.target_prog = CodeGenerator(result.reg_map).generate(active)
            return f"生成 {len(result.target_prog.instructions)} 条目标指令"

        for stage, action in (
            (Stage.LEXER, lex),
            (Stage.PARSER, parse),
            (Stage.SEMANTIC, analyze),
            (Stage.IR, generate_ir),
            (Stage.OPTIMIZER, optimize_ir),
            (Stage.CODEGEN, generate_target),
        ):
            if not self._step(result, stage, action):
                break
        return result

    def execute(self, result: PipelineResult) -> PipelineResult:
        """仅执行通过编译的结果，不重新编译，也不执行残留目标程序。"""
        if result.failure is not None or result.target_prog is None:
            return result

        def run_vm() -> str:
            assert result.target_prog is not None
            result.vm_result = None
            result.vm_result = VirtualMachine(self.max_instructions).run(result.target_prog)
            return f"执行 {result.vm_result.cycles} 个时钟周期"

        self._step(result, Stage.VM, run_vm)
        return result

    def run(
        self, source_code: str, filename: str = "source.mc", optimize: bool = False
    ) -> PipelineResult:
        return self.execute(self.compile(source_code, filename, optimize))
