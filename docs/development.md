# MiniC 开发、包管理与工程维护指南

本文档面向参与项目开发、功能扩展与质量验证的成员，说明标准环境搭建、依赖分层设计、各模块修改落点、自动化测试扩充方法与代码提交规范。

---

## 一、环境配置与依赖分层架构

### 1. Python 版本要求
- 核心编译器与全套测试兼容 **Python 3.10 及以上版本**（GitHub Actions 持续集成矩阵覆盖 Python `3.10`、`3.12` 与 `3.14`）。
- 建议使用独立的虚拟环境（`.venv`）进行日常开发。

### 2. 零漂移三层依赖设计
项目采用 PEP 621 标准 `pyproject.toml` 与分层 `requirements*.txt` 协同管理，彻底消除依赖重复声明与版本漂移：

| 依赖层级 | 对应文件 | `pyproject.toml` 映射 | 包含内容与适用场景 |
| :--- | :--- | :--- | :--- |
| **核心运行层** | `requirements.txt` | `[project].dependencies` | **空（纯 Python 标准库）**。仅需运行 CLI 编译器、核心测试与批量导出产物时无需安装任何第三方库。 |
| **可视化层** | `requirements-ui.txt` | `[project.optional-dependencies].ui` | 继承 `requirements.txt` 并锁定 `streamlit==1.58.0`。用于启动交互式 Web 编译工作台及容器镜像构建。 |
| **开发门禁层** | `requirements-dev.txt` | `[project.optional-dependencies].dev` | 继承 `requirements-ui.txt` 并锁定 `ruff==0.15.1`、`mypy==1.20.2`。用于本地开发、界面会话回归测试与 CI 全套检查。 |

### 3. 标准安装与 `Makefile` 快捷命令

```bash
# 创建并激活虚拟环境（可选）
python3 -m venv .venv
source .venv/bin/activate

# 一键安装完整开发依赖，并以可编辑模式（-e）注册 `minic` 命令行入口
make install
```

常用 `Makefile` 命令速查：

| 命令 | 执行动作 |
| :--- | :--- |
| `make help` | 打印所有可用工程目标及中文说明 |
| `make install` | 安装 `requirements-dev.txt` 并执行可编辑包安装，注册 `minic` 命令 |
| `make install-ui` | 仅安装 Streamlit 可视化运行依赖 |
| `make lint` | 运行 Ruff 静态规则检查、代码格式校验与全仓中文注释检查 |
| `make format` | 自动整理导入排序（`ruff --select I --fix`）并统一代码格式 |
| `make typecheck` | 运行 Mypy 静态类型检查 |
| `make test` | 运行 `run_tests.py` 执行全部单元测试与端到端案例测试 |
| `make artifacts` | 重新运行全部正例并刷新 `submission_artifacts/` 归档产物 |
| `make check` | **一键运行 CI 全套 6 道门禁**（提交代码前必跑） |
| `make ui` | 启动 Streamlit 交互式可视化工作台 |
| `make docker-up` / `make docker-down` | 一键构建启动或销毁 Docker 容器服务 |
| `make clean` | 清理 `.mypy_cache`、`.ruff_cache`、`__pycache__` 及临时导出目录 |

---

## 二、修改或扩展功能的代码落点指南

在新增语法特性、优化规则或界面组件时，请严格沿编译阶段分层落点，切勿跨层耦合：

1. **新增词法单元或运算符**：
   - 在 `src/common/token.py` 中登记 `TokenType` 或关键字映射；
   - 在 `src/lexer/lexer.py` 中补充扫描分支并确保维护准确的 `SourceLocation`；
   - 在 `tests/test_lexer.py` 中补充正例 Token 断言与非法字符行列号断言。
2. **新增语法结构（AST 节点）**：
   - 在 `src/common/ast_nodes.py` 中定义数据节点与 `ASTVisitor` 访问方法；
   - 在 `src/parser/parser.py` 对应优先级层级中实现递归下降解析，并在 `src/parser/ast_printer.py` 中同步补充文本树、JSON 与 DOT 序列化支持；
   - 在 `SemanticAnalyzer` 与 `IRGenerator` 中实现对应 Visitor 方法。
3. **调整类型规则、作用域或初始化判定**：
   - 集中在 `src/semantic/analyzer.py` 修改，确保 AST 节点正确绑定 `Symbol` 与推导类型；
   - 在 `tests/test_semantic.py` 中同时覆盖合法边界与静态拦截反例。
4. **增强数据流分析、优化 Pass 或寄存器分配**：
   - 在 `src/optimizer/` 对应模块（`cfg.py`、`reaching_def.py`、`live_variable.py`、`peephole.py`、`reg_allocator.py`、`pass_manager.py`）中演进；
   - **严守三条底线**：① 绝不原地修改传入的原始 `TACProgram`；② 绝不在指令对象上使用 `setattr` 挂载隐式属性；③ 死代码消除与常量折叠必须严格保持除零等运行时异常行为一致；
   - 若在 `OptimizationReport` 或 `PipelineResult` 中新增可观测追踪字段，务必提供安全的默认值，确保所有历史调用方 100% 向后兼容。
5. **修改目标指令集或虚拟机行为**：
   - 同步更新 `src/codegen/target_instr.py`、`src/codegen/code_generator.py` 与 `src/vm/virtual_machine.py`；
   - 涉及整数算术规则时统一复用 `src/common/arithmetic.py`，确保编译期常量折叠与运行期 VM 计算结果完全一致。
6. **升级可视化工作台**：
   - 按分层职责修改：`visualizer/adapters/`（纯 Python 分阶段数据适配，禁止导入 `streamlit`）负责把 `PipelineResult` 提取为展示模型；`visualizer/views/`（按前端/数据流/寄存器分配/后端诊断拆分的纯 UI 视图）、`components.py`、`workbench.py`、`styles.css` 负责渲染；并在 `tests/test_visualizer.py` 中补充适配层单测与 Streamlit `AppTest` 交互断言。
7. **调整归档导出格式**：
   - 修改 `src/pipeline/artifacts.py`，运行 `tests/test_cli.py` 校验导出契约后，执行 `make artifacts` 统一更新 `submission_artifacts/`。

---

## 三、增加标准测试案例的标准步骤

`tests/cases.json` 是案例元数据、CLI 验证、双模式回归测试与 Web 下拉菜单的**唯一事实源**：

1. 在 `tests/correct/`（如 `12_gcd_euclid.mc`）或 `tests/error/`（如 `err_17_xxx.mc`）新增源码文件，文件顶部附上清晰的中文注释说明考察点。
2. 在 `tests/cases.json` 的 `"correct"` 或 `"error"` 节点下补充同名条目：
   - **正例**：填写中文 `"description"` 与精确的预期 `"stdout"`（多行输出以 `\n` 分隔）；
   - **反例**：填写中文 `"description"` 与预期拦截阶段 `"stage"`（取值限 `Lexical`、`Syntax`、`Semantic` 或 `Runtime`）。
3. 运行 `make test`：
   - `tests/test_examples.py` 会自动检查目录中的 `.mc` 文件与 `cases.json` 是否双向对齐、无一遗漏；
   - 对每个正例自动在 `optimize=False` 与 `optimize=True` 两种模式下分别运行并核验标准输出；
   - Streamlit 工作台侧边栏会自动加载新案例，无需改动任何前端代码。
4. 若新增了正例，运行 `make artifacts` 重新生成标准验收归档。

---

## 四、代码质量规范与中文注释门禁

1. **格式与静态类型**：
   - 行宽统一为 `100` 字符，目标最低语法兼容版本为 Python `3.10`（由 `pyproject.toml` 中的 `[tool.ruff]` 与 `[tool.mypy]` 统一约束）；
   - 新增函数与数据结构均应提供清晰的类型标注，禁止使用无理由的 `# type: ignore` 掩盖接口设计缺陷。
2. **全仓中文注释门禁（`scripts/check_comments.py`）**：
   - 项目中所有人工编写的行内注释（`# ...`）及模块、类、函数的文档字符串（Docstring）**必须包含中文说明**，清晰阐明设计意图、算法公式与边界条件；
   - 英文类名、变量名、TAC/汇编操作码以及工具指令前缀（`#!`、`# noqa`、`# ruff:`、`# type:`、`# mypy:`、`# coding:`）予以保留；
   - 任何修改 `.py` 文件的操作在提交前必须通过 `python scripts/check_comments.py` 校验。

---

## 五、Git 版本管理与目录整洁度准则

- **根目录整洁约定**：根目录仅保留标准包工程配置、容器编排文件、薄启动入口与原始课程任务书参考件；架构设计、运维说明、验收指南与阶段规划统一归档在 `docs/` 下。
- **缓存零入库**：`.mypy_cache/`、`.ruff_cache/`、`__pycache__/`、虚拟环境及 Office 临时锁文件（`~$*.docx`）均由 `.gitignore` 与 `.dockerignore` 双重拦截，提交前使用 `git status` 与 `git diff --check` 复核。
- **原子化提交与门禁先行**：每次提交聚焦单一明确的工程演进目标，且必须先在本地完整跑通 `make check` 六道质量门禁。

## 本地复核

Windows 下按 README 运行 setup.bat、test.bat、export.bat。测试入口自动发现 test_regression.py。使用固定种子 12014 生成 500 个有界循环，分别执行两条编译路径并核对独立预期。每个程序限 1000 步。修改统计时保留 汇编一致性用例（见 tests/test_regression.py 中 test_assembly）。CI 在 ubuntu-latest 和 windows-latest 的三个 Python 版本下运行并重新导出，检查已跟踪产物差异。远程结果需以 Actions 记录为准。
