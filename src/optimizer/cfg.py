"""
Control Flow Graph (CFG) and Basic Block Partitioning for MiniC TAC.
"""

from typing import List, Dict, Set, Optional
from dataclasses import dataclass, field
from src.common.tac import TACInstruction, TACOp, TACProgram


@dataclass
class BasicBlock:
    block_id: int
    instructions: List[TACInstruction] = field(default_factory=list)
    predecessors: Set[int] = field(default_factory=set)
    successors: Set[int] = field(default_factory=set)

    def is_empty(self) -> bool:
        return len(self.instructions) == 0

    def get_leader(self) -> Optional[TACInstruction]:
        return self.instructions[0] if self.instructions else None

    def get_terminator(self) -> Optional[TACInstruction]:
        return self.instructions[-1] if self.instructions else None

    def to_string(self) -> str:
        lines = [f"--- Block {self.block_id} ---"]
        for instr in self.instructions:
            lines.append(f"  {str(instr)}")
        return "\n".join(lines)


class ControlFlowGraph:
    def __init__(self, blocks: List[BasicBlock]):
        self.blocks = blocks
        self.block_map: Dict[int, BasicBlock] = {b.block_id: b for b in blocks}

    @classmethod
    def build(cls, tac_program: TACProgram) -> "ControlFlowGraph":
        instructions = tac_program.instructions
        if not instructions:
            return cls([])

        # Step 1: Identify Leader indices
        leaders: Set[int] = {0}
        label_to_index: Dict[str, int] = {}

        for idx, instr in enumerate(instructions):
            if instr.op == TACOp.LABEL:
                label_to_index[str(instr.arg1)] = idx

        for idx, instr in enumerate(instructions):
            if instr.op == TACOp.LABEL:
                # Every label starts a basic block, even when no jump points
                # to it yet.
                leaders.add(idx)
            if instr.op == TACOp.CJMP:
                # Target of jumps are leaders
                if instr.label_true in label_to_index:
                    leaders.add(label_to_index[instr.label_true])
                if instr.label_false in label_to_index:
                    leaders.add(label_to_index[instr.label_false])
                # Next instruction after jump is leader
                if idx + 1 < len(instructions):
                    leaders.add(idx + 1)
            elif instr.op == TACOp.JMP:
                if instr.arg1 in label_to_index:
                    leaders.add(label_to_index[str(instr.arg1)])
                if idx + 1 < len(instructions):
                    leaders.add(idx + 1)

        sorted_leaders = sorted(list(leaders))

        # Step 2: Form Basic Blocks
        blocks: List[BasicBlock] = []
        label_to_block_id: Dict[str, int] = {}

        for b_id, start_idx in enumerate(sorted_leaders):
            end_idx = sorted_leaders[b_id + 1] if b_id + 1 < len(sorted_leaders) else len(instructions)
            bb_instrs = instructions[start_idx:end_idx]
            bb = BasicBlock(block_id=b_id, instructions=bb_instrs)
            blocks.append(bb)

            # Record any labels in this block
            for instr in bb_instrs:
                if instr.op == TACOp.LABEL:
                    label_to_block_id[str(instr.arg1)] = b_id

        # Step 3: Add Control Flow Edges
        for b_id, bb in enumerate(blocks):
            if bb.is_empty():
                continue
            # The empty-block case was handled above, so this access is safe
            # and keeps the terminator type concrete for the edge rules.
            term = bb.instructions[-1]

            if term.op == TACOp.CJMP:
                t_bid = (
                    label_to_block_id.get(term.label_true)
                    if term.label_true is not None
                    else None
                )
                f_bid = (
                    label_to_block_id.get(term.label_false)
                    if term.label_false is not None
                    else None
                )
                if t_bid is not None:
                    bb.successors.add(t_bid)
                    blocks[t_bid].predecessors.add(b_id)
                if f_bid is not None:
                    bb.successors.add(f_bid)
                    blocks[f_bid].predecessors.add(b_id)

            elif term.op == TACOp.JMP:
                target_bid = label_to_block_id.get(str(term.arg1))
                if target_bid is not None:
                    bb.successors.add(target_bid)
                    blocks[target_bid].predecessors.add(b_id)

            else:
                # Fall through to next block
                if b_id + 1 < len(blocks):
                    bb.successors.add(b_id + 1)
                    blocks[b_id + 1].predecessors.add(b_id)

        return cls(blocks)

    def get_post_order(self) -> List[BasicBlock]:
        """Returns blocks in Post-Order (optimal for backward dataflow analysis)."""
        visited = set()
        order = []

        def dfs(bid: int):
            visited.add(bid)
            if bid in self.block_map:
                for succ in sorted(list(self.block_map[bid].successors)):
                    if succ not in visited:
                        dfs(succ)
                order.append(self.block_map[bid])

        if self.blocks:
            dfs(self.blocks[0].block_id)
            for b in self.blocks:
                if b.block_id not in visited:
                    dfs(b.block_id)
        return order

    def get_rpo(self) -> List[BasicBlock]:
        """Returns blocks in Reverse Post-Order (RPO, optimal for forward dataflow analysis)."""
        return list(reversed(self.get_post_order()))

    def to_dot(self) -> str:
        """Export CFG in Graphviz DOT format."""
        dot_lines = ["digraph CFG {", '    node [shape=box, fontname="Courier"];']
        for bb in self.blocks:
            label_content = f"BB{bb.block_id}:\\n" + "\\n".join(str(i).replace('"', '\\"') for i in bb.instructions)
            dot_lines.append(f'    B{bb.block_id} [label="{label_content}"];')

        for bb in self.blocks:
            for succ in sorted(list(bb.successors)):
                dot_lines.append(f"    B{bb.block_id} -> B{succ};")

        dot_lines.append("}")
        return "\n".join(dot_lines)

    def to_mermaid(self) -> str:
        """Export CFG in Mermaid flowchart format."""
        lines = ["flowchart TD"]
        for bb in self.blocks:
            content = "<br/>".join(str(i).replace('"', "'") for i in bb.instructions)
            lines.append(f'    B{bb.block_id}["BB{bb.block_id}<br/>{content}"]')
        for bb in self.blocks:
            for succ in sorted(list(bb.successors)):
                lines.append(f"    B{bb.block_id} --> B{succ}")
        return "\n".join(lines)
