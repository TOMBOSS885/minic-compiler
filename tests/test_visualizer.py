"""Exercise the workbench as a Streamlit session when Streamlit is installed."""

import importlib.util
from pathlib import Path
import unittest


@unittest.skipUnless(importlib.util.find_spec("streamlit"), "Streamlit is optional")
class TestVisualizer(unittest.TestCase):
    def open_app(self):
        from streamlit.testing.v1 import AppTest

        path = Path(__file__).resolve().parent.parent / "visualizer" / "app.py"
        return AppTest.from_file(str(path)).run()

    def test_symbol_table_and_stdout_are_rendered(self):
        app = self.open_app()
        self.assertFalse(app.exception)
        symbols = app.dataframe[1].value
        self.assertIn("内部存储名", symbols.columns)
        self.assertIn("a", symbols["名称"].values)
        terminals = [m.value for m in app.markdown if 'class="terminal"' in m.value]
        self.assertTrue(any("terminal-success" in panel and "18" in panel for panel in terminals))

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
                terminals = [m.value for m in app.markdown if 'class="terminal"' in m.value]
                self.assertTrue(any("terminal-error" in panel for panel in terminals))
                if case == "err_14_":
                    self.assertTrue(any("DIV" in block.value for block in app.code))

    def test_diagnostic_source_is_escaped_before_coloring(self):
        app = self.open_app()
        app.text_area[0].set_value("int value = <img src=x>;").run()
        self.assertFalse(app.exception)
        terminals = [m.value for m in app.markdown if 'class="terminal"' in m.value]
        self.assertTrue(terminals)
        for panel in terminals:
            self.assertIn("&lt;img", panel)
            self.assertNotIn("<img", panel)


if __name__ == "__main__":
    unittest.main()
