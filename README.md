# MiniC 简化编译器 (MiniC Compiler)

> 本科《编译原理课程设计》项目  
> 包含基础 5 大模块、深度数据流分析优化引擎（到达定义、活跃变量、图着色寄存器分配）、轻量虚拟机执行引擎、现代诊断报错系统与 Streamlit Web 交互工作台。

---

## 快速导航
- [一、项目架构与流水线](#一项目架构与流水线)
- [二、环境要求与安装](#二环境要求与安装)
- [三、命令行使用指南](#三命令行使用指南)
- [四、运行测试套件](#四运行测试套件)
- [五、启动 Web 可视化工作台](#五启动-web-可视化工作台)
- [六、测试用例与提交成果](#六测试用例与提交成果)
- [七、模块设计与技术指标](#七模块设计与技术指标)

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

## 二、环境要求与安装

- **操作系统**：Linux / macOS / Windows
- **Python 版本**：Python 3.10+
- **可选依赖**：`streamlit`（用于 Web 可视化界面）

安装依赖（如需运行 Web 界面）：
```bash
pip install streamlit
```

---

## 三、命令行使用指南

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

## 四、运行测试套件

运行全套自动化单元测试与集成测试：
```bash
python run_tests.py
```

---

## 五、启动 Web 可视化工作台

启动类似 Compiler Explorer (Godbolt) 的多栏交互工作台：
```bash
streamlit run visualizer/app.py
```
在浏览器中可选择“正确案例”或“错误案例”，查看真正的图形化 AST 树、Token、符号表、CFG 控制流图、优化前后 TAC、目标代码和虚拟机输出。错误案例会保留已经完成的阶段，并在“阶段诊断”页显示失败阶段、错误类型、行列位置和源码指针。

---

## 六、测试用例与提交成果

项目在 `tests/` 目录下预置了全面的正例与反例：
- `tests/correct/01`～`05`：基础表达式、分支、循环、斐波那契和数据流优化。
- `tests/correct/06`～`11`：作用域遮蔽、一元运算、嵌套控制流、除法边界、链式常量传播和比较边界。
- `tests/error/err_01`～`04`：非法字符、缺少分号、类型不匹配和未声明变量。
- `tests/error/err_05`～`15`：未闭合注释、非法数字、括号/花括号缺失、重复声明、条件类型错误、未声明表达式、非法一元运算、运行时除零和非法运算符。

导出产物还包括可用 Graphviz 打开的 `.ast.dot` 语法树文件；全套提交归档成果统一保存在 `submission_artifacts/` 目录中。

---

## 七、开发者团队与分工说明
- **组长**：负责词法分析器 (Lexer)、递归下降语法分析器 (Parser) 与 AST 体系架构；
- **核心**：负责多层符号表 (SymbolTable)、类型检查 (Semantic) 与三地址码 (IRGen)；
- **攻坚**：负责目标指令集设计 (CodeGen)、虚拟机引擎 (VM) 与全套测试用例开发；
- **突破**：负责控制流图 (CFG)、到达定义分析、活跃变量分析、图着色寄存器分配与 Web 可视化界面。
