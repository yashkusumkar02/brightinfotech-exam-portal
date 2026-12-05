"""Standalone Dockerized Python 3 sandbox microservice for BrightInfoTech."""

import os
import subprocess
import sys
import tempfile
import time

from fastapi import FastAPI, Header, HTTPException, status
from pydantic import BaseModel, Field

app = FastAPI(title="BrightInfoTech Python Sandbox Runner")

SANDBOX_API_TOKEN = os.environ.get("SANDBOX_API_TOKEN", "")
MAX_OUTPUT_BYTES = int(os.environ.get("CODE_EXEC_MAX_OUTPUT_BYTES", "16384"))


class ExecuteRequest(BaseModel):
    source_code: str = Field(max_length=50000)
    stdin_input: str = Field(default="", max_length=10000)
    timeout_sec: int = Field(default=5, ge=1, le=20)
    memory_limit_mb: int = Field(default=128, ge=32, le=512)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/execute")
def execute(payload: ExecuteRequest, x_sandbox_token: str | None = Header(default=None)):
    if SANDBOX_API_TOKEN and x_sandbox_token != SANDBOX_API_TOKEN:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid sandbox token.")

    with tempfile.TemporaryDirectory(prefix="bit_exec_") as tmpdir:
        script_path = os.path.join(tmpdir, "solution.py")
        prelude = (
            "import resource\n"
            f"_mem = {payload.memory_limit_mb} * 1024 * 1024\n"
            "resource.setrlimit(resource.RLIMIT_AS, (_mem, _mem))\n"
            f"resource.setrlimit(resource.RLIMIT_CPU, ({payload.timeout_sec}, {payload.timeout_sec}))\n"
            "resource.setrlimit(resource.RLIMIT_NPROC, (1, 1))\n"
        )
        with open(script_path, "w", encoding="utf-8") as f:
            f.write(prelude + "\n" + payload.source_code)

        started = time.monotonic()
        try:
            proc = subprocess.run(
                [sys.executable, "-I", "-B", script_path],
                input=payload.stdin_input,
                capture_output=True,
                text=True,
                cwd=tmpdir,
                env={"PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1"},
                timeout=payload.timeout_sec,
            )
            elapsed_ms = int((time.monotonic() - started) * 1000)
            return {
                "stdout": (proc.stdout or "")[:MAX_OUTPUT_BYTES],
                "stderr": (proc.stderr or "").replace(script_path, "solution.py")[:MAX_OUTPUT_BYTES],
                "exit_code": proc.returncode,
                "execution_time_ms": elapsed_ms,
                "status": "completed" if proc.returncode == 0 else "runtime_error",
            }
        except subprocess.TimeoutExpired:
            return {
                "stdout": "",
                "stderr": f"Execution timed out after {payload.timeout_sec} seconds.",
                "exit_code": 124,
                "execution_time_ms": payload.timeout_sec * 1000,
                "status": "timeout",
            }
