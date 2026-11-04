# SpecTrail

[![Backend Tests](https://img.shields.io/badge/backend%20tests-292%20passed-brightgreen)](https://github.com/cressica18/Spectrail)
[![Frontend Tests](https://img.shields.io/badge/frontend%20tests-61%20passed-blue)](https://github.com/cressica18/Spectrail)
[![Python](https://img.shields.io/badge/python-3.12-blue)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

**AI-assisted software requirements verification.** SpecTrail connects written specifications to source-code AST elements and isolated test-runner outcomes — without ever letting the LLM decide the final verdict.

---

## What SpecTrail Does

Given a **requirements document** (Markdown / plain text / PDF) and a **Python source repository** (ZIP), SpecTrail:

1. **Parses requirements** — extracts structured `Requirement` objects with typed acceptance conditions.
2. **Indexes source code** — builds an AST index of functions, classes, tests, and assertion statements.
3. **Retrieves candidates** — runs BM25 hybrid retrieval to surface relevant tests and symbols for each condition.
4. **Links evidence** — validates every proposed code link against verbatim assertion text in the AST index.
5. **Executes tests** — runs `pytest` inside a locked-down Docker sandbox (`--network none`, `--read-only`, non-root).
6. **Investigates gaps** — if conditions remain unresolved, a bounded LangGraph loop has the LLM propose targeted BM25 searches and symbol lookups (max 2 iterations, 5 requests each).
7. **Computes statuses** — a deterministic rule engine sets `Verified`, `Failed`, or `Unverified` from AST proof and real test outcomes. The LLM never sets or overrides a status.
8. **Produces a report** — structured JSON report with per-requirement verdicts, evidence citations, test durations, and investigation telemetry.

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
  ├── extract_requirements (Nemotron LLM) ──(error/join)──┐    │
  │                                                        ▼    │
  └── run_tests (Docker sandbox) ──────────────── (join) ──►    │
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
- `investigate` — fires only when conditions remain unresolved after initial linking.

---

## Repository Structure

```
Spectrail/
├── backend/
│   ├── app/
│   │   ├── api/          # FastAPI HTTP routes (/health, /config, /jobs)
│   │   ├── graph/        # LangGraph state machine and node definitions
│   │   ├── ingest/       # Secure archive ingestion, requirements parser
│   │   ├── inspector/    # AST index builder (functions, classes, tests, asserts)
│   │   ├── llm/          # LLM client, budget, cache, prompts
│   │   ├── retrieval/    # BM25 hybrid retriever and evidence linker
│   │   ├── sandbox/      # Docker and trusted execution runners
│   │   ├── status/       # Deterministic verification status engine
│   │   ├── trace/        # Structured trace event logger
│   │   ├── limits.py     # Resource and security limits
│   │   ├── main.py       # Application entry point (API + SPA)
│   │   ├── pipeline.py   # Pipeline orchestration
│   │   └── schemas.py    # Pydantic v2 schemas
│   └── tests/            # 292 unit, integration, and security tests
├── docker/
│   └── runner/           # Isolated sandbox Dockerfile and entrypoint
├── docs/
│   ├── ARCHITECTURE.md   # Detailed system design
│   ├── EVALUATION.md     # Benchmark harness and golden dataset (G01–G08)
│   ├── LIMITATIONS.md    # Known limitations and security boundaries
│   └── LLM_NOTES.md      # Model configuration and API notes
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
│       ├── pages/        # LandingPage, ProgressPage, ResultsPage
│       └── types/        # TypeScript schemas mirroring backend
├── scripts/              # Developer utilities
├── deploy/               # Self-hosted deployment files (systemd, Caddy, Docker Compose)
├── docker-compose.yml    # Full-stack local Docker Compose
├── pytest.ini
└── .env.example          # Environment variable template
```

---

## Quick Start (Local)

### Prerequisites

- Python 3.12+
- Node.js 18+
- Docker Desktop (for sandboxed test execution; optional but recommended)
- A Nebius Token Factory API key (for LLM calls; the bundled example works without one)

### 1. Clone and configure

```bash
git clone https://github.com/cressica18/Spectrail.git
cd Spectrail
cp .env.example .env
# Edit .env and set NEBIUS_API_KEY and NEBIUS_MODEL_ID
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

Or without Docker (uses trusted-only sandbox for the bundled example):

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
   - **REQ-005** — Unverified (no covering test for pagination behaviour)
   - **REQ-006** — Unverified (non-testable: "user-friendly error messages")

---

## Custom Requirements Verification

To verify your own project:

1. Prepare a **requirements document** (`.md`, `.txt`, or `.pdf`). Each requirement should start with a heading (`## REQ-NNN`) and list acceptance conditions as bullet points.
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

## Test Suite

```bash
# Backend (292 tests)
venv/bin/pytest

# Frontend (61 tests)
cd frontend && npm test

# Evaluation benchmark (deterministic, no LLM calls)
venv/bin/python eval/run.py --mock
```

The evaluation benchmark (`eval/run.py`) runs against 8 golden cases spanning 36 requirements. In `--mock` mode all LLM calls are replaced with fixture responses — no API key is required and results are fully reproducible.

---

## Environment Variables

| Variable | Default | Description |
|---|---|---|
| `NEBIUS_API_KEY` | — | Required for LLM extraction and investigation |
| `NEBIUS_MODEL_ID` | — | Model identifier (e.g. `nvidia/NVIDIA-Nemotron-3-Nano-30B-A3B`) |
| `NEBIUS_BASE_URL` | `https://api.tokenfactory.nebius.com/v1/` | OpenAI-compatible endpoint |
| `SPECTRAIL_EXEC_MODE` | `trusted_only` | `docker` / `trusted_only` / `disabled` |
| `SPECTRAIL_DEPLOYMENT_PROFILE` | `local` | `local` / `self_hosted` / `hosted_demo` |
| `SPECTRAIL_DATA_DIR` | `data/jobs` | Job artefact storage directory |
| `SPECTRAIL_DAILY_TOKENS_CAP` | `200000` | Daily LLM token budget cap |
| `SPECTRAIL_UPLOAD_CODE` | — | Optional access gate (HMAC-verified) |
| `SPECTRAIL_ADMIN_KEY` | — | Admin API key for management endpoints |
| `SPECTRAIL_MAX_CONCURRENT_JOBS` | `3` | Concurrent pipeline slots |
| `SPECTRAIL_JOB_TTL_SECONDS` | `3600` | Job TTL before cleanup |

See [`.env.example`](.env.example) for the full list with descriptions.

---

## Security Model

### Archive Ingestion
- Max 5 MB compressed / 15 MB uncompressed / 300 files / 256 KB per file
- Path traversal (`../`) rejected; absolute paths rejected
- Symlinks, FIFOs, device nodes rejected
- Extension allowlist enforced (`.py`, `.md`, `.txt`, `.toml`, `.cfg`, `.ini`, `.json`)
- Duplicate case-collision paths detected and rejected

### Sandboxed Execution
- Docker: `--network none`, `--read-only`, `--cap-drop ALL`, `--security-opt no-new-privileges`, non-root user, 15 s wall-clock timeout
- `trusted_only` mode: host subprocess execution restricted to the pre-validated bundled example (tree-hash allowlist)
- `disabled` mode: all test-dependent requirements reported `Unverified`

### Evidence Validation
- All model-proposed evidence links are validated against verbatim AST assertion text — fabricated quotes are rejected as `QUOTE_NOT_IN_ASSERTION`
- The LLM cannot reference arbitrary filesystem paths, shell commands, or executable instructions
- Stack traces, file paths outside repository root, and API keys are never surfaced in API responses

---

## Pipeline Observability

Every job emits a structured execution trace (`data/jobs/<id>/trace.jsonl`) with timestamped events for each pipeline stage. The frontend **Trace Viewer** renders the full event log including:

- Stage entry/exit timestamps
- Evidence found/rejected events
- LLM call metadata (tokens used, latency, cache hit/miss)
- Investigation loop requests and their outcomes
- Final status computation reasoning

---

## Known Limitations

- **Python only** — AST indexing and sandboxed execution support Python + pytest projects. TypeScript, Go, and Rust are not implemented.
- **Dynamic assertions** — Custom assertion helpers that do not emit `ast.Assert` or `pytest.raises` nodes are not mapped.
- **No persistent storage** — Jobs are stored on local disk. On ephemeral PaaS containers (Render, Railway) state resets on redeploy.
- **Single-process** — One FastAPI process handles all jobs. High-concurrency deployments should place a load balancer in front.

See [`docs/LIMITATIONS.md`](docs/LIMITATIONS.md) for the complete list.

---

## Tech Stack

| Layer | Technology |
|---|---|
| Backend API | FastAPI + Uvicorn |
| Pipeline orchestration | LangGraph |
| LLM inference | Nebius Token Factory / NVIDIA Nemotron (OpenAI-compatible) |
| AST analysis | Python `ast` stdlib |
| Candidate retrieval | rank-bm25 |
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
| [`docs/LLM_NOTES.md`](docs/LLM_NOTES.md) | LLM API configuration, cost model, and smoke test guide |
| [`docs/DEMO_WALKTHROUGH.md`](docs/DEMO_WALKTHROUGH.md) | Step-by-step demonstration walkthrough |

---

## Contributing

1. Fork the repository and create a feature branch.
2. Run `venv/bin/pytest` (backend) and `cd frontend && npm test` (frontend) — all tests must pass.
3. Run `npm run lint` in `frontend/` — no linting errors.
4. Open a pull request with a clear description of the change and any new tests.

---

## Licence

Distributed under the [MIT Licence](LICENSE).
