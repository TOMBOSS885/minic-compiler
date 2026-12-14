> **状态：superseded（历史规划文档）**。实现口径以 `docs/architecture.md` 与代码为准：寄存器分配为不限量虚拟寄存器图着色演示，无物理寄存器、无 spill。

# MiniC 编译器工程计划书：分层实施与智能体协同路线

## 一、项目定位与目标
本计划书旨在将《编译原理课程设计任务书》与课堂精讲的《数据流分析方法及语句 in/out 计算》深度融合，以工程化、高质量、高分导向为原则，采用**分层递进（Layered Development）**与**智能体协同（Agent Collaboration）**模式推进。

每个阶段完成后，均执行自动化测试并进行**原子化 Git 提交**，确保版本轨迹清晰、每步成果可审计、可回滚、可独立演示。

---

## 二、分层开发架构蓝图

```
┌────────────────────────────────────────────────────────────────────────┐
│ Layer 3: 现代化交付与展示 (Modern Delivery & Visualization)            │
│   - 彩色源码级诊断报告 (Rust-style Diagnostics)                         │
│   - Web/CLI 交互式全流程工作台 (Interactive Compiler Explorer)           │
│   - 任务书要求的全套测试用例产物生成与归档                                │
└───────────────────────────────────┬────────────────────────────────────┘
                                    │
┌───────────────────────────────────▼────────────────────────────────────┐
│ Layer 2: 进阶高分与强化模块 (Advanced Dataflow Optimization & VM Alloc) │
│   - 基本块划分与控制流图 (CFG) 构造及 DOT/Mermaid 可视化               │
│   - 前向到达定义分析 (Reaching Defs) + 不动点迭代 + 常量折叠与传播      │
│   - 后向活跃变量分析 (Live Variables) + 不动点迭代 + 死代码消除        │
│   - 冲突/干扰图 (Interference Graph) 构造与 Kempe 图着色寄存器分配      │
│   - 实用语言增强：内置 print 打印原语，支持斐波那契/GCD等算法直观验证    │
└───────────────────────────────────┬────────────────────────────────────┘
                                    │
┌───────────────────────────────────▼────────────────────────────────────┐
│ Layer 1: 核心基础流水线 (Core Baseline Pipeline - 100%硬性达标)        │
│   - 模块 1: DFA 词法分析器 (Token 流、行列号精确定位、非法字符拦截)      │
│   - 模块 2: 递归下降语法分析器 (AST 构造、语法纠错、JSON/文本树导出)     │
│   - 模块 3: 独立层级语义分析器 (作用域树、类型相容检查、作用域冲突检测) │
│   - 模块 4: 中间代码生成器 (7类标准三地址码 TAC、临时变量与跳转标号)    │
│   - 模块 5: 目标代码生成器与虚拟机 (Target Code Gen & VM 执行引擎)     │
└───────────────────────────────────┬────────────────────────────────────┘
                                    │
┌───────────────────────────────────▼────────────────────────────────────┐
│ Layer 0: 基础设施与契约定义 (Foundation & Contract)                     │
│   - 目录规范、通用接口抽象、公共数据结构、CLI 控制总线                 │
└────────────────────────────────────────────────────────────────────────┘
```

---

## 三、分层实施里程碑与 Git 提交规划

| 阶段 | 步骤标识 | 任务内容与技术指标 | 验证方式 | 对应 Git Commit |
| :--- | :--- | :--- | :--- | :--- |
| **Layer 0** | **Step 0.1** | 搭建工程目录结构、定义核心数据模型（Token、ASTNode、Symbol、TAC、TargetInstr）及 CLI 入口框架 | 执行基石自检脚本 | `chore(core): initialize project structure and interface contracts` |
| **Layer 1** | **Step 1.1** | **词法分析器 (Lexer)**：实现关键字、标识符、整数、布尔、运算符及界符解析，附带行列号和非法字符拦截 | 运行词法单元测试集 | `feat(lexer): implement DFA lexer with line/col tracking` |
| | **Step 1.2** | **语法分析器 (Parser)**：手写递归下降，生成结构清晰的 AST，支持括号嵌套、运算优先级、if/while 构造，支持文本树/JSON 导出 | 运行语法测试并打印 AST 树 | `feat(parser): implement recursive descent parser and AST generation` |
| | **Step 1.3** | **语义分析器 (Semantic)**：实现作用域树（Scope Tree）、符号表、类型匹配推导（int/bool），检测未声明/重声明/类型冲突 | 运行语义正反向测试用例 | `feat(semantic): implement scope symbol table and static type checking` |
| | **Step 1.4** | **中间代码生成器 (IRGen)**：AST 遍历翻译为任务书规定的 7 类标准 TAC，规范化处理临时变量和跳转 Label | 打印生成的 `.tac` 序列 | `feat(ir): implement AST to 3-address code (TAC) generation` |
| | **Step 1.5** | **目标代码与虚拟机 (CodeGen & VM)**：设计目标指令集，完成 TAC 到目标代码的映射，实现虚拟机解释执行并输出结果 | 端到端跑通任务书 3 个基础测试例 | `feat(backend): implement target code generator and virtual machine engine` |
| **Layer 2** | **Step 2.1** | **CFG 控制流图构造**：实现 Leader 首指令划分基本块，构建前驱/后继边，支持导出 Graphviz `.dot` 与 Mermaid 格式 | 导出 CFG 并验证块间控制转移 | `feat(opt): implement basic block partitioning and CFG generation` |
| | **Step 2.2** | **到达定义分析与常量传播**：实现 $gen/kill$ 集合计算与前向不动点迭代，驱动常量折叠与常量传播优化 | 对比优化前后常数求值效果 | `feat(opt): implement reaching definitions analysis and constant propagation` |
| | **Step 2.3** | **活跃变量分析与死代码消除**：实现 $use/def$ 集合计算与后向不动点迭代，驱动无用变量赋值语句剔除（死代码消除） | 验证死代码被成功清除 | `feat(opt): implement live variable analysis and dead code elimination` |
| | **Step 2.4** | **干扰图与图着色寄存器分配**：基于变量生命周期构建干扰图，应用 Kempe 启发式 $K$-着色算法将虚拟变量映射为虚拟寄存器 | 打印寄存器压缩效果报告 | `feat(opt): implement interference graph and graph coloring register allocation` |
| | **Step 2.5** | **语言实用扩展 (Print 原语)**：引入 `print(expr)` 原语支持，使程序可直接在控制台输出斐波那契、累加等算法结果 | 运行阶乘与斐波那契算法验证 | `feat(lang): add print primitive and algorithm benchmark suite` |
| **Layer 3** | **Step 3.1** | **现代源码诊断系统**：美化错误输出，带彩色行号、源码上下文预览与下划线指示器 | 故意输入错误语法观察报错 | `feat(diagnostic): implement rust-style source code diagnostics` |
| | **Step 3.2** | **CLI 与交互式工作台**：实现完整的命令行选项（`--emit-ast`, `--emit-tac`, `--opt`, `--run`），并提供轻量交互展示 | 命令行全参数调用验证 | `feat(ui): implement multi-stage CLI compilation explorer` |
| | **Step 3.3** | **全套标准交付物自动化生成**：自动化脚本一键运行 3 个标准测试用例，全自动生成 `.token`, `.ast.json`, `.symbols`, `.tac`, `.opt.tac`, `.asm`, `.result` 归档 | 核验归档产物完整性 | `test(cases): generate full artifact suites for standard test cases` |

---

## 四、智能体协同实施机制

在本次项目创建中，我们将采用模块化流水线协同推进：
1. **架构主控（Parent Agent）**：负责全局设计契约把控、阶段整合、测试验证及原子化 Git 提交；
2. **前端工程师 Agent**：专注手写词法分析器、递归下降分析器与 AST 打印体系；
3. **语义与中间表示 Agent**：专注符号表、作用域管理与标准三地址码翻译；
4. **后端与运行时 Agent**：专注目标代码指令生成与虚拟机执行引擎；
5. **优化与算法 Agent**：专注数据流分析不动点迭代算法（到达定义、活跃变量、图着色寄存器分配）；
6. **质量与交付 Agent**：编写诊断报错系统、测试用例集以及归档交付物。

接下来，我们将严格遵照此工程计划书，按阶段自底向上坚实落地！
