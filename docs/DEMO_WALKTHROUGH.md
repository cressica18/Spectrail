# SpecTrail — Demo Walkthrough

A step-by-step walkthrough of SpecTrail for screen recordings, portfolio demos, and local evaluation.

---

## Pre-flight Checklist

- [ ] Backend running: `uvicorn backend.app.main:app --host 127.0.0.1 --port 8000`
- [ ] Frontend running: `cd frontend && npm run dev` (or served from `localhost:8000` in full-stack mode)
- [ ] `NEBIUS_API_KEY` and `NEBIUS_MODEL_ID` set in environment (optional — bundled example skips LLM extraction)
- [ ] Docker Desktop running (optional — required only for sandboxed test execution)

---

## 1. Landing Page

Open [http://localhost:5173](http://localhost:5173) (or `localhost:8000` in full-stack mode).

The landing page shows:
- **Architecture overview** — the 8-stage LangGraph pipeline diagram
- **Bundled example launcher** — runs `orders_api` without requiring a requirements upload
- **Evidence Flow Visualization** — animated trace of the pipeline stages
- **Custom upload zones** — drag-and-drop for requirements document and repository ZIP

---

## 2. Running the Bundled Example

1. Click **"Run Bundled Example"**.
2. Watch the **ProgressPage** — each LangGraph stage is streamed live:
   - `ingest` → `index_repo` → `extract_requirements` (skipped; pre-extracted) → `run_tests` → `retrieve_candidates` → `link_evidence` → `validate_evidence` → `assess_sufficiency` → `compute_status` → `build_report`
3. After ~10–30 seconds (depending on Docker availability), the **ResultsPage** loads.

---

## 3. Results Page Walkthrough

### Summary header
- **Overall verdict**: Deterministic aggregate status across all requirements
- **Metric cards**: Verified / Failed / Unverified counts with progress bars

### Requirements table
| Requirement | Expected status | Why |
|---|---|---|
| REQ-001 — Order Creation | **Verified** | `test_create_order` passes with HTTP 201 and `order_id` in response |
| REQ-002 — Payment Enforcement | **Failed** | `test_ship_unpaid_order_fails` asserts HTTP 400 but receives 200 — intentional bug |
| REQ-003 — Total Calculation | **Verified** | `test_order_total` passes |
| REQ-004 — Inventory Check | **Verified** | `test_inventory_check_on_create` passes |
| REQ-005 — Audit Logging | **Unverified** | No test covers audit log assertion (`UNV_NO_COVERING_TEST`) |
| REQ-006 — User-Friendly Errors | **Unverified** | Non-testable qualitative clause (`UNV_NOT_TESTABLE`) |

### Evidence drawer
Click any row to open the **Evidence Drawer** which shows:
- Linked source symbols (function name, file, line range)
- Linked test functions
- Covering assertion quote (verbatim text from AST)
- Validation result for each evidence item

### AI usage strip
Shows live LLM call metadata: model ID, tokens consumed, cache hits, and fallback state.

### Trace viewer
Expandable execution trace with timestamped events for every pipeline stage.

### JSON export
Click **"Download JSON Report"** to get the full structured report.

---

## 4. Custom Repository Verification

1. Navigate back to the landing page.
2. Upload a **requirements document** (Markdown, text, or PDF) in the requirements slot.
3. Upload a **repository ZIP** in the repository slot.
4. Click **Submit**.
5. The pipeline runs:
   - `extract_requirements` calls the LLM to parse your requirements document.
   - `run_tests` executes your test suite (Docker or trusted-only, depending on deployment mode).
   - Evidence is linked and statuses computed deterministically.

---

## 5. Key Points to Highlight

1. **No status hallucination** — The LLM never sets `Verified`, `Failed`, or `Unverified`. Final statuses are computed by a deterministic Python rule engine from AST evidence and test outcomes.

2. **Honest `Unverified`** — When tests are missing, ambiguous clauses are detected, or evidence is insufficient, SpecTrail reports `Unverified` instead of guessing.

3. **Evidence validation** — Every model-proposed code link is checked against verbatim assertion text in the AST index. Fabricated quotes are rejected as `QUOTE_NOT_IN_ASSERTION`.

4. **Trace observability** — Every pipeline decision is logged to `trace.jsonl` with timestamps, token usage, and investigation telemetry.

5. **Sandbox security** — Docker test execution uses `--network none`, `--read-only`, non-root user, and a 15-second wall-clock timeout.
