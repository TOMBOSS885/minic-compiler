"""从测试目录加载可视化案例。"""

from pathlib import Path
from typing import Dict

PROJECT_ROOT = Path(__file__).resolve().parent.parent

CASE_DESCRIPTIONS = {
    "01_var_and_expr": "变量声明、算术和逻辑表达式",
    "02_if_else_branch": "多层 if-else 分支",
    "03_while_loop_sum": "while 循环累加",
    "04_algorithm_fibonacci": "斐波那契数列",
    "05_optimization_benchmark": "常量传播、死代码消除和寄存器分配",
    "06_scope_shadowing": "嵌套作用域和变量遮蔽",
    "07_boolean_unary": "布尔运算和一元算术",
    "08_nested_control": "嵌套循环与条件控制流",
    "09_division_edges": "整数除法边界",
    "10_constant_chain": "链式常量传播",
    "11_comparison_boundaries": "关系运算边界",
    "err_01_illegal_char": "非法字符",
    "err_02_syntax_missing_semi": "缺少分号",
    "err_03_type_mismatch": "表达式类型不匹配",
    "err_04_undeclared_var": "赋值使用未声明变量",
    "err_05_unterminated_comment": "多行注释未闭合",
    "err_06_malformed_numeric": "非法数字串",
    "err_07_missing_paren": "条件缺少右括号",
    "err_08_missing_brace": "代码块缺少右花括号",
    "err_09_redeclaration": "同作用域重复声明",
    "err_10_invalid_condition": "条件表达式类型错误",
    "err_11_declaration_type_mismatch": "声明初始化类型错误",
    "err_12_undeclared_expression": "表达式使用未声明变量",
    "err_13_invalid_unary_operand": "一元逻辑运算类型错误",
    "err_14_runtime_div_zero": "运行时除零",
    "err_15_illegal_ampersand": "非法单字符运算符",
    "err_16_uninitialized_var": "变量未初始化",
}

def discover_cases(kind: str) -> Dict[str, Dict[str, str]]:
    """Discover source files so adding a case does not require UI changes."""
    case_dir = PROJECT_ROOT / "tests" / kind
    cases: Dict[str, Dict[str, str]] = {}
    for path in sorted(case_dir.glob("*.mc")):
        stem = path.stem
        description = CASE_DESCRIPTIONS.get(stem, "自定义测试案例")
        label = f"{stem} · {description}"
        cases[label] = {
            "path": str(path),
            "source": path.read_text(encoding="utf-8"),
            "description": description,
        }
    return cases
