# 编译产物说明

这些文件由共享编译流水线生成，用于课程验收和阶段结果对照，不参与编译器运行，也不手工维护。

在项目根目录执行：

```bash
python scripts/export_examples.py
```

脚本读取 tests/cases.json，对所有正确案例开启优化、执行并验证输出，再按排序写入 case1 到 case12。每个目录包含 12 个文件，分别为源程序、语义检查结果、Token、AST 文本和 JSON、AST DOT、符号表、原始 TAC、优化 TAC、CFG DOT、汇编和执行结果。

如需验证而不更新仓库归档：

```bash
python scripts/export_examples.py --output-dir minic-artifacts
```

语义规则或 IR 命名发生变化时，应在测试通过后重新导出；不要手动调整产物掩盖差异。
