"""Exercise the workbench as a Streamlit session when Streamlit is installed."""

import importlib.util
from html.parser import HTMLParser
from pathlib import Path
import unittest


class TerminalLines(HTMLParser):
    """Read visible terminal rows while preserving spaces and escaped text."""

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
    def open_app(self):
        from streamlit.testing.v1 import AppTest

        path = Path(__file__).resolve().parent.parent / "visualizer" / "app.py"
        return AppTest.from_file(str(path)).run()

    def terminal_panels(self, app):
        return [
            element.proto.body
            for element in app.get("html")
            if 'class="terminal"' in element.proto.body
        ]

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
                label = next(option for option in app.sidebar.selectbox[0].options if case in option)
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


if __name__ == "__main__":
    unittest.main()
