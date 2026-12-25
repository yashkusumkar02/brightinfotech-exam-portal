"""Beginner-friendly Python Classroom Teaching Engine grounded 100% in AST + real execution traces."""

from __future__ import annotations

import ast
import re
from typing import Any, Dict, List, Optional

_FRIENDLY_TYPES = {
    "int": "Integer (Whole Number)",
    "float": "Decimal (Float)",
    "str": "Text (String)",
    "bool": "True / False (Boolean)",
    "list": "List",
    "tuple": "Tuple",
    "set": "Set",
    "dict": "Dictionary",
    "NoneType": "Empty (None)",
}


def friendly_type_name(py_type: str) -> str:
    return _FRIENDLY_TYPES.get(py_type, py_type or "Value")


def _substitute_vars(expr: str, vars_map: Dict[str, Dict[str, Any]]) -> str:
    """Replace known variable identifiers in an expression with their current values for readability."""
    if not expr:
        return ""
    out = expr
    for name in sorted(vars_map.keys(), key=len, reverse=True):
        val_repr = str(vars_map[name].get("repr", ""))
        if len(val_repr) <= 24:
            out = re.sub(rf"\b{re.escape(name)}\b", val_repr, out)
    return out


def _eval_safe_literal(expr: str, vars_map: Dict[str, Dict[str, Any]]) -> Optional[Any]:
    """Resolve simple literal or variable value from trace variables without running arbitrary code."""
    expr = (expr or "").strip()
    if expr in vars_map:
        return vars_map[expr].get("value")
    try:
        return ast.literal_eval(expr)
    except Exception:  # noqa: BLE001
        return None


def _resolve_range_sequence(iter_expr: str, vars_map: Dict[str, Dict[str, Any]]) -> Optional[List[Any]]:
    """Extract sequence items for range(...) or literal list/tuple/string to visualize for-loops clearly."""
    expr = (iter_expr or "").strip()
    if expr in vars_map and isinstance(vars_map[expr].get("value"), (list, tuple, str)):
        raw = vars_map[expr]["value"]
        return list(raw)[:15]
    try:
        node = ast.parse(expr, mode="eval").body
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "range":
            args = []
            for a in node.args:
                val = _eval_safe_literal(ast.unparse(a), vars_map)
                if not isinstance(val, int):
                    return None
                args.append(val)
            if 1 <= len(args) <= 3:
                seq = list(range(*args))
                return seq[:15]
        elif isinstance(node, (ast.List, ast.Tuple)):
            seq = ast.literal_eval(expr)
            if isinstance(seq, (list, tuple)):
                return list(seq)[:15]
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            return list(node.value)[:15]
    except Exception:  # noqa: BLE001
        return None
    return None


def _diff_variables(
    before_vars: Dict[str, Dict[str, Any]],
    after_vars: Dict[str, Dict[str, Any]],
) -> List[Dict[str, Any]]:
    changes: List[Dict[str, Any]] = []
    for name, meta in after_vars.items():
        if name not in before_vars:
            changes.append({
                "name": name,
                "before": None,
                "after": meta.get("repr"),
                "value": meta.get("value"),
                "type": meta.get("type"),
                "friendly_type": friendly_type_name(meta.get("type", "")),
                "status": "created",
            })
        elif (
            before_vars[name].get("repr") != meta.get("repr")
            or before_vars[name].get("type") != meta.get("type")
        ):
            changes.append({
                "name": name,
                "before": before_vars[name].get("repr"),
                "after": meta.get("repr"),
                "value": meta.get("value"),
                "type": meta.get("type"),
                "friendly_type": friendly_type_name(meta.get("type", "")),
                "status": "updated",
            })
        else:
            changes.append({
                "name": name,
                "before": meta.get("repr"),
                "after": meta.get("repr"),
                "value": meta.get("value"),
                "type": meta.get("type"),
                "friendly_type": friendly_type_name(meta.get("type", "")),
                "status": "unchanged",
            })
    return changes


def _preview_next_step(next_raw: Optional[Dict[str, Any]]) -> str:
    if not next_raw:
        return "Python has reached the end of your program and finishes cleanly."
    ev = next_raw.get("event")
    ln = next_raw.get("line")
    src = (next_raw.get("source_line") or "").strip()
    if ev == "call":
        return f"Next, Python enters the function `{next_raw.get('function', '')}()` starting on line {ln}."
    if ev == "return":
        fn = next_raw.get("function", "")
        if fn == "<module>":
            return "Next, Python finishes the program cleanly."
        return f"Next, `{fn}()` finishes and sends its answer back to where it was called."
    if src:
        return f"Next, Python will move to line {ln}: `{src}`."
    return f"Next, Python will move to line {ln}."


def _build_checkpoint(
    step_num: int,
    stmt: Dict[str, Any],
    before_vars: Dict[str, Dict[str, Any]],
    after_vars: Dict[str, Dict[str, Any]],
    cond_info: Optional[Dict[str, Any]],
    loop_info: Optional[Dict[str, Any]],
    sequence_vals: Optional[List[Any]],
    return_val: Any,
    event: str,
    fn_name: str,
) -> Optional[Dict[str, Any]]:
    kind = stmt.get("kind")

    if kind in ("if", "elif") and cond_info and cond_info.get("result") is not None:
        expr = cond_info.get("expression", "")
        res_bool = bool(cond_info.get("result"))
        sub = _substitute_vars(expr, before_vars)
        return {
            "id": f"cp-cond-{step_num}",
            "question": f"Look at the condition `{expr}` (with current values: `{sub}`). Will Python decide TRUE or FALSE?",
            "options": [
                "TRUE — enter this block",
                "FALSE — skip this block",
            ],
            "correct_index": 0 if res_bool else 1,
            "explanation": f"Because `{sub}` evaluates to {str(res_bool).upper()}, Python {'runs the indented lines inside this block' if res_bool else 'skips this block and checks the next branch'}.",
        }

    if kind == "for_loop" and loop_info and sequence_vals and loop_info.get("iteration", 0) == 1:
        count = len(sequence_vals)
        distractor_a = max(1, count - 1)
        distractor_b = count + 1
        opts = [f"{count} time{'s' if count != 1 else ''}", f"{distractor_a} time{'s' if distractor_a != 1 else ''}", f"{distractor_b} time{'s' if distractor_b != 1 else ''}"]
        return {
            "id": f"cp-for-{step_num}",
            "question": f"How many times will this `for` loop repeat over `{stmt.get('iter_expr', '')}`?",
            "options": opts,
            "correct_index": 0,
            "explanation": f"The sequence `{stmt.get('iter_expr', '')}` contains {count} item(s): {', '.join(repr(x) for x in sequence_vals[:8])}, so Python runs the loop {count} time(s).",
        }

    op_info = stmt.get("op_info")
    targets = stmt.get("targets") or []
    if op_info and targets and targets[0] in after_vars:
        target = targets[0]
        ans_repr = str(after_vars[target].get("repr"))
        ans_val = after_vars[target].get("value")
        if isinstance(ans_val, (int, float)) and not isinstance(ans_val, bool):
            d1 = repr(ans_val + 2)
            d2 = repr(ans_val - 1 if ans_val != 0 else 5)
            return {
                "id": f"cp-math-{step_num}",
                "question": f"After `{stmt.get('left', op_info.get('left'))} {op_info.get('operator')} {op_info.get('right')}` runs, what value will `{target}` store?",
                "options": [ans_repr, d1, d2],
                "correct_index": 0,
                "explanation": f"Python computes `{_substitute_vars(stmt.get('value_expr', op_info.get('left', '')), before_vars)}` = {ans_repr} and places it into the `{target}` box.",
            }

    if event == "return" and fn_name != "<module>" and return_val is not None:
        ret_str = repr(return_val)
        return {
            "id": f"cp-ret-{step_num}",
            "question": f"What value is `{fn_name}()` sending back right now?",
            "options": [ret_str, "None (nothing)", "0"],
            "correct_index": 0,
            "explanation": f"The `return` statement hands `{ret_str}` back to the line that called `{fn_name}()`.",
        }

    return None


def build_teaching_steps(
    source_code: str,
    ast_meta: Dict[str, Any],
    raw_steps: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Transform raw trace frames into beginner-friendly paired pre/post teaching steps."""
    if not raw_steps:
        return []

    ast_lines: Dict[int, Dict[str, Any]] = ast_meta.get("ast_lines") or {}
    else_ranges: List[Dict[str, Any]] = ast_meta.get("else_ranges") or []
    loop_ranges: List[Dict[str, Any]] = ast_meta.get("loop_ranges") or []

    # Skip internal `<module>` call/return scaffolding so Step 1 starts right on the student's first line
    effective_indices: List[int] = []
    for idx, step in enumerate(raw_steps):
        is_module_call = step.get("function") == "<module>" and step.get("event") == "call"
        is_module_return = step.get("function") == "<module>" and step.get("event") == "return"
        if is_module_call and step.get("exception") is None:
            continue
        if is_module_return and idx > 0 and step.get("exception") is None:
            continue
        effective_indices.append(idx)

    teaching_steps: List[Dict[str, Any]] = []
    checkpoints_added = 0
    max_checkpoints = 3

    for pos, raw_idx in enumerate(effective_indices):
        cur = raw_steps[raw_idx]
        after = raw_steps[raw_idx + 1] if raw_idx + 1 < len(raw_steps) else cur

        lineno = int(cur.get("line") or 0)
        event = str(cur.get("event") or "line")
        fn_name = str(cur.get("function") or "<module>")
        source_line = str(cur.get("source_line") or "")
        trimmed_src = source_line.strip()

        before_vars: Dict[str, Dict[str, Any]] = cur.get("variables") or {}
        cur_fid = cur.get("active_frame_id")
        # Only pull `after` directly when it belongs to the exact same call frame (crucial for recursion!)
        same_frame = (
            after.get("active_frame_id") == cur_fid
            if (cur_fid and after.get("active_frame_id"))
            else (after.get("function") == fn_name and after.get("event") != "call")
        )
        if same_frame:
            after_vars = after.get("variables") or before_vars
        elif cur.get("event") == "line" and after.get("event") == "call":
            # Calling a function from this line: find next step back in this exact frame
            after_vars = before_vars
            for probe in raw_steps[raw_idx + 1 :]:
                if (cur_fid and probe.get("active_frame_id") == cur_fid) or (
                    not cur_fid and probe.get("function") == fn_name and probe.get("event") != "call"
                ):
                    after_vars = probe.get("variables") or before_vars
                    break
        else:
            after_vars = before_vars

        before_stdout = str(cur.get("stdout") or "")
        after_stdout = str(after.get("stdout") or before_stdout)
        new_stdout = after_stdout[len(before_stdout) :] if after_stdout.startswith(before_stdout) else after_stdout

        var_changes = _diff_variables(before_vars, after_vars)
        created = [c["name"] for c in var_changes if c["status"] == "created"]
        updated = [c["name"] for c in var_changes if c["status"] == "updated"]

        stmt = ast_lines.get(lineno, {})
        kind = stmt.get("kind", "")
        loop_info = cur.get("loop_info")
        cond_info = cur.get("condition_info")

        # Detect if line falls inside an `else:` block
        in_else_block = next(
            (er for er in else_ranges if er["start"] <= lineno <= er["end"]),
            None,
        )
        # Detect enclosing loops for nested loop visualization
        enclosing_loops = [
            lr for lr in loop_ranges if lr["line"] <= lineno <= lr["end_line"]
        ]

        next_raw = raw_steps[effective_indices[pos + 1]] if pos + 1 < len(effective_indices) else None
        what_next = _preview_next_step(next_raw)

        # Default teaching template
        title = f"Running Line {lineno}"
        concept_badge = "Python Step"
        what_line_means = f"Python reads `{trimmed_src}` on line {lineno}."
        what_python_doing = f"Python executes `{trimmed_src}` inside `{fn_name if fn_name != '<module>' else 'the main program'}`."
        why_written = "Every line gives Python one clear instruction in order from top to bottom."
        what_happens_after = "Execution moves smoothly to the next step."
        real_world_example = "Like following steps one by one from a recipe."
        teacher_tip = "Notice how Python reads one line at a time unless a loop, condition, or function jumps to another line."
        visual_model: Dict[str, Any] = {"kind": "step_highlight", "line": lineno, "code": trimmed_src}
        seq_vals: Optional[List[Any]] = None

        if event == "exception" or cur.get("exception"):
            exc = cur.get("exception") or {}
            title = f"Error on Line {lineno}"
            concept_badge = "Error Encountered"
            what_line_means = f"Python tried to run `{trimmed_src}`, but ran into `{exc.get('type', 'Error')}`."
            what_python_doing = exc.get("message", "Something unexpected happened while running this line.")
            why_written = "Python stops immediately whenever an instruction cannot be completed safely."
            what_happens_after = "Check the Beginner Error Teacher card for how to fix it."
            real_world_example = "Like trying to divide a pizza among 0 people — Python doesn't allow impossible operations."
            teacher_tip = "Read the exact line number highlighted in red and inspect your variable values right before this step."
            visual_model = {
                "kind": "error",
                "error_type": exc.get("type", "Error"),
                "message": exc.get("message", ""),
                "line": lineno,
            }

        elif event == "call" and fn_name != "<module>":
            param_names = list((ast_lines.get(lineno) or {}).get("params") or before_vars.keys())
            param_pairs = [
                {"name": k, "value": before_vars[k].get("repr"), "type": friendly_type_name(before_vars[k].get("type", ""))}
                for k in before_vars
            ]
            title = f"Entering Function `{fn_name}()`"
            concept_badge = "Functions"
            args_txt = ", ".join(f"{p['name']} = {p['value']}" for p in param_pairs) or "no arguments"
            what_line_means = f"Python enters the `{fn_name}` function with {args_txt}."
            what_python_doing = f"Python creates a fresh local workspace for `{fn_name}()` and fills its parameter boxes."
            why_written = "Functions bundle reusable logic so we don't repeat the same code everywhere."
            what_happens_after = f"Now Python runs the lines inside `{fn_name}()` step by step."
            what_next = _preview_next_step(after)
            real_world_example = "Like calling a helper with ingredients (`arguments`), waiting for them to finish the dish (`return`)."
            teacher_tip = f"Variables created inside `{fn_name}()` stay private to this function call."
            visual_model = {
                "kind": "function_call",
                "function_name": fn_name,
                "parameters": param_pairs,
                "line": lineno,
            }

        elif event == "return" and fn_name != "<module>":
            ret_val = cur.get("return_value")
            ret_repr = repr(ret_val)
            title = f"Returning from `{fn_name}()`"
            concept_badge = "Functions"
            what_line_means = f"`{fn_name}()` finishes its job and hands back `{ret_repr}`."
            what_python_doing = f"Python exits `{fn_name}()`, carries `{ret_repr}` back to the caller line, and clears the temporary local workspace."
            why_written = "`return` sends the computed answer out of a function so the rest of the program can use it."
            what_happens_after = f"The caller receives `{ret_repr}` and continues from where it paused."
            real_world_example = "Like a vending machine dropping out your item after you press a button."
            teacher_tip = "Without `return`, a function sends back `None` (empty)."
            visual_model = {
                "kind": "function_return",
                "function_name": fn_name,
                "return_value": ret_repr,
                "line": lineno,
            }

        elif kind == "function_def":
            fname = stmt.get("name", "function")
            params = stmt.get("params") or []
            title = f"Defining Function `{fname}()`"
            concept_badge = "Functions"
            what_line_means = f"Python reads and remembers a reusable function named `{fname}`."
            what_python_doing = f"Python stores the recipe for `{fname}({', '.join(params)})` in memory. Notice it does NOT run the inside lines yet!"
            why_written = "We define a function first so we can call it later whenever we need it."
            what_happens_after = f"`{fname}` is now ready to be called anywhere below this line."
            real_world_example = "Like writing a recipe on an index card — cooking only starts when someone decides to make it."
            teacher_tip = "Python skips over the function body during `def` and only runs it when called by name."
            visual_model = {
                "kind": "function_def",
                "function_name": fname,
                "params": params,
                "line": lineno,
            }

        elif kind == "for_loop" or (loop_info and loop_info.get("kind") == "for"):
            var_name = stmt.get("target") or "item"
            iter_expr = stmt.get("iter_expr") or "sequence"
            seq_vals = _resolve_range_sequence(iter_expr, before_vars)
            iteration = (loop_info or {}).get("iteration", 1)
            next_line = int(next_raw.get("line") or 0) if next_raw else 0
            body_start = int(stmt.get("body_start") or lineno + 1)
            body_end = int(stmt.get("body_end") or lineno + 1)
            loop_completed = bool(next_raw is None or not (body_start <= next_line <= body_end))

            cur_loop_val = after_vars.get(var_name, {}).get("repr") if not loop_completed else None
            total_iters = len(seq_vals) if seq_vals else None
            remaining = max(0, total_iters - iteration) if (total_iters and not loop_completed) else 0

            is_nested = len(enclosing_loops) >= 2
            outer_meta = enclosing_loops[0] if is_nested else None
            outer_var = outer_meta.get("var") if outer_meta else None
            outer_val = before_vars.get(outer_var, {}).get("repr") if outer_var and outer_var in before_vars else None

            if loop_completed:
                title = "For Loop Finished"
                concept_badge = "Nested Loops" if is_nested else "For Loop"
                what_line_means = f"Python checks `{iter_expr}` and sees all items have been visited."
                what_python_doing = f"The `for` loop has completed every value in `{iter_expr}`, so Python stops repeating and exits the loop."
                why_written = "Every `for` loop automatically stops once there are no more items left."
                what_happens_after = "Python jumps past the indented loop body."
                teacher_tip = "A `for` loop never needs a manual counter update — Python moves to the next item automatically."
            else:
                title = f"For Loop — Iteration #{iteration}" + (" (Nested)" if is_nested else "")
                concept_badge = "Nested Loops" if is_nested else "For Loop"
                what_line_means = f"Python picks item #{iteration} from `{iter_expr}` and stores `{cur_loop_val}` into `{var_name}`."
                what_python_doing = f"The loop variable `{var_name}` now holds `{cur_loop_val}` for this round."
                why_written = "Loops let us repeat the same block of code cleanly for each item without copy-pasting."
                what_happens_after = f"`{var_name}` = `{cur_loop_val}`. Now Python enters the indented loop body."
                teacher_tip = (
                    "In nested loops, the inner loop finishes all of its turns for every single turn of the outer loop!"
                    if is_nested
                    else f"`range(start, stop)` includes `start` and stops right before `stop`."
                )

            real_world_example = "Like calling attendance row by row: each student gets a turn, then the list finishes."
            visual_model = {
                "kind": "for_loop",
                "loop_var": var_name,
                "iter_expr": iter_expr,
                "sequence_values": [repr(v) for v in seq_vals] if seq_vals is not None else [],
                "iteration": iteration,
                "current_value": cur_loop_val,
                "total_iterations": total_iters,
                "remaining_iterations": remaining,
                "completed": loop_completed,
                "is_nested": is_nested,
                "outer_var": outer_var,
                "outer_value": outer_val,
            }

        elif kind == "while_loop" or (loop_info and loop_info.get("kind") == "while"):
            expr = stmt.get("expression") or (cond_info or {}).get("expression", "")
            sub_expr = _substitute_vars(expr, before_vars)
            cond_res = (cond_info or {}).get("result")
            iteration = (loop_info or {}).get("iteration", 1)
            is_true = cond_res is True
            title = "While Loop Stopped" if cond_res is False else f"While Loop — Check #{iteration}"
            concept_badge = "While Loop"
            what_line_means = f"Python checks whether `{expr}` (currently `{sub_expr}`) is TRUE or FALSE."
            if is_true:
                what_python_doing = f"`{sub_expr}` is TRUE! So Python goes inside the loop body for round #{iteration}."
                what_happens_after = "After running the indented body, Python will jump right back to this `while` line to check again."
            else:
                what_python_doing = f"`{sub_expr}` is FALSE! So Python stops the `while` loop immediately."
                what_happens_after = "Python skips the loop body and moves to whatever follows after the loop."
            why_written = "`while` loops keep repeating as long as a condition stays true."
            real_world_example = "Like checking 'Is my bottle still under 1 liter? Keep pouring.' When full, you stop."
            teacher_tip = "Always update the variable inside a `while` loop so the condition eventually becomes FALSE!"
            visual_model = {
                "kind": "while_loop",
                "condition": expr,
                "evaluated_condition": sub_expr,
                "condition_result": cond_res,
                "iteration": iteration,
                "completed": cond_res is False,
            }

        elif kind in ("if", "elif") and cond_info:
            expr = cond_info.get("expression", stmt.get("expression", ""))
            sub_expr = _substitute_vars(expr, before_vars)
            res_bool = cond_info.get("result")
            kw = "elif" if kind == "elif" else "if"
            title = f"Checking `{kw}` Condition"
            concept_badge = "Conditionals (if / else)"
            what_line_means = f"Python tests whether `{expr}` is TRUE or FALSE."
            what_python_doing = f"Substituting current variable values gives `{sub_expr}` → Python evaluates this as **{str(res_bool).upper()}**."
            why_written = "Conditions let your program make smart decisions instead of doing the exact same thing every time."
            if res_bool is True:
                what_happens_after = f"Because it is TRUE, Python enters this `{kw}` block!"
            else:
                what_happens_after = (
                    "Because it is FALSE, Python skips this block and checks the next `elif`/`else` branch."
                    if cond_info.get("has_else")
                    else "Because it is FALSE and there is no `else`, Python skips this block."
                )
            real_world_example = "Like a traffic decision: IF the signal is green, drive; ELSE, stop."
            teacher_tip = "Double equals `==` checks equality; single equals `=` stores a value in a box."
            visual_model = {
                "kind": "conditional",
                "keyword": kw,
                "expression": expr,
                "evaluated_expression": sub_expr,
                "result": res_bool,
                "has_else": bool(cond_info.get("has_else")),
            }

        elif kind == "print":
            args = stmt.get("args") or []
            args_str = ", ".join(args)
            sub_args = ", ".join(_substitute_vars(a, before_vars) for a in args)
            printed = new_stdout.rstrip("\n")
            title = "Displaying Output (`print`)"
            concept_badge = "Output"
            what_line_means = f"`print({args_str})` tells Python to show a message on the output screen."
            if stmt.get("has_binop"):
                what_python_doing = f"Python first evaluates `{sub_args}` → gets `{printed}`, then prints `{printed}` to the screen."
            else:
                what_python_doing = f"Python takes `{sub_args}` and writes `{printed}` onto the Output Screen."
            why_written = "`print()` lets humans read results from inside your program."
            what_happens_after = f"The screen now displays: `{printed}`." if printed else "Nothing new was printed."
            real_world_example = "Like displaying the final bill total on a cash register screen."
            teacher_tip = "`print()` only displays output—it does NOT save a value into a variable."
            visual_model = {
                "kind": "io_output",
                "expression_raw": args_str,
                "evaluated_text": sub_args,
                "step_output": printed,
                "cumulative_stdout": after_stdout,
            }

        elif stmt.get("call_kind") == "input":
            targets = stmt.get("targets") or ["value"]
            target = targets[0]
            received = after_vars.get(target, {}).get("repr", "''")
            title = f"Reading User Input into `{target}`"
            concept_badge = "User Input"
            what_line_means = f"Python waits for typed input and stores it into the `{target}` box."
            what_python_doing = f"Python reads `{received}` from stdin and places it inside `{target}` as Text (String)."
            why_written = "`input()` lets a program ask the user for data while running."
            what_happens_after = f"`{target}` now stores {received}."
            real_world_example = "Like filling your name into a form box on a website."
            teacher_tip = "`input()` ALWAYS gives Text (String)—wrap with `int(input())` when you want a whole number!"
            visual_model = {
                "kind": "io_input",
                "prompt": stmt.get("call_prompt") or "",
                "target_var": target,
                "received_value": received,
            }

        elif stmt.get("op_info") and (stmt.get("targets") or []):
            op_info = stmt["op_info"]
            target = stmt["targets"][0]
            left_expr = op_info["left"]
            right_expr = op_info["right"]
            left_sub = _substitute_vars(left_expr, before_vars)
            right_sub = _substitute_vars(right_expr, before_vars)
            res_repr = after_vars.get(target, {}).get("repr", "")
            op_sym = op_info["operator"]
            op_name = op_info["operator_name"]
            formula = f"{left_sub} {op_sym} {right_sub} = {res_repr}"

            title = f"{op_name} → `{target}`"
            concept_badge = "Arithmetic Operators"
            what_line_means = f"Python performs {op_name.lower()} (`{left_expr} {op_sym} {right_expr}`) and saves the answer in `{target}`."
            what_python_doing = f"Python calculates `{formula}` and stores `{res_repr}` inside the `{target}` box."
            why_written = "Programs calculate new values from existing data using math operators."
            what_happens_after = f"`{target}` now holds `{res_repr}` ({friendly_type_name(after_vars.get(target, {}).get('type', ''))})."
            real_world_example = f"Like punching `{left_sub} {op_sym} {right_sub}` on a calculator and writing `{res_repr}` on a sticky note labeled `{target}`."
            teacher_tip = {
                "//": "`//` is Floor Division—it divides and drops any decimal remainder.",
                "%": "`%` is Modulus—it gives you ONLY the remainder left over after division.",
                "**": "`**` means exponentiation (power), like `2 ** 3 = 8`.",
                "/": "`/` always produces a Decimal (Float), even if numbers divide evenly (e.g. `10 / 2 = 5.0`).",
            }.get(op_sym, "Python computes the right side of `=` completely before storing the result on the left.")
            visual_model = {
                "kind": "arithmetic",
                "target": target,
                "left_label": left_expr,
                "left_value": left_sub,
                "operator": op_sym,
                "operator_name": op_name,
                "right_label": right_expr,
                "right_value": right_sub,
                "result_value": res_repr,
                "formula": formula,
            }

        elif kind in ("method_call", "subscript_assign"):
            obj_name = stmt.get("object_name") or (stmt.get("targets") or ["data"])[0].split("[")[0]
            method = stmt.get("method") or "update"
            before_meta = before_vars.get(obj_name, {})
            after_meta = after_vars.get(obj_name, before_meta)
            dtype = after_meta.get("type", before_meta.get("type", "list"))
            title = f"Updating {friendly_type_name(dtype)} `{obj_name}`"
            concept_badge = f"{friendly_type_name(dtype)}s"
            what_line_means = f"Python modifies `{obj_name}` via `{trimmed_src}`."
            what_python_doing = f"`{obj_name}` changes from `{before_meta.get('repr', '...')}` to `{after_meta.get('repr', '...')}`."
            why_written = "Mutable data structures like Lists, Sets, and Dictionaries let us add, remove, or update items anytime."
            what_happens_after = f"`{obj_name}` now contains `{after_meta.get('repr', '...')}`."
            real_world_example = "Like adding or crossing off items on a shopping list."
            teacher_tip = "Unlike Lists (`[]`), Tuples (`()`) are fixed and cannot be modified after creation!"
            visual_model = {
                "kind": "data_structure_op",
                "structure_name": obj_name,
                "structure_type": dtype,
                "operation": method,
                "before_repr": before_meta.get("repr", ""),
                "after_repr": after_meta.get("repr", ""),
                "after_value": after_meta.get("value"),
            }

        elif kind == "assign" and (created or updated):
            targets = stmt.get("targets") or created or updated
            primary = targets[0]
            meta = after_vars.get(primary, {})
            ftype = friendly_type_name(meta.get("type", ""))
            is_new = primary in created
            title = f"{'Creating' if is_new else 'Updating'} Variable `{primary}`"
            concept_badge = "Variables & Data Types"
            if len(targets) > 1 or "," in primary:
                title = "Updating Multiple Variables"
                what_line_means = f"Python assigns values cleanly via `{trimmed_src}`."
            else:
                what_line_means = (
                    f"Python creates a variable called `{primary}` and stores `{meta.get('repr', '')}` inside it."
                    if is_new
                    else f"Python updates `{primary}` with the new value `{meta.get('repr', '')}`."
                )
            what_python_doing = f"Think of `{primary}` as a labelled box holding `{meta.get('repr', '')}` ({ftype})."
            why_written = "Variables let Python remember values so later lines can read or update them."
            what_happens_after = f"Box `{primary}` now contains `{meta.get('repr', '')}`."
            real_world_example = f"Like sticking a label named `{primary}` onto a storage box and putting `{meta.get('repr', '')}` inside."
            teacher_tip = "Quotes `'...'` make Text (String), plain digits make Integer (whole number), and `[...]` makes a List!"
            visual_model = {
                "kind": "variable_box",
                "name": primary,
                "before": before_vars.get(primary, {}).get("repr") if primary in before_vars else None,
                "after": meta.get("repr"),
                "friendly_type": ftype,
                "action": "created" if is_new else "updated",
            }

        if in_else_block and kind not in ("if", "elif"):
            what_python_doing = f"Since `{in_else_block['expression']}` was FALSE, Python entered the `else:` fallback branch. " + what_python_doing

        checkpoint = None
        if checkpoints_added < max_checkpoints and event != "exception":
            cp = _build_checkpoint(
                pos + 1,
                stmt,
                before_vars,
                after_vars,
                cond_info,
                loop_info,
                seq_vals,
                cur.get("return_value"),
                event,
                fn_name,
            )
            if cp:
                checkpoint = cp
                checkpoints_added += 1

        # Sync post-line call_stack & globals snapshot so scope boxes never mix recursive frames
        post_stack = after.get("call_stack") if (event == "line" and same_frame) else cur.get("call_stack")
        if not post_stack:
            post_stack = cur.get("call_stack") or []
        globals_snap = after_vars if fn_name == "<module>" else (after.get("globals") or cur.get("globals") or {})

        teaching_steps.append({
            "step": pos + 1,
            "raw_step": cur.get("step", raw_idx + 1),
            "line": lineno,
            "event": event,
            "function": fn_name,
            "active_frame_id": cur.get("active_frame_id") or ("main" if fn_name == "<module>" else fn_name),
            "source_line": source_line,
            "title": title,
            "concept_badge": concept_badge,
            "what_line_means": what_line_means,
            "what_python_doing": what_python_doing,
            "why_written": why_written,
            "what_happens_after": what_happens_after,
            "what_happens_next": what_next,
            "real_world_example": real_world_example,
            "teacher_tip": teacher_tip,
            "visual_model": visual_model,
            "variables_before": before_vars,
            "variables": after_vars,
            "globals": globals_snap,
            "variable_changes": var_changes,
            "created_vars": created,
            "updated_vars": updated,
            "changed_vars": list(dict.fromkeys(created + updated)),
            "call_stack": post_stack,
            "calling": cur.get("calling"),
            "returning": cur.get("returning"),
            "loop_info": loop_info,
            "condition_info": cond_info,
            "stdout_before": before_stdout,
            "stdout": after_stdout,
            "new_stdout": new_stdout,
            "checkpoint": checkpoint,
        })

    return teaching_steps


def build_error_guide(
    status: str,
    error_type: Optional[str],
    error_message: Optional[str],
    error_line: Optional[int],
    source_code: str,
) -> Optional[Dict[str, Any]]:
    """Produce a compassionate beginner classroom guide explaining why Python raised an error and how to fix it."""
    if status == "completed":
        return None

    etype = error_type or "Error"
    msg = (error_message or "").strip()
    lines = source_code.splitlines()
    bad_line_text = lines[error_line - 1].strip() if (error_line and 1 <= error_line <= len(lines)) else ""

    if etype == "IndentationError" or "indent" in msg.lower():
        return {
            "error_type": "IndentationError",
            "friendly_title": "Oops! Check the spaces at the beginning of the line",
            "error_line": error_line,
            "bad_line": bad_line_text,
            "what_went_wrong": f"Python noticed uneven spaces (indentation) near line {error_line or '?'}.",
            "why_python_reported": "Unlike some languages that use `{ }`, Python uses 4 spaces at the start of lines to know which code belongs inside an `if`, `for`, `while`, or `def` block.",
            "how_to_fix": "Line up statements inside the same block with exactly 4 spaces after a colon (`:`).",
            "corrected_example": "if age >= 18:\n    print('Eligible')   # 4 spaces inside the if block",
        }

    if etype == "SyntaxError":
        return {
            "error_type": "SyntaxError",
            "friendly_title": "Python could not understand the grammar on this line",
            "error_line": error_line,
            "bad_line": bad_line_text,
            "what_went_wrong": f"There is a typing/grammar mistake near line {error_line or '?'} (`{msg}`).",
            "why_python_reported": "Before running your program, Python checks that quotes, parentheses `()`, and colons `:` are matched properly.",
            "how_to_fix": "Check for a missing colon `:` at the end of `if`/`for`/`while`/`def`, an unclosed quote `'...'`, or a missing closing bracket `)`.",
            "corrected_example": "for i in range(1, 4):   # remember the colon :\n    print(i)",
        }

    if etype == "NameError":
        return {
            "error_type": "NameError",
            "friendly_title": "Python found a name it hasn't seen yet",
            "error_line": error_line,
            "bad_line": bad_line_text,
            "what_went_wrong": f"Python doesn't recognize a variable or function name used on line {error_line or '?'}: {msg}.",
            "why_python_reported": "You must create a variable (`name = value`) BEFORE reading it, and variable names are case-sensitive (`Score` and `score` are different!).",
            "how_to_fix": "Check the spelling and capitalization, or define the variable above this line. If you meant text, wrap it in quotes like `'hello'`.",
            "corrected_example": "score = 10\nprint(score)   # defined before print()",
        }

    if etype == "TypeError":
        return {
            "error_type": "TypeError",
            "friendly_title": "Incompatible data types were mixed together",
            "error_line": error_line,
            "bad_line": bad_line_text,
            "what_went_wrong": f"Line {error_line or '?'} tried to combine two types that Python cannot mix directly ({msg}).",
            "why_python_reported": "For example, Python cannot add Text (`'age: '`) and an Integer (`20`) with `+` unless you convert the number using `str()`.",
            "how_to_fix": "Convert numbers with `str(x)`, convert text digits with `int(x)`, or separate values in `print('age:', 20)` with a comma.",
            "corrected_example": "age = 20\nprint('Age:', age)          # comma works cleanly\nprint('Age: ' + str(age))   # or convert with str()",
        }

    if etype == "ValueError":
        return {
            "error_type": "ValueError",
            "friendly_title": "The value itself wasn't valid for this operation",
            "error_line": error_line,
            "bad_line": bad_line_text,
            "what_went_wrong": f"Line {error_line or '?'} received the right type, but an unusable value ({msg}).",
            "why_python_reported": "For example, `int('abc')` fails because letters `'abc'` cannot become a whole number.",
            "how_to_fix": "Make sure text passed into `int()` or `float()` contains valid digits (e.g., `'42'`), or check Custom Input (stdin).",
            "corrected_example": "num = int('42')   # valid digits convert cleanly\nprint(num + 8)",
        }

    if etype == "IndexError":
        return {
            "error_type": "IndexError",
            "friendly_title": "List or text position is out of range",
            "error_line": error_line,
            "bad_line": bad_line_text,
            "what_went_wrong": f"Line {error_line or '?'} tried to look up an index position that does not exist ({msg}).",
            "why_python_reported": "Python starts counting indexes at `0`! So a 3-item list only has indexes `0`, `1`, and `2` — asking for index `3` goes past the end.",
            "how_to_fix": "Use indexes from `0` up to `len(items) - 1`.",
            "corrected_example": "fruits = ['apple', 'banana', 'mango']\nprint(fruits[2])   # last item is index 2 (not 3!)",
        }

    if etype == "KeyError":
        return {
            "error_type": "KeyError",
            "friendly_title": "That dictionary key doesn't exist yet",
            "error_line": error_line,
            "bad_line": bad_line_text,
            "what_went_wrong": f"Line {error_line or '?'} asked a dictionary for key `{msg}`, which isn't stored in it yet.",
            "why_python_reported": "Looking up `my_dict[key]` fails when `key` hasn't been added yet.",
            "how_to_fix": "Use `my_dict.get(key, 0)` to safely provide a default value when a key is missing.",
            "corrected_example": "counts = {}\ncounts['python'] = counts.get('python', 0) + 1",
        }

    if etype == "ZeroDivisionError":
        return {
            "error_type": "ZeroDivisionError",
            "friendly_title": "You cannot divide a number by zero",
            "error_line": error_line,
            "bad_line": bad_line_text,
            "what_went_wrong": f"Line {error_line or '?'} tried to divide by `0`.",
            "why_python_reported": "Dividing by `0` is mathematically undefined, so Python stops instead of guessing.",
            "how_to_fix": "Check that your divisor isn't zero (using `if divisor != 0:`) before dividing.",
            "corrected_example": "b = 5\nif b != 0:\n    print(10 / b)",
        }

    if etype in ("TimeLimitExceeded", "ExecutionError") and "infinite loop" in msg.lower():
        return {
            "error_type": "LoopLimitExceeded",
            "friendly_title": "Your loop ran too many times without stopping",
            "error_line": error_line,
            "bad_line": bad_line_text,
            "what_went_wrong": "The loop repeated past the maximum step limit and may be an infinite loop.",
            "why_python_reported": "If a `while` condition never becomes FALSE, the loop would run forever.",
            "how_to_fix": "Check that your loop variable updates toward the stopping condition (like `i += 1`).",
            "corrected_example": "i = 1\nwhile i <= 3:\n    print(i)\n    i += 1   # updates i so the loop stops",
        }

    return {
        "error_type": etype,
        "friendly_title": f"Python stopped due to {etype}",
        "error_line": error_line,
        "bad_line": bad_line_text,
        "what_went_wrong": msg or "Python encountered an error on this line.",
        "why_python_reported": f"Python raises `{etype}` when an instruction cannot be executed as written.",
        "how_to_fix": "Inspect the highlighted line and variable boxes right before the error occurred.",
        "corrected_example": "",
    }
