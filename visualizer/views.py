"""编译各阶段与课堂理论联动视图：词法、语法树、符号表、数据流不动点、干扰图及虚拟机沙盒。"""

from __future__ import annotations

import html as html_lib
from pathlib import Path

import streamlit as st

from src.common.token import TokenType
from src.parser.ast_printer import ASTPrinter
from src.pipeline.models import PipelineResult, Stage
from visualizer.components import (
    diagnostic_text,
    render_register_legend,
    render_terminal,
    show_blocked,
)
from visualizer.inspector import (
    build_artifacts_zip,
    count_ast_nodes,
    extract_dashboard_metrics,
    extract_liveness_view,
    extract_raw_cfg,
    extract_raw_target_program,
    extract_reaching_def_view,
    extract_reg_alloc_view,
    format_set_display,
)


def _render_strip(left_html: str, right_html: str = "") -> None:
    """渲染紧凑的数据视图顶部说明条。"""
    right_part = f"<span>{right_html}</span>" if right_html else ""
    st.markdown(
        f'<div class="section-strip"><span>{left_html}</span>{right_part}</div>',
        unsafe_allow_html=True,
    )


def show_tokens(outputs: PipelineResult, source_code: str, filename: str, category: str) -> None:
    """展示词法分析生成的 Token 流序列与类别分布（对应第一张数据表）。"""
    failure = outputs.failure
    if outputs.tokens is not None:
        kw_count = sum(1 for t in outputs.tokens if t.type.name.startswith("KEYWORD_"))
        id_count = sum(1 for t in outputs.tokens if t.type == TokenType.IDENTIFIER)
        lit_count = sum(
            1
            for t in outputs.tokens
            if t.type
            in (
                TokenType.INT_CONST,
                TokenType.BOOL_CONST,
                TokenType.KEYWORD_TRUE,
                TokenType.KEYWORD_FALSE,
            )
        )
        _render_strip(
            f"<strong>词法单元流</strong> · 共识别 <strong>{len(outputs.tokens)}</strong> 个 Token",
            f"关键字 {kw_count} · 标识符 {id_count} · 字面量 {lit_count}",
        )
        rows = [
            {
                "行": token.location.line,
                "列": token.location.column,
                "类型": token.type.name,
                "值": str(token.value),
            }
            for token in outputs.tokens
        ]
        st.dataframe(rows, width="stretch", hide_index=True, height=400)
    else:
        show_blocked(Stage.LEXER, failure, source_code, filename)


def show_ast(outputs: PipelineResult, source_code: str, filename: str, category: str) -> None:
    """支持图形化语法树、结构化文本树与 JSON 抽象语法树多维切换查看。"""
    failure = outputs.failure
    if outputs.ast is not None:
        node_count, tree_depth = count_ast_nodes(outputs.ast)
        _render_strip(
            f"<strong>抽象语法树 (AST)</strong> · 总节点 <strong>{node_count}</strong> 个",
            f"顶层语句 {len(outputs.ast.statements)} 条 · 最大深度 {tree_depth} 层",
        )
        tab_graph, tab_text, tab_json, tab_dot = st.tabs(
            ["Graphviz 图形树", "结构化文本树", "JSON 语法树", "DOT 源码"]
        )
        dot_source = ASTPrinter.to_dot(outputs.ast)
        with tab_graph:
            st.graphviz_chart(dot_source, width="stretch")
        with tab_text:
            st.code(ASTPrinter.to_text_tree(outputs.ast), language="text")
        with tab_json:
            st.json(outputs.ast.to_dict())
        with tab_dot:
            st.code(dot_source, language="dot", line_numbers=True)
    else:
        show_blocked(Stage.PARSER, failure, source_code, filename)


def show_symbols(outputs: PipelineResult, source_code: str, filename: str, category: str) -> None:
    """展示词法作用域层次与符号表条目（严格对应第二张数据表契约）。"""
    failure = outputs.failure
    if outputs.symbol_table is not None:
        symbol_rows = []
        for scope in outputs.symbol_table.all_scopes:
            for symbol in scope.symbols.values():
                symbol_rows.append(
                    {
                        "作用域": symbol.scope_id,
                        "名称": symbol.name,
                        "内部存储名": symbol.storage_name,
                        "类型": symbol.type_name,
                        "已初始化": symbol.is_initialized,
                        "声明位置": str(symbol.location),
                    }
                )
        _render_strip(
            f"<strong>静态作用域符号表</strong> · 共 <strong>{len(outputs.symbol_table.all_scopes)}</strong> 个作用域",
            f"登记符号 {len(symbol_rows)} 个 · 内部存储名自动隔离同名遮蔽变量",
        )
        if symbol_rows:
            st.dataframe(
                symbol_rows,
                width="stretch",
                hide_index=True,
                height=360,
                column_config={
                    "已初始化": st.column_config.CheckboxColumn("已初始化"),
                },
            )
        else:
            st.info("当前程序没有变量声明，符号表为空。")
    else:
        show_blocked(Stage.SEMANTIC, failure, source_code, filename)


def show_cfg(outputs: PipelineResult, source_code: str, filename: str, category: str) -> None:
    """展示控制流图（支持优化前后对照）及课堂核心前向/后向数据流不动点迭代实验室。"""
    failure = outputs.failure
    if outputs.cfg is None:
        show_blocked(Stage.OPTIMIZER, failure, source_code, filename)
        return

    tab_cfg, tab_reach, tab_live = st.tabs(
        [
            "控制流图 (CFG)",
            "前向：到达定义不动点",
            "后向：活跃变量与死代码消除",
        ]
    )

    with tab_cfg:
        _render_cfg_subview(outputs)
    with tab_reach:
        _render_reaching_subview(outputs)
    with tab_live:
        _render_liveness_subview(outputs)


def _render_cfg_subview(outputs: PipelineResult) -> None:
    """渲染基本块控制流图及优化前后拓扑对比。"""
    assert outputs.cfg is not None
    raw_cfg = extract_raw_cfg(outputs)
    active_dot = outputs.cfg.to_dot()

    if outputs.tac_opt is not None and raw_cfg is not None:
        raw_dot = raw_cfg.to_dot()
        _render_strip(
            f"<strong>基本块控制流图</strong> · 当前 <strong>{len(outputs.cfg.blocks)}</strong> 个基本块",
            f"已开启 -O 优化（原始 {len(raw_cfg.blocks)} 块 → 优化后 {len(outputs.cfg.blocks)} 块）",
        )
        mode_opt, mode_compare, mode_raw, mode_dot = st.tabs(
            ["优化后活跃 CFG", "优化前后双图对比", "优化前原始 CFG", "CFG DOT 源码"]
        )
        with mode_opt:
            st.graphviz_chart(active_dot, width="stretch")
        with mode_compare:
            col_before, col_after = st.columns(2)
            with col_before:
                st.caption(
                    f"优化前原始 CFG（{len(raw_cfg.blocks)} 个基本块 / "
                    f"{sum(len(b.instructions) for b in raw_cfg.blocks)} 条指令）"
                )
                st.graphviz_chart(raw_dot, width="stretch")
            with col_after:
                st.caption(
                    f"优化后活跃 CFG（{len(outputs.cfg.blocks)} 个基本块 / "
                    f"{sum(len(b.instructions) for b in outputs.cfg.blocks)} 条指令）"
                )
                st.graphviz_chart(active_dot, width="stretch")
        with mode_raw:
            st.graphviz_chart(raw_dot, width="stretch")
        with mode_dot:
            st.code(active_dot, language="dot", line_numbers=True)
    else:
        _render_strip(
            f"<strong>基本块控制流图</strong> · 共 <strong>{len(outputs.cfg.blocks)}</strong> 个基本块",
            "未开启 -O 优化，直接展示原始三地址码控制流",
        )
        st.graphviz_chart(active_dot, width="stretch")
        with st.expander("查看 CFG DOT 源码"):
            st.code(active_dot, language="dot", line_numbers=True)

    bb_rows = [
        {
            "基本块": f"BB{bb.block_id}",
            "前驱 pred(B)": (
                ", ".join(f"BB{p}" for p in sorted(bb.predecessors))
                if bb.predecessors
                else "∅ (入口)"
            ),
            "后继 succ(B)": (
                ", ".join(f"BB{s}" for p in [bb.successors] for s in sorted(p))
                if bb.successors
                else "∅ (出口)"
            ),
            "指令数": len(bb.instructions),
            "首指令 (Leader)": str(bb.get_leader()) if bb.get_leader() else "—",
            "尾指令 (Terminator)": str(bb.get_terminator()) if bb.get_terminator() else "—",
        }
        for bb in outputs.cfg.blocks
    ]
    if bb_rows:
        st.caption("基本块前驱/后继拓扑结构表")
        st.dataframe(bb_rows, width="stretch", hide_index=True)


def _render_reaching_subview(outputs: PipelineResult) -> None:
    """渲染课堂前向到达定义分析：传递方程、定义点编号、gen/kill 表及每轮 IN/OUT 不动点表。"""
    reach = extract_reaching_def_view(outputs)
    if reach is None:
        st.info("当前阶段尚未生成三地址码，无法执行到达定义分析。")
        return

    rpo_text = " → ".join(f"BB{b}" for b in reach.rpo_order) if reach.rpo_order else "无基本块"
    st.markdown(
        '<div class="theory-card">'
        '<div class="theory-header">'
        '<span class="theory-title">前向数据流分析 · 到达定义（Reaching Definitions）</span>'
        f'<span class="theory-meta">逆后序 RPO: {html_lib.escape(rpo_text)} · '
        f"共 {reach.converged_iterations} 轮收敛至不动点</span>"
        "</div>"
        '<div class="equation-grid">'
        '<div class="equation-box">'
        '<div class="equation-label">多前驱汇合方程（沿控制流正向取并集）</div>'
        '<div class="equation-expr">IN[B] = ⋃_{P ∈ pred(B)} OUT[P]</div>'
        "</div>"
        '<div class="equation-box">'
        '<div class="equation-label">传递函数（生成新定义并杀死同名旧定义）</div>'
        '<div class="equation-expr">OUT[B] = gen[B] ∪ (IN[B] − kill[B])</div>'
        "</div>"
        "</div>"
        "</div>",
        unsafe_allow_html=True,
    )

    if not reach.definitions:
        st.info("当前程序不包含任何变量定义指令，所有基本块的 gen/kill 与 IN/OUT 均为空集 ∅。")
        return

    col_defs, col_gk = st.columns([1.05, 0.95])
    with col_defs:
        st.caption(f"1. 全局定义点编号表（共 {len(reach.definitions)} 个定义点 d_i）")
        def_rows = [
            {
                "编号": d.label,
                "变量": d.variable,
                "基本块": f"BB{d.block_id}",
                "定义语句": d.instr_text,
                "常量值": str(d.constant_val) if d.constant_val is not None else "非常量表达式",
            }
            for d in reach.definitions
        ]
        st.dataframe(def_rows, width="stretch", hide_index=True)

    with col_gk:
        st.caption("2. 各基本块 gen[B]（生成集合）与 kill[B]（杀死集合）")
        gk_rows = [
            {
                "基本块": f"BB{row.block_id}",
                "前驱 pred(B)": row.neighbors,
                "gen[B]": format_set_display(row.first_set, is_def_id=True),
                "kill[B]": format_set_display(row.second_set, is_def_id=True),
            }
            for row in reach.gen_kill_rows
        ]
        st.dataframe(gk_rows, width="stretch", hide_index=True)

    st.caption(
        "3. 前向不动点迭代收敛过程表（初始为空集 ∅，包含循环回边传播与最终无变化的不动点验证轮）"
    )
    iter_matrix = []
    for snap in reach.iterations:
        row_dict: dict[str, str] = {
            "迭代轮次": f"第 {snap.iteration} 轮",
            "收敛状态": "🔄 集合更新" if snap.changed else "✅ 不动点收敛",
        }
        for bid in reach.block_ids:
            in_s = format_set_display(snap.block_in.get(bid, []), is_def_id=True)
            out_s = format_set_display(snap.block_out.get(bid, []), is_def_id=True)
            row_dict[f"BB{bid} · IN"] = in_s
            row_dict[f"BB{bid} · OUT"] = out_s
        iter_matrix.append(row_dict)
    st.dataframe(iter_matrix, width="stretch", hide_index=True)


def _render_liveness_subview(outputs: PipelineResult) -> None:
    """渲染课堂后向活跃变量分析：逆向传递方程、use/def 表、每轮 OUT/IN 收敛表及死代码消除。"""
    live = extract_liveness_view(outputs)
    if live is None:
        st.info("当前阶段尚未生成三地址码，无法执行活跃变量分析。")
        return

    po_text = " → ".join(f"BB{b}" for b in live.po_order) if live.po_order else "无基本块"
    st.markdown(
        '<div class="theory-card">'
        '<div class="theory-header">'
        '<span class="theory-title">后向数据流分析 · 活跃变量（Live Variable Analysis）</span>'
        f'<span class="theory-meta">后序逆向 PO: {html_lib.escape(po_text)} · '
        f"共 {live.converged_iterations} 轮逆向收敛至不动点</span>"
        "</div>"
        '<div class="equation-grid">'
        '<div class="equation-box">'
        '<div class="equation-label">多后继汇合方程（从下往上先求出口 OUT）</div>'
        '<div class="equation-expr">OUT[B] = ⋃_{S ∈ succ(B)} IN[S]</div>'
        "</div>"
        '<div class="equation-box">'
        '<div class="equation-label">逆向传递函数（先用变量加入，重定义变量截断活性）</div>'
        '<div class="equation-expr">IN[B] = use[B] ∪ (OUT[B] − def[B])</div>'
        "</div>"
        "</div>"
        "</div>",
        unsafe_allow_html=True,
    )

    st.caption("1. 各基本块 use[B]（重定义前先使用）与 def[B]（块内重定义）集合表")
    ud_rows = [
        {
            "基本块": f"BB{row.block_id}",
            "后继 succ(B)": row.neighbors,
            "use[B] (生成活性)": format_set_display(row.first_set),
            "def[B] (截断活性)": format_set_display(row.second_set),
        }
        for row in live.use_def_rows
    ]
    if ud_rows:
        st.dataframe(ud_rows, width="stretch", hide_index=True)

    if live.iterations:
        st.caption("2. 后向不动点逆向收敛过程表（每轮先合并后继计算 OUT[B]，再回推入口 IN[B]）")
        live_matrix = []
        for snap in live.iterations:
            row_dict: dict[str, str] = {
                "迭代轮次": f"第 {snap.iteration} 轮",
                "收敛状态": "🔄 活性回传" if snap.changed else "✅ 不动点收敛",
            }
            for bid in live.block_ids:
                out_s = format_set_display(snap.block_out.get(bid, []))
                in_s = format_set_display(snap.block_in.get(bid, []))
                row_dict[f"BB{bid} · OUT"] = out_s
                row_dict[f"BB{bid} · IN"] = in_s
            live_matrix.append(row_dict)
        st.dataframe(live_matrix, width="stretch", hide_index=True)

    if outputs.optimize:
        if live.eliminated_instructions:
            items_html = "".join(
                f'<span class="dce-item">✂ {html_lib.escape(item)}</span>'
                for item in live.eliminated_instructions
            )
            st.markdown(
                '<div class="dce-panel">'
                f'<div class="dce-title">链式死代码消除（DCE）已安全剔除 {len(live.eliminated_instructions)} 条无用赋值'
                f"（经 {live.dce_rounds} 轮不动点清理，自动保护潜在除零指令）</div>"
                f"{items_html}</div>",
                unsafe_allow_html=True,
            )
        else:
            st.success(
                "死代码检测完毕：当前程序所有无副作用定义均在后续活跃使用（或属于受保护的除法指令），无需剔除。"
            )
    else:
        st.info(
            "提示：当前处于未优化模式（-O0）；开启左侧「数据流优化 (-O)」即可查看链式死代码消除成果。"
        )


def show_interference_and_regalloc(
    outputs: PipelineResult, source_code: str, filename: str, category: str
) -> None:
    """渲染变量干扰图、Kempe 图着色物理寄存器映射表与各优化 Pass 贡献明细。"""
    failure = outputs.failure
    reg_view = extract_reg_alloc_view(outputs)
    if reg_view is None:
        show_blocked(Stage.OPTIMIZER, failure, source_code, filename)
        return

    num_vars = len(reg_view.nodes)
    num_edges = len(reg_view.edges)
    num_regs = len(set(reg_view.reg_map.values())) if reg_view.reg_map else 0
    mode_tag = (
        "预览着色方案（当前未开启 -O）"
        if reg_view.is_preview_allocation
        else f"Kempe 图着色已生效：{num_vars} 虚拟变量 → {num_regs} 物理寄存器"
    )

    st.markdown(
        '<div class="theory-card">'
        '<div class="theory-header">'
        '<span class="theory-title">活跃区间冲突建模 · 干扰图与 Kempe 图着色寄存器分配</span>'
        f'<span class="theory-meta">{html_lib.escape(mode_tag)} · 冲突边 {num_edges} 条</span>'
        "</div>"
        '<div class="equation-grid">'
        '<div class="equation-box">'
        '<div class="equation-label">干扰边构造准则（同时活跃不可共享寄存器）</div>'
        '<div class="equation-expr">∀ u, v ∈ LiveOut[S] (u ≠ v) ⇒ 连冲突边 (u, v)</div>'
        "</div>"
        '<div class="equation-box">'
        '<div class="equation-label">Kempe 着色复用准则（不相邻节点共享同一颜色）</div>'
        '<div class="equation-expr">(u, v) ∉ E ⇒ Color(u) 可等于 Color(v) = R_k</div>'
        "</div>"
        "</div>"
        "</div>",
        unsafe_allow_html=True,
    )

    col_graph, col_detail = st.columns([1.15, 0.85])
    with col_graph:
        st.caption("彩色节点变量干扰图（相同颜色表示分时复用同一物理寄存器）")
        st.graphviz_chart(reg_view.interference_dot, width="stretch")
        with st.expander("查看干扰图 DOT 源码"):
            st.code(reg_view.interference_dot, language="dot", line_numbers=True)

    with col_detail:
        st.caption("物理寄存器分时复用分组（活性区间互不相交的变量共享寄存器）")
        if reg_view.reg_map:
            render_register_legend(reg_view.reg_map)
        else:
            st.info("当前程序没有需要分配寄存器的虚拟变量。")

        if reg_view.simplify_stack:
            stack_str = " → ".join(reg_view.simplify_stack)
            pop_str = " → ".join(reversed(reg_view.simplify_stack))
            st.caption("Kempe 启发式化简与贪心着色顺序")
            st.code(
                f"化简压栈次序: {stack_str}\n弹栈着色次序: {pop_str}",
                language="text",
            )

    if reg_view.nodes:
        adj_lookup: dict[str, list[str]] = {n: [] for n in reg_view.nodes}
        for u, v in reg_view.edges:
            adj_lookup.setdefault(u, []).append(v)
            adj_lookup.setdefault(v, []).append(u)
        pop_order = list(reversed(reg_view.simplify_stack))
        order_map = {n: idx + 1 for idx, n in enumerate(pop_order)}

        st.caption("虚拟变量冲突度数与物理寄存器着色映射表")
        alloc_rows = [
            {
                "虚拟变量": node,
                "物理寄存器": reg_view.reg_map.get(node, "未分配"),
                "冲突度数": len(adj_lookup.get(node, [])),
                "同时活跃冲突邻居": format_set_display(adj_lookup.get(node, [])),
                "弹栈着色顺位": f"#{order_map.get(node, 0)}",
            }
            for node in reg_view.nodes
        ]
        st.dataframe(alloc_rows, width="stretch", hide_index=True)

    if reg_view.pass_rows:
        st.caption("多阶段优化流水线各 Pass 逐步贡献明细")
        pass_table = [
            {
                "优化 Pass 阶段": row.stage_name,
                "输入规模": row.before_count,
                "输出规模": row.after_count,
                "优化收益": row.delta_text,
                "工程职责说明": row.detail,
            }
            for row in reg_view.pass_rows
        ]
        st.dataframe(pass_table, width="stretch", hide_index=True)


def show_tac(outputs: PipelineResult, source_code: str, filename: str, category: str) -> None:
    """展示原始与优化后三地址码对照视图（保留独立调用兼容接口）。"""
    failure = outputs.failure
    if outputs.tac_raw is not None:
        if outputs.tac_opt is not None and outputs.opt_report is not None:
            raw_col, opt_col = st.columns(2)
            with raw_col:
                st.caption(f"原始 TAC（{len(outputs.tac_raw.instructions)} 条指令）")
                st.code(outputs.tac_raw.to_string(), language="text", line_numbers=True)
            with opt_col:
                st.caption(f"优化后 TAC（{len(outputs.tac_opt.instructions)} 条指令）")
                st.code(outputs.tac_opt.to_string(), language="text", line_numbers=True)
            st.info(outputs.opt_report.summary())
        else:
            st.code(outputs.tac_raw.to_string(), language="text", line_numbers=True)
    else:
        show_blocked(Stage.IR, failure, source_code, filename)


def show_assembly(outputs: PipelineResult, source_code: str, filename: str, category: str) -> None:
    """展示生成的目标机器汇编代码（保留独立调用兼容接口）。"""
    failure = outputs.failure
    if outputs.target_prog is not None:
        st.code(outputs.target_prog.to_string(), language="assembly", line_numbers=True)
    else:
        show_blocked(Stage.CODEGEN, failure, source_code, filename)


def show_execution(outputs: PipelineResult, source_code: str, filename: str, category: str) -> None:
    """展示目标代码对照、虚拟机运行沙盒与一键验收产物打包下载。"""
    failure = outputs.failure

    # 第一部分：三地址码与目标汇编双栏/多栏对比（确保运行异常案例仍可审阅 DIV 等目标指令）
    if outputs.tac_raw is not None or outputs.target_prog is not None:
        _render_strip(
            "<strong>中间表示与目标汇编对照</strong>",
            "对比三地址码精简与物理寄存器分配前后的目标指令序列",
        )
        if outputs.tac_raw is not None and outputs.target_prog is not None:
            if outputs.tac_opt is not None:
                c_raw, c_opt, c_asm = st.columns(3)
                with c_raw:
                    st.caption(f"原始 TAC（{len(outputs.tac_raw.instructions)} 条）")
                    st.code(outputs.tac_raw.to_string(), language="text", line_numbers=True)
                with c_opt:
                    st.caption(f"优化后 TAC（{len(outputs.tac_opt.instructions)} 条）")
                    st.code(outputs.tac_opt.to_string(), language="text", line_numbers=True)
                with c_asm:
                    st.caption(f"目标机器汇编 ASM（{len(outputs.target_prog.instructions)} 条）")
                    st.code(outputs.target_prog.to_string(), language="assembly", line_numbers=True)
                raw_target = extract_raw_target_program(outputs)
                if raw_target is not None:
                    with st.expander(
                        f"查看未优化基线目标汇编对照（未优化 {len(raw_target.instructions)} 条 → "
                        f"优化后 {len(outputs.target_prog.instructions)} 条）"
                    ):
                        b_col1, b_col2 = st.columns(2)
                        with b_col1:
                            st.caption("未优化目标汇编（虚拟寄存器直译）")
                            st.code(raw_target.to_string(), language="assembly", line_numbers=True)
                        with b_col2:
                            st.caption("优化后目标汇编（Kempe 物理寄存器分配 + 自移动消除）")
                            st.code(
                                outputs.target_prog.to_string(),
                                language="assembly",
                                line_numbers=True,
                            )
            else:
                c_tac, c_asm = st.columns(2)
                with c_tac:
                    st.caption(f"三地址码 TAC（{len(outputs.tac_raw.instructions)} 条）")
                    st.code(outputs.tac_raw.to_string(), language="text", line_numbers=True)
                with c_asm:
                    st.caption(f"目标机器汇编 ASM（{len(outputs.target_prog.instructions)} 条）")
                    st.code(outputs.target_prog.to_string(), language="assembly", line_numbers=True)
        elif outputs.target_prog is not None:
            st.code(outputs.target_prog.to_string(), language="assembly", line_numbers=True)

    # 第二部分：寄存器式虚拟机运行沙盒
    st.markdown("#### 虚拟机运行沙盒与寄存器快照")
    if outputs.vm_result is not None:
        metrics = extract_dashboard_metrics(outputs)
        out_col, state_col = st.columns([1.1, 0.9])
        with out_col:
            st.caption("标准输出终端（STDOUT）")
            if outputs.vm_result.stdout.strip():
                render_terminal(outputs.vm_result.stdout, tone="success")
            else:
                st.info("程序已正常停机（HALT），本次运行未产生 print 标准输出。")
        with state_col:
            st.caption("执行时钟周期与最终寄存器文件状态")
            delta_str = None
            if metrics.saved_cycles is not None and metrics.saved_cycles > 0:
                delta_str = f"较未优化节省 {metrics.saved_cycles} 周期"
            st.metric("虚拟机执行时钟周期", outputs.vm_result.cycles, delta=delta_str)
            if outputs.vm_result.registers:
                reg_rows = [
                    {
                        "寄存器 / 存储名": reg_k,
                        "十进制终值": reg_v,
                        "十六进制": hex(reg_v),
                    }
                    for reg_k, reg_v in sorted(outputs.vm_result.registers.items())
                ]
                st.dataframe(reg_rows, width="stretch", hide_index=True)
            with st.expander("查看原始寄存器 JSON 快照"):
                st.json(outputs.vm_result.registers)
    else:
        show_blocked(Stage.VM, failure, source_code, filename)

    # 第三部分：沙盒内快捷验收产物导出面板
    render_artifact_export_box(outputs, Path(filename).stem, key_suffix="sandbox")


def render_artifact_export_box(
    outputs: PipelineResult, base_name: str, key_suffix: str = "main"
) -> None:
    """渲染内存打包的全套课程设计验收产物（.zip）一键下载区。"""
    zip_bytes, file_list = build_artifacts_zip(outputs, base_name)
    if not file_list:
        return

    suffix_preview = " · ".join(f".{name.split('.', 1)[1]}" for name in file_list if "." in name)
    _render_strip(
        f"<strong>课程设计验收产物包</strong> · 已就绪 <strong>{len(file_list)}</strong> 个标准文件",
        suffix_preview,
    )
    st.download_button(
        label=f"↓ 一键下载全套课程设计验收产物 ({base_name}_artifacts.zip · {len(file_list)} 项)",
        data=zip_bytes,
        file_name=f"{base_name}_artifacts.zip",
        mime="application/zip",
        key=f"download_artifacts_zip_{key_suffix}",
        type="primary",
        width="stretch",
    )


def show_diagnostics(
    outputs: PipelineResult, source_code: str, filename: str, category: str
) -> None:
    """展示全部编译阶段的通关明细表及源码级行列对齐错误诊断终端。"""
    failure = outputs.failure
    _render_strip(
        "<strong>全阶段诊断审计表</strong>",
        "定位错误发生阶段，同时完整保留所有前置通过阶段的编译产物",
    )
    status_rows = [
        {
            "阶段": stage.value,
            "状态": outputs.stages[stage].status.value,
            "阶段摘要与诊断说明": outputs.stages[stage].detail,
        }
        for stage in Stage
    ]
    st.dataframe(status_rows, width="stretch", hide_index=True)
    if failure:
        st.subheader(f"阻断详情：{failure.stage.value}")
        render_terminal(diagnostic_text(failure.error, source_code, filename))
        if category == "错误案例":
            st.caption(
                "提示：错误案例专用于答辩现场演示编译器如何在对应阶段精准拦截并指示源码行列位置。"
            )
    else:
        st.success("全部七个内部编译与虚拟机阶段均已零错误通过。")
