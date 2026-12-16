"""优化调度：串联局部化简、到达定义常量传播、迭代死代码消除与图着色寄存器分配，并产出完整可观测报告。"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from src.common.tac import TACProgram
from src.optimizer.cfg import ControlFlowGraph
from src.optimizer.live_variable import LiveVariableAnalyzer
from src.optimizer.peephole import PeepholeOptimizer
from src.optimizer.reaching_def import ReachingDefinitionsAnalyzer
from src.optimizer.reg_allocator import GraphColoringAllocator, InterferenceGraph
from src.optimizer.trace import (
    BlockGenKill,
    BlockInOut,
    BlockUseDef,
    DataflowIteration,
    DefinitionInfo,
    LivenessTrace,
    PassStat,
    ReachingDefTrace,
    RegAllocTrace,
)

__all__ = [
    "BlockGenKill",
    "BlockInOut",
    "BlockUseDef",
    "DataflowIteration",
    "DefinitionInfo",
    "LivenessTrace",
    "OptimizationReport",
    "Optimizer",
    "PassStat",
    "ReachingDefTrace",
    "RegAllocTrace",
]


@dataclass
class OptimizationReport:
    """多阶段优化统计与数据流追踪报告；新增字段均带默认值以保持 100% 向后兼容。"""

    raw_count: int
    opt_count: int
    num_vars: int
    num_regs: int
    interference_dot: str = ""
    reaching_trace: Optional[ReachingDefTrace] = None
    liveness_trace: Optional[LivenessTrace] = None
    reg_alloc_trace: Optional[RegAllocTrace] = None
    pass_stats: List[PassStat] = field(default_factory=list)
    raw_asm_count: Optional[int] = None
    opt_asm_count: Optional[int] = None
    raw_cycles: Optional[int] = None
    opt_cycles: Optional[int] = None
    joint_rounds: int = 0
    joint_converged: Optional[bool] = None

    @property
    def tac_reduction_pct(self) -> float:
        """返回中间代码指令条数缩减百分比。"""
        if not self.raw_count:
            return 0.0
        return (self.raw_count - self.opt_count) / self.raw_count * 100.0

    @property
    def reg_reduction_pct(self) -> float:
        """返回虚拟变量收敛为虚拟寄存器的压缩百分比。"""
        if not self.num_vars:
            return 0.0
        return (self.num_vars - self.num_regs) / self.num_vars * 100.0

    @property
    def asm_reduction_pct(self) -> Optional[float]:
        """返回目标汇编指令条数缩减百分比；未记录时返回 None。"""
        if self.raw_asm_count is None or self.opt_asm_count is None:
            return None
        if not self.raw_asm_count:
            return 0.0
        return (self.raw_asm_count - self.opt_asm_count) / self.raw_asm_count * 100.0

    @property
    def cycle_reduction_pct(self) -> Optional[float]:
        """返回虚拟机执行步数缩减百分比；未执行对比时返回 None。"""
        if self.raw_cycles is None or self.opt_cycles is None:
            return None
        if not self.raw_cycles:
            return 0.0
        return (self.raw_cycles - self.opt_cycles) / self.raw_cycles * 100.0

    def summary(self) -> str:
        lines = [
            "Optimization Summary:",
            (
                f"  - Instructions: {self.raw_count} -> {self.opt_count} "
                f"({self.tac_reduction_pct:.1f}% reduction)"
            ),
            (
                f"  - Variables/Temporaries: {self.num_vars} mapped to {self.num_regs} "
                f"virtual registers ({self.reg_reduction_pct:.1f}% reduction)"
            ),
        ]
        if self.raw_asm_count is not None and self.opt_asm_count is not None:
            asm_red = self.asm_reduction_pct or 0.0
            lines.append(
                f"  - Target Assembly: {self.raw_asm_count} -> {self.opt_asm_count} "
                f"({asm_red:.1f}% reduction)"
            )
        if self.raw_cycles is not None and self.opt_cycles is not None:
            cyc_red = self.cycle_reduction_pct or 0.0
            lines.append(
                f"  - VM Cycles: {self.raw_cycles} -> {self.opt_cycles} ({cyc_red:.1f}% reduction)"
            )
        if self.joint_converged is not None:
            status = (
                "fixed point" if self.joint_converged else "limit reached, convergence unverified"
            )
            lines.append(f"  - Joint optimization: {self.joint_rounds} rounds ({status})")
        return "\n".join(lines)


class Optimizer:
    """无副作用多阶段优化器：保留上游原始 TAC，逐步执行局部与全局数据流优化。"""

    # 联合迭代的安全上限；每轮只会删除或常量化指令，正常程序几轮内即收敛。
    _MAX_EXTRA_ROUNDS = 64

    def optimize(
        self, tac_prog: TACProgram
    ) -> Tuple[TACProgram, Dict[str, str], OptimizationReport]:
        raw_count = len(tac_prog.instructions)
        working_tac = tac_prog.clone()
        pass_stats: List[PassStat] = []

        # 第一阶段：TAC 代数恒等化简与强度削弱
        tac_peephole = PeepholeOptimizer.optimize_tac(working_tac)
        pass_stats.append(
            PassStat(
                name="代数化简与强度削弱",
                before_count=raw_count,
                after_count=len(tac_peephole.instructions),
                detail="应用算术与布尔恒等式、乘二强度削弱及紧邻冗余跳转消除",
            )
        )

        # 第二阶段：构建 CFG，基于前向到达定义不动点执行常量传播与常量折叠
        cfg1 = ControlFlowGraph.build(tac_peephole)
        reach_analyzer = ReachingDefinitionsAnalyzer(cfg1)
        tac_prop = reach_analyzer.optimize_constant_propagation()
        reaching_trace = reach_analyzer.last_trace
        reach_iters = reaching_trace.converged_iterations if reaching_trace is not None else 0
        reach_defs = len(reaching_trace.definitions) if reaching_trace is not None else 0
        pass_stats.append(
            PassStat(
                name="到达定义与常量传播折叠",
                before_count=len(tac_peephole.instructions),
                after_count=len(tac_prop.instructions),
                detail=(
                    f"识别 {reach_defs} 个定义点，{reach_iters} 轮逆后序不动点收敛，"
                    f"传播或折叠 {reach_analyzer.last_rewritten_count} 条指令"
                ),
            )
        )

        # 第三阶段：基于后向活跃变量不动点迭代消除死代码链
        cfg2 = ControlFlowGraph.build(tac_prop)
        live_analyzer = LiveVariableAnalyzer(cfg2)
        tac_dce = live_analyzer.eliminate_dead_code()
        liveness_trace = live_analyzer.last_trace
        assert liveness_trace is not None

        while live_analyzer.last_eliminated:
            next_analyzer = LiveVariableAnalyzer(ControlFlowGraph.build(tac_dce))
            next_tac_dce = next_analyzer.eliminate_dead_code()
            assert next_analyzer.last_trace is not None
            liveness_trace.record_batch(
                next_analyzer.last_eliminated, next_analyzer.last_trace.converged_iterations
            )
            tac_dce = next_tac_dce
            live_analyzer = next_analyzer

        pass_stats.append(
            PassStat(
                name="活跃变量分析与死代码消除",
                before_count=len(tac_prop.instructions),
                after_count=len(tac_dce.instructions),
                detail=(
                    f"首次活跃分析经过 {liveness_trace.converged_iterations} 轮扫描收敛，"
                    f"本阶段分 {liveness_trace.dce_rounds} 批删除 "
                    f"{len(liveness_trace.eliminated_instructions)} 条无用赋值"
                ),
            )
        )

        # 第四阶段：清理死代码消除后暴露出的局部冗余跳转或恒等运算
        tac_final = PeepholeOptimizer.optimize_tac(tac_dce)
        # 常量分支折叠后删除不可达代码会暴露新的常量与死赋值，
        # 因此重复“常量传播 → 死代码消除 → 窥孔清理”，直到指令序列不再变化。
        joint_rounds = 0
        joint_converged = False
        initial_removed = len(liveness_trace.eliminated_instructions)
        for joint_rounds in range(1, self._MAX_EXTRA_ROUNDS + 1):
            prop_tac = ReachingDefinitionsAnalyzer(
                ControlFlowGraph.build(tac_final)
            ).optimize_constant_propagation()
            round_analyzer = LiveVariableAnalyzer(ControlFlowGraph.build(prop_tac))
            next_tac = PeepholeOptimizer.optimize_tac(round_analyzer.eliminate_dead_code())
            assert round_analyzer.last_trace is not None
            liveness_trace.record_batch(
                round_analyzer.last_eliminated,
                round_analyzer.last_trace.converged_iterations,
                joint_rounds,
            )
            if next_tac.instructions == tac_final.instructions:
                joint_converged = True
                break
            tac_final = next_tac
        joint_removed = len(liveness_trace.eliminated_instructions) - initial_removed
        stop_reason = (
            "指令序列不再变化，已达不动点" if joint_converged else "达到轮数上限，尚未确认收敛"
        )

        pass_stats.append(
            PassStat(
                name="不可达块清理与联合优化",
                before_count=len(tac_dce.instructions),
                after_count=len(tac_final.instructions),
                detail=(
                    f"按入口可达性清理基本块，联合迭代 {joint_rounds} 轮，"
                    f"另删除 {joint_removed} 条无用赋值。{stop_reason}"
                ),
            )
        )

        # 第五阶段：构造变量活跃干扰图并执行 Kempe 图着色虚拟寄存器分配
        cfg3 = ControlFlowGraph.build(tac_final)
        interference_graph = InterferenceGraph.build_from_cfg(cfg3)
        allocator = GraphColoringAllocator(interference_graph)
        reg_map, reg_alloc_trace = allocator.allocate_with_trace()
        interference_dot = interference_graph.to_dot(reg_map)

        num_vars = len(interference_graph.nodes)
        num_regs = len(set(reg_map.values())) if reg_map else 0
        opt_count = len(tac_final.instructions)

        pass_stats.append(
            PassStat(
                name="干扰图构建与图着色分配",
                before_count=opt_count,
                after_count=opt_count,
                detail=(
                    f"{num_vars} 个虚拟变量（{len(reg_alloc_trace.edges)} 条冲突边）"
                    f"映射至 {num_regs} 个虚拟寄存器"
                ),
            )
        )

        report = OptimizationReport(
            raw_count=raw_count,
            opt_count=opt_count,
            num_vars=num_vars,
            num_regs=num_regs,
            interference_dot=interference_dot,
            reaching_trace=reaching_trace,
            liveness_trace=liveness_trace,
            reg_alloc_trace=reg_alloc_trace,
            pass_stats=pass_stats,
            joint_rounds=joint_rounds,
            joint_converged=joint_converged,
        )
        return tac_final, reg_map, report
