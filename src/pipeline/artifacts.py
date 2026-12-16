"""产物序列化与文件写入；与命令行、网页展示分别维护。"""

from pathlib import Path

from src.parser.ast_printer import ASTPrinter
from src.pipeline.models import PipelineResult


def export_artifacts(result: PipelineResult, output_dir: str | Path, base_name: str) -> None:
    """导出已生成的阶段结果；未执行或失败的阶段不伪造产物。"""
    directory = Path(output_dir)
    directory.mkdir(parents=True, exist_ok=True)
    artifacts: dict[str, str] = {}
    if result.tokens is not None:
        header = f"{'Line':<4} | {'Col':<4} | {'TokenType':<16} | Value\n"
        artifacts["token"] = (
            header + "-" * 50 + "\n" + "\n".join(token.format_tabular() for token in result.tokens)
        )
    if result.ast is not None:
        artifacts["ast.txt"] = ASTPrinter.to_text_tree(result.ast)
        artifacts["ast.json"] = ASTPrinter.to_json(result.ast)
        artifacts["ast.dot"] = ASTPrinter.to_dot(result.ast)
    if result.symbol_table is not None:
        artifacts["semantic.txt"] = "Semantic checks passed"
        artifacts["symbols.txt"] = result.symbol_table.format_tabular()
    if result.tac_raw is not None:
        artifacts["tac"] = result.tac_raw.to_string()
    if result.tac_opt is not None:
        artifacts["opt.tac"] = result.tac_opt.to_string()
    if result.cfg is not None:
        artifacts["cfg.dot"] = result.cfg.to_dot()
    if result.target_prog is not None:
        artifacts["asm"] = result.target_prog.to_string()
    if result.vm_result is not None:
        execution = result.vm_result
        artifacts["result.txt"] = (
            "=== Virtual Machine Execution Result ===\n"
            f"Cycles Executed: {execution.cycles}\n"
            f"Halted Normally: {execution.halted_normally}\n"
            f"Final Registers / Variables: {execution.registers}\n"
            f"Standard Output:\n{execution.stdout}"
        )
    for suffix, content in artifacts.items():
        (directory / f"{base_name}.{suffix}").write_text(
            content + "\n", encoding="utf-8", newline="\n"
        )
    # 同名程序切换优化或执行模式后，只移除上次生成的可选产物。
    if result.tac_raw is not None and result.tac_opt is None:
        (directory / f"{base_name}.opt.tac").unlink(missing_ok=True)
    if result.target_prog is not None and result.vm_result is None:
        (directory / f"{base_name}.result.txt").unlink(missing_ok=True)
