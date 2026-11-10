"""
Live Variable Analysis and Dead Code Elimination.
Implements the backward dataflow equations, fixed-point iteration,
and variable liveness tracking as explained in the classroom lecture.
"""

from typing import Dict, Set, List, Tuple
from src.common.tac import TACInstruction, TACOp, TACProgram
from src.optimizer.cfg import ControlFlowGraph


class LiveVariableAnalyzer:
    def __init__(self, cfg: ControlFlowGraph):
        self.cfg = cfg

    def run_fixed_point_analysis(self) -> Tuple[Dict[int, Set[str]], Dict[int, Set[str]]]:
        """
        Computes IN and OUT live variable sets for each basic block using backward fixed-point iteration.
        Returns (in_sets, out_sets).
        """
        # Step 1: Compute def and use sets for each basic block
        use_bb: Dict[int, Set[str]] = {}
        def_bb: Dict[int, Set[str]] = {}

        for bb in self.cfg.blocks:
            bb_use: Set[str] = set()
            bb_def: Set[str] = set()

            for instr in bb.instructions:
                uses = instr.get_uses()
                # If used before defined in this block, it belongs to use_bb
                for u in uses:
                    if u not in bb_def:
                        bb_use.add(u)
                defined = instr.get_def()
                if defined:
                    bb_def.add(defined)

            use_bb[bb.block_id] = bb_use
            def_bb[bb.block_id] = bb_def

        # Step 2: Backward Fixed-Point Iteration
        in_bb: Dict[int, Set[str]] = {bb.block_id: set() for bb in self.cfg.blocks}
        out_bb: Dict[int, Set[str]] = {bb.block_id: set() for bb in self.cfg.blocks}

        changed = True
        iterations = 0
        while changed:
            changed = False
            iterations += 1

            # Traverse blocks in Post-Order (optimal for backward dataflow analysis)
            for bb in self.cfg.get_post_order():
                bid = bb.block_id
                # OUT[B] = Union_{S in succ(B)} IN[S]
                new_out: Set[str] = set()
                for succ_id in bb.successors:
                    new_out.update(in_bb[succ_id])
                out_bb[bid] = new_out

                # IN[B] = use[B] U (OUT[B] \ def[B])
                new_in = use_bb[bid] | (new_out - def_bb[bid])
                if new_in != in_bb[bid]:
                    in_bb[bid] = new_in
                    changed = True

        return in_bb, out_bb

    def compute_statement_liveness(self) -> List[Tuple[TACInstruction, Set[str], Set[str]]]:
        """
        Computes (instruction, in_vars, out_vars) for every single instruction in the program.
        Crucial for building the Interference Graph!
        """
        _, out_bb = self.run_fixed_point_analysis()
        statement_liveness: List[Tuple[TACInstruction, Set[str], Set[str]]] = []

        for bb in self.cfg.blocks:
            current_out = set(out_bb[bb.block_id])
            bb_results = []
            for instr in reversed(bb.instructions):
                # IN[S] = use[S] U (OUT[S] \ def[S])
                defined = instr.get_def()
                uses = instr.get_uses()
                current_in = set(uses) | (current_out - ({defined} if defined else set()))
                bb_results.append((instr, set(current_in), set(current_out)))
                current_out = current_in

            statement_liveness.extend(reversed(bb_results))

        return statement_liveness

    def eliminate_dead_code(self) -> TACProgram:
        """
        Removes assignments to variables that are dead (not in OUT set of the instruction)
        and have no observable side effects (not print or control transfer).
        """
        stmt_liveness = self.compute_statement_liveness()
        optimized_instructions: List[TACInstruction] = []

        for instr, _in_vars, out_vars in stmt_liveness:
            defined = instr.get_def()
            # If instruction defines a variable, but that variable is NOT live at OUT,
            # and it's a simple assignment/binary/unary, it's dead code!
            if (
                defined
                and (defined not in out_vars)
                and not instr.may_trap()
                and instr.op in (
                TACOp.ASSIGN_CONST, TACOp.ASSIGN_VAR, TACOp.BINARY, TACOp.UNARY
                )
            ):
                # Skip dead assignment
                continue
            optimized_instructions.append(instr)

        return TACProgram(optimized_instructions)
