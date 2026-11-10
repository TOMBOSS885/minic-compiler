"""
Peephole Optimizer for MiniC.
Performs local instruction-window optimizations on TAC and Target Assembly:
1. Redundant self-move elimination (MOV Rx, Rx -> deleted)
2. Algebraic simplifications (x + 0, x * 1, x * 0, x - 0, x / 1, boolean identities)
3. Strength reduction (x * 2 -> x + x)
4. Redundant jump elimination (JMP L immediately followed by Label L)
5. Unreachable code elimination after unconditional jumps
"""

from typing import List, TYPE_CHECKING
from src.common.tac import TACInstruction, TACOp, TACProgram

if TYPE_CHECKING:
    from src.codegen.target_instr import TargetProgram


class PeepholeOptimizer:
    @staticmethod
    def optimize_tac(tac_prog: TACProgram) -> TACProgram:
        """Applies algebraic simplifications, strength reduction, and jump cleanup to TAC."""
        instrs = list(tac_prog.instructions)
        changed = True

        while changed:
            changed = False
            new_instrs: List[TACInstruction] = []
            i = 0
            n = len(instrs)

            while i < n:
                instr = instrs[i]

                # 1. Algebraic simplifications on BINARY operations
                if instr.op == TACOp.BINARY:
                    op = instr.operator
                    res = instr.result
                    a1 = instr.arg1
                    a2 = instr.arg2

                    # Addition with 0: x = y + 0 or x = 0 + y -> x = y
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

                    # Subtraction with 0: x = y - 0 -> x = y
                    elif op == "-":
                        if a2 == 0:
                            new_instrs.append(TACInstruction(TACOp.ASSIGN_VAR, result=res, arg1=a1))
                            changed = True
                            i += 1
                            continue
                        elif a1 == a2:
                            # x = y - y -> x = 0
                            new_instrs.append(TACInstruction(TACOp.ASSIGN_CONST, result=res, arg1=0))
                            changed = True
                            i += 1
                            continue

                    # Multiplication by 0 or 1
                    elif op == "*":
                        if a1 == 0 or a2 == 0:
                            new_instrs.append(TACInstruction(TACOp.ASSIGN_CONST, result=res, arg1=0))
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
                        # Strength reduction: x = y * 2 -> x = y + y (addition is faster than multiplication)
                        elif a2 == 2:
                            new_instrs.append(TACInstruction(TACOp.BINARY, result=res, arg1=a1, arg2=a1, operator="+"))
                            changed = True
                            i += 1
                            continue
                        elif a1 == 2:
                            new_instrs.append(TACInstruction(TACOp.BINARY, result=res, arg1=a2, arg2=a2, operator="+"))
                            changed = True
                            i += 1
                            continue

                    # Division by 1: x = y / 1 -> x = y
                    elif op == "/":
                        if a2 == 1:
                            new_instrs.append(TACInstruction(TACOp.ASSIGN_VAR, result=res, arg1=a1))
                            changed = True
                            i += 1
                            continue

                    # Logical identities
                    elif op == "&&":
                        if a1 == 0 or a2 == 0:
                            new_instrs.append(TACInstruction(TACOp.ASSIGN_CONST, result=res, arg1=0))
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
                            new_instrs.append(TACInstruction(TACOp.ASSIGN_CONST, result=res, arg1=1))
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

                # 2. Redundant Jump to next immediate label: Jmp L followed by Label L
                if instr.op == TACOp.JMP:
                    if i + 1 < n and instrs[i + 1].op == TACOp.LABEL and instrs[i + 1].arg1 == instr.arg1:
                        # Skip the JMP instruction
                        changed = True
                        i += 1
                        continue

                new_instrs.append(instr)
                i += 1

            instrs = new_instrs

        return TACProgram(instrs)

    @staticmethod
    def optimize_asm(target_prog: "TargetProgram") -> "TargetProgram":
        """Applies assembly-level peephole optimizations (e.g. self-move elimination)."""
        from src.codegen.target_instr import TargetInstruction, TargetProgram
        instrs = list(target_prog.instructions)
        new_instrs: List[TargetInstruction] = []
        i = 0
        n = len(instrs)

        while i < n:
            instr = instrs[i]

            # 1. Redundant self-move: MOV Rx, Rx -> drop!
            if instr.mnemonic == "MOV" and instr.arg1 == instr.arg2:
                i += 1
                continue

            # 2. Jump to immediate next label: JMP L followed by L: -> drop JMP
            if instr.mnemonic == "JMP" and i + 1 < n:
                next_instr = instrs[i + 1]
                if next_instr.mnemonic == "LABEL" and next_instr.arg1 == instr.arg1:
                    i += 1
                    continue

            # 3. Unreachable instructions after unconditional JMP (up to the next LABEL)
            if instr.mnemonic == "JMP":
                new_instrs.append(instr)
                i += 1
                while i < n and instrs[i].mnemonic != "LABEL":
                    i += 1  # drop dead code between JMP and next LABEL
                continue

            new_instrs.append(instr)
            i += 1

        return TargetProgram(new_instrs)
