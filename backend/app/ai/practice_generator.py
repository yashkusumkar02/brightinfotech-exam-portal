"""Curriculum-aware AI Practice Arena coding question generator reusing configured exam AI providers,
strict topic-checklist AST validation, and isolated Python sandbox verification.
"""

import logging
import re
import time
from typing import Any, Callable, Dict, List, Optional

from app.ai.curriculum import (
    CURRICULUM_MODULES,
    PRACTICE_QUESTION_TYPES,
    STAGE_TO_DEFAULT_TOPICS,
    build_curriculum_prompt_block,
    resolve_curriculum_capabilities,
    validate_question_curriculum_and_difficulty,
)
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


def _resolve_effective_topics(
    completed_topics: List[str] | None,
    learning_stage: str | None,
) -> List[str]:
    cleaned = [str(t).strip() for t in (completed_topics or []) if str(t).strip()]
    if cleaned:
        return cleaned
    stage_key = (learning_stage or "loops").strip().lower()
    return list(STAGE_TO_DEFAULT_TOPICS.get(stage_key, STAGE_TO_DEFAULT_TOPICS["loops"]))


def _build_practice_system_prompt(language: str) -> str:
    return (
        f"You are an expert {language.upper()} instructor designing beginner-friendly, curriculum-compliant coding challenges "
        "for the DRISHTI Practice Arena. Every challenge MUST strictly stay inside the instructor's selected taught concepts, "
        "never introduce untaught syntax (like .split(), map(), lists, or functions unless explicitly listed), and include "
        "verified test cases whose expected outputs match the reference_solution stdout.\n"
        "Respond ONLY with valid JSON — no markdown prose outside JSON."
    )


def _question_type_guidance(qtype: str) -> str:
    mapping = {
        "basic_coding": "Direct, straightforward coding task applying core learned concepts step by step.",
        "logic_building": "Logical reasoning problem using ONLY taught conditionals/loops without advanced syntax.",
        "output_prediction": "Present a clear snippet or tracing challenge and write an equivalent interactive stdin/stdout task.",
        "find_fix_error": "Describe a buggy requirement or edge case where the student implements the clean corrected program.",
        "real_world": "Practical beginner scenario (billing, attendance, grades, temperature, counts) using taught concepts only.",
        "concept_application": "Apply two or more selected concepts cleanly together.",
    }
    return mapping.get(qtype or "basic_coding", mapping["basic_coding"])


def _difficulty_guidance(difficulty: str) -> str:
    if difficulty == "easy":
        return "Difficulty EASY: Direct application of learned concepts, simple logic, one primary concept, beginner-friendly statements."
    if difficulty == "medium":
        return "Difficulty MEDIUM: Combine two or more learned concepts with moderate logical thinking, NO unfamiliar syntax."
    if difficulty == "hard":
        return "Difficulty HARD: Challenging multi-condition or loop iteration logic using ONLY the already-taught concepts — NEVER add untaught topics."
    return "Distribute difficulty across easy, medium, and hard while strictly staying inside taught concepts."


def _build_practice_user_prompt(
    *,
    count: int,
    language: str,
    topic: str,
    difficulty: str,
    question_type: str,
    selected_topics: List[str],
    instructions: str,
    allowed_topics: List[str],
    avoid_titles: List[str],
) -> str:
    curr_block = build_curriculum_prompt_block(selected_topics, language=language)
    caps = resolve_curriculum_capabilities(selected_topics)

    topic_rule = (
        f"Topic focus: Pick naturally from [{', '.join(selected_topics)}] (tagged under category from: {', '.join(allowed_topics)})."
        if topic.lower() in ("mixed", "all", "auto")
        else f"Every question MUST focus strictly on topic '{topic}'."
    )
    avoid_block = ""
    if avoid_titles:
        sample = avoid_titles[-25:]
        avoid_block = "\nDO NOT repeat or closely copy any of these existing titles:\n- " + "\n- ".join(sample) + "\n"

    extra_block = f"\nInstructor Additional Instructions:\n{instructions.strip()}\n" if instructions.strip() else ""

    if not caps["allow_split"]:
        multi_input_example = (
            '      "input_format": "Each input value on a separate line (read with separate input() lines).",\n'
            '      "example_input": "4\\n9\\n2",\n'
            '      "reference_solution": "a = int(input())\\nb = int(input())\\nc = int(input())\\n...",\n'
        )
    else:
        multi_input_example = (
            '      "input_format": "Clean stdin description",\n'
            '      "example_input": "4 9 2",\n'
            '      "reference_solution": "complete standalone runnable solution reading stdin and printing stdout",\n'
        )

    return (
        f"Generate EXACTLY {count} distinct {language.upper()} coding practice question(s).\n"
        f"{curr_block}\n"
        f"{_difficulty_guidance(difficulty)}\n"
        f"Question Style ({question_type}): {_question_type_guidance(question_type)}\n"
        f"{topic_rule}\n"
        f"{extra_block}"
        f"{avoid_block}\n"
        "CRITICAL IO & VALIDATION RULES:\n"
        "1. Every question MUST be a complete stdin -> stdout program.\n"
        "2. 'reference_solution' MUST read input from stdin and print the exact result to stdout.\n"
        "3. 'starter_code' MUST only contain '# Write your solution here\\n' — NEVER include solution logic.\n"
        "4. Provide 3 or 4 test_cases per question: at least 1 public (is_hidden: false) matching example_input/example_output, and 1-2 hidden (is_hidden: true).\n"
        "5. Provide 2-3 progressive beginner hints in 'hints' without giving away the answer.\n\n"
        "Return strict JSON in this exact format:\n"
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
    language: str,
    requested_topic: str,
    requested_difficulty: str,
    selected_topics: List[str],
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

    input_format = str(raw.get("input_format") or "").strip()
    output_format = str(raw.get("output_format") or "").strip()
    curr_ok, curr_err, validation_summary = validate_question_curriculum_and_difficulty(
        language=language,
        selected_topics=selected_topics,
        difficulty=difficulty,
        question_type="coding",
        question_text=f"{title}\n{description}",
        topic=topic,
        reference_solution=reference_solution,
        starter_code=None,
        input_format=input_format,
        output_format=output_format,
        test_cases=parsed_cases,
    )
    if not curr_ok:
        return None, f"Question '{title}' failed curriculum check: {curr_err}"

    if language == "python":
        public_for_val = [
            {"input": c["input_data"], "expected_output": c["expected_output"]}
            for c in parsed_cases
            if not c["is_hidden"]
        ]
        hidden_for_val = [
            {"input": c["input_data"], "expected_output": c["expected_output"]}
            for c in parsed_cases
            if c["is_hidden"]
        ]
        ok_ref, ref_err = validate_coding_reference_solution(reference_solution, public_for_val, hidden_for_val)
        if not ok_ref:
            return None, f"Question '{title}' failed sandbox check: {ref_err}"
        validation_summary["test_cases_validated"] = True
        starter_code = sanitize_coding_starter_code(
            str(raw.get("starter_code") or "# Write your Python solution here\n"),
            reference_solution,
        )
    else:
        validation_summary["test_cases_validated"] = False
        validation_summary["notes"] = f"Generated for {language}; multi-language sandbox execution unavailable."
        starter_code = f"// Write your {language} solution here\n"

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
        hints = [f"Break down the problem step by step using {', '.join(selected_topics[:3])}."]

    seen_titles.add(norm_t)
    return {
        "title": title,
        "language": language,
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
        "reference_solution": reference_solution,
        "curriculum_topics": selected_topics,
        "validation_summary": validation_summary,
        "hints": hints,
        "test_cases": parsed_cases,
    }, None


def generate_practice_questions_with_ai(
    *,
    count: int,
    topic: str,
    difficulty: str,
    language: str = "python",
    question_type: str = "basic_coding",
    completed_topics: List[str] | None = None,
    learning_stage: str = "loops",
    instructions: str = "",
    allowed_topics: List[str],
    existing_titles: List[str],
    provider_chain: List[Dict[str, Any]],
    on_provider_health: Optional[Callable[[str, bool, Optional[str], str], None]] = None,
) -> Dict[str, Any]:
    """Generate and validate curriculum-compliant Practice Arena coding questions."""
    if not provider_chain:
        raise AIProviderError(
            503,
            "No active AI provider configured. Enable a provider and add an API key in Admin Settings -> AI Providers.",
        )

    lang = (language or "python").strip().lower()
    effective_topics = _resolve_effective_topics(completed_topics, learning_stage)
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

    sys_prompt = _build_practice_system_prompt(lang)
    max_rounds = 3

    for round_idx in range(max_rounds):
        remaining = target_count - len(accepted)
        if remaining <= 0:
            break

        batch_target = min(remaining, 6)
        extra_note = instructions or ""
        if rejection_notes and round_idx > 0:
            extra_note = f"{extra_note}\nFix previous curriculum/validation rejection: {rejection_notes[-1]}".strip()

        usr_prompt = _build_practice_user_prompt(
            count=batch_target,
            language=lang,
            topic=topic,
            difficulty=difficulty,
            question_type=question_type,
            selected_topics=effective_topics,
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
                language=lang,
                requested_topic=topic,
                requested_difficulty=difficulty,
                selected_topics=effective_topics,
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
        raise AIProviderError(422, f"Failed to generate valid curriculum-compatible practice questions: {detail}")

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
        "curriculum_topics": effective_topics,
    }
