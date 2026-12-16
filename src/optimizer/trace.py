"""数据流分析、图着色寄存器分配与多阶段优化流水线的结构化可观测追踪模型。"""

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional, Set, Tuple

from src.optimizer.cfg import ControlFlowGraph


def format_def_ids(def_ids: Set[int]) -> List[str]:
    """将定义点整数编号集合格式化为按编号升序排列的 d1、d2 标签列表。"""
    return [f"d{did}" for did in sorted(def_ids)]


@dataclass(frozen=True)
class DefinitionInfo:
    """单个到达定义点的静态元信息快照。"""

    def_id: int
    label: str
    variable: str
    block_id: int
    instr_text: str
    constant_val: Optional[int] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class BlockGenKill:
    """基本块在到达定义分析中的 gen 与 kill 集合。"""

    block_id: int
    gen: List[str] = field(default_factory=list)
    kill: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class BlockInOut:
    """单轮不动点迭代中某个基本块的 IN 与 OUT 集合快照。"""

    block_id: int
    in_set: List[str] = field(default_factory=list)
    out_set: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class DataflowIteration:
    """数据流不动点迭代单轮全景快照，包含是否发生变化及各块 IN/OUT。"""

    iteration: int
    changed: bool
    blocks: List[BlockInOut] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class StatementTrace:
    """只记录指令的静态信息，按需推演指定轮次，不为每轮复制全部语句集合。"""

    text: str
    defined: Optional[str]
    uses: Tuple[str, ...]
    def_label: Optional[str]
    may_trap: bool


@dataclass(frozen=True)
class BlockTrace:
    """分析当时的基本块，后续分支折叠、消除和重编号均不影响这份快照。"""

    block_id: int
    predecessors: Tuple[int, ...]
    successors: Tuple[int, ...]
    statements: Tuple[StatementTrace, ...]


def capture_blocks(
    cfg: ControlFlowGraph, def_ids: Optional[Dict[Tuple[int, int], int]] = None
) -> List[BlockTrace]:
    """保留当前阶段的实际边和指令，定义编号直接沿用前向分析器的映射。"""
    blocks = []
    for bb in cfg.blocks:
        statements = []
        for index, instr in enumerate(bb.instructions):
            did = def_ids.get((bb.block_id, index)) if def_ids is not None else None
            statements.append(
                StatementTrace(
                    str(instr),
                    instr.get_def(),
                    tuple(sorted(instr.get_uses())),
                    f"d{did}" if did is not None else None,
                    instr.may_trap(),
                )
            )
        blocks.append(
            BlockTrace(
                bb.block_id,
                tuple(sorted(bb.predecessors)),
                tuple(sorted(bb.successors)),
                tuple(statements),
            )
        )
    return blocks


@dataclass
class ReachingDefTrace:
    """前向到达定义分析完整追踪：定义表、gen/kill、RPO 顺序与不动点迭代轨迹。"""

    definitions: List[DefinitionInfo] = field(default_factory=list)
    block_gen_kill: List[BlockGenKill] = field(default_factory=list)
    rpo_order: List[int] = field(default_factory=list)
    iterations: List[DataflowIteration] = field(default_factory=list)
    converged_iterations: int = 0
    blocks: List[BlockTrace] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class BlockUseDef:
    """基本块在后向活跃变量分析中的 use 与 def 集合（字段名避开关键字 def）。"""

    block_id: int
    uses: List[str] = field(default_factory=list)
    defs: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class LivenessTrace:
    """后向活跃变量分析与迭代死代码消除完整追踪。"""

    block_use_def: List[BlockUseDef] = field(default_factory=list)
    po_order: List[int] = field(default_factory=list)
    iterations: List[DataflowIteration] = field(default_factory=list)
    converged_iterations: int = 0
    eliminated_instructions: List[str] = field(default_factory=list)
    dce_rounds: int = 0
    blocks: List[BlockTrace] = field(default_factory=list)
    # 每项对应一次有删除的扫描，块号属于当次扫描的 CFG。
    elimination_batches: List[List[str]] = field(default_factory=list)
    batch_sources: List[str] = field(default_factory=list)

    def record_batch(self, removed: List[str], scans: int, joint_round: int = 0) -> None:
        """只累计实际删除批次，单次活跃分析扫描轮数仍属于当时的图。"""
        if not removed:
            return
        phase = f"联合迭代第 {joint_round} 轮" if joint_round else "初次消除阶段"
        self.batch_sources.append(f"{phase}，活跃分析扫描 {scans} 轮")
        self.elimination_batches.append(list(removed))
        self.eliminated_instructions.extend(removed)
        self.dce_rounds = len(self.elimination_batches)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class RegAllocTrace:
    """变量活跃干扰图与 Kempe 启发式图着色寄存器分配追踪。"""

    nodes: List[str] = field(default_factory=list)
    edges: List[Tuple[str, str]] = field(default_factory=list)
    simplify_stack: List[str] = field(default_factory=list)
    reg_map: Dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class PassStat:
    """单个优化 Pass 执行前后的指令规模对比与效果说明。"""

    name: str
    before_count: int
    after_count: int
    detail: str = ""

    @property
    def delta(self) -> int:
        """返回当前阶段削减的指令条数（正值表示精简）。"""
        return self.before_count - self.after_count

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)
