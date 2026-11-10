"""
Interference Graph Construction and Kempe Graph Coloring Register Allocator.
Directly implements the graph coloring register allocation explained in class.
"""

from typing import Dict, Set, List, Tuple, Optional
from src.optimizer.live_variable import LiveVariableAnalyzer
from src.optimizer.cfg import ControlFlowGraph


class InterferenceGraph:
    def __init__(self):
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
            # All variables live at the same point interfere with each other
            for v_set in (in_vars, out_vars):
                v_list = list(v_set)
                for i in range(len(v_list)):
                    for j in range(i + 1, len(v_list)):
                        graph.add_edge(v_list[i], v_list[j])

            # A variable defined in S interferes with all variables live at OUT of S
            defined = instr.get_def()
            if defined:
                for live_v in out_vars:
                    if live_v != defined:
                        graph.add_edge(defined, live_v)

        return graph

    def to_dot(self, colors: Optional[Dict[str, str]] = None) -> str:
        """Export interference graph to Graphviz DOT format with optional node colors."""
        dot_lines = ["graph InterferenceGraph {", '    node [style=filled, fontname="Courier"];']
        color_palette = ["#ff9999", "#99ccff", "#99ff99", "#ffcc99", "#cc99ff", "#ffff99"]

        for node in sorted(list(self.nodes)):
            col_attr = ""
            if colors and node in colors:
                reg_name = colors[node]
                # Pick a color based on register name
                reg_idx = int(reg_name[1:]) if reg_name.startswith("R") and reg_name[1:].isdigit() else 0
                bg = color_palette[reg_idx % len(color_palette)]
                col_attr = f', fillcolor="{bg}", label="{node} ({reg_name})"'
            else:
                col_attr = ', fillcolor="#eeeeee"'
            dot_lines.append(f'    "{node}" [{col_attr[2:]}];')

        seen_edges = set()
        for u in self.nodes:
            for v in self.adj.get(u, set()):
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
        """
        Colors the interference graph using Kempe's heuristic algorithm.
        Returns a mapping from variable name -> physical register name (e.g. 't1' -> 'R0').
        """
        # Use sorted traversal everywhere so allocation and generated
        # artifacts are reproducible across Python processes and hash seeds.
        nodes = set(self.graph.nodes)
        adj = {n: set(self.graph.adj.get(n, set())) for n in nodes}

        stack: List[str] = []

        # Simplification phase
        k = max_registers if max_registers else max(len(nodes), 1)
        remaining = set(nodes)

        while remaining:
            # Find a node with degree < k
            candidate = None
            for node in sorted(remaining):
                if len(adj[node] & remaining) < k:
                    candidate = node
                    break

            if candidate is None:
                # If graph is dense, pick the node with minimum degree
                candidate = min(
                    remaining,
                    key=lambda n: (len(adj[n] & remaining), n),
                )

            remaining.remove(candidate)
            stack.append(candidate)

        # Selection / Coloring phase
        colors: Dict[str, int] = {}
        while stack:
            node = stack.pop()
            neighbor_colors = {colors[nb] for nb in self.graph.adj.get(node, set()) if nb in colors}

            # Pick the lowest available color ID (0, 1, 2, ...)
            c = 0
            while c in neighbor_colors:
                c += 1
            colors[node] = c

        # Convert color ID to physical register name (R0, R1, R2, ...)
        reg_map = {node: f"R{col_id}" for node, col_id in colors.items()}
        return reg_map
