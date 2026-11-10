#!/usr/bin/env python3
"""
MiniC Compiler Unified Driver & CLI Pipeline.
Integrates Lexer -> Parser -> Semantic Analyzer -> IR Gen -> Optimizer -> CodeGen -> VM.
"""

import os
import sys
import argparse
from typing import Dict, List, Optional

from src.lexer.lexer import Lexer
from src.common.token import Token
from src.common.ast_nodes import Program
from src.common.symbol import SymbolTable
from src.common.tac import TACProgram
from src.parser.parser import Parser
from src.parser.ast_printer import ASTPrinter
from src.semantic.analyzer import SemanticAnalyzer
from src.ir.ir_generator import IRGenerator
from src.optimizer.pass_manager import Optimizer
from src.optimizer.pass_manager import OptimizationReport
from src.optimizer.cfg import ControlFlowGraph
from src.codegen.code_generator import CodeGenerator
from src.vm.virtual_machine import ExecutionResult, VirtualMachine
from src.codegen.target_instr import TargetProgram
from src.diagnostic import DiagnosticReporter
from src.common.errors import CompilerError


class MiniCCompiler:
    def __init__(self, source_code: str, optimize: bool = False, filename: str = "source.mc"):
        self.source_code = source_code
        self.optimize = optimize
        self.filename = filename

        self.tokens: Optional[List[Token]] = None
        self.ast: Optional[Program] = None
        self.symbol_table: Optional[SymbolTable] = None
        self.tac_raw: Optional[TACProgram] = None
        self.tac_opt: Optional[TACProgram] = None
        self.reg_map: Optional[Dict[str, str]] = None
        self.opt_report: Optional[OptimizationReport] = None
        self.target_prog: Optional[TargetProgram] = None
        self.vm_result: Optional[ExecutionResult] = None

    def compile(self) -> bool:
        """Executes full compilation pipeline up to target assembly."""
        try:
            # 1. Lexical Analysis
            lexer = Lexer(self.source_code)
            tokens = lexer.tokenize()
            self.tokens = tokens

            # 2. Syntax Analysis
            parser = Parser(tokens, self.source_code)
            ast = parser.parse()
            self.ast = ast

            # 3. Semantic Analysis
            analyzer = SemanticAnalyzer()
            symbol_table = analyzer.analyze(ast)
            self.symbol_table = symbol_table

            # 4. Intermediate Code Generation
            ir_gen = IRGenerator()
            tac_raw = ir_gen.generate(ast)
            self.tac_raw = tac_raw

            # 5. Optimization (Optional)
            if self.optimize:
                opt = Optimizer()
                tac_opt, reg_map, opt_report = opt.optimize(tac_raw)
                self.tac_opt, self.reg_map, self.opt_report = tac_opt, reg_map, opt_report
                active_tac = tac_opt
                active_reg_map = self.reg_map
            else:
                active_tac = tac_raw
                active_reg_map = None

            # 6. Target Code Generation
            code_gen = CodeGenerator(reg_map=active_reg_map)
            target_prog = code_gen.generate(active_tac)
            self.target_prog = target_prog

            return True

        except CompilerError as e:
            print(DiagnosticReporter.report(e, self.source_code, filename=self.filename), file=sys.stderr)
            return False

    def execute(self) -> Optional[str]:
        """Executes generated target code in the Virtual Machine."""
        if not self.target_prog:
            if not self.compile():
                return None
        assert self.target_prog is not None
        vm = VirtualMachine()
        self.vm_result = vm.run(self.target_prog)
        return self.vm_result.stdout


def execute_for_cli(compiler: MiniCCompiler) -> tuple[bool, Optional[str]]:
    """Run the VM and turn runtime failures into clean CLI diagnostics."""
    try:
        return True, compiler.execute()
    except (RuntimeError, TimeoutError) as error:
        print(
            f"error[runtime] in {compiler.filename}: {error}",
            file=sys.stderr,
        )
        return False, None

    def export_artifacts(self, output_dir: str, base_name: str) -> None:
        """Exports all stage artifacts for course design submission."""
        os.makedirs(output_dir, exist_ok=True)

        # 1. Token stream
        if self.tokens:
            with open(os.path.join(output_dir, f"{base_name}.token"), "w", encoding="utf-8") as f:
                f.write(f"{'Line':<4} | {'Col':<4} | {'TokenType':<16} | Value\n")
                f.write("-" * 50 + "\n")
                for t in self.tokens:
                    f.write(t.format_tabular() + "\n")

        # 2. AST
        if self.ast:
            with open(os.path.join(output_dir, f"{base_name}.ast.txt"), "w", encoding="utf-8") as f:
                f.write(ASTPrinter.to_text_tree(self.ast) + "\n")
            with open(os.path.join(output_dir, f"{base_name}.ast.json"), "w", encoding="utf-8") as f:
                f.write(ASTPrinter.to_json(self.ast) + "\n")
            with open(os.path.join(output_dir, f"{base_name}.ast.dot"), "w", encoding="utf-8") as f:
                f.write(ASTPrinter.to_dot(self.ast) + "\n")

        # 3. Symbol Table
        if self.symbol_table:
            with open(os.path.join(output_dir, f"{base_name}.symbols.txt"), "w", encoding="utf-8") as f:
                f.write(self.symbol_table.format_tabular() + "\n")

        # 4. TAC
        if self.tac_raw:
            with open(os.path.join(output_dir, f"{base_name}.tac"), "w", encoding="utf-8") as f:
                f.write(self.tac_raw.to_string() + "\n")

        # 5. Optimized TAC & CFG
        if self.tac_opt:
            with open(os.path.join(output_dir, f"{base_name}.opt.tac"), "w", encoding="utf-8") as f:
                f.write(self.tac_opt.to_string() + "\n")
            cfg = ControlFlowGraph.build(self.tac_opt)
            with open(os.path.join(output_dir, f"{base_name}.cfg.dot"), "w", encoding="utf-8") as f:
                f.write(cfg.to_dot() + "\n")

        # 6. Target Code
        if self.target_prog:
            with open(os.path.join(output_dir, f"{base_name}.asm"), "w", encoding="utf-8") as f:
                f.write(self.target_prog.to_string() + "\n")

        # 7. Execution Result
        if self.vm_result:
            with open(os.path.join(output_dir, f"{base_name}.result.txt"), "w", encoding="utf-8") as f:
                f.write("=== Virtual Machine Execution Result ===\n")
                f.write(f"Cycles Executed: {self.vm_result.cycles}\n")
                f.write(f"Halted Normally: {self.vm_result.halted_normally}\n")
                f.write(f"Final Registers / Variables: {self.vm_result.registers}\n")
                f.write(f"Standard Output:\n{self.vm_result.stdout}\n")


def main():
    parser = argparse.ArgumentParser(description="MiniC Compiler & Pipeline Explorer")
    parser.add_argument("source_file", help="Path to MiniC source file (*.mc)")
    parser.add_argument("-O", "--optimize", action="store_true", help="Enable dataflow optimizations & graph coloring register allocation")
    parser.add_argument("--emit-tokens", action="store_true", help="Print token stream")
    parser.add_argument("--emit-ast", action="store_true", help="Print AST text tree")
    parser.add_argument("--emit-symtab", action="store_true", help="Print symbol table")
    parser.add_argument("--emit-tac", action="store_true", help="Print Three-Address Code")
    parser.add_argument("--emit-asm", action="store_true", help="Print Target Assembly")
    parser.add_argument("--run", action="store_true", help="Execute on Virtual Machine")
    parser.add_argument("--all", action="store_true", help="Print all intermediate stages and execute")
    parser.add_argument("--export-dir", type=str, default=None, help="Directory to export all artifacts")

    args = parser.parse_args()

    if not os.path.exists(args.source_file):
        print(f"Error: File '{args.source_file}' not found.", file=sys.stderr)
        sys.exit(1)

    with open(args.source_file, "r", encoding="utf-8") as f:
        source_code = f.read()

    compiler = MiniCCompiler(source_code, optimize=args.optimize, filename=args.source_file)
    success = compiler.compile()
    if not success:
        sys.exit(1)

    # Output requested sections
    if args.all or args.emit_tokens:
        print("\n" + "=" * 25 + " TOKEN STREAM " + "=" * 25)
        for t in compiler.tokens:
            print(t.format_tabular())

    if args.all or args.emit_ast:
        print("\n" + "=" * 25 + " ABSTRACT SYNTAX TREE " + "=" * 25)
        print(ASTPrinter.to_text_tree(compiler.ast))

    if args.all or args.emit_symtab:
        print("\n" + "=" * 25 + " SYMBOL TABLE " + "=" * 25)
        print(compiler.symbol_table.format_tabular())

    if args.all or args.emit_tac:
        print("\n" + "=" * 25 + " THREE-ADDRESS CODE (TAC) " + "=" * 25)
        print(compiler.tac_raw.to_string())

    if args.optimize and (args.all or args.emit_tac):
        print("\n" + "=" * 25 + " OPTIMIZED TAC & REG MAP " + "=" * 25)
        print(compiler.tac_opt.to_string())
        print("-" * 50)
        print(compiler.opt_report.summary())
        print(f"Register Allocation Map: {compiler.reg_map}")

    if args.all or args.emit_asm:
        print("\n" + "=" * 25 + " TARGET ASSEMBLY CODE " + "=" * 25)
        print(compiler.target_prog.to_string())

    if args.all or args.run:
        print("\n" + "=" * 25 + " VM EXECUTION OUTPUT " + "=" * 25)
        execution_ok, out = execute_for_cli(compiler)
        if not execution_ok:
            sys.exit(1)
        if out:
            print(out)
        else:
            print("[Program executed with no stdout output]")
        print(f"Registers State: {compiler.vm_result.registers}")

    if args.export_dir:
        base_name = os.path.splitext(os.path.basename(args.source_file))[0]
        if not compiler.vm_result:
            execution_ok, _ = execute_for_cli(compiler)
            if not execution_ok:
                sys.exit(1)
        compiler.export_artifacts(args.export_dir, base_name)
        print(f"\n[OK] Artifacts successfully exported to: {args.export_dir}")


if __name__ == "__main__":
    main()
