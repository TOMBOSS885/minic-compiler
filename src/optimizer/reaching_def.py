"""前向到达定义分析：使用显式位置索引映射计算 gen/kill 与 IN/OUT 不动点，无副作用执行常量传播折叠。"""

from dataclasses import dataclass
from typing import Dict, List, Optional, Set, Tuple

from src.common.arithmetic import eval_binary_op, eval_unary_op
from src.common.tac import Operand, TACInstruction, TACOp, TACProgram
from src.optimizer.cfg import ControlFlowGraph
from src.optimizer.trace import (
    BlockGenKill,
    BlockInOut,
    DataflowIteration,
    DefinitionInfo,
    ReachingDefTrace,
    capture_blocks,
    format_def_ids,
)

# 使用 (基本块编号, 块内指令下标) 唯一定位定义点，彻底消除向指令对象动态挂载私有属性的做法。
InstrPosition = Tuple[int, int]


@dataclass(frozen=True)
class Definition:
    """不可变定义点记录，保留改写前的指令快照与初始常量值。"""

    def_id: int
    variable: str
    instr: TACInstruction
    constant_val: Optional[int] = None  # 仅常量赋值具有初始确定常量值
    block_id: int = 0
    instr_index: int = 0
    instr_text: str = ""

    @property
    def label(self) -> str:
        return f"d{self.def_id}"

    def to_info(self) -> DefinitionInfo:
        """导出供报告与前端展示的结构化定义点信息。"""
        return DefinitionInfo(
            def_id=self.def_id,
            label=self.label,
            variable=self.variable,
            block_id=self.block_id,
            instr_text=self.instr_text or str(self.instr),
            constant_val=self.constant_val,
        )


class ReachingDefinitionsAnalyzer:
    def __init__(self, cfg: ControlFlowGraph):
        self.cfg = cfg
        self.definitions: Dict[int, Definition] = {}
        self.var_to_defs: Dict[str, Set[int]] = {}
        self.instr_to_def_id: Dict[InstrPosition, int] = {}
        self.last_trace: Optional[ReachingDefTrace] = None
        self.last_rewritten_count: int = 0
        self._collect_definitions()

    def _collect_definitions(self) -> None:
        """扫描控制流图收集所有变量定义点，建立显式位置映射表。"""
        def_id_counter = 1
        for bb in self.cfg.blocks:
            for instr_idx, instr in enumerate(bb.instructions):
                var = instr.get_def()
                if var is not None:
                    cval: Optional[int] = None
                    if instr.op == TACOp.ASSIGN_CONST and isinstance(instr.arg1, int):
                        cval = instr.arg1
                    pos: InstrPosition = (bb.block_id, instr_idx)
                    definition = Definition(
                        def_id=def_id_counter,
                        variable=var,
                        instr=instr.clone(),
                        constant_val=cval,
                        block_id=bb.block_id,
                        instr_index=instr_idx,
                        instr_text=str(instr),
                    )
                    self.definitions[def_id_counter] = definition
                    self.var_to_defs.setdefault(var, set()).add(def_id_counter)
                    self.instr_to_def_id[pos] = def_id_counter
                    def_id_counter += 1

    def compute_gen_kill(self) -> Tuple[Dict[int, Set[int]], Dict[int, Set[int]]]:
        """计算每个基本块的 gen 与 kill 集合，保证同一块的 gen 与 kill 严格互斥。"""
        gen_bb: Dict[int, Set[int]] = {}
        kill_bb: Dict[int, Set[int]] = {}

        for bb in self.cfg.blocks:
            gen: Set[int] = set()
            defined_vars_in_block: Set[str] = set()

            for instr_idx in range(len(bb.instructions)):
                did = self.instr_to_def_id.get((bb.block_id, instr_idx))
                if did is not None:
                    var = self.definitions[did].variable
                    defined_vars_in_block.add(var)
                    same_var_defs = self.var_to_defs.get(var, set())
                    gen = (gen - same_var_defs) | {did}

            all_killed: Set[int] = set()
            for var in defined_vars_in_block:
                all_killed.update(self.var_to_defs.get(var, set()))
            # 基本块自身最终生成的定义不属于被其杀死的定义集合
            kill = all_killed - gen

            gen_bb[bb.block_id] = gen
            kill_bb[bb.block_id] = kill

        return gen_bb, kill_bb

    def run_fixed_point_analysis(self) -> Tuple[Dict[int, Set[int]], Dict[int, Set[int]]]:
        """按逆后序迭代求解各基本块到达定义 IN/OUT 不动点，并记录完整收敛轨迹。"""
        gen_bb, kill_bb = self.compute_gen_kill()

        in_bb: Dict[int, Set[int]] = {bb.block_id: set() for bb in self.cfg.blocks}
        out_bb: Dict[int, Set[int]] = {bb.block_id: set() for bb in self.cfg.blocks}

        rpo_blocks = self.cfg.get_rpo()
        rpo_order = [bb.block_id for bb in rpo_blocks]
        iterations_log: List[DataflowIteration] = []

        changed = True
        iteration_num = 0
        while changed:
            changed = False
            iteration_num += 1

            # 按逆后序遍历基本块，加速前向数据流信息沿控制流传播收敛
            for bb in rpo_blocks:
                bid = bb.block_id
                # 传递方程：IN[B] = Union_{P in pred(B)} OUT[P]
                new_in: Set[int] = set()
                for pid in sorted(bb.predecessors):
                    new_in.update(out_bb[pid])

                # 传递方程：OUT[B] = gen[B] U (IN[B] - kill[B])
                new_out = gen_bb[bid] | (new_in - kill_bb[bid])

                if new_in != in_bb[bid] or new_out != out_bb[bid]:
                    in_bb[bid] = new_in
                    out_bb[bid] = new_out
                    changed = True

            snapshot_blocks = [
                BlockInOut(
                    block_id=bb.block_id,
                    in_set=format_def_ids(in_bb[bb.block_id]),
                    out_set=format_def_ids(out_bb[bb.block_id]),
                )
                for bb in self.cfg.blocks
            ]
            iterations_log.append(
                DataflowIteration(
                    iteration=iteration_num,
                    changed=changed,
                    blocks=snapshot_blocks,
                )
            )

        block_gen_kill = [
            BlockGenKill(
                block_id=bb.block_id,
                gen=format_def_ids(gen_bb[bb.block_id]),
                kill=format_def_ids(kill_bb[bb.block_id]),
            )
            for bb in self.cfg.blocks
        ]
        definitions_info = [
            self.definitions[did].to_info() for did in sorted(self.definitions.keys())
        ]
        self.last_trace = ReachingDefTrace(
            blocks=capture_blocks(self.cfg, self.instr_to_def_id),
            definitions=definitions_info,
            block_gen_kill=block_gen_kill,
            rpo_order=rpo_order,
            iterations=iterations_log,
            converged_iterations=iteration_num,
        )
        return in_bb, out_bb

    def optimize_constant_propagation(self) -> TACProgram:
        """依据到达定义执行常量传播与常量折叠，返回全新 TACProgram 且不修改原指令。"""
        in_bb, _ = self.run_fixed_point_analysis()
        # 使用局部字典维护传播期间新折叠出的常量值，保持静态定义表纯净不变。
        effective_consts: Dict[int, Optional[int]] = {
            did: defn.constant_val for did, defn in self.definitions.items()
        }
        new_instructions: List[TACInstruction] = []
        rewritten_count = 0

        for bb in self.cfg.blocks:
            current_in = set(in_bb[bb.block_id])

            for instr_idx, orig_instr in enumerate(bb.instructions):
                new_instr = self._rewrite_instruction(
                    orig_instr,
                    (bb.block_id, instr_idx),
                    current_in,
                    effective_consts,
                )
                if str(new_instr) != str(orig_instr) or new_instr.op != orig_instr.op:
                    rewritten_count += 1

                # 更新块内语句级到达定义集合，使同一块后续指令继续受益于折叠结果
                did = self.instr_to_def_id.get((bb.block_id, instr_idx))
                if did is not None:
                    var = self.definitions[did].variable
                    same_var_defs = self.var_to_defs.get(var, set())
                    current_in = (current_in - same_var_defs) | {did}

                new_instr.location = orig_instr.location
                new_instructions.append(new_instr)

        self.last_rewritten_count = rewritten_count
        return TACProgram(new_instructions)

    def _rewrite_instruction(
        self,
        instr: TACInstruction,
        pos: InstrPosition,
        reaching_defs: Set[int],
        effective_consts: Dict[int, Optional[int]],
    ) -> TACInstruction:
        """在不修改原指令的前提下，对单条指令执行常量替换与常量折叠。"""
        did = self.instr_to_def_id.get(pos)

        if instr.op == TACOp.ASSIGN_VAR:
            if isinstance(instr.arg1, str):
                cval = self._find_single_constant_def(instr.arg1, reaching_defs, effective_consts)
                if cval is not None:
                    if did is not None:
                        effective_consts[did] = cval
                    return TACInstruction(TACOp.ASSIGN_CONST, result=instr.result, arg1=cval)
            return instr.clone()

        if instr.op == TACOp.BINARY:
            arg1: Optional[Operand] = instr.arg1
            arg2: Optional[Operand] = instr.arg2
            if isinstance(arg1, str):
                c1 = self._find_single_constant_def(arg1, reaching_defs, effective_consts)
                if c1 is not None:
                    arg1 = c1
            if isinstance(arg2, str):
                c2 = self._find_single_constant_def(arg2, reaching_defs, effective_consts)
                if c2 is not None:
                    arg2 = c2

            if isinstance(arg1, int) and isinstance(arg2, int) and instr.operator is not None:
                folded_val = eval_binary_op(instr.operator, arg1, arg2)
                if folded_val is not None:
                    if did is not None:
                        effective_consts[did] = folded_val
                    return TACInstruction(TACOp.ASSIGN_CONST, result=instr.result, arg1=folded_val)

            return TACInstruction(
                TACOp.BINARY,
                result=instr.result,
                arg1=arg1,
                arg2=arg2,
                operator=instr.operator,
            )

        if instr.op == TACOp.UNARY:
            operand: Optional[Operand] = instr.arg1
            if isinstance(operand, str):
                cval = self._find_single_constant_def(operand, reaching_defs, effective_consts)
                if cval is not None:
                    operand = cval
            if isinstance(operand, int) and instr.operator is not None:
                folded_val = eval_unary_op(instr.operator, operand)
                if folded_val is not None:
                    if did is not None:
                        effective_consts[did] = folded_val
                    return TACInstruction(TACOp.ASSIGN_CONST, result=instr.result, arg1=folded_val)
            return TACInstruction(
                TACOp.UNARY,
                result=instr.result,
                arg1=operand,
                operator=instr.operator,
            )

        if instr.op == TACOp.CJMP:
            cond: Optional[Operand] = instr.result
            if isinstance(cond, str):
                cval = self._find_single_constant_def(cond, reaching_defs, effective_consts)
                if cval is not None:
                    cond = cval
            if isinstance(cond, int):
                # 条件已是确定常量时分支方向唯一，折叠为无条件跳转，另一分支交由窥孔清理
                target = instr.label_true if cond != 0 else instr.label_false
                return TACInstruction(TACOp.JMP, arg1=target)
            return instr.clone()

        return instr.clone()

    def _find_single_constant_def(
        self,
        var: str,
        reaching_defs: Set[int],
        effective_consts: Dict[int, Optional[int]],
    ) -> Optional[int]:
        """当且仅当变量的所有可达定义点均为同一确定常量时，返回该常量值。"""
        matching_ids = [
            d
            for d in reaching_defs
            if d in self.definitions and self.definitions[d].variable == var
        ]
        if not matching_ids:
            return None
        vals = [effective_consts.get(d) for d in matching_ids]
        if any(v is None for v in vals):
            return None
        unique_vals = {v for v in vals if v is not None}
        if len(unique_vals) == 1:
            return next(iter(unique_vals))
        return None
