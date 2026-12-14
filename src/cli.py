"""命令行参数、阶段结果展示与进程退出码。"""

import argparse
import os
import sys
from typing import Optional

from src.diagnostic import DiagnosticReporter
from src.parser.ast_printer import ASTPrinter
from src.pipeline.compiler import MiniCCompiler


def execute_for_cli(compiler: MiniCCompiler) -> tuple[bool, Optional[str]]:
    """执行虚拟机，将运行时错误转换为简洁的命令行诊断。"""
    try:
        return True, compiler.execute()
    except (RuntimeError, TimeoutError, ValueError) as error:
        partial = getattr(error, "partial_stdout", "") or getattr(
            compiler.result, "partial_stdout", ""
        )
        if partial:
            print(partial)
        print(
            DiagnosticReporter.report_exception(error, compiler.source_code, compiler.filename),
            file=sys.stderr,
        )
        return False, None


def main():
    # Windows 管道和文件重定向也使用 UTF-8，保持与导出文件一致。
    for stream in (sys.stdout, sys.stderr):
        configure = getattr(stream, "reconfigure", None)
        if configure and not stream.isatty():
            configure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="MiniC Compiler & Pipeline Explorer")
    parser.add_argument("source_file", help="Path to MiniC source file (*.mc)")
    parser.add_argument(
        "-O",
        "--optimize",
        action="store_true",
        help="Enable dataflow optimizations & graph coloring register allocation",
    )
    parser.add_argument("--emit-tokens", action="store_true", help="Print token stream")
    parser.add_argument("--emit-ast", action="store_true", help="Print AST text tree")
    parser.add_argument("--emit-symtab", action="store_true", help="Print symbol table")
    parser.add_argument("--emit-tac", action="store_true", help="Print Three-Address Code")
    parser.add_argument("--emit-asm", action="store_true", help="Print Target Assembly")
    parser.add_argument("--run", action="store_true", help="Execute on Virtual Machine")
    parser.add_argument(
        "--all", action="store_true", help="Print all intermediate stages and execute"
    )
    parser.add_argument(
        "--export-dir", type=str, default=None, help="Directory to export all artifacts"
    )

    args = parser.parse_args()

    if not os.path.exists(args.source_file):
        print(f"Error: File '{args.source_file}' not found.", file=sys.stderr)
        sys.exit(1)

    try:
        with open(args.source_file, "r", encoding="utf-8-sig") as f:
            source_code = f.read()
    except (OSError, UnicodeError) as error:
        print(f"error[input]: {error}", file=sys.stderr)
        sys.exit(1)

    compiler = MiniCCompiler(source_code, optimize=args.optimize, filename=args.source_file)
    success = compiler.compile()
    if not success:
        sys.exit(1)

    # 编译成功后必有这些产物；提前收窄类型，避免各展示分支重复判断。
    assert compiler.tokens is not None
    assert compiler.ast is not None
    assert compiler.symbol_table is not None
    assert compiler.tac_raw is not None
    assert compiler.target_prog is not None

    # 按参数输出用户选择的编译阶段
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
        assert compiler.tac_opt is not None
        assert compiler.opt_report is not None
        print("\n" + "=" * 25 + " OPTIMIZED TAC & REG MAP " + "=" * 25)
        print(compiler.tac_opt.to_string())
        print("-" * 50)
        if not (args.run or args.all):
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
        if args.optimize and (args.all or args.emit_tac) and compiler.opt_report:
            print(compiler.opt_report.summary())
        assert compiler.vm_result is not None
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
        try:
            compiler.export_artifacts(args.export_dir, base_name)
        except OSError as error:
            sys.exit(f"error[export]: {error}")
        print(f"\n[OK] Artifacts successfully exported to: {args.export_dir}")
