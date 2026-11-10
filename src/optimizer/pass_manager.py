"""
Optimization Pipeline Manager: coordinates dataflow analysis passes,
constant propagation, dead code elimination, and graph coloring register allocation.
"""

import copy
from typing import Tuple, Dict, Any
from src.common.tac import TACProgram
from src.optimizer.cfg import ControlFlowGraph
from src.optimizer.reaching_def import ReachingDefinitionsAnalyzer
from src.optimizer.live_variable import LiveVariableAnalyzer
from src.optimizer.reg_allocator import InterferenceGraph, GraphColoringAllocator
from src.optimizer.peephole import PeepholeOptimizer


class OptimizationReport:
    def __init__(self, raw_count: int, opt_count: int, num_vars: int, num_regs: int):
        self.raw_count = raw_count
        self.opt_count = opt_count
        self.num_vars = num_vars
        self.num_regs = num_regs

    def summary(self) -> str:
        reduction = ((self.raw_count - self.opt_count) / self.raw_count * 100) if self.raw_count else 0
        reg_reduction = ((self.num_vars - self.num_regs) / self.num_vars * 100) if self.num_vars else 0
        return (
            f"Optimization Summary:\n"
            f"  - Instructions: {self.raw_count} -> {self.opt_count} ({reduction:.1f}% reduction)\n"
            f"  - Variables/Temporaries: {self.num_vars} mapped to {self.num_regs} physical registers ({reg_reduction:.1f}% reduction)"
        )


class Optimizer:
    def __init__(self):
        pass

    def optimize(self, tac_prog: TACProgram) -> Tuple[TACProgram, Dict[str, str], OptimizationReport]:
        raw_count = len(tac_prog.instructions)

        # Optimization passes annotate definitions and rewrite instructions.
        # Work on a deep copy so callers retain an exact, unoptimized TAC
        # program for comparison and artifact export.
        working_tac = copy.deepcopy(tac_prog)

        # Pass 0: Algebraic Simplification and Strength Reduction on TAC
        tac_peephole = PeepholeOptimizer.optimize_tac(working_tac)

        # Pass 1: CFG + Reaching Definitions Constant Propagation & Folding
        cfg1 = ControlFlowGraph.build(tac_peephole)
        reach_analyzer = ReachingDefinitionsAnalyzer(cfg1)
        tac_prop = reach_analyzer.optimize_constant_propagation()

        # Pass 2: CFG + Live Variable Analysis Dead Code Elimination
        cfg2 = ControlFlowGraph.build(tac_prop)
        live_analyzer = LiveVariableAnalyzer(cfg2)
        tac_dce = live_analyzer.eliminate_dead_code()

        # Removing a dead definition can make the definition feeding it dead
        # as well (for example, dead_y = t2 after dead_y is removed).  Repeat
        # the analysis until a fixed point so dead chains do not remain.
        while True:
            next_tac_dce = LiveVariableAnalyzer(
                ControlFlowGraph.build(tac_dce)
            ).eliminate_dead_code()
            if len(next_tac_dce.instructions) >= len(tac_dce.instructions):
                break
            tac_dce = next_tac_dce

        # Pass 2.5: Post-DCE algebraic cleanup & jump folding
        tac_final = PeepholeOptimizer.optimize_tac(tac_dce)

        # Pass 3: Interference Graph & Graph Coloring Register Allocation
        cfg3 = ControlFlowGraph.build(tac_final)
        interference_graph = InterferenceGraph.build_from_cfg(cfg3)
        allocator = GraphColoringAllocator(interference_graph)
        reg_map = allocator.allocate()

        num_vars = len(interference_graph.nodes)
        num_regs = len(set(reg_map.values())) if reg_map else 0
        opt_count = len(tac_final.instructions)

        report = OptimizationReport(raw_count, opt_count, num_vars, num_regs)
        return tac_final, reg_map, report
