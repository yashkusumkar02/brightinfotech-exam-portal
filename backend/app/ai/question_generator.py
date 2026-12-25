"""Advanced AI-powered on-demand question generation engine with multi-provider fallback,
strict schema/difficulty/marks validation, and semantic duplicate detection.
"""

import ast
from collections import Counter
from contextlib import contextmanager
import hashlib
import json
import logging
import random
import re
import threading
import time
from typing import Any, Callable, Dict, List, Set, Tuple, TypeVar

from google import genai
from google.genai import errors as genai_errors
from google.genai import types as genai_types
import httpx
from pydantic import ValidationError

from app.ai.curriculum import (
    build_curriculum_prompt_block,
    validate_question_curriculum_and_difficulty,
)
from app.code_execution.sandbox import execute_python_code
from app.core.config import get_settings
from app.schemas.schemas import AIGenerateRequest, AIRegenerateSingleRequest, QuestionCreate

logger = logging.getLogger(__name__)

_ai_cond = threading.Condition()
_ai_active = 0
_ai_queued = 0
_ai_max_concurrency_observed = 4


def get_ai_concurrency_stats() -> Dict[str, int]:
    """Return live AI generation concurrency and queue depth metrics."""
    with _ai_cond:
        return {
            "active_generations": _ai_active,
            "queued_requests": _ai_queued,
            "max_concurrency": _ai_max_concurrency_observed,
        }


@contextmanager
def acquire_ai_generation_slot(max_concurrency: int = 4, timeout_sec: float = 60.0):
    """Bound simultaneous AI calls cleanly across concurrent students without overloading providers."""
    global _ai_active, _ai_queued, _ai_max_concurrency_observed
    limit = max(1, int(max_concurrency or 4))
    deadline = time.monotonic() + timeout_sec
    with _ai_cond:
        _ai_max_concurrency_observed = limit
        _ai_queued += 1
        try:
            while _ai_active >= limit:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise AIProviderError(503, "AI generation queue is busy. Please retry in a few seconds.")
                _ai_cond.wait(timeout=remaining)
            _ai_active += 1
        finally:
            _ai_queued = max(0, _ai_queued - 1)
    try:
        yield
    finally:
        with _ai_cond:
            _ai_active = max(0, _ai_active - 1)
            _ai_cond.notify(1)


def _estimate_tokens(text: str) -> int:
    return max(1, len(text or "") // 4) if text else 0


def _estimate_cost_usd(provider: str, model: str, prompt_tokens: int, completion_tokens: int) -> float:
    m = (model or "").lower()
    if "gpt-4o-mini" in m or "gemini" in m or "llama" in m or "gpt-oss" in m:
        in_rate, out_rate = 0.00015, 0.0006
    else:
        in_rate, out_rate = 0.001, 0.003
    cost = (prompt_tokens / 1000.0) * in_rate + (completion_tokens / 1000.0) * out_rate
    return round(cost, 6)

T = TypeVar("T")

TRANSIENT_STATUS_CODES = {429, 500, 502, 503, 504}

DEFAULT_MODELS = {
    "gemini": "gemini-2.5-flash",
    "groq": "llama-3.3-70b-versatile",
    "openrouter": "openai/gpt-4o-mini",
    "grok": "grok-4.7",
    "openai": "gpt-4o-mini",
    "anthropic": "claude-3-5-haiku-latest",
    "ollama": "llama3.2",
    "openai_compatible": "llama-3.3-70b-versatile",
}


class AIProviderError(Exception):
    """Structured error raised when an AI provider call fails."""

    def __init__(self, status_code: int, user_message: str) -> None:
        super().__init__(user_message)
        self.status_code = status_code
        self.user_message = user_message


def _sanitize_error_text(text: str, api_key: str = "") -> str:
    """Redact any API keys, query key parameters, or bearer tokens from error messages/logs."""
    cleaned = text or ""
    if api_key:
        cleaned = cleaned.replace(api_key, "[REDACTED]")
    cleaned = re.sub(r"([?&]key=)[^&\s]+", r"\1[REDACTED]", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"(Bearer\s+)[A-Za-z0-9._\-]+", r"\1[REDACTED]", cleaned, flags=re.IGNORECASE)
    return cleaned


def _resolve_model_for_provider(provider: str, configured_model: str) -> str:
    model = (configured_model or "").strip()
    if not model:
        return DEFAULT_MODELS.get(provider, "llama-3.3-70b-versatile")
    if provider == "gemini" and model.startswith(("gpt-", "claude-", "grok-", "llama-")):
        return DEFAULT_MODELS["gemini"]
    if provider == "grok" and model.startswith(("gpt-", "claude-", "gemini-", "llama-")):
        return DEFAULT_MODELS["grok"]
    if provider == "groq" and model.startswith(("gpt-4", "gpt-3.5", "claude-", "gemini-", "grok-")):
        return DEFAULT_MODELS["groq"]
    return model


def _map_status_code_to_error(
    status_code: int,
    provider: str,
    model: str,
    detail: str = "",
    api_key: str = "",
) -> AIProviderError:
    safe_detail = _sanitize_error_text(detail, api_key)[:240]
    suffix = f" ({safe_detail})" if safe_detail else ""

    messages = {
        400: f"Bad request sent to {provider} (HTTP 400): check prompt parameters or model configuration for '{model}'.{suffix}",
        401: f"Authentication failed for {provider} (HTTP 401): verify your API key in Admin Settings.{suffix}",
        403: f"Permission denied by {provider} (HTTP 403): API key lacks access to '{model}' or billing/region restrictions apply.{suffix}",
        404: f"Model or endpoint not found on {provider} (HTTP 404): verify AI Model '{model}' is valid and enabled.{suffix}",
        429: f"Rate limit or quota exceeded on {provider} (HTTP 429): please wait briefly or check your API quota/billing.{suffix}",
        500: f"{provider} encountered an internal server error (HTTP 500) after retries. Please try again shortly.{suffix}",
        502: f"Bad gateway received from {provider} upstream (HTTP 502) after retries.{suffix}",
        503: f"{provider} service is temporarily unavailable or overloaded (HTTP 503) for model '{model}' after retries.{suffix}",
        504: f"{provider} gateway timeout (HTTP 504) after retries: try again shortly.{suffix}",
    }
    msg = messages.get(
        status_code,
        f"{provider} request failed with HTTP {status_code} for model '{model}'.{suffix}",
    )
    mapped_code = status_code if status_code in messages else 502
    return AIProviderError(mapped_code, msg)


def _parse_retry_after_seconds(raw_msg: str, headers: Any = None) -> float | None:
    """Extract wait duration from HTTP Retry-After header or provider message ('try again in X.Ys')."""
    if headers:
        ra = headers.get("retry-after") or headers.get("Retry-After")
        if ra is not None:
            try:
                return max(0.2, float(ra))
            except (TypeError, ValueError):
                pass
    match = re.search(r"try again in\s+(\d+(?:\.\d+)?)\s*(ms|s)\b", raw_msg or "", re.IGNORECASE)
    if match:
        val = float(match.group(1))
        if match.group(2).lower() == "ms":
            val /= 1000.0
        return max(0.2, val)
    return None


def _is_quota_exhausted_message(raw_msg: str) -> bool:
    low = (raw_msg or "").lower()
    return any(
        tok in low
        for tok in (
            "exceeded your current quota",
            "insufficient_quota",
            "quota exceeded",
            "billing",
            "credit balance",
            "daily limit",
        )
    )


def _retry_with_backoff(
    fn: Callable[[], T],
    *,
    provider: str,
    model: str,
    api_key: str,
    max_retries: int = 3,
    base_delay: float = 0.5,
    max_delay: float = 8.0,
) -> T:
    """Execute `fn` with exponential backoff + jitter on transient errors; avoid retrying hard quota exhaustion."""
    last_error: AIProviderError | None = None

    for attempt in range(max_retries + 1):
        suggested_wait: float | None = None
        try:
            return fn()
        except AIProviderError as exc:
            last_error = exc
            if exc.status_code not in TRANSIENT_STATUS_CODES or attempt >= max_retries:
                raise
            if exc.status_code == 429 and _is_quota_exhausted_message(exc.user_message):
                raise
            if exc.status_code == 429:
                suggested_wait = _parse_retry_after_seconds(exc.user_message)
        except genai_errors.APIError as exc:
            code = int(getattr(exc, "code", None) or 502)
            raw_msg = str(getattr(exc, "message", "") or exc)
            mapped = _map_status_code_to_error(code, provider, model, raw_msg, api_key)
            last_error = mapped
            if code not in TRANSIENT_STATUS_CODES or attempt >= max_retries:
                raise mapped from exc
            if code == 429 and _is_quota_exhausted_message(raw_msg):
                raise mapped from exc
            if code == 429:
                suggested_wait = _parse_retry_after_seconds(raw_msg)
        except httpx.HTTPStatusError as exc:
            code = exc.response.status_code
            raw_msg = exc.response.text
            mapped = _map_status_code_to_error(code, provider, model, raw_msg, api_key)
            last_error = mapped
            if code not in TRANSIENT_STATUS_CODES or attempt >= max_retries:
                raise mapped from exc
            if code == 429 and _is_quota_exhausted_message(raw_msg):
                raise mapped from exc
            if code == 429:
                suggested_wait = _parse_retry_after_seconds(raw_msg, exc.response.headers)
        except (httpx.TimeoutException, httpx.ConnectError) as exc:
            mapped = AIProviderError(
                504 if isinstance(exc, httpx.TimeoutException) else 503,
                f"Network error communicating with {provider}: {_sanitize_error_text(str(exc), api_key)}",
            )
            last_error = mapped
            if attempt >= max_retries:
                raise mapped from exc

        if suggested_wait is not None:
            delay = min(20.0, suggested_wait + 0.5)
        else:
            delay = min(max_delay, base_delay * (2 ** attempt)) * random.uniform(0.5, 1.0)
        logger.warning(
            "Transient AI error from %s (%s) on attempt %d/%d; retrying in %.2fs",
            provider,
            last_error.status_code if last_error else "unknown",
            attempt + 1,
            max_retries,
            delay,
        )
        time.sleep(delay)

    if last_error is not None:
        raise last_error
    raise AIProviderError(503, f"{provider} failed after retries.")


def parse_syllabus_prompt(raw_prompt: str) -> Dict[str, Any]:
    """Parse a ChatGPT-style pasted syllabus prompt into structured generation parameters."""
    course_match = re.search(r"Course\s*:\s*(.+)", raw_prompt, re.IGNORECASE)
    difficulty_match = re.search(r"Difficulty\s*:\s*(Easy|Medium|Hard)", raw_prompt, re.IGNORECASE)
    mcq_match = re.search(r"MCQ\s*:\s*(\d+)", raw_prompt, re.IGNORECASE)
    output_match = re.search(r"Output[- ]?Based\s*:\s*(\d+)", raw_prompt, re.IGNORECASE)
    debug_match = re.search(r"Debugging\s*:\s*(\d+)", raw_prompt, re.IGNORECASE)
    coding_match = re.search(r"Coding(?:\s+Questions)?\s*:\s*(\d+)", raw_prompt, re.IGNORECASE)
    marks_match = re.search(r"Total\s+Marks\s*:\s*(\d+(?:\.\d+)?)", raw_prompt, re.IGNORECASE)
    duration_match = re.search(r"Duration\s*:\s*(\d+)", raw_prompt, re.IGNORECASE)

    topics: List[str] = []
    topics_block = re.search(
        r"Completed\s+Topics\s*:\s*(.*?)(?:\n\s*(?:Difficulty|Total\s+Questions|MCQ|Additional)|$)",
        raw_prompt,
        re.IGNORECASE | re.DOTALL,
    )
    if topics_block:
        for line in topics_block.group(1).splitlines():
            cleaned = re.sub(r"^\s*(?:\d+[\.\)]|[-*])\s*", "", line).strip()
            if cleaned:
                topics.append(cleaned)

    instr_match = re.search(
        r"Additional\s+instructions\s*:\s*(.*)",
        raw_prompt,
        re.IGNORECASE | re.DOTALL,
    )

    return {
        "course_name": course_match.group(1).strip() if course_match else "Python Programming",
        "completed_topics": topics,
        "difficulty": difficulty_match.group(1).lower() if difficulty_match else "medium",
        "mcq_count": int(mcq_match.group(1)) if mcq_match else 0,
        "output_count": int(output_match.group(1)) if output_match else 0,
        "debugging_count": int(debug_match.group(1)) if debug_match else 0,
        "coding_count": int(coding_match.group(1)) if coding_match else 0,
        "total_marks": float(marks_match.group(1)) if marks_match else 20.0,
        "duration_minutes": int(duration_match.group(1)) if duration_match else 60,
        "additional_instructions": instr_match.group(1).strip() if instr_match else "",
    }


def _build_system_prompt() -> str:
    return (
        "You are an expert Python & Computer Science examiner designing rigorous, fair, original examination "
        "questions for BrightInfoTech. Output ONLY valid JSON matching the requested schema—no markdown fences, "
        "no commentary. Strictly restrict all questions to the configured syllabus topics and reference content. "
        "NEVER introduce concepts outside the syllabus (e.g. no OOP/classes, file I/O, exception handling, or "
        "NumPy/Pandas unless explicitly listed in syllabus topics). Calibrate difficulty strictly: "
        "easy=basic syntax/fundamentals; medium=multi-step logic, debugging, scope, nested loops, or list/dict "
        "processing; hard=algorithmic problem solving, multi-condition datasets, boundary debugging, or complexity. "
        "NEVER tag trivial 1-step questions (like counting range(3) prints or positive/negative checks) as medium/hard. "
        "For every coding question: set 'starter_code' strictly to '# Write your code here\\n' (NEVER include any "
        "solution logic in starter_code), and ensure 'reference_solution' is a complete standalone Python 3 script "
        "reading stdin using input() (e.g. input(), int(input()), float(input())) and printing via print() at top level. "
        "NEVER use import sys, sys.stdin, or sys.stdin.readline() in reference_solution."
    )


def _build_user_prompt(
    req: AIGenerateRequest,
    avoid_stems: List[str] | None = None,
    seed_hint: str = "",
) -> str:
    topics_str = ", ".join(req.completed_topics) if req.completed_topics else "Python Fundamentals"
    total_q = (
        req.mcq_count
        + req.multiple_select_count
        + req.output_count
        + req.debugging_count
        + req.coding_count
        + req.conceptual_count
    )
    is_beginner_mode = req.difficulty == "easy" or (
        req.hard_count == 0 and req.easy_count >= req.medium_count
    )
    if req.coding_count > 0 and req.mcq_count == 0 and req.output_count == 0:
        schema_items_hint = {
            "course_name": req.course_name,
            "topic": "allowed topic",
            "difficulty": "easy|medium" if req.hard_count == 0 else "easy|medium|hard",
            "question_type": "coding",
            "question_text": "clear beginner-friendly problem statement" if is_beginner_mode else "clear problem statement",
            "marks": 5.0,
            "options": [],
            "input_description": "stdin description",
            "output_description": "stdout description",
            "constraints": "constraints",
            "starter_code": "# Write your code here\n",
            "reference_solution": "complete standalone Python 3 script reading input() and calling print()",
            "public_test_cases": [{"input": "10\n20", "expected_output": "30", "weight": 1.0}],
            "hidden_test_cases": [{"input": "7\n3", "expected_output": "10", "weight": 1.0}],
        }
    elif req.output_count > 0 and req.mcq_count == 0 and req.coding_count == 0:
        schema_items_hint = {
            "course_name": req.course_name,
            "topic": "allowed topic",
            "difficulty": "easy|medium|hard",
            "question_type": "output_based",
            "question_text": "concise prompt asking what the Python code outputs",
            "code_snippet": "multi-line runnable Python snippet with print()",
            "marks": 2.0,
            "options": ["out1", "out2", "out3", "out4"],
            "correct_answer": "exact matching output string",
            "explanation": "<=20 word explanation",
        }
    else:
        schema_items_hint = {
            "course_name": req.course_name,
            "topic": "allowed topic",
            "difficulty": "easy|medium|hard",
            "question_type": "mcq|output_based|coding",
            "question_text": "concise question / problem statement",
            "code_snippet": "python snippet for output_based/debugging or null",
            "marks": 2.0,
            "options": ["opt1", "opt2", "opt3", "opt4"],
            "correct_answer": "exact option string (or null for coding)",
            "explanation": "<=20 word explanation",
            "input_description": "for coding questions or null",
            "output_description": "for coding questions or null",
            "constraints": "for coding questions or null",
            "starter_code": "# Write your code here\n",
            "reference_solution": "complete standalone Python 3 script reading input() and calling print(), or null",
            "public_test_cases": [{"input": "10", "expected_output": "Even", "weight": 1.0}],
            "hidden_test_cases": [{"input": "7", "expected_output": "Odd", "weight": 1.0}],
        }
    schema_hint = {"questions": [schema_items_hint]}
    diff_line = (
        f"Exact difficulty: easy={req.easy_count}, medium={req.medium_count}, hard={req.hard_count}."
        if (req.easy_count + req.medium_count + req.hard_count) == total_q and total_q > 0
        else f"Difficulty: {req.difficulty}"
    )

    ref_section = ""
    if req.syllabus_text and req.syllabus_text.strip():
        ref_section = f"\nSyllabus Ref:\n{req.syllabus_text[:2500]}\n"

    avoid_section = ""
    if avoid_stems:
        trimmed_stems = [re.sub(r"\s+", " ", s).strip()[:130] for s in avoid_stems[-25:]]
        avoid_section = "\nAvoid repeating or cloning these existing problems/snippets:\n" + "\n".join(f"- {s}" for s in trimmed_stems) + "\n"

    type_parts = [
        f"{name}={cnt}"
        for name, cnt in (
            ("mcq", req.mcq_count),
            ("multiple_select", req.multiple_select_count),
            ("output_based", req.output_count),
            ("debugging", req.debugging_count),
            ("coding", req.coding_count),
            ("conceptual", req.conceptual_count),
        )
        if cnt > 0
    ]
    active_type_names = [
        name
        for name, cnt in (("mcq", req.mcq_count), ("output_based", req.output_count), ("coding", req.coding_count))
        if cnt > 0
    ]
    focus_type_rule = (
        f"- Generate STRICTLY ONLY question_type='{active_type_names[0]}' (all {total_q} items). Do NOT emit other question types.\n"
        if len(active_type_names) == 1
        else "- Allowed types ONLY: mcq, output_based, coding.\n"
    )
    active_rule_lines = [focus_type_rule]
    active_rule_lines.append(
        "- Variety: do NOT repeat existing concepts with different numbers; use distinct code logic, scenarios, debugging bugs, and data structures.\n"
    )
    active_rule_lines.append(
        "- Difficulty calibration: NEVER mark trivial questions as medium/hard. Medium MUST need >=2 reasoning steps (loops+conditions, scope, debugging, nested loops, list/dict manipulation). Hard MUST need deeper algorithmic reasoning, edge cases, nested structures, or time-complexity analysis.\n"
    )
    active_rule_lines.append(
        "- Syllabus scope: ONLY use listed topics/reference content; do NOT use OOP/classes, open()/files, try/except, or external libs unless listed.\n"
    )
    if getattr(req, "completed_topics", None):
        curr_block = build_curriculum_prompt_block(
            req.completed_topics,
            language=getattr(req, "coding_language", "python") or "python",
        )
        if curr_block:
            active_rule_lines.append(f"- Curriculum Guardrails:\n{curr_block}\n")
    if is_beginner_mode:
        active_rule_lines.append(
            "- BEGINNER / FIRST-TIME PYTHON LEARNER MODE: Students are learning Python for the first time. Generate clear, straightforward, basic-level questions ONLY — NEVER include hard algorithmic tricks, nested comprehensions, or confusing edge-case traps. For coding problems, use single-concept beginner tasks (basic input()/print(), simple arithmetic/if-else, single loop, basic string/list/tuple/set operations) with plain step-by-step Input Format & Output Format.\n"
        )
    if req.mcq_count > 0 or len(active_type_names) != 1:
        active_rule_lines.append(
            "- mcq: 4 distinct non-empty strings in 'options' (include 'code_snippet' for debugging/analysis MCQs), exact match in 'correct_answer', concise 'explanation'.\n"
        )
    if req.output_count > 0 or len(active_type_names) != 1:
        active_rule_lines.append(
            "- output_based (Output Prediction): multi-line valid Python 'code_snippet' with genuine print() tracing (not simple string repeat or range(3)), 4 distinct possible outputs in 'options', exact match in 'correct_answer', concise 'explanation'.\n"
        )
    if req.coding_count > 0 or len(active_type_names) != 1:
        has_container_topic = any(
            k in topics_str.lower() for k in ("list", "tuple", "set", "dict", "split", "full")
        )
        active_rule_lines.append(
            f"- coding (Programming): {'clear, straightforward beginner problem' if is_beginner_mode else 'non-trivial problem statement'} requiring stdin input and stdout output, clear line-by-line 'input_description' (e.g. 'Line 1: first integer\\nLine 2: second integer'), 'output_description', 'constraints', 'starter_code' set strictly to '# Write your code here\\n' (NEVER put solution code in starter_code), complete runnable top-level 'reference_solution' reading raw stdin cleanly with input() / int(input()) (NEVER use import sys, sys.stdin.readline(), eval(), or ast.literal_eval()) and printing result with print(), >=2 'public_test_cases', >=2 'hidden_test_cases' with raw stdin 'input' and exact stdout 'expected_output' matching reference_solution, options=[].\n"
        )
        if has_container_topic:
            active_rule_lines.append(
                "- coding STDIN/STDOUT FORMAT (CRITICAL for Lists, Tuples, Sets, Dictionaries): NEVER put Python container brackets/literals like '[1, 2, 3]', '(1, 2, 3)', '{1, 2, 3}', or \"{'a': 1}\" in test-case 'input'! Always pass clean plain stdin: space-separated items on a line (e.g. '10 20 30 20' for a tuple/set/list, or Line 1 + Line 2 for two sets/tuples), and for dictionaries pass count N on Line 1 followed by N lines of 'key value' pairs. Construct the tuple/set/dict inside Python from input().split(). For Set/Dictionary outputs, always sort output deterministically (e.g. ' '.join(map(str, sorted(res))) or sorted 'key: value' lines) — NEVER print an unordered raw Python set like '{1, 2}'.\n"
            )

    return (
        f"Generate {total_q} genuinely distinct questions for {req.course_name} (Seed:{seed_hint or 'd'}). "
        f"Topics ONLY: [{topics_str}]. {diff_line} Counts: {', '.join(type_parts)}. TotalMarks={req.total_marks}.\n"
        f"{req.additional_instructions}{ref_section}{avoid_section}\n"
        "Rules & Quality Rubric:\n"
        + "".join(active_rule_lines)
        + f"Return JSON: {json.dumps(schema_hint, separators=(',', ':'))}"
    )


class BatchParseError(ValueError):
    """Raised when an AI provider returned HTTP 200 but malformed/unparseable JSON payload."""

    def __init__(self, message: str, usage: Dict[str, int] | None = None) -> None:
        super().__init__(message)
        self.usage = usage or {}


class BatchValidationError(ValueError):
    """Raised when parsed AI questions failed schema, syllabus, or sandbox validation."""
    def __init__(self, message: str, metrics: Dict[str, Any] | None = None):
        super().__init__(message)
        self.metrics = metrics or {}


def _iter_json_candidates(text: str) -> List[Any]:
    """Decode one or more JSON objects/arrays cleanly while ignoring trailing prose ('Extra data')."""
    decoder = json.JSONDecoder()
    decoded: List[Any] = []
    idx = 0
    length = len(text)
    while idx < length:
        brace_pos = text.find("{", idx)
        bracket_pos = text.find("[", idx)
        starts = [p for p in (brace_pos, bracket_pos) if p != -1]
        if not starts:
            break
        start = min(starts)
        try:
            obj, end_idx = decoder.raw_decode(text, start)
            decoded.append(obj)
            idx = end_idx
        except json.JSONDecodeError:
            idx = start + 1
    return decoded


def _extract_json_payload(raw_text: str) -> Dict[str, Any]:
    """Extract JSON payload robustly even with <think> tags, markdown fences, or Extra data after JSON."""
    cleaned = re.sub(r"<think>[\s\S]*?</think>", "", raw_text or "", flags=re.IGNORECASE).strip()

    # Collect fenced code block contents first if present anywhere in the response
    fenced_blocks = [m.strip() for m in re.findall(r"```(?:json)?\s*([\s\S]*?)```", cleaned, flags=re.IGNORECASE) if m.strip()]
    strip_edges = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
    strip_edges = re.sub(r"\s*```$", "", strip_edges).strip()

    candidates_to_scan: List[str] = []
    if fenced_blocks:
        candidates_to_scan.append("\n".join(fenced_blocks))
    if strip_edges and strip_edges not in candidates_to_scan:
        candidates_to_scan.append(strip_edges)

    # Fast path for clean single JSON payload
    for candidate in candidates_to_scan:
        try:
            direct = json.loads(candidate)
            if isinstance(direct, dict):
                return direct
            if isinstance(direct, list):
                return {"questions": [x for x in direct if isinstance(x, dict)]}
        except json.JSONDecodeError:
            pass

    # Fallback: raw_decode scan handles trailing commentary / Extra data and concatenated JSON chunks
    for candidate in candidates_to_scan:
        decoded_items = _iter_json_candidates(candidate)
        if not decoded_items:
            continue

        merged_questions: List[Any] = []
        first_dict: Dict[str, Any] | None = None
        for item in decoded_items:
            if isinstance(item, dict):
                if first_dict is None:
                    first_dict = item
                q_list = item.get("questions")
                if isinstance(q_list, list):
                    merged_questions.extend(q_list)
                elif "question_text" in item and "questions" not in item:
                    merged_questions.append(item)
            elif isinstance(item, list):
                dict_elems = [x for x in item if isinstance(x, dict)]
                if dict_elems:
                    merged_questions.extend(dict_elems)

        if merged_questions:
            base = dict(first_dict) if isinstance(first_dict, dict) else {}
            base["questions"] = merged_questions
            return base
        if first_dict is not None:
            return first_dict

    # Preserve genuine JSONDecodeError diagnostics when no valid JSON exists anywhere
    return json.loads(strip_edges or cleaned)


def _extract_responses_text(data: Dict[str, Any]) -> str:
    if isinstance(data.get("output_text"), str) and data["output_text"].strip():
        return data["output_text"].strip()

    parts: List[str] = []
    for item in data.get("output") or []:
        for content in item.get("content") or []:
            text_val = content.get("text")
            if isinstance(text_val, str) and text_val.strip():
                parts.append(text_val)
    if parts:
        return "\n".join(parts).strip()

    choices = data.get("choices") or []
    if choices:
        return ((choices[0].get("message") or {}).get("content") or "").strip()
    return ""


def _call_gemini_interactions(
    system_prompt: str,
    user_prompt: str,
    api_key: str,
    model: str,
    *,
    json_mode: bool = True,
    max_output_tokens: int | None = None,
) -> str:
    client = genai.Client(
        api_key=api_key,
        http_options=genai_types.HttpOptions(
            retry_options=genai_types.HttpRetryOptions(attempts=1),
            timeout=60000,
        ),
    )
    gen_config: Dict[str, Any] = {"temperature": 0.5 if json_mode else 0.0}
    if max_output_tokens is not None:
        gen_config["max_output_tokens"] = max_output_tokens

    kwargs: Dict[str, Any] = {
        "model": model,
        "input": user_prompt,
        "system_instruction": system_prompt,
        "generation_config": gen_config,
    }
    if json_mode:
        kwargs["response_mime_type"] = "application/json"

    def _invoke() -> str:
        interaction = client.interactions.create(**kwargs)
        text = (getattr(interaction, "output_text", None) or "").strip()
        if not text:
            raise AIProviderError(502, f"Gemini model '{model}' returned an empty response.")
        return text

    return _retry_with_backoff(_invoke, provider="gemini", model=model, api_key=api_key)


def _call_xai_grok_responses(
    system_prompt: str,
    user_prompt: str,
    api_key: str,
    model: str,
    base_url: str = "",
    *,
    json_mode: bool = True,
    max_tokens: int | None = None,
) -> str:
    root = base_url.strip() or "https://api.x.ai/v1"
    url = root.rstrip("/") + "/responses"
    payload: Dict[str, Any] = {
        "model": model,
        "instructions": system_prompt,
        "input": user_prompt,
        "temperature": 0.5 if json_mode else 0.0,
    }
    if json_mode:
        payload["text"] = {"format": {"type": "json_object"}}
    if max_tokens is not None:
        payload["max_output_tokens"] = max_tokens

    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}

    def _invoke() -> str:
        with httpx.Client(timeout=60) as client:
            resp = client.post(url, json=payload, headers=headers)
            resp.raise_for_status()
            data = resp.json()
        text = _extract_responses_text(data)
        if not text:
            raise AIProviderError(502, f"xAI Grok model '{model}' returned an empty response.")
        return text

    return _retry_with_backoff(_invoke, provider="grok", model=model, api_key=api_key)


def _call_llm_provider(
    system_prompt: str,
    user_prompt: str,
    provider_override: str | None = None,
    *,
    api_key_override: str | None = None,
    model_override: str | None = None,
    base_url_override: str | None = None,
    json_mode: bool = True,
    max_tokens: int | None = None,
) -> str:
    settings = get_settings()
    provider = (provider_override or settings.AI_PROVIDER).lower()
    api_key = (api_key_override or "").strip()
    if not api_key and provider != "ollama":
        raise AIProviderError(
            503,
            f"No API key is configured for '{provider}'. Please configure it in Admin Settings -> AI Providers and test the connection.",
        )

    configured_model = (model_override if model_override is not None else settings.AI_MODEL) or ""
    custom_base = (base_url_override if base_url_override is not None else settings.AI_BASE_URL) or ""

    if provider == "gemini":
        model = _resolve_model_for_provider("gemini", configured_model)
        return _call_gemini_interactions(
            system_prompt,
            user_prompt,
            api_key,
            model,
            json_mode=json_mode,
            max_output_tokens=max_tokens,
        )

    if provider == "grok":
        if api_key.startswith("gsk_"):
            raise AIProviderError(
                400,
                "The uploaded key starts with 'gsk_' (Groq Console key). Select 'Groq' as AI Provider or enter an xAI Grok key ('xai-...').",
            )
        model = _resolve_model_for_provider("grok", configured_model)
        return _call_xai_grok_responses(
            system_prompt,
            user_prompt,
            api_key,
            model,
            base_url=custom_base,
            json_mode=json_mode,
            max_tokens=max_tokens,
        )

    if provider in ("groq", "openrouter", "openai", "ollama", "openai_compatible"):
        if provider == "groq":
            base_url = custom_base.strip() or "https://api.groq.com/openai/v1"
            model = _resolve_model_for_provider("groq", configured_model)
        elif provider == "openrouter":
            base_url = custom_base.strip() or "https://openrouter.ai/api/v1"
            model = configured_model.strip() or DEFAULT_MODELS["openrouter"]
        elif provider == "ollama":
            base_url = custom_base.strip() or "http://localhost:11434/v1"
            model = configured_model.strip() or DEFAULT_MODELS["ollama"]
            if not api_key:
                api_key = "ollama"
        else:
            base_url = custom_base.strip() or "https://api.openai.com/v1"
            model = configured_model.strip() or DEFAULT_MODELS["openai"]

        url = base_url.rstrip("/") + "/chat/completions"
        payload: Dict[str, Any] = {
            "model": model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": 0.5 if json_mode else 0.0,
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        if provider == "groq" and "gpt-oss" in model.lower():
            payload["reasoning_effort"] = "low"
        if max_tokens is not None:
            payload["max_tokens"] = max_tokens

        headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
        if provider == "openrouter":
            headers["HTTP-Referer"] = settings.FRONTEND_URL
            headers["X-Title"] = settings.APP_NAME

        def _invoke_chat() -> str:
            with httpx.Client(timeout=60) as client:
                resp = client.post(url, json=payload, headers=headers)
                err_body = (getattr(resp, "text", "") or "").lower()
                if (
                    getattr(resp, "status_code", 200) == 400
                    and provider in ("groq", "openrouter", "openai_compatible")
                    and "response_format" in payload
                    and ("json_validate_failed" in err_body or "response_format" in err_body)
                ):
                    fallback_payload = {k: v for k, v in payload.items() if k != "response_format"}
                    resp = client.post(url, json=fallback_payload, headers=headers)
                resp.raise_for_status()
                data = resp.json()
            msg = data["choices"][0]["message"]
            raw_content = msg.get("content")
            if isinstance(raw_content, list):
                content = "\n".join(
                    str(part.get("text") or "")
                    for part in raw_content
                    if isinstance(part, dict)
                ).strip()
            else:
                content = str(raw_content or "").strip()
            if not content and isinstance(msg.get("reasoning"), str):
                content = msg["reasoning"].strip()
            return content

        return _retry_with_backoff(_invoke_chat, provider=provider, model=model, api_key=api_key)

    if provider == "anthropic":
        url = "https://api.anthropic.com/v1/messages"
        model = configured_model.strip() or DEFAULT_MODELS["anthropic"]
        headers = {
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }
        payload = {
            "model": model,
            "max_tokens": max_tokens or 4096,
            "system": system_prompt,
            "messages": [{"role": "user", "content": user_prompt}],
        }

        def _invoke_anthropic() -> str:
            with httpx.Client(timeout=60) as client:
                resp = client.post(url, json=payload, headers=headers)
                resp.raise_for_status()
                data = resp.json()
            return data["content"][0]["text"]

        return _retry_with_backoff(_invoke_anthropic, provider="anthropic", model=model, api_key=api_key)

    raise AIProviderError(400, f"Unsupported AI_PROVIDER: {provider}")


_BOILERPLATE_STOPWORDS = {
    "what", "will", "the", "output", "following", "python", "code", "program", "write",
    "given", "which", "print", "prints", "printed", "function", "snippet", "determine",
    "calculate", "read", "reads", "integer", "single", "line", "lines", "stdin", "stdout",
    "statement", "statements", "correct", "this", "that", "with", "from", "into", "when",
    "are", "for", "and", "how", "many", "times", "below", "consider", "result",
}


def compute_question_fingerprint(question_text: str, code_snippet: str | None = None) -> str:
    """Compute a normalized SHA-256 fingerprint for exact/near-duplicate detection."""
    normalized = re.sub(r"\s+", " ", f"{question_text} {code_snippet or ''}".lower()).strip()
    normalized = re.sub(r"[^a-z0-9 ]", "", normalized)
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def _tokenize(text: str) -> Set[str]:
    return {w for w in re.findall(r"[a-z0-9_]+", text.lower()) if len(w) > 2}


def _meaningful_tokens(question_text: str, code_snippet: str | None = None) -> Set[str]:
    raw_tokens = {
        w
        for w in re.findall(r"[a-z0-9_]+", f"{question_text} {code_snippet or ''}".lower())
        if (len(w) > 1 or w.isdigit())
    }
    filtered = {w for w in raw_tokens if w not in _BOILERPLATE_STOPWORDS}
    return filtered or raw_tokens


class _ASTCanonicalizer(ast.NodeTransformer):
    def __init__(self) -> None:
        self._var_map: Dict[str, str] = {}
        self._fn_map: Dict[str, str] = {}
        self._builtins = {
            "int", "float", "str", "bool", "list", "dict", "set", "tuple", "len", "range",
            "print", "input", "sum", "min", "max", "sorted", "enumerate", "zip", "abs",
            "round", "map", "filter", "any", "all", "sys", "stdin", "append", "split",
            "join", "strip", "items", "keys", "values", "get", "pop", "extend",
        }

    def _norm_var(self, name: str) -> str:
        if name in self._builtins:
            return name
        if name not in self._var_map:
            self._var_map[name] = f"v{len(self._var_map)}"
        return self._var_map[name]

    def visit_Name(self, node: ast.Name) -> ast.AST:
        node.id = self._norm_var(node.id)
        return self.generic_visit(node)

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.AST:
        if node.name not in self._fn_map:
            self._fn_map[node.name] = f"fn{len(self._fn_map)}"
        node.name = self._fn_map[node.name]
        return self.generic_visit(node)

    def visit_arg(self, node: ast.arg) -> ast.AST:
        node.arg = self._norm_var(node.arg)
        return self.generic_visit(node)

    # Preserve numeric/string constants so distinct parameterized problems (e.g., range(4) vs range(6),
    # n * 3 + 1 vs n * 4 + 2) are not misclassified as clones, while renamed-variable clones still match.


def _canonicalize_python_ast(code: str | None) -> str | None:
    if not code or not code.strip():
        return None
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return None
    norm = _ASTCanonicalizer().visit(tree)
    ast.fix_missing_locations(norm)
    return hashlib.sha256(ast.dump(norm, annotate_fields=False).encode("utf-8")).hexdigest()[:24]


def compute_structural_signature(
    question_type: str,
    question_text: str,
    code_snippet: str | None = None,
    reference_solution: str | None = None,
    correct_answer: str | None = None,
    test_cases: List[Dict[str, Any]] | None = None,
) -> str | None:
    """Layer C structural signature catching renamed-variable clones & identical code-logic/test patterns."""
    if question_type == "coding":
        ast_sig = _canonicalize_python_ast(reference_solution)
        if not ast_sig:
            return None
        tc_shape = "|".join(
            f"{' '.join(str(tc.get('input', '')).split())}=>{' '.join(str(tc.get('expected_output', '')).lower().split())}"
            for tc in (test_cases or [])[:4]
        )
        return hashlib.sha256(f"coding:{ast_sig}:{tc_shape}".encode("utf-8")).hexdigest()

    if question_type == "output_based":
        ast_sig = _canonicalize_python_ast(code_snippet)
        if not ast_sig:
            return None
        ans_norm = re.sub(r"\s+", " ", str(correct_answer or "").strip().lower())
        return hashlib.sha256(f"output:{ast_sig}:{ans_norm}".encode("utf-8")).hexdigest()

    if code_snippet and code_snippet.strip():
        ast_sig = _canonicalize_python_ast(code_snippet)
        if ast_sig:
            ans_norm = re.sub(r"\s+", " ", str(correct_answer or "").strip().lower())
            return hashlib.sha256(f"{question_type}:{ast_sig}:{ans_norm}".encode("utf-8")).hexdigest()
    return None


def classify_duplicate(
    question_text: str,
    code_snippet: str | None,
    existing_fingerprints: Set[str],
    existing_token_sets: List[Set[str]],
    threshold: float = 0.80,
    *,
    structural_signature: str | None = None,
    existing_structural: Set[str] | None = None,
    code_token_sets: List[Set[str]] | None = None,
    reference_solution: str | None = None,
) -> Tuple[bool, str | None]:
    """Multi-layer duplicate detector: Layer A (exact/normalized hash), B (semantic tokens), C (structural AST)."""
    # Layer A: Exact / Normalized SHA-256 fingerprint
    fp = compute_question_fingerprint(question_text, code_snippet)
    if fp in existing_fingerprints:
        return True, "exact"

    # Layer C: Structural AST + answer/test-case signature
    if structural_signature and existing_structural and structural_signature in existing_structural:
        return True, "structural"

    # Layer B: Boilerplate-filtered semantic overlap
    tokens = _meaningful_tokens(question_text, code_snippet)
    effective_code = code_snippet or reference_solution
    if len(tokens) >= 4:
        for idx, prev_tokens in enumerate(existing_token_sets):
            if not prev_tokens:
                continue
            union = tokens | prev_tokens
            if not union:
                continue
            jaccard = len(tokens & prev_tokens) / len(union)
            if jaccard >= threshold:
                # If both questions include distinct code/reference solutions, avoid false positives on short stems unless code also overlaps
                if effective_code and code_token_sets and idx < len(code_token_sets) and code_token_sets[idx]:
                    cur_code_tok = _meaningful_tokens("", effective_code)
                    prev_code_tok = code_token_sets[idx]
                    c_union = cur_code_tok | prev_code_tok
                    if c_union and (len(cur_code_tok & prev_code_tok) / len(c_union)) < 0.55:
                        continue
                return True, "semantic"
    return False, None


def is_semantically_duplicate(
    question_text: str,
    code_snippet: str | None,
    existing_fingerprints: Set[str],
    existing_token_sets: List[Set[str]],
    threshold: float = 0.80,
    *,
    structural_signature: str | None = None,
    existing_structural: Set[str] | None = None,
) -> bool:
    """Detect exact, semantic, or structural duplicate questions."""
    is_dup, _ = classify_duplicate(
        question_text,
        code_snippet,
        existing_fingerprints,
        existing_token_sets,
        threshold=threshold,
        structural_signature=structural_signature,
        existing_structural=existing_structural,
    )
    return is_dup


def _coerce_test_case_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, list):
        return "\n".join(str(v) for v in value)
    return str(value)


def _normalize_test_case_list(raw_cases: Any) -> List[Dict[str, Any]]:
    if not isinstance(raw_cases, list):
        return []
    normalized: List[Dict[str, Any]] = []
    for tc in raw_cases:
        if not isinstance(tc, dict):
            continue
        raw_out = tc.get("expected_output")
        if raw_out is None:
            raw_out = tc.get("output") if tc.get("output") is not None else tc.get("expected")
        try:
            weight_val = float(tc.get("weight", 1.0) or 1.0)
        except (TypeError, ValueError):
            weight_val = 1.0
        normalized.append({
            "input": _coerce_test_case_text(tc.get("input")),
            "expected_output": _coerce_test_case_text(raw_out),
            "weight": max(0.1, weight_val),
        })
    return normalized


def _normalize_ai_question_dict(item: Dict[str, Any]) -> Dict[str, Any]:
    """Normalize common LLM JSON quirks before strict Pydantic validation."""
    q_data = dict(item)
    if not q_data.get("question_text"):
        q_data["question_text"] = q_data.get("question") or q_data.get("prompt") or ""
    if q_data.get("options") is None and q_data.get("choices") is not None:
        q_data["options"] = q_data.get("choices")
    if q_data.get("correct_answer") is None and q_data.get("answer") is not None:
        q_data["correct_answer"] = q_data.get("answer")
    if q_data.get("acceptable_answers") is None and q_data.get("correct_answers") is not None:
        q_data["acceptable_answers"] = q_data.get("correct_answers")
    if q_data.get("public_test_cases") is None and q_data.get("test_cases") is not None:
        q_data["public_test_cases"] = q_data.get("test_cases")

    qtype = str(q_data.get("question_type") or "mcq").strip().lower().replace("-", "_").replace(" ", "_")
    type_aliases = {
        "output": "output_based",
        "output_prediction": "output_based",
        "code_debugging": "debugging",
        "programming": "coding",
        "programming_coding": "coding",
        "multi_select": "multiple_select",
        "multiselect": "multiple_select",
    }
    qtype = type_aliases.get(qtype, qtype)
    q_data["question_type"] = qtype[:30]

    for str_col, max_len in (("course_name", 150), ("topic", 150)):
        raw_str = q_data.get(str_col)
        if raw_str is not None:
            collapsed = re.sub(r"\s+", " ", str(raw_str)).strip()
            if collapsed:
                q_data[str_col] = collapsed[:max_len]

    diff = str(q_data.get("difficulty") or "medium").strip().lower()
    if diff in ("easy", "medium", "hard"):
        q_data["difficulty"] = diff

    if q_data.get("marks") is None or float(q_data.get("marks") or 0) <= 0:
        q_data["marks"] = 2.0

    for opt_text_field in ("code_snippet", "starter_code", "reference_solution", "constraints", "input_description", "output_description"):
        val = q_data.get(opt_text_field)
        if isinstance(val, str) and val.strip().lower() in ("null", "none", ""):
            q_data[opt_text_field] = None

    for list_field in ("options", "acceptable_answers", "public_test_cases", "hidden_test_cases"):
        if q_data.get(list_field) is None:
            q_data[list_field] = []

    q_data["public_test_cases"] = _normalize_test_case_list(q_data["public_test_cases"])
    q_data["hidden_test_cases"] = _normalize_test_case_list(q_data["hidden_test_cases"])

    if isinstance(q_data["options"], list):
        q_data["options"] = [str(opt).strip() for opt in q_data["options"] if opt is not None and str(opt).strip() != ""]

    if qtype == "multiple_select" and not q_data["acceptable_answers"] and q_data.get("correct_answer"):
        ca_raw = q_data["correct_answer"]
        if isinstance(ca_raw, list):
            q_data["acceptable_answers"] = ca_raw
        else:
            q_data["acceptable_answers"] = [s.strip() for s in str(ca_raw).split(",") if s.strip()]

    if isinstance(q_data["acceptable_answers"], list):
        q_data["acceptable_answers"] = [
            str(a).strip() for a in q_data["acceptable_answers"] if a is not None and str(a).strip() != ""
        ]

    opts = q_data["options"]
    if qtype in ("mcq", "output_based", "debugging") and q_data.get("correct_answer") is not None:
        ca = str(q_data["correct_answer"]).strip()
        if ca not in opts:
            lower_map = {o.lower(): o for o in opts}
            if ca.lower() in lower_map:
                ca = lower_map[ca.lower()]
            elif len(ca) == 1 and ca.upper() in ("A", "B", "C", "D"):
                idx = ord(ca.upper()) - ord("A")
                if 0 <= idx < len(opts):
                    ca = opts[idx]
        q_data["correct_answer"] = ca

    if qtype == "multiple_select":
        mapped_acc = []
        lower_map = {o.lower(): o for o in opts}
        for ans in q_data["acceptable_answers"]:
            if ans in opts:
                mapped_acc.append(ans)
            elif ans.lower() in lower_map:
                mapped_acc.append(lower_map[ans.lower()])
        q_data["acceptable_answers"] = list(dict.fromkeys(mapped_acc))

    q_data["is_ai_generated"] = True
    q_data["is_approved"] = True
    return q_data


def _validate_coding_io_format(
    public_test_cases: List[Dict[str, Any]],
    hidden_test_cases: List[Dict[str, Any]],
) -> str | None:
    """Reject Python container literal syntax ('[1, 2]', '(1, 2)', '{1, 2}', \"{'a': 1}\") in coding stdin
    and non-deterministic raw set repr output ('{1, 2}') so students always get clean, standard stdin/stdout.
    """
    for tc in [*(public_test_cases or []), *(hidden_test_cases or [])]:
        stdin_raw = str(tc.get("input", "") or "").strip()
        for line in stdin_raw.splitlines():
            s = line.strip()
            if len(s) >= 2 and ((s[0] == "[" and s[-1] == "]") or (s[0] == "(" and s[-1] == ")") or (s[0] == "{" and s[-1] == "}")):
                try:
                    lit = ast.literal_eval(s)
                except Exception:  # noqa: BLE001
                    lit = None
                if isinstance(lit, (list, tuple, set, dict)):
                    return (
                        f"coding test case input {s!r} uses Python container/list literal syntax; "
                        "use clean plain stdin (e.g. space-separated values '1 2 3' or line-by-line 'N\\nkey value') instead."
                    )
        expected_raw = str(tc.get("expected_output", "") or "").strip()
        for line in expected_raw.splitlines():
            s = line.strip()
            if len(s) >= 3 and s[0] == "{" and s[-1] == "}":
                try:
                    lit = ast.literal_eval(s)
                except Exception:  # noqa: BLE001
                    lit = None
                if isinstance(lit, set):
                    return (
                        f"coding expected_output {s!r} prints an unordered Python set literal; "
                        "use deterministic sorted space-separated or line-by-line stdout instead."
                    )
    return None


def validate_coding_reference_solution(
    reference_solution: str,
    public_test_cases: List[Dict[str, Any]],
    hidden_test_cases: List[Dict[str, Any]],
) -> Tuple[bool, str]:
    """Verify coding reference solution has valid Python syntax and passes every test case in sandbox."""
    if not reference_solution or not reference_solution.strip():
        return True, ""
    try:
        ast.parse(reference_solution)
    except SyntaxError as exc:
        return False, f"Reference solution syntax error: {exc.msg}"

    all_cases = [*(public_test_cases or []), *(hidden_test_cases or [])]
    for idx, tc in enumerate(all_cases, start=1):
        stdin_val = str(tc.get("input", ""))
        expected = "\n".join(line.rstrip() for line in str(tc.get("expected_output", "")).replace("\r\n", "\n").strip().splitlines())
        res = execute_python_code(reference_solution, stdin_val, timeout_sec=4, memory_limit_mb=128)
        if res.status != "completed" or res.exit_code != 0:
            return False, f"Reference solution failed test case #{idx} ({res.status}: {res.stderr[:120]})"
        actual = "\n".join(line.rstrip() for line in (res.stdout or "").replace("\r\n", "\n").strip().splitlines())
        if actual != expected:
            hint = ""
            if actual == "" and expected != "":
                hint = (
                    " (ensure reference_solution reads stdin via input()/sys.stdin "
                    "and calls print() at top level instead of only defining a function)"
                )
            return False, f"Reference solution output mismatch on test case #{idx}: got {actual!r}, expected {expected!r}{hint}"
    return True, ""


def normalize_and_validate_topic(topic: str, allowed_topics: List[str] | None = None) -> Tuple[str, bool]:
    """Align question topic to configured syllabus boundary; return (normalized_topic, in_syllabus)."""
    raw = (topic or "").strip()
    if not allowed_topics:
        return raw or "Python Fundamentals", True
    cleaned_allowed = [t.strip() for t in allowed_topics if t and t.strip()]
    if not cleaned_allowed:
        return raw or "Python Fundamentals", True
    low = raw.lower()
    for allowed in cleaned_allowed:
        if low == allowed.lower() or allowed.lower() in low or low in allowed.lower():
            return allowed, True
    raw_tokens = _tokenize(raw)
    best_match = None
    best_score = 0.0
    for allowed in cleaned_allowed:
        a_tok = _tokenize(allowed)
        if not raw_tokens or not a_tok:
            continue
        overlap = len(raw_tokens & a_tok) / len(raw_tokens | a_tok)
        if overlap > best_score:
            best_score = overlap
            best_match = allowed
    if best_match and best_score >= 0.3:
        return best_match, True
    return raw or cleaned_allowed[0], False


DEFAULT_CODING_STARTER_CODE = "# Write your code here\n"

_TRIVIAL_MEDIUM_HARD_PATTERNS = (
    re.compile(r"how\s+many\s+times\s+will\s+['\"]?\w+['\"]?\s+be\s+printed.*range\(\s*[1-5]\s*\)", re.IGNORECASE | re.DOTALL),
    re.compile(r"positive\s*,?\s*negative\s*,?\s*(?:or|and)\s*zero", re.IGNORECASE),
    re.compile(r"\bwhether\s+a\s+number\s+is\s+(?:positive\s+or\s+negative|even\s+or\s+odd)\b", re.IGNORECASE),
)

_DISALLOWED_SYLLABUS_FEATURE_RULES = (
    (
        "oop",
        ("oop", "class", "classes", "object", "inheritance", "polymorphism", "encapsulation"),
        (re.compile(r"(?m)^\s*class\s+[A-Za-z_]\w*"), re.compile(r"\bdef\s+__init__\b"), re.compile(r"\bsuper\s*\(")),
    ),
    (
        "file handling",
        ("file", "files", "file handling", "file i/o", "csv", "json"),
        (re.compile(r"\bwith\s+open\s*\("), re.compile(r"\bopen\s*\(\s*['\"]"), re.compile(r"\.readlines\s*\(")),
    ),
    (
        "exception handling",
        ("exception", "exceptions", "error handling", "try", "except"),
        (re.compile(r"(?m)^\s*try\s*:"), re.compile(r"(?m)^\s*except(?:\s+|\s*:)")),
    ),
    (
        "external scientific libraries",
        ("numpy", "pandas", "scipy", "matplotlib", "scikit", "torch", "tensorflow"),
        (re.compile(r"\b(?:import|from)\s+(?:numpy|pandas|scipy|matplotlib|sklearn|torch|tensorflow)\b"),),
    ),
)


def sanitize_coding_starter_code(
    starter_code: str | None,
    reference_solution: str | None = None,
) -> str:
    """Return a clean non-spoiler coding starter template so answers are never pre-populated in the student IDE."""
    raw = (starter_code or "").replace("\r\n", "\n").strip()
    if not raw:
        return DEFAULT_CODING_STARTER_CODE

    non_comment_lines = [ln for ln in raw.splitlines() if ln.strip() and not ln.strip().startswith("#")]
    if not non_comment_lines:
        return raw + ("\n" if not raw.endswith("\n") else "")

    if len(non_comment_lines) > 2:
        return DEFAULT_CODING_STARTER_CODE

    try:
        tree = ast.parse(raw)
    except SyntaxError:
        return DEFAULT_CODING_STARTER_CODE

    forbidden_nodes = (
        ast.If,
        ast.For,
        ast.AsyncFor,
        ast.While,
        ast.FunctionDef,
        ast.AsyncFunctionDef,
        ast.ClassDef,
        ast.Return,
        ast.Yield,
        ast.YieldFrom,
        ast.ListComp,
        ast.SetComp,
        ast.DictComp,
        ast.GeneratorExp,
        ast.BinOp,
        ast.BoolOp,
        ast.Compare,
    )
    for node in ast.walk(tree):
        if isinstance(node, forbidden_nodes):
            return DEFAULT_CODING_STARTER_CODE
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            if node.func.id in ("print", "sorted", "sum", "max", "min", "enumerate", "zip"):
                return DEFAULT_CODING_STARTER_CODE

    if reference_solution and reference_solution.strip():
        s_tok = _tokenize(raw)
        r_tok = _tokenize(reference_solution)
        if s_tok and r_tok and (len(s_tok & r_tok) / len(s_tok | r_tok)) >= 0.55:
            return DEFAULT_CODING_STARTER_CODE

    return (starter_code or DEFAULT_CODING_STARTER_CODE).replace("\r\n", "\n")


def _check_out_of_syllabus_features(text_blob: str, allowed_topics: List[str] | None) -> str | None:
    if not allowed_topics:
        return None
    allowed_low = " ".join(t.lower() for t in allowed_topics if t)
    for label, topic_keywords, patterns in _DISALLOWED_SYLLABUS_FEATURE_RULES:
        if any(re.search(rf"\b{re.escape(kw)}\b", allowed_low) for kw in topic_keywords):
            continue
        for pat in patterns:
            if pat.search(text_blob):
                return label
    return None


def validate_generated_questions(
    raw_payload: Dict[str, Any],
    *,
    strict: bool = True,
    allowed_topics: List[str] | None = None,
    allowed_types: Set[str] | None = None,
    return_stats: bool = False,
    strict_curriculum: bool | None = None,
    language: str = "python",
) -> Any:
    """Validate structured AI JSON output via Pydantic QuestionCreate + AST + Python sandbox verification."""
    _checklist_markers = {
        "Print Statements", "Data Types", "Type Casting", "Input and Output", "Operators",
        "if", "if-else", "if-elif-else", "Nested if", "Logical Operators", "Comparison Operators",
        "for loop", "while loop", "range()", "break", "continue", "Nested loops",
        "Function Basics", "Parameters", "Arguments", "Return Statements",
        "File Handling", "Exception Handling", "List Comprehension", "Lambda",
        "map()", "filter()", "enumerate()", "zip()",
    }
    enforce_curr = (
        bool(strict_curriculum)
        if strict_curriculum is not None
        else any(t in _checklist_markers for t in (allowed_topics or []))
    )
    items = raw_payload.get("questions")
    if not isinstance(items, list) or not items:
        raise BatchParseError("AI output JSON must contain a non-empty 'questions' array.")

    validated: List[QuestionCreate] = []
    rejection_reasons: List[str] = []
    last_err: str | None = None
    for idx, item in enumerate(items):
        try:
            q_data = _normalize_ai_question_dict(item)
            q = QuestionCreate.model_validate(q_data)
            if allowed_types and q.question_type not in allowed_types:
                raise ValueError(f"Question {idx + 1}: question_type '{q.question_type}' is not enabled for this exam.")
            if q.question_type in ("mcq", "output_based", "debugging"):
                if not q.correct_answer or q.correct_answer not in q.options:
                    raise ValueError(f"Question {idx + 1}: correct_answer must match one of options.")
                if len({o.strip().lower() for o in q.options}) != len(q.options):
                    raise ValueError(f"Question {idx + 1}: options must be distinct.")
                if q.question_type == "output_based" and q.code_snippet:
                    try:
                        ast.parse(q.code_snippet)
                    except SyntaxError as syn_exc:
                        raise ValueError(f"Question {idx + 1}: output_based code_snippet has SyntaxError: {syn_exc.msg}") from syn_exc
            elif q.question_type == "multiple_select":
                if len(q.acceptable_answers) < 1 or not all(a in q.options for a in q.acceptable_answers):
                    raise ValueError(f"Question {idx + 1}: multiple_select requires valid acceptable_answers matching options.")
            elif q.question_type == "conceptual":
                if not q.correct_answer and not q.acceptable_answers:
                    raise ValueError(f"Question {idx + 1}: conceptual question requires a model answer.")
            elif q.question_type == "coding":
                if not q.public_test_cases and not q.hidden_test_cases:
                    raise ValueError(f"Question {idx + 1}: coding question must include test cases.")
                io_err = _validate_coding_io_format(
                    [tc.model_dump() for tc in q.public_test_cases],
                    [tc.model_dump() for tc in q.hidden_test_cases],
                )
                if io_err:
                    raise ValueError(f"Question {idx + 1}: {io_err}")
                q.starter_code = sanitize_coding_starter_code(q.starter_code, q.reference_solution)
                if q.reference_solution and q.reference_solution.strip():
                    ok, ref_err = validate_coding_reference_solution(
                        q.reference_solution,
                        [tc.model_dump() for tc in q.public_test_cases],
                        [tc.model_dump() for tc in q.hidden_test_cases],
                    )
                    if not ok:
                        raise ValueError(f"Question {idx + 1}: {ref_err}")

            combined_text = f"{q.question_text}\n{q.code_snippet or ''}\n{q.reference_solution or ''}"
            if q.difficulty in ("medium", "hard"):
                for triv_pat in _TRIVIAL_MEDIUM_HARD_PATTERNS:
                    if triv_pat.search(combined_text):
                        raise ValueError(
                            f"Question {idx + 1}: question is too trivial to be classified as '{q.difficulty}'."
                        )

            disallowed_feature = _check_out_of_syllabus_features(combined_text, allowed_topics)
            if disallowed_feature:
                raise ValueError(
                    f"Question {idx + 1}: introduces out-of-syllabus concept ({disallowed_feature}) not in {allowed_topics}."
                )

            if enforce_curr and allowed_topics:
                curr_ok, curr_err, _curr_summary = validate_question_curriculum_and_difficulty(
                    language=language or "python",
                    selected_topics=allowed_topics,
                    difficulty=q.difficulty,
                    code_snippet=q.code_snippet,
                    reference_solution=q.reference_solution,
                    starter_code=q.starter_code,
                    input_format=q.input_description or "",
                    test_cases=[
                        *[tc.model_dump() for tc in q.public_test_cases],
                        *[tc.model_dump() for tc in q.hidden_test_cases],
                    ],
                )
                if not curr_ok:
                    raise ValueError(f"Question {idx + 1}: curriculum violation — {curr_err}")

            if allowed_topics:
                norm_topic, in_syl = normalize_and_validate_topic(q.topic, allowed_topics)
                if not in_syl:
                    # Reject obvious off-syllabus topic when multiple topics are strictly defined
                    text_tokens = _tokenize(f"{q.question_text} {q.topic}")
                    all_allowed_tokens = set().union(*[_tokenize(t) for t in allowed_topics]) if allowed_topics else set()
                    if all_allowed_tokens and not (text_tokens & all_allowed_tokens):
                        raise ValueError(f"Question {idx + 1}: topic '{q.topic}' is outside allowed syllabus {allowed_topics}.")
                q.topic = norm_topic
            validated.append(q)
        except (ValidationError, ValueError) as exc:
            last_err = f"Invalid AI question at index {idx}: {exc}"
            rejection_reasons.append(str(exc)[:180])
            if strict:
                raise BatchValidationError(
                    last_err,
                    {
                        "generated_count": len(items),
                        "parsed_count": len(items),
                        "validated_count": len(validated),
                        "rejected_count": len(items) - len(validated),
                        "rejection_reasons": rejection_reasons[:5],
                    },
                ) from exc
            logger.warning("Skipping malformed AI question item %d during chunk collection: %s", idx, exc)

    stats = {
        "generated_count": len(items),
        "parsed_count": len(items),
        "validated_count": len(validated),
        "rejected_count": len(items) - len(validated),
        "rejection_reasons": rejection_reasons[:5],
    }
    if not validated:
        raise BatchValidationError(last_err or "AI output contained zero valid questions.", stats)
    if return_stats:
        return validated, stats
    return validated


def generate_questions_from_syllabus(
    req: AIGenerateRequest,
    provider_override: str | None = None,
    *,
    api_key_override: str | None = None,
    model_override: str | None = None,
    base_url_override: str | None = None,
    avoid_stems: List[str] | None = None,
    seed_hint: str = "",
    strict: bool = True,
    allowed_topics: List[str] | None = None,
    allowed_types: Set[str] | None = None,
) -> Dict[str, Any]:
    """Generate and validate structured questions from a syllabus request."""
    effective_req = req.model_copy()
    if req.syllabus_prompt and not req.completed_topics:
        parsed = parse_syllabus_prompt(req.syllabus_prompt)
        effective_req.course_name = parsed["course_name"]
        effective_req.completed_topics = parsed["completed_topics"] or ["Python Fundamentals"]
        effective_req.difficulty = parsed["difficulty"] if parsed["difficulty"] in ("easy", "medium", "hard") else "medium"
        if parsed["mcq_count"] + parsed["output_count"] + parsed["debugging_count"] + parsed["coding_count"] > 0:
            effective_req.mcq_count = parsed["mcq_count"]
            effective_req.output_count = parsed["output_count"]
            effective_req.debugging_count = parsed["debugging_count"]
            effective_req.coding_count = parsed["coding_count"]
        effective_req.total_marks = parsed["total_marks"]
        if parsed["additional_instructions"]:
            effective_req.additional_instructions = parsed["additional_instructions"]

    requested_cnt = (
        effective_req.mcq_count
        + effective_req.multiple_select_count
        + effective_req.output_count
        + effective_req.debugging_count
        + effective_req.coding_count
        + effective_req.conceptual_count
    )

    sys_prompt = _build_system_prompt()
    usr_prompt = _build_user_prompt(effective_req, avoid_stems=avoid_stems, seed_hint=seed_hint)
    raw_text = _call_llm_provider(
        sys_prompt,
        usr_prompt,
        provider_override,
        api_key_override=api_key_override,
        model_override=model_override,
        base_url_override=base_url_override,
        max_tokens=4096,
    )
    p_tok = _estimate_tokens(sys_prompt) + _estimate_tokens(usr_prompt)
    c_tok = _estimate_tokens(raw_text)
    usage = {
        "prompt_tokens": p_tok,
        "completion_tokens": c_tok,
        "total_tokens": p_tok + c_tok,
    }
    try:
        parsed_json = _extract_json_payload(raw_text)
    except json.JSONDecodeError as exc:
        raise BatchParseError(
            f"Malformed JSON returned by {provider_override or 'AI provider'}: {exc.msg}",
            usage=usage,
        ) from exc

    validated, val_stats = validate_generated_questions(
        parsed_json,
        strict=strict,
        allowed_topics=allowed_topics,
        allowed_types=allowed_types,
        return_stats=True,
        strict_curriculum=True if getattr(req, "strict_curriculum", False) else None,
        language=getattr(req, "coding_language", "python") or "python",
    )

    out_questions = []
    for q in validated:
        qd = q.model_dump()
        qd["validation_summary"] = {
            "curriculum_compatible": True,
            "difficulty_verified": q.difficulty in ("easy", "medium", "hard"),
            "test_cases_validated": bool(q.public_test_cases or q.hidden_test_cases) if q.question_type == "coding" else True,
            "ready_for_review": True,
            "checked_topics": list(allowed_topics or getattr(req, "completed_topics", []) or []),
            "language": getattr(req, "coding_language", "python") or "python",
        }
        out_questions.append(qd)

    return {
        "parsed_parameters": effective_req.model_dump(),
        "questions": out_questions,
        "usage": usage,
        "metrics": {
            "requested_count": requested_cnt,
            **val_stats,
        },
    }


def _slice_chunk_counts(counts: Dict[str, int], max_total: int) -> Dict[str, int]:
    """Proportionally cap remaining counts to at most `max_total` items for reliable single-call JSON output."""
    total = sum(counts.values())
    if total <= max_total:
        return dict(counts)
    sliced: Dict[str, int] = {k: 0 for k in counts}
    remaining = max_total
    # Give priority to smaller/non-zero buckets first so every requested type appears steadily
    for k, v in sorted(counts.items(), key=lambda kv: kv[1]):
        if v <= 0 or remaining <= 0:
            continue
        take = min(v, max(1, round(v * max_total / total)))
        take = min(take, remaining)
        sliced[k] = take
        remaining -= take
    for k, v in counts.items():
        if remaining <= 0:
            break
        room = v - sliced[k]
        if room > 0:
            add = min(room, remaining)
            sliced[k] += add
            remaining -= add
    return sliced


def generate_unique_student_exam_set(
    *,
    req: AIGenerateRequest,
    primary_config: Dict[str, Any],
    fallback_config: Dict[str, Any] | None = None,
    existing_exam_stems: List[str] | None = None,
    existing_fingerprints: Set[str] | None = None,
    student_seed: str = "",
    max_attempts: int = 6,
    max_concurrency: int = 4,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """On-demand Start-Exam AI pipeline with strict quota validation, deduplication, and tested fallback.

    Returns (validated_question_dicts, metadata_dict).
    Raises AIProviderError or ValueError if a valid complete set cannot be built.
    """
    required_by_type = {
        "mcq": req.mcq_count,
        "multiple_select": req.multiple_select_count,
        "output_based": req.output_count,
        "debugging": req.debugging_count,
        "coding": req.coding_count,
        "conceptual": req.conceptual_count,
    }
    total_needed = sum(required_by_type.values())
    if total_needed <= 0:
        raise ValueError("Examination must require at least 1 question.")

    has_diff_quotas = (req.easy_count + req.medium_count + req.hard_count) == total_needed
    required_by_diff = {
        "easy": req.easy_count,
        "medium": req.medium_count,
        "hard": req.hard_count,
    }

    seen_fps: Set[str] = set(existing_fingerprints or set())
    seen_tokens: List[Set[str]] = [_tokenize(s) for s in (existing_exam_stems or [])]
    avoid_list: List[str] = list(existing_exam_stems or [])

    collected: List[Dict[str, Any]] = []
    type_counts: Counter = Counter()
    diff_counts: Counter = Counter()

    used_provider = primary_config["provider"]
    used_model = _resolve_model_for_provider(used_provider, primary_config.get("model") or "")
    used_fallback = False
    prompt_tokens_total = 0
    completion_tokens_total = 0

    started = time.monotonic()

    def _run_with_optional_fallback(sub_req: AIGenerateRequest, round_idx: int) -> List[Dict[str, Any]]:
        nonlocal used_provider, used_model, used_fallback, prompt_tokens_total, completion_tokens_total
        try:
            with acquire_ai_generation_slot(max_concurrency=max_concurrency):
                res = generate_questions_from_syllabus(
                    sub_req,
                    provider_override=primary_config["provider"],
                    api_key_override=primary_config["api_key"],
                    model_override=primary_config.get("model"),
                    base_url_override=primary_config.get("base_url"),
                    avoid_stems=avoid_list,
                    seed_hint=f"{student_seed}-r{round_idx}",
                    strict=False,
                )
            u = res.get("usage") or {}
            prompt_tokens_total += int(u.get("prompt_tokens", 0))
            completion_tokens_total += int(u.get("completion_tokens", 0))
            return res["questions"]
        except (AIProviderError, ValueError, json.JSONDecodeError) as primary_err:
            if (
                fallback_config
                and fallback_config.get("verified")
                and fallback_config.get("api_key")
                and fallback_config.get("provider")
            ):
                logger.warning(
                    "Primary AI provider '%s' failed (%s); falling back to '%s'",
                    primary_config["provider"],
                    primary_err,
                    fallback_config["provider"],
                )
                used_fallback = True
                used_provider = fallback_config["provider"]
                used_model = _resolve_model_for_provider(used_provider, fallback_config.get("model") or "")
                with acquire_ai_generation_slot(max_concurrency=max_concurrency):
                    res = generate_questions_from_syllabus(
                        sub_req,
                        provider_override=fallback_config["provider"],
                        api_key_override=fallback_config["api_key"],
                        model_override=fallback_config.get("model"),
                        base_url_override=fallback_config.get("base_url"),
                        avoid_stems=avoid_list,
                        seed_hint=f"{student_seed}-fb-r{round_idx}",
                        strict=False,
                    )
                u = res.get("usage") or {}
                prompt_tokens_total += int(u.get("prompt_tokens", 0))
                completion_tokens_total += int(u.get("completion_tokens", 0))
                return res["questions"]
            if isinstance(primary_err, AIProviderError):
                raise
            logger.warning("Retrying round %d after recoverable AI parse/validation error: %s", round_idx, primary_err)
            return []

    max_batch_size = 9
    for round_idx in range(1, max_attempts + 1):
        rem_types = {qt: max(0, cnt - type_counts[qt]) for qt, cnt in required_by_type.items()}
        rem_total = sum(rem_types.values())
        if rem_total == 0:
            break

        batch_types = _slice_chunk_counts(rem_types, max_batch_size)
        batch_size = sum(batch_types.values())

        rem_diffs_all = (
            {d: max(0, required_by_diff[d] - diff_counts[d]) for d in ("easy", "medium", "hard")}
            if has_diff_quotas
            else {"easy": 0, "medium": 0, "hard": 0}
        )
        batch_diffs = (
            _slice_chunk_counts(rem_diffs_all, batch_size)
            if has_diff_quotas
            else {"easy": 0, "medium": 0, "hard": 0}
        )

        sub_req = req.model_copy(
            update={
                "mcq_count": batch_types["mcq"],
                "multiple_select_count": batch_types["multiple_select"],
                "output_count": batch_types["output_based"],
                "debugging_count": batch_types["debugging"],
                "coding_count": batch_types["coding"],
                "conceptual_count": batch_types["conceptual"],
                "easy_count": batch_diffs["easy"],
                "medium_count": batch_diffs["medium"],
                "hard_count": batch_diffs["hard"],
            }
        )

        candidates = _run_with_optional_fallback(sub_req, round_idx)
        for cand in candidates:
            qt = cand["question_type"]
            if type_counts[qt] >= required_by_type[qt]:
                continue
            if is_semantically_duplicate(
                cand["question_text"],
                cand.get("code_snippet"),
                seen_fps,
                seen_tokens,
            ):
                continue

            # Enforce difficulty quota if specified
            d = cand["difficulty"]
            if has_diff_quotas and diff_counts[d] >= required_by_diff[d]:
                continue

            fp = compute_question_fingerprint(cand["question_text"], cand.get("code_snippet"))
            cand["question_fingerprint"] = fp
            seen_fps.add(fp)
            seen_tokens.append(_tokenize(f"{cand['question_text']} {cand.get('code_snippet') or ''}"))
            avoid_list.append(cand["question_text"])
            collected.append(cand)
            type_counts[qt] += 1
            diff_counts[d] += 1

    if len(collected) != total_needed:
        raise AIProviderError(
            502,
            f"AI could not produce a valid, duplicate-free set matching all quotas "
            f"({len(collected)}/{total_needed} valid questions generated). Please retry.",
        )

    # Normalize marks so total marks across all questions exactly equals req.total_marks
    raw_sum = sum(float(q["marks"]) for q in collected) or 1.0
    scale = req.total_marks / raw_sum
    running = 0.0
    for idx, q in enumerate(collected):
        if idx < len(collected) - 1:
            m = round(float(q["marks"]) * scale, 2)
            q["marks"] = m if m > 0 else round(req.total_marks / len(collected), 2)
            running += q["marks"]
        else:
            q["marks"] = round(max(0.5, req.total_marks - running), 2)

    elapsed_ms = int((time.monotonic() - started) * 1000)
    total_tok = prompt_tokens_total + completion_tokens_total
    return collected, {
        "provider": used_provider,
        "model": used_model,
        "used_fallback": used_fallback,
        "duration_ms": elapsed_ms,
        "question_count": len(collected),
        "prompt_tokens": prompt_tokens_total,
        "completion_tokens": completion_tokens_total,
        "total_tokens": total_tok,
        "estimated_cost_usd": _estimate_cost_usd(used_provider, used_model, prompt_tokens_total, completion_tokens_total),
    }


def generate_result_ai_insights(
    *,
    report_stats: Dict[str, Any],
    primary_config: Dict[str, Any] | None,
) -> List[str]:
    """Generate grounded AI insights strictly from actual exam result metrics."""
    if not primary_config or not primary_config.get("api_key"):
        return []
    prompt = (
        "Given ONLY these verified student/batch exam metrics (do not invent any scores or numbers not present):\n"
        f"{json.dumps(report_stats)}\n"
        'Return ONLY JSON: {"insights": ["insight 1", "insight 2", "insight 3"]} with 3 concise, factual study insights.'
    )
    try:
        raw = _call_llm_provider(
            "You are an educational assessment analyst. Output ONLY valid JSON grounded strictly in the provided data.",
            prompt,
            provider_override=primary_config["provider"],
            api_key_override=primary_config["api_key"],
            model_override=primary_config.get("model"),
            base_url_override=primary_config.get("base_url"),
            json_mode=True,
            max_tokens=400,
        )
        parsed = _extract_json_payload(raw)
        insights = parsed.get("insights") or []
        return [str(x).strip() for x in insights if str(x).strip()][:5]
    except Exception:
        return []


def test_ai_provider_connection(
    provider_override: str | None = None,
    *,
    api_key_override: str | None = None,
    model_override: str | None = None,
    base_url_override: str | None = None,
) -> Dict[str, Any]:
    """Verify AI provider credentials with a minimal live text-generation request."""
    settings = get_settings()
    provider = (provider_override or settings.AI_PROVIDER).lower()
    started = time.monotonic()
    raw = _call_llm_provider(
        "Respond briefly with OK.",
        "Reply with OK.",
        provider_override=provider,
        api_key_override=api_key_override,
        model_override=model_override,
        base_url_override=base_url_override,
        json_mode=False,
        max_tokens=512 if provider == "groq" else 16,
    )
    latency_ms = int((time.monotonic() - started) * 1000)
    reply = raw.strip()
    if not reply:
        raise AIProviderError(502, f"{provider} returned an empty text-generation response.")

    raw_model = (model_override if model_override is not None else settings.AI_MODEL) or ""
    model_used = _resolve_model_for_provider(provider, raw_model)
    return {
        "ok": True,
        "connected": True,
        "provider": provider,
        "model": model_used,
        "reply": reply[:64],
        "latency_ms": latency_ms,
    }


def regenerate_single_question(
    req: AIRegenerateSingleRequest,
    provider_override: str | None = None,
    *,
    api_key_override: str | None = None,
    model_override: str | None = None,
    base_url_override: str | None = None,
) -> Dict[str, Any]:
    """Regenerate one individual question."""
    gen_req = AIGenerateRequest(
        course_name=req.course_name,
        completed_topics=req.completed_topics or [req.topic],
        difficulty=req.difficulty,
        mcq_count=1 if req.question_type == "mcq" else 0,
        multiple_select_count=1 if req.question_type == "multiple_select" else 0,
        output_count=1 if req.question_type == "output_based" else 0,
        debugging_count=1 if req.question_type == "debugging" else 0,
        coding_count=1 if req.question_type == "coding" else 0,
        conceptual_count=1 if req.question_type == "conceptual" else 0,
        total_marks=req.marks,
        additional_instructions=f"Focus specifically on topic '{req.topic}'. {req.additional_instructions}".strip(),
    )
    result = generate_questions_from_syllabus(
        gen_req,
        provider_override=provider_override,
        api_key_override=api_key_override,
        model_override=model_override,
        base_url_override=base_url_override,
    )
    return result["questions"][0]
