# SpecTrail

[![Backend Tests](https://img.shields.io/badge/backend%20tests-388%20passed-brightgreen)](https://github.com/cressica18/Spectrail)
[![Docker Sandbox](https://img.shields.io/badge/docker%20tests-17%20passed-brightgreen)](https://github.com/cressica18/Spectrail)
[![Upload Integration](https://img.shields.io/badge/upload%20tests-7%20passed-brightgreen)](https://github.com/cressica18/Spectrail)
[![Frontend Tests](https://img.shields.io/badge/frontend%20tests-61%20passed-blue)](https://github.com/cressica18/Spectrail)
[![TypeScript](https://img.shields.io/badge/TypeScript-clean-blue)](https://github.com/cressica18/Spectrail)
[![Oxlint](https://img.shields.io/badge/oxlint-0%20errors-green)](https://github.com/cressica18/Spectrail)
[![Python](https://img.shields.io/badge/python-3.12-blue)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

**AI-assisted software requirements verification.** SpecTrail connects written specifications to source-code AST elements and isolated test-runner outcomes — without ever letting the LLM decide the final verdict.

---

## What SpecTrail Does

Given a **requirements document** (Markdown / plain text / PDF) and a **Python source repository** (ZIP), SpecTrail:

1. **Ingests the repository** — safely extracts a ZIP archive with path-traversal, archive-bomb, and case-collision defenses; detects the repository root.
2. **Parses requirements** — extracts structured `Requirement` objects with typed acceptance conditions from Markdown or text; for PDF specifications, extracts text page-by-page with PyMuPDF (native text) and local Tesseract OCR (scanned/image-only pages), preserving page numbers and source references.
3. **Indexes source code** — builds an AST index of functions, classes, tests, assertion statements, imports, HTTP endpoints, and structural links using Python's `ast` stdlib; no untrusted code is executed.
4. **Extracts requirements via LLM** (optional) — converts a natural-language requirements document into structured `Requirement` / `Condition` objects using the Google Gemini API (`gemini-3.5-flash`). If LLM credentials are unavailable or the call fails, falls back to a deterministic Markdown/heuristic parser. The LLM proposes; the rule engine decides.
5. **Retrieves candidates** — runs hybrid BM25 + AST structural retrieval to surface relevant tests and symbols for each acceptance condition.
6. **Links evidence** — validates every proposed code link against verbatim assertion text in the AST index; fabricated quotes are rejected.
7. **Investigates gaps** (agentic loop) — if conditions remain unresolved after initial linking, a bounded LangGraph investigation loop uses Groq (`openai/gpt-oss-120b`) to propose targeted BM25 searches, symbol expansions, file listings, and file reads (max 2 iterations, 5 requests per iteration). All requests are backend-validated; the LLM never sets a status.
8. **Executes tests** — runs `pytest` inside a locked-down Docker sandbox (`--network none`, `--read-only`, `--cap-drop ALL`, `--security-opt no-new-privileges`, non-root user, resource limits) or in `trusted_only` mode for allowlisted bundled examples.
9. **Computes statuses** — a deterministic rule engine sets `Verified`, `Failed`, or `Unverified` from AST proof and real test outcomes. The LLM never sets or overrides a status.
10. **Produces a report** — structured JSON report with per-requirement verdicts, evidence citations, test durations, investigation telemetry, and AI usage metrics.

### Verification semantics

| Status | Meaning |
|---|---|
| **Verified** | Validated assertion evidence in the AST **+** passing test execution |
| **Failed** | Real test assertion failure at the linked assertion line range |
| **Unverified** | Missing tests, ambiguous clause, test error, partial coverage, or unavailable execution |

> The LLM proposes; the rule engine decides.

---

## Architecture

SpecTrail coordinates execution through a **LangGraph StateGraph**:

```
START
  │
ingest ──(error)──────────────────────────────────────────────┐
  │                                                             │
index_repo ──(error)─────────────────────────────────────────┤
  │                                                             │
  ├── extract_requirements (LLM or parser fallback) ──(error/join)──┐    │
  │                                                               ▼    │
  └── run_tests (Docker sandbox) ──────────────────────── (join) ──►    │
                                                                 │    │
                                                          retrieve_candidates │
                                                                 │    │
                                                     link_evidence │
                                                                 │    │
                                                validate_evidence  │
                                                                 │    │
                                            assess_sufficiency  │
                                       (done / continue)     │
                                                   │              │
                          ┌────────────────────────┘              │
                          │ (continue: unresolved + budget left)  │
                          ▼                                       │
                    investigate (LLM loop, max 2×)              │
                          │                                       │
                    link_evidence → validate_evidence            │
                          │                                       │
                    assess_sufficiency                           │
                          │ (done)                                │
                    compute_status ◄──────────────────────────────┘
                          │
                    build_report
                          │
                         END
```

**LLM call sites:**
- `extract_requirements` — fires for custom spec uploads; the bundled `orders_api` example ships with pre-extracted requirements and skips this node.
- `investigate` — fires only when conditions remain unresolved after initial linking (bounded agentic loop).

---

## Repository Structure

```
Spectrail/
├── backend/
│   ├── app/
│   │   ├── api/          # FastAPI HTTP routes (/health, /config, /jobs)
│   │   ├── graph/        # LangGraph state machine and node definitions
│   │   ├── ingest/       # Secure archive ingestion, requirements parser (PDF + OCR)
│   │   ├── inspector/    # AST index builder (functions, classes, tests, asserts)
│   │   ├── llm/          # Multi-provider LLM client (Gemini + Groq), budget, cache, prompts
│   │   ├── retrieval/    # BM25 hybrid retriever and evidence linker
│   │   ├── sandbox/      # Docker and trusted execution runners
│   │   ├── status/       # Deterministic verification status engine
│   │   ├── trace/        # Structured trace event logger
│   │   ├── limits.py     # Resource and security limits
│   │   ├── main.py       # Application entry point (API + SPA)
│   │   ├── pipeline.py   # Pipeline orchestration
│   │   └── schemas.py    # Pydantic v2 schemas
│   └── tests/            # 388 backend unit, integration, and security tests
├── docker/
│   └── runner/           # Isolated sandbox Dockerfile, entrypoint, pytest plugin
├── docs/
│   ├── ARCHITECTURE.md   # Detailed system design and security boundaries
│   ├── DEMO_WALKTHROUGH.md # Step-by-step demonstration walkthrough
│   ├── EVALUATION.md     # Benchmark harness and golden dataset (G01–G08)
│   ├── LIMITATIONS.md    # Known limitations and residual risks
│   └── LLM_NOTES.md      # Multi-provider LLM API configuration, cost model, smoke test guide
├── eval/
│   ├── cases/            # G01–G08 golden evaluation cases
│   ├── metrics.py        # Retrieval, linking, and status metric formulas
│   └── run.py            # CLI benchmark runner
├── examples/
│   └── orders_api/       # Bundled FastAPI demo project (intentional defect in REQ-002)
├── frontend/             # React + TypeScript + Vite dashboard
│   └── src/
│       ├── api/          # Typed API client
│       ├── components/   # EvidenceDrawer, TraceViewer, EvidenceFlowVisualization
│       ├── pages/        # HomePage, ExploreDemoPage, VerifyPage, DocsPage, ResultsPage
│       └── types/        # TypeScript schemas mirroring backend
├── scripts/              # Developer utilities (LLM smoke test, extract CLI, live smoke)
├── deploy/               # Self-hosted deployment files (systemd, Caddy, Docker Compose)
├── docker-compose.yml    # Full-stack local Docker Compose
├── docker-compose.dev.yml # Development Docker Compose override
├── docker-compose.prod.yml # Self-hosted VM Docker Compose override
├── pytest.ini
├── render.yaml           # Render PaaS blueprint
└── .env.example          # Environment variable template
```

---

## Quick Start (Local)

### Prerequisites

- Python 3.12+
- Node.js 18+ (frontend)
- Docker Desktop (for sandboxed test execution; optional but recommended — without it, `trusted_only` mode is used for bundled examples only)
- A Gemini API key (for requirements extraction) and/or Groq API key (for evidence investigation; the bundled example works without either because its requirements are pre-extracted)

### 1. Clone and configure

```bash
git clone https://github.com/cressica18/Spectrail.git
cd Spectrail
cp .env.example .env
# Edit .env and set GEMINI_API_KEY and GROQ_API_KEY
```

### 2. Backend

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r backend/requirements.txt
```

Start the development server:

```bash
uvicorn backend.app.main:app --reload --host 0.0.0.0 --port 8000
```

Or without Docker (uses `trusted_only` sandbox for the bundled example):

```bash
SPECTRAIL_EXEC_MODE=trusted_only uvicorn backend.app.main:app --reload
```

### 3. Frontend

```bash
cd frontend
npm install
npm run dev
```

Open [http://localhost:5173](http://localhost:5173).

### 4. Docker Compose (full stack)

```bash
docker compose up --build
```

The backend API is available at `http://localhost:8000` and the frontend at `http://localhost:5173`.

---

## Running the Bundled Example

The `orders_api` example ships as a pre-packaged demonstration:

1. On the landing page, click **Run Bundled Example**.
2. SpecTrail will analyse `examples/orders_api/` without requiring an LLM call (requirements are pre-extracted).
3. Docker test execution runs if Docker is available; otherwise `trusted_only` mode is used.
4. The results page shows:
   - **REQ-001** — Verified (order creation returns 201 with order ID)
   - **REQ-002** — **Failed** (intentional defect: unpaid orders can be shipped)
   - **REQ-003** — Verified (order total calculation)
   - **REQ-004** — Verified (inventory check on order creation)
   - **REQ-005** — Unverified (no covering test for shipping audit logging)
   - **REQ-006** — Unverified (non-testable: "respond quickly" performance clause)

---

## Custom Requirements Verification

To verify your own project:

1. Prepare a **requirements document** (`.md`, `.txt`, or `.pdf`). Each requirement should start with a heading (`## REQ-NNN`) and list acceptance conditions as bullet points. PDF specifications are processed page-by-page; native text is extracted where available, and scanned/image-only pages are OCR'd locally with Tesseract. Page numbers are preserved as condition source references.
2. Zip your Python source repository.
3. Upload both files on the landing page.
4. Wait for the pipeline to run (typically 30–90 seconds depending on repository size and LLM latency).
5. Review results on the dashboard.

**Requirements document format example:**

```markdown
## REQ-001 — Order Creation

The system shall create a new order and return HTTP 201 with a unique order ID.

- The response body must include an `order_id` field.
- Creating an order with an invalid item ID must return HTTP 400.

## REQ-002 — Payment Enforcement

The system shall prevent shipment of unpaid orders.

- Attempting to ship an order with `payment_status != "paid"` must return HTTP 400.
```

---

## Execution Modes

SpecTrail supports three execution modes, controlled by `SPECTRAIL_EXEC_MODE`:

| Mode | Description |
|---|---|
| `docker` | Runs tests inside an isolated Docker container with no network, read-only root filesystem, non-root user, and resource limits. Requires a running Docker daemon and the `spectrail-runner` image. |
| `trusted_only` | Runs tests on the host only for allowlisted bundled examples (tree-hash verified). Arbitrary uploaded code is **never** executed on the host. |
| `disabled` | All test execution is skipped; test-dependent requirements are reported `Unverified`. |

The effective mode is additionally constrained by `SPECTRAIL_DEPLOYMENT_PROFILE`:
- `hosted_demo`: user uploads are analysis-only (no code execution); bundled examples run in `trusted_only`.
- `development`: user uploads execute in Docker if `SPECTRAIL_EXEC_MODE=docker`; otherwise execution is refused.

---

## Environment Variables

| Variable | Default | Description |
|---|---|---|
| `LLM_EXTRACTION_PROVIDER` | `gemini` | Provider for requirements extraction (`gemini`) |
| `LLM_INVESTIGATION_PROVIDER` | `groq` | Provider for agentic investigation (`groq`) |
| `GEMINI_API_KEY` | — | Google Gemini API key for requirements extraction |
| `GEMINI_MODEL` | `gemini-3.5-flash` | Gemini model identifier |
| `GEMINI_BASE_URL` | `https://generativelanguage.googleapis.com/v1beta/openai/` | Gemini OpenAI-compatible endpoint |
| `GROQ_API_KEY` | — | Groq API key for agentic investigation |
| `GROQ_MODEL` | `openai/gpt-oss-120b` | Groq model identifier |
| `GROQ_BASE_URL` | `https://api.groq.com/openai/v1/` | Groq OpenAI-compatible endpoint |
| `SPECTRAIL_EXEC_MODE` | `trusted_only` | `docker` / `trusted_only` / `disabled` |
| `SPECTRAIL_DEPLOYMENT_PROFILE` | `development` | `development` / `hosted_demo` |
| `SPECTRAIL_DATA_DIR` | `data/jobs` | Job artefact storage directory |
| `SPECTRAIL_DAILY_TOKENS_CAP` | — | Daily LLM token budget cap (tokens in); empty disables |
| `SPECTRAIL_UPLOAD_CODE` | — | Optional access gate (HMAC-verified) |
| `SPECTRAIL_ADMIN_SECRET` | — | Admin API key for management endpoints |
| `SPECTRAIL_OWNERSHIP_HMAC_SECRET` | — | HMAC secret for job ownership tokens |
| `SPECTRAIL_MAX_CONCURRENT_JOBS` | `10` | Concurrent pipeline slots |
| `SPECTRAIL_JOB_TTL_SECONDS` | `86400` | Job TTL before cleanup |
| `SPECTRAIL_CLEANUP_INTERVAL_SECONDS` | `3600` | Background cleanup sweep interval |
| `SPECTRAIL_UPLOAD_RATE_LIMIT` | `10` | Max upload requests per window per client IP |
| `SPECTRAIL_UPLOAD_RATE_WINDOW` | `60` | Rate-limit window in seconds |
| `SPECTRAIL_REQUEST_TIMEOUT` | `300` | Request timeout in seconds |
| `SPECTRAIL_MAX_INVESTIGATIONS` | `2` | Ceiling for agentic investigation iterations |
| `SPECTRAIL_DEFAULT_INVESTIGATIONS` | `2` | Default investigation iterations when not specified |

See [`.env.example`](.env.example) for the full list with descriptions.

---

## Test Suite

```bash
# Backend (388 tests)
python -m pytest backend/tests

# Frontend (61 tests)
cd frontend && npm run test

# TypeScript compilation
cd frontend && npx tsc --noEmit

# Frontend lint
cd frontend && npx oxlint src

# Docker sandbox tests (requires running Docker daemon)
python -m pytest backend/tests/test_docker_sandbox.py

# Upload integration tests (requires running Docker daemon)
python -m pytest backend/tests/test_upload_integration.py
```

Verified results:
- Backend: **388 passed**, 0 failed
- Docker sandbox: **17 passed**, 0 failed
- Upload integration: **7 passed**, 0 failed
- Frontend: **61 passed**, 0 failed
- TypeScript: clean
- Oxlint: 0 errors, 0 warnings

Docker-dependent tests (`test_docker_sandbox.py`, `test_live_http_upload_docker_execution_end_to_end`) are skipped when no Docker daemon is running.

---

## Security Model

### Archive Ingestion
- Max 5 MB compressed / 15 MB uncompressed / 300 files / 256 KB per file / 10 directory levels
- Path traversal (`../`) rejected; absolute paths rejected
- Symlinks, FIFOs, device nodes rejected
- Extension allowlist enforced (`.py`, `.md`, `.txt`, `.toml`, `.cfg`, `.ini`, `.json`)
- Duplicate case-collision paths detected and rejected

### Sandboxed Execution
- Docker: `--network none`, `--read-only`, `--cap-drop ALL`, `--security-opt no-new-privileges`, non-root user (UID 10001), 15 s wall-clock timeout, memory/CPU/PID limits
- Source mounted read-only (`/src:ro`); ephemeral writable mounts on tmpfs (`/work`, `/tmp`, `/out`)
- No Docker socket mounted; no host secrets reach the container environment
- `trusted_only` mode: host subprocess execution restricted to pre-validated bundled examples (tree-hash allowlist)
- `disabled` mode: all test-dependent requirements reported `Unverified`

### Evidence Validation
- All model-proposed evidence links are validated against verbatim AST assertion text — fabricated quotes are rejected as `QUOTE_NOT_IN_ASSERTION`
- The LLM cannot reference arbitrary filesystem paths, shell commands, or executable instructions
- Stack traces, file paths outside repository root, and API keys are never surfaced in API responses

### Secret Hygiene
- `GEMINI_API_KEY` and `GROQ_API_KEY` are loaded from the environment and never returned via API, never rendered in the frontend, never saved to disk in traces or reports, and excluded from version control via `.gitignore`
- Trace events automatically redact sensitive authorization headers, bearer tokens, and configured secrets

---

## Pipeline Observability

Every job emits a structured execution trace (`data/jobs/<id>/trace.jsonl`) with timestamped events for each pipeline stage. The frontend **Trace Viewer** renders the full event log including:

- Stage entry/exit timestamps
- Evidence found/rejected events
- LLM call metadata (tokens used, latency, cache hit/miss)
- Investigation loop requests and their outcomes
- Final status computation reasoning

AI usage metrics (`live_calls`, `cache_hits`, `tokens_in`, `tokens_out`, `extraction_source`, `fallback_used`) are reported honestly in every report — actual provider-reported usage is recorded; token counts are never invented.

---

## Known Limitations

- **Python only** — AST indexing and sandboxed execution support Python + pytest projects. TypeScript, Go, Rust, and other languages are not implemented.
- **Static AST analysis** — assertions constructed dynamically via helper functions or custom assertion libraries that do not produce standard Python `ast.Assert` or `pytest.raises` nodes in the test function itself are not mapped as direct covering assertions; they remain `UNV_NO_COVERING_TEST`.
- **OCR accuracy** — scanned or image-only PDF requirements are processed with local Tesseract OCR; low-confidence pages produce visible warnings but may contain recognition errors. Page numbers and source references are preserved where extractable.
- **Local storage** — jobs are stored on local disk. On ephemeral PaaS containers (Render, Railway) state resets on redeploy. Job TTL and cleanup are configurable.
- **Single-process** — one FastAPI process handles all jobs. High-concurrency deployments should place a load balancer in front.
- **Docker availability** — sandboxed test execution requires a running Docker daemon and the `spectrail-runner` image. Without Docker, `trusted_only` mode is used for bundled examples only; arbitrary uploaded code is not executed.
- **LLM dependency** — requirements extraction and investigation for custom uploads use Google Gemini and Groq APIs. If credentials are unavailable, invalid, or the daily budget is exhausted, the pipeline falls back to a deterministic parser and reports requirements as `Unverified` where LLM-derived evidence is needed. No mock responses are substituted in production.
- **No persistent cross-redeploy storage** — on container-based PaaS providers with ephemeral disks, job state and reports reset upon redeployment.

See [`docs/LIMITATIONS.md`](docs/LIMITATIONS.md) for the complete list.

---

## Tech Stack

| Layer | Technology |
|---|---|
| Backend API | FastAPI + Uvicorn |
| Pipeline orchestration | LangGraph |
| LLM inference | Google Gemini (`gemini-3.5-flash`) + Groq (`openai/gpt-oss-120b`) |
| AST analysis | Python `ast` stdlib |
| Candidate retrieval | rank-bm25 + AST structural links |
| PDF ingestion | PyMuPDF (native text), Tesseract OCR (scanned pages) |
| Test execution | pytest in Docker (`--network none`) |
| Schemas | Pydantic v2 |
| Frontend | React 18 + TypeScript + Vite |
| Frontend styling | Tailwind CSS |
| Frontend tests | Vitest + Testing Library |
| Backend tests | pytest |

---

## Documentation

Deeper technical reference is available in `docs/`:

| Document | Description |
|---|---|
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | System design, LangGraph state machine, and security boundaries |
| [`docs/EVALUATION.md`](docs/EVALUATION.md) | Benchmark harness, golden dataset (G01–G08), and metric definitions |
| [`docs/LIMITATIONS.md`](docs/LIMITATIONS.md) | Known limitations, edge cases, and residual risks |
| [`docs/LLM_NOTES.md`](docs/LLM_NOTES.md) | Multi-provider LLM API configuration (Gemini + Groq), cost model, and smoke test guide |
| [`docs/DEMO_WALKTHROUGH.md`](docs/DEMO_WALKTHROUGH.md) | Step-by-step demonstration walkthrough |

---

## Contributing

1. Fork the repository and create a feature branch.
2. Run `python -m pytest backend/tests` (backend) and `cd frontend && npm run test` (frontend) — all tests must pass.
3. Run `cd frontend && npx tsc --noEmit` (TypeScript) and `cd frontend && npx oxlint src` (lint) — both must be clean.
4. Open a pull request with a clear description of the change and any new tests.

---

## Licence

Distributed under the [MIT Licence](LICENSE).
