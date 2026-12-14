"""基本块划分、控制流图构造及 DOT、Mermaid 导出。"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set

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
            lines.append(f"  {instr}")
        return "\n".join(lines)


class ControlFlowGraph:
    def __init__(self, blocks: List[BasicBlock]):
        self.blocks = blocks
        self.block_map: Dict[int, BasicBlock] = {b.block_id: b for b in blocks}

    @classmethod
    def build(cls, tac_program: TACProgram) -> "ControlFlowGraph":
        """基于首指令规则划分基本块并构建前驱后继边，内部保存指令值拷贝避免共享可变状态。"""
        instructions = tac_program.instructions
        if not instructions:
            return cls([])

        # 识别基本块首指令位置
        leaders: Set[int] = {0}
        label_to_index: Dict[str, int] = {}

        for idx, instr in enumerate(instructions):
            if instr.op == TACOp.LABEL:
                label_to_index[str(instr.arg1)] = idx

        for idx, instr in enumerate(instructions):
            if instr.op == TACOp.LABEL:
                # 每个标号都开始新基本块，包括没有跳转引用的标号。
                leaders.add(idx)
            if instr.op == TACOp.CJMP:
                # 跳转目标标号必须是基本块首指令
                if instr.label_true in label_to_index:
                    leaders.add(label_to_index[instr.label_true])
                if instr.label_false in label_to_index:
                    leaders.add(label_to_index[instr.label_false])
                # 跳转指令之后的第一条指令也开始新基本块
                if idx + 1 < len(instructions):
                    leaders.add(idx + 1)
            elif instr.op == TACOp.JMP:
                if instr.arg1 in label_to_index:
                    leaders.add(label_to_index[str(instr.arg1)])
                if idx + 1 < len(instructions):
                    leaders.add(idx + 1)

        sorted_leaders = sorted(leaders)

        # 按首指令位置划分基本块，并对指令做独立值拷贝
        blocks: List[BasicBlock] = []
        label_to_block_id: Dict[str, int] = {}

        for b_id, start_idx in enumerate(sorted_leaders):
            end_idx = (
                sorted_leaders[b_id + 1] if b_id + 1 < len(sorted_leaders) else len(instructions)
            )
            bb_instrs = [instr.clone() for instr in instructions[start_idx:end_idx]]
            bb = BasicBlock(block_id=b_id, instructions=bb_instrs)
            blocks.append(bb)

            # 记录当前块包含的全部标号
            for instr in bb_instrs:
                if instr.op == TACOp.LABEL:
                    label_to_block_id[str(instr.arg1)] = b_id

        # 连接控制流图的前驱和后继
        for b_id, bb in enumerate(blocks):
            if bb.is_empty():
                continue
            term = bb.instructions[-1]

            if term.op == TACOp.CJMP:
                t_bid = (
                    label_to_block_id.get(term.label_true) if term.label_true is not None else None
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
                # 普通指令顺序执行到下一基本块
                if b_id + 1 < len(blocks):
                    bb.successors.add(b_id + 1)
                    blocks[b_id + 1].predecessors.add(b_id)

        return cls(blocks)

    def reachable_blocks(self) -> List[BasicBlock]:
        """只从入口沿控制流边搜索，按原程序顺序返回可达块，保留隐式顺序边。"""
        if not self.blocks:
            return []
        pending = [self.blocks[0].block_id]
        visited: Set[int] = set()
        while pending:
            bid = pending.pop()
            if bid in visited:
                continue
            visited.add(bid)
            pending.extend(self.block_map[bid].successors - visited)
        return [block for block in self.blocks if block.block_id in visited]

    def get_post_order(self) -> List[BasicBlock]:
        """返回基本块的后序遍历，供后向数据流分析使用。"""
        visited: Set[int] = set()
        order: List[BasicBlock] = []

        def dfs(bid: int) -> None:
            visited.add(bid)
            if bid in self.block_map:
                for succ in sorted(self.block_map[bid].successors):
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
        """返回基本块的逆后序遍历，供前向数据流分析使用。"""
        return list(reversed(self.get_post_order()))

    def to_dot(self) -> str:
        """将控制流图导出为 Graphviz DOT 文本。"""
        dot_lines = ["digraph CFG {", '    node [shape=box, fontname="Courier"];']
        for bb in self.blocks:
            escaped_instrs = [
                str(i).replace("\\", "\\\\").replace('"', '\\"') for i in bb.instructions
            ]
            label_content = f"BB{bb.block_id}:\\n" + "\\n".join(escaped_instrs)
            dot_lines.append(f'    B{bb.block_id} [label="{label_content}"];')

        for bb in self.blocks:
            for succ in sorted(bb.successors):
                dot_lines.append(f"    B{bb.block_id} -> B{succ};")

        dot_lines.append("}")
        return "\n".join(dot_lines)

    def to_mermaid(self) -> str:
        """将控制流图导出为 Mermaid 流程图文本。"""
        lines = ["flowchart TD"]
        for bb in self.blocks:
            content = "<br/>".join(str(i).replace('"', "'") for i in bb.instructions)
            lines.append(f'    B{bb.block_id}["BB{bb.block_id}<br/>{content}"]')
        for bb in self.blocks:
            for succ in sorted(bb.successors):
                lines.append(f"    B{bb.block_id} --> B{succ}")
        return "\n".join(lines)
