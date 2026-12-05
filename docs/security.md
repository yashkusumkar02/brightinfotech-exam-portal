# Security Architecture

1. **Authentication & RBAC**
   - Passwords hashed with `bcrypt` (12 rounds).
   - Separate `/auth/admin/login` and `/auth/student/login` endpoints issuing signed JWTs with explicit `role` claims.
   - Public Admin and Student self-registration endpoints do not exist.
   - Every Admin route requires `get_current_admin`; every Student route requires `get_current_student` and ownership verification.

2. **Secret & Answer Key Protection**
   - `StudentQuestionView` omits `correct_answer`, `explanation`, and `hidden_test_cases`.
   - `submit-code` returns only public sample test-case details while still scoring hidden test cases server-side.
   - Student results return `403 Forbidden` until `exams.results_released = True`.

3. **Cryptographic Access Codes**
   - Generated with `secrets.choice`.
   - Stored exclusively as `HMAC-SHA256` hashes bound to `(exam_id, student_id)` (`exam_access_codes.code_hash`).
   - Verified with `hmac.compare_digest`, enforced for expiration and single-use consumption.

4. **Isolated Python Code Execution**
   - FastAPI never calls `exec()` or `eval()` on student code.
   - AST pre-validation blocks dangerous modules (`os`, `subprocess`, `socket`, `http`, `urllib`, `ctypes`, etc.) and builtins (`eval`, `exec`, `open`, `__import__`).
   - Dispatches to Judge0 CE (`enable_network: false`), the Dockerized `sandbox/runner.py` service, or isolated `python -I` subprocesses with stripped environment, memory/CPU limits, timeout, and output truncation.

5. **Privacy-Respecting Webcam Monitoring**
   - Browser calls `navigator.mediaDevices.getUserMedia({ video: true, audio: false })`.
   - Microphone APIs are never invoked; no webcam video is recorded or stored.
