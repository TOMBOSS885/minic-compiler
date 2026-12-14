# MiniC 简化编译器（MiniC Compiler & Visual Workbench）

[![Python 3.10+](https://img.shields.io/badge/Python-3.10%20%7C%203.12%20%7C%203.14-3776AB?logo=python&logoColor=white)](#快速开始)
[![Core Dependencies](https://img.shields.io/badge/Core%20Deps-Stdlib%20Only-2EA44F)](#依赖分层与质量门禁)
[![Code Style: Ruff](https://img.shields.io/badge/Code%20Style-Ruff-D7FF64?logo=ruff&logoColor=black)](#依赖分层与质量门禁)
[![Type Checked: Mypy](https://img.shields.io/badge/Type%20Check-Mypy-2A6DB2)](#依赖分层与质量门禁)
[![Workbench: Streamlit](https://img.shields.io/badge/Workbench-Streamlit-FF4B4B?logo=streamlit&logoColor=white)](#交互式可视化工作台)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](#文档导航)

MiniC 是面向本科《编译原理课程设计》的模块化编译器与可视化工作台，使用 Python 实现从源程序到虚拟机执行的完整编译流程，并提供基于控制流图和数据流分析的代码优化功能。

项目支持命令行编译、Python 编程接口和 Streamlit Web 工作台，可以直接编译 `.mc` 源文件，也可以在网页中编写 MiniC 程序并查看各阶段结果。

```text
MiniC 源程序 → Token → AST → 语义检查与符号表 → TAC → 目标代码 → 虚拟机执行
                                               └─ 可选的数据流优化与寄存器分配
```

[快速开始](#快速开始) · [语言文法](docs/grammar.md) · [可视化工作台](#交互式可视化工作台) · [项目验收记录](docs/acceptance_report.md)

## 目录

- [主要功能与特点](#主要功能与特点)
- [快速开始](#快速开始)
- [命令行与编程接口](#命令行与编程接口)
- [交互式可视化工作台](#交互式可视化工作台)
- [编译流水线全景架构](#编译流水线全景架构)
- [核心模块职责与语言规范](#核心模块职责与语言规范)
- [仓库目录结构](#仓库目录结构)
- [测试矩阵与标准案例库](#测试矩阵与标准案例库)
- [标准验收产物导出](#标准验收产物导出)
- [依赖分层与质量门禁](#依赖分层与质量门禁)
- [文档导航](#文档导航)

## 主要功能与特点

- **核心编译器零第三方依赖**：核心编译器（词法、递归下降语法、独立语义、TAC 中间表示、数据流优化、目标代码生成与虚拟机）基于 Python 3.10+ 标准库构建，不依赖第三方解析器生成器。
- **控制流与数据流优化**：实现 C 风格 `&&`/`||` 短路求值控制流翻译、**控制流图（CFG）划分**、**前向到达定义分析（Reaching Definitions）与链式常量传播折叠**、**后向活跃变量分析（Live Variables）与异常安全死代码消除（DCE）**，以及 **干扰图（Interference Graph）构造与 Kempe 启发式图着色寄存器分配**。
- **统一编译流水线与前后端解耦**：CLI 命令行、Streamlit 可视化界面与自动化集成测试共用无 I/O 副作用的 `PipelineRunner`；可视化层内部进一步按编译阶段拆分为 **纯 Python 数据适配层（`visualizer/adapters/`，零 Streamlit 依赖）** 与 **视图渲染层（`visualizer/views/`，不触碰编译器内部实现）**，并通过 AST 单元测试检查模块依赖边界。
- **Rust / Clang 风格精准源码诊断**：统一维护 `DiagnosticReporter`，在词法、语法、静态语义及运行时除零阶段输出精准的文件名、行列坐标、制表符对齐源码行与 `^` 指示符，避免将底层解释器堆栈直接展示给用户。
- **工程配置与自动化检查**：标准 PEP 621 `pyproject.toml` 打包配置、三层依赖管理、`Makefile` 快捷任务入口、精简容器化部署，以及覆盖 Python 3.10 / 3.12 / 3.14 的 CI 检查（Ruff + Mypy + AST 中文注释检查 + 100 项全量单元测试 + 归档一致性核验）。

---

## 快速开始

### 1. 环境要求

- Python 3.10 及以上版本。
- Windows 或 Linux，所有命令均在项目根目录（包含 `minic_compiler.py` 的目录）执行。
- 核心编译器仅依赖 Python 标准库；使用 Web 工作台或开发工具时需安装对应依赖，首次安装需要联网。

### 2. 快速体验核心编译器

无需安装第三方依赖，直接编译并运行内置的 `while` 循环累加案例：

```bash
python minic_compiler.py tests/correct/03_while_loop_sum.mc -O --all
```

该命令开启优化，输出各阶段编译结果并通过虚拟机执行程序。

### 3. Windows 原生部署与运行

安装 Python 时将其加入 `PATH`，然后在 CMD 或 PowerShell 中执行以下命令，也可以直接双击相应的 BAT 文件。

**首次配置环境：**

```bat
.\setup.bat
```

`setup.bat` 使用项目中的 `.venv` 虚拟环境，并安装 `requirements-dev.txt` 中的全部依赖，无需手动激活虚拟环境。

**启动 Web 工作台：**

```bat
.\start.bat
```

在浏览器中访问 [http://localhost:8501](http://localhost:8501)。启动服务后，可在另一个终端继续执行编译、测试等命令，按 `Ctrl+C` 停止服务。

**命令行编译、测试与验收产物导出：**

```bat
.\.venv\Scripts\python.exe minic_compiler.py tests\correct\01_var_and_expr.mc -O --all
.\test.bat
.\export.bat
```

常见问题：

| 问题 | 处理方式 |
| :--- | :--- |
| 找不到 Python | 执行 `python --version` 检查 Python 安装及 PATH 配置 |
| 依赖不全或界面出现 `width` 参数错误 | 重新运行 `.\setup.bat`，避免使用系统环境启动工作台 |
| 默认端口被占用 | 执行 `.\start.bat --server.port=8502` |
| 源文件路径含空格 | 将完整路径放在双引号中 |
| PowerShell 激活脚本受限 | 直接调用 `.venv\Scripts\python.exe`，无需激活脚本 |

MiniC 源文件使用 UTF-8 编码，支持 UTF-8 BOM。

### 4. Linux 部署与运行

**配置虚拟环境：**

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
```

**启动 Web 工作台：**

```bash
.venv/bin/python -m streamlit run visualizer/app.py
```

**命令行编译、测试与验收产物导出：**

```bash
.venv/bin/python minic_compiler.py tests/correct/01_var_and_expr.mc -O --all
.venv/bin/python run_tests.py
.venv/bin/python scripts/export_examples.py
```

> 下文中的 `python` 命令应使用当前项目对应的 Python 解释器。未激活虚拟环境时，Windows 使用 `.\.venv\Scripts\python.exe`，Linux 使用 `.venv/bin/python`。

### 5. 按需安装 Web 工作台依赖

如果只需运行核心编译器和 Web 工作台，不需要安装完整开发工具，可在所选 Python 环境中执行：

```bash
python -m pip install -r requirements-ui.txt
python -m streamlit run visualizer/app.py
```

若已通过 `setup.bat` 或 `requirements-dev.txt` 安装完整依赖，则无需重复安装。

### 6. Makefile 工作流（可选）

在已安装 Make 的环境中，可使用以下快捷命令：

```bash
# 查看可用命令
make help

# 安装开发与可视化依赖，并注册 minic 命令行入口
make install

# 使用标准 CLI 编译优化案例
minic tests/correct/05_optimization_benchmark.mc -O --all

# 启动 Web 工作台
make ui

# 执行完整质量检查
make check
```

Windows 原生运行不需要安装 Make、WSL 或 Docker。

### 7. Docker 容器化部署（可选）

在已安装 Docker 和 Docker Compose 的环境中执行：

```bash
docker compose up -d --build
# 或执行：make docker-up
```

详细配置见 [Docker 容器化部署与运维指南](docs/docker_deployment.md)。

---

## 命令行与编程接口

### 编译内置案例（支持 `minic` 或 `python minic_compiler.py`）

```bash
# 仅编译并执行虚拟机
python minic_compiler.py tests/correct/01_var_and_expr.mc --run

# 开启数据流优化与图着色寄存器分配，打印全部阶段并运行
python minic_compiler.py tests/correct/05_optimization_benchmark.mc -O --all

# 按需查看指定阶段输出
python minic_compiler.py tests/correct/04_algorithm_fibonacci.mc --emit-tokens --emit-ast --emit-symtab
python minic_compiler.py tests/correct/05_optimization_benchmark.mc -O --emit-tac --emit-asm

# 编译运行并导出单个案例的全套验收文件
python minic_compiler.py tests/correct/06_scope_shadowing.mc -O --export-dir minic-out
```

> 任何词法、语法、语义或运行时错误均通过标准错误流输出格式化源码诊断，并以非零状态码（`1`）退出。

### 编译自定义 MiniC 程序

在项目根目录新建 `demo.mc`，写入：

```c
int i = 1;
int sum = 0;

while (i <= 5) {
    sum = sum + i;
    i = i + 1;
}

print(sum);
```

执行：

```bash
python minic_compiler.py demo.mc -O --all
```

预期程序输出为 `15`。如需关闭优化，去掉 `-O` 参数即可。

### Python 编程接口

```python
from src.pipeline.runner import PipelineRunner

runner = PipelineRunner()
result = runner.run("int a = 10; int b = a * 2 + 5; print(b);", optimize=True)

if result.failure is None and result.vm_result is not None:
    print("输出:", result.vm_result.stdout)
    print("寄存器映射:", result.reg_map)
else:
    assert result.failure is not None
    print(f"阶段 [{result.failure.stage.value}] 失败:", result.failure.error)
```

原有门面类 `from minic_compiler import MiniCCompiler` 仍可使用。

---

## 交互式可视化工作台

按[快速开始](#快速开始)完成依赖安装后，通过 Windows 的 `.\start.bat`、Linux 的 Streamlit 启动命令或 `make ui` 启动工作台，在浏览器中访问 [http://localhost:8501](http://localhost:8501)。

### 基本操作

1. 在侧边栏选择内置正确或错误案例，也可以直接在源码编辑器中编写自己的 MiniC 程序。
2. 修改代码后提交编辑（例如按 `Ctrl+Enter`），工作台重新运行编译流水线。
3. 通过侧边栏的 `-O` 优化开关，比较开启和关闭优化时的编译结果。
4. 切换结果标签页查看 Token、AST、符号表、TAC、CFG、目标代码与虚拟机执行结果；错误程序可查看阶段诊断。

### 课堂演示

四人分工与时间安排见[五分钟答辩大纲](docs/plans/MiniC_五分钟答辩PPT大纲.md)。

启动 Streamlit 后，打开[数据流推演](http://127.0.0.1:8501/?demo=1)可直接载入案例 03。也可以在原工作台侧栏打开「数据流演示模式」，保留当前案例和编辑内容。

1. 在「前向 · 到达定义」选中循环头 `BB1`，依次切换第 1、2、3 轮。观察循环体 `BB2` 提供的集合如何从初始空集变为上一轮的 `OUT`。下划线标出新增元素，悬停在新增编号上可查看对应 TAC。
2. 在「后向 · 活跃变量与死代码消除」选择 `BB2`，看 `n` 在第 2 轮进入 `IN`。表格按块内逆序列出语句，先读 `OUT`，再计算 `IN`。展开下方表格可核对每一轮的所有基本块。
3. 切换案例 05 查看实际删除批次与寄存器分配。关闭优化时，用原始 TAC 做只读分析。关闭演示模式后，可在「4. CFG与数据流」继续推演。

### 工作台功能

- **实时编辑与案例一键切换**：内置全部 12 个正例与 16 个反例模板，支持在线修改 MiniC 源码、一键开关 `-O` 数据流优化与宽屏叠放模式，顶部实时汇总 7 阶段执行状态与 6 大核心 KPI（含 TAC 精简率、寄存器压缩比与 VM 节省步数）。
- **七个结果标签页**：
  1. `1. 词法流`：Token 分类统计与行列定位数据表；
  2. `2. 语法树`：Graphviz 图形树、结构化文本树、JSON 与 DOT 源码四维切换；
  3. `3. 符号表`：词法作用域层次、`storage_name` 同名遮蔽隔离与初始化状态表；
  4. `4. CFG与数据流`：优化前后 CFG 双图对比、基本块拓扑表、前向到达定义（`gen/kill` + RPO 逐轮 `IN/OUT`）及后向活跃变量（`use/def` + PO 逐轮 `OUT/IN` + 链式 DCE 高亮）；
  5. `5. 干扰图着色`：彩色变量干扰图、虚拟寄存器分时复用图例、Kempe 压栈/弹栈着色顺序、冲突度数表及各优化 Pass 逐步贡献表；
  6. `6. 目标码与VM`：原始 TAC / 优化后 TAC / 目标汇编三栏对比、未优化基线汇编对照、虚拟机标准输出终端与寄存器终值快照；
  7. `7. 阶段诊断`：七个内部阶段的执行状态表与 HTML 安全转义的行列光标错误终端。
- **适配层与视图层按阶段解耦**：`visualizer/adapters/`（纯 Python 数据适配）与 `visualizer/views/`（纯 Streamlit 视图渲染）按「前端 / 数据流 / 寄存器分配 / 后端诊断 / 总览」对称拆分，既支持脱离 Streamlit 独立单测，也便于团队按编译阶段并行协作与答辩讲解。
- **渐进式故障保留**：当代码存在语法错误时仍可查看已生成的词法 Token 流；存在语义或运行时除零错误时仍可完整审阅 AST、符号表或已生成的目标汇编。

---

## 编译流水线全景架构

```mermaid
flowchart TB
    subgraph Entry["接入与表现层（零编译逻辑复制）"]
        CLI["CLI 命令行<br/>minic / minic_compiler.py"]
        UI["Streamlit 可视化工作台<br/>visualizer/"]
        TEST["自动化测试与归档脚本<br/>tests/ & scripts/"]
    end

    subgraph Bus["应用编排层（src/pipeline/）"]
        RUNNER["PipelineRunner<br/>统一调度 · 状态快照 · 失败隔离保留 · 产物导出"]
    end

    subgraph Frontend["编译器前端"]
        LEX["1. 词法分析器 Lexer<br/>最长匹配 · 行列追踪 · 注释剥离"]
        PAR["2. 语法分析器 Parser<br/>手写递归下降 · 优先级分层 · AST 构建"]
        SEM["3. 独立语义分析器 Semantic<br/>词法作用域树 · 类型系统 · 确定性初始化检查"]
    end

    subgraph Midend["中间表示与数据流优化（优化部分由 -O 开启）"]
        IR["4. 中间代码生成 IRGenerator<br/>7 类标准三地址码 TAC · 短路求值控制流 · 临时量展平"]
        PEEP1["代数化简与强度削弱<br/>PeepholeOptimizer"]
        CFG["基本块划分与控制流图<br/>ControlFlowGraph (PO / RPO)"]
        RD["前向到达定义不动点迭代<br/>gen/kill · 链式常量传播与折叠"]
        LV["后向活跃变量不动点迭代<br/>use/def · 保守死代码消除闭环"]
        REG["干扰图构造与图着色分配<br/>Kempe 启发式变量→虚拟寄存器映射"]
    end

    subgraph Backend["编译器后端与运行时"]
        CG["5. 目标代码生成 CodeGenerator<br/>寄存器式汇编指令选择 · 后端窥孔清理"]
        VM["6. 虚拟机执行引擎 VirtualMachine<br/>PC 取指译码 · 执行步数统计 · 除零与死循环保护"]
    end

    CLI & UI & TEST --> RUNNER
    RUNNER --> LEX --> PAR --> SEM --> IR
    IR -->|"优化关闭"| CG
    IR -->|"优化开启 (-O)"| PEEP1 --> CFG --> RD --> LV --> REG --> CG
    CG --> VM
```

| 架构分层 | 所在路径 | 核心职责 | 严格禁止事项 |
| :--- | :--- | :--- | :--- |
| **公共契约层** | `src/common/`, `src/diagnostic.py` | 定义 Token、AST、作用域符号、TAC、算术截断规则与统一源码指针诊断格式 | 依赖具体上层流程或 UI 框架 |
| **领域编译层** | `src/lexer` ~ `src/vm` | 纯粹的数据结构转换、静态检查、数据流不动点迭代、目标指令生成与解释执行 | 直接打印终端输出、写磁盘文件、原地篡改输入快照 |
| **流水线编排层** | `src/pipeline/` | 串联七大阶段、捕获异常并封装 `PipelineResult`、序列化标准验收归档 | 导入 `streamlit` 或耦合命令行 `sys.exit` |
| **交互表现层** | `src/cli.py`, `visualizer/adapters/`, `visualizer/views/` | CLI 解析参数并设置退出码；`adapters/` 纯 Python 提取各阶段只读展示模型；`views/` 与 `workbench.py` 仅负责 Streamlit 布局与渲染 | `adapters/` 导入 `streamlit`、`views/` 直接操作编译器内部结构、或在 UI 中复制编译逻辑 |

---

## 核心模块职责与语言规范

### 编译流水线模块一览

| 阶段模块 | 核心类 / 入口 | 输入 → 输出 | 关键算法与工程设计 |
| :--- | :--- | :--- | :--- |
| **词法分析** | `Lexer` | 源码字符串 → `list[Token]` | 最长前缀匹配双字符运算符（`==`, `!=`, `<=`, `>=`, `&&`, `\|\|`），支持 `//` 与 `/* ... */` 注释，精确维护行列号 |
| **语法分析** | `Parser`, `ASTPrinter` | `list[Token]` → `Program` AST | 纯手写递归下降；严格编码 `\|\|` → `&&` → `==/!=` → `</<=/>/>=` → `+/-` → `*//` → 一元 `!/ -` → 括号优先级；支持文本树、JSON 与 Graphviz DOT 导出 |
| **语义分析** | `SemanticAnalyzer` | AST → 类型修饰 AST + `SymbolTable` | 独立遍历 AST；树形词法作用域支持内层变量遮蔽（生成唯一 `$scope` 存储名）；严格校验 `int`/`bool` 类型相容与跨分支确定性初始化 |
| **中间代码** | `IRGenerator` | 已检查 AST → `TACProgram` | 展平复合表达式为 `$t0, $t1...` 临时量与 `L0, L1...` 标号；`&&`/`\|\|` 采用 `Cjmp + Label` 实现标准短路求值；严格输出课程规定的 7 类三地址码及 `print` 扩展指令 |
| **控制流图** | `ControlFlowGraph` | `TACProgram` → 基本块有向图 | 按首指令（Leader）三原则切分 `BasicBlock`，维护前驱/后继边，提供后序（PO）与逆后序（RPO）遍历序列 |
| **数据流优化** | `Optimizer` | 原始 TAC → 优化 TAC + `reg_map` | 窥孔代数化简 → 前向 RPO 到达定义不动点迭代（链式常量传播折叠） → 后向 PO 活跃变量不动点迭代（保留除零异常的闭环死代码消除） → 干扰图 Kempe 图着色寄存器分配 |
| **目标代码** | `CodeGenerator` | TAC + `reg_map` → `TargetProgram` | 生成类 RISC 寄存器式目标指令（`LOADI`, `MOV`, `ADD`~`DIV`, `CMP_*`, `JMP`, `CJMP`, `PRINT`, `HALT`），内置冗余传送与无效跳转清理 |
| **虚拟机** | `VirtualMachine` | `TargetProgram` → `ExecutionResult` | 标号预解析 + `PC` 步驱动执行；与常量折叠共用向零截断整数除法 `trunc_div`；内置除零拦截与最大执行步数防死循环保护 |

### MiniC 语言语义速查

- **数据类型与常量**：支持 `int`（任意精度十进制整数）与 `bool`（`true` / `false`，输出时映射为 `1` / `0`），严禁隐式类型转换。
- **控制流与作用域**：支持 `{ ... }` 嵌套词法作用域、`if-else` 分支、`while` 循环及 `print(expr);` 输出原语。
- **确定性初始化规则**：变量读取前必须在**所有可达控制流路径**上已完成赋值（`if-else` 取可达出口已初始化集合的交集；`while` 循环体不假定至少执行一次）。
- **逻辑短路求值**：`&&` 与 `||` 在中间代码阶段翻译为显式条件跳转控制流，左操作数已能决定布尔结果时严格跳过右操作数求值（如 `(x != 0) && (10 / x > 1)` 在关闭优化与开启 `-O` 的情况下均安全返回 `false` 而不会触发除零）。
- **整数除法语义**：编译期常量折叠与运行期 VM 统一调用 `src/common/arithmetic.py` 中的 `trunc_div`，严格执行与 C 语言一致的**向零截断**（例如 `-7 / 2 == -3`），并拦截除零异常。

---

## 仓库目录结构

```text
minic-compiler/
├── pyproject.toml                    # PEP 621 标准包配置、minic 命令入口及 Ruff/Mypy 规则
├── Makefile                          # 标准化工程命令面板（install/check/test/ui/docker-up 等）
├── minic_compiler.py                 # 兼容传统脚本调用与 MiniCCompiler 导入的薄入口
├── setup.bat                         # Windows 环境配置
├── start.bat                         # Windows Web 工作台启动入口
├── test.bat                          # Windows 自动化测试入口
├── export.bat                        # Windows 验收产物导出入口
├── run_tests.py                      # 跨工作目录自动发现并运行全量测试套件
├── requirements.txt                  # 核心运行层依赖说明（纯 Python 标准库，零第三方依赖）
├── requirements-ui.txt               # 可视化工作台依赖（继承核心层 + Streamlit）
├── requirements-dev.txt              # 开发与 CI 门禁依赖（继承 UI 层 + Ruff + Mypy）
├── Dockerfile                        # 基于分层缓存与最小上下文的容器镜像构建文件
├── docker-compose.yml                # 容器编排、只读案例挂载与健康检查配置
├── .github/workflows/checks.yml      # GitHub Actions 多版本（3.10/3.12/3.14）CI 流水线
├── docs/                             # 工程技术文档与验收答辩指南
│   ├── acceptance_defense_guide.md   # 课程设计验收与答辩演示指南
│   ├── architecture.md               # 系统分层架构、状态模型、静态语义与数据流优化契约
│   ├── development.md                # 模块扩展落点、依赖管理、代码规范与测试扩充指南
│   ├── docker_deployment.md          # Docker 容器化部署、健康检查与运维手册
│   ├── grammar.md                    # MiniC 语言文法与语义规范
│   ├── acceptance_report.md          # 项目验收记录
│   ├── CHANGELOG.md                  # 项目修改记录
│   └── plans/                        # 课程前期规划书与高分实施方案归档
├── src/                              # 核心编译器与应用编排层（零第三方依赖）
│   ├── cli.py                        # CLI 参数解析、分阶段格式化输出与退出码控制
│   ├── diagnostic.py                 # Rust 风格行列定位与源码指针诊断器
│   ├── common/                       # Token、AST、符号表、TAC、向零截断除法与异常层次
│   ├── lexer/                        # 手写确定性有限自动机（DFA）词法分析器
│   ├── parser/                       # 递归下降语法分析器与 AST 文本/JSON/DOT 导出器
│   ├── semantic/                     # 独立语义分析器（嵌套作用域、类型推导、确定性初始化）
│   ├── ir/                           # AST → 7 类标准三地址码（TAC）生成器
│   ├── optimizer/                    # CFG、到达定义、活跃变量、窥孔优化与图着色寄存器分配
│   ├── codegen/                      # TAC → 寄存器式目标汇编代码生成器
│   ├── vm/                           # 目标汇编虚拟机执行引擎
│   └── pipeline/                     # PipelineRunner 统一调度器与验收产物导出器
├── visualizer/                       # Streamlit 交互式全流程可视化工作台（适配层与视图层严格解耦）
│   ├── app.py                        # Web 应用启动入口
│   ├── workbench.py                  # 侧边栏控制台、顶部全景总览与 7 大标签页主布局
│   ├── components.py                 # 顶部铭牌、7 阶段通关条、6 项 KPI 仪表盘、寄存器图例与安全终端
│   ├── cases.py                      # 动态加载 tests/cases.json 与正反例源码库
│   ├── inspector.py                  # 数据适配层兼容门面（统一转发 visualizer.adapters）
│   ├── styles.css                    # 界面主题、布局层级与等宽终端样式
│   ├── adapters/                     # 数据适配层（纯 Python 只读提取，零 Streamlit 依赖）
│   │   ├── common.py                 # 集合格式化、AST 节点/树深统计与基线 CFG/汇编提取
│   │   ├── dashboard.py              # 顶部 7 阶段状态卡与 6 大核心 KPI 指标适配
│   │   ├── frontend.py               # 词法流、AST 多维表示与静态作用域符号表适配
│   │   ├── dataflow.py               # CFG 拓扑对照、前向到达定义与后向活跃变量/DCE 适配
│   │   ├── regalloc.py               # 变量干扰图、Kempe 图着色映射与各 Pass 贡献统计适配
│   │   └── backend.py                # TAC/ASM 对照、虚拟机运行快照与全阶段诊断审计适配
│   └── views/                        # 视图渲染层（纯 Streamlit UI，与编译阶段一一对应）
│       ├── _shared.py                # 共享紧凑标题条渲染辅助
│       ├── frontend.py               # Tab 1 词法流、Tab 2 语法树、Tab 3 符号表视图
│       ├── dataflow.py               # Tab 4 CFG 优化对照、到达定义与活跃变量/DCE 视图
│       ├── regalloc.py               # Tab 5 变量干扰图与 Kempe 图着色视图
│       └── backend.py                # Tab 6 目标码与 VM 沙盒、Tab 7 全阶段诊断视图
├── tests/                            # 单元测试、子进程集成测试与标准案例库
│   ├── cases.json                    # 正反例中文描述、预期标准输出与预期拦截阶段的唯一清单
│   ├── correct/*.mc                  # 12 个标准正确测试程序
│   ├── error/*.mc                    # 16 个覆盖词法/语法/语义/运行时的错误测试程序
│   └── test_*.py                     # 13 个测试模块（共 111 项单元测试与集成/架构守卫测试）
├── scripts/                          # 工程化辅助脚本
│   ├── check_comments.py             # 基于 tokenize 与 AST 的全仓中文注释与文档字符串门禁
│   └── export_examples.py            # 批量运行正例、核验标准输出并生成全套归档产物
├── reports/                          # 四份个人课程设计 Word 报告（已去除成员姓名）
└── submission_artifacts/             # 12 组正例自动生成的标准验收产物归档（case1 ~ case12）
```

> `.venv/` 为本地虚拟环境，不属于项目源代码；提交或分发项目时无需包含虚拟环境与 Python 缓存。课程任务书与课堂参考文档可用于对照查阅。

---

## 测试矩阵与标准案例库

测试套件由 `tests/cases.json` 统一驱动，`test_examples.py` 自动对全部正例分别在 **关闭优化** 与 **开启 `-O` 优化** 两种模式下交叉核验执行输出一致性，并严格校验全部反例的报错拦截阶段：

运行全部测试：

```bash
python run_tests.py
```

Windows 已完成环境配置时，也可以执行 `.\test.bat`。建议安装完整开发依赖后运行测试，以包含 Web 工作台相关测试。

### 正例测试集（`tests/correct/`，共 12 组）

| 案例文件 | 核心考察特性 | 预期输出 (`stdout`) |
| :--- | :--- | :--- |
| `01_var_and_expr.mc` | 变量声明、四则混合优先级与逻辑表达式 | `18` / `1` / `0` |
| `02_if_else_branch.mc` | 多层嵌套 `if-else` 条件分支选择 | `85` / `2` |
| `03_while_loop_sum.mc` | `while` 循环控制流与 `1..10` 累加求和 | `10` / `55` |
| `04_algorithm_fibonacci.mc` | 迭代法求解斐波那契数列前 7 项 | `0, 1, 1, 2, 3, 5, 8` |
| `05_optimization_benchmark.mc` | 到达定义常量传播折叠、死代码消除与图着色寄存器压缩 | `50` / `10` |
| `06_scope_shadowing.mc` | 多层 `{}` 词法作用域嵌套与同名变量遮蔽隔离 | `5` / `10` |
| `07_boolean_unary.mc` | 布尔复合逻辑与一元负号/逻辑非运算 | `1` / `-1` |
| `08_nested_control.mc` | `while` 内嵌 `if-else` 复杂控制流图构建 | `14` / `4` |
| `09_division_edges.mc` | 负数整数除法向零截断语义一致性校验 | `-3` / `-3` / `-2` |
| `10_constant_chain.mc` | 跨语句多级链式常量传播与折叠 | `12` / `1` |
| `11_comparison_boundaries.mc` | 六类关系运算符相等与临界值判定 | `3` |
| `12_short_circuit.mc` | `&&` / `\|\|` 短路求值：左操作数已定结果时跳过右侧除法 | `0` / `1` / `3` |

### 反例诊断测试集（`tests/error/`，共 16 组）

| 拦截阶段 | 覆盖案例文件与错误类型 |
| :--- | :--- |
| **Lexical（词法阶段，4 组）** | `err_01_illegal_char.mc`（非法字符 `@`）、`err_05_unterminated_comment.mc`（多行注释未闭合）、`err_06_malformed_numeric.mc`（非法数字串 `123abc`）、`err_15_illegal_ampersand.mc`（非法单字符 `&`） |
| **Syntax（语法阶段，3 组）** | `err_02_syntax_missing_semi.mc`（语句缺少分号）、`err_07_missing_paren.mc`（条件缺少右圆括号）、`err_08_missing_brace.mc`（代码块缺少右花括号） |
| **Semantic（语义阶段，8 组）** | `err_03_type_mismatch.mc`（二元运算类型冲突）、`err_04_undeclared_var.mc`（赋值未声明变量）、`err_09_redeclaration.mc`（同作用域重复声明）、`err_10_invalid_condition.mc`（非 `bool` 条件表达式）、`err_11_declaration_type_mismatch.mc`（声明初始化类型不匹配）、`err_12_undeclared_expression.mc`（表达式引用未声明变量）、`err_13_invalid_unary_operand.mc`（一元逻辑非操作数类型错误）、`err_16_uninitialized_var.mc`（读取未确定初始化变量） |
| **Runtime（运行阶段，1 组）** | `err_14_runtime_div_zero.mc`（保守保留除零指令并在 VM 运行期精准捕获除零错误） |

---

## 标准验收产物导出

在项目根目录执行：

```bash
python scripts/export_examples.py
```

Windows 已完成环境配置时，也可执行 `.\export.bat`；安装 Make 的环境可执行 `make artifacts`。

脚本校验全部正例，并将验收产物生成至 `submission_artifacts/case1 ~ case12`。主要文件如下：

| 文件后缀 | 产物说明 |
| :--- | :--- |
| `.mc` | 案例源程序 |
| `.semantic.txt` | 语义检查结果 |
| `.token` | 词法分析 Token 序列（含行列号、类别与字面值） |
| `.ast.txt` / `.ast.json` / `.ast.dot` | 抽象语法树的缩进文本树、结构化 JSON 与 Graphviz DOT 图源码 |
| `.symbols.txt` | 词法作用域符号表（作用域编号、符号名、内部存储名、类型、初始化状态） |
| `.tac` | 未经任何原地修改的原始三地址码序列 |
| `.opt.tac` | 经数据流优化与死代码消除后的精简三地址码序列 |
| `.cfg.dot` | 基本块控制流图（CFG）Graphviz DOT 源码 |
| `.asm` | 经图着色寄存器分配后的虚拟机目标汇编代码 |
| `.result.txt` | 虚拟机执行步数、停机状态、最终虚拟寄存器快照与标准输出 |

---

## 依赖分层与质量门禁

### 三层依赖结构

```text
requirements.txt          # 第 1 层：核心编译器运行依赖（纯标准库，0 第三方包）
  └── requirements-ui.txt   # 第 2 层：Web 工作台运行依赖（streamlit==1.58.0）
        └── requirements-dev.txt  # 第 3 层：开发与 CI 质量门禁依赖（ruff==0.15.1, mypy==1.20.2）
```

### 提交前自动化检查

```bash
make check
```

也可以不使用 Make，依次执行：

```bash
python -m ruff check .
python -m ruff format --check .
python -m mypy
python scripts/check_comments.py
python run_tests.py
python scripts/export_examples.py --output-dir minic-artifacts
```

---

## 文档导航

- **[MiniC 文法与语言规范](docs/grammar.md)**：词法、语法与语义规则。
- **[项目验收记录](docs/acceptance_report.md)**：任务书要求对应情况及项目验证记录。
- **[修改记录](docs/CHANGELOG.md)**：项目问题修复与改进记录。
- **[个人课程设计报告](reports/)**：四份 Word 报告，已去除成员姓名，以成员 A～D 标注；正式提交时由本人填写姓名、学号并签字。
- **[课程设计验收与答辩指南](docs/acceptance_defense_guide.md)**：含 5 分钟演示脚本、现场改代码触发四类报错指南、课堂数据流不动点与图着色演示话术、常见答辩问题与参考回答。
- **[系统架构与语义约定](docs/architecture.md)**：模块单向依赖图、流水线状态机、静态语义细节、数据流传递方程与寄存器分配边界说明。
- **[开发、测试与工程维护指南](docs/development.md)**：功能扩展代码落点、包管理规范、新增测试案例流程与 Git 协作准则。
- **[Docker 容器化部署与运维指南](docs/docker_deployment.md)**：最小构建上下文说明、容器编排、健康检查与服务端运维命令。
- **[标准验收归档说明](submission_artifacts/README.md)**：`submission_artifacts/` 目录组织与自动再生说明。
- **前期工程规划归档**：[分层实施与智能协同路线](docs/plans/MiniC_工程计划书_分层实施与智能协同路线.md) ｜ [全景指导与高分突围方案](docs/plans/MiniC_编译原理课程设计_全景指导与高分突围方案.md)。
