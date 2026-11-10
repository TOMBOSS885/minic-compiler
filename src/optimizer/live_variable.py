"""后向活跃变量分析：通过不动点迭代计算语句与基本块的存活集合，并消除死代码。"""

from typing import Dict, Set, List, Tuple
from src.common.tac import TACInstruction, TACOp, TACProgram
from src.optimizer.cfg import ControlFlowGraph


class LiveVariableAnalyzer:
    def __init__(self, cfg: ControlFlowGraph):
        self.cfg = cfg

    def run_fixed_point_analysis(self) -> Tuple[Dict[int, Set[str]], Dict[int, Set[str]]]:
        """通过后向不动点迭代计算各基本块的活跃变量 IN/OUT 集合。"""
        # 计算各基本块的 def 和 use 集合
        use_bb: Dict[int, Set[str]] = {}
        def_bb: Dict[int, Set[str]] = {}

        for bb in self.cfg.blocks:
            bb_use: Set[str] = set()
            bb_def: Set[str] = set()

            for instr in bb.instructions:
                uses = instr.get_uses()
                # 基本块内先使用后定义的变量加入 use 集合
                for u in uses:
                    if u not in bb_def:
                        bb_use.add(u)
                defined = instr.get_def()
                if defined:
                    bb_def.add(defined)

            use_bb[bb.block_id] = bb_use
            def_bb[bb.block_id] = bb_def

        # 执行后向不动点迭代
        in_bb: Dict[int, Set[str]] = {bb.block_id: set() for bb in self.cfg.blocks}
        out_bb: Dict[int, Set[str]] = {bb.block_id: set() for bb in self.cfg.blocks}

        changed = True
        iterations = 0
        while changed:
            changed = False
            iterations += 1

            # 按后序遍历基本块，促进后向分析收敛
            for bb in self.cfg.get_post_order():
                bid = bb.block_id
                # 数据流方程：OUT[B] = Union_{S in succ(B)} IN[S]
                new_out: Set[str] = set()
                for succ_id in bb.successors:
                    new_out.update(in_bb[succ_id])
                out_bb[bid] = new_out

                # 数据流方程：IN[B] = use[B] U (OUT[B] \ def[B])
                new_in = use_bb[bid] | (new_out - def_bb[bid])
                if new_in != in_bb[bid]:
                    in_bb[bid] = new_in
                    changed = True

        return in_bb, out_bb

    def compute_statement_liveness(self) -> List[Tuple[TACInstruction, Set[str], Set[str]]]:
        """返回每条指令及其 IN/OUT 活跃变量集合，用于构造变量干扰图。"""
        _, out_bb = self.run_fixed_point_analysis()
        statement_liveness: List[Tuple[TACInstruction, Set[str], Set[str]]] = []

        for bb in self.cfg.blocks:
            current_out = set(out_bb[bb.block_id])
            bb_results = []
            for instr in reversed(bb.instructions):
                # 数据流方程：IN[S] = use[S] U (OUT[S] \ def[S])
                defined = instr.get_def()
                uses = instr.get_uses()
                current_in = set(uses) | (current_out - ({defined} if defined else set()))
                bb_results.append((instr, set(current_in), set(current_out)))
                current_out = current_in

            statement_liveness.extend(reversed(bb_results))

        return statement_liveness

    def eliminate_dead_code(self) -> TACProgram:
        """删除结果不再使用且无可观察副作用的赋值，保留可能触发异常的运算。"""
        stmt_liveness = self.compute_statement_liveness()
        optimized_instructions: List[TACInstruction] = []

        for instr, _in_vars, out_vars in stmt_liveness:
            defined = instr.get_def()
            # 结果在 OUT 集合中不活跃且运算不会触发异常时，可删除该定义。
            if (
                defined
                and (defined not in out_vars)
                and not instr.may_trap()
                and instr.op in (
                TACOp.ASSIGN_CONST, TACOp.ASSIGN_VAR, TACOp.BINARY, TACOp.UNARY
                )
            ):
                # 删除无用赋值
                continue
            optimized_instructions.append(instr)

        return TACProgram(optimized_instructions)
