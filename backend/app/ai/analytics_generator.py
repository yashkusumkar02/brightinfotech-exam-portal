"""Curriculum-Aware AI Question Generator & Beginner AI Tutor for DRISHTI Data Analytics."""

import json
import re
from typing import Any, Callable, Dict, List, Optional, Tuple

from app.ai.analytics_curriculum import (
    resolve_analytics_capabilities,
    validate_analytics_question_curriculum,
)
from app.ai.question_generator import (
    AIProviderError,
    _call_llm_provider,
    _estimate_cost_usd,
    _estimate_tokens,
    _extract_json_payload,
    _resolve_model_for_provider,
)
from app.code_execution.analytics_sandbox import compare_analytics_output, execute_analytics_python

_LEVEL_DEFAULT_TYPES: Dict[str, List[str]] = {
    "learn_understand": ["mcq", "output_prediction", "identify_code"],
    "guided_coding": ["guided_coding", "fill_blanks", "debugging"],
    "independent_coding": ["independent_coding"],
    "real_world": ["dataset_analysis", "visualization"],
}


def _default_starter_for_type(qtype: str, library: str, starter_raw: str, ref_sol: str) -> str:
    clean = (starter_raw or "").strip()
    ref_norm = re.sub(r"\s+", "", ref_sol or "")
    s_norm = re.sub(r"\s+", "", clean)
    if clean and (not ref_norm or s_norm != ref_norm):
        return clean + ("\n" if not clean.endswith("\n") else "")
    prefix = (
        "import numpy as np\n"
        if library == "numpy"
        else (
            "import pandas as pd\n"
            if library == "pandas"
            else ("import matplotlib.pyplot as plt\n" if library in ("matplotlib", "seaborn") else "")
        )
    )
    if qtype in ("fill_blanks", "guided_coding"):
        return f"{prefix}# Complete the missing steps below\n"
    if qtype == "debugging":
        return f"{prefix}# Fix the bug in the starter program\n"
    return f"{prefix}# Write your solution here\n"


def _normalize_question_candidate(
    raw: Dict[str, Any],
    *,
    library: str,
    practice_level: str,
    fallback_topic: str,
    dataset: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    qtype = str(raw.get("question_type") or "").strip().lower()
    allowed_set = {
        "mcq",
        "output_prediction",
        "identify_code",
        "fill_blanks",
        "debugging",
        "guided_coding",
        "independent_coding",
        "dataset_analysis",
        "visualization",
    }
    if qtype not in allowed_set:
        qtype = _LEVEL_DEFAULT_TYPES.get(practice_level, ["guided_coding"])[0]

    difficulty = str(raw.get("difficulty") or "easy").strip().lower()
    if difficulty not in ("easy", "medium", "hard"):
        difficulty = "easy"

    eval_mode = str(raw.get("eval_mode") or "").strip().lower()
    if eval_mode not in ("exact", "whitespace", "numeric_tolerance", "dataframe", "chart"):
        if qtype == "visualization":
            eval_mode = "chart"
        elif qtype == "dataset_analysis" or library == "pandas":
            eval_mode = "dataframe"
        else:
            eval_mode = "whitespace"

    title = str(raw.get("title") or "Data Analytics Exercise").strip()[:250]
    qtext = str(raw.get("question_text") or raw.get("description") or "").strip()
    ref_sol = str(raw.get("reference_solution") or "").strip()
    snippet = str(raw.get("code_snippet") or "").strip() or None
    starter = _default_starter_for_type(qtype, library, str(raw.get("starter_code") or ""), ref_sol)

    options_raw = raw.get("options") or []
    options = [str(o).strip() for o in options_raw if str(o).strip()]
    correct_ans = str(raw.get("correct_answer") or "").strip()
    if qtype in ("mcq", "output_prediction", "identify_code") and options and correct_ans not in options:
        options = [correct_ans or options[0], *[o for o in options if o != correct_ans]][:4]
        correct_ans = options[0]

    tcs_raw = raw.get("test_cases") or []
    test_cases: List[Dict[str, Any]] = []
    for idx, tc in enumerate(tcs_raw[:6]):
        if not isinstance(tc, dict):
            continue
        test_cases.append({
            "input_data": str(tc.get("input_data", tc.get("input", "")) or ""),
            "expected_output": str(tc.get("expected_output", "") or ""),
            "is_hidden": bool(tc.get("is_hidden", idx >= 1)),
        })

    if qtype in ("guided_coding", "independent_coding", "debugging", "fill_blanks", "dataset_analysis", "visualization") and not test_cases:
        test_cases = [
            {
                "input_data": str(raw.get("example_input") or ""),
                "expected_output": str(raw.get("example_output") or ""),
                "is_hidden": False,
            }
        ]

    hints = [str(h).strip() for h in (raw.get("hints") or []) if str(h).strip()][:4]
    if not hints:
        hints = [f"Use only the approved {fallback_topic} syntax you practiced in the lesson."]

    return {
        "title": title,
        "library": library,
        "topic_name": str(raw.get("topic_name") or raw.get("topic") or fallback_topic).strip()[:190],
        "subtopic": str(raw.get("subtopic") or "").strip()[:190],
        "practice_level": practice_level,
        "question_type": qtype,
        "difficulty": difficulty,
        "question_text": qtext,
        "learning_objective": str(raw.get("learning_objective") or "").strip(),
        "instructions": str(raw.get("instructions") or "").strip(),
        "code_snippet": snippet,
        "starter_code": starter,
        "reference_solution": ref_sol or None,
        "input_format": str(raw.get("input_format") or "").strip(),
        "output_format": str(raw.get("output_format") or "").strip(),
        "constraints": str(raw.get("constraints") or "").strip(),
        "example_input": str(raw.get("example_input") or (test_cases[0]["input_data"] if test_cases else "")),
        "example_output": str(raw.get("example_output") or (test_cases[0]["expected_output"] if test_cases else "")),
        "explanation": str(raw.get("explanation") or "").strip(),
        "options": options,
        "correct_answer": correct_ans,
        "required_concepts": [str(c).strip() for c in (raw.get("required_concepts") or []) if str(c).strip()],
        "required_functions": [str(f).strip() for f in (raw.get("required_functions") or []) if str(f).strip()],
        "eval_mode": eval_mode,
        "hints": hints,
        "test_cases": test_cases,
        "dataset_id": dataset.get("id") if dataset else None,
    }


def _verify_coding_question_execution(
    cand: Dict[str, Any],
    *,
    dataset: Optional[Dict[str, Any]] = None,
) -> Tuple[bool, Optional[str]]:
    """Run reference_solution in isolated Data Analytics sandbox against test cases and populate verified expected outputs if needed."""
    qtype = cand["question_type"]
    if qtype in ("mcq", "output_prediction", "identify_code"):
        if not cand["options"] or len(cand["options"]) < 2 or not cand["correct_answer"]:
            return False, "Objective question requires at least 2 options and a valid correct_answer."
        if qtype == "output_prediction" and cand.get("code_snippet"):
            ds_map = {dataset["filename"]: dataset["csv_content"]} if dataset else None
            res = execute_analytics_python(cand["code_snippet"], datasets=ds_map, timeout_sec=6, memory_limit_mb=512, capture_charts=False)
            if res.status != "completed" or res.exit_code != 0:
                return False, f"Output prediction snippet failed to run cleanly: {res.stderr[:140]}"
        return True, None

    ref = cand.get("reference_solution") or ""
    if not ref.strip():
        return False, "Coding / Dataset / Visualization question requires a reference_solution."

    ds_map = {dataset["filename"]: dataset["csv_content"]} if dataset else None
    tcs = cand.get("test_cases") or []
    for idx, tc in enumerate(tcs, start=1):
        res = execute_analytics_python(
            ref,
            stdin_input=tc.get("input_data", ""),
            datasets=ds_map,
            timeout_sec=8,
            memory_limit_mb=512,
            capture_charts=(qtype == "visualization"),
        )
        if res.status != "completed" or res.exit_code != 0:
            return False, f"Reference solution runtime failure on test #{idx}: {(res.stderr or res.status)[:160]}"
        if qtype == "visualization":
            if not res.charts:
                return False, "Visualization reference solution did not produce any Matplotlib/Seaborn chart figure."
            continue
        expected = tc.get("expected_output", "")
        if not expected.strip() and res.stdout.strip():
            # Allow verifier to capture verified stdout when AI omitted trailing whitespace
            tc["expected_output"] = res.stdout.strip()
            if idx == 1 and not cand.get("example_output"):
                cand["example_output"] = res.stdout.strip()
        elif not compare_analytics_output(
            actual_stdout=res.stdout,
            expected_output=expected,
            eval_mode=cand.get("eval_mode", "whitespace"),
            charts=res.charts,
            exit_code=res.exit_code,
        ):
            return (
                False,
                f"Reference output mismatch on test #{idx}: got {res.stdout.strip()!r}, expected {expected.strip()!r}",
            )
    return True, None


def generate_analytics_questions_with_ai(
    *,
    course_title: str,
    library: str,
    module_title: str,
    selected_topics: List[Dict[str, Any]],
    practice_level: str,
    difficulty: str,
    count: int,
    question_types: Optional[List[str]] = None,
    additional_instructions: str = "",
    dataset: Optional[Dict[str, Any]] = None,
    existing_titles: Optional[List[str]] = None,
    provider_chain: List[Dict[str, Any]],
    on_provider_health: Optional[Callable[[str, bool, Optional[str], str], None]] = None,
) -> Dict[str, Any]:
    """Generate and strictly validate beginner-safe Data Analytics questions with automatic failover."""
    caps = resolve_analytics_capabilities(library=library, selected_topics=selected_topics)
    chosen_types = question_types or _LEVEL_DEFAULT_TYPES.get(practice_level, ["guided_coding"])
    topic_names = caps["topic_names"]

    forbidden_libs = []
    if not caps["allow_numpy"]:
        forbidden_libs.append("NumPy (import numpy)")
    if not caps["allow_pandas"]:
        forbidden_libs.append("Pandas (import pandas, DataFrame, Series, read_csv, groupby, merge)")
    if not caps["allow_matplotlib"]:
        forbidden_libs.append("Matplotlib (plt.plot, plt.bar, etc.)")
    if not caps["allow_seaborn"]:
        forbidden_libs.append("Seaborn (sns.*)")
    if not caps["allow_split"]:
        forbidden_libs.append("str.split() and space-separated multi-number stdin lines")
    if not caps["allow_boolean_indexing"]:
        forbidden_libs.append("boolean indexing / filtering like arr[arr > x]")

    dataset_block = ""
    if dataset:
        cols_desc = ", ".join(f"{c['name']} ({c.get('dtype', 'text')})" for c in (dataset.get("columns_meta") or []))
        dataset_block = (
            f"\nATTACHED CSV DATASET (ONLY read via pd.read_csv('{dataset['filename']}')):\n"
            f"- Name: {dataset['name']} ({dataset['filename']})\n"
            f"- Rows: {dataset.get('row_count', 0)}, Columns: {cols_desc}\n"
        )

    sys_prompt = (
        "You are an expert Python Data Analytics instructor designing beginner-friendly exercises for DRISHTI.\n"
        "CRITICAL RULES:\n"
        "1. NEVER use any function, method, import, or library outside ALLOWED TOPICS & ALLOWED FUNCTIONS.\n"
        f"2. STRICTLY FORBIDDEN: {', '.join(forbidden_libs) if forbidden_libs else 'Any untaught advanced module'}.\n"
        "3. Never use sys.stdin or import sys.\n"
        "4. For coding/dataset/visualization questions, starter_code MUST NOT contain the answer, and reference_solution MUST print the exact output (or plot a chart for visualization).\n"
        "5. Output strict JSON only: {\"questions\": [ ... ]} with no markdown wrapper."
    )

    avoid_note = (
        f"Avoid repeating these existing titles: {', '.join((existing_titles or [])[:20])}."
        if existing_titles
        else ""
    )

    user_prompt = (
        f"Course: {course_title}\n"
        f"Library: {library}\n"
        f"Module: {module_title}\n"
        f"Taught Topics ONLY: {', '.join(topic_names)}\n"
        f"Approved Functions & Attributes ONLY: {', '.join(caps['allowed_functions'])}\n"
        f"Practice Level: {practice_level}\n"
        f"Target Difficulty: {difficulty}\n"
        f"Allowed question_type values: {', '.join(chosen_types)}\n"
        f"Number of questions to generate: {count}\n"
        f"{dataset_block}"
        f"Instructor Note: {additional_instructions or 'Keep problems crystal clear for absolute beginners.'}\n"
        f"{avoid_note}\n\n"
        "Each question JSON object must contain:\n"
        "{\n"
        '  "title": "...",\n'
        '  "topic_name": "<exact topic from Taught Topics>",\n'
        '  "subtopic": "...",\n'
        '  "question_type": "<from Allowed question_type values>",\n'
        '  "difficulty": "easy|medium|hard",\n'
        '  "question_text": "...",\n'
        '  "learning_objective": "...",\n'
        '  "instructions": "...",\n'
        '  "code_snippet": "<required for output_prediction / identify_code / debugging>",\n'
        '  "starter_code": "<beginner template without solution>",\n'
        '  "reference_solution": "<complete runnable code using ONLY allowed functions>",\n'
        '  "options": ["<for mcq / output_prediction / identify_code>"],\n'
        '  "correct_answer": "<exact matching option text>",\n'
        '  "explanation": "...",\n'
        '  "hints": ["hint 1", "hint 2"],\n'
        '  "eval_mode": "whitespace|numeric_tolerance|dataframe|chart",\n'
        '  "required_concepts": ["..."],\n'
        '  "required_functions": ["..."],\n'
        '  "test_cases": [{"input_data": "", "expected_output": "...", "is_hidden": false}]\n'
        "}\n"
    )

    last_error: Optional[AIProviderError] = None
    for cfg in provider_chain:
        prov = cfg["provider"]
        model = _resolve_model_for_provider(prov, cfg.get("model") or "")
        key = cfg["api_key"]
        base_url = cfg.get("base_url") or ""
        try:
            raw_text = _call_llm_provider(
                sys_prompt,
                user_prompt,
                provider_override=prov,
                api_key_override=key,
                model_override=model,
                base_url_override=base_url,
                json_mode=True,
                max_tokens=3600,
            )
            prompt_tok = _estimate_tokens(sys_prompt) + _estimate_tokens(user_prompt)
            comp_tok = _estimate_tokens(raw_text)
            if on_provider_health:
                on_provider_health(prov, True, None, key)

            parsed = _extract_json_payload(raw_text)
            raw_questions = parsed.get("questions") if isinstance(parsed, dict) else (parsed if isinstance(parsed, list) else [])
            if not isinstance(raw_questions, list) or not raw_questions:
                raise ValueError("AI provider returned no question objects.")

            accepted: List[Dict[str, Any]] = []
            rejected: List[Dict[str, Any]] = []
            for raw_q in raw_questions:
                if not isinstance(raw_q, dict):
                    continue
                cand = _normalize_question_candidate(
                    raw_q,
                    library=library,
                    practice_level=practice_level,
                    fallback_topic=topic_names[0] if topic_names else module_title,
                    dataset=dataset,
                )
                curr_ok, curr_err, curr_summary = validate_analytics_question_curriculum(
                    library=library,
                    selected_topics=selected_topics,
                    question_type=cand["question_type"],
                    difficulty=cand["difficulty"],
                    question_text=cand["question_text"],
                    code_snippet=cand.get("code_snippet"),
                    reference_solution=cand.get("reference_solution"),
                    starter_code=cand.get("starter_code"),
                )
                if not curr_ok:
                    rejected.append({"title": cand["title"], "reason": curr_err})
                    continue

                exec_ok, exec_err = _verify_coding_question_execution(cand, dataset=dataset)
                if not exec_ok:
                    rejected.append({"title": cand["title"], "reason": exec_err})
                    continue

                cand["curriculum_validation_status"] = "valid"
                cand["validation_notes"] = curr_summary.get("notes", "Verified.")
                cand["prerequisite_topics"] = topic_names
                if not cand["required_functions"]:
                    cand["required_functions"] = curr_summary.get("detected_functions", [])
                accepted.append(cand)
                if len(accepted) >= count:
                    break

            if not accepted:
                detail = "; ".join(f"{r['title']}: {r['reason']}" for r in rejected[:3]) or "All generated questions violated curriculum rules."
                raise AIProviderError(422, f"[{prov}] Curriculum guardrail rejected generated questions ({detail}).")

            return {
                "questions": accepted,
                "rejected": rejected,
                "provider_used": prov,
                "model_used": model,
                "total_tokens": prompt_tok + comp_tok,
                "estimated_cost_usd": _estimate_cost_usd(prov, model, prompt_tok, comp_tok),
            }
        except AIProviderError as exc:
            last_error = exc
            if on_provider_health and exc.status_code in (401, 403, 429, 500, 502, 503, 504):
                on_provider_health(prov, False, exc.user_message, key)
            continue
        except Exception as exc:  # noqa: BLE001
            last_error = AIProviderError(502, f"{prov}: {exc}")
            continue

    raise last_error or AIProviderError(503, "All configured AI providers failed to generate curriculum-compliant questions.")


def ask_analytics_ai_tutor(
    *,
    student_question: str,
    question_title: str,
    question_text: str,
    library: str,
    approved_topics: List[Dict[str, Any]],
    student_code: str,
    execution_stdout: str,
    execution_stderr: str,
    allow_full_solution: bool,
    provider_chain: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Beginner-safe AI Teaching Assistant constrained strictly to approved topics & real execution output."""
    caps = resolve_analytics_capabilities(library=library, selected_topics=approved_topics)

    sys_prompt = (
        "You are DRISHTI AI Tutor helping an absolute beginner learn Python Data Analytics.\n"
        "STRICT RULES:\n"
        f"1. You may ONLY refer to these taught topics: {', '.join(caps['topic_names'])}.\n"
        f"2. You may ONLY mention these approved functions/attributes: {', '.join(caps['allowed_functions'])}.\n"
        "3. NEVER introduce untaught libraries (no Pandas/groupby/matplotlib/list-comprehension unless listed above).\n"
        "4. NEVER invent execution output; base feedback strictly on the actual stdout/stderr provided.\n"
        "5. Keep explanations warm, short, and simple.\n"
        + (
            "6. You may show a complete worked solution if the student is stuck."
            if allow_full_solution
            else "6. NEVER give away the full final solution code; give a gentle nudge or explain the concept/error step by step."
        )
    )
    user_prompt = (
        f"Student asks: {student_question}\n\n"
        f"Exercise: {question_title}\n"
        f"Problem: {question_text}\n\n"
        f"Student's current code:\n{student_code or '(empty)'}\n\n"
        f"Actual stdout: {execution_stdout or '(none)'}\n"
        f"Actual stderr: {execution_stderr or '(none)'}\n"
    )

    for cfg in provider_chain:
        prov = cfg["provider"]
        model = _resolve_model_for_provider(prov, cfg.get("model") or "")
        try:
            reply = _call_llm_provider(
                sys_prompt,
                user_prompt,
                provider_override=prov,
                api_key_override=cfg["api_key"],
                model_override=model,
                base_url_override=cfg.get("base_url") or "",
                json_mode=False,
                max_tokens=600,
            )
            return {"reply": reply.strip(), "provider_used": prov, "approved_topics": caps["topic_names"]}
        except Exception:  # noqa: BLE001
            continue

    # Deterministic curriculum-safe offline fallback when AI providers are unavailable/unconfigured
    err_hint = ""
    if execution_stderr:
        err_hint = f" Look at the error message: {execution_stderr.splitlines()[-1]}."
    return {
        "reply": (
            f"Focus on the taught {library} topic(s): {', '.join(caps['topic_names']) or library}. "
            f"Stick to the approved helpers ({', '.join(caps['allowed_functions'][:8])}).{err_hint} "
            "Try printing your array or variable step by step with print() to verify its values."
        ),
        "provider_used": "curriculum_rule_tutor",
        "approved_topics": caps["topic_names"],
    }
