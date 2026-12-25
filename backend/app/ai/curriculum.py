"""Shared DRISHTI Curriculum Registry & Strict AST / Concept Validator for Practice Arena & Examinations."""

import ast
import re
from typing import Any, Dict, List, Optional, Set, Tuple

SUPPORTED_LANGUAGES: List[Dict[str, Any]] = [
    {"id": "python", "label": "Python", "sandbox_supported": True, "default": True},
    {"id": "java", "label": "Java", "sandbox_supported": False, "default": False},
    {"id": "c", "label": "C", "sandbox_supported": False, "default": False},
    {"id": "cpp", "label": "C++", "sandbox_supported": False, "default": False},
    {"id": "javascript", "label": "JavaScript", "sandbox_supported": False, "default": False},
]

CURRICULUM_MODULES: List[Dict[str, Any]] = [
    {
        "group": "Foundation",
        "topics": [
            "Print Statements",
            "Variables",
            "Data Types",
            "Type Casting",
            "Input and Output",
            "Operators",
        ],
    },
    {
        "group": "Conditional Statements",
        "topics": [
            "if",
            "if-else",
            "if-elif-else",
            "Nested if",
            "Logical Operators",
            "Comparison Operators",
        ],
    },
    {
        "group": "Loops",
        "topics": [
            "for loop",
            "while loop",
            "range()",
            "break",
            "continue",
            "Nested loops",
        ],
    },
    {
        "group": "Data Structures",
        "topics": [
            "Strings",
            "Lists",
            "Tuples",
            "Sets",
            "Dictionaries",
        ],
    },
    {
        "group": "Functions",
        "topics": [
            "Function Basics",
            "Parameters",
            "Arguments",
            "Return Statements",
        ],
    },
    {
        "group": "Advanced",
        "topics": [
            "File Handling",
            "Exception Handling",
            "List Comprehension",
            "Lambda",
            "map()",
            "filter()",
            "enumerate()",
            "zip()",
        ],
    },
]

ALL_CURRICULUM_TOPICS: List[str] = [
    t for grp in CURRICULUM_MODULES for t in grp["topics"]
]

STAGE_TO_DEFAULT_TOPICS: Dict[str, List[str]] = {
    "basics": ["Print Statements", "Variables", "Data Types", "Type Casting", "Input and Output", "Operators"],
    "conditions": [
        "Print Statements",
        "Variables",
        "Data Types",
        "Type Casting",
        "Input and Output",
        "Operators",
        "if",
        "if-else",
        "if-elif-else",
        "Nested if",
        "Logical Operators",
        "Comparison Operators",
    ],
    "loops": [
        "Print Statements",
        "Variables",
        "Data Types",
        "Type Casting",
        "Input and Output",
        "Operators",
        "if",
        "if-else",
        "if-elif-else",
        "Nested if",
        "Logical Operators",
        "Comparison Operators",
        "for loop",
        "while loop",
        "range()",
        "break",
        "continue",
    ],
    "functions": [
        "Print Statements",
        "Variables",
        "Data Types",
        "Type Casting",
        "Input and Output",
        "Operators",
        "if",
        "if-else",
        "if-elif-else",
        "Nested if",
        "Logical Operators",
        "Comparison Operators",
        "for loop",
        "while loop",
        "range()",
        "break",
        "continue",
        "Nested loops",
        "Function Basics",
        "Parameters",
        "Arguments",
        "Return Statements",
    ],
    "lists_strings": [
        "Print Statements",
        "Variables",
        "Data Types",
        "Type Casting",
        "Input and Output",
        "Operators",
        "if",
        "if-else",
        "if-elif-else",
        "Nested if",
        "Logical Operators",
        "Comparison Operators",
        "for loop",
        "while loop",
        "range()",
        "break",
        "continue",
        "Nested loops",
        "Strings",
        "Lists",
        "Function Basics",
        "Parameters",
        "Arguments",
        "Return Statements",
    ],
    "full": list(ALL_CURRICULUM_TOPICS),
}

PRACTICE_QUESTION_TYPES: List[Dict[str, str]] = [
    {"id": "basic_coding", "label": "Basic Coding"},
    {"id": "logic_building", "label": "Logic Building"},
    {"id": "output_prediction", "label": "Output Prediction"},
    {"id": "find_fix_error", "label": "Find and Fix the Error"},
    {"id": "real_world", "label": "Real-World Problem"},
    {"id": "concept_application", "label": "Concept Application"},
]

_MULTI_NUM_ONE_LINE_RE = re.compile(r"^\s*-?\d+(?:\.\d+)?(?:\s+-?\d+(?:\.\d+)?){1,}\s*$")
_STRING_TASK_LEAK_RE = re.compile(
    r"\b(?:"
    r"read\s+a\s+string|reads?\s+(?:a|an)\s+(?:non-?empty\s+)?string|given\s+(?:a|the)\s+string|"
    r"input\s+string|non-?empty\s+string|string\s+length|length\s+of\s+(?:a|the)\s+string|"
    r"reverse\s+(?:a|the)\s+string|reversed\s+string|reverse\s+of\s+(?:a|the)\s+string|"
    r"string\s+slicing|string\s+indexing|number\s+of\s+characters|character\s+count|"
    r"count\s+(?:the\s+)?vowels|palindrome|substring|uppercase|lowercase|anagram"
    r")\b",
    re.IGNORECASE,
)


def resolve_curriculum_capabilities(selected_topics: List[str] | None) -> Dict[str, Any]:
    """Translate selected topic checklist (or legacy broad syllabus labels) into exact capability flags."""
    raw_list = [str(t).strip() for t in (selected_topics or []) if str(t).strip()]
    low_set = {t.lower() for t in raw_list}
    joined = " | ".join(low_set)

    # Full-access opt-in ONLY when explicit full python / all topics marker is passed or empty
    if not raw_list or "full python" in joined or "all python" in joined:
        return {
            "topics": list(ALL_CURRICULUM_TOPICS),
            "unrestricted": True,
            "allow_if": True,
            "allow_for": True,
            "allow_while": True,
            "allow_break": True,
            "allow_continue": True,
            "allow_nested_loops": True,
            "allow_strings": True,
            "allow_lists": True,
            "allow_tuples": True,
            "allow_sets": True,
            "allow_dicts": True,
            "allow_functions": True,
            "allow_split": True,
            "allow_map": True,
            "allow_filter": True,
            "allow_enumerate": True,
            "allow_zip": True,
            "allow_lambda": True,
            "allow_list_comp": True,
            "allow_file_handling": True,
            "allow_exception_handling": True,
            "allow_oop": True,
        }

    def has_any(*terms: str) -> bool:
        for term in terms:
            tl = term.lower()
            if tl in low_set or any(re.search(rf"\b{re.escape(tl)}\b", item) for item in low_set):
                return True
        return False

    allow_if = has_any(
        "if", "if-else", "if-elif-else", "nested if", "conditional", "conditionals",
        "conditional statements", "comparison operators", "logical operators", "python fundamentals",
    )
    allow_for = has_any("for loop", "for loops", "loops", "nested loops", "range()", "range", "python fundamentals")
    allow_while = has_any("while loop", "while loops", "loops", "nested loops", "python fundamentals")
    allow_break = has_any("break", "loops")
    allow_continue = has_any("continue", "loops")
    allow_nested_loops = has_any("nested loops", "nested loop")
    allow_strings = has_any("strings", "string", "string manipulation")
    allow_lists = has_any("lists", "list", "list comprehension")
    allow_tuples = has_any("tuples", "tuple")
    allow_sets = has_any("sets", "set")
    allow_dicts = has_any("dictionaries", "dictionary", "dict")
    allow_functions = has_any(
        "functions", "function basics", "parameters", "arguments", "return statements", "recursion",
    )
    allow_split = has_any("split()", "split", "lists", "list", "strings", "string", "tuples", "sets", "dictionaries")
    allow_map = has_any("map()", "map", "tuples", "sets", "dictionaries")
    allow_filter = has_any("filter()", "filter")
    allow_enumerate = has_any("enumerate()", "enumerate")
    allow_zip = has_any("zip()", "zip")
    allow_lambda = has_any("lambda")
    allow_list_comp = has_any("list comprehension", "comprehensions", "comprehension")
    allow_file_handling = has_any("file handling", "file i/o", "files", "csv", "json")
    allow_exception_handling = has_any("exception handling", "exceptions", "try", "except")
    allow_oop = has_any("oop", "class", "classes", "object oriented")

    # Ensure if conditionals exist automatically if loops or functions are checked
    if allow_for or allow_while or allow_functions:
        allow_if = True

    return {
        "topics": raw_list,
        "unrestricted": False,
        "allow_if": allow_if,
        "allow_for": allow_for,
        "allow_while": allow_while,
        "allow_break": allow_break,
        "allow_continue": allow_continue,
        "allow_nested_loops": allow_nested_loops,
        "allow_strings": allow_strings,
        "allow_lists": allow_lists,
        "allow_tuples": allow_tuples,
        "allow_sets": allow_sets,
        "allow_dicts": allow_dicts,
        "allow_functions": allow_functions,
        "allow_split": allow_split,
        "allow_map": allow_map,
        "allow_filter": allow_filter,
        "allow_enumerate": allow_enumerate,
        "allow_zip": allow_zip,
        "allow_lambda": allow_lambda,
        "allow_list_comp": allow_list_comp,
        "allow_file_handling": allow_file_handling,
        "allow_exception_handling": allow_exception_handling,
        "allow_oop": allow_oop,
    }


def build_curriculum_prompt_block(selected_topics: List[str] | None, *, language: str = "python") -> str:
    caps = resolve_curriculum_capabilities(selected_topics)
    if caps["unrestricted"]:
        return (
            f"Target Language: {language.upper()}. Any standard {language.upper()} concepts are permitted."
        )

    forbidden: List[str] = []
    if not caps["allow_if"]:
        forbidden.append("if/elif/else conditionals")
    if not caps["allow_for"]:
        forbidden.append("for loops")
    if not caps["allow_while"]:
        forbidden.append("while loops")
    if not caps["allow_nested_loops"]:
        forbidden.append("nested loops")
    if not caps["allow_functions"]:
        forbidden.append("def functions / return statements")
    if not caps["allow_strings"]:
        forbidden.extend([
            "string indexing/slicing (s[i], s[::-1])",
            "string methods (.strip(), .rstrip(), .lower(), .upper(), .replace(), .join())",
        ])
    if not caps["allow_lists"]:
        forbidden.append("lists ([]) and list methods")
    if not caps["allow_tuples"]:
        forbidden.append("tuples")
    if not caps["allow_sets"]:
        forbidden.append("sets")
    if not caps["allow_dicts"]:
        forbidden.append("dictionaries")
    if not caps["allow_split"]:
        forbidden.append(".split() and space-separated multi-value lines like '4 9 2'")
    if not caps["allow_map"]:
        forbidden.append("map()")
    if not caps["allow_filter"]:
        forbidden.append("filter()")
    if not caps["allow_enumerate"]:
        forbidden.append("enumerate()")
    if not caps["allow_zip"]:
        forbidden.append("zip()")
    if not caps["allow_lambda"]:
        forbidden.append("lambda")
    if not caps["allow_list_comp"]:
        forbidden.append("list/set/dict comprehensions")
    if not caps["allow_file_handling"]:
        forbidden.append("file handling / open()")
    if not caps["allow_exception_handling"]:
        forbidden.append("try/except exception handling")
    if not caps["allow_oop"]:
        forbidden.append("classes / OOP")

    input_rule = (
        "INPUT READING RULE (CRITICAL): Always read stdin using simple input(), int(input()), or float(input()) ONLY. "
        "NEVER use import sys, sys.stdin, or sys.stdin.readline().\n"
        + (
            "MULTI-VALUE INPUT RULE (CRITICAL): Because .split()/lists are NOT taught yet, NEVER put multiple numbers on one line (like '4 9 2'). "
            "Instead, give ONE value per line (e.g. '4\\n9\\n2') so beginners read inputs simply with separate int(input()) lines."
            if not caps["allow_split"]
            else "For numeric lists/collections, use clean space-separated stdin lines (never raw bracket literals like '[1, 2]')."
        )
    )

    return (
        f"Target Language: {language.upper()}.\n"
        f"ALLOWED TAUGHT CONCEPTS ONLY: [{', '.join(caps['topics'])}].\n"
        f"STRICTLY FORBIDDEN UNTAUGHT CONCEPTS: {', '.join(forbidden) if forbidden else 'None'}.\n"
        f"{input_rule}"
    )


def _loop_depth(node: ast.AST, depth: int = 0) -> int:
    max_d = depth
    for child in ast.iter_child_nodes(node):
        next_d = depth + 1 if isinstance(child, (ast.For, ast.AsyncFor, ast.While)) else depth
        max_d = max(max_d, _loop_depth(child, next_d))
    return max_d


def is_strict_curriculum_topics(selected_topics: List[str] | None) -> bool:
    """Return True when the exam/question uses granular curriculum checklist topics."""
    if not selected_topics:
        return False
    low = {str(t).strip().lower() for t in selected_topics if str(t).strip()}
    if "full python" in low or "all python" in low:
        return False
    markers = {
        "print statements", "data types", "type casting", "input and output", "operators",
        "if", "if-else", "if-elif-else", "nested if", "logical operators", "comparison operators",
        "for loop", "for loops", "while loop", "while loops", "range()", "range", "break",
        "continue", "nested loops", "nested loop", "strings", "lists", "tuples", "sets",
        "dictionaries", "function basics", "parameters", "arguments", "return statements",
        "file handling", "exception handling", "list comprehension", "lambda",
        "map()", "filter()", "enumerate()", "zip()",
    }
    return bool(low & markers)


def validate_python_curriculum_ast(
    code_text: str,
    selected_topics: List[str] | None,
    *,
    input_format: str = "",
    output_format: str = "",
    question_text: str = "",
    question_type: str = "coding",
    topic: str = "",
    test_cases: List[Dict[str, Any]] | None = None,
) -> Tuple[bool, Optional[str]]:
    """Verify code_text, problem text, intended concept, and test-case format against strict allowlist."""
    caps = resolve_curriculum_capabilities(selected_topics)
    if caps["unrestricted"]:
        return True, None

    if not caps["allow_strings"] and (question_type == "coding" or is_strict_curriculum_topics(selected_topics)):
        problem_blob = "\n".join(p for p in (question_text, input_format, output_format) if p)
        m_str = _STRING_TASK_LEAK_RE.search(problem_blob)
        if m_str:
            return False, (
                f"Rejected: This question requires String manipulation ('{m_str.group(0)}'), "
                "which is not included in the selected examination syllabus."
            )

    if not caps["allow_split"]:
        low_fmt = (input_format or "").lower()
        if "space-separated" in low_fmt or "space separated" in low_fmt:
            return False, (
                "Input format uses space-separated values on a single line, which requires .split() not in taught topics."
            )
        for tc in test_cases or []:
            raw_inp = str(tc.get("input_data", tc.get("input", "")) or "")
            for line in raw_inp.splitlines():
                if _MULTI_NUM_ONE_LINE_RE.match(line):
                    return False, (
                        f"Test input '{line.strip()}' has multiple numbers on one line; "
                        "use one value per line so students can use separate input() calls."
                    )

    stripped = (code_text or "").strip()
    if not stripped:
        return True, None

    try:
        tree = ast.parse(stripped)
    except SyntaxError as exc:
        return False, f"Python syntax error: {exc.msg}"

    if not caps["allow_nested_loops"] and _loop_depth(tree) > 1:
        return False, "Uses nested loops, which were not marked as taught."

    has_for = False
    has_while = False
    has_if = False

    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            mod_names = (
                [alias.name.split(".")[0] for alias in node.names]
                if isinstance(node, ast.Import)
                else ([node.module.split(".")[0]] if node.module else [])
            )
            for mod in mod_names:
                if mod == "sys":
                    return False, (
                        "Rejected: The reference solution uses sys/sys.stdin.readline(), "
                        "which is not permitted in the selected beginner curriculum; use input() instead."
                    )
                if mod in ("json", "csv") and caps["allow_file_handling"]:
                    continue
                return False, f"Rejected: Imports module '{mod}', which is not permitted in the selected syllabus."
        if isinstance(node, ast.Subscript) and not (
            caps["allow_strings"] or caps["allow_lists"] or caps["allow_tuples"] or caps["allow_dicts"]
        ):
            return False, "Uses indexing/slicing (x[i] or x[::-1]), which requires Strings/Lists not marked as taught."
        if isinstance(node, ast.ClassDef) and not caps["allow_oop"]:
            return False, "Uses OOP class definition, which was not marked as taught."
        if isinstance(node, ast.Try) and not caps["allow_exception_handling"]:
            return False, "Uses try/except, which was not marked as taught."
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and not caps["allow_functions"]:
            return False, "Uses def functions, which were not marked as taught."
        if isinstance(node, (ast.For, ast.AsyncFor)):
            has_for = True
            if not caps["allow_for"]:
                return False, "Uses a for loop, which was not marked as taught."
        if isinstance(node, ast.While):
            has_while = True
            if not caps["allow_while"]:
                return False, "Uses a while loop, which was not marked as taught."
        if isinstance(node, ast.Break) and not caps["allow_break"]:
            return False, "Uses break, which was not marked as taught."
        if isinstance(node, ast.Continue) and not caps["allow_continue"]:
            return False, "Uses continue, which was not marked as taught."
        if isinstance(node, (ast.If, ast.IfExp)):
            has_if = True
            if not caps["allow_if"]:
                return False, "Uses if/else conditionals, which were not marked as taught."
        if isinstance(node, ast.Lambda) and not caps["allow_lambda"]:
            return False, "Uses lambda, which was not marked as taught."
        if isinstance(node, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)) and not caps["allow_list_comp"]:
            return False, "Uses comprehension syntax, which was not marked as taught."
        if isinstance(node, ast.List) and not caps["allow_lists"]:
            return False, "Uses Python lists ([]), which were not marked as taught."
        if isinstance(node, ast.Set) and not caps["allow_sets"]:
            return False, "Uses Python sets ({...}), which were not marked as taught."
        if isinstance(node, ast.Dict) and not caps["allow_dicts"]:
            return False, "Uses Python dictionaries ({k: v}), which were not marked as taught."
        if isinstance(node, ast.Tuple) and isinstance(node.ctx, ast.Load) and not (
            caps["allow_tuples"] or caps["allow_functions"] or caps["allow_dicts"]
        ):
            return False, "Uses tuples, which were not marked as taught."
        if isinstance(node, ast.Attribute):
            if node.attr in ("stdin", "readline", "readlines"):
                return False, f"Uses sys.stdin/.{node.attr}(); use simple input() instead for students."
            if node.attr in ("split", "rsplit", "splitlines") and not caps["allow_split"]:
                return False, f"Uses .{node.attr}(), which was not marked as taught."
            if (
                node.attr
                in (
                    "strip",
                    "rstrip",
                    "lstrip",
                    "lower",
                    "upper",
                    "title",
                    "capitalize",
                    "swapcase",
                    "replace",
                    "find",
                    "rfind",
                    "index",
                    "startswith",
                    "endswith",
                    "join",
                    "count",
                    "isalpha",
                    "isdigit",
                    "isalnum",
                )
                and not caps["allow_strings"]
                and not caps["allow_lists"]
            ):
                return False, f"Uses string method .{node.attr}(), which requires Strings to be taught."
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
            if node.id == "len" and not (
                caps["allow_strings"]
                or caps["allow_lists"]
                or caps["allow_tuples"]
                or caps["allow_sets"]
                or caps["allow_dicts"]
            ):
                return False, (
                    "Rejected: Uses len(), which requires Strings or collection types not included in the selected syllabus."
                )
            if node.id == "map" and not caps["allow_map"]:
                return False, "Uses map(), which was not marked as taught."
            if node.id == "filter" and not caps["allow_filter"]:
                return False, "Uses filter(), which was not marked as taught."
            if node.id == "enumerate" and not caps["allow_enumerate"]:
                return False, "Uses enumerate(), which was not marked as taught."
            if node.id == "zip" and not caps["allow_zip"]:
                return False, "Uses zip(), which was not marked as taught."
            if node.id == "open" and not caps["allow_file_handling"]:
                return False, "Uses open() file handling, which was not marked as taught."
            if node.id == "list" and not caps["allow_lists"]:
                return False, "Uses list(), which was not marked as taught."
            if node.id == "dict" and not caps["allow_dicts"]:
                return False, "Uses dict(), which was not marked as taught."
            if node.id == "set" and not caps["allow_sets"]:
                return False, "Uses set(), which was not marked as taught."
            if node.id == "tuple" and not caps["allow_tuples"]:
                return False, "Uses tuple(), which was not marked as taught."
            if node.id in ("sorted", "reversed") and not (
                caps["allow_strings"] or caps["allow_lists"] or caps["allow_tuples"] or caps["allow_sets"] or caps["allow_dicts"]
            ):
                return False, f"Rejected: Uses {node.id}(), which requires Strings or collections not in the selected syllabus."

    if question_type == "coding" and stripped:
        t_low = (topic or "").strip().lower()
        q_low = (question_text or "").strip().lower()
        requires_for = t_low in ("for loop", "for loops") or bool(re.search(r"\b(?:using|with|use)\s+(?:a\s+)?for\s+loop\b", q_low))
        requires_while = t_low in ("while loop", "while loops") or bool(re.search(r"\b(?:using|with|use)\s+(?:a\s+)?while\s+loop\b", q_low))
        requires_nested = t_low in ("nested loops", "nested loop") or bool(re.search(r"\bnested\s+loops?\b", q_low))
        requires_if = t_low in ("if", "if-else", "if-elif-else", "nested if")

        if requires_for and not has_for:
            return False, (
                "Rejected: Question assesses 'for loop', but the reference solution uses a shortcut without a for loop."
            )
        if requires_while and not has_while:
            return False, (
                "Rejected: Question assesses 'while loop', but the reference solution does not use a while loop."
            )
        if requires_nested and _loop_depth(tree) < 2:
            return False, (
                "Rejected: Question assesses 'nested loops', but the reference solution does not contain nested loops."
            )
        if requires_if and not has_if:
            return False, (
                f"Rejected: Question assesses '{topic}', but the reference solution does not use an if/else conditional."
            )

    return True, None


def validate_question_curriculum_and_difficulty(
    *,
    language: str = "python",
    selected_topics: List[str] | None,
    difficulty: str,
    question_type: str = "coding",
    question_text: str = "",
    topic: str = "",
    code_snippet: str | None = None,
    reference_solution: str | None = None,
    starter_code: str | None = None,
    input_format: str = "",
    output_format: str = "",
    test_cases: List[Dict[str, Any]] | None = None,
) -> Tuple[bool, Optional[str], Dict[str, Any]]:
    """Run curriculum, starter-code, difficulty, intended-concept, and test-case consistency checks."""
    lang = (language or "python").strip().lower()
    if lang == "python":
        caps = resolve_curriculum_capabilities(selected_topics)
        if (
            not caps["unrestricted"]
            and not caps["allow_strings"]
            and (question_type == "coding" or is_strict_curriculum_topics(selected_topics))
        ):
            problem_blob = "\n".join(p for p in (question_text, input_format, output_format) if p)
            m_str = _STRING_TASK_LEAK_RE.search(problem_blob)
            if m_str:
                err = (
                    f"Rejected: This question requires String manipulation ('{m_str.group(0)}'), "
                    "which is not included in the selected examination syllabus."
                )
                return False, err, {
                    "curriculum_compatible": False,
                    "difficulty_verified": False,
                    "test_cases_validated": False,
                    "ready_for_review": False,
                    "status": "rejected",
                    "notes": err,
                }

        for label, src in (
            ("reference_solution", reference_solution or ""),
            ("code_snippet", code_snippet or ""),
            ("starter_code", starter_code or ""),
        ):
            if not src.strip():
                continue
            ok, err = validate_python_curriculum_ast(
                src,
                selected_topics,
                input_format=input_format if label == "reference_solution" else "",
                output_format=output_format if label == "reference_solution" else "",
                question_text=question_text if label in ("reference_solution", "code_snippet") else "",
                question_type=question_type,
                topic=topic if label in ("reference_solution", "code_snippet") else "",
                test_cases=test_cases if label == "reference_solution" else None,
            )
            if not ok:
                return False, f"{label}: {err}", {
                    "curriculum_compatible": False,
                    "difficulty_verified": False,
                    "test_cases_validated": False,
                    "ready_for_review": False,
                    "status": "rejected",
                    "notes": err,
                }
        # Even when there is no reference_solution (e.g. MCQ with no snippet), still check text & test_cases
        if not (reference_solution or "").strip():
            ok, err = validate_python_curriculum_ast(
                "",
                selected_topics,
                input_format=input_format,
                output_format=output_format,
                question_text=question_text,
                question_type=question_type,
                topic=topic,
                test_cases=test_cases,
            )
            if not ok:
                return False, err, {
                    "curriculum_compatible": False,
                    "difficulty_verified": False,
                    "test_cases_validated": False,
                    "ready_for_review": False,
                    "status": "rejected",
                    "notes": err,
                }

    summary = {
        "curriculum_compatible": True,
        "difficulty_verified": difficulty in ("easy", "medium", "hard"),
        "test_cases_validated": bool(test_cases) if reference_solution else True,
        "ready_for_review": True,
        "status": "valid",
        "checked_topics": list(selected_topics or []),
        "notes": f"Verified against {', '.join(selected_topics or ['Full Python'])}.",
    }
    return True, None, summary
