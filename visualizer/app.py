"""
MiniC Interactive Compiler Playground (Streamlit Web Application).
Provides a full Godbolt-style interactive visualizer for the entire compilation pipeline.
"""

import streamlit as st
import os
import sys

# Ensure root directory is on sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from src.lexer.lexer import Lexer
from src.parser.parser import Parser
from src.parser.ast_printer import ASTPrinter
from src.semantic.analyzer import SemanticAnalyzer
from src.ir.ir_generator import IRGenerator
from src.optimizer.pass_manager import Optimizer
from src.optimizer.cfg import ControlFlowGraph
from src.optimizer.reg_allocator import InterferenceGraph
from src.codegen.code_generator import CodeGenerator
from src.vm.virtual_machine import VirtualMachine
from src.diagnostic import DiagnosticReporter
from src.common.errors import CompilerError

st.set_page_config(page_title="MiniC Compiler Explorer", layout="wide", page_icon="⚡")

st.title("⚡ MiniC 简化编译器：交互式全流程可视化工作台")
st.markdown(
    "*基于《编译原理课程设计》与课堂数据流分析算法（到达定义、活跃变量、图着色寄存器分配）构建*"
)

# Sidebar: Preset selector & Controls
st.sidebar.header("📁 示例测试用例")
presets = {
    "用例 1: 变量声明与算术/逻辑复合运算": """// Case 1: 变量声明与算术逻辑复合运算
int a = 12;
int b = 4;
int c = a + b * 2 - 8 / 4;
bool flag1 = (c > 15) && (b == 4);
bool flag2 = !flag1 || (a <= 10);

print(c);
print(flag1);
print(flag2);
""",
    "用例 2: 多分支嵌套 if-else 分支控制": """// Case 2: 条件分支评级
int score = 85;
int grade = 0; // 1: A, 2: B, 3: C, 4: D

if (score >= 90) {
    grade = 1;
} else {
    if (score >= 80) {
        grade = 2;
    } else {
        if (score >= 60) {
            grade = 3;
        } else {
            grade = 4;
        }
    }
}

print(score);
print(grade);
""",
    "用例 3: While 循环累加求和": """// Case 3: While 循环累加求和
int n = 10;
int sum = 0;
int i = 1;

while (i <= n) {
    sum = sum + i;
    i = i + 1;
}

print(n);
print(sum);
""",
    "用例 4 (拓展): 斐波那契数列生成": """// Case 4: 斐波那契数列算法
int count = 7;
int f0 = 0;
int f1 = 1;
int next = 0;
int k = 2;

print(f0);
print(f1);

while (k < count) {
    next = f0 + f1;
    print(next);
    f0 = f1;
    f1 = next;
    k = k + 1;
}
""",
    "用例 5 (进阶): 数据流优化与图着色分配": """// Case 5: 常量折叠、死代码消除与图着色测试
int const_a = 10;
int const_b = 20;
int folded = const_a + const_b * 2; // 常量传播并折叠为 50

int dead_x = 999;                   // 无用赋值：死代码！
int dead_y = dead_x * 2;            // 死代码消除！

int loop_sum = 0;
int idx = 0;
while (idx < 5) {
    loop_sum = loop_sum + idx;
    idx = idx + 1;
}

print(folded);
print(loop_sum);
"""
}

selected_preset = st.sidebar.selectbox("选择内置典范程序", list(presets.keys()))
enable_opt = st.sidebar.checkbox("开启进阶数据流分析与优化 (-O)", value=True)

# Main layout: Left Code Editor, Right Tabbed Outputs
col_editor, col_viewer = st.columns([1, 1.3])

with col_editor:
    st.subheader("📝 MiniC 源代码编辑器")
    source_code = st.text_area(
        "MiniC Source Code",
        value=presets[selected_preset],
        height=480,
        label_visibility="collapsed"
    )
    compile_btn = st.button("🚀 编译并运行 (Run Pipeline)", type="primary")

with col_viewer:
    st.subheader("🔍 流水线多阶段全景视窗")
    tab_token, tab_ast, tab_sym, tab_tac, tab_cfg, tab_asm, tab_vm = st.tabs([
        "1. Token流", "2. AST语法树", "3. 符号表",
        "4. 三地址码(TAC)", "5. 控制流图(CFG)", "6. 目标代码(ASM)", "7. 虚拟机执行"
    ])

    try:
        # Lexer
        tokens = Lexer(source_code).tokenize()
        with tab_token:
            token_rows = [{"Line": t.location.line, "Col": t.location.column, "Type": t.type.name, "Value": str(t.value)} for t in tokens]
            st.dataframe(token_rows, use_container_width=True, height=400)

        # Parser
        ast = Parser(tokens, source_code).parse()
        with tab_ast:
            st.code(ASTPrinter.to_text_tree(ast), language="text")
            with st.expander("查看 JSON 结构"):
                st.json(ast.to_dict())

        # Semantic
        symtab = SemanticAnalyzer().analyze(ast)
        with tab_sym:
            st.code(symtab.format_tabular(), language="text")

        # IR Gen
        tac_raw = IRGenerator().generate(ast)
        active_tac = tac_raw
        reg_map = None

        if enable_opt:
            opt = Optimizer()
            tac_opt, reg_map, opt_report = opt.optimize(tac_raw)
            active_tac = tac_opt

        with tab_tac:
            if enable_opt:
                col_tac1, col_tac2 = st.columns(2)
                with col_tac1:
                    st.caption("原始三地址码 (Raw TAC)")
                    st.code(tac_raw.to_string(), language="text")
                with col_tac2:
                    st.caption("优化后三地址码 (Optimized TAC)")
                    st.code(tac_opt.to_string(), language="text")
                st.success(opt_report.summary())
                st.info(f"**图着色寄存器分配表**：`{reg_map}`")
            else:
                st.code(tac_raw.to_string(), language="text")

        with tab_cfg:
            cfg = ControlFlowGraph.build(active_tac)
            st.caption("基本块控制流图 (CFG Graphviz)")
            st.graphviz_chart(cfg.to_dot())

        # CodeGen
        code_gen = CodeGenerator(reg_map=reg_map)
        target_prog = code_gen.generate(active_tac)
        with tab_asm:
            st.code(target_prog.to_string(), language="assembly")

        # Virtual Machine
        vm = VirtualMachine()
        vm_res = vm.run(target_prog)
        with tab_vm:
            st.markdown("### 🖥️ 控制台标准输出 (Stdout)")
            if vm_res.stdout.strip():
                st.code(vm_res.stdout, language="text")
            else:
                st.info("程序正常执行结束，无标准输出。")
            st.metric("执行时钟周期 (Cycles)", vm_res.cycles)
            st.json(vm_res.registers)

    except CompilerError as e:
        st.error(DiagnosticReporter.report(e, source_code, filename="playground.mc", use_color=False))
