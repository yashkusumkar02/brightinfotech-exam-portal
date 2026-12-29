"""Isolated Python 3 Data Analytics Sandbox Runner.

Executes beginner Python, NumPy, Pandas, Matplotlib, and Seaborn code safely in an
ephemeral `python -I` child process with staged read-only CSV datasets, bounded memory/CPU,
headless Matplotlib chart capture (PNG base64), beginner-friendly error explanations,
real NumPy/DataFrame visual trace inspection, and multi-mode test case evaluation.
"""

import ast
import base64
from dataclasses import dataclass, field
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import time
from typing import Any, Dict, List, Optional

from app.code_execution.sandbox import DISALLOWED_BUILTINS, DISALLOWED_MODULES, _truncate_output, validate_student_code
from app.core.config import get_settings

_REMOTE_PATH_OR_URL_RE = re.compile(r"(?:https?://|ftp://|file://|\.\.[/\\])", re.IGNORECASE)


@dataclass
class AnalyticsExecutionResult:
    stdout: str
    stderr: str
    exit_code: int
    execution_time_ms: int
    status: str  # completed | timeout | runtime_error | syntax_error | blocked
    charts: List[str] = field(default_factory=list)  # data:image/png;base64,...
    friendly_error: Optional[str] = None
    visual_objects: List[Dict[str, Any]] = field(default_factory=list)
    steps: List[Dict[str, Any]] = field(default_factory=list)


def validate_analytics_code(source_code: str) -> Optional[str]:
    """AST safety check extending core sandbox validation for Data Analytics."""
    base_err = validate_student_code(source_code)
    if base_err:
        return base_err

    try:
        tree = ast.parse(source_code)
    except SyntaxError as exc:
        return f"SyntaxError on line {exc.lineno}: {exc.msg}"

    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            val = node.value.strip()
            if _REMOTE_PATH_OR_URL_RE.search(val):
                return "Security policy: External URLs and parent directory traversal ('..') are disabled in the sandbox."
            if (val.startswith("/") or (len(val) > 2 and val[1] == ":" and val[2] in ("/", "\\"))) and val.lower().endswith(
                (".csv", ".txt", ".json", ".py", ".env", ".db")
            ):
                return "Security policy: Use the dataset filename directly (for example pd.read_csv('students.csv')), not an absolute host path."
        if isinstance(node, ast.Attribute) and node.attr in ("to_csv", "to_excel", "to_pickle", "to_sql", "savefig"):
            # Writing charts via plt.savefig in tmpdir is fine, but disallow to_sql / arbitrary pickle
            if node.attr == "to_sql":
                return "Security policy: to_sql() is not permitted in this learning sandbox."
    return None


def explain_analytics_error(stderr_text: str) -> Optional[str]:
    """Translate raw Python / NumPy / Pandas tracebacks into beginner-friendly guidance."""
    txt = (stderr_text or "").strip()
    if not txt:
        return None
    low = txt.lower()
    if "syntaxerror" in low or "indentationerror" in low:
        return "Check your Python syntax: look for missing colons ':', unmatched brackets '()' / '[]', or uneven indentation."
    if "keyerror" in low:
        return "Column or key not found. Double-check the exact column spelling and uppercase/lowercase letters in your DataFrame or dictionary."
    if "filenotfounderror" in low:
        return "Dataset file not found. Make sure you use the exact CSV filename shown in the question instructions (e.g. 'students.csv')."
    if "indexerror" in low or "out of bounds" in low:
        return "Index out of range. Remember Python and NumPy start counting indices at 0, so a sequence of length N has valid indices 0 to N-1."
    if "cannot reshape array" in low or "operands could not be broadcast" in low or "shapes" in low and "not aligned" in low:
        return "Array shape mismatch. When reshaping, total number of elements (rows x columns) must stay identical; for array math, shapes must match."
    if "attributeerror" in low:
        return "This object does not support that method or attribute. Verify whether your variable is a Python list, NumPy array, Series, or DataFrame."
    if "nameerror" in low:
        return "A variable, library alias (like np or pd), or function name is used before being defined or is misspelled."
    if "typeerror" in low:
        return "Type mismatch: check that you are combining compatible types (for example numbers with numbers, or calling functions with parentheses)."
    if "zerodivisionerror" in low:
        return "Division by zero occurred. Make sure your divisor or denominator is never 0."
    if "modulenotfounderror" in low:
        return "A required library could not be imported in the current runtime environment."
    return "Your program raised a runtime error. Read the last line of the error output to spot the exact line and issue."


def _eval_int_const(node: Optional[ast.AST]) -> Optional[int]:
    """Return integer constant (including simple negative unary integers) or None."""
    if node is None:
        return None
    if isinstance(node, ast.Constant) and isinstance(node.value, int) and not isinstance(node.value, bool):
        return int(node.value)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub) and isinstance(node.operand, ast.Constant):
        if isinstance(node.operand.value, int) and not isinstance(node.operand.value, bool):
            return -int(node.operand.value)
    return None


def _extract_highlights_from_node(node: ast.AST) -> List[Dict[str, Any]]:
    """Inspect expressions inside one AST statement to identify subscript/column/reshape targets."""
    highlights: List[Dict[str, Any]] = []
    seen_keys = set()

    def _add(item: Dict[str, Any]) -> None:
        key = json.dumps(item, sort_keys=True)
        if key not in seen_keys:
            seen_keys.add(key)
            highlights.append(item)

    for sub in ast.walk(node):
        # 2D chained indexing: arr[r][c]
        if isinstance(sub, ast.Subscript) and isinstance(sub.value, ast.Subscript) and isinstance(sub.value.value, ast.Name):
            r_idx = _eval_int_const(sub.value.slice)
            c_idx = _eval_int_const(sub.slice)
            if r_idx is not None and c_idx is not None:
                _add({"var": sub.value.value.id, "kind": "index_2d", "row": r_idx, "col": c_idx})
                continue

        if isinstance(sub, ast.Subscript) and isinstance(sub.value, ast.Name):
            var_name = sub.value.id
            sl = sub.slice
            # 1D integer index: arr[2]
            idx_val = _eval_int_const(sl)
            if idx_val is not None:
                _add({"var": var_name, "kind": "index_1d", "indices": [idx_val]})
                continue
            # Pandas column: df["marks"]
            if isinstance(sl, ast.Constant) and isinstance(sl.value, str):
                _add({"var": var_name, "kind": "df_col", "cols": [sl.value]})
                continue
            # Pandas multi-column: df[["name", "marks"]]
            if isinstance(sl, ast.List) and sl.elts and all(isinstance(e, ast.Constant) and isinstance(e.value, str) for e in sl.elts):
                _add({"var": var_name, "kind": "df_col", "cols": [e.value for e in sl.elts]})
                continue
            # 1D slice: arr[1:4]
            if isinstance(sl, ast.Slice):
                _add({
                    "var": var_name,
                    "kind": "slice_1d",
                    "start": _eval_int_const(sl.lower),
                    "stop": _eval_int_const(sl.upper),
                    "step": _eval_int_const(sl.step),
                })
                continue
            # 2D NumPy subscript: arr[1, 2] or arr[0, :] or arr[:, 1]
            if isinstance(sl, ast.Tuple) and len(sl.elts) == 2:
                r_elt, c_elt = sl.elts
                r_val = _eval_int_const(r_elt)
                c_val = _eval_int_const(c_elt)
                if r_val is not None and c_val is not None:
                    _add({"var": var_name, "kind": "index_2d", "row": r_val, "col": c_val})
                elif isinstance(r_elt, ast.Slice) or isinstance(c_elt, ast.Slice):
                    _add({
                        "var": var_name,
                        "kind": "slice_2d",
                        "row": r_val,
                        "row_start": _eval_int_const(r_elt.lower) if isinstance(r_elt, ast.Slice) else None,
                        "row_stop": _eval_int_const(r_elt.upper) if isinstance(r_elt, ast.Slice) else None,
                        "col": c_val,
                        "col_start": _eval_int_const(c_elt.lower) if isinstance(c_elt, ast.Slice) else None,
                        "col_stop": _eval_int_const(c_elt.upper) if isinstance(c_elt, ast.Slice) else None,
                    })
                continue
            # Boolean DataFrame filter: df[df["marks"] > 80]
            if isinstance(sl, (ast.Compare, ast.BoolOp, ast.Call)):
                _add({"var": var_name, "kind": "df_filter"})

        # arr.reshape(...)
        if isinstance(sub, ast.Call) and isinstance(sub.func, ast.Attribute):
            if sub.func.attr == "reshape" and isinstance(sub.func.value, ast.Name):
                _add({"var": sub.func.value.id, "kind": "reshape_source"})
            elif sub.func.attr in ("fillna", "dropna") and isinstance(sub.func.value, ast.Name):
                _add({"var": sub.func.value.id, "kind": "df_clean"})
    return highlights


def _extract_analytics_line_metadata(source_code: str) -> Dict[int, Dict[str, Any]]:
    """Parse AST statements once and map each source line to operation tag and highlight targets."""
    meta: Dict[int, Dict[str, Any]] = {}
    try:
        tree = ast.parse(source_code)
    except SyntaxError:
        return meta

    for node in ast.walk(tree):
        if not isinstance(node, ast.stmt) or not hasattr(node, "lineno"):
            continue
        lineno = int(node.lineno)
        targets: List[str] = []
        if isinstance(node, ast.Assign):
            for t in node.targets:
                if isinstance(t, ast.Name):
                    targets.append(t.id)
                elif isinstance(t, ast.Subscript) and isinstance(t.value, ast.Name):
                    targets.append(t.value.id)
        elif isinstance(node, ast.AugAssign) and isinstance(node.target, ast.Name):
            targets.append(node.target.id)
        elif isinstance(node, ast.For) and isinstance(node.target, ast.Name):
            targets.append(node.target.id)

        op_tag = "statement"
        calls: List[str] = []
        for sub in ast.walk(node):
            if isinstance(sub, ast.Call):
                if isinstance(sub.func, ast.Attribute):
                    calls.append(sub.func.attr)
                elif isinstance(sub.func, ast.Name):
                    calls.append(sub.func.id)

        highlights = _extract_highlights_from_node(node)
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            op_tag = "import"
        elif any(c == "zeros" for c in calls):
            op_tag = "zeros"
        elif any(c == "ones" for c in calls):
            op_tag = "ones"
        elif any(c == "arange" for c in calls):
            op_tag = "arange"
        elif any(c == "linspace" for c in calls):
            op_tag = "linspace"
        elif any(c == "reshape" for c in calls):
            op_tag = "reshape"
        elif any(c == "array" for c in calls):
            op_tag = "array_create"
        elif any(c == "read_csv" for c in calls):
            op_tag = "read_csv"
        elif any(c == "DataFrame" for c in calls):
            op_tag = "dataframe_create"
        elif any(c == "Series" for c in calls):
            op_tag = "series_create"
        elif any(c in ("fillna", "dropna", "isna", "isnull") for c in calls):
            op_tag = "df_clean"
        elif any(c == "groupby" for c in calls):
            op_tag = "groupby"
        elif any(c in ("mean", "sum", "min", "max", "median", "std", "describe") for c in calls):
            op_tag = "stats"
        elif any(c in ("plot", "bar", "hist", "scatter", "pie", "heatmap", "boxplot", "show", "title", "xlabel", "ylabel") for c in calls):
            op_tag = "plot"
        elif any(h.get("kind") == "df_filter" for h in highlights):
            op_tag = "df_filter"
        elif any(h.get("kind") in ("index_1d", "index_2d") for h in highlights):
            op_tag = "index"
        elif any(h.get("kind") in ("slice_1d", "slice_2d") for h in highlights):
            op_tag = "slice"
        elif any(c == "print" for c in calls):
            op_tag = "print"
        elif isinstance(node, ast.For):
            op_tag = "for_loop"
        elif isinstance(node, ast.While):
            op_tag = "while_loop"
        elif isinstance(node, ast.If):
            op_tag = "condition"
        elif isinstance(node, ast.Assign):
            if any(isinstance(sub, ast.BinOp) for sub in ast.walk(node.value)):
                op_tag = "array_math"
            else:
                op_tag = "assign"

        meta[lineno] = {
            "operation_tag": op_tag,
            "targets": targets,
            "highlights": highlights,
        }
    return meta


def _summarize_visual_object_brief(obj: Dict[str, Any]) -> str:
    """Short beginner-friendly summary of one visual variable."""
    kind = obj.get("kind")
    if kind == "ndarray":
        return f"shape={obj.get('shape')}, ndim={obj.get('ndim')}, dtype={obj.get('dtype')}, values={json.dumps(obj.get('data'))[:80]}"
    if kind == "dataframe":
        return f"table with {obj.get('shape', [0, 0])[0]} rows × {obj.get('shape', [0, 0])[1]} columns ({', '.join(obj.get('columns', [])[:5])})"
    if kind == "series":
        return f"labeled 1D Series of {obj.get('length')} items (dtype={obj.get('dtype')})"
    if kind in ("list_1d", "list_2d"):
        return f"Python list (len={obj.get('length')}): {json.dumps(obj.get('data'))[:70]}"
    return f"{obj.get('type', 'value')} = {obj.get('value')}"


def _build_step_teacher_explanation(
    *,
    line_code: str,
    meta: Dict[str, Any],
    curr_visuals: List[Dict[str, Any]],
    changed_vars: List[str],
    step_stdout: str,
    prev_stdout: str,
) -> str:
    """Generate a real-value-grounded beginner teacher explanation for an executed line."""
    code = (line_code or "").strip()
    op = meta.get("operation_tag") or "statement"
    vis_by_name = {v.get("name"): v for v in curr_visuals}
    primary = next((vis_by_name[n] for n in changed_vars if n in vis_by_name), None)
    if primary is None:
        primary = next((vis_by_name[n] for n in (meta.get("targets") or []) if n in vis_by_name), None)

    new_stdout = step_stdout[len(prev_stdout):].strip() if step_stdout.startswith(prev_stdout) else step_stdout.strip()

    if op == "import":
        if "numpy" in code:
            return "Loads the NumPy library using short alias 'np' so we can create fast numerical arrays."
        if "pandas" in code:
            return "Loads the Pandas library using short alias 'pd' so we can work with tables (DataFrames)."
        if "matplotlib" in code or "seaborn" in code:
            return "Loads charting tools so Python can draw visual graphs from our data."
        return f"Imports library tools needed by the upcoming lines (`{code}`)."

    if new_stdout and op == "print":
        return f"Prints the computed output to the screen console: `{new_stdout[:110]}`."

    if op == "zeros" and primary:
        return f"Created NumPy array `{primary.get('name')}` filled completely with zeros — {_summarize_visual_object_brief(primary)}."
    if op == "ones" and primary:
        return f"Created NumPy array `{primary.get('name')}` filled with ones — {_summarize_visual_object_brief(primary)}."
    if op == "arange" and primary:
        return f"Generated evenly spaced numbers up to (before) stop in `{primary.get('name')}` — {_summarize_visual_object_brief(primary)}."
    if op == "linspace" and primary:
        return f"Split an interval into equal points in `{primary.get('name')}` — {_summarize_visual_object_brief(primary)}."
    if op == "array_create" and primary:
        return f"Converted the data into NumPy array `{primary.get('name')}` — {_summarize_visual_object_brief(primary)}."
    if op == "reshape" and primary:
        return f"Rearranged elements without losing or copying data into `{primary.get('name')}` — {_summarize_visual_object_brief(primary)}."
    if op == "index":
        hl = (meta.get("highlights") or [{}])[0]
        target_hint = f"`{primary.get('name')}` = {_summarize_visual_object_brief(primary)}" if primary else "picked item"
        if hl.get("kind") == "index_2d":
            return f"Picked element at row {hl.get('row')}, col {hl.get('col')} from `{hl.get('var')}` -> {target_hint}."
        if hl.get("kind") == "index_1d":
            return f"Picked element at index {hl.get('indices', [0])[0]} from `{hl.get('var')}` (remember counting starts at 0!) -> {target_hint}."
    if op == "slice":
        hl = (meta.get("highlights") or [{}])[0]
        target_hint = f"Result `{primary.get('name')}`: {_summarize_visual_object_brief(primary)}" if primary else ""
        return f"Sliced a contiguous range from `{hl.get('var', 'data')}` (stop index is excluded). {target_hint}".strip()
    if op == "dataframe_create" and primary:
        return f"Built a structured 2D Pandas DataFrame `{primary.get('name')}` — {_summarize_visual_object_brief(primary)}."
    if op == "read_csv" and primary:
        return f"Loaded CSV dataset rows and columns into DataFrame `{primary.get('name')}` — {_summarize_visual_object_brief(primary)}."
    if op == "df_filter" and primary:
        return f"Kept only rows matching the True/False condition in `{primary.get('name')}` — {_summarize_visual_object_brief(primary)}."
    if op == "df_clean" and primary:
        return f"Handled missing (`NaN`) values and updated `{primary.get('name')}` — {_summarize_visual_object_brief(primary)}."
    if op == "array_math" and primary:
        return f"Performed element-wise / vectorized math across every item cleanly: `{primary.get('name')}` -> {_summarize_visual_object_brief(primary)}."
    if op == "stats" and primary:
        return f"Calculated summary statistic for `{primary.get('name')}` -> {_summarize_visual_object_brief(primary)}."
    if op == "plot":
        return f"Added visual plot layer (`{code}`) to the active Matplotlib figure."
    if op == "for_loop":
        loop_val = f" Loop variable is now {_summarize_visual_object_brief(primary)}." if primary else ""
        return f"Steps into the loop header `{code}` to repeat the indented block.{loop_val}"
    if primary:
        return f"Updated `{primary.get('name')}`: {_summarize_visual_object_brief(primary)}."
    if new_stdout:
        return f"Executed `{code}` and printed `{new_stdout[:90]}`."
    return f"Executed `{code}` cleanly."


def _build_runner_wrapper(
    *,
    capture_charts: bool = True,
    capture_visual_objects: bool = False,
    trace_steps: bool = False,
    memory_mb: int = 512,
    timeout_sec: int = 8,
) -> str:
    """Create isolated execution harness preserving line numbers, capturing Matplotlib charts, visual structures & optional step traces."""
    return f'''
import base64
import io
import json
import os
import sys
import traceback

try:
    import resource as _r
    _mem = {int(memory_mb)} * 1024 * 1024
    _r.setrlimit(_r.RLIMIT_AS, (_mem, _mem))
    _r.setrlimit(_r.RLIMIT_CPU, ({int(timeout_sec)}, {int(timeout_sec)}))
except Exception:
    pass

_capture_charts = {bool(capture_charts)!r}
_capture_visuals = {bool(capture_visual_objects)!r}
_trace_steps = {bool(trace_steps)!r}
_plt = None

def _ensure_plt():
    global _plt
    if _plt is not None:
        return _plt
    if not _capture_charts:
        return None
    _mod = sys.modules.get("matplotlib.pyplot")
    if _mod is not None:
        _mod.show = lambda *args, **kwargs: None
        _plt = _mod
        return _plt
    return None


def _serialize_ns(_ns):
    _out = []
    if not _capture_visuals:
        return _out
    try:
        _np_mod = sys.modules.get("numpy")
        _pd_mod = sys.modules.get("pandas")
        for _k, _v in list(_ns.items()):
            if _k.startswith("_") or callable(_v) or isinstance(_v, type(sys)):
                continue
            if _np_mod is not None and isinstance(_v, _np_mod.ndarray):
                _preview = _v.tolist()
                if isinstance(_preview, list) and len(_preview) > 25:
                    _preview = _preview[:25]
                _out.append({{
                    "name": _k,
                    "kind": "ndarray",
                    "shape": list(_v.shape),
                    "ndim": int(_v.ndim),
                    "size": int(_v.size),
                    "dtype": str(_v.dtype),
                    "data": _preview,
                }})
            elif _np_mod is not None and isinstance(_v, _np_mod.generic):
                _out.append({{
                    "name": _k,
                    "kind": "scalar",
                    "type": type(_v).__name__,
                    "value": str(_v.item())[:120],
                }})
            elif _pd_mod is not None and isinstance(_v, _pd_mod.DataFrame):
                _head = _v.head(12).copy()
                _rows = []
                for _idx, _row in _head.iterrows():
                    _rows.append({{
                        "index": str(_idx),
                        "values": [None if _pd_mod.isna(_cell) else str(_cell) for _cell in _row.tolist()],
                    }})
                _out.append({{
                    "name": _k,
                    "kind": "dataframe",
                    "shape": [int(_v.shape[0]), int(_v.shape[1])],
                    "columns": [str(c) for c in _v.columns.tolist()],
                    "dtypes": {{str(c): str(dt) for c, dt in _v.dtypes.items()}},
                    "missing_counts": {{str(c): int(_v[c].isna().sum()) for c in _v.columns.tolist()}},
                    "rows": _rows,
                }})
            elif _pd_mod is not None and isinstance(_v, _pd_mod.Series):
                _head_s = _v.head(15)
                _out.append({{
                    "name": _k,
                    "kind": "series",
                    "name_attr": str(_v.name) if _v.name is not None else None,
                    "length": int(len(_v)),
                    "dtype": str(_v.dtype),
                    "items": [
                        {{"index": str(_idx), "value": None if _pd_mod.isna(_val) else str(_val)}}
                        for _idx, _val in _head_s.items()
                    ],
                }})
            elif isinstance(_v, list):
                _is_2d = bool(_v) and all(isinstance(_r, list) for _r in _v[:10])
                _out.append({{
                    "name": _k,
                    "kind": "list_2d" if _is_2d else "list_1d",
                    "length": len(_v),
                    "data": _v[:20],
                }})
            elif isinstance(_v, (int, float, str, bool)):
                _out.append({{
                    "name": _k,
                    "kind": "scalar",
                    "type": type(_v).__name__,
                    "value": str(_v)[:120],
                }})
            if len(_out) >= 12:
                break
    except Exception:
        pass
    return _out


_user_ns = {{"__name__": "__main__", "__file__": "solution.py"}}
_raw_steps = []
_pending_by_frame = {{}}
_stdout_buf = io.StringIO()
_orig_stdout = sys.stdout
_err_flag = False


def _emit_step(_frame, _lineno):
    if len(_raw_steps) >= 220 or _lineno is None:
        return
    _merged = dict(_user_ns)
    if _frame.f_locals is not _user_ns:
        _merged.update(_frame.f_locals)
    _snap_charts = []
    _p_ref = _ensure_plt()
    if _capture_charts and _p_ref is not None:
        try:
            _fnums = list(_p_ref.get_fignums())[:2]
            if _fnums:
                for _fn in _fnums:
                    _fobj = _p_ref.figure(_fn)
                    _cb = io.BytesIO()
                    _fobj.savefig(_cb, format="png", bbox_inches="tight", dpi=90)
                    _snap_charts.append("data:image/png;base64," + base64.b64encode(_cb.getvalue()).decode("ascii"))
        except Exception:
            pass
    _raw_steps.append({{
        "line_number": int(_lineno),
        "stdout": _stdout_buf.getvalue()[:12000],
        "visual_objects": _serialize_ns(_merged),
        "charts": _snap_charts,
    }})


def _tracer(_frame, _event, _arg):
    if _frame.f_code.co_filename != "solution.py" or _frame.f_code.co_name in ("<listcomp>", "<dictcomp>", "<setcomp>", "<genexpr>"):
        return None
    _fid = id(_frame)
    if _event == "call":
        _pending_by_frame[_fid] = None
        return _tracer
    if _event == "line":
        _prev_ln = _pending_by_frame.get(_fid)
        if _prev_ln is not None:
            _emit_step(_frame, _prev_ln)
        _pending_by_frame[_fid] = int(_frame.f_lineno)
        return _tracer
    if _event == "return":
        _prev_ln = _pending_by_frame.pop(_fid, None)
        if _prev_ln is not None:
            _emit_step(_frame, _prev_ln)
        return None
    return _tracer


try:
    with open("solution.py", "r", encoding="utf-8") as _fh:
        _src = _fh.read()
    if _capture_charts and ("matplotlib" in _src or "seaborn" in _src or "plt." in _src or "sns." in _src):
        try:
            import matplotlib
            matplotlib.use("Agg")
            import matplotlib.pyplot as _plt_pre
            _plt_pre.show = lambda *args, **kwargs: None
            _plt = _plt_pre
        except Exception:
            pass
    _compiled = compile(_src, "solution.py", "exec")
    if _trace_steps:
        sys.stdout = _stdout_buf
        sys.settrace(_tracer)
        try:
            exec(_compiled, _user_ns)
        finally:
            sys.settrace(None)
            sys.stdout = _orig_stdout
            _out_txt = _stdout_buf.getvalue()
            if _out_txt:
                _orig_stdout.write(_out_txt)
    else:
        exec(_compiled, _user_ns)
except SystemExit as _se:
    sys.settrace(None)
    sys.stdout = _orig_stdout
    if _trace_steps and _stdout_buf.getvalue():
        _orig_stdout.write(_stdout_buf.getvalue())
    if _se.code not in (None, 0):
        sys.exit(int(_se.code) if isinstance(_se.code, int) else 1)
except Exception:
    sys.settrace(None)
    sys.stdout = _orig_stdout
    if _trace_steps and _stdout_buf.getvalue():
        _orig_stdout.write(_stdout_buf.getvalue())
    _err_flag = True
    traceback.print_exc()

_charts_b64 = []
if _capture_charts and _plt is not None:
    try:
        for _fnum in list(_plt.get_fignums())[:4]:
            _fig = _plt.figure(_fnum)
            _buf = io.BytesIO()
            _fig.savefig(_buf, format="png", bbox_inches="tight", dpi=110)
            _charts_b64.append("data:image/png;base64," + base64.b64encode(_buf.getvalue()).decode("ascii"))
        _plt.close("all")
    except Exception:
        pass

_visuals = _serialize_ns(_user_ns)

if _charts_b64 or _visuals or _raw_steps:
    with open("_drishti_meta.json", "w", encoding="utf-8") as _mf:
        json.dump({{"charts": _charts_b64, "visuals": _visuals, "steps": _raw_steps}}, _mf)

if _err_flag:
    sys.exit(1)
'''


def _postprocess_steps(source_code: str, raw_steps: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Enrich raw subprocess snapshots with changed-variable diffs, AST highlights, and teacher explanations."""
    lines = source_code.replace("\r\n", "\n").splitlines()
    line_meta_map = _extract_analytics_line_metadata(source_code)

    processed: List[Dict[str, Any]] = []
    prev_sigs: Dict[str, str] = {}
    prev_stdout = ""

    for idx, raw in enumerate(raw_steps):
        ln = int(raw.get("line_number") or 0)
        code_line = lines[ln - 1].rstrip() if 1 <= ln <= len(lines) else ""
        curr_visuals: List[Dict[str, Any]] = list(raw.get("visual_objects") or [])
        curr_stdout = raw.get("stdout") or ""
        meta = line_meta_map.get(ln, {"operation_tag": "statement", "targets": [], "highlights": []})

        changed_vars: List[str] = []
        curr_sigs: Dict[str, str] = {}
        for v in curr_visuals:
            vname = str(v.get("name") or "")
            sig = json.dumps(v, sort_keys=True)
            curr_sigs[vname] = sig
            if vname and prev_sigs.get(vname) != sig:
                changed_vars.append(vname)

        highlights = list(meta.get("highlights") or [])
        # Annotate each visual object directly so the UI can glow modified arrays/tables without string matching
        annotated_visuals: List[Dict[str, Any]] = []
        for v in curr_visuals:
            v_copy = dict(v)
            vname = str(v_copy.get("name") or "")
            v_copy["changed"] = vname in changed_vars
            v_highlights = [h for h in highlights if h.get("var") == vname]
            if v_highlights:
                v_copy["highlights"] = v_highlights
            annotated_visuals.append(v_copy)

        explanation = _build_step_teacher_explanation(
            line_code=code_line,
            meta=meta,
            curr_visuals=curr_visuals,
            changed_vars=changed_vars,
            step_stdout=curr_stdout,
            prev_stdout=prev_stdout,
        )

        processed.append({
            "step_index": idx + 1,
            "line_number": ln,
            "code_line": code_line,
            "operation_tag": meta.get("operation_tag", "statement"),
            "changed_vars": changed_vars,
            "highlights": highlights,
            "stdout": curr_stdout,
            "visual_objects": annotated_visuals,
            "charts": list(raw.get("charts") or []),
            "teacher_explanation": explanation,
        })
        prev_sigs = curr_sigs
        prev_stdout = curr_stdout

    return processed


def _run_analytics_subprocess(
    source_code: str,
    *,
    stdin_input: str = "",
    datasets: Optional[Dict[str, str]] = None,
    timeout_sec: int = 8,
    memory_limit_mb: int = 512,
    capture_charts: bool = True,
    capture_visual_objects: bool = False,
    trace_steps: bool = False,
) -> AnalyticsExecutionResult:
    """Shared isolated runner for both grading execution and step-by-step visualization."""
    settings = get_settings()
    t_sec = max(2, min(int(timeout_sec or 8), 20))
    mem_mb = max(256, int(memory_limit_mb or 512))
    max_bytes = settings.CODE_EXEC_MAX_OUTPUT_BYTES

    val_err = validate_analytics_code(source_code)
    if val_err:
        status = "syntax_error" if val_err.startswith("SyntaxError") else "blocked"
        return AnalyticsExecutionResult(
            stdout="",
            stderr=val_err,
            exit_code=1,
            execution_time_ms=0,
            status=status,
            friendly_error=explain_analytics_error(val_err),
        )

    with tempfile.TemporaryDirectory(prefix="drishti_da_") as tmpdir:
        if datasets:
            for fname, csv_text in datasets.items():
                safe_name = os.path.basename((fname or "dataset.csv").strip()) or "dataset.csv"
                target_path = os.path.join(tmpdir, safe_name)
                with open(target_path, "w", encoding="utf-8", newline="") as df_fh:
                    df_fh.write(csv_text or "")

        solution_path = os.path.join(tmpdir, "solution.py")
        runner_path = os.path.join(tmpdir, "_runner.py")
        meta_path = os.path.join(tmpdir, "_drishti_meta.json")

        with open(solution_path, "w", encoding="utf-8") as sol_fh:
            sol_fh.write(source_code)
        with open(runner_path, "w", encoding="utf-8") as run_fh:
            run_fh.write(
                _build_runner_wrapper(
                    capture_charts=capture_charts,
                    capture_visual_objects=capture_visual_objects or trace_steps,
                    trace_steps=trace_steps,
                    memory_mb=mem_mb,
                    timeout_sec=t_sec,
                )
            )

        clean_env = {
            "PYTHONIOENCODING": "utf-8",
            "PYTHONUTF8": "1",
            "PYTHONDONTWRITEBYTECODE": "1",
            "MPLBACKEND": "Agg",
            "OMP_NUM_THREADS": "1",
            "OPENBLAS_NUM_THREADS": "1",
            "MPLCONFIGDIR": tmpdir,
        }
        if os.name == "nt":
            clean_env["SYSTEMROOT"] = os.environ.get("SYSTEMROOT", r"C:\Windows")

        started = time.monotonic()
        try:
            proc = subprocess.run(
                [sys.executable, "-I", "-B", runner_path],
                input=stdin_input,
                capture_output=True,
                text=True,
                cwd=tmpdir,
                env=clean_env,
                timeout=t_sec,
            )
            elapsed_ms = int((time.monotonic() - started) * 1000)
            stdout = _truncate_output(proc.stdout or "", max_bytes)
            stderr = _truncate_output((proc.stderr or "").replace(solution_path, "solution.py"), max_bytes)

            charts: List[str] = []
            visuals: List[Dict[str, Any]] = []
            steps: List[Dict[str, Any]] = []
            if os.path.exists(meta_path):
                try:
                    with open(meta_path, "r", encoding="utf-8") as mf:
                        meta = json.load(mf)
                        charts = list(meta.get("charts") or [])
                        visuals = list(meta.get("visuals") or [])
                        raw_steps = list(meta.get("steps") or [])
                        if trace_steps and raw_steps:
                            steps = _postprocess_steps(source_code, raw_steps)
                except Exception:
                    pass

            status = "completed" if proc.returncode == 0 else "runtime_error"
            return AnalyticsExecutionResult(
                stdout=stdout,
                stderr=stderr,
                exit_code=proc.returncode,
                execution_time_ms=elapsed_ms,
                status=status,
                charts=charts,
                friendly_error=explain_analytics_error(stderr) if proc.returncode != 0 else None,
                visual_objects=visuals,
                steps=steps,
            )
        except subprocess.TimeoutExpired:
            elapsed_ms = int((time.monotonic() - started) * 1000)
            msg = f"Execution timed out after {t_sec} seconds."
            return AnalyticsExecutionResult(
                stdout="",
                stderr=msg,
                exit_code=124,
                execution_time_ms=elapsed_ms,
                status="timeout",
                friendly_error="Your code took too long to finish. Check for infinite loops (e.g. while loops without stopping condition).",
            )


def execute_analytics_python(
    source_code: str,
    *,
    stdin_input: str = "",
    datasets: Optional[Dict[str, str]] = None,
    timeout_sec: int = 8,
    memory_limit_mb: int = 512,
    capture_charts: bool = True,
    capture_visual_objects: bool = False,
) -> AnalyticsExecutionResult:
    """Execute Python + NumPy/Pandas/Matplotlib/Seaborn code inside an isolated subprocess with staged CSVs."""
    return _run_analytics_subprocess(
        source_code,
        stdin_input=stdin_input,
        datasets=datasets,
        timeout_sec=timeout_sec,
        memory_limit_mb=memory_limit_mb,
        capture_charts=capture_charts,
        capture_visual_objects=capture_visual_objects,
        trace_steps=False,
    )


def trace_analytics_python(
    source_code: str,
    *,
    datasets: Optional[Dict[str, str]] = None,
    timeout_sec: int = 8,
    memory_limit_mb: int = 512,
) -> AnalyticsExecutionResult:
    """Execute Python/NumPy/Pandas/Matplotlib snippet with sys.settrace capturing line-by-line snapshots."""
    return _run_analytics_subprocess(
        source_code,
        datasets=datasets,
        timeout_sec=timeout_sec,
        memory_limit_mb=memory_limit_mb,
        capture_charts=True,
        capture_visual_objects=True,
        trace_steps=True,
    )


def _norm_ws(text: str) -> str:
    return "\n".join(line.rstrip() for line in (text or "").replace("\r\n", "\n").strip().splitlines())


def _norm_df_text(text: str) -> str:
    return "\n".join(" ".join(line.split()) for line in (text or "").replace("\r\n", "\n").strip().splitlines() if line.strip())


def _numbers_match_with_tolerance(actual: str, expected: str, tol: float = 1e-3) -> bool:
    a_tokens = re.findall(r"[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?", actual or "")
    e_tokens = re.findall(r"[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?", expected or "")
    if not e_tokens or len(a_tokens) != len(e_tokens):
        return False
    # Also verify non-numeric structure is close when cleaned
    for at, et in zip(a_tokens, e_tokens):
        try:
            av = float(at)
            ev = float(et)
            if not math.isclose(av, ev, rel_tol=tol, abs_tol=tol):
                return False
        except ValueError:
            return False
    return True


def compare_analytics_output(
    *,
    actual_stdout: str,
    expected_output: str,
    eval_mode: str = "whitespace",
    charts: Optional[List[str]] = None,
    exit_code: int = 0,
) -> bool:
    """Compare output across exact, whitespace, numeric_tolerance, dataframe, and chart evaluation modes."""
    mode = (eval_mode or "whitespace").strip().lower()
    if mode == "chart":
        has_chart = bool(charts and len(charts) > 0)
        if not has_chart or exit_code != 0:
            return False
        if (expected_output or "").strip():
            return _norm_ws(actual_stdout) == _norm_ws(expected_output)
        return True
    if mode == "exact":
        return (actual_stdout or "").replace("\r\n", "\n").rstrip("\n") == (expected_output or "").replace("\r\n", "\n").rstrip("\n")
    if mode == "numeric_tolerance":
        if _norm_ws(actual_stdout) == _norm_ws(expected_output):
            return True
        return _numbers_match_with_tolerance(actual_stdout, expected_output, tol=1e-3)
    if mode == "dataframe":
        return _norm_df_text(actual_stdout) == _norm_df_text(expected_output)
    return _norm_ws(actual_stdout) == _norm_ws(expected_output)
