# SpecTrail — Evidence-Seeking Requirements Verification Platform

[![Python Tests](https://img.shields.io/badge/backend%20tests-285%20passed-brightgreen)](https://github.com/cressica18/Spectrail)
[![Frontend Tests](https://img.shields.io/badge/frontend%20tests-61%20passed-blue)](https://github.com/cressica18/Spectrail)
[![Benchmark Accuracy](https://img.shields.io/badge/benchmark%20accuracy-100%25-green)](https://github.com/cressica18/Spectrail)
[![False Verified](https://img.shields.io/badge/false%20verified-0%20(0.00%25)-brightgreen)](https://github.com/cressica18/Spectrail)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

> **Nebius × NVIDIA Global AI Hackathon Entry**  
> SpecTrail deterministically verifies written software requirements against source code and test executions. It reports **Verified**, **Failed**, or **Unverified** based on verified AST assertions and test runner proof — never on model claims or hallucinations.
>
> **Execution Security Model**: In the public hosted demo (`SPECTRAIL_DEPLOYMENT_PROFILE=hosted_demo`), **uploaded code is analyzed statically only and never executed** (`analysis_only: true`). Sandboxed test execution is strictly restricted to the pre-bundled, trusted `orders_api` demonstration repository. Self-hosted single-tenant environments can enable Option C isolated container runners.

---

## 1. What SpecTrail Does (and Does Not Do)

### What SpecTrail Does
- **Links Specifications to Code**: Maps textual requirements to specific AST functions, classes, and assertion statements.
- **Validates Test Proof**: Requires that covering tests actually contain assertions directly proving the acceptance condition.
- **Executes Isolated Tests**: Runs tests inside a secure Docker container (`--network none`, `--read-only`, non-root user).
- **Enforces Deterministic Status Rules**:
  - **Verified**: Validated assertion evidence in source code + passing test execution.
  - **Failed**: Real test assertion failure at the linked assertion line range.
  - **Unverified**: Missing tests, ambiguous clauses, test errors, or partial condition coverage.
- **Bounded Agentic Investigation**: Uses a LangGraph-coordinated bounded loop to request targeted BM25 searches and symbol lookups for unresolved conditions.

### What SpecTrail Does Not Do
- **Does Not Hallucinate Statuses**: The LLM *never* sets or overrides a verification status. Final statuses are computed purely by deterministic Python code.
- **Does Not Trust Unvalidated Model Claims**: If the model proposes an evidence link with an assertion quote not found in the codebase, the claim is rejected as `QUOTE_NOT_IN_ASSERTION`.
- **Does Not Run Arbitrary Shell Commands**: The test execution command is strictly fixed to pytest; the model cannot provide command-line strings.
- **Does Not Allow Network Access from Repositories**: Sandbox execution enforces `--network none`.

---

## 2. System Architecture & LangGraph Pipeline

SpecTrail coordinates execution via a state-machine pipeline implemented in **LangGraph**:

```
                       ┌────────────────────────────────────────┐
                       │          POST /api/jobs (ZIP)          │
                       │          POST /api/jobs/example        │
                       └───────────────────┬────────────────────┘
                                           │
                                           ▼
                                 ┌──────────────────┐
                                 │      ingest      │
                                 └─────────┬────────┘
                                           │
                                           ▼
                                 ┌──────────────────┐
                                 │    index_repo    │
                                 └────┬────────┬────┘
                                      │        │
               ┌──────────────────────┘        └──────────────────────┐
               ▼                                                      ▼
     ┌──────────────────┐                                   ┌──────────────────┐
     │    run_tests     │ (Docker sandbox)                  │ extract_reqs     │ (Nemotron)
     └─────────┬────────┘                                   └─────────┬────────┘
               │                                                      │
               └──────────────────────┬───────────────────────────────┘
                                      ▼
                           ┌─────────────────────┐
                           │ retrieve_candidates │ (BM25 + AST)
                           └──────────┬──────────┘
                                      │
                                      ▼
                           ┌─────────────────────┐
                           │    link_evidence    │
                           └──────────┬──────────┘
                                      │
                                      ▼
                           ┌─────────────────────┐
                           │  validate_evidence  │ (Quote check)
                           └──────────┬──────────┘
                                      │
                                      ▼
                           ┌─────────────────────┐
                           │ assess_sufficiency  │
                           └──────────┬──────────┘
                                      │
                 ┌────────────────────┴────────────────────┐
                 │                                         │
                 │ (Unresolved & budget remains)           │ (Sufficient or budget hit)
                 ▼                                         ▼
     ┌───────────────────────┐                  ┌─────────────────────┐
     │      investigate      │ (LLM loop)       │   compute_status    │ (Rule engine)
     └───────────┬───────────┘                  └──────────┬──────────┘
                 │                                         │
                 └──────────────────► validate_evidence    ▼
                                                ┌─────────────────────┐
                                                │    build_report     │
                                                └─────────────────────┘
```

> **LLM call sites:** `extract_reqs (Nemotron)` fires for **custom spec uploads** only — the bundled `orders_api` example ships with pre-extracted requirements and skips this node. `investigate (LLM loop)` fires only when conditions remain unresolved after initial linking. Evidence linking is deterministic BM25. Final statuses are computed by a rule engine, **never** by the model.

---

## 3. Exact Use of Nebius Token Factory & NVIDIA Nemotron

SpecTrail integrates with Nebius Token Factory using standard OpenAI-compatible API endpoints:
- **Base URL**: `https://api.tokenfactory.nebius.com/v1/`
- **Model ID**: `nvidia/NVIDIA-Nemotron-3-Nano-30B-A3B`
- **License**: Released under the [NVIDIA Open Model License Agreement](https://developer.download.nvidia.com/licenses/nvidia-open-model-license-agreement-june-2024.pdf).
- **Nebius Token Factory Pricing**: $0.06 per 1M input tokens, $0.24 per 1M output tokens. A typical verification run consumes ~3,000–5,000 input tokens and ~1,000 output tokens ($0.0004–$0.0006 per run).
- **Roles in SpecTrail** (exactly two bounded LLM call sites):
  1. **Requirement Extraction (`extract_requirements`)**: Transforms natural language requirements into structured acceptance conditions (`Condition(id, description, source_phrase)`). **Triggered for custom spec uploads only.** The bundled `orders_api` example ships with pre-extracted requirements and skips this call.
  2. **Investigation Proposals (`investigate`)**: When conditions remain unresolved after initial BM25 retrieval, proposes focused search queries or symbol lookups from a strict allowlist of 4 backend-owned action types. Max 2 iterations, max 5 requests per iteration — enforced in backend code, not merely described in prompts.
- **Fail-Safe Design**: If credentials are unset or the LLM call fails, the pipeline falls back to deterministic markdown requirement parsing and reports `UNV_PIPELINE_ERROR` without halting.
- **Deterministic Semantics**: The model never decides or influences verification statuses (`Verified`, `Failed`, `Unverified`). Final statuses are computed strictly by deterministic Python AST assertion matching and test runner outcomes.
- **Intentional Defect in Bundled Example (`orders_api`)**: In `examples/orders_api/app.py`, the order shipment route intentionally omits the payment verification check, allowing unpaid orders to ship. The covering test `test_ship_unpaid_order_fails` asserts `response.status_code == 400`, but gets `200`. SpecTrail correctly and deterministically marks **REQ-002 as `Failed`** with verifiable AST assertion proof, demonstrating that SpecTrail reliably catches real implementation defects.
- **Verified in Smoke Test**: `scripts/check_nebius.py` confirmed auth, model discovery (29 models), and a 50-token completion at 3.93s latency. See `docs/NEBIUS_NOTES.md`.

---

## 4. Quickstart: Installation & Local Setup

### Prerequisites
- Python 3.11+ or 3.12+ (or 3.14)
- Node.js 18+ and npm
- Docker (optional, for sandboxed test runner; fallback to `trusted_only` is automatic)

### 1. Clone & Set Up Python Virtual Environment
```bash
git clone https://github.com/cressica18/Spectrail.git
cd Spectrail

python3 -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.txt
```

### 2. Set Up Frontend
```bash
cd frontend
npm install
npm run build
cd ..
```

### 3. Configure Environment
```bash
cp .env.example .env
# Edit .env with your Nebius Token Factory API key (optional for local mock testing)
```

---

## 5. Running the Application

### Option A: Unified Full-Stack Server (Production Mode)
FastAPI serves both the API endpoints (`/api/...`) and the built frontend static bundle (`/`):
```bash
.venv/bin/uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```
Open [http://localhost:8000](http://localhost:8000) in your browser.

### Option B: Local Development Mode (Vite Hot-Reloading)
Run backend and frontend independently:
```bash
# Terminal 1: Backend
.venv/bin/uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --reload

# Terminal 2: Frontend (Vite with proxy to port 8000)
cd frontend
npm run dev
```
Open [http://localhost:5173](http://localhost:5173) in your browser.

---

## 6. Running Tests & Benchmarks

### 1. Backend Pytest Suite (285 Tests)
```bash
# Uses pytest.ini testpaths = backend/tests (avoids scanning job data/)
.venv/bin/python -m pytest -q
```

### 2. Frontend Vitest Suite (61 Tests across 9 Files)
```bash
cd frontend
npm run test
npm run lint
npm run build
cd ..
```

### 3. Golden Evaluation Benchmark (Mock Mode)
Runs the complete 8-case golden evaluation dataset without incurring live API tokens:
```bash
.venv/bin/python -m eval.run --mode mock --case all
```

### 4. Bounded Nebius API Smoke Test (Owner Only)
A bounded, 2-request test verifying authentication, model discovery, and 50-token response against live Nebius Token Factory:
```bash
.venv/bin/python scripts/check_nebius.py
```
*Note: To run the end-to-end live smoke test verifying live AI usage telemetry, execute `python scripts/smoke_live.py --confirm-live` (requires `NEBIUS_API_KEY`).*

---

## 7. Evaluation Results (Golden Benchmark)

Measured against the 8 golden benchmark cases (G01–G08, 36 requirements, 45 acceptance conditions):

| Metric | Measured Baseline | Target |
|---|---|---|
| **Total Requirements** | **36** | 36 |
| **Micro Accuracy** | **100.00%** (36/36) | ≥ 90.0% |
| **Macro Accuracy** | **100.00%** | ≥ 90.0% |
| **False-Verified Count** | **0** (Rate: 0.00%) | **0** (Safety-critical) |
| **False-Failed Count** | **0** (Rate: 0.00%) | **0** (Safety-critical) |
| **Retrieval Recall@5** | **0.9330** | High recall |
| **Retrieval Recall@8** | **0.9821** | High recall |
| **Evidence Linking F1** | **0.9886** | High precision |

> **Evaluation Honesty Note**: The 100% accuracy score reflects evaluation against the deterministic test fixture harness in mock mode, validating the pipeline's AST matching, quote verification, and status engine logic. It does **not** represent live model inference accuracy in open-domain requirements extraction. Live model runs are subject to LLM variance, guarded by SpecTrail's deterministic quote verification filters.

For full mathematical definitions and case breakdown, see [docs/EVALUATION.md](docs/EVALUATION.md).

---

## 8. Sandbox & Security Design

SpecTrail enforces strict multi-layered security controls:
1. **Archive Ingestion Bounds**: Max 5 MB compressed, max 15 MB uncompressed, max 300 files, max 256 KB per file, max 10 directory levels. Rejects symlinks, absolute paths, case collisions, and path traversal attempts (`..`).
2. **Execution Security Boundary**:
   - **Public Hosted Demo (`hosted_demo`)**: Analysis-only for uploaded repositories. User-submitted code and tests are strictly parsed for AST structure and never executed. Sandboxed test execution is permitted only on the bundled, trusted `orders_api` repository.
   - **Self-Hosted Docker Mode (`docker`)**: Runs tests with `--network none`, `--read-only`, `--cap-drop ALL`, `--security-opt no-new-privileges`, `--memory 512m`, `--cpus 1`, `--user 10001`.
   - **`trusted_only` Mode**: Isolates process execution for verified repositories when Docker is unavailable.
3. **Trace & Error Sanitization**: File paths outside repository root, raw exception tracebacks, API keys, and sensitive authorization tokens are redacted before surfacing to the frontend or writing to disk.
4. **Secret Hygiene**: `.env` is ignored by Git. Pre-commit secret scanning checks prevent credential leakage.

For detailed limitations and security boundaries, see [docs/LIMITATIONS.md](docs/LIMITATIONS.md).

---

## 9. Deployment Options

SpecTrail supports two deployment architectures:

### Option 1: Render Cloud Deployment (Recommended for Hackathon Demo)
Configured via `render.yaml` for containerized PaaS deployment:
- **Service Type**: Web Service (Docker runtime)
- **Recommended Plan**: Starter ($7/month, 512 MB RAM, 0.5 CPU, always-on, zero cold starts) or Free ($0/month, spins down after 15 min idle)
- **Health Check**: `/api/health`
- **Configuration**: Set `SPECTRAIL_DEPLOYMENT_PROFILE=hosted_demo`, `SPECTRAIL_EXEC_MODE=trusted_only`, and upload/admin secrets in Render Dashboard.
- **Guide**: See [deploy/README.md](deploy/README.md) for step-by-step instructions.

### Option 2: Self-Hosted Linux Virtual Machine (Option C / VPS)
For single-VM deployment behind Caddy with automatic HTTPS and systemd process management:
- Systemd service unit: [deploy/systemd/spectrail.service](deploy/systemd/spectrail.service)
- Caddy reverse-proxy: [deploy/Caddyfile](deploy/Caddyfile)
- Production environment template: [deploy/env.production.example](deploy/env.production.example)
- Architecture roadmap: [docs/FUTURE_EXECUTION_ARCHITECTURE.md](docs/FUTURE_EXECUTION_ARCHITECTURE.md)

---

## 10. Repository Structure

```
Spectrail/
├── backend/                  # FastAPI backend and core verification engine
│   ├── app/
│   │   ├── api/              # FastAPI HTTP routes (/health, /config, /jobs)
│   │   ├── graph/            # LangGraph state machine and node definitions
│   │   ├── ingest/           # Safe archive ingestion and requirements parser
│   │   ├── inspector/        # AST and code structure extractor
│   │   ├── llm/              # Nebius Token Factory client, budget, and cache
│   │   ├── retrieval/        # BM25 and structural candidate retriever
│   │   ├── sandbox/          # Docker and trusted execution runners
│   │   ├── status/           # Deterministic verification status engine
│   │   ├── trace/            # Structured trace event logger
│   │   ├── limits.py         # Resource and security limits
│   │   ├── main.py           # Application entrypoint (serves API + SPA)
│   │   ├── pipeline.py       # Pipeline orchestration
│   │   └── schemas.py        # Pydantic v2 schemas
│   └── tests/                # 252 unit, integration, and security tests
├── deploy/                   # Production deployment files
│   ├── systemd/              # systemd service unit
│   ├── Caddyfile             # Caddy reverse proxy with automatic HTTPS
│   ├── env.production.example# Production environment template
│   └── README.md             # Deployment and provisioning guide
├── docker/
│   └── runner/               # Isolated sandbox runner Dockerfile and plugin
├── docs/                     # Architecture, evaluation, and limitations
│   ├── ARCHITECTURE.md       # System design and workflow diagrams
│   ├── DEMO_SCRIPT.md        # 3-minute video demo script and walkthrough
│   ├── EVALUATION.md         # Benchmark dataset, metrics, and results
│   ├── LIMITATIONS.md        # Documented limitations and residual risks
│   ├── NEBIUS_NOTES.md       # Smoke test results and model compatibility
│   └── SpecTrail_Implementation_Plan_v2.md  # Original engineering specification
├── eval/                     # Evaluation dataset and benchmarking harness
│   ├── cases/                # G01–G08 golden cases
│   ├── metrics.py            # Retrieval, linking, and status metric formulas
│   └── run.py                # Command-line benchmark runner
├── examples/
│   └── orders_api/           # Bundled FastAPI demonstration project
├── frontend/                 # React + TypeScript + Vite UI
│   ├── src/
│   │   ├── api/              # Typed API client
│   │   ├── components/       # EvidenceDrawer, TraceViewer, UI components
│   │   ├── pages/            # LandingPage, ProgressPage, ResultsPage
│   │   ├── types/            # TypeScript schemas mirroring backend
│   │   └── utils/            # Formatting and class utilities
│   └── package.json          # Frontend build and Vitest configuration
├── scripts/
│   └── check_nebius.py       # Bounded Nebius Token Factory smoke test
└── LICENSE                   # MIT License
```

---

## 11. Tools & Services Feedback (Hackathon)

This project was built for the **Nebius × NVIDIA Global AI Hackathon** and uses the following Nebius / NVIDIA tools and services:

| Tool / Service | How SpecTrail Uses It | Status |
|---|---|---|
| **Nebius Token Factory** | OpenAI-compatible chat completions endpoint (`https://api.tokenfactory.nebius.com/v1/`) used for real LLM inference: requirement extraction (LLM call #1) and bounded investigation proposals (LLM call #2). Also queried via `GET /models` to confirm the model identifier. The bundled example skips call #1 (pre-extracted requirements) but call #2 can still fire for unresolved conditions. | Smoke-tested successfully (auth, 29 models listed, 50-token completion at 3.93s). Live inference requires `NEBIUS_API_KEY`; see `docs/NEBIUS_NOTES.md`. |
| **NVIDIA Nemotron** | `nvidia/NVIDIA-Nemotron-3-Nano-30B-A3B` — the configured `NEBIUS_MODEL_ID`. Parses requirement conditions from natural language and proposes structured retrieval actions; never sets final verification statuses. | Model ID confirmed present in Token Factory catalog. |
| **LangGraph** | Bounded agentic investigation loop (`retrieve → link → validate → assess sufficiency → investigate → repeat within limits → compute status → report`). Max 2 iterations, 5 requests per iteration, all backend-validated and deduplicated. | Implemented and unit-tested (`backend/tests/test_graph_p9.py`). |
| **Docker** | Sandboxed pytest execution (`--network none`, `--read-only`, non-root user) for isolated test runs. | Available locally; `trusted_only` fallback when Docker is unavailable. |
| **rank-bm25** | Lexical candidate retrieval over the AST index (tests and symbols), combined with structural test→symbol links. | Implemented and tested. |
| **React + TypeScript + Vite** | Frontend dashboard, evidence drawer, trace viewer, and results page served by the FastAPI backend. | Implemented; build, lint, and 61 tests pass. |

**Honest notes on model usage:**
- The LLM never sets or overrides a verification status. Final `Verified` / `Failed` / `Unverified` statuses are computed by a deterministic Python status engine from validated AST assertion quotes and real test outcomes.
- If Nebius credentials are unset or the LLM call fails, the pipeline cleanly falls back to deterministic requirement parsing and reports `Unverified` rather than hallucinating proof.
- Mock benchmark accuracy (36/36, zero false-verified) measures the deterministic fixture and test harness — it is **not** evidence of perfect real-world AI model performance.
- A live-model demonstration requires explicit `NEBIUS_API_KEY` / `NEBIUS_MODEL_ID` configuration and is opt-in; no live calls are made during `mock` evaluation.

---

## 12. Licence

Distributed under the MIT Licence. See `LICENSE` for more information.
