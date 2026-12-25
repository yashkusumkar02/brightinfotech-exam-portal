"""AI-powered Practice Arena coding question generator reusing configured exam AI providers
and isolated Python sandbox verification.
"""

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


def _norm_title(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).strip()


def _build_practice_system_prompt() -> str:
    return (
        "You are an expert Python instructor designing hands-on coding challenges for the DRISHTI Practice Arena. "
        "Every challenge MUST be clear, beginner-accessible when Easy is requested, strictly solvable in standard Python 3, "
        "and include exact public & hidden test cases whose expected outputs match the reference_solution's printed stdout.\n"
        "Respond ONLY with valid JSON — no markdown prose outside JSON."
    )


def _build_practice_user_prompt(
    *,
    count: int,
    topic: str,
    difficulty: str,
    instructions: str,
    allowed_topics: List[str],
    avoid_titles: List[str],
) -> str:
    topic_rule = (
        f"Cover a varied beginner-friendly selection from: {', '.join(allowed_topics)}."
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

    return (
        f"Generate EXACTLY {count} distinct Python coding practice question(s).\n"
        f"{topic_rule}\n"
        f"{diff_rule}\n"
        f"{extra_block}"
        f"{avoid_block}\n"
        "CRITICAL IO & VALIDATION RULES:\n"
        "1. Every question MUST be a complete stdin -> stdout Python 3 program problem.\n"
        "2. 'reference_solution' MUST read input from stdin using input()/sys.stdin and print final result via print(). "
        "Do NOT leave helper functions uncalled.\n"
        "3. Prefer clean beginner-friendly stdin inputs such as single values or space-separated values "
        "(e.g. '10 20 30' parsed with map(int, input().split())) instead of raw Python bracket literals.\n"
        "4. 'starter_code' MUST only contain a simple comment/placeholder like '# Write your Python solution here\\n' — NEVER include the solution.\n"
        "5. Provide 3 or 4 test_cases per question: at least 1 public (is_hidden: false) matching example_input/example_output, and 1-2 hidden (is_hidden: true).\n"
        "6. Provide 2-3 helpful beginner hints in 'hints' without giving away full solution code.\n\n"
        "Return strict JSON in this exact structure:\n"
        "{\n"
        '  "questions": [\n'
        "    {\n"
        '      "title": "Short unique challenge title",\n'
        '      "topic": "Variables",\n'
        '      "difficulty": "easy",\n'
        '      "description": "Clear problem statement.",\n'
        '      "input_format": "Description of stdin input",\n'
        '      "output_format": "Description of stdout output",\n'
        '      "constraints": "Reasonable input constraints",\n'
        '      "example_input": "5",\n'
        '      "example_output": "Odd",\n'
        '      "explanation": "Brief walkthrough of sample input/output.",\n'
        '      "starter_code": "# Write your Python solution here\\n",\n'
        '      "hints": ["Hint 1", "Hint 2"],\n'
        '      "reference_solution": "n = int(input())\\nprint(\\"Even\\" if n % 2 == 0 else \\"Odd\\")",\n'
        '      "test_cases": [\n'
        '        {"input_data": "5", "expected_output": "Odd", "is_hidden": false},\n'
        '        {"input_data": "12", "expected_output": "Even", "is_hidden": false},\n'
        '        {"input_data": "0", "expected_output": "Even", "is_hidden": true}\n'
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

    if requested_topic.lower() not in ("mixed", "all", "auto") and requested_topic in allowed_topics:
        topic = requested_topic
    else:
        topic, _ = normalize_and_validate_topic(str(raw.get("topic") or "Variables"), allowed_topics)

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
        "input_format": str(raw.get("input_format") or "").strip(),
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
    instructions: str,
    allowed_topics: List[str],
    existing_titles: List[str],
    provider_chain: List[Dict[str, Any]],
    on_provider_health: Optional[Callable[[str, bool, Optional[str], str], None]] = None,
) -> Dict[str, Any]:
    """Generate and sandbox-verify coding Practice Arena questions using the configured AI failover chain."""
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
        usr_prompt = _build_practice_user_prompt(
            count=batch_target,
            topic=topic,
            difficulty=difficulty,
            instructions=instructions,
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
