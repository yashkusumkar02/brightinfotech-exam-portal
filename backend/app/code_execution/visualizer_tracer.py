"""Isolated Python 3 execution tracer powered by AST analysis + sys.settrace inside a sandboxed subprocess."""

import ast
from dataclasses import dataclass, field
import json
import os
import subprocess
import sys
import tempfile
import time
from typing import Any, Dict, List

from app.code_execution.sandbox import validate_student_code
from app.code_execution.teaching_engine import build_error_guide, build_teaching_steps

MAX_CODE_CHARS = 25000
MAX_TRACE_STEPS = 400
MAX_OUTPUT_BYTES = 16384
TRACE_MARKER = "___DRISHTI_TRACE_JSON___"


def _safe_unparse(node: ast.AST | None) -> str:
    if node is None:
        return ""
    try:
        return ast.unparse(node)
    except Exception:  # noqa: BLE001
        return ""


_BINOP_NAMES = {
    ast.Add: ("+", "Addition"),
    ast.Sub: ("-", "Subtraction"),
    ast.Mult: ("*", "Multiplication"),
    ast.Div: ("/", "Division"),
    ast.FloorDiv: ("//", "Floor Division"),
    ast.Mod: ("%", "Modulus (Remainder)"),
    ast.Pow: ("**", "Exponentiation"),
}


def analyze_python_concepts(source_code: str) -> Dict[str, Any]:
    """Extract educational Python concepts, loop/cond metadata, and line-level teaching AST hints."""
    concepts: List[str] = []
    loop_lines: Dict[int, str] = {}
    cond_lines: Dict[int, Dict[str, Any]] = {}
    ast_lines: Dict[int, Dict[str, Any]] = {}
    elif_linenos: set[int] = set()
    else_ranges: List[Dict[str, Any]] = []
    loop_ranges: List[Dict[str, Any]] = []

    def _add(tag: str) -> None:
        if tag not in concepts:
            concepts.append(tag)

    try:
        tree = ast.parse(source_code)
    except SyntaxError:
        return {
            "concepts": ["syntax_error"],
            "loop_lines": {},
            "cond_lines": {},
            "ast_lines": {},
            "else_ranges": [],
            "loop_ranges": [],
        }

    # First pass to identify elif nodes and else body line ranges cleanly
    for node in ast.walk(tree):
        if isinstance(node, ast.If) and node.orelse:
            if len(node.orelse) == 1 and isinstance(node.orelse[0], ast.If):
                elif_linenos.add(node.orelse[0].lineno)
            else:
                first_else = node.orelse[0]
                last_else = node.orelse[-1]
                else_ranges.append({
                    "if_line": node.lineno,
                    "start": getattr(first_else, "lineno", node.lineno),
                    "end": getattr(last_else, "end_lineno", getattr(last_else, "lineno", node.lineno)),
                    "expression": _safe_unparse(node.test),
                })

    def _record_line(lineno: int, info: Dict[str, Any]) -> None:
        if lineno not in ast_lines:
            ast_lines[lineno] = info

    def _walk_stmt(stmt: ast.stmt, enclosing_loops: List[Dict[str, Any]]) -> None:
        if isinstance(stmt, (ast.Assign, ast.AugAssign, ast.AnnAssign)):
            _add("variables")
            targets: List[str] = []
            val_node: ast.AST | None = getattr(stmt, "value", None)
            op_info = None
            is_subscript = False
            if isinstance(stmt, ast.Assign):
                for t in stmt.targets:
                    if isinstance(t, ast.Subscript):
                        is_subscript = True
                    targets.append(_safe_unparse(t))
            elif isinstance(stmt, ast.AugAssign):
                targets.append(_safe_unparse(stmt.target))
                op_sym, op_name = _BINOP_NAMES.get(type(stmt.op), ("op", "Operation"))
                op_info = {
                    "operator": op_sym,
                    "operator_name": op_name,
                    "left": _safe_unparse(stmt.target),
                    "right": _safe_unparse(stmt.value),
                    "augmented": True,
                }
            elif isinstance(stmt, ast.AnnAssign):
                targets.append(_safe_unparse(stmt.target))

            if isinstance(val_node, ast.BinOp):
                _add("arithmetic")
                op_sym, op_name = _BINOP_NAMES.get(type(val_node.op), ("op", "Operation"))
                op_info = {
                    "operator": op_sym,
                    "operator_name": op_name,
                    "left": _safe_unparse(val_node.left),
                    "right": _safe_unparse(val_node.right),
                    "augmented": False,
                }

            call_kind = None
            call_prompt = None
            if isinstance(val_node, ast.Call) and isinstance(val_node.func, ast.Name):
                if val_node.func.id == "input":
                    call_kind = "input"
                    call_prompt = _safe_unparse(val_node.args[0]) if val_node.args else ""

            _record_line(stmt.lineno, {
                "kind": "subscript_assign" if is_subscript else ("aug_assign" if isinstance(stmt, ast.AugAssign) else "assign"),
                "targets": targets,
                "value_expr": _safe_unparse(val_node),
                "op_info": op_info,
                "call_kind": call_kind,
                "call_prompt": call_prompt,
            })

        elif isinstance(stmt, ast.If):
            _add("conditionals")
            expr_txt = _safe_unparse(stmt.test)
            is_elif = stmt.lineno in elif_linenos
            cond_lines[stmt.lineno] = {"expression": expr_txt, "has_else": bool(stmt.orelse), "is_elif": is_elif}
            _record_line(stmt.lineno, {
                "kind": "elif" if is_elif else "if",
                "expression": expr_txt,
                "has_else": bool(stmt.orelse),
            })
            for sub in stmt.body:
                _walk_stmt(sub, enclosing_loops)
            for sub in stmt.orelse:
                _walk_stmt(sub, enclosing_loops)

        elif isinstance(stmt, ast.For):
            _add("for_loop")
            loop_lines[stmt.lineno] = "for"
            target_str = _safe_unparse(stmt.target)
            iter_str = _safe_unparse(stmt.iter)
            body_end = max([getattr(s, "end_lineno", s.lineno) for s in stmt.body], default=stmt.lineno)
            l_meta = {
                "kind": "for",
                "line": stmt.lineno,
                "end_line": body_end,
                "var": target_str,
                "iter_expr": iter_str,
                "depth": len(enclosing_loops) + 1,
                "parent_vars": [p["var"] for p in enclosing_loops],
            }
            loop_ranges.append(l_meta)
            if enclosing_loops:
                _add("nested_loops")
            _record_line(stmt.lineno, {
                "kind": "for_loop",
                "target": target_str,
                "iter_expr": iter_str,
                "depth": len(enclosing_loops) + 1,
                "parent_vars": [p["var"] for p in enclosing_loops],
                "body_start": stmt.body[0].lineno if stmt.body else stmt.lineno,
                "body_end": body_end,
            })
            for sub in stmt.body:
                _walk_stmt(sub, enclosing_loops + [l_meta])
            for sub in stmt.orelse:
                _walk_stmt(sub, enclosing_loops)

        elif isinstance(stmt, ast.While):
            _add("while_loop")
            loop_lines[stmt.lineno] = "while"
            cond_str = _safe_unparse(stmt.test)
            cond_lines[stmt.lineno] = {"expression": cond_str, "has_else": bool(stmt.orelse), "is_elif": False}
            body_end = max([getattr(s, "end_lineno", s.lineno) for s in stmt.body], default=stmt.lineno)
            l_meta = {
                "kind": "while",
                "line": stmt.lineno,
                "end_line": body_end,
                "var": "",
                "expression": cond_str,
                "depth": len(enclosing_loops) + 1,
                "parent_vars": [p["var"] for p in enclosing_loops],
            }
            loop_ranges.append(l_meta)
            if enclosing_loops:
                _add("nested_loops")
            _record_line(stmt.lineno, {
                "kind": "while_loop",
                "expression": cond_str,
                "depth": len(enclosing_loops) + 1,
                "body_start": stmt.body[0].lineno if stmt.body else stmt.lineno,
                "body_end": body_end,
            })
            for sub in stmt.body:
                _walk_stmt(sub, enclosing_loops + [l_meta])
            for sub in stmt.orelse:
                _walk_stmt(sub, enclosing_loops)

        elif isinstance(stmt, ast.FunctionDef):
            _add("functions")
            params = [a.arg for a in stmt.args.args]
            _record_line(stmt.lineno, {
                "kind": "function_def",
                "name": stmt.name,
                "params": params,
            })
            for sub in stmt.body:
                _walk_stmt(sub, enclosing_loops)

        elif isinstance(stmt, ast.Return):
            _record_line(stmt.lineno, {
                "kind": "return",
                "value_expr": _safe_unparse(stmt.value),
            })

        elif isinstance(stmt, ast.Expr):
            val = stmt.value
            if isinstance(val, ast.Call):
                if isinstance(val.func, ast.Name) and val.func.id == "print":
                    arg_exprs = [_safe_unparse(a) for a in val.args]
                    _record_line(stmt.lineno, {
                        "kind": "print",
                        "args": arg_exprs,
                        "has_binop": any(isinstance(a, ast.BinOp) for a in val.args),
                    })
                elif isinstance(val.func, ast.Attribute) and isinstance(val.func.value, ast.Name):
                    _record_line(stmt.lineno, {
                        "kind": "method_call",
                        "object_name": val.func.value.id,
                        "method": val.func.attr,
                        "args": [_safe_unparse(a) for a in val.args],
                    })
                else:
                    _record_line(stmt.lineno, {
                        "kind": "call",
                        "expr": _safe_unparse(val),
                    })

    for top_stmt in tree.body:
        _walk_stmt(top_stmt, [])

    for node in ast.walk(tree):
        if isinstance(node, (ast.Assign, ast.AugAssign, ast.AnnAssign)):
            _add("variables")
        elif isinstance(node, ast.BinOp):
            _add("arithmetic")
        elif isinstance(node, ast.List):
            _add("list")
        elif isinstance(node, ast.Tuple):
            _add("tuple")
        elif isinstance(node, ast.Set):
            _add("set")
        elif isinstance(node, ast.Dict):
            _add("dictionary")
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            if node.func.id == "list":
                _add("list")
            elif node.func.id == "tuple":
                _add("tuple")
            elif node.func.id == "set":
                _add("set")
            elif node.func.id == "dict":
                _add("dictionary")
            elif node.func.id == "print":
                _add("io_output")
            elif node.func.id == "input":
                _add("io_input")

    if not concepts:
        _add("basics")

    return {
        "concepts": concepts,
        "loop_lines": loop_lines,
        "cond_lines": cond_lines,
        "ast_lines": ast_lines,
        "else_ranges": else_ranges,
        "loop_ranges": loop_ranges,
    }


_RUNNER_TEMPLATE = r'''
import io
import json
import sys
import types

try:
    import resource as _r
    _mem = __MEM_LIMIT_BYTES__
    if hasattr(_r, "RLIMIT_DATA"):
        _r.setrlimit(_r.RLIMIT_DATA, (_mem, _mem))
    _r.setrlimit(_r.RLIMIT_CPU, (__CPU_LIMIT__, __CPU_LIMIT__))
except Exception:
    pass

SOURCE_CODE = __SOURCE_JSON__
STDIN_DATA = __STDIN_JSON__
MAX_STEPS = __MAX_STEPS__
LOOP_LINES = json.loads(__LOOP_LINES_JSON__)
COND_LINES = json.loads(__COND_LINES_JSON__)
MARKER = __MARKER_JSON__

source_lines = SOURCE_CODE.splitlines()
stdout_buf = io.StringIO()
sys.stdin = io.StringIO(STDIN_DATA)
sys.stdout = stdout_buf

steps = []
id_registry = {}
loop_counters = {}
active_frames = []
prev_scope_vars = {}
step_limit_hit = False
runtime_error = None

def _obj_ref(val):
    if val is None or isinstance(val, (bool, int, float, str)):
        return None
    oid = id(val)
    if oid not in id_registry:
        id_registry[oid] = f"obj_{len(id_registry) + 1}"
    return id_registry[oid]

def _safe_val(val, depth=0):
    if val is None or isinstance(val, (bool, int, float)):
        return val
    if isinstance(val, str):
        return val if len(val) <= 200 else val[:200] + "..."
    if depth >= 3:
        return repr(val)[:120]
    if isinstance(val, list):
        return [_safe_val(x, depth + 1) for x in val[:25]]
    if isinstance(val, tuple):
        return [_safe_val(x, depth + 1) for x in val[:25]]
    if isinstance(val, set):
        try:
            ordered = sorted(val, key=lambda x: str(x))
        except Exception:
            ordered = list(val)
        return [_safe_val(x, depth + 1) for x in ordered[:25]]
    if isinstance(val, dict):
        out = {}
        for k, v in list(val.items())[:25]:
            out[str(k)] = _safe_val(v, depth + 1)
        return out
    return repr(val)[:160]

def _serialize_scope(ns):
    snap = {}
    for k, v in ns.items():
        if k.startswith("__"):
            continue
        if isinstance(v, (types.ModuleType, types.FunctionType, types.BuiltinFunctionType)):
            continue
        if isinstance(v, type):
            continue
        tname = type(v).__name__
        length = None
        if isinstance(v, (str, list, tuple, set, dict)):
            length = len(v)
        rep = repr(v)
        if len(rep) > 180:
            rep = rep[:177] + "..."
        snap[k] = {
            "type": tname,
            "repr": rep,
            "value": _safe_val(v),
            "object_id": _obj_ref(v),
            "length": length,
        }
    return snap

def _capture_stack():
    stack = []
    for f_info in active_frames:
        stack.append({
            "frame_id": f_info["frame_id"],
            "caller_frame_id": f_info.get("caller_frame_id"),
            "caller_line": f_info.get("caller_line"),
            "function": f_info["function"],
            "call_signature": f_info.get("call_signature") or f_info["function"],
            "call_args": f_info.get("call_args") or [],
            "line": f_info["line"],
            "variables": dict(f_info["variables"]),
        })
    return stack

def _eval_condition(line_str, frame):
    meta = COND_LINES.get(str(line_str))
    if not meta or not meta.get("expression"):
        return None
    try:
        res = eval(meta["expression"], frame.f_globals, frame.f_locals)
        return {
            "expression": meta["expression"],
            "result": bool(res),
            "line": line_str,
        }
    except Exception:
        return {
            "expression": meta["expression"],
            "result": None,
            "line": line_str,
        }

def _record_step(frame, event, arg=None):
    global step_limit_hit
    if len(steps) >= MAX_STEPS:
        step_limit_hit = True
        raise RuntimeError(f"Execution stopped after {MAX_STEPS} trace steps (possible infinite loop).")

    lineno = frame.f_lineno
    fn_name = frame.f_code.co_name
    scope_key = (id(frame), fn_name)
    cur_vars = _serialize_scope(frame.f_locals if fn_name != "<module>" else frame.f_globals)
    prev_vars = prev_scope_vars.get(scope_key, {})

    created_vars = [k for k in cur_vars if k not in prev_vars]
    removed_vars = [k for k in prev_vars if k not in cur_vars]
    updated_vars = [
        k for k in cur_vars
        if k in prev_vars and (
            cur_vars[k]["repr"] != prev_vars[k]["repr"]
            or cur_vars[k]["type"] != prev_vars[k]["type"]
            or cur_vars[k]["object_id"] != prev_vars[k]["object_id"]
        )
    ]
    prev_scope_vars[scope_key] = cur_vars

    # Update active frame summary with caller/callee chain & argument signature
    frame_obj_id = id(frame)
    calling_info = None
    returning_info = None
    if event == "call":
        parent_info = active_frames[-1] if active_frames else None
        fid = "main" if fn_name == "<module>" else f"frame_{len(steps) + 1}_{frame_obj_id}"
        arg_count = getattr(frame.f_code, "co_argcount", 0)
        arg_names = list(getattr(frame.f_code, "co_varnames", ())[:arg_count])
        call_args = []
        for aname in arg_names:
            if aname in cur_vars:
                call_args.append({"name": aname, "repr": cur_vars[aname]["repr"]})
        if fn_name == "<module>":
            sig = "Main Block"
        elif call_args:
            sig = f"{fn_name}({', '.join(a['repr'] for a in call_args)})"
        else:
            sig = f"{fn_name}()"
        caller_line = frame.f_back.f_lineno if (frame.f_back and frame.f_back.f_code.co_filename == "<drishti_program>") else None
        new_frame = {
            "id": frame_obj_id,
            "frame_id": fid,
            "caller_frame_id": parent_info["frame_id"] if parent_info else None,
            "caller_line": caller_line,
            "function": fn_name,
            "call_signature": sig,
            "call_args": call_args,
            "line": lineno,
            "variables": cur_vars,
        }
        active_frames.append(new_frame)
        if fn_name != "<module>" and parent_info:
            calling_info = {
                "from_frame_id": parent_info["frame_id"],
                "from_function": parent_info["function"],
                "to_frame_id": fid,
                "to_signature": sig,
                "call_args": call_args,
                "caller_line": caller_line,
            }
    else:
        for idx in range(len(active_frames) - 1, -1, -1):
            if active_frames[idx]["id"] == frame_obj_id:
                active_frames[idx]["line"] = lineno
                active_frames[idx]["variables"] = cur_vars
                break
        if not active_frames:
            active_frames.append({
                "id": frame_obj_id,
                "frame_id": "main" if fn_name == "<module>" else f"frame_{frame_obj_id}",
                "caller_frame_id": None,
                "caller_line": None,
                "function": fn_name,
                "call_signature": "Main Block" if fn_name == "<module>" else f"{fn_name}()",
                "call_args": [],
                "line": lineno,
                "variables": cur_vars,
            })

    loop_info = None
    loop_kind = LOOP_LINES.get(str(lineno))
    if loop_kind and event == "line":
        lkey = f"{scope_key}:{lineno}"
        loop_counters[lkey] = loop_counters.get(lkey, 0) + 1
        loop_info = {"line": lineno, "kind": loop_kind, "iteration": loop_counters[lkey]}

    cond_info = _eval_condition(lineno, frame) if event == "line" else None

    src_text = source_lines[lineno - 1] if 1 <= lineno <= len(source_lines) else ""
    ret_val = None
    if event == "return":
        ret_val = _safe_val(arg)
        cur_frame_meta = next((af for af in reversed(active_frames) if af["id"] == frame_obj_id), None)
        if fn_name != "<module>" and cur_frame_meta:
            returning_info = {
                "from_frame_id": cur_frame_meta["frame_id"],
                "from_signature": cur_frame_meta.get("call_signature") or f"{fn_name}()",
                "to_frame_id": cur_frame_meta.get("caller_frame_id") or "main",
                "return_value": ret_val,
                "return_repr": repr(ret_val),
            }

    exc_info = None
    if event == "exception" and isinstance(arg, tuple) and len(arg) >= 2:
        exc_cls, exc_val = arg[0], arg[1]
        exc_info = {"type": getattr(exc_cls, "__name__", "Error"), "message": str(exc_val)}

    active_frame_meta = active_frames[-1] if active_frames else None
    steps.append({
        "step": len(steps) + 1,
        "line": lineno,
        "event": event,
        "function": fn_name,
        "active_frame_id": active_frame_meta["frame_id"] if active_frame_meta else "main",
        "source_line": src_text,
        "variables": cur_vars,
        "globals": _serialize_scope(frame.f_globals) if fn_name != "<module>" else cur_vars,
        "created_vars": created_vars,
        "updated_vars": updated_vars,
        "removed_vars": removed_vars,
        "changed_vars": list(dict.fromkeys(created_vars + updated_vars)),
        "call_stack": _capture_stack(),
        "calling": calling_info,
        "returning": returning_info,
        "loop_info": loop_info,
        "condition_info": cond_info,
        "return_value": ret_val,
        "exception": exc_info,
        "stdout": stdout_buf.getvalue()[:__MAX_OUT__],
    })

    if event == "return":
        for idx in range(len(active_frames) - 1, -1, -1):
            if active_frames[idx]["id"] == id(frame):
                active_frames.pop(idx)
                break
        prev_scope_vars.pop(scope_key, None)

def _tracer(frame, event, arg):
    if frame.f_code.co_filename != "<drishti_program>":
        return None
    if event in ("call", "line", "return", "exception"):
        _record_step(frame, event, arg)
    return _tracer

exec_globals = {"__name__": "__main__"}
try:
    compiled = compile(SOURCE_CODE, "<drishti_program>", "exec")
    sys.settrace(_tracer)
    exec(compiled, exec_globals, exec_globals)
except Exception as exc:
    runtime_error = {"type": type(exc).__name__, "message": str(exc)}
finally:
    sys.settrace(None)

payload = {
    "status": "timeout" if step_limit_hit else ("error" if runtime_error else "completed"),
    "error_type": runtime_error["type"] if runtime_error else None,
    "error_message": runtime_error["message"] if runtime_error else None,
    "stdout": stdout_buf.getvalue()[:__MAX_OUT__],
    "steps": steps,
}
sys.__stdout__.write("\n" + MARKER + json.dumps(payload) + "\n")
sys.__stdout__.flush()
'''


@dataclass
class TraceExecutionResult:
    status: str  # completed | error | timeout | syntax_error | blocked
    stdout: str
    error_type: str | None = None
    error_message: str | None = None
    error_line: int | None = None
    execution_time_ms: int = 0
    concepts: List[str] = field(default_factory=list)
    source_lines: List[str] = field(default_factory=list)
    steps: List[Dict[str, Any]] = field(default_factory=list)
    teaching_steps: List[Dict[str, Any]] = field(default_factory=list)
    error_guide: Dict[str, Any] | None = None


def trace_python_execution(
    source_code: str,
    stdin_input: str = "",
    *,
    timeout_sec: int = 4,
    memory_limit_mb: int = 128,
    max_steps: int = MAX_TRACE_STEPS,
) -> TraceExecutionResult:
    """Safely trace Python 3 code line-by-line inside an isolated subprocess using sys.settrace."""
    code = (source_code or "").replace("\r\n", "\n")
    src_lines = code.splitlines()

    if not code.strip():
        return TraceExecutionResult(
            status="syntax_error",
            stdout="",
            error_type="EmptyCodeError",
            error_message="Please enter Python code before running the visualizer.",
            source_lines=src_lines,
            error_guide=build_error_guide("syntax_error", "EmptyCodeError", "Please enter Python code.", 1, code),
        )
    if len(code) > MAX_CODE_CHARS:
        return TraceExecutionResult(
            status="blocked",
            stdout="",
            error_type="SecurityPolicyError",
            error_message="Code exceeds maximum allowed visualizer length (25 KB).",
            source_lines=src_lines,
            error_guide=build_error_guide("blocked", "SecurityPolicyError", "Code exceeds 25 KB.", 1, code),
        )

    policy_err = validate_student_code(code)
    if policy_err:
        is_syn = policy_err.startswith("SyntaxError") or policy_err.startswith("IndentationError")
        err_line = None
        err_type_name = "SyntaxError" if is_syn else "SecurityPolicyError"
        if is_syn:
            try:
                ast.parse(code)
            except IndentationError as exc:
                err_line = exc.lineno
                err_type_name = "IndentationError"
            except SyntaxError as exc:
                err_line = exc.lineno
                err_type_name = "SyntaxError"
        return TraceExecutionResult(
            status="syntax_error" if is_syn else "blocked",
            stdout="",
            error_type=err_type_name,
            error_message=policy_err,
            error_line=err_line,
            source_lines=src_lines,
            concepts=["syntax_error"] if is_syn else [],
            error_guide=build_error_guide(
                "syntax_error" if is_syn else "blocked",
                err_type_name,
                policy_err,
                err_line,
                code,
            ),
        )

    ast_meta = analyze_python_concepts(code)
    loop_json = json.dumps({str(k): v for k, v in ast_meta["loop_lines"].items()})
    cond_json = json.dumps({str(k): v for k, v in ast_meta["cond_lines"].items()})

    runner_src = (
        _RUNNER_TEMPLATE
        .replace("__MEM_LIMIT_BYTES__", str(max(64, int(memory_limit_mb)) * 1024 * 1024))
        .replace("__CPU_LIMIT__", str(max(2, int(timeout_sec))))
        .replace("__SOURCE_JSON__", json.dumps(code))
        .replace("__STDIN_JSON__", json.dumps(stdin_input or ""))
        .replace("__MAX_STEPS__", str(max(10, int(max_steps))))
        .replace("__LOOP_LINES_JSON__", json.dumps(loop_json))
        .replace("__COND_LINES_JSON__", json.dumps(cond_json))
        .replace("__MARKER_JSON__", json.dumps(TRACE_MARKER))
        .replace("__MAX_OUT__", str(MAX_OUTPUT_BYTES))
    )

    with tempfile.TemporaryDirectory(prefix="drishti_trace_") as tmpdir:
        runner_path = os.path.join(tmpdir, "trace_runner.py")
        with open(runner_path, "w", encoding="utf-8") as fh:
            fh.write(runner_src)

        clean_env = {
            "PYTHONIOENCODING": "utf-8",
            "PYTHONUTF8": "1",
            "PYTHONDONTWRITEBYTECODE": "1",
        }
        if os.name == "nt":
            clean_env["SYSTEMROOT"] = os.environ.get("SYSTEMROOT", r"C:\Windows")

        started = time.monotonic()
        try:
            proc = subprocess.run(
                [sys.executable, "-I", "-B", runner_path],
                capture_output=True,
                text=True,
                cwd=tmpdir,
                env=clean_env,
                timeout=timeout_sec,
            )
            elapsed_ms = int((time.monotonic() - started) * 1000)
        except subprocess.TimeoutExpired:
            elapsed_ms = int((time.monotonic() - started) * 1000)
            err_msg = f"Execution timed out after {timeout_sec} seconds."
            return TraceExecutionResult(
                status="timeout",
                stdout="",
                error_type="TimeLimitExceeded",
                error_message=err_msg,
                execution_time_ms=elapsed_ms,
                concepts=ast_meta["concepts"],
                source_lines=src_lines,
                error_guide=build_error_guide("timeout", "TimeLimitExceeded", err_msg, None, code),
            )

    raw_out = proc.stdout or ""
    marker_idx = raw_out.rfind(TRACE_MARKER)
    if marker_idx == -1:
        err_msg = (proc.stderr or "Python trace runner exited unexpectedly.").strip()
        return TraceExecutionResult(
            status="error",
            stdout="",
            error_type="ExecutionError",
            error_message=err_msg[:500],
            execution_time_ms=elapsed_ms,
            concepts=ast_meta["concepts"],
            source_lines=src_lines,
            error_guide=build_error_guide("error", "ExecutionError", err_msg[:500], None, code),
        )

    json_blob = raw_out[marker_idx + len(TRACE_MARKER) :].strip()
    try:
        parsed = json.loads(json_blob)
    except json.JSONDecodeError:
        return TraceExecutionResult(
            status="error",
            stdout="",
            error_type="TraceParseError",
            error_message="Failed to parse execution trace output.",
            execution_time_ms=elapsed_ms,
            concepts=ast_meta["concepts"],
            source_lines=src_lines,
            error_guide=build_error_guide("error", "TraceParseError", "Failed to parse trace.", None, code),
        )

    steps = list(parsed.get("steps") or [])
    err_line = None
    for st in reversed(steps):
        if st.get("event") == "exception" or st.get("exception"):
            err_line = st.get("line")
            break

    final_status = str(parsed.get("status") or "completed")
    final_err_type = parsed.get("error_type")
    final_err_msg = parsed.get("error_message")
    final_stdout = str(parsed.get("stdout") or "")
    teaching_steps = build_teaching_steps(code, ast_meta, steps)
    err_guide = build_error_guide(final_status, final_err_type, final_err_msg, err_line, code)

    return TraceExecutionResult(
        status=final_status,
        stdout=final_stdout,
        error_type=final_err_type,
        error_message=final_err_msg,
        error_line=err_line,
        execution_time_ms=elapsed_ms,
        concepts=ast_meta["concepts"],
        source_lines=src_lines,
        steps=steps,
        teaching_steps=teaching_steps,
        error_guide=err_guide,
    )
