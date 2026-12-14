"""构造变量活跃干扰图，并使用 Kempe 启发式图着色算法分配虚拟寄存器。"""

from typing import Dict, List, Optional, Set, Tuple

from src.optimizer.cfg import ControlFlowGraph
from src.optimizer.live_variable import LiveVariableAnalyzer
from src.optimizer.trace import RegAllocTrace


class InterferenceGraph:
    """无向变量活跃干扰图：节点为虚拟变量，边代表两变量在某程序点同时活跃。"""

    _COLOR_PALETTE = (
        "#ff9999",
        "#99ccff",
        "#99ff99",
        "#ffcc99",
        "#cc99ff",
        "#ffff99",
        "#80e5ff",
        "#ffb3e6",
    )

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

    def get_edges(self) -> List[Tuple[str, str]]:
        """返回按字典序规范化去重后的无向活跃冲突边列表。"""
        seen_edges: Set[Tuple[str, str]] = set()
        for u in sorted(self.nodes):
            for v in sorted(self.adj.get(u, set())):
                a, b = (u, v) if u < v else (v, u)
                seen_edges.add((a, b))
        return sorted(seen_edges)

    @classmethod
    def build_from_cfg(cls, cfg: ControlFlowGraph) -> "InterferenceGraph":
        analyzer = LiveVariableAnalyzer(cfg)
        stmt_liveness = analyzer.compute_statement_liveness()
        graph = cls()

        for instr, in_vars, out_vars in stmt_liveness:
            # 即使孤立变量无冲突边，也必须纳入干扰图以分配虚拟寄存器。
            for variable in instr.get_uses():
                graph.add_node(variable)
            defined = instr.get_def()
            if defined is not None:
                graph.add_node(defined)

            # 同一程序点同时活跃的变量不能共享同一虚拟寄存器
            for v_set in (in_vars, out_vars):
                v_list = sorted(v_set)
                for i in range(len(v_list)):
                    for j in range(i + 1, len(v_list)):
                        graph.add_edge(v_list[i], v_list[j])

            # 定义变量会覆盖目标寄存器，故与指令出口处所有其他活跃变量冲突
            if defined is not None:
                for live_v in sorted(out_vars):
                    if live_v != defined:
                        graph.add_edge(defined, live_v)

        return graph

    @staticmethod
    def _escape_dot(text: str) -> str:
        return text.replace("\\", "\\\\").replace('"', '\\"')

    def to_dot(self, colors: Optional[Dict[str, str]] = None) -> str:
        """导出干扰图的 DOT 文本，可按寄存器分配结果为节点填充对应颜色。"""
        dot_lines = ["graph InterferenceGraph {", '    node [style=filled, fontname="Courier"];']

        for node in sorted(self.nodes):
            escaped_node = self._escape_dot(node)
            if colors and node in colors:
                reg_name = colors[node]
                escaped_reg = self._escape_dot(reg_name)
                reg_idx = (
                    int(reg_name[1:]) if reg_name.startswith("R") and reg_name[1:].isdigit() else 0
                )
                bg = self._COLOR_PALETTE[reg_idx % len(self._COLOR_PALETTE)]
                attr = f'fillcolor="{bg}", label="{escaped_node} ({escaped_reg})"'
            else:
                attr = 'fillcolor="#eeeeee"'
            dot_lines.append(f'    "{escaped_node}" [{attr}];')

        for u, v in self.get_edges():
            dot_lines.append(f'    "{self._escape_dot(u)}" -- "{self._escape_dot(v)}";')

        dot_lines.append("}")
        return "\n".join(dot_lines)


class GraphColoringAllocator:
    """基于 Kempe 化简栈启发式的无向干扰图寄存器着色分配器。"""

    def __init__(self, interference_graph: InterferenceGraph):
        self.graph = interference_graph
        self.last_trace: Optional[RegAllocTrace] = None

    def allocate_with_trace(
        self, max_registers: Optional[int] = None
    ) -> Tuple[Dict[str, str], RegAllocTrace]:
        """执行图着色分配并返回寄存器映射与完整 Kempe 化简栈追踪。"""
        # 始终按变量名称排序遍历，确保跨进程、跨哈希种子的分配结果完全确定。
        nodes = set(self.graph.nodes)
        adj = {n: set(self.graph.adj.get(n, set())) for n in nodes}

        stack: List[str] = []
        if max_registers is not None and (type(max_registers) is not int or max_registers < 1):
            raise ValueError("max_registers must be a positive integer")
        k = max_registers if max_registers else max(len(nodes), 1)
        remaining = set(nodes)

        # 第一阶段：按度数小于 k 规则迭代化简并压栈
        while remaining:
            candidate: Optional[str] = None
            for node in sorted(remaining):
                if len(adj[node] & remaining) < k:
                    candidate = node
                    break

            if candidate is None:
                # 图较稠密时选取当前剩余子图中度数最小的节点乐观压栈
                candidate = min(
                    remaining,
                    key=lambda n: (len(adj[n] & remaining), n),
                )

            remaining.remove(candidate)
            stack.append(candidate)

        simplify_order = list(stack)

        # 第二阶段：弹栈重构并贪心选取与已着色邻居不冲突的最小虚拟寄存器编号
        colors: Dict[str, int] = {}
        while stack:
            node = stack.pop()
            neighbor_colors = {colors[nb] for nb in self.graph.adj.get(node, set()) if nb in colors}

            color_id = 0
            while color_id in neighbor_colors:
                color_id += 1
            if color_id >= k:
                raise ValueError(f"Cannot allocate within {k} registers without spilling")
            colors[node] = color_id

        reg_map = {node: f"R{colors[node]}" for node in sorted(colors.keys())}
        trace = RegAllocTrace(
            nodes=sorted(self.graph.nodes),
            edges=self.graph.get_edges(),
            simplify_stack=simplify_order,
            reg_map=dict(reg_map),
        )
        self.last_trace = trace
        return reg_map, trace

    def allocate(self, max_registers: Optional[int] = None) -> Dict[str, str]:
        """使用 Kempe 启发式算法着色，返回变量名到虚拟寄存器名的映射。"""
        reg_map, _ = self.allocate_with_trace(max_registers=max_registers)
        return reg_map
