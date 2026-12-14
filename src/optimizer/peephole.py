"""窥孔优化：简化代数及布尔表达式，削弱运算强度，移除冗余移动、跳转及跳转后的不可达指令。"""

from typing import TYPE_CHECKING, List, Optional

from src.common.tac import Operand, TACInstruction, TACOp, TACProgram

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
        """对 TAC 应用代数简化、强度削弱和冗余跳转清理，返回全新指令列表。"""
        instrs = [instr.clone() for instr in tac_prog.instructions]
        changed = True

        while changed:
            changed = False
            new_instrs: List[TACInstruction] = []
            i = 0
            n = len(instrs)

            while i < n:
                instr = instrs[i]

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
