"""验证可视化工作台的适配/视图分层解耦、指标盘、数据流迭代表、干扰图及安全转义诊断。"""

import ast
import importlib.util
import unittest
from html.parser import HTMLParser
from pathlib import Path
from types import SimpleNamespace


class TerminalLines(HTMLParser):
    """解析可见终端行，保留缩进和经过转义的文本。"""

    def __init__(self):
        super().__init__()
        self.lines = []
        self.line_styles = []
        self.current_line = None

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if tag == "div" and attributes.get("class") == "terminal-line":
            self.current_line = []
            self.line_styles.append(attributes.get("style", ""))

    def handle_data(self, data):
        if self.current_line is not None:
            self.current_line.append(data)

    def handle_endtag(self, tag):
        if tag == "div" and self.current_line is not None:
            self.lines.append("".join(self.current_line))
            self.current_line = None


@unittest.skipUnless(importlib.util.find_spec("streamlit"), "Streamlit is optional")
class TestVisualizer(unittest.TestCase):
    """测试可视化工作台各核心视图组件与交互行为。"""

    def open_app(self):
        from streamlit.testing.v1 import AppTest

        path = Path(__file__).resolve().parent.parent / "visualizer" / "app.py"
        return AppTest.from_file(str(path), default_timeout=15).run()

    def terminal_panels(self, app):
        return [
            element.proto.body
            for element in app.get("html")
            if 'class="terminal"' in element.proto.body
        ]

    def test_register_table_preserves_large_signed_integers(self):
        app = self.open_app()
        for value in (2**100, -(2**100)):
            app.text_area[0].set_value(f"int x = {value}; print(x);").run()
            self.assertFalse(app.exception)
            rows = next(t.value for t in app.dataframe if "十进制终值" in t.value.columns)
            self.assertIn(str(value), list(rows["十进制终值"]))
            self.assertIn(hex(value), list(rows["十六进制"]))

    def test_deep_tree_keeps_execution_and_diagnostics_available(self):
        app = self.open_app()
        app.text_area[0].set_value("print(" + "+".join(["1"] * 1100) + ");").run()
        self.assertFalse(app.exception)
        self.assertTrue(any("语法树过深" in info.value for info in app.info))
        self.assertIn("1100", "".join(self.terminal_panels(app)))
        app.text_area[0].set_value("print(1/0);").run()
        self.assertFalse(app.exception)
        self.assertTrue(any("虚拟机执行" in item.value for item in app.error))

    def test_demo_identifies_which_pass_removed_each_batch(self):
        app = self.open_app()
        app.sidebar.toggle[0].set_value(True).run()
        cases = app.sidebar.selectbox[0]
        cases.set_value(next(label for label in cases.options if label.startswith("12_"))).run()
        self.assertFalse(app.exception)
        rendered = "\n".join(self.markdown_bodies(app))
        self.assertIn("共删除 6 条赋值，分 2 批", rendered)
        self.assertIn("第 1 批 · 4 条 · 初次消除阶段", rendered)
        self.assertIn("第 2 批 · 2 条 · 联合迭代", rendered)

    def markdown_bodies(self, app):
        return [element.value for element in app.markdown]

    def test_editor_reruns(self):
        app = self.open_app()
        for source in ("", "int 中文=42;print(中文);", "print(3/0);", "print(42);"):
            app.text_area[0].set_value(source).run()
            self.assertFalse(app.exception)
            self.assertEqual(bool(app.error), "/0" in source)
            if "42" in source:
                self.assertTrue(any("42" in v for v in self.terminal_panels(app)))

    def test_symbol_table_and_stdout_are_rendered(self):
        app = self.open_app()
        self.assertFalse(app.exception)
        symbols = app.dataframe[1].value
        self.assertIn("内部存储名", symbols.columns)
        self.assertIn("a", symbols["名称"].values)
        terminals = self.terminal_panels(app)
        self.assertTrue(any("terminal-success" in panel and "18" in panel for panel in terminals))
        terminal = TerminalLines()
        terminal.feed(terminals[0])
        self.assertEqual(terminal.lines, ["18", "1", "0"])

    def test_error_cases_have_colored_diagnostics_and_preserve_prior_output(self):
        app = self.open_app()
        app.sidebar.radio[0].set_value("错误案例").run()
        for case, stage in (
            ("err_01_", "词法分析"),
            ("err_02_", "语法分析"),
            ("err_03_", "语义分析"),
            ("err_14_", "虚拟机执行"),
        ):
            with self.subTest(case=case):
                label = next(
                    option for option in app.sidebar.selectbox[0].options if case in option
                )
                app.sidebar.selectbox[0].set_value(label).run()
                self.assertFalse(app.exception)
                self.assertIn(stage, app.error[0].value)
                terminals = self.terminal_panels(app)
                self.assertTrue(any("terminal-error" in panel for panel in terminals))
                if case == "err_14_":
                    self.assertTrue(any("DIV" in block.value for block in app.code))

    def test_diagnostic_source_is_escaped_before_coloring(self):
        app = self.open_app()
        app.text_area[0].set_value("int value = <img src=x>;").run()
        self.assertFalse(app.exception)
        terminals = self.terminal_panels(app)
        self.assertTrue(terminals)
        for panel in terminals:
            self.assertIn("&lt;img", panel)
            self.assertNotIn("<img", panel)

    def test_numeric_error_keeps_source_location_and_caret_on_separate_lines(self):
        from src.common.errors import LexicalError, SourceLocation
        from src.diagnostic import DiagnosticReporter

        app = self.open_app()
        app.sidebar.radio[0].set_value("错误案例").run()
        label = next(option for option in app.sidebar.selectbox[0].options if "err_06_" in option)
        app.sidebar.selectbox[0].set_value(label).run()
        self.assertFalse(app.exception)
        source = app.text_area[0].value
        path = Path(__file__).parent.resolve() / "error" / "err_06_malformed_numeric.mc"
        expected = DiagnosticReporter.report(
            LexicalError("Invalid numeric literal '123abc'", SourceLocation(2, 13)),
            source,
            filename=str(path),
            use_color=False,
        )
        panels = self.terminal_panels(app)
        self.assertTrue(panels)
        for panel in panels:
            terminal = TerminalLines()
            terminal.feed(panel)
            self.assertEqual(terminal.lines, expected.split("\n"))
            self.assertEqual(terminal.lines[3].index("123abc"), terminal.lines[4].index("^"))
            self.assertTrue(all("white-space:pre" in style for style in terminal.line_styles))

    def test_panoramic_pipeline_and_kpi_dashboard_rendered(self):
        app = self.open_app()
        label = next(option for option in app.sidebar.selectbox[0].options if "05_" in option)
        app.sidebar.selectbox[0].set_value(label).run()
        self.assertFalse(app.exception)

        joined_md = "\n".join(self.markdown_bodies(app))
        for stage_title in (
            "词法分析",
            "语法分析",
            "语义分析",
            "中间代码",
            "数据流优化",
            "目标码与虚拟机",
        ):
            self.assertIn(stage_title, joined_md)
        for kpi_label in (
            "Token 数量",
            "AST 节点数",
            "CFG 基本块数",
            "TAC 指令精简率",
            "寄存器压缩比",
            "VM 执行步数",
        ):
            self.assertIn(kpi_label, joined_md)
        self.assertIn("较未优化省", joined_md)

    def test_dataflow_fixed_point_tables_and_dce_highlights(self):
        app = self.open_app()
        label = next(option for option in app.sidebar.selectbox[0].options if "05_" in option)
        app.sidebar.selectbox[0].set_value(label).run()
        self.assertFalse(app.exception)

        joined_md = "\n".join(self.markdown_bodies(app))
        self.assertIn("IN[B] = ⋃_{P ∈ pred(B)} OUT[P]", joined_md)
        self.assertIn("OUT[B] = gen[B] ∪ (IN[B] − kill[B])", joined_md)
        self.assertIn("OUT[B] = ⋃_{S ∈ succ(B)} IN[S]", joined_md)
        self.assertIn("IN[B] = use[B] ∪ (OUT[B] − def[B])", joined_md)
        self.assertIn("dead_x", joined_md)
        self.assertIn("dead_y", joined_md)

        all_columns = [set(df.value.columns) for df in app.dataframe]
        self.assertTrue(any({"gen[B]", "kill[B]"}.issubset(cols) for cols in all_columns))
        self.assertTrue(
            any({"use[B] (生成活性)", "def[B] (截断活性)"}.issubset(cols) for cols in all_columns)
        )
        self.assertTrue(any({"迭代轮次", "收敛状态"}.issubset(cols) for cols in all_columns))

    def test_demo_rounds_blocks_and_optimization_switch(self):
        from streamlit.testing.v1 import AppTest

        path = Path(__file__).resolve().parent.parent / "visualizer" / "app.py"
        app = AppTest.from_file(str(path), default_timeout=15)
        app.query_params["demo"] = "1"
        app.run()

        def rendered():
            self.assertFalse(app.exception)
            return "\n".join(e.proto.body for e in app.get("html") if "<style>" not in e.proto.body)

        self.assertIn("03_while_loop_sum", rendered())
        self.assertIn("初始值</span><b>OUT[BB2]", rendered())
        self.assertIn("$t0 = i &lt;= n", rendered())
        app.segmented_control[0].set_value(2).run()
        self.assertIn("IN 新增 5 项，OUT 新增 4 项", rendered())
        self.assertIn("d6 → sum", rendered())
        self.assertIn("{ d4 } 已在上轮 OUT 中", rendered())
        self.assertIn("第 1 轮 · 从下到上", rendered())
        app.segmented_control[0].set_value(3).run()
        self.assertIn("已达到不动点", rendered())
        app.segmented_control[1].set_value(2).run()
        self.assertIn("IN 新增 1 项，OUT 新增 3 项", rendered())
        live_block = next(s for s in app.selectbox if s.label == "后向基本块")
        live_block.set_value(1).run()
        self.assertIn("此块不变，其他基本块仍有更新", rendered())
        self.assertIn("$t0 = i &lt;= 10", rendered())
        app.sidebar.checkbox[0].set_value(False).run()
        self.assertIn("原始 TAC · 仅分析", rendered())
        self.assertEqual(app.segmented_control[0].value, 1)
        app.text_area[0].set_value("").run()
        self.assertFalse(app.exception)
        self.assertFalse(app.segmented_control)
        self.assertTrue(any("没有三地址码" in item.value for item in app.info))
        app.text_area[0].set_value("int n = @;").run()
        self.assertFalse(app.exception)
        self.assertTrue(self.terminal_panels(app))

    def test_demo_uses_stage_specific_edges_and_real_deletion_batches(self):
        app = self.open_app()
        app.sidebar.toggle[0].set_value(True).run()
        cases = app.sidebar.selectbox[0]
        cases.set_value(next(label for label in cases.options if label.startswith("02_"))).run()
        self.assertFalse(app.exception)
        graphs = [
            chart.proto.spec
            for chart in app.get("graphviz_chart")
            if "digraph Flow" in chart.proto.spec
        ]
        self.assertEqual(len(graphs), 2)
        self.assertIn("B0 -> B1", graphs[0])
        self.assertIn("B0 -> B2", graphs[1])
        self.assertNotIn("B0 -> B1", graphs[1])
        cases = app.sidebar.selectbox[0]
        cases.set_value(next(label for label in cases.options if label.startswith("05_"))).run()
        self.assertFalse(app.exception)
        self.assertIn("共删除 7 条赋值，分 1 批", "\n".join(self.markdown_bodies(app)))
        app.text_area[0].set_value("int t = 1 / 0; print(1);").run()
        self.assertFalse(app.exception)
        self.assertTrue(any("保留除零检查" in e.proto.body for e in app.get("html")))

    def test_interference_graph_and_unoptimized_mode_graceful_degradation(self):
        app = self.open_app()
        label = next(option for option in app.sidebar.selectbox[0].options if "03_" in option)
        app.sidebar.selectbox[0].set_value(label).run()
        self.assertFalse(app.exception)

        dots = [chart.proto.spec for chart in app.get("graphviz_chart")]
        self.assertTrue(any("digraph AST" in spec for spec in dots))
        self.assertTrue(any("digraph CFG" in spec for spec in dots))
        self.assertTrue(any("graph InterferenceGraph" in spec for spec in dots))

        all_columns = [set(df.value.columns) for df in app.dataframe]
        self.assertTrue(
            any({"虚拟变量", "虚拟寄存器", "冲突度数"}.issubset(cols) for cols in all_columns)
        )
        self.assertTrue(any({"优化 Pass 阶段", "优化收益"}.issubset(cols) for cols in all_columns))

        # 关闭优化开关时页面仍应完整渲染且不抛异常
        app.sidebar.checkbox[0].set_value(False).run()
        self.assertFalse(app.exception)
        joined_md = "\n".join(self.markdown_bodies(app))
        self.assertIn("-O0 原始直译模式", joined_md)

    def test_structured_trace_adapter_and_no_zip_download(self):
        from src.pipeline.runner import PipelineRunner
        from visualizer.inspector import (
            extract_dashboard_metrics,
            extract_liveness_view,
            extract_reaching_def_view,
            extract_reg_alloc_view,
        )

        # 验证界面中已移除一键下载课程包按钮
        app = self.open_app()
        self.assertFalse(app.exception)
        self.assertEqual(len(app.get("download_button")), 0)

        source_path = Path(__file__).parent.resolve() / "correct" / "05_optimization_benchmark.mc"
        source = source_path.read_text(encoding="utf-8")
        result = PipelineRunner().run(source, source_path.name, optimize=True)
        raw_before = result.tac_raw.to_string() if result.tac_raw else ""

        # 验证核心层挂载结构化追踪对象时可无缝读取，且原始中间代码零篡改
        assert result.opt_report is not None
        mock_reach = SimpleNamespace(
            definitions=[
                SimpleNamespace(
                    def_id=1,
                    label="d1",
                    variable="x",
                    block_id=0,
                    instr_text="x = 10",
                    constant_val=10,
                )
            ],
            block_gen_kill=[SimpleNamespace(block_id=0, gen=["d1"], kill=[])],
            rpo_order=[0],
            iterations=[
                SimpleNamespace(
                    iteration=1,
                    changed=True,
                    blocks=[SimpleNamespace(block_id=0, in_set=[], out_set=["d1"])],
                ),
                SimpleNamespace(
                    iteration=2,
                    changed=False,
                    blocks=[SimpleNamespace(block_id=0, in_set=[], out_set=["d1"])],
                ),
            ],
            converged_iterations=2,
        )
        mock_live = SimpleNamespace(
            block_use_def=[SimpleNamespace(block_id=0, uses=["x"], defs=["y"])],
            po_order=[0],
            iterations=[
                SimpleNamespace(
                    iteration=1,
                    changed=False,
                    blocks=[SimpleNamespace(block_id=0, in_set=["x"], out_set=[])],
                )
            ],
            converged_iterations=1,
            eliminated_instructions=["BB0: dead = 1"],
            dce_rounds=2,
        )
        mock_reg = SimpleNamespace(
            nodes=["x", "y"],
            edges=[("x", "y")],
            simplify_stack=["x", "y"],
            reg_map={"x": "R0", "y": "R1"},
        )
        result.opt_report.num_vars = 2
        result.opt_report.num_regs = 2
        setattr(result.opt_report, "reaching_trace", mock_reach)
        setattr(result.opt_report, "liveness_trace", mock_live)
        setattr(result.opt_report, "reg_alloc_trace", mock_reg)
        setattr(
            result.opt_report,
            "interference_dot",
            'graph InterferenceGraph { "x" -- "y"; }',
        )
        setattr(
            result.opt_report,
            "pass_stats",
            [
                SimpleNamespace(name="常量传播", before_count=10, after_count=6, detail="折叠常量"),
                SimpleNamespace(
                    name="干扰图构建与图着色分配",
                    before_count=15,
                    after_count=15,
                    detail="2 个虚拟变量映射至 2 个虚拟寄存器",
                ),
            ],
        )
        setattr(result, "raw_vm_cycles", 99)

        reach_view = extract_reaching_def_view(result)
        live_view = extract_liveness_view(result)
        reg_view = extract_reg_alloc_view(result)
        metrics = extract_dashboard_metrics(result)

        assert reach_view is not None
        assert live_view is not None
        assert reg_view is not None
        self.assertEqual(reach_view.converged_iterations, 2)
        self.assertEqual(live_view.eliminated_instructions, ["BB0: dead = 1"])
        self.assertEqual(reg_view.reg_map, {"x": "R0", "y": "R1"})
        self.assertEqual(reg_view.pass_rows[1].before_count, 2)
        self.assertEqual(reg_view.pass_rows[1].after_count, 2)
        self.assertEqual(reg_view.pass_rows[1].delta_text, "2 变量 → 2 寄存器")
        self.assertEqual(metrics.raw_vm_cycles, 99)
        self.assertEqual(result.tac_raw.to_string() if result.tac_raw else "", raw_before)


class TestVisualizerArchitectureAndAdapters(unittest.TestCase):
    """验证可视化数据适配层与视图渲染层严格解耦，且各阶段适配器可独立单测。"""

    def _imported_modules(self, path: Path) -> set[str]:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        modules: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    modules.add(alias.name)
            elif isinstance(node, ast.ImportFrom) and node.module:
                modules.add(node.module)
        return modules

    def test_adapters_do_not_import_streamlit_and_views_do_not_import_compiler_internals(self):
        root = Path(__file__).resolve().parent.parent / "visualizer"
        adapter_files = sorted((root / "adapters").glob("*.py"))
        view_files = sorted((root / "views").glob("*.py"))
        self.assertTrue(adapter_files)
        self.assertTrue(view_files)

        for path in adapter_files:
            imported = self._imported_modules(path)
            self.assertFalse(
                any(m == "streamlit" or m.startswith("streamlit.") for m in imported),
                f"数据适配层禁止导入 streamlit: {path.name}",
            )

        forbidden_core_prefixes = (
            "src.lexer",
            "src.parser",
            "src.semantic",
            "src.ir",
            "src.optimizer",
            "src.codegen",
            "src.vm",
            "src.common",
        )
        for path in view_files:
            imported = self._imported_modules(path)
            for mod in imported:
                self.assertFalse(
                    any(mod == p or mod.startswith(f"{p}.") for p in forbidden_core_prefixes),
                    f"视图渲染层 {path.name} 不应直接依赖编译器内部模块 {mod}，请经由 adapters 层适配",
                )

    def test_all_stage_adapters_extract_structured_views_without_streamlit(self):
        from src.pipeline.runner import PipelineRunner
        from visualizer.adapters import (
            extract_ast_view,
            extract_cfg_view,
            extract_dashboard_metrics,
            extract_diagnostics_view,
            extract_execution_view,
            extract_liveness_view,
            extract_reaching_def_view,
            extract_reg_alloc_view,
            extract_stage_cards,
            extract_symbol_table_view,
            extract_token_view,
        )

        source_path = Path(__file__).parent.resolve() / "correct" / "05_optimization_benchmark.mc"
        source = source_path.read_text(encoding="utf-8")
        result = PipelineRunner().run(source, source_path.name, optimize=True)

        cards = extract_stage_cards(result)
        metrics = extract_dashboard_metrics(result)
        token_view = extract_token_view(result)
        ast_view = extract_ast_view(result)
        sym_view = extract_symbol_table_view(result)
        cfg_view = extract_cfg_view(result)
        reach_view = extract_reaching_def_view(result)
        live_view = extract_liveness_view(result)
        reg_view = extract_reg_alloc_view(result)
        exec_view = extract_execution_view(result)
        diag_view = extract_diagnostics_view(result, source, source_path.name)

        self.assertEqual(len(cards), 6)
        self.assertGreater(metrics.token_count or 0, 0)
        assert token_view is not None
        assert ast_view is not None
        assert sym_view is not None
        assert cfg_view is not None
        assert reach_view is not None
        assert live_view is not None
        assert reg_view is not None

        self.assertEqual(token_view.total_count, len(token_view.rows))
        self.assertIn("digraph AST", ast_view.dot_source)
        self.assertGreater(sym_view.symbol_count, 0)
        self.assertTrue(cfg_view.has_comparison)
        self.assertTrue(cfg_view.topology_rows)
        self.assertTrue(reach_view.iteration_table_rows)
        self.assertTrue(live_view.eliminated_instructions)
        self.assertTrue(reg_view.allocation_table_rows)
        self.assertTrue(reg_view.pass_table_rows)
        self.assertTrue(exec_view.has_vm_result)
        self.assertTrue(exec_view.register_rows)
        self.assertFalse(diag_view.has_failure)
        self.assertEqual(len(diag_view.status_rows), 7)


if __name__ == "__main__":
    unittest.main()
