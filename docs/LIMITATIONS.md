# SpecTrail — Limitations, Edge Cases, and Residual Risks

This document details the known limitations, edge cases, and residual risks in SpecTrail, consistent with the original implementation plan (Phase 12).

---

## 1. Technical Limitations

### 1.1 Language & Framework Support
- **Python Only**: Currently, AST indexing and sandboxed execution support Python projects running `pytest`. Support for TypeScript/JavaScript, Go, or Rust is not implemented in the current release.
- **Dynamic Assertions**: Assertions constructed dynamically via helper functions or custom assertion libraries that do not produce standard Python `ast.Assert` or `pytest.raises` nodes in the test function itself are not mapped as direct covering assertions. They remain `UNV_NO_COVERING_TEST`.

### 1.2 Sandbox Execution Modes
- **Docker Mode**: Provides process and network isolation. However, Docker requires root or socket permissions on the host system.
- **`trusted_only` Mode**: When Docker is unavailable, SpecTrail falls back to running tests in an isolated subprocess under the current user. This mode must only be used on trusted repositories (such as the bundled examples and benchmark cases). It is clearly flagged in the UI and API config.
- **`disabled` Mode**: When execution is disabled, all requirements with covering tests are honestly marked `Unverified` (`UNV_EXECUTION_DISABLED`).

### 1.3 LLM Capabilities & Hallucination Resistance
- **Structural Guardrails**: While LLMs can hallucinate links or requirements, SpecTrail enforces that any model claim not matching an exact, verbatim AST assertion statement extracted from the codebase is rejected.
- **Reasoning Overhead**: Large reasoning models may produce `<think>...</think>` tags or verbose explanations. SpecTrail strips reasoning blocks before JSON parsing.

---

## 2. Security Boundaries & Residual Risks

### 2.1 Untrusted Archive Ingestion
- Ingestion enforces strict limits (5 MB compressed, 15 MB uncompressed, 300 files, nesting depth ≤ 10).
- Special files, device nodes, FIFO pipes, and symlinks are rejected.
- Files with extensions outside the allowlist (`.py`, `.md`, `.txt`, `.toml`, `.cfg`, `.ini`, `.json`) are excluded.

### 2.2 Malicious Repository Code
- Repositories executed in Docker cannot access the external network (`--network none`).
- The filesystem is mounted read-only (`--read-only`), with temporary writable directories on `tmpfs`.
- Wall-clock timeouts prevent infinite loops and resource exhaustion (15s per test suite, 60s per job).

### 2.3 Secret Management
- `NEBIUS_API_KEY` is never logged, printed, or sent in API responses.
- `gitleaks` scanning ensures secrets are never committed to version control.
