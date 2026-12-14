"""依据优化器的轮末快照还原访问某一基本块时的输入来源及逐语句传递。"""

from dataclasses import dataclass

from src.optimizer.trace import (
    BlockInOut,
    BlockTrace,
    LivenessTrace,
    ReachingDefTrace,
    StatementTrace,
)


@dataclass(frozen=True)
class Contribution:
    """邻块提供的集合及实际读取的轮次，零代表迭代前的初始空集。"""

    block_id: int
    iteration: int
    values: tuple[str, ...]


@dataclass(frozen=True)
class StatementStep:
    """单条语句的局部集合与语句边界。序号始终按块内 TAC 正序从 1 开始。"""

    index: int
    statement: StatementTrace
    generated: frozenset[str]
    killed: frozenset[str]
    in_set: frozenset[str]
    out_set: frozenset[str]


@dataclass(frozen=True)
class BlockStep:
    """一次基本块访问，分别保留上轮结果、本轮结果和本次读取的输入。"""

    block: BlockTrace
    previous: BlockInOut
    current: BlockInOut
    contributions: list[Contribution]
    statements: list[StatementStep]


def explain_step(
    trace: ReachingDefTrace | LivenessTrace, iteration: int, block_id: int
) -> BlockStep:
    """按分析器的原地更新次序复原一次访问。后向分析按逆序列出语句，先算 OUT。"""
    if not 1 <= iteration <= len(trace.iterations):
        raise ValueError("迭代轮次超出追踪范围")
    block = next((b for b in trace.blocks if b.block_id == block_id), None)
    if block is None:
        raise ValueError("基本块不在当前分析图中")

    forward = isinstance(trace, ReachingDefTrace)
    order = trace.rpo_order if isinstance(trace, ReachingDefTrace) else trace.po_order
    visited = set(order[: order.index(block_id)])
    current = {s.block_id: s for s in trace.iterations[iteration - 1].blocks}
    previous = (
        {s.block_id: s for s in trace.iterations[iteration - 2].blocks}
        if iteration > 1
        else {bid: BlockInOut(bid) for bid in order}
    )
    # 每块每轮访问一次。尚未访问的邻块（含自环）仍持有上一轮的结果。
    contributions = []
    for neighbor in block.predecessors if forward else block.successors:
        already_updated = neighbor in visited
        source = current[neighbor] if already_updated else previous[neighbor]
        contributions.append(
            Contribution(
                neighbor,
                iteration if already_updated else iteration - 1,
                tuple(source.out_set if forward else source.in_set),
            )
        )

    # 从本轮快照的汇合端出发，逐条推演块内集合，不改变原始追踪对象。
    state = current[block_id]
    values = frozenset(state.in_set if forward else state.out_set)
    by_variable: dict[str, set[str]] = {}
    if isinstance(trace, ReachingDefTrace):
        for definition in trace.definitions:
            by_variable.setdefault(definition.variable, set()).add(definition.label)

    statements = []
    indexed = list(enumerate(block.statements, start=1))
    for index, stmt in indexed if forward else reversed(indexed):
        if forward:
            gen = frozenset([stmt.def_label] if stmt.def_label else [])
            kill = frozenset(by_variable[stmt.defined]) - gen if stmt.defined else frozenset()
        else:
            gen = frozenset(stmt.uses)
            kill = frozenset([stmt.defined] if stmt.defined else [])
        result = gen | (values - kill)
        in_set, out_set = (values, result) if forward else (result, values)
        statements.append(StatementStep(index, stmt, gen, kill, in_set, out_set))
        values = result
    return BlockStep(block, previous[block_id], state, contributions, statements)
