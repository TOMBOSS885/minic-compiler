"""后向活跃变量分析：通过不动点迭代计算语句与基本块的存活集合，记录收敛轨迹并消除死代码。"""

from typing import Dict, List, Optional, Set, Tuple

from src.common.tac import TACInstruction, TACOp, TACProgram
from src.optimizer.cfg import ControlFlowGraph
from src.optimizer.trace import (
    BlockInOut,
    BlockUseDef,
    DataflowIteration,
    LivenessTrace,
    capture_blocks,
)


class LiveVariableAnalyzer:
    def __init__(self, cfg: ControlFlowGraph):
        self.cfg = cfg
        self.last_trace: Optional[LivenessTrace] = None
        self.last_eliminated: List[str] = []

    def compute_use_def(self) -> Tuple[Dict[int, Set[str]], Dict[int, Set[str]]]:
        """计算各基本块的 use 与 def 集合，遵循龙书先用后定与先定后用互斥规则。"""
        use_bb: Dict[int, Set[str]] = {}
        def_bb: Dict[int, Set[str]] = {}

        for bb in self.cfg.blocks:
            bb_use: Set[str] = set()
            bb_def: Set[str] = set()

            for instr in bb.instructions:
                for used_var in instr.get_uses():
                    if used_var not in bb_def:
                        bb_use.add(used_var)
                defined_var = instr.get_def()
                if defined_var is not None and defined_var not in bb_use:
                    bb_def.add(defined_var)

            use_bb[bb.block_id] = bb_use
            def_bb[bb.block_id] = bb_def

        return use_bb, def_bb

    def run_fixed_point_analysis(self) -> Tuple[Dict[int, Set[str]], Dict[int, Set[str]]]:
        """通过后向后序不动点迭代计算各基本块的活跃变量 IN/OUT 集合，并记录每轮快照。"""
        use_bb, def_bb = self.compute_use_def()

        in_bb: Dict[int, Set[str]] = {bb.block_id: set() for bb in self.cfg.blocks}
        out_bb: Dict[int, Set[str]] = {bb.block_id: set() for bb in self.cfg.blocks}

        po_blocks = self.cfg.get_post_order()
        po_order = [bb.block_id for bb in po_blocks]
        iterations_log: List[DataflowIteration] = []

        changed = True
        iteration_num = 0
        while changed:
            changed = False
            iteration_num += 1

            # 按后序遍历基本块，加速后向活跃信息沿前驱链逆向收敛
            for bb in po_blocks:
                bid = bb.block_id
                # 传递方程：OUT[B] = Union_{S in succ(B)} IN[S]
                new_out: Set[str] = set()
                for succ_id in sorted(bb.successors):
                    new_out.update(in_bb[succ_id])

                # 传递方程：IN[B] = use[B] U (OUT[B] - def[B])
                new_in = use_bb[bid] | (new_out - def_bb[bid])

                if new_out != out_bb[bid] or new_in != in_bb[bid]:
                    out_bb[bid] = new_out
                    in_bb[bid] = new_in
                    changed = True

            snapshot_blocks = [
                BlockInOut(
                    block_id=bb.block_id,
                    in_set=sorted(in_bb[bb.block_id]),
                    out_set=sorted(out_bb[bb.block_id]),
                )
                for bb in self.cfg.blocks
            ]
            iterations_log.append(
                DataflowIteration(
                    iteration=iteration_num,
                    changed=changed,
                    blocks=snapshot_blocks,
                )
            )

        block_use_def = [
            BlockUseDef(
                block_id=bb.block_id,
                uses=sorted(use_bb[bb.block_id]),
                defs=sorted(def_bb[bb.block_id]),
            )
            for bb in self.cfg.blocks
        ]
        self.last_trace = LivenessTrace(
            blocks=capture_blocks(self.cfg),
            block_use_def=block_use_def,
            po_order=po_order,
            iterations=iterations_log,
            converged_iterations=iteration_num,
        )
        return in_bb, out_bb

    def compute_statement_liveness(self) -> List[Tuple[TACInstruction, Set[str], Set[str]]]:
        """返回每条指令及其语句级 IN/OUT 活跃变量集合，用于构造变量干扰图与死代码消除。"""
        statement_liveness: List[Tuple[TACInstruction, Set[str], Set[str]]] = []
        for _bid, instr, in_vars, out_vars in self._compute_indexed_statement_liveness():
            statement_liveness.append((instr, in_vars, out_vars))
        return statement_liveness

    def _compute_indexed_statement_liveness(
        self,
    ) -> List[Tuple[int, TACInstruction, Set[str], Set[str]]]:
        """返回附带所属基本块编号的语句级活跃集合序列。"""
        _, out_bb = self.run_fixed_point_analysis()
        indexed_liveness: List[Tuple[int, TACInstruction, Set[str], Set[str]]] = []

        for bb in self.cfg.blocks:
            current_out = set(out_bb[bb.block_id])
            bb_results: List[Tuple[int, TACInstruction, Set[str], Set[str]]] = []
            for instr in reversed(bb.instructions):
                defined = instr.get_def()
                uses = instr.get_uses()
                current_in = set(uses) | (current_out - ({defined} if defined else set()))
                bb_results.append((bb.block_id, instr, set(current_in), set(current_out)))
                current_out = current_in

            indexed_liveness.extend(reversed(bb_results))

        return indexed_liveness

    def eliminate_dead_code(self) -> TACProgram:
        """删除结果不再使用且无可观察副作用的赋值，保留除零等潜在异常指令并记录剔除明细。"""
        indexed_liveness = self._compute_indexed_statement_liveness()
        optimized_instructions: List[TACInstruction] = []
        eliminated: List[str] = []

        for block_id, instr, _in_vars, out_vars in indexed_liveness:
            defined = instr.get_def()
            if (
                defined is not None
                and defined not in out_vars
                and not instr.may_trap()
                and instr.op in (TACOp.ASSIGN_CONST, TACOp.ASSIGN_VAR, TACOp.BINARY, TACOp.UNARY)
            ):
                eliminated.append(f"BB{block_id}: {instr}")
                continue
            optimized_instructions.append(instr.clone())

        self.last_eliminated = eliminated
        if self.last_trace is not None:
            self.last_trace.eliminated_instructions = list(eliminated)
            self.last_trace.elimination_batches = [list(eliminated)] if eliminated else []
            self.last_trace.dce_rounds = 1
        return TACProgram(optimized_instructions)
