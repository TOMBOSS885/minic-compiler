"""可视化视图渲染层统一出口：按编译阶段分模块组织，仅负责 Streamlit 布局与渲染。"""

from visualizer.views.backend import (
    show_assembly,
    show_diagnostics,
    show_execution,
    show_tac,
)
from visualizer.views.dataflow import show_cfg
from visualizer.views.frontend import show_ast, show_symbols, show_tokens
from visualizer.views.regalloc import show_interference_and_regalloc

__all__ = [
    "show_assembly",
    "show_ast",
    "show_cfg",
    "show_diagnostics",
    "show_execution",
    "show_interference_and_regalloc",
    "show_symbols",
    "show_tac",
    "show_tokens",
]
