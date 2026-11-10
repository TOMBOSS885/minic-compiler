"""构造变量干扰图，并使用 Kempe 启发式算法分配寄存器。"""

from typing import Dict, List, Optional, Set

from src.optimizer.cfg import ControlFlowGraph
from src.optimizer.live_variable import LiveVariableAnalyzer


class InterferenceGraph:
    def __init__(self) -> None:
        self.nodes: Set[str] = set()
        self.adj: Dict[str, Set[str]] = {}

    def add_node(self, node: str) -> None:
        self.nodes.add(node)
        self.adj.setdefault(node, set())

    def add_edge(self, u: str, v: str) -> None:
        if u == v:
            return
        self.add_node(u)
        self.add_node(v)
        self.adj[u].add(v)
        self.adj[v].add(u)

    @classmethod
    def build_from_cfg(cls, cfg: ControlFlowGraph) -> "InterferenceGraph":
        analyzer = LiveVariableAnalyzer(cfg)
        stmt_liveness = analyzer.compute_statement_liveness()
        graph = cls()

        for instr, in_vars, out_vars in stmt_liveness:
            # 即使变量没有干扰边，也需要分配寄存器，避免遗留虚拟名称。
            for variable in instr.get_uses():
                graph.add_node(variable)
            defined = instr.get_def()
            if defined is not None:
                graph.add_node(defined)
            # 同一程序点同时活跃的变量不能共享寄存器
            for v_set in (in_vars, out_vars):
                v_list = list(v_set)
                for i in range(len(v_list)):
                    for j in range(i + 1, len(v_list)):
                        graph.add_edge(v_list[i], v_list[j])

            # 指令定义的变量与其 OUT 集合中的其他活跃变量相互干扰
            defined = instr.get_def()
            if defined:
                for live_v in out_vars:
                    if live_v != defined:
                        graph.add_edge(defined, live_v)

        return graph

    def to_dot(self, colors: Optional[Dict[str, str]] = None) -> str:
        """导出干扰图的 DOT 文本，可按寄存器分配结果为节点着色。"""
        dot_lines = ["graph InterferenceGraph {", '    node [style=filled, fontname="Courier"];']
        color_palette = ["#ff9999", "#99ccff", "#99ff99", "#ffcc99", "#cc99ff", "#ffff99"]

        for node in sorted(list(self.nodes)):
            col_attr = ""
            if colors and node in colors:
                reg_name = colors[node]
                # 根据寄存器编号选择节点颜色
                reg_idx = (
                    int(reg_name[1:]) if reg_name.startswith("R") and reg_name[1:].isdigit() else 0
                )
                bg = color_palette[reg_idx % len(color_palette)]
                col_attr = f', fillcolor="{bg}", label="{node} ({reg_name})"'
            else:
                col_attr = ', fillcolor="#eeeeee"'
            dot_lines.append(f'    "{node}" [{col_attr[2:]}];')

        seen_edges = set()
        for u in sorted(self.nodes):
            for v in sorted(self.adj.get(u, set())):
                edge = tuple(sorted([u, v]))
                if edge not in seen_edges:
                    seen_edges.add(edge)
                    dot_lines.append(f'    "{edge[0]}" -- "{edge[1]}";')

        dot_lines.append("}")
        return "\n".join(dot_lines)


class GraphColoringAllocator:
    def __init__(self, interference_graph: InterferenceGraph):
        self.graph = interference_graph

    def allocate(self, max_registers: Optional[int] = None) -> Dict[str, str]:
        """使用 Kempe 启发式算法着色，返回变量名到物理寄存器名的映射。"""
        # 始终按名称排序遍历，确保跨进程、跨哈希种子的寄存器分配结果一致。
        nodes = set(self.graph.nodes)
        adj = {n: set(self.graph.adj.get(n, set())) for n in nodes}

        stack: List[str] = []

        # 简化阶段
        k = max_registers if max_registers else max(len(nodes), 1)
        remaining = set(nodes)

        while remaining:
            # 寻找度数小于可用颜色数的节点
            candidate = None
            for node in sorted(remaining):
                if len(adj[node] & remaining) < k:
                    candidate = node
                    break

            if candidate is None:
                # 图较稠密时，优先选择度数最小的节点
                candidate = min(
                    remaining,
                    key=lambda n: (len(adj[n] & remaining), n),
                )

            remaining.remove(candidate)
            stack.append(candidate)

        # 回栈着色阶段
        colors: Dict[str, int] = {}
        while stack:
            node = stack.pop()
            neighbor_colors = {colors[nb] for nb in self.graph.adj.get(node, set()) if nb in colors}

            # 选择与邻居不冲突的最小颜色编号
            c = 0
            while c in neighbor_colors:
                c += 1
            colors[node] = c

        # 将颜色编号转换为物理寄存器名
        reg_map = {node: f"R{col_id}" for node, col_id in colors.items()}
        return reg_map
