"""优化器公共导出接口：控制流图、数据流分析器、图着色分配器及可观测追踪模型。"""

from src.optimizer.cfg import BasicBlock, ControlFlowGraph
from src.optimizer.live_variable import LiveVariableAnalyzer
from src.optimizer.pass_manager import OptimizationReport, Optimizer
from src.optimizer.peephole import PeepholeOptimizer
from src.optimizer.reaching_def import Definition, ReachingDefinitionsAnalyzer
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
    "BasicBlock",
    "BlockGenKill",
    "BlockInOut",
    "BlockUseDef",
    "ControlFlowGraph",
    "DataflowIteration",
    "Definition",
    "DefinitionInfo",
    "GraphColoringAllocator",
    "InterferenceGraph",
    "LiveVariableAnalyzer",
    "LivenessTrace",
    "OptimizationReport",
    "Optimizer",
    "PassStat",
    "PeepholeOptimizer",
    "ReachingDefTrace",
    "ReachingDefinitionsAnalyzer",
    "RegAllocTrace",
]
