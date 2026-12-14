"""统一流水线调度：只调用编译模块，不打印、不绘图、不写文件。"""

from collections.abc import Callable

from src.codegen.code_generator import CodeGenerator
from src.common.errors import CompilerError
from src.common.limits import MAX_SOURCE_CHARS
from src.ir.ir_generator import IRGenerator
from src.lexer.lexer import Lexer
from src.optimizer.cfg import ControlFlowGraph
from src.optimizer.pass_manager import Optimizer
from src.optimizer.peephole import PeepholeOptimizer
from src.optimizer.trace import PassStat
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
        source_code = source_code.removeprefix("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
        result = PipelineResult(source_code, filename, optimize)
        if len(source_code) > MAX_SOURCE_CHARS:
            error = CompilerError(
                f"Source too large ({len(source_code)} chars, limit {MAX_SOURCE_CHARS})",
                stage="Lexer",
            )
            result.failure = PipelineFailure(Stage.LEXER, error)
            result.stages[Stage.LEXER] = StageResult(StageStatus.FAILED, str(error))
            return result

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
            result.cfg_raw = ControlFlowGraph.build(result.tac_raw)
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
            if optimize and result.tac_raw is not None:
                result.target_prog_raw = CodeGenerator().generate(result.tac_raw, peephole=False)
                pre_peephole_asm = CodeGenerator(result.reg_map).generate(active, peephole=False)
                result.target_prog = PeepholeOptimizer.optimize_asm(pre_peephole_asm)
                if result.opt_report is not None:
                    raw_asm_len = len(result.target_prog_raw.instructions)
                    pre_asm_len = len(pre_peephole_asm.instructions)
                    opt_asm_len = len(result.target_prog.instructions)
                    result.opt_report.raw_asm_count = raw_asm_len
                    result.opt_report.opt_asm_count = opt_asm_len
                    result.opt_report.pass_stats.append(
                        PassStat(
                            name="目标汇编窥孔优化",
                            before_count=pre_asm_len,
                            after_count=opt_asm_len,
                            detail=(
                                f"消除自移动与冗余跳转 {pre_asm_len - opt_asm_len} 条"
                                f"（对比未优化基线 {raw_asm_len} -> {opt_asm_len} 条）"
                            ),
                        )
                    )
            else:
                result.target_prog = CodeGenerator(result.reg_map).generate(active, peephole=False)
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
        """仅执行通过编译的结果，并在优化模式下安全测算未优化基线执行步数供对比。"""
        if result.failure is not None or result.target_prog is None:
            return result

        def run_vm() -> str:
            assert result.target_prog is not None
            result.vm_result = None
            result.raw_vm_cycles = None
            vm_res = VirtualMachine(self.max_instructions).run(result.target_prog)
            result.vm_result = vm_res

            if vm_res.halted_normally:
                if result.opt_report is not None:
                    result.opt_report.opt_cycles = vm_res.cycles
                if result.optimize and result.tac_raw is not None:
                    baseline_prog = result.target_prog_raw or CodeGenerator().generate(
                        result.tac_raw, peephole=False
                    )
                    try:
                        baseline_res = VirtualMachine(self.max_instructions).run(baseline_prog)
                    except (RuntimeError, TimeoutError):
                        baseline_res = None
                    if baseline_res is not None and baseline_res.halted_normally:
                        result.raw_vm_cycles = baseline_res.cycles
                        if result.opt_report is not None:
                            result.opt_report.raw_cycles = baseline_res.cycles

            if result.raw_vm_cycles is not None and result.raw_vm_cycles > vm_res.cycles:
                return f"执行 {vm_res.cycles} 步（未优化基线 {result.raw_vm_cycles} 步）"
            return f"执行 {vm_res.cycles} 步"

        if not self._step(result, Stage.VM, run_vm) and result.failure is not None:
            result.partial_stdout = getattr(result.failure.error, "partial_stdout", "") or ""
        return result

    def run(
        self, source_code: str, filename: str = "source.mc", optimize: bool = False
    ) -> PipelineResult:
        return self.execute(self.compile(source_code, filename, optimize))
