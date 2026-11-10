# MiniC 简化编译器 (MiniC Compiler)

> 本科《编译原理课程设计》项目  
> 包含基础 5 大模块、深度数据流分析优化引擎（到达定义、活跃变量、图着色寄存器分配）、轻量虚拟机执行引擎、现代诊断报错系统与 Streamlit Web 交互工作台。

---

## 快速导航
- [一、项目架构与流水线](#一项目架构与流水线)
- [二、项目目录与文件职责](#二项目目录与文件职责)
- [三、环境要求与安装](#三环境要求与安装)
- [四、命令行使用指南](#四命令行使用指南)
- [五、运行测试套件](#五运行测试套件)
- [六、启动 Web 可视化工作台](#六启动-web-可视化工作台)
- [七、测试用例与提交成果](#七测试用例与提交成果)
- [八、开发者团队与分工说明](#八开发者团队与分工说明)

---

## 一、项目架构与流水线

```
MiniC 源代码
     │
     ▼  [1. 词法分析器 (Lexer)]
  Token 流 (行号/列号/类型)
     │
     ▼  [2. 语法分析器 (Parser)]
  抽象语法树 (AST)
     │
     ▼  [3. 语义分析器 (Semantic)]
  带类型属性 AST + 多层作用域符号表
     │
     ▼  [4. 中间代码生成器 (IRGen)]
  统一三地址码 (TAC)
     │
     ▼  [★ 数据流优化器 (Optimizer)]
     ├─► 基本块划分与 CFG 控制流图
     ├─► 前向到达定义分析 -> 常量折叠与常量传播
     ├─► 后向活跃变量分析 -> 死代码消除 (DCE)
     └─► 干扰图构建 -> Kempe 图着色寄存器分配
     │
     ▼  [5. 目标代码生成器 (CodeGen)]
  目标汇编指令 (Target ASM)
     │
     ▼  [6. 虚拟机执行引擎 (Virtual Machine)]
  控制台输出 (Stdout) 与寄存器状态
```

---

## 二、项目目录与文件职责

项目按“公共数据结构 → 前端分析 → 中间表示 → 优化 → 后端执行 → 测试与展示”组织。核心目录如下：

```text
编译原理课程设计/
├── minic_compiler.py                 # 命令行总入口，串联完整编译流水线
├── run_tests.py                       # 自动发现并运行 tests/ 下的测试
├── README.md                          # 项目说明、运行方法和文件职责
├── visualizer/
│   └── app.py                         # Streamlit 交互式编译器工作台
├── src/
│   ├── common/                        # 编译器各阶段共享的数据结构
│   │   ├── token.py                   # TokenType、Token、关键字表
│   │   ├── errors.py                  # 位置对象和词法/语法/语义错误层次
│   │   ├── ast_nodes.py               # AST 节点和访问者接口
│   │   ├── symbol.py                  # Symbol、Scope、SymbolTable
│   │   └── tac.py                     # 三地址码指令和 TAC 程序
│   ├── lexer/
│   │   └── lexer.py                   # 源码扫描、注释处理、Token 生成
│   ├── parser/
│   │   ├── parser.py                  # 递归下降语法分析器
│   │   └── ast_printer.py             # AST 文本树、JSON 和 Graphviz 树
│   ├── semantic/
│   │   └── analyzer.py                # 作用域、声明检查和类型检查
│   ├── ir/
│   │   └── ir_generator.py            # AST 到 TAC 的独立翻译器
│   ├── optimizer/
│   │   ├── cfg.py                     # 基本块划分和控制流图
│   │   ├── reaching_def.py            # 到达定义、常量传播和常量折叠
│   │   ├── live_variable.py           # 活跃变量分析和死代码消除
│   │   ├── peephole.py                # TAC/汇编局部优化
│   │   ├── reg_allocator.py           # 干扰图和图着色寄存器分配
│   │   └── pass_manager.py            # 按顺序编排全部优化 pass
│   ├── codegen/
│   │   ├── target_instr.py            # 目标指令和目标程序结构
│   │   └── code_generator.py           # TAC 到目标汇编的映射
│   ├── vm/
│   │   └── virtual_machine.py         # 目标指令字节码解码和解释执行
│   └── diagnostic.py                  # 带源码上下文的错误诊断输出
├── tests/
│   ├── correct/                       # 可成功编译并执行的 MiniC 案例
│   ├── error/                         # 预期在特定阶段失败的案例
│   ├── test_examples.py               # 批量验证所有案例及错误阶段
│   └── test_*.py                      # 各模块单元测试和集成测试
└── submission_artifacts/              # 导出的 Token、AST、TAC、ASM 和结果
```

### 根目录入口文件

| 文件 | 主要功能 | 常用入口 |
| --- | --- | --- |
| `minic_compiler.py` | 定义 `MiniCCompiler`，依次调用 Lexer、Parser、SemanticAnalyzer、IRGenerator、Optimizer、CodeGenerator 和 VirtualMachine；也负责导出提交产物。 | `python minic_compiler.py <file.mc> --all` |
| `run_tests.py` | 使用 `unittest` 自动发现 `tests/` 下的测试并统一运行。 | `python run_tests.py` |
| `visualizer/app.py` | 自动发现正确/错误案例，运行阶段流水线，在网页中展示每个阶段的结果和诊断。 | `streamlit run visualizer/app.py` |

### `src/common` 公共数据结构

| 文件 | 实现内容 | 被哪些阶段使用 |
| --- | --- | --- |
| `token.py` | 定义关键字、标识符、整数/布尔常量、运算符、界符和 EOF 等 `TokenType`，以及带行列号的 `Token`。 | Lexer、Parser、测试和 Token 展示 |
| `errors.py` | 定义 `SourceLocation`、`CompilerError`、`LexicalError`、`SyntaxError`、`SemanticError`。 | 所有需要报告错误的阶段 |
| `ast_nodes.py` | 定义 `Program`、声明、赋值、块、if、while、print、二元/一元表达式和字面量节点；节点支持 `to_dict()` 和 Visitor。 | Parser、Semantic、IR、AST 展示 |
| `symbol.py` | 实现作用域树和符号表；记录名称、类型、作用域、声明位置和初始化状态，并为嵌套作用域生成不会冲突的内部存储名。 | Semantic、IR、符号表展示 |
| `tac.py` | 定义 `ASSIGN_CONST`、`ASSIGN_VAR`、`BINARY`、`UNARY`、`CJMP`、`JMP`、`LABEL`、`PRINT` 等 TAC 指令，以及 def/use 查询接口。 | IR、CFG、数据流优化、CodeGen |

### 前端分析模块

| 文件 | 实现内容 | 输出 |
| --- | --- | --- |
| `src/lexer/lexer.py` | 从字符流扫描标识符、关键字、整数、运算符和界符；跳过单行/多行注释；维护行列号；拦截非法字符、非法数字串和未闭合注释。 | `List[Token]` |
| `src/parser/parser.py` | 手写递归下降分析器；按逻辑或、逻辑与、相等、关系、加减、乘除、一元和主表达式实现优先级；解析声明、赋值、块、if、while 和 print。 | `Program` AST |
| `src/parser/ast_printer.py` | 将 AST 输出为缩进文本树、格式化 JSON 和真正的 Graphviz 有向树；Graphviz 节点表示语法节点，边表示父子关系。 | `.ast.txt`、`.ast.json`、`.ast.dot` |
| `src/semantic/analyzer.py` | 基于 AST 独立完成声明先后、同作用域重复声明、变量查找、作用域切换、算术/关系/逻辑类型检查和条件类型检查。 | 类型标注 AST、`SymbolTable` |

### 中间表示、优化与后端模块

| 文件 | 实现内容 | 输出或作用 |
| --- | --- | --- |
| `src/ir/ir_generator.py` | 使用 Visitor 遍历语义分析后的 AST，为表达式生成临时变量，为 if/while 生成 Label、Cjmp 和 Jmp；变量使用语义阶段解析出的存储名。 | `TACProgram` |
| `src/optimizer/cfg.py` | 按 Leader 规则划分基本块，建立前驱/后继边，导出 DOT 和 Mermaid。 | CFG 图 |
| `src/optimizer/reaching_def.py` | 执行前向到达定义不动点分析；传播唯一常量、折叠常量表达式，并持续更新新发现的常量定义。 | 优化 TAC |
| `src/optimizer/live_variable.py` | 执行后向活跃变量不动点分析，计算语句级 in/out 集合，删除没有可观察用途的赋值。 | 删除死代码后的 TAC |
| `src/optimizer/peephole.py` | 进行 `x+0`、`x*1`、`x/1`、布尔恒等式、强度削弱、冗余跳转和汇编自移动消除。 | 局部优化 TAC/ASM |
| `src/optimizer/reg_allocator.py` | 根据活跃变量构造干扰图，使用确定性 Kempe 图着色将虚拟变量映射到 `R0`、`R1` 等物理寄存器。 | 寄存器映射表 |
| `src/optimizer/pass_manager.py` | 复制原始 TAC 后依次执行局部优化、常量传播、迭代式死代码消除、CFG 构造和寄存器分配，避免破坏原始 TAC。 | 优化报告、优化 TAC、寄存器表 |
| `src/codegen/target_instr.py` | 定义目标指令和目标程序的格式化输出。 | 目标汇编对象 |
| `src/codegen/code_generator.py` | 将 TAC 操作映射为 `LOADI`、`MOV`、`ADD`、`CMP_*`、`CJMP`、`JMP`、`PRINT` 等目标指令；未知操作会明确报错。 | `TargetProgram` |
| `src/vm/virtual_machine.py` | 预解析标签和寄存器，解码目标指令为整数操作码，执行算术、比较、逻辑、跳转和输出；检测未知指令、非法跳转、除零和无限循环。 | `ExecutionResult` |
| `src/diagnostic.py` | 将编译错误格式化为带阶段、文件名、行列号、源码行和指针的诊断信息。 | CLI/Web 错误展示 |

### 测试、案例和导出文件

| 路径 | 内容 |
| --- | --- |
| `tests/correct/*.mc` | 正确 MiniC 程序，覆盖表达式、布尔运算、嵌套作用域、if/else、while、算法和优化。 |
| `tests/error/*.mc` | 预期失败程序，每个案例聚焦一种词法、语法、语义或运行时问题。 |
| `tests/test_examples.py` | 批量读取所有 `.mc` 文件，验证正确案例输出、错误案例失败阶段和运行时错误。 |
| `tests/test_lexer.py`、`test_parser.py`、`test_semantic.py` | 前端模块的词法、语法和语义单元测试。 |
| `tests/test_ir.py`、`test_backend.py` | TAC、目标代码和虚拟机集成测试。 |
| `tests/test_optimizer.py`、`test_peephole.py` | CFG、到达定义、活跃变量、死代码消除、寄存器分配和局部优化测试。 |
| `submission_artifacts/case*/` | 按案例保存 `.token`、`.ast.txt`、`.ast.json`、`.ast.dot`、`.symbols.txt`、`.tac`、`.opt.tac`、`.cfg.dot`、`.asm` 和 `.result.txt`。 |

## 三、环境要求与安装

- **操作系统**：Linux / macOS / Windows
- **Python 版本**：Python 3.10+
- **可选依赖**：`streamlit`（用于 Web 可视化界面）

安装依赖（如需运行 Web 界面）：
```bash
pip install streamlit
```

---

## 四、命令行使用指南

### 1. 基础编译并执行
```bash
python minic_compiler.py tests/correct/01_var_and_expr.mc --run
```

### 2. 打印各阶段完整流水线结果
```bash
python minic_compiler.py tests/correct/03_while_loop_sum.mc --all
```

### 3. 开启进阶数据流优化与图着色寄存器分配 (`-O`)
```bash
python minic_compiler.py tests/correct/05_optimization_benchmark.mc -O --all
```

### 4. 一键导出全套提交产物 (Token, AST, 符号表, TAC, ASM, 结果)
```bash
python minic_compiler.py tests/correct/01_var_and_expr.mc --export-dir submission_artifacts/case1
```

---

## 五、运行测试套件

运行全套自动化单元测试与集成测试：
```bash
python run_tests.py
```

---

## 六、启动 Web 可视化工作台

启动类似 Compiler Explorer (Godbolt) 的多栏交互工作台：
```bash
streamlit run visualizer/app.py
```
在浏览器中可选择“正确案例”或“错误案例”，查看真正的图形化 AST 树、Token、符号表、CFG 控制流图、优化前后 TAC、目标代码和虚拟机输出。错误案例会保留已经完成的阶段，并在“阶段诊断”页显示失败阶段、错误类型、行列位置和源码指针。

页面顶部的阶段概览用绿色、红色和灰色区分通过、失败和未执行状态。符号表使用可排序的数据表，展示作用域、变量名、内部存储名、类型、初始化状态和声明位置。诊断输出使用深色终端面板，错误信息为红色、源码位置为青色、错误指针为粉红色；程序标准输出以绿色显示。界面兼容 Streamlit 的浅色和深色主题。

---

## 七、测试用例与提交成果

项目在 `tests/` 目录下预置了全面的正例与反例：
- `tests/correct/01`～`05`：基础表达式、分支、循环、斐波那契和数据流优化。
- `tests/correct/06`～`11`：作用域遮蔽、一元运算、嵌套控制流、除法边界、链式常量传播和比较边界。
- `tests/error/err_01`～`04`：非法字符、缺少分号、类型不匹配和未声明变量。
- `tests/error/err_05`～`16`：未闭合注释、非法数字、括号/花括号缺失、重复声明、条件类型错误、未声明表达式、非法一元运算、运行时除零、非法运算符和未初始化变量。

导出产物还包括可用 Graphviz 打开的 `.ast.dot` 语法树文件；全套提交归档成果统一保存在 `submission_artifacts/` 目录中。

---

## 八、开发者团队与分工说明
- **组长**：负责词法分析器 (Lexer)、递归下降语法分析器 (Parser) 与 AST 体系架构；
- **核心**：负责多层符号表 (SymbolTable)、类型检查 (Semantic) 与三地址码 (IRGen)；
- **攻坚**：负责目标指令集设计 (CodeGen)、虚拟机引擎 (VM) 与全套测试用例开发；
- **突破**：负责控制流图 (CFG)、到达定义分析、活跃变量分析、图着色寄存器分配与 Web 可视化界面。
