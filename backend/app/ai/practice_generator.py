"""AI-powered Practice Arena coding question generator reusing configured exam AI providers,
strict student-curriculum boundaries (e.g. no split()/lists before students learn them),
and isolated Python sandbox verification.
"""

import ast
import logging
import re
import time
from typing import Any, Callable, Dict, List, Optional

from app.ai.question_generator import (
    AIProviderError,
    _call_llm_provider,
    _coerce_test_case_text,
    _estimate_cost_usd,
    _estimate_tokens,
    _extract_json_payload,
    normalize_and_validate_topic,
    sanitize_coding_starter_code,
    validate_coding_reference_solution,
)

logger = logging.getLogger(__name__)

# Ordered Python curriculum stages so AI never gives unlearned features (like split() or lists to loop beginners)
LEARNING_STAGE_SPECS: Dict[str, Dict[str, Any]] = {
    "basics": {
        "label": "Basics Only (Variables, Input/Output & Math)",
        "topics": ["Variables", "Data Types", "Operators"],
        "prompt_rules": (
            "Students ONLY know print(), input(), int()/float()/str(), variables, and arithmetic operators (+, -, *, /, //, %, **). "
            "FORBIDDEN: Do NOT use if/else, loops (for/while), def functions, lists, tuples, sets, dicts, .split(), or map(). "
            "All multiple inputs MUST be on SEPARATE LINES (e.g., line 1: 4, line 2: 9) so students read them with separate input() lines."
        ),
    },
    "conditions": {
        "label": "Up to If / Elif / Else",
        "topics": ["Variables", "Data Types", "Operators", "Conditional Statements"],
        "prompt_rules": (
            "Students ONLY know variables, input()/print(), arithmetic/comparison/logical operators, and if/elif/else. "
            "FORBIDDEN: Do NOT use for/while loops, def functions, lists, tuples, sets, dicts, .split(), or map(). "
            "If the problem takes 2 or 3 numbers (like max of 3 numbers), give EACH number on its OWN LINE (example_input: '4\\n9\\n2', NOT '4 9 2') "
            "so students can solve it simply using a = int(input()), b = int(input()), c = int(input())."
        ),
    },
    "loops": {
        "label": "Up to Loops (for / while) — Beginner Standard",
        "topics": ["Variables", "Data Types", "Operators", "Conditional Statements", "Loops", "Nested Loops"],
        "prompt_rules": (
            "Students have ONLY learned variables, input()/print(), operators, if/elif/else, and for/while loops with range(). "
            "FORBIDDEN: Students have NOT learned .split(), map(), list comprehensions, lists, tuples, sets, dicts, lambda, or def functions yet! "
            "NEVER give space-separated numbers on one line like '4 9 2' or '1 2 3 4'. "
            "Instead, ALWAYS give one number per line (e.g. first line N, followed by N separate lines, OR 2-3 separate input() lines)."
        ),
    },
    "functions": {
        "label": "Up to Functions (def)",
        "topics": ["Variables", "Data Types", "Operators", "Conditional Statements", "Loops", "Nested Loops", "Functions"],
        "prompt_rules": (
            "Students know basics, if/else, loops, and def functions, but have NOT learned lists, dicts, or .split() yet. "
            "FORBIDDEN: Do NOT use .split(), map(), lists, tuples, sets, or dicts. Keep multi-value stdin inputs on separate lines."
        ),
    },
    "lists_strings": {
        "label": "Up to Lists & Strings (.split() allowed)",
        "topics": ["Variables", "Data Types", "Operators", "Conditional Statements", "Loops", "Nested Loops", "Functions", "Lists", "Strings"],
        "prompt_rules": (
            "Students know up to lists and strings including .split(), indexing, and slicing. "
            "Avoid dictionaries, sets, tuples, or file handling."
        ),
    },
    "full": {
        "label": "Full Python Syllabus",
        "topics": [
            "Variables",
            "Data Types",
            "Operators",
            "Conditional Statements",
            "Loops",
            "Nested Loops",
            "Functions",
            "Lists",
            "Tuples",
            "Sets",
            "Dictionaries",
            "Strings",
            "File Handling",
            "Other Python Topics",
        ],
        "prompt_rules": "Any standard Python 3 topic and stdin format is allowed.",
    },
}

_MULTI_NUM_ONE_LINE_RE = re.compile(r"^\s*-?\d+(?:\.\d+)?(?:\s+-?\d+(?:\.\d+)?){1,}\s*$")


def _norm_title(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).strip()


def _stage_spec(learning_stage: str) -> Dict[str, Any]:
    return LEARNING_STAGE_SPECS.get((learning_stage or "loops").strip().lower(), LEARNING_STAGE_SPECS["loops"])


def _check_curriculum_compliance(
    *,
    learning_stage: str,
    reference_solution: str,
    input_format: str,
    test_cases: List[Dict[str, Any]],
) -> Optional[str]:
    """Reject questions whose solution or input format relies on Python features students haven't learned yet."""
    stage = (learning_stage or "loops").strip().lower()
    if stage == "full":
        return None

    # Before lists_strings, disallow split(), map(), list/dict/set literals & space-separated multi-number lines
    if stage in ("basics", "conditions", "loops", "functions"):
        if "space-separated" in (input_format or "").lower() or "space separated" in (input_format or "").lower():
            return (
                f"Input format '{input_format}' uses space-separated values on one line, "
                "which requires .split() not yet taught in this stage."
            )
        for tc in test_cases:
            for line in (tc.get("input_data") or "").splitlines():
                if _MULTI_NUM_ONE_LINE_RE.match(line):
                    return (
                        f"Test input '{line.strip()}' puts multiple numbers on one line; "
                        "use one input per line before Lists/Strings (.split() stage)."
                    )

    try:
        tree = ast.parse(reference_solution or "")
    except SyntaxError as exc:
        return f"Reference solution syntax error: {exc.msg}"

    for node in ast.walk(tree):
        if stage in ("basics", "conditions", "loops", "functions"):
            if isinstance(node, ast.Attribute) and node.attr in ("split", "rsplit", "splitlines"):
                return f"Uses .{node.attr}() before Lists/Strings stage."
            if isinstance(node, ast.Name) and node.id in ("map", "list", "dict", "set", "tuple") and isinstance(node.ctx, ast.Load):
                return f"Uses {node.id}() before Data Structures stage."
            if isinstance(node, (ast.List, ast.Dict, ast.Set, ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp, ast.Lambda)):
                return f"Uses {type(node).__name__} before Data Structures stage."
        if stage in ("basics", "conditions", "loops"):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                return "Uses def functions before Functions stage."
        if stage in ("basics", "conditions"):
            if isinstance(node, (ast.For, ast.AsyncFor, ast.While)):
                return "Uses loops before Loops stage."
        if stage == "basics":
            if isinstance(node, (ast.If, ast.IfExp)):
                return "Uses if/else conditionals before Conditional Statements stage."
        if stage == "lists_strings":
            if isinstance(node, (ast.Dict, ast.Set, ast.DictComp, ast.SetComp)):
                return f"Uses {type(node).__name__} before Dictionaries/Sets stage."
    return None


def _build_practice_system_prompt() -> str:
    return (
        "You are an expert Python instructor designing crystal-clear hands-on coding challenges for beginners on DRISHTI Practice Arena. "
        "Every challenge MUST strictly stay inside the students' current learning stage, be solvable in standard Python 3, "
        "and include verified test cases matching reference_solution stdout.\n"
        "Respond ONLY with valid JSON — no markdown prose outside JSON."
    )


def _build_practice_user_prompt(
    *,
    count: int,
    topic: str,
    difficulty: str,
    learning_stage: str,
    instructions: str,
    allowed_topics: List[str],
    avoid_titles: List[str],
) -> str:
    spec = _stage_spec(learning_stage)
    stage_topics = [t for t in allowed_topics if t in spec["topics"]] or spec["topics"]

    topic_rule = (
        f"Cover a varied beginner-friendly selection strictly from: {', '.join(stage_topics)}."
        if topic.lower() in ("mixed", "all", "auto")
        else f"Every question MUST focus strictly on topic '{topic}'."
    )
    diff_rule = (
        "Distribute difficulties cleanly across 'easy', 'medium', and 'hard'."
        if difficulty == "mixed"
        else f"Every question MUST have difficulty '{difficulty}'."
    )
    avoid_block = ""
    if avoid_titles:
        sample = avoid_titles[-25:]
        avoid_block = "\nDO NOT repeat or closely copy any of these existing titles:\n- " + "\n- ".join(sample) + "\n"

    extra_block = f"\nInstructor Focus / Notes:\n{instructions.strip()}\n" if instructions.strip() else ""

    if learning_stage in ("basics", "conditions", "loops", "functions"):
        multi_input_example = (
            '      "input_format": "Three integers on separate lines.",\n'
            '      "example_input": "4\\n9\\n2",\n'
            '      "reference_solution": "a = int(input())\\nb = int(input())\\nc = int(input())\\n...",\n'
        )
    else:
        multi_input_example = (
            '      "input_format": "Description of stdin input",\n'
            '      "example_input": "5",\n'
            '      "reference_solution": "n = int(input())\\nprint(\\"Even\\" if n % 2 == 0 else \\"Odd\\")",\n'
        )

    return (
        f"Generate EXACTLY {count} distinct Python coding practice question(s).\n"
        f"STUDENT LEARNING STAGE ({spec['label']}):\n{spec['prompt_rules']}\n\n"
        f"{topic_rule}\n"
        f"{diff_rule}\n"
        f"{extra_block}"
        f"{avoid_block}\n"
        "CRITICAL IO & VALIDATION RULES:\n"
        "1. Every question MUST be a complete stdin -> stdout Python 3 program problem.\n"
        "2. 'reference_solution' MUST read input from stdin using input() and print final result via print().\n"
        "3. 'starter_code' MUST only contain '# Write your Python solution here\\n' — NEVER include the solution.\n"
        "4. Provide 3 or 4 test_cases per question: at least 1 public (is_hidden: false) matching example_input/example_output, and 1-2 hidden (is_hidden: true).\n"
        "5. Provide 2-3 helpful beginner hints in 'hints' without giving away full solution code.\n\n"
        "Return strict JSON in this exact structure:\n"
        "{\n"
        '  "questions": [\n'
        "    {\n"
        '      "title": "Short unique challenge title",\n'
        '      "topic": "Loops",\n'
        '      "difficulty": "easy",\n'
        '      "description": "Clear problem statement.",\n'
        f"{multi_input_example}"
        '      "output_format": "Description of stdout output",\n'
        '      "constraints": "Reasonable input constraints",\n'
        '      "example_output": "9",\n'
        '      "explanation": "Brief walkthrough of sample input/output.",\n'
        '      "starter_code": "# Write your Python solution here\\n",\n'
        '      "hints": ["Hint 1", "Hint 2"],\n'
        '      "test_cases": [\n'
        '        {"input_data": "4\\n9\\n2", "expected_output": "9", "is_hidden": false},\n'
        '        {"input_data": "10\\n3\\n7", "expected_output": "10", "is_hidden": false},\n'
        '        {"input_data": "-5\\n-1\\n-9", "expected_output": "-1", "is_hidden": true}\n'
        "      ]\n"
        "    }\n"
        "  ]\n"
        "}"
    )


def _normalize_and_validate_practice_item(
    raw: Dict[str, Any],
    *,
    requested_topic: str,
    requested_difficulty: str,
    learning_stage: str,
    allowed_topics: List[str],
    seen_titles: set[str],
) -> tuple[Optional[Dict[str, Any]], Optional[str]]:
    title = str(raw.get("title") or "").strip()[:255]
    if len(title) < 3:
        return None, "Missing or too-short question title."
    norm_t = _norm_title(title)
    if norm_t in seen_titles:
        return None, f"Duplicate title '{title}'."

    description = str(raw.get("description") or "").strip()
    if len(description) < 10:
        return None, f"Question '{title}' has missing description."

    spec = _stage_spec(learning_stage)
    stage_topics = [t for t in allowed_topics if t in spec["topics"]] or spec["topics"]
    if requested_topic.lower() not in ("mixed", "all", "auto") and requested_topic in allowed_topics:
        topic = requested_topic
    else:
        topic, _ = normalize_and_validate_topic(str(raw.get("topic") or stage_topics[0]), stage_topics)

    raw_diff = str(raw.get("difficulty") or "easy").strip().lower()
    if requested_difficulty in ("easy", "medium", "hard"):
        difficulty = requested_difficulty
    elif raw_diff in ("easy", "medium", "hard"):
        difficulty = raw_diff
    else:
        difficulty = "easy"

    raw_cases = raw.get("test_cases")
    if not isinstance(raw_cases, list) or not raw_cases:
        return None, f"Question '{title}' returned no test_cases."

    parsed_cases: List[Dict[str, Any]] = []
    for idx, tc in enumerate(raw_cases[:8]):
        if not isinstance(tc, dict):
            continue
        inp = _coerce_test_case_text(tc.get("input_data", tc.get("input", "")))
        exp = _coerce_test_case_text(tc.get("expected_output", tc.get("output", "")))
        if exp == "" and inp == "":
            continue
        is_hidden = bool(tc.get("is_hidden", idx >= 2))
        parsed_cases.append({"input_data": inp, "expected_output": exp, "is_hidden": is_hidden})

    if not parsed_cases:
        return None, f"Question '{title}' had zero valid test_cases."
    if all(c["is_hidden"] for c in parsed_cases):
        parsed_cases[0]["is_hidden"] = False

    reference_solution = str(raw.get("reference_solution") or "").strip()
    if not reference_solution:
        return None, f"Question '{title}' omitted reference_solution."

    input_format = str(raw.get("input_format") or "").strip()
    curr_err = _check_curriculum_compliance(
        learning_stage=learning_stage,
        reference_solution=reference_solution,
        input_format=input_format,
        test_cases=parsed_cases,
    )
    if curr_err:
        return None, f"Question '{title}' exceeds student level ({learning_stage}): {curr_err}"

    public_for_val = [{"input": c["input_data"], "expected_output": c["expected_output"]} for c in parsed_cases if not c["is_hidden"]]
    hidden_for_val = [{"input": c["input_data"], "expected_output": c["expected_output"]} for c in parsed_cases if c["is_hidden"]]
    ok_ref, ref_err = validate_coding_reference_solution(reference_solution, public_for_val, hidden_for_val)
    if not ok_ref:
        return None, f"Question '{title}' failed sandbox check: {ref_err}"

    starter_code = sanitize_coding_starter_code(
        str(raw.get("starter_code") or "# Write your Python solution here\n"),
        reference_solution,
    )

    first_public = next((c for c in parsed_cases if not c["is_hidden"]), parsed_cases[0])
    example_input = str(raw.get("example_input") or "").strip() or first_public["input_data"]
    example_output = str(raw.get("example_output") or "").strip() or first_public["expected_output"]

    raw_hints = raw.get("hints") or []
    hints: List[str] = []
    if isinstance(raw_hints, list):
        for h in raw_hints[:5]:
            txt = str(h.get("hint_text", h) if isinstance(h, dict) else h).strip()
            if txt and len(txt) <= 1800:
                hints.append(txt)
    if not hints:
        hints = [f"Break down the steps for {topic} and test your program on the sample input first."]

    seen_titles.add(norm_t)
    return {
        "title": title,
        "topic": topic,
        "difficulty": difficulty,
        "description": description,
        "input_format": input_format,
        "output_format": str(raw.get("output_format") or "").strip(),
        "constraints": str(raw.get("constraints") or "").strip(),
        "example_input": example_input,
        "example_output": example_output,
        "explanation": str(raw.get("explanation") or "").strip(),
        "starter_code": starter_code,
        "hints": hints,
        "test_cases": parsed_cases,
    }, None


def generate_practice_questions_with_ai(
    *,
    count: int,
    topic: str,
    difficulty: str,
    learning_stage: str = "loops",
    instructions: str = "",
    allowed_topics: List[str],
    existing_titles: List[str],
    provider_chain: List[Dict[str, Any]],
    on_provider_health: Optional[Callable[[str, bool, Optional[str], str], None]] = None,
) -> Dict[str, Any]:
    """Generate and sandbox-verify coding Practice Arena questions respecting the selected student curriculum stage."""
    if not provider_chain:
        raise AIProviderError(
            503,
            "No active AI provider configured. Enable a provider and add an API key in Admin Settings -> AI Providers.",
        )

    target_count = max(1, min(15, int(count)))
    seen_titles: set[str] = {_norm_title(t) for t in (existing_titles or []) if _norm_title(t)}
    avoid_list = list(existing_titles or [])
    accepted: List[Dict[str, Any]] = []
    rejection_notes: List[str] = []

    total_prompt_tokens = 0
    total_completion_tokens = 0
    provider_used = provider_chain[0]["provider"]
    model_used = provider_chain[0]["model"]
    used_fallback = False
    started_at = time.monotonic()

    sys_prompt = _build_practice_system_prompt()
    max_rounds = 3

    for round_idx in range(max_rounds):
        remaining = target_count - len(accepted)
        if remaining <= 0:
            break

        batch_target = min(remaining, 6)
        extra_note = instructions or ""
        if rejection_notes and round_idx > 0:
            extra_note = f"{extra_note}\nFix previous issue: {rejection_notes[-1]}".strip()

        usr_prompt = _build_practice_user_prompt(
            count=batch_target,
            topic=topic,
            difficulty=difficulty,
            learning_stage=learning_stage,
            instructions=extra_note,
            allowed_topics=allowed_topics,
            avoid_titles=avoid_list,
        )

        raw_text: Optional[str] = None
        last_err: Optional[Exception] = None

        for p_idx, cfg in enumerate(provider_chain):
            prov = cfg["provider"]
            mod = cfg["model"]
            key = cfg.get("api_key", "")
            base_url = cfg.get("base_url", "")
            try:
                raw_text = _call_llm_provider(
                    sys_prompt,
                    usr_prompt,
                    provider_override=prov,
                    api_key_override=key,
                    model_override=mod,
                    base_url_override=base_url,
                    json_mode=True,
                )
                provider_used = prov
                model_used = mod
                if p_idx > 0:
                    used_fallback = True
                total_prompt_tokens += _estimate_tokens(sys_prompt + usr_prompt)
                total_completion_tokens += _estimate_tokens(raw_text)
                if on_provider_health:
                    on_provider_health(prov, True, None, key)
                break
            except Exception as exc:  # noqa: BLE001
                last_err = exc
                logger.warning("Practice AI generation failed on provider=%s round=%s: %s", prov, round_idx + 1, exc)
                if on_provider_health:
                    on_provider_health(prov, False, str(exc), key)
                continue

        if raw_text is None:
            if accepted:
                break
            if isinstance(last_err, AIProviderError):
                raise last_err
            raise AIProviderError(502, f"All configured AI providers failed: {last_err}")

        try:
            payload = _extract_json_payload(raw_text)
        except Exception as exc:  # noqa: BLE001
            rejection_notes.append(f"Round {round_idx + 1}: invalid JSON from {provider_used}: {exc}")
            continue

        raw_items = payload.get("questions") if isinstance(payload, dict) else None
        if not isinstance(raw_items, list):
            rejection_notes.append(f"Round {round_idx + 1}: AI response missing 'questions' array.")
            continue

        for raw_item in raw_items:
            if len(accepted) >= target_count:
                break
            if not isinstance(raw_item, dict):
                continue
            item, reason = _normalize_and_validate_practice_item(
                raw_item,
                requested_topic=topic,
                requested_difficulty=difficulty,
                learning_stage=learning_stage,
                allowed_topics=allowed_topics,
                seen_titles=seen_titles,
            )
            if item:
                accepted.append(item)
                avoid_list.append(item["title"])
            elif reason:
                rejection_notes.append(reason)

    if not accepted:
        detail = rejection_notes[-1] if rejection_notes else "AI did not return valid Python coding challenges."
        raise AIProviderError(422, f"Failed to generate valid practice questions: {detail}")

    total_tokens = total_prompt_tokens + total_completion_tokens
    duration_ms = int((time.monotonic() - started_at) * 1000)
    return {
        "questions": accepted,
        "provider_used": provider_used,
        "model_used": model_used,
        "used_fallback": used_fallback,
        "prompt_tokens": total_prompt_tokens,
        "completion_tokens": total_completion_tokens,
        "total_tokens": total_tokens,
        "estimated_cost_usd": _estimate_cost_usd(provider_used, model_used, total_prompt_tokens, total_completion_tokens),
        "duration_ms": duration_ms,
        "rejection_notes": rejection_notes[:5],
    }
