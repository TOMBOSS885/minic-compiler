"""优化调度：组合局部简化、常量传播、死代码消除和图着色寄存器分配。"""

import copy
from typing import Dict, Tuple

from src.common.tac import TACProgram
from src.optimizer.cfg import ControlFlowGraph
from src.optimizer.live_variable import LiveVariableAnalyzer
from src.optimizer.peephole import PeepholeOptimizer
from src.optimizer.reaching_def import ReachingDefinitionsAnalyzer
from src.optimizer.reg_allocator import GraphColoringAllocator, InterferenceGraph


class OptimizationReport:
    def __init__(self, raw_count: int, opt_count: int, num_vars: int, num_regs: int):
        self.raw_count = raw_count
        self.opt_count = opt_count
        self.num_vars = num_vars
        self.num_regs = num_regs

    def summary(self) -> str:
        reduction = (
            ((self.raw_count - self.opt_count) / self.raw_count * 100) if self.raw_count else 0
        )
        reg_reduction = (
            ((self.num_vars - self.num_regs) / self.num_vars * 100) if self.num_vars else 0
        )
        return (
            f"Optimization Summary:\n"
            f"  - Instructions: {self.raw_count} -> {self.opt_count} ({reduction:.1f}% reduction)\n"
            f"  - Variables/Temporaries: {self.num_vars} mapped to {self.num_regs} physical registers ({reg_reduction:.1f}% reduction)"
        )


class Optimizer:
    def optimize(
        self, tac_prog: TACProgram
    ) -> Tuple[TACProgram, Dict[str, str], OptimizationReport]:
        raw_count = len(tac_prog.instructions)

        # 优化会给指令添加定义点信息并改写操作数，因此在副本上进行。
        # 调用者保留完整原始 TAC，用于展示、比较和导出。
        working_tac = copy.deepcopy(tac_prog)

        # 第一步：TAC 代数简化与强度削弱
        tac_peephole = PeepholeOptimizer.optimize_tac(working_tac)

        # 第二步：基于 CFG 和到达定义进行常量传播、折叠
        cfg1 = ControlFlowGraph.build(tac_peephole)
        reach_analyzer = ReachingDefinitionsAnalyzer(cfg1)
        tac_prop = reach_analyzer.optimize_constant_propagation()

        # 第三步：基于活跃变量分析消除死代码
        cfg2 = ControlFlowGraph.build(tac_prop)
        live_analyzer = LiveVariableAnalyzer(cfg2)
        tac_dce = live_analyzer.eliminate_dead_code()

        # 删除一个死定义后，其上游计算也可能变成死代码。
        # 例如删去 dead_y = t2 后，t2 的定义也可能不再使用。
        # 重复分析直到不再删除指令，清除整条无用定义链。
        while True:
            next_tac_dce = LiveVariableAnalyzer(
                ControlFlowGraph.build(tac_dce)
            ).eliminate_dead_code()
            if len(next_tac_dce.instructions) >= len(tac_dce.instructions):
                break
            tac_dce = next_tac_dce

        # 第四步：清理死代码消除后产生的局部冗余
        tac_final = PeepholeOptimizer.optimize_tac(tac_dce)

        # 第五步：构造干扰图并进行图着色寄存器分配
        cfg3 = ControlFlowGraph.build(tac_final)
        interference_graph = InterferenceGraph.build_from_cfg(cfg3)
        allocator = GraphColoringAllocator(interference_graph)
        reg_map = allocator.allocate()

        num_vars = len(interference_graph.nodes)
        num_regs = len(set(reg_map.values())) if reg_map else 0
        opt_count = len(tac_final.instructions)

        report = OptimizationReport(raw_count, opt_count, num_vars, num_regs)
        return tac_final, reg_map, report
