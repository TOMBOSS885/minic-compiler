"""
Reaching Definitions Analysis and Constant Propagation / Folding.
Faithfully implements the forward dataflow equations and fixed-point iteration
from the classroom lecture.
"""

from typing import Dict, Set, List, Tuple, Optional
from dataclasses import dataclass
from src.common.tac import TACInstruction, TACOp, TACProgram
from src.optimizer.cfg import ControlFlowGraph


@dataclass
class Definition:
    def_id: int
    variable: str
    instr: TACInstruction
    constant_val: Optional[int] = None  # if this definition is an assignment of a constant


class ReachingDefinitionsAnalyzer:
    def __init__(self, cfg: ControlFlowGraph):
        self.cfg = cfg
        self.definitions: Dict[int, Definition] = {}
        self.var_to_defs: Dict[str, Set[int]] = {}
        self._collect_definitions()

    def _collect_definitions(self) -> None:
        def_id_counter = 1
        for bb in self.cfg.blocks:
            for instr in bb.instructions:
                var = instr.get_def()
                if var:
                    cval = None
                    if instr.op == TACOp.ASSIGN_CONST and isinstance(instr.arg1, int):
                        cval = instr.arg1
                    d = Definition(def_id=def_id_counter, variable=var, instr=instr, constant_val=cval)
                    self.definitions[def_id_counter] = d
                    self.var_to_defs.setdefault(var, set()).add(def_id_counter)
                    # Annotate instruction with def_id
                    setattr(instr, "_def_id", def_id_counter)
                    def_id_counter += 1

    def run_fixed_point_analysis(self) -> Tuple[Dict[int, Set[int]], Dict[int, Set[int]]]:
        """
        Computes IN and OUT definition sets for each basic block using fixed-point iteration.
        Returns (in_sets, out_sets).
        """
        # Step 1: Compute gen and kill for each basic block
        gen_bb: Dict[int, Set[int]] = {}
        kill_bb: Dict[int, Set[int]] = {}

        for bb in self.cfg.blocks:
            gen: Set[int] = set()
            kill: Set[int] = set()

            for instr in bb.instructions:
                did = getattr(instr, "_def_id", None)
                if did is not None:
                    var = self.definitions[did].variable
                    # Kill other definitions of the same variable
                    other_defs = self.var_to_defs.get(var, set()) - {did}
                    kill.update(other_defs)
                    gen = (gen - other_defs) | {did}

            gen_bb[bb.block_id] = gen
            kill_bb[bb.block_id] = kill

        # Step 2: Fixed-point iteration
        in_bb: Dict[int, Set[int]] = {bb.block_id: set() for bb in self.cfg.blocks}
        out_bb: Dict[int, Set[int]] = {bb.block_id: set() for bb in self.cfg.blocks}

        changed = True
        iterations = 0
        while changed:
            changed = False
            iterations += 1

            # Traverse blocks in Reverse Post-Order (RPO) for fastest convergence
            for bb in self.cfg.get_rpo():
                bid = bb.block_id
                # IN[B] = Union_{P in pred(B)} OUT[P]
                new_in: Set[int] = set()
                for pid in bb.predecessors:
                    new_in.update(out_bb[pid])
                in_bb[bid] = new_in

                # OUT[B] = gen[B] U (IN[B] \ kill[B])
                new_out = gen_bb[bid] | (new_in - kill_bb[bid])
                if new_out != out_bb[bid]:
                    out_bb[bid] = new_out
                    changed = True

        return in_bb, out_bb

    def optimize_constant_propagation(self) -> TACProgram:
        """
        Performs constant folding and propagation driven by reaching definitions.
        """
        in_bb, _ = self.run_fixed_point_analysis()
        new_instructions: List[TACInstruction] = []

        for bb in self.cfg.blocks:
            current_in = set(in_bb[bb.block_id])

            for instr in bb.instructions:
                # 1. Try to propagate constants into uses in this instruction
                if instr.op == TACOp.ASSIGN_VAR:
                    src_var = instr.arg1
                    if isinstance(src_var, str):
                        cval = self._find_single_constant_def(src_var, current_in)
                        if cval is not None:
                            self._replace_with_constant(instr, cval)

                elif instr.op == TACOp.BINARY:
                    if isinstance(instr.arg1, str):
                        c1 = self._find_single_constant_def(instr.arg1, current_in)
                        if c1 is not None:
                            instr.arg1 = c1
                    if isinstance(instr.arg2, str):
                        c2 = self._find_single_constant_def(instr.arg2, current_in)
                        if c2 is not None:
                            instr.arg2 = c2

                    # Constant Folding: if both operands are int literals
                    if (
                        isinstance(instr.arg1, int)
                        and isinstance(instr.arg2, int)
                        and instr.operator is not None
                    ):
                        folded_val = self._eval_const_binary(instr.operator, instr.arg1, instr.arg2)
                        if folded_val is not None:
                            self._replace_with_constant(instr, folded_val)

                elif instr.op == TACOp.UNARY:
                    if isinstance(instr.arg1, str):
                        c = self._find_single_constant_def(instr.arg1, current_in)
                        if c is not None:
                            instr.arg1 = c
                    if isinstance(instr.arg1, int) and instr.operator is not None:
                        folded_val = self._eval_const_unary(instr.operator, instr.arg1)
                        if folded_val is not None:
                            self._replace_with_constant(instr, folded_val)

                # Update current_in definitions within block
                did = getattr(instr, "_def_id", None)
                if did is not None:
                    var = self.definitions[did].variable
                    other_defs = self.var_to_defs.get(var, set())
                    current_in = (current_in - other_defs) | {did}

                new_instructions.append(instr)

        return TACProgram(new_instructions)

    def _replace_with_constant(self, instr: TACInstruction, value: int) -> None:
        """Rewrite an instruction as ``x = value`` and update its definition."""
        instr.op = TACOp.ASSIGN_CONST
        instr.arg1 = value
        instr.arg2 = None
        instr.operator = None

        def_id = getattr(instr, "_def_id", None)
        if def_id is not None:
            # Later instructions in the same block can use this newly found
            # constant during the same propagation pass.
            self.definitions[def_id].constant_val = value

    def _find_single_constant_def(self, var: str, reaching_defs: Set[int]) -> Optional[int]:
        var_defs = [self.definitions[d] for d in reaching_defs if d in self.definitions and self.definitions[d].variable == var]
        if not var_defs:
            return None
        # Check if all reaching definitions agree on the exact same constant
        vals = [d.constant_val for d in var_defs]
        if None in vals:
            return None
        if len(set(vals)) == 1:
            return vals[0]
        return None

    def _eval_const_binary(self, op: str, left: int, right: int) -> Optional[int]:
        if op == "+":
            return left + right
        if op == "-":
            return left - right
        if op == "*":
            return left * right
        if op == "/":
            if right == 0:
                return None
            # Truncate toward zero without converting to float.  The float
            # based form loses precision and can overflow for large literals.
            quotient = abs(left) // abs(right)
            return -quotient if (left < 0) != (right < 0) else quotient
        if op == "<":
            return 1 if left < right else 0
        if op == "<=":
            return 1 if left <= right else 0
        if op == ">":
            return 1 if left > right else 0
        if op == ">=":
            return 1 if left >= right else 0
        if op == "==":
            return 1 if left == right else 0
        if op == "!=":
            return 1 if left != right else 0
        if op == "&&":
            return 1 if (left != 0 and right != 0) else 0
        if op == "||":
            return 1 if (left != 0 or right != 0) else 0
        return None

    def _eval_const_unary(self, op: str, operand: int) -> Optional[int]:
        if op == "-":
            return -operand
        if op == "!":
            return 0 if operand != 0 else 1
        return None
