"""数据适配层公共只读工具：集合格式化、AST 统计与基线产物只读提取。"""

from __future__ import annotations

import copy
from typing import Any

from src.codegen.code_generator import CodeGenerator
from src.codegen.target_instr import TargetProgram
from src.common.ast_nodes import ASTNode
from src.optimizer.cfg import ControlFlowGraph
from src.parser.ast_printer import ASTPrinter
from src.pipeline.models import PipelineResult


def def_sort_key(label: str) -> tuple[int, str]:
    """按定义点编号数值排序，保证 d2 排在 d10 之前。"""
    if label.startswith("d") and label[1:].isdigit():
        return (int(label[1:]), label)
    return (999_999, label)


def format_set_display(items: list[str] | set[str], is_def_id: bool = False) -> str:
    """将集合格式化为课堂板书风格的花括号或空集符号。"""
    if not items:
        return "∅"
    ordered = sorted(items, key=def_sort_key) if is_def_id else sorted(items)
    return "{ " + ", ".join(ordered) + " }"


def count_ast_nodes(root: ASTNode | None) -> tuple[int, int]:
    """递归统计抽象语法树的总节点数与最大树深。"""
    if root is None:
        return 0, 0

    def walk(node: ASTNode) -> tuple[int, int]:
        children = ASTPrinter._get_children(node)
        if not children:
            return 1, 1
        total = 1
        max_child_depth = 0
        for child in children:
            child_count, child_depth = walk(child)
            total += child_count
            if child_depth > max_child_depth:
                max_child_depth = child_depth
        return total, 1 + max_child_depth

    return walk(root)


def extract_raw_cfg(outputs: PipelineResult) -> ControlFlowGraph | None:
    """获取优化前原始控制流图；若核心未挂载则基于副本只读构建。"""
    cfg_raw: Any = getattr(outputs, "cfg_raw", None)
    if isinstance(cfg_raw, ControlFlowGraph):
        return cfg_raw
    if outputs.tac_raw is not None:
        return ControlFlowGraph.build(copy.deepcopy(outputs.tac_raw))
    return None


def extract_raw_target_program(outputs: PipelineResult) -> TargetProgram | None:
    """获取未优化基线目标汇编；若核心未挂载则在副本上只读生成。"""
    raw_prog: Any = getattr(outputs, "target_prog_raw", None)
    if isinstance(raw_prog, TargetProgram):
        return raw_prog
    if outputs.optimize and outputs.tac_raw is not None:
        return CodeGenerator(None).generate(copy.deepcopy(outputs.tac_raw), peephole=False)
    return None
