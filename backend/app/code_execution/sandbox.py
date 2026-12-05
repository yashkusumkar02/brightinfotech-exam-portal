"""Isolated Python 3 code execution service.

Supports three sandbox backends:
- judge0: Judge0 CE API (recommended managed cloud sandbox)
- remote_sandbox: Dedicated Dockerized FastAPI runner (sandbox/runner.py)
- local_isolated: Ephemeral subprocess with `python -I`, stripped environment,
  memory/CPU limits, and output capping (for local dev/testing without Docker).

Untrusted student code is NEVER executed via exec() or eval() inside FastAPI.
"""

import ast
from dataclasses import dataclass
import os
import subprocess
import sys
import tempfile
import time
from typing import List

import httpx

from app.core.config import get_settings

DISALLOWED_MODULES = {
    "os",
    "subprocess",
    "socket",
    "http",
    "urllib",
    "requests",
    "httpx",
    "shutil",
    "ctypes",
    "multiprocessing",
    "pty",
    "fcntl",
    "resource",
    "signal",
    "importlib",
}

DISALLOWED_BUILTINS = {"eval", "exec", "compile", "__import__", "open"}


@dataclass
class ExecutionResult:
    stdout: str
    stderr: str
    exit_code: int
    execution_time_ms: int
    status: str  # completed | timeout | runtime_error | syntax_error | blocked


def validate_student_code(source_code: str) -> str | None:
    """Validate syntax and reject overtly dangerous OS/network calls before sandbox dispatch."""
    if not source_code or not source_code.strip():
        return "Code cannot be empty."
    if len(source_code) > 50000:
        return "Code exceeds maximum allowed length (50 KB)."

    try:
        tree = ast.parse(source_code)
    except SyntaxError as exc:
        return f"SyntaxError on line {exc.lineno}: {exc.msg}"

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root_mod = alias.name.split(".")[0]
                if root_mod in DISALLOWED_MODULES:
                    return f"Security policy: module '{root_mod}' is restricted in exam mode."
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                root_mod = node.module.split(".")[0]
                if root_mod in DISALLOWED_MODULES:
                    return f"Security policy: module '{root_mod}' is restricted in exam mode."
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            if node.func.id in DISALLOWED_BUILTINS:
                return f"Security policy: builtin '{node.func.id}()' is not permitted."
    return None


def _truncate_output(text: str, max_bytes: int) -> str:
    encoded = text.encode("utf-8", errors="replace")
    if len(encoded) <= max_bytes:
        return text
    truncated = encoded[:max_bytes].decode("utf-8", errors="ignore")
    return truncated + "\n... [output truncated]"


def _execute_via_judge0(
    source_code: str,
    stdin_input: str,
    timeout_sec: int,
    memory_mb: int,
    max_output_bytes: int,
) -> ExecutionResult:
    settings = get_settings()
    if not settings.JUDGE0_API_URL:
        return ExecutionResult(
            stdout="",
            stderr="Judge0 API URL is not configured.",
            exit_code=1,
            execution_time_ms=0,
            status="blocked",
        )

    headers = {"Content-Type": "application/json"}
    if settings.JUDGE0_API_KEY:
        headers["X-RapidAPI-Key"] = settings.JUDGE0_API_KEY

    payload = {
        "language_id": 71,  # Python 3.8+ on Judge0 CE
        "source_code": source_code,
        "stdin": stdin_input,
        "cpu_time_limit": timeout_sec,
        "wall_time_limit": timeout_sec + 2,
        "memory_limit": memory_mb * 1024,
        "enable_network": False,
    }

    url = settings.JUDGE0_API_URL.rstrip("/") + "/submissions?base64_encoded=false&wait=true"
    started = time.monotonic()
    with httpx.Client(timeout=timeout_sec + 10) as client:
        resp = client.post(url, json=payload, headers=headers)
        resp.raise_for_status()
        data = resp.json()

    elapsed_ms = int((time.monotonic() - started) * 1000)
    status_id = (data.get("status") or {}).get("id", 3)
    stdout = _truncate_output(data.get("stdout") or "", max_output_bytes)
    stderr = _truncate_output((data.get("stderr") or "") + (data.get("compile_output") or ""), max_output_bytes)

    if status_id == 5:
        exec_status = "timeout"
        exit_code = 124
    elif status_id == 3:
        exec_status = "completed"
        exit_code = 0
    else:
        exec_status = "runtime_error"
        exit_code = 1

    return ExecutionResult(
        stdout=stdout,
        stderr=stderr,
        exit_code=exit_code,
        execution_time_ms=int(float(data.get("time") or 0) * 1000) or elapsed_ms,
        status=exec_status,
    )


def _execute_via_remote_sandbox(
    source_code: str,
    stdin_input: str,
    timeout_sec: int,
    memory_mb: int,
) -> ExecutionResult:
    settings = get_settings()
    headers = {"Content-Type": "application/json"}
    if settings.SANDBOX_API_TOKEN:
        headers["X-Sandbox-Token"] = settings.SANDBOX_API_TOKEN

    url = settings.SANDBOX_SERVICE_URL.rstrip("/") + "/execute"
    with httpx.Client(timeout=timeout_sec + 5) as client:
        resp = client.post(
            url,
            json={
                "source_code": source_code,
                "stdin_input": stdin_input,
                "timeout_sec": timeout_sec,
                "memory_limit_mb": memory_mb,
            },
            headers=headers,
        )
        resp.raise_for_status()
        data = resp.json()

    return ExecutionResult(
        stdout=data.get("stdout", ""),
        stderr=data.get("stderr", ""),
        exit_code=int(data.get("exit_code", 0)),
        execution_time_ms=int(data.get("execution_time_ms", 0)),
        status=data.get("status", "completed"),
    )


def _execute_local_isolated(
    source_code: str,
    stdin_input: str,
    timeout_sec: int,
    memory_mb: int,
    max_output_bytes: int,
) -> ExecutionResult:
    """Run Python in an isolated child process (`python -I`) with stripped environment and temp dir."""
    with tempfile.TemporaryDirectory(prefix="bit_sandbox_") as tmpdir:
        script_path = os.path.join(tmpdir, "solution.py")
        # Wrap slightly only to set POSIX resource limits when available (no-op on Windows)
        prelude = (
            "try:\n"
            "    import resource as _r\n"
            f"    _mem = {memory_mb} * 1024 * 1024\n"
            "    _r.setrlimit(_r.RLIMIT_AS, (_mem, _mem))\n"
            f"    _r.setrlimit(_r.RLIMIT_CPU, ({timeout_sec}, {timeout_sec}))\n"
            "except Exception:\n"
            "    pass\n"
        )
        with open(script_path, "w", encoding="utf-8") as fh:
            fh.write(prelude + "\n" + source_code)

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
                [sys.executable, "-I", "-B", script_path],
                input=stdin_input,
                capture_output=True,
                text=True,
                cwd=tmpdir,
                env=clean_env,
                timeout=timeout_sec,
            )
            elapsed_ms = int((time.monotonic() - started) * 1000)
            stdout = _truncate_output(proc.stdout or "", max_output_bytes)
            stderr = _truncate_output(proc.stderr or "", max_output_bytes)
            # Clean internal temp path & prelude line shift hints if present
            stderr = stderr.replace(script_path, "solution.py")
            status = "completed" if proc.returncode == 0 else "runtime_error"
            return ExecutionResult(
                stdout=stdout,
                stderr=stderr,
                exit_code=proc.returncode,
                execution_time_ms=elapsed_ms,
                status=status,
            )
        except subprocess.TimeoutExpired:
            elapsed_ms = int((time.monotonic() - started) * 1000)
            return ExecutionResult(
                stdout="",
                stderr=f"Execution timed out after {timeout_sec} seconds.",
                exit_code=124,
                execution_time_ms=elapsed_ms,
                status="timeout",
            )


def execute_python_code(
    source_code: str,
    stdin_input: str = "",
    timeout_sec: int | None = None,
    memory_limit_mb: int | None = None,
) -> ExecutionResult:
    """Validate and execute Python 3 code using the configured isolated sandbox backend."""
    settings = get_settings()
    t_sec = timeout_sec or settings.CODE_EXEC_TIMEOUT_SECONDS
    mem_mb = memory_limit_mb or settings.CODE_EXEC_MEMORY_MB
    max_bytes = settings.CODE_EXEC_MAX_OUTPUT_BYTES

    validation_error = validate_student_code(source_code)
    if validation_error:
        status = "syntax_error" if validation_error.startswith("SyntaxError") else "blocked"
        return ExecutionResult(
            stdout="",
            stderr=validation_error,
            exit_code=1,
            execution_time_ms=0,
            status=status,
        )

    mode = settings.SANDBOX_MODE.lower()
    if mode == "judge0":
        return _execute_via_judge0(source_code, stdin_input, t_sec, mem_mb, max_bytes)
    if mode == "remote_sandbox":
        return _execute_via_remote_sandbox(source_code, stdin_input, t_sec, mem_mb)
    return _execute_local_isolated(source_code, stdin_input, t_sec, mem_mb, max_bytes)
