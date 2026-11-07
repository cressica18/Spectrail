# SpecTrail — Limitations, Edge Cases, and Residual Risks

This document details the known limitations, edge cases, and residual risks in SpecTrail, consistent with the master specification and Phase 12 architecture guidelines.

---

## 1. Technical & Verification Limitations

### 1.1 Language & Framework Support
- **Python Only**: Currently, AST indexing and sandboxed execution support Python projects running `pytest`. Support for TypeScript/JavaScript, Go, or Rust is not implemented in the current release.
- **Dynamic Assertions**: Assertions constructed dynamically via helper functions or custom assertion libraries that do not produce standard Python `ast.Assert` or `pytest.raises` nodes in the test function itself are not mapped as direct covering assertions. They remain `UNV_NO_COVERING_TEST`.

### 1.2 Sandbox Execution Modes & Hosted Profile
- **Hosted Demo Profile (`SPECTRAIL_DEPLOYMENT_PROFILE=hosted_demo`)**: In the public hosted demo, **all user-uploaded repositories are strictly analysis-only** (`analysis_only: true`). User-submitted code and tests are parsed for AST structure, symbols, and requirement references, but **never executed**. Requirements dependent on test execution are honestly reported as `Unverified` (`UNV_NO_COVERING_TEST` or `UNV_EXECUTION_UNAVAILABLE`).
- **Trusted Bundled Example**: Sandboxed execution is permitted strictly on the pre-bundled `orders_api` demonstration repository whose tree hash is pre-validated on a strict allowlist.
- **Docker Mode**: Provides container-level process and network isolation. When `SPECTRAIL_EXEC_MODE=docker` is set but Docker is unavailable (binary missing or daemon unreachable), SpecTrail fails closed: tests are not executed, the API reports `exec_mode: "docker"` with a clear diagnostic, and test-dependent requirements are honestly marked `Unverified`. There is no silent fallback to host execution.
- **`trusted_only` Mode**: Host subprocess execution permitted ONLY for verified bundled examples and benchmark cases.
- **`disabled` Mode**: When execution is disabled, all requirements with covering tests are honestly marked `Unverified` (`UNV_EXECUTION_DISABLED`).

### 1.3 Intentional Defect in Bundled Example (`orders_api`)
- In `examples/orders_api/app.py`, the order shipment endpoint intentionally omits a payment status check, allowing unpaid orders to ship.
- Covering test `test_ship_unpaid_order_fails` asserts `response.status_code == 400`, but receives `200`.
- SpecTrail deterministically marks **REQ-002 as `Failed`** with verifiable AST assertion proof. This defect is intentional and permanent in the demonstration suite to prove that SpecTrail detects genuine verification failures.

### 1.4 LLM Capabilities & Hallucination Resistance
- **Structural Guardrails**: While LLMs can hallucinate links or requirements, SpecTrail enforces that any model claim not matching an exact, verbatim AST assertion statement extracted from the codebase is rejected (`QUOTE_NOT_IN_ASSERTION`).
- **Reasoning Overhead**: Large reasoning models may produce `<think>...</think>` tags or verbose explanations. SpecTrail strips reasoning blocks before JSON parsing.
- **Fail-Safe Fallbacks**: If LLM provider credentials (Gemini or Groq) are unset, invalid, or exhausted, the pipeline falls back to deterministic markdown regex parsing without crashing or hallucinating verification proof.

---

## 2. Security Boundaries & Residual Risks

### 2.1 Untrusted Archive Ingestion
- Ingestion enforces strict limits: 5 MB compressed, 15 MB uncompressed, max 300 files, max 256 KB per individual file, max 10 directory levels.
- Special files, device nodes, FIFO pipes, and symlinks are rejected outright.
- Case-collision file paths (different casing targeting the same filesystem path) are detected and rejected.
- Files with extensions outside the allowlist (`.py`, `.md`, `.txt`, `.toml`, `.cfg`, `.ini`, `.json`) are excluded from processing.

### 2.2 Malicious Repository Code
- Uploaded user code is **never executed** in the hosted demo.
- In self-hosted Docker environments:
  - Repositories executed in Docker cannot access external networks (`--network none`).
  - The filesystem is mounted read-only (`--read-only`), with temporary writable directories on `tmpfs`.
  - Capabilities are dropped (`--cap-drop ALL`, `--security-opt no-new-privileges`).
  - Wall-clock timeouts prevent infinite loops and resource exhaustion (15s per test suite, 60s per job).

### 2.3 Ephemeral Storage & Container Lifecycles on PaaS
- On container-based PaaS providers (e.g. Render, Railway, Fly.io), the local disk is ephemeral.
- In-memory job state and on-disk reports reset upon service redeployment or idle container spin-down.
- Jobs have a configurable TTL (default 1 hour in hosted demo profile) after which temporary extracted repository directories are automatically purged to prevent disk exhaustion.

### 2.4 Token Budget & Daily Caps
- To protect against unexpected API spend, SpecTrail enforces a strict daily token budget via `SPECTRAIL_DAILY_TOKENS_CAP` (persisted to a local state file with atomic file locking).
- When the daily budget is exhausted, further LLM extraction and investigation calls are blocked, and requirements are marked `UNV_BUDGET_EXHAUSTED` with honest telemetry reported in `ai_usage`.

### 2.5 Access Control & Authorization Model
- The `SPECTRAIL_UPLOAD_CODE` access control provides coarse-grained access gating for demo environments rather than multi-tenant cryptographic user isolation.
- Raw upload codes are never stored in plaintext in memory or on disk; verification uses constant-time HMAC-SHA256 comparisons (`hmac.compare_digest`).
- For enterprise multi-tenant deployments, Option C architecture (decoupled worker microVMs with per-user authentication and database persistence) should be implemented. See [docs/FUTURE_EXECUTION_ARCHITECTURE.md](FUTURE_EXECUTION_ARCHITECTURE.md).

### 2.6 Secret Management
- `GEMINI_API_KEY` and `GROQ_API_KEY` are never logged, printed, or sent in API responses or trace files.
- Traces automatically redact sensitive authorization headers, bearer tokens, and configured secrets before persisting or emitting events.
