# MiniC 系统架构、静态语义与数据流优化契约

本文档定义 MiniC 编译器的分层模块边界、流水线状态机模型、静态与动态语言语义约定，以及数据流分析与图着色寄存器分配的核心算法契约。所有入口（CLI、Streamlit 工作台、自动化测试与归档脚本）均严格遵循本文档所述的不变量。

---

## 一、分层架构与单向依赖原则

项目遵循严格的**自顶向下单向依赖**架构：表现层依赖流水线编排层，编排层调度各独立编译阶段，各编译阶段仅通过 `src/common/` 中的纯数据结构通信。

```mermaid
flowchart TD
    subgraph Presentation["表现接入层（Presentation Layer）"]
        CLI["src/cli.py & minic_compiler.py"]
        WEB["visualizer/ (app, workbench, views, components)"]
        EXP["scripts/export_examples.py"]
    end

    subgraph Application["应用编排层（Application / Pipeline Layer）"]
        RUN["src/pipeline/runner.py (PipelineRunner)"]
        MOD["src/pipeline/models.py (PipelineResult / Stage)"]
        ART["src/pipeline/artifacts.py (export_artifacts)"]
        FAC["src/pipeline/compiler.py (MiniCCompiler 兼容门面)"]
    end

    subgraph Domain["领域编译层（Compiler Domain Layer）"]
        LEX["src/lexer/ (Lexer)"]
        PAR["src/parser/ (Parser, ASTPrinter)"]
        SEM["src/semantic/ (SemanticAnalyzer)"]
        IR["src/ir/ (IRGenerator)"]
        OPT["src/optimizer/ (CFG, ReachingDef, LiveVar, Peephole, RegAlloc, Optimizer)"]
        CG["src/codegen/ (CodeGenerator, TargetProgram)"]
        VM["src/vm/ (VirtualMachine)"]
    end

    subgraph Foundation["公共基础契约层（Foundation Layer）"]
        COM["src/common/ (Token, ASTNodes, SymbolTable, TAC, trunc_div, CompilerError)"]
        DIAG["src/diagnostic.py (DiagnosticReporter)"]
    end

    CLI & WEB & EXP --> RUN & ART & FAC & DIAG
    FAC --> RUN
    RUN --> MOD
    RUN --> LEX & PAR & SEM & IR & OPT & CG & VM
    ART --> MOD & PAR
    LEX & PAR & SEM & IR & OPT & CG & VM --> COM
    DIAG --> COM
```

### 核心架构不变量

1. **零 UI 反向污染**：`src/` 下任何模块严禁导入 `streamlit` 或任何前端渲染库；`ASTPrinter.to_dot()`、`ControlFlowGraph.to_dot()` 与 `InterferenceGraph.to_dot()` 仅产出纯文本 Graphviz DOT 字符串。
2. **零隐式 I/O 副作用**：`PipelineRunner.run()` 不读写磁盘文件、不向 `stdout`/`stderr` 打印内容、不调用 `sys.exit()`。所有控制台打印与退出码均收敛在 `src/cli.py`，所有文件落盘均收敛在 `src/pipeline/artifacts.py`。
3. **单一错误格式化源**：词法、语法、语义与虚拟机运行期异常统一由 `DiagnosticReporter` 渲染源码行列指针，避免命令行与 Web 端出现两套不一致的报错文本。

---

## 二、流水线状态模型与故障隔离边界

`src/pipeline/models.py` 通过 `Stage` 枚举定义固定的七阶段生命周期：
`词法分析 (LEXER)` → `语法分析 (PARSER)` → `语义分析 (SEMANTIC)` → `中间代码生成 (IR)` → `优化与控制流图 (OPTIMIZER)` → `目标代码生成 (CODEGEN)` → `虚拟机执行 (VM)`。

- **全新实例隔离**：每次调用 `PipelineRunner.run()` 或 `MiniCCompiler.compile()` 均构造全新的 `PipelineResult`，彻底杜绝上一次编译成功的残留产物污染后续失败编译。
- **渐进式快照保留**：当某一阶段抛出 `CompilerError`、`RuntimeError` 或 `TimeoutError` 时：
  - 当前阶段标记为 `StageStatus.FAILED`，异常与失败阶段记录至 `PipelineFailure`；
  - 后续未到达阶段保持 `StageStatus.PENDING`（产物字段维持 `None`）；
  - **前序已通过阶段的产物完整保留**（例如：语义报错时 `tokens` 与 `ast` 仍可正常可视化展示；运行时除零时 `tac_raw`、`cfg` 与 `target_prog` 仍可完整检视）。
- **空程序合法性**：产物是否存在统一使用 `is not None` 判定；空源码对应的空指令列表 `[]` 或空标准输出 `""` 均属于合法通过状态，绝不误判为未生成。

---

## 三、MiniC 静态语义与运行时契约

| 语义维度 | 规范定义与工程实现 |
| :--- | :--- |
| **类型系统** | 仅包含 `int` 与 `bool` 两种基本类型，无隐式类型转换（禁止 `int` 与 `bool` 混算或跨类型赋值）；`if` 与 `while` 条件表达式类型必须严格为 `bool`。 |
| **标识符与大小写** | 关键字严格区分大小写（`true`/`false` 为布尔字面量，而 `TRUE` 视为普通用户标识符）；源码标识符仅允许字母、数字与下划线，因此绝不会与编译器内部生成的 `$t0`、`$scope1_x` 发生命名冲突。 |
| **词法作用域与变量遮蔽** | `SymbolTable` 维护树形词法作用域链。同一花括号作用域内禁止重复声明同名变量；内层代码块允许声明同名变量遮蔽（Shadow）外层变量。`SemanticAnalyzer` 在 AST 节点上直接绑定具体的 `Symbol` 对象，内层遮蔽变量自动分配如 `$scope2_x` 的唯一 `storage_name`，后端无需二次猜测作用域。 |
| **确定性初始化分析** | 变量被读取前必须在所有静态可达路径上完成初始化：<br>1. `int x;` 声明但未赋初值时处于未初始化状态；<br>2. `if (cond) { ... } else { ... }` 执行完毕后，外层变量的初始化状态取 `then` 分支与 `else` 分支结果的**交集**（条件未知且无 else 时还需考虑空路径，恒真分支可确定初始化）；<br>3. `while (cond) { ... }` 因循环体可能执行 0 次，循环体内的赋值不会使外层未初始化变量在循环后自动变为已初始化。 |
| **整数与除法语义** | 整数采用 Python 任意精度整数表示，无 32 位溢出未定义行为；整数除法在编译期常量折叠（`ReachingDefinitionsAnalyzer`）与运行期虚拟机（`VirtualMachine`）中统一调用 `src/common/arithmetic.py::trunc_div`，严格执行**向零截断**（如 `-7 / 2 = -3`，而非向下取整的 `-4`）。 |
| **逻辑求值语义** | `&&` 与 `\|\|` 通过条件跳转实现短路。左操作数已决定结果时跳过右侧求值，两个操作数仍须通过静态类型检查。TAC 与 VM 用整数 `1` 和 `0` 表示真假。 |

---

## 四、数据流分析、优化流水线与寄存器分配契约

当启用优化模式（`-O` / `optimize=True`）时，`Optimizer.optimize()` 首先对输入 `TACProgram` 创建隔离副本（确保 `tac_raw` 绝不被原地篡改），随后按以下五步顺序执行中端优化与寄存器分配：

### 1. 局部窥孔优化（`PeepholeOptimizer`）
- **代数恒等式化简**：消除 `x + 0`、`0 + x`、`x - 0`、`x * 1`、`1 * x`、`x / 1` 等冗余计算，以及 `x * 0` → `0`。
- **强度削弱（Strength Reduction）**：将乘法指令 `x * 2` 或 `2 * x` 转化为开销更低的加法 `x + x`。

### 2. 控制流图构建（`ControlFlowGraph`）
- **首指令（Leader）切分三原则**：
  1. TAC 序列的第 1 条指令是首指令；
  2. 任何跳转指令（`Jmp` / `Cjmp`）的目标 `Label` 指令是首指令；
  3. 紧跟在 `Jmp` 或 `Cjmp` 之后的下一条指令是首指令。
- 构造基本块间的前驱（`predecessors`）与后继（`successors`）有向边，并提供深度优先**后序（Post-Order, PO）**与**逆后序（Reverse Post-Order, RPO）**遍历，加速数据流迭代收敛。

### 3. 前向到达定义分析与链式常量传播（`ReachingDefinitionsAnalyzer`）
- **定义点编码**：为程序中每条定值指令分配唯一编号 $d_i: v = \text{expr}$，绝不在 `TACInstruction` 上挂载隐式动态属性，保持指令模型纯净。
- **基本块局部集合**：计算每个基本块生成的定值集 $gen[B]$ 与被同变量定值覆盖的杀死集 $kill[B]$。
- **前向传递方程（按 RPO 顺序迭代至不动点）**：
  $$IN[B] = \bigcup_{P \in pred(B)} OUT[P], \qquad OUT[B] = gen[B] \cup (IN[B] \setminus kill[B])$$
- **链式常量传播与常量折叠**：遍历块内指令维护当前到达定义集；若某使用变量 $v$ 在当前程序点的所有可达定义均赋予同一个常量 $C$，则将其替换为字面量 $C$；若二元/一元运算的操作数全部折叠为常量（且非除零运算），则立即折叠为常量赋值并同步更新定义点常量值，从而在单趟扫描内完成块内链式传播。

### 4. 后向活跃变量分析与保守死代码消除闭环（`LiveVariableAnalyzer`）
- $use[B]$ 收集进入块后、首次定义之前读到的变量。$def[B]$ 收集首次读取之前写入的变量。块级两集合互斥，单条语句的读写集合则可以重叠。
- **后向传递方程（按 PO 顺序从后向前迭代至不动点）**：
  $$OUT[B] = \bigcup_{S \in succ(B)} IN[S], \qquad IN[B] = use[B] \cup (OUT[B] \setminus def[B])$$
- **语句级活性回推与异常安全 DCE**：从每个基本块末尾的 $OUT[B]$ 逆序回推每条指令的 $OUT[s]$ 与 $IN[s]$。当定值指令满足 $def(s) \notin OUT[s]$ **且** `not s.may_trap()` 时，判定为无副作用死代码并予以剔除。
  - **关键安全边界**：未折叠的整数除法（如 `int x = 1 / 0;`）由于 `may_trap() == True`，即使 `x` 未在后续读取也绝不被 DCE 误删，确保优化前后的运行时异常语义 100% 等价。
  - **级联消除闭环**：删除下游死赋值（如 `dead_y = $t2`）后，其上游临时量定义（`$t2 = dead_x * 2`、`dead_x = 999`）会暴露为新的死代码；优化器循环重建 CFG 并迭代执行 DCE 直至指令数收敛，随后再执行一次局部窥孔清理。

### 5. 干扰图构造与确定性图着色寄存器分配（`InterferenceGraph` & `GraphColoringAllocator`）
- **干扰图构造**：
  - 将所有出现过的用户变量与临时变量均注册为图节点（含无冲突边的孤立变量，确保 100% 映射为虚拟寄存器 `R0..Rk`）；
  - 同一程序点同时活跃的变量对，以及定值变量 `defined` 与该指令 $OUT[s]$ 中其余活跃变量之间连接无向冲突边。
- **Kempe 启发式图着色**：
  - **化简阶段（Simplify）**：按节点名称字典序确定性选取当前度数 $< K$（图稠密时回退选取最小度数）的节点压入消去栈；
  - **着色阶段（Select）**：依次弹栈，为每个变量分配与已着色邻居互不冲突的最小编号虚拟寄存器 `R0, R1, ...`。全流程遍历顺序严格排序，保证跨平台、跨 Python 哈希种子的汇编产物完全确定。

### 6. 数据流可观测性契约
为支撑可视化工作台展示与课程答辩推导，`OptimizationReport` 与 `PipelineResult` 在保留原有核心统计属性（`raw_count`、`opt_count`、`num_vars`、`num_regs` 与 `summary()`）100% 向后兼容的基础上，以带默认值的可选字段暴露结构化追踪快照：
- **`OptimizationReport` 扩展追踪字段**：`reaching_trace`（定义点表、基本块 `gen/kill` 与 RPO 每轮 `IN/OUT` 快照）、`liveness_trace`（基本块 `uses/defs`、PO 每轮 `IN/OUT` 快照与 DCE 剔除指令明细）、`reg_alloc_trace` / `interference_dot`（Kempe 化简栈、冲突边与带寄存器配色的干扰图 DOT）及分阶段 `pass_stats`。
- **`PipelineResult` 基线对照字段**：保留 `cfg_raw`、`target_prog_raw` 与安全沙箱执行的未优化基线步数 `raw_vm_cycles`，供可视化端直观对比优化前后的控制流、指令规模与虚拟机执行步数缩减率。

### 7. 按轮次推演

`ReachingDefTrace.blocks` 保存局部化简后、首次常量传播前的控制流图。`LivenessTrace.blocks` 保存常量传播后、首次死代码消除前的控制流图。每份快照独立记录边、指令、读写变量和相应定义编号。后续清理可能改变块号和边，例如案例 02 的后向分析包含 10 个块，最终优化结果只有 1 个块。关闭优化时，界面调用相同的核心分析器读取原始 CFG。

`src/optimizer/replay.py` 中的 `explain_step(trace, iteration, block_id)` 按以下规则还原指定基本块的计算。

1. 每轮按 RPO 或 PO 访问每个块一次。已访问的邻块提供本轮结果，尚未访问的邻块及自环提供上轮结果。第 1 轮没有上轮结果时使用初始空集。
2. 前向从本轮块入口出发，逐条删除同名的其他定义并生成本条定义。后向从本轮块出口出发，逆序扣除写入的变量并加入读取的变量。语句表按需计算，保留块内原始行号。
3. 当所有块的 `IN` 和 `OUT` 在整轮扫描中都不变时，达到不动点。一次活跃变量分析可以有多轮扫描。`elimination_batches` 仅记录实际删除了指令的批次，按发生顺序包含之后联合优化中产生的删除，块号以各批次的图为准。

---

## 五、界面渲染与终端转义安全契约

| 组件文件 | 职责边界 |
| :--- | :--- |
| `visualizer/app.py` | 启动脚本路径修正与 Streamlit 页面入口调用 |
| `visualizer/workbench.py` | 侧边栏案例/模式状态管理、`PipelineRunner` 调用与主视图编排 |
| `visualizer/adapters/` | 将编译器结果与优化快照转换为表格、图和推演数据 |
| `visualizer/views/` | 各编译阶段图表、数据流不动点迭代表格、着色干扰图与对比指标展示 |
| `visualizer/views/replay.py` | 按方向、轮次、基本块展示输入来源、局部集合、变化量及语句传递 |
| `visualizer/components.py` | HTML 转义安全的等宽彩色终端、阶段状态徽章与错误阻塞提示卡 |
| `visualizer/cases.py` | 读取 `tests/cases.json` 与 `.mc` 源码文件，零硬编码案例列表 |
| `visualizer/styles.css` | 全局视觉层级、卡片排版、表格对比度与终端字体样式 |

**安全渲染铁律**：任何包含用户源码或错误消息的 HTML 组件必须先执行 `html.escape()` 转义源码中的 `<`、`>`、`&` 等字符（如关系运算 `i < n` 与逻辑与 `a && b`），再包裹受控的样式标签，严禁将未转义源码直接拼接进 `unsafe_allow_html=True` 渲染块。

## 执行与优化约定

PipelineRunner 关闭优化时保留原始 TAC，跳过图着色和汇编窥孔。开启时保留相同基线，同时生成优化后的目标程序。静态计数包含 LABEL 和 HALT，动态 cycles 表示实际解释的指令步数，包含重复访问。每次运行默认预算为一百万步，两种模式可能在不同位置耗尽预算。预算不能证明程序一定不终止。

GraphColoringAllocator 默认使用不限数量的虚拟寄存器。max_registers 为正整数时限制颜色数量，启发式无法分配即报 ValueError，无溢出存储。导出的 .asm 由执行所用 TargetProgram.to_string 生成，虚拟机直接执行内存对象，没有独立汇编加载器。位置元数据随指令保留在内存中。
