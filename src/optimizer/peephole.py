"""窥孔优化：简化代数及布尔表达式，削弱运算强度，移除冗余移动、跳转及跳转后的不可达指令。"""

from typing import TYPE_CHECKING, List, Optional, Set

from src.common.tac import Operand, TACInstruction, TACOp, TACProgram
from src.optimizer.cfg import ControlFlowGraph

if TYPE_CHECKING:
    from src.codegen.target_instr import TargetProgram


class PeepholeOptimizer:
    @staticmethod
    def _make_assign(result: Optional[Operand], value: Optional[Operand]) -> TACInstruction:
        """按右值类型生成常量赋值或变量移动指令，避免整数常量被误标为变量引用。"""
        op = TACOp.ASSIGN_CONST if isinstance(value, int) else TACOp.ASSIGN_VAR
        return TACInstruction(op, result=result, arg1=value)

    @staticmethod
    def _simplify_binary(instr: TACInstruction) -> Optional[TACInstruction]:
        """尝试对二元运算指令应用代数恒等式与强度削弱；无匹配规则时返回 None。"""
        op = instr.operator
        res = instr.result
        a1 = instr.arg1
        a2 = instr.arg2

        if op == "+":
            if a2 == 0:
                return PeepholeOptimizer._make_assign(res, a1)
            if a1 == 0:
                return PeepholeOptimizer._make_assign(res, a2)
        elif op == "-":
            if a2 == 0:
                return PeepholeOptimizer._make_assign(res, a1)
            if a1 == a2:
                return TACInstruction(TACOp.ASSIGN_CONST, result=res, arg1=0)
        elif op == "*":
            if a1 == 0 or a2 == 0:
                return TACInstruction(TACOp.ASSIGN_CONST, result=res, arg1=0)
            if a1 == 1:
                return PeepholeOptimizer._make_assign(res, a2)
            if a2 == 1:
                return PeepholeOptimizer._make_assign(res, a1)
            # 强度削弱：乘以二改写为自身相加
            if a2 == 2:
                return TACInstruction(TACOp.BINARY, result=res, arg1=a1, arg2=a1, operator="+")
            if a1 == 2:
                return TACInstruction(TACOp.BINARY, result=res, arg1=a2, arg2=a2, operator="+")
        elif op == "/":
            if a2 == 1:
                return PeepholeOptimizer._make_assign(res, a1)
        elif op == "&&":
            if a1 == 0 or a2 == 0:
                return TACInstruction(TACOp.ASSIGN_CONST, result=res, arg1=0)
            if a1 == 1:
                return PeepholeOptimizer._make_assign(res, a2)
            if a2 == 1:
                return PeepholeOptimizer._make_assign(res, a1)
        elif op == "||":
            if a1 == 1 or a2 == 1:
                return TACInstruction(TACOp.ASSIGN_CONST, result=res, arg1=1)
            if a1 == 0:
                return PeepholeOptimizer._make_assign(res, a2)
            if a2 == 0:
                return PeepholeOptimizer._make_assign(res, a1)
        return None

    @staticmethod
    def optimize_tac(tac_prog: TACProgram) -> TACProgram:
        """对 TAC 应用代数简化、强度削弱、冗余跳转、无引用标号及不可达指令清理，返回全新指令列表。"""
        # 跳转目标即使在循环内部互相引用，也可能从入口完全不可达。
        # 后面的局部改写只消除顺序跳转，不会再产生新的不可达边。
        if any(i.op in (TACOp.JMP, TACOp.CJMP) for i in tac_prog.instructions):
            blocks = ControlFlowGraph.build(tac_prog).reachable_blocks()
            instrs = [i for block in blocks for i in block.instructions]
        else:
            instrs = tac_prog.instructions
        changed = True

        while changed:
            changed = False
            new_instrs: List[TACInstruction] = []
            i = 0
            n = len(instrs)
            referenced_labels = PeepholeOptimizer._referenced_labels(instrs)

            while i < n:
                instr = instrs[i]

                # 没有任何跳转指向的标号不再是控制流汇合点，可直接删除
                if instr.op == TACOp.LABEL and instr.arg1 not in referenced_labels:
                    changed = True
                    i += 1
                    continue

                if instr.op == TACOp.BINARY:
                    simplified = PeepholeOptimizer._simplify_binary(instr)
                    if simplified is not None:
                        simplified.location = instr.location
                        new_instrs.append(simplified)
                        changed = True
                        i += 1
                        continue

                # 删除紧接目标标号前的冗余无条件跳转
                if (
                    instr.op == TACOp.JMP
                    and i + 1 < n
                    and instrs[i + 1].op == TACOp.LABEL
                    and instrs[i + 1].arg1 == instr.arg1
                ):
                    changed = True
                    i += 1
                    continue

                new_instrs.append(instr.clone())
                i += 1

            instrs = new_instrs

        return TACProgram(instrs)

    @staticmethod
    def _referenced_labels(instrs: List[TACInstruction]) -> Set[Optional[Operand]]:
        """收集所有被 Jmp 或 Cjmp 引用的标号名称。"""
        labels: Set[Optional[Operand]] = set()
        for instr in instrs:
            if instr.op == TACOp.JMP:
                labels.add(instr.arg1)
            elif instr.op == TACOp.CJMP:
                labels.add(instr.label_true)
                labels.add(instr.label_false)
        return labels

    @staticmethod
    def optimize_asm(target_prog: "TargetProgram") -> "TargetProgram":
        """执行汇编级局部窥孔优化：迭代消除寄存器自移动、冗余跳转及不可达指令。"""
        from src.codegen.target_instr import TargetInstruction, TargetProgram

        instrs = [instr.clone() for instr in target_prog.instructions]
        changed = True

        while changed:
            changed = False
            new_instrs: List[TargetInstruction] = []
            i = 0
            n = len(instrs)

            while i < n:
                instr = instrs[i]

                # 删除源与目标相同的 MOV 自移动指令
                if instr.mnemonic == "MOV" and instr.arg1 == instr.arg2:
                    changed = True
                    i += 1
                    continue

                # 删除直接跳往下一条标号的无条件跳转
                if (
                    instr.mnemonic == "JMP"
                    and i + 1 < n
                    and instrs[i + 1].mnemonic == "LABEL"
                    and instrs[i + 1].arg1 == instr.arg1
                ):
                    changed = True
                    i += 1
                    continue

                # 删除无条件跳转到下一标号之间的不可达指令
                if instr.mnemonic == "JMP":
                    new_instrs.append(instr.clone())
                    i += 1
                    skipped = 0
                    while i < n and instrs[i].mnemonic != "LABEL":
                        i += 1
                        skipped += 1
                    if skipped > 0:
                        changed = True
                    continue

                new_instrs.append(instr.clone())
                i += 1

            instrs = new_instrs

        return TargetProgram(instrs)
