# MiniC 简化编译器

本项目实现课程设计要求的词法分析、语法分析、独立语义分析、中间代码生成、目标代码生成和虚拟机执行，并提供数据流优化与 Streamlit 可视化工作台。

CLI、网页和集成测试使用同一套编译流水线。核心编译器只依赖 Python 标准库；可视化和开发工具按需安装。代码中的人工注释、文档字符串和案例注释统一使用中文，类名、操作码和接口名保留英文。

## 导航

- [快速开始](#快速开始)
- [项目文件结构](#项目文件结构)
- [分层和公共接口](#分层和公共接口)
- [核心模块的职责](#核心模块的职责)
- [命令行用法](#命令行用法)
- [可视化工作台](#可视化工作台)
- [测试与案例](#测试与案例)
- [导出提交产物](#导出提交产物)
- [开发与维护](#开发与维护)

## 快速开始

使用 Python 3.10 或更高版本，在项目根目录运行：

```bash
python minic_compiler.py tests/correct/03_while_loop_sum.mc --all
python run_tests.py
```

需要可视化时安装可选依赖：

```bash
python -m pip install -r requirements-ui.txt
python -m streamlit run visualizer/app.py
```

需要参与开发时安装完整检查工具：

```bash
python -m pip install -r requirements-dev.txt
```

## 项目文件结构

```text
编译原理课程设计/
├── minic_compiler.py                 # 兼容原命令和 MiniCCompiler 导入路径的薄入口
├── run_tests.py                      # 自动发现测试，不依赖当前工作目录
├── pyproject.toml                    # Ruff 格式、导入排序和 mypy 配置
├── requirements-ui.txt               # 可选网页依赖
├── requirements-dev.txt              # 开发和完整测试依赖
├── .github/workflows/checks.yml      # 推送和 PR 的自动检查配置
├── docs/
│   ├── architecture.md               # 模块依赖、状态模型、语义约定
│   └── development.md                # 开发步骤、测试和提交约定
├── src/                              # 不依赖 Streamlit 的编译器与应用层
│   ├── cli.py                        # 参数解析、命令行展示、退出码
│   ├── diagnostic.py                 # 唯一的错误文本和源码指针格式化实现
│   ├── pipeline/                     # CLI、网页和测试共用的应用层
│   │   ├── models.py                 # 阶段枚举、状态、失败信息和结果快照
│   │   ├── runner.py                 # 调度编译和执行，失败时保留前序结果
│   │   ├── compiler.py               # MiniCCompiler 兼容门面
│   │   └── artifacts.py              # 产物序列化与文件写入
│   ├── common/                       # 编译阶段共享的数据结构和整数规则
│   │   ├── token.py                  # TokenType、Token 和关键字表
│   │   ├── ast_nodes.py              # AST 节点、类型属性和访问者接口
│   │   ├── symbol.py                 # 符号、作用域树和内部存储名
│   │   ├── tac.py                    # TAC 指令、操作数类型、def/use 和异常判定
│   │   ├── arithmetic.py             # 优化器与 VM 共用的整数除法规则
│   │   └── errors.py                 # 源码位置与词法、语法、语义错误类型
│   ├── lexer/lexer.py                # 扫描字符、处理注释、按表识别运算符
│   ├── parser/
│   │   ├── parser.py                 # 递归下降语法分析与优先级处理
│   │   └── ast_printer.py            # AST 文本树、JSON 和 Graphviz 图形树
│   ├── semantic/analyzer.py          # 声明、作用域、类型和初始化检查
│   ├── ir/ir_generator.py            # AST → TAC，生成独立内部临时量和标号
│   ├── optimizer/
│   │   ├── cfg.py                    # 基本块、前驱后继和控制流图
│   │   ├── reaching_def.py           # 到达定义、常量传播和折叠
│   │   ├── live_variable.py          # 活跃变量分析和保留异常行为的 DCE
│   │   ├── peephole.py               # TAC 和汇编的局部简化
│   │   ├── reg_allocator.py          # 干扰图和确定性图着色
│   │   └── pass_manager.py           # 组合优化步骤，保护原始 TAC
│   ├── codegen/
│   │   ├── target_instr.py           # 目标指令与程序结构
│   │   └── code_generator.py         # TAC → 寄存器式目标汇编
│   └── vm/virtual_machine.py         # 指令解码、标签解析和执行
├── visualizer/                       # 只负责用户交互与结果展示
│   ├── app.py                        # Streamlit 启动入口
│   ├── workbench.py                  # 编辑器、案例选择、标签页布局
│   ├── views.py                      # 各阶段的图、表和输出视图
│   ├── components.py                 # 彩色终端、阶段状态和失败提示
│   ├── cases.py                      # 读取案例清单和 .mc 源码
│   └── styles.css                    # 布局、颜色和终端字体样式
├── tests/
│   ├── cases.json                    # 案例中文说明、预期输出或失败阶段的唯一清单
│   ├── correct/*.mc                  # 正确程序
│   ├── error/*.mc                    # 错误程序
│   ├── test_lexer.py                 # 词法单元与位置检查
│   ├── test_parser.py                # 语法、优先级和 AST 展示
│   ├── test_semantic.py              # 类型、作用域和初始化
│   ├── test_ir.py                    # 中间代码生成
│   ├── test_backend.py               # 目标代码、VM、内部名称和整数边界
│   ├── test_optimizer.py             # CFG、传播、DCE 和分配
│   ├── test_peephole.py              # 局部优化规则
│   ├── test_pipeline.py              # 阶段状态、失败保留和重复编译
│   ├── test_cli.py                   # 真实子进程的退出码与完整导出
│   ├── test_examples.py              # 按清单验证案例的两种优化模式
│   └── test_visualizer.py            # 表格、案例切换、颜色和指针对齐
├── scripts/
│   ├── check_comments.py             # 检查人工注释和文档字符串是否使用中文
│   └── export_examples.py            # 批量验证并导出正确案例
└── submission_artifacts/             # 生成的验收产物，不参与应用运行
```

各 Python 子包的 `__init__.py` 用于声明包及公共出口，目录树中省略。根目录的任务书、课堂转录和早期规划文档保留原路径，作为课程参考材料；当前实现与维护方式以本 README 和 `docs/` 为准。缓存、虚拟环境和本机凭据不纳入源码管理。

## 分层和公共接口

```text
MiniC 源码 → Lexer → Parser → AST → Semantic → IR/TAC
                                                ↓
                                  Optimizer（可选）→ CodeGen → VM
                                                ↑
                PipelineRunner 统一调度并保存每一阶段结果
                          ↑                     ↑
                       CLI                  Streamlit
```

| 层次 | 负责什么 | 不负责什么 |
| --- | --- | --- |
| 编译阶段 | 扫描、建树、检查、生成和优化指令 | 终端打印、网页布局和文件写入 |
| `src/pipeline` | 调度、阶段状态、失败保留、导出 | Streamlit 组件 |
| `src/cli.py` | 参数、阶段文本、退出码 | 独立维护一套编译算法 |
| `visualizer` | 编辑、选择案例、展示图表与错误 | 独立维护一套编译算法 |

新的程序调用优先使用无输出副作用的共享接口：

```python
from src.pipeline.runner import PipelineRunner

result = PipelineRunner().run("int a = 1 + 2; print(a);", optimize=True)
if result.failure is None:
    print(result.vm_result.stdout)
else:
    print(result.failure.stage.value, result.failure.error)
```

原有接口继续兼容：

```python
from minic_compiler import MiniCCompiler

compiler = MiniCCompiler("print(3);", optimize=True)
if compiler.compile():
    print(compiler.execute())
    compiler.export_artifacts("/tmp/minic-output", "example")
```

`compile()` 生成目标代码，`execute()` 执行 VM；每次重新编译都创建新结果，避免编译失败后误用上次的目标程序。详细约定见 [架构说明](docs/architecture.md)。

## 核心模块的职责

| 模块 | 输入 → 输出 | 主要实现 |
| --- | --- | --- |
| Lexer | 字符串 → Token 列表 | 关键字、整数、布尔、最长匹配运算符、注释、非法字符和行列位置 |
| Parser | Token → `Program` | 按运算符优先级递归下降；声明、赋值、块、if/else、while、print |
| Semantic | AST → 符号表和类型标注 | 同域重复声明、未声明变量、类型匹配、作用域遮蔽、确定性初始化 |
| IR | 已检查 AST → TAC | 展平表达式，生成 `$t0` 等临时量和条件、循环跳转 |
| CFG | TAC → 基本块图 | 标号与跳转位置划块、前驱后继、后序和逆后序遍历 |
| Optimizer | 原始 TAC → 优化 TAC 和寄存器表 | 到达定义、链式常量传播、活跃变量、迭代 DCE、图着色 |
| CodeGen | TAC → 目标程序 | 算术、比较、移动、跳转和输出指令；拒绝缺失操作数和未知操作 |
| VM | 目标程序 → `ExecutionResult` | 数组寄存器、指令计数、标准输出、除零与执行上限检查 |
| Diagnostic | 错误和源码 → 诊断文本 | 统一阶段、文件、行列、源码指针，供 CLI 与网页复用 |

语言支持 `int`、`bool`、声明和赋值、算术与逻辑比较、if/else、while，以及扩展输出 `print`。整数使用 Python 任意精度值；除法向零截断；逻辑表达式采用左右均求值的布尔运算。未初始化变量禁止读取，可能执行零次的循环体不会使外层变量自动成为“确定已初始化”。

## 命令行用法

```bash
# 执行程序
python minic_compiler.py tests/correct/01_var_and_expr.mc --run

# 展示所有阶段并执行
python minic_compiler.py tests/correct/03_while_loop_sum.mc --all

# 开启优化并查看所有结果
python minic_compiler.py tests/correct/05_optimization_benchmark.mc -O --all

# 导出一个案例的完整结果
python minic_compiler.py tests/correct/06_scope_shadowing.mc -O --export-dir /tmp/minic-output
```

可单独使用 `--emit-tokens`、`--emit-ast`、`--emit-symtab`、`--emit-tac`、`--emit-asm`。错误输入或运行失败时退出码为 1，成功为 0。运行时除零等错误使用诊断文本输出，不直接显示 Python 堆栈。

## 可视化工作台

```bash
python -m streamlit run visualizer/app.py
```

侧边栏支持正确和错误案例切换，源码可编辑，并可启停优化。阶段概览标记通过、失败和未执行状态；标签页展示 Token、图形 AST、可排序符号表、TAC 对比、CFG、汇编、VM 和诊断。

错误发生后保留前序输出：语法错误仍可查看 Token，语义错误仍可查看 AST，运行时错误仍可查看目标代码。彩色终端保留多行、空格与等宽对齐，长路径可横向滚动，源码中的 HTML 字符按文本转义。样式维护在 `visualizer/styles.css`，不要在编译模块中加入界面代码。

## 测试与案例

```bash
python run_tests.py

# 仅验证命令行
python -m unittest discover -s tests -p test_cli.py -v
```

- 单元测试覆盖各编译阶段、优化规则和数据结构。
- 集成测试覆盖共享流水线、CLI 子进程、完整导出和优化前后行为。
- `test_examples.py` 对全部案例分别关闭和开启优化，验证正确输出与失败阶段。
- 安装 Streamlit 后执行界面会话测试；未安装时只跳过该组，不影响核心测试。

案例中文描述、预期输出、预期错误阶段集中在 `tests/cases.json`。新增案例时同时增加 `.mc` 和清单条目，测试会检查是否存在遗漏。现有正确案例包括表达式、分支、循环、斐波那契、优化、作用域和整数边界；错误案例包括词法、括号和分号、类型、声明、初始化及运行时除零。

## 导出提交产物

```bash
# 校验预期输出后，更新全部正确案例的优化归档
python scripts/export_examples.py

# 验证导出而不更改仓库归档
python scripts/export_examples.py --output-dir /tmp/minic-artifacts
```

| 后缀 | 内容 |
| --- | --- |
| `.token` | 类型、值和行列号 |
| `.ast.txt` / `.ast.json` / `.ast.dot` | AST 文本树、结构数据和图形树 |
| `.symbols.txt` | 符号表 |
| `.tac` | 不受优化修改的原始 TAC |
| `.opt.tac` | 优化 TAC，开启优化时产生 |
| `.cfg.dot` | 当前执行 TAC 的控制流图 |
| `.asm` | 目标指令 |
| `.result.txt` | 输出、寄存器、周期和停机状态 |

只导出已有阶段，失败后的阶段不会伪造结果；空程序也会导出合法的空 TAC。归档属于生成结果，不手工编辑，详见 [产物说明](submission_artifacts/README.md)。

## 开发与维护

提交前执行与 CI 相同的检查：

```bash
python -m ruff check .
python -m ruff format --check .
python -m mypy
python scripts/check_comments.py
python run_tests.py
```

需要整理格式时执行 `python -m ruff format .`。`.github/workflows/checks.yml` 配置了 Python 3.10、3.12 和 3.14 的自动检查，实际远端结果以 CI 运行为准。

- [架构与语义约定](docs/architecture.md)
- [开发、测试和 Git 维护步骤](docs/development.md)
