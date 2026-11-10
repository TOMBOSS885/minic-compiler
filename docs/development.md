# 开发与维护

## 环境

核心编译器仅需要 Python 3.10 及以上版本。建议使用项目独立虚拟环境，网页依赖和开发工具版本分别记录在 requirements-ui.txt、requirements-dev.txt 中。原有 `python minic_compiler.py`、`python run_tests.py` 和 `streamlit run visualizer/app.py` 均继续可用。

## 修改一个功能时的落点

1. 改语言词法：更新 `common/token.py` 与 `lexer/lexer.py`，补词法和错误位置测试。
2. 改语法结构：更新 `ast_nodes.py`、`parser.py`、`ast_printer.py`，并处理 Visitor 的语义及 IR 分支。
3. 改类型或初始化规则：集中更新 `semantic/analyzer.py`，同时覆盖正确与错误程序。
4. 改 IR 或优化：保持操作数与内部名称约定，比较原始和优化执行结果，同时验证异常行为。
5. 改编译流程：更新 `pipeline/runner.py` 与结果模型，不在 CLI 或网页复制阶段代码。
6. 改网页：在对应 views、components 或 styles 文件中修改，保持核心包不导入 Streamlit。
7. 改导出格式：更新 `pipeline/artifacts.py`，用 CLI 子进程测试验证文件内容，再重新生成归档。

人工注释和文档字符串使用中文，说明设计原因和边界。保留英文标识符、MiniC 关键字、操作码和工具指令。不要添加与代码逐句重复的说明，也不要通过忽略类型检查来掩盖接口不清晰。

## 增加案例

1. 在 `tests/correct` 或 `tests/error` 增加按编号命名的 `.mc` 文件。
2. 在 `tests/cases.json` 增加同名条目，提供中文说明。
3. 正确案例填写 `stdout`；错误案例填写 `Lexical`、`Syntax`、`Semantic` 或 `Runtime` 阶段。
4. 执行 `python run_tests.py`。案例测试会检查清单是否覆盖全部源码，并验证两种优化模式。
5. 网页会自动发现新案例，不需要修改下拉列表代码。

## 验证顺序

先运行与修改相关的单元测试，再运行全套测试与代码检查。环境已安装开发依赖后，可执行：

```bash
python -m ruff check .
python -m ruff format --check .
python -m mypy
python scripts/check_comments.py
python run_tests.py
python scripts/export_examples.py --output-dir /tmp/minic-artifacts
```

修复格式时执行 `python -m ruff format .`；导入排序修复使用 `python -m ruff check . --select I --fix`。格式、类型与检查范围由 pyproject.toml 统一维护。

没有安装 Streamlit 时仅跳过网页会话测试。界面功能需要在安装完整开发依赖后验证，不能只以服务端首页返回成功作为交互功能通过的依据。AppTest 不等于浏览器截图检查，视觉布局修改仍应结合实际页面确认。

## Git 控制

- 每次提交围绕一个可解释的功能、修复或整理步骤。
- 提交前检查 `git diff --check` 和目标文件的差异，避免把本机配置、凭据、缓存和虚拟环境带入仓库。
- 核心修复应有能够复现原问题的测试；单纯格式整理与功能改变分开提交，便于审阅和回滚。
- 生成产物单独提交，并记录生成命令。产物只能从源码和清单重新生成，不手工修改输出。
- 保留根目录任务书和历史参考资料原路径；它们不是运行依赖，也不是当前架构的唯一说明。

## 依赖与自动检查

本地开发工具版本与 requirements 文件保持一致。更新依赖时先验证核心、网页会话和产物导出，再提交版本修改。.github/workflows/checks.yml 配置了跨版本验证，但只有实际远端执行后才可声称 CI 已通过。
