"""窥孔优化：简化代数及布尔表达式，削弱运算强度，移除冗余移动、跳转及跳转后的不可达指令。"""

from typing import TYPE_CHECKING, List

from src.common.tac import TACInstruction, TACOp, TACProgram

if TYPE_CHECKING:
    from src.codegen.target_instr import TargetProgram


class PeepholeOptimizer:
    @staticmethod
    def optimize_tac(tac_prog: TACProgram) -> TACProgram:
        """对 TAC 应用代数简化、强度削弱和冗余跳转清理。"""
        instrs = list(tac_prog.instructions)
        changed = True

        while changed:
            changed = False
            new_instrs: List[TACInstruction] = []
            i = 0
            n = len(instrs)

            while i < n:
                instr = instrs[i]

                # 对二元运算应用代数恒等式
                if instr.op == TACOp.BINARY:
                    op = instr.operator
                    res = instr.result
                    a1 = instr.arg1
                    a2 = instr.arg2

                    # 加法零元：与零相加可化为直接移动
                    if op == "+":
                        if a2 == 0:
                            new_instrs.append(TACInstruction(TACOp.ASSIGN_VAR, result=res, arg1=a1))
                            changed = True
                            i += 1
                            continue
                        elif a1 == 0:
                            new_instrs.append(TACInstruction(TACOp.ASSIGN_VAR, result=res, arg1=a2))
                            changed = True
                            i += 1
                            continue

                    # 减去零可化为直接移动
                    elif op == "-":
                        if a2 == 0:
                            new_instrs.append(TACInstruction(TACOp.ASSIGN_VAR, result=res, arg1=a1))
                            changed = True
                            i += 1
                            continue
                        elif a1 == a2:
                            # 示例：x = y - y -> x = 0
                            new_instrs.append(
                                TACInstruction(TACOp.ASSIGN_CONST, result=res, arg1=0)
                            )
                            changed = True
                            i += 1
                            continue

                    # 与零或一相乘的恒等式
                    elif op == "*":
                        if a1 == 0 or a2 == 0:
                            new_instrs.append(
                                TACInstruction(TACOp.ASSIGN_CONST, result=res, arg1=0)
                            )
                            changed = True
                            i += 1
                            continue
                        elif a1 == 1:
                            new_instrs.append(TACInstruction(TACOp.ASSIGN_VAR, result=res, arg1=a2))
                            changed = True
                            i += 1
                            continue
                        elif a2 == 1:
                            new_instrs.append(TACInstruction(TACOp.ASSIGN_VAR, result=res, arg1=a1))
                            changed = True
                            i += 1
                            continue
                        # 强度削弱：乘以二改为与自身相加；具体收益取决于目标机。
                        elif a2 == 2:
                            new_instrs.append(
                                TACInstruction(
                                    TACOp.BINARY, result=res, arg1=a1, arg2=a1, operator="+"
                                )
                            )
                            changed = True
                            i += 1
                            continue
                        elif a1 == 2:
                            new_instrs.append(
                                TACInstruction(
                                    TACOp.BINARY, result=res, arg1=a2, arg2=a2, operator="+"
                                )
                            )
                            changed = True
                            i += 1
                            continue

                    # 除以一可化为直接移动
                    elif op == "/":
                        if a2 == 1:
                            new_instrs.append(TACInstruction(TACOp.ASSIGN_VAR, result=res, arg1=a1))
                            changed = True
                            i += 1
                            continue

                    # 布尔运算恒等式
                    elif op == "&&":
                        if a1 == 0 or a2 == 0:
                            new_instrs.append(
                                TACInstruction(TACOp.ASSIGN_CONST, result=res, arg1=0)
                            )
                            changed = True
                            i += 1
                            continue
                        elif a1 == 1:
                            new_instrs.append(TACInstruction(TACOp.ASSIGN_VAR, result=res, arg1=a2))
                            changed = True
                            i += 1
                            continue
                        elif a2 == 1:
                            new_instrs.append(TACInstruction(TACOp.ASSIGN_VAR, result=res, arg1=a1))
                            changed = True
                            i += 1
                            continue

                    elif op == "||":
                        if a1 == 1 or a2 == 1:
                            new_instrs.append(
                                TACInstruction(TACOp.ASSIGN_CONST, result=res, arg1=1)
                            )
                            changed = True
                            i += 1
                            continue
                        elif a1 == 0:
                            new_instrs.append(TACInstruction(TACOp.ASSIGN_VAR, result=res, arg1=a2))
                            changed = True
                            i += 1
                            continue
                        elif a2 == 0:
                            new_instrs.append(TACInstruction(TACOp.ASSIGN_VAR, result=res, arg1=a1))
                            changed = True
                            i += 1
                            continue

                # 删除紧接目标标号前的冗余跳转
                if instr.op == TACOp.JMP:
                    if (
                        i + 1 < n
                        and instrs[i + 1].op == TACOp.LABEL
                        and instrs[i + 1].arg1 == instr.arg1
                    ):
                        # 跳过冗余跳转
                        changed = True
                        i += 1
                        continue

                new_instrs.append(instr)
                i += 1

            instrs = new_instrs

        return TACProgram(instrs)

    @staticmethod
    def optimize_asm(target_prog: "TargetProgram") -> "TargetProgram":
        """进行汇编级局部优化，例如移除寄存器自移动。"""
        from src.codegen.target_instr import TargetInstruction, TargetProgram

        instrs = list(target_prog.instructions)
        new_instrs: List[TargetInstruction] = []
        i = 0
        n = len(instrs)

        while i < n:
            instr = instrs[i]

            # 删除源与目标相同的 MOV 指令
            if instr.mnemonic == "MOV" and instr.arg1 == instr.arg2:
                i += 1
                continue

            # 删除直接跳往下一条标号的无条件跳转
            if instr.mnemonic == "JMP" and i + 1 < n:
                next_instr = instrs[i + 1]
                if next_instr.mnemonic == "LABEL" and next_instr.arg1 == instr.arg1:
                    i += 1
                    continue

            # 删除无条件跳转到下一标号之间的不可达指令
            if instr.mnemonic == "JMP":
                new_instrs.append(instr)
                i += 1
                while i < n and instrs[i].mnemonic != "LABEL":
                    i += 1  # 跳过 JMP 到下一标号之间的不可达指令
                continue

            new_instrs.append(instr)
            i += 1

        return TargetProgram(new_instrs)
