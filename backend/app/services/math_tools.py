"""SymPy 数学工具集 - 供 DeepSeek 通过 Tool Calls 调用以验证计算结果。

每个工具函数:
- 输入: 字符串/简单类型 (方便 LLM 生成 JSON 参数)
- 输出: dict, 包含 result_latex / result_str, 必要时附带步骤
- 失败时返回 {"error": "..."}, 不抛异常, 让 LLM 自行决定如何处理
"""
from __future__ import annotations

import json
from typing import Any

import sympy as sp


def _parse(expr: str) -> sp.Expr:
    """安全解析字符串为 SymPy 表达式。"""
    return sp.sympify(expr, evaluate=False)


def _fmt(result: Any) -> dict[str, str]:
    return {
        "result_latex": sp.latex(result),
        "result_str": str(result),
    }


# ============================================================
# 工具实现
# ============================================================

def compute_derivative(expr: str, var: str = "x", order: int = 1) -> dict[str, Any]:
    """对表达式求导。

    expr: SymPy 可解析的字符串, 如 'sin(x)*x**2'
    var:  自变量, 默认 'x'
    order: 阶数, 默认 1
    """
    try:
        e = _parse(expr)
        x = sp.symbols(var)
        result = sp.diff(e, x, int(order))
        return _fmt(sp.simplify(result))
    except Exception as e:
        return {"error": f"求导失败: {e}"}


def compute_integral(
    expr: str,
    var: str = "x",
    lower: str | None = None,
    upper: str | None = None,
) -> dict[str, Any]:
    """不定积分(不传 lower/upper) 或 定积分(同时传 lower 与 upper)。"""
    try:
        e = _parse(expr)
        x = sp.symbols(var)
        if lower is None and upper is None:
            result = sp.integrate(e, x)
        else:
            if lower is None or upper is None:
                return {"error": "定积分需同时提供 lower 与 upper"}
            result = sp.integrate(e, (x, _parse(lower), _parse(upper)))
        return _fmt(sp.simplify(result))
    except Exception as e:
        return {"error": f"积分失败: {e}"}


def solve_equation(equation: str, var: str = "x") -> dict[str, Any]:
    """解方程或方程组。

    equation: 单个方程("x**2-1=0" 或 "x**2-1"), 或方程组的 JSON 列表字符串
              如: '["x+y-3", "x-y-1"]'
    var:     变量名, 多变量用逗号分隔, 如 "x,y"
    """
    try:
        variables = [sp.symbols(v.strip()) for v in var.split(",") if v.strip()]
        eqs: list[sp.Expr] = []
        try:
            parsed = json.loads(equation)
            if isinstance(parsed, list):
                src_list = parsed
            else:
                src_list = [equation]
        except (ValueError, TypeError):
            src_list = [equation]

        for src in src_list:
            if "=" in src:
                lhs, rhs = src.split("=", 1)
                eqs.append(sp.Eq(_parse(lhs), _parse(rhs)))
            else:
                eqs.append(_parse(src))

        solutions = sp.solve(eqs, variables, dict=True)
        return {
            "solutions_latex": [
                {str(k): sp.latex(v) for k, v in sol.items()} for sol in solutions
            ],
            "solutions_str": [
                {str(k): str(v) for k, v in sol.items()} for sol in solutions
            ],
        }
    except Exception as e:
        return {"error": f"求解失败: {e}"}


def simplify_expr(expr: str) -> dict[str, Any]:
    """化简表达式。"""
    try:
        e = _parse(expr)
        return _fmt(sp.simplify(e))
    except Exception as e:
        return {"error": f"化简失败: {e}"}


def compute_limit(expr: str, var: str = "x", point: str = "0", direction: str = "+") -> dict[str, Any]:
    """求极限。direction: '+', '-', 或 '+-' (双侧)"""
    try:
        e = _parse(expr)
        x = sp.symbols(var)
        p = _parse(point) if point not in ("oo", "+oo", "inf") else sp.oo
        if point in ("-oo", "-inf"):
            p = -sp.oo
        result = sp.limit(e, x, p, direction)
        return _fmt(result)
    except Exception as e:
        return {"error": f"求极限失败: {e}"}


def matrix_ops(operation: str, matrix_a: str, matrix_b: str | None = None) -> dict[str, Any]:
    """矩阵运算。

    operation: 'det' / 'inv' / 'transpose' / 'eigen' / 'rank' / 'rref' / 'add' / 'mul'
    matrix_a:  Python 嵌套列表的字符串形式, 如 "[[1,2],[3,4]]"
    matrix_b:  仅在 add / mul 时需要
    """
    try:
        a = sp.Matrix(sp.sympify(matrix_a))
        if operation == "det":
            return _fmt(a.det())
        if operation == "inv":
            return _fmt(a.inv())
        if operation == "transpose":
            return _fmt(a.T)
        if operation == "rank":
            return {"result_str": str(a.rank())}
        if operation == "rref":
            rref, pivots = a.rref()
            return {
                "rref_latex": sp.latex(rref),
                "pivots": list(pivots),
            }
        if operation == "eigen":
            eigvals = a.eigenvals()
            return {
                "eigenvalues_latex": {sp.latex(k): v for k, v in eigvals.items()},
                "eigenvalues_str": {str(k): v for k, v in eigvals.items()},
            }
        if operation in ("add", "mul"):
            if matrix_b is None:
                return {"error": f"{operation} 需要 matrix_b"}
            b = sp.Matrix(sp.sympify(matrix_b))
            return _fmt(a + b if operation == "add" else a * b)
        return {"error": f"未知 operation: {operation}"}
    except Exception as e:
        return {"error": f"矩阵运算失败: {e}"}


def compute_series(expr: str, var: str = "x", point: str = "0", order: int = 6) -> dict[str, Any]:
    """泰勒级数展开。"""
    try:
        e = _parse(expr)
        x = sp.symbols(var)
        p = _parse(point)
        result = sp.series(e, x, p, int(order)).removeO()
        return _fmt(result)
    except Exception as e:
        return {"error": f"级数展开失败: {e}"}


def numeric_eval(expr: str, precision: int = 15) -> dict[str, Any]:
    """对表达式做数值估值, 如 sqrt(2), pi, sin(1), Sum(...) 等。"""
    try:
        e = _parse(expr)
        return {"result_str": str(sp.N(e, int(precision)))}
    except Exception as e:
        return {"error": f"数值求值失败: {e}"}


# ============================================================
# 注册表 & JSON Schema
# ============================================================

TOOL_REGISTRY = {
    "compute_derivative": compute_derivative,
    "compute_integral": compute_integral,
    "solve_equation": solve_equation,
    "simplify_expr": simplify_expr,
    "compute_limit": compute_limit,
    "matrix_ops": matrix_ops,
    "compute_series": compute_series,
    "numeric_eval": numeric_eval,
}


TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "compute_derivative",
            "description": "对数学表达式求导 (一阶或高阶)。用于验证手算的导数。",
            "parameters": {
                "type": "object",
                "properties": {
                    "expr": {"type": "string", "description": "SymPy 表达式, 如 'sin(x)*x**2', 不要带 LaTeX 反斜杠"},
                    "var": {"type": "string", "description": "自变量名, 默认 x", "default": "x"},
                    "order": {"type": "integer", "description": "求导阶数, 默认 1", "default": 1},
                },
                "required": ["expr"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "compute_integral",
            "description": "对表达式做不定积分或定积分。",
            "parameters": {
                "type": "object",
                "properties": {
                    "expr": {"type": "string", "description": "SymPy 表达式"},
                    "var": {"type": "string", "default": "x"},
                    "lower": {"type": "string", "description": "积分下限, 不传则做不定积分"},
                    "upper": {"type": "string", "description": "积分上限, 不传则做不定积分"},
                },
                "required": ["expr"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "solve_equation",
            "description": "解方程或方程组。equation 可以是单个等式字符串, 或 JSON 列表字符串。",
            "parameters": {
                "type": "object",
                "properties": {
                    "equation": {"type": "string", "description": "如 'x**2-1=0' 或 '[\"x+y-3\",\"x-y-1\"]'"},
                    "var": {"type": "string", "description": "变量名, 多变量用逗号分隔", "default": "x"},
                },
                "required": ["equation"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "simplify_expr",
            "description": "对一个表达式做代数化简。",
            "parameters": {
                "type": "object",
                "properties": {"expr": {"type": "string"}},
                "required": ["expr"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "compute_limit",
            "description": "求函数极限。",
            "parameters": {
                "type": "object",
                "properties": {
                    "expr": {"type": "string"},
                    "var": {"type": "string", "default": "x"},
                    "point": {"type": "string", "description": "趋向点, 无穷用 'oo' 或 '-oo'", "default": "0"},
                    "direction": {"type": "string", "description": "'+' / '-' / '+-'", "default": "+"},
                },
                "required": ["expr"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "matrix_ops",
            "description": "矩阵运算: det / inv / transpose / rank / rref / eigen / add / mul。",
            "parameters": {
                "type": "object",
                "properties": {
                    "operation": {
                        "type": "string",
                        "enum": ["det", "inv", "transpose", "rank", "rref", "eigen", "add", "mul"],
                    },
                    "matrix_a": {"type": "string", "description": "嵌套列表字符串, 如 '[[1,2],[3,4]]'"},
                    "matrix_b": {"type": "string", "description": "仅 add / mul 时需要"},
                },
                "required": ["operation", "matrix_a"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "compute_series",
            "description": "对表达式做泰勒级数展开。",
            "parameters": {
                "type": "object",
                "properties": {
                    "expr": {"type": "string"},
                    "var": {"type": "string", "default": "x"},
                    "point": {"type": "string", "default": "0"},
                    "order": {"type": "integer", "default": 6},
                },
                "required": ["expr"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "numeric_eval",
            "description": "对表达式做高精度数值求值, 用于得到小数近似值。",
            "parameters": {
                "type": "object",
                "properties": {
                    "expr": {"type": "string"},
                    "precision": {"type": "integer", "default": 15},
                },
                "required": ["expr"],
            },
        },
    },
]


def call_tool(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    """统一的工具分发入口。"""
    fn = TOOL_REGISTRY.get(name)
    if fn is None:
        return {"error": f"未知工具: {name}"}
    try:
        return fn(**arguments)
    except TypeError as e:
        return {"error": f"参数错误: {e}"}
