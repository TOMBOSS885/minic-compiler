"""可视化数据适配层统一出口：纯 Python 只读提取，零 Streamlit 依赖。"""

from visualizer.adapters.backend import (
    DiagnosticsView,
    ExecutionView,
    extract_diagnostics_view,
    extract_execution_view,
)
from visualizer.adapters.common import (
    count_ast_nodes,
    def_sort_key,
    extract_raw_cfg,
    extract_raw_target_program,
    format_set_display,
)
from visualizer.adapters.dashboard import (
    DashboardMetrics,
    StageCardView,
    extract_dashboard_metrics,
    extract_stage_cards,
)
from visualizer.adapters.dataflow import (
    BlockSetRow,
    CFGView,
    DefinitionRow,
    IterationSnapshotRow,
    LivenessView,
    ReachingDefView,
    extract_cfg_view,
    extract_liveness_view,
    extract_reaching_def_view,
)
from visualizer.adapters.frontend import (
    ASTView,
    SymbolTableView,
    TokenView,
    extract_ast_view,
    extract_symbol_table_view,
    extract_token_view,
)
from visualizer.adapters.regalloc import (
    PassContributionRow,
    RegAllocView,
    extract_reg_alloc_view,
)

__all__ = [
    "ASTView",
    "BlockSetRow",
    "CFGView",
    "DashboardMetrics",
    "DefinitionRow",
    "DiagnosticsView",
    "ExecutionView",
    "IterationSnapshotRow",
    "LivenessView",
    "PassContributionRow",
    "ReachingDefView",
    "RegAllocView",
    "StageCardView",
    "SymbolTableView",
    "TokenView",
    "count_ast_nodes",
    "def_sort_key",
    "extract_ast_view",
    "extract_cfg_view",
    "extract_dashboard_metrics",
    "extract_diagnostics_view",
    "extract_execution_view",
    "extract_liveness_view",
    "extract_raw_cfg",
    "extract_raw_target_program",
    "extract_reaching_def_view",
    "extract_reg_alloc_view",
    "extract_stage_cards",
    "extract_symbol_table_view",
    "extract_token_view",
    "format_set_display",
]
