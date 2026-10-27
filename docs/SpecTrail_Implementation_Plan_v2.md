# SpecTrail Implementation Plan v2: Evidence-Seeking Agentic Architecture

*Revision of `SpecTrail_Implementation_Plan.md` (v1). Written Mon Oct 19, 2026. Planning only: no code, packages, credentials or API calls were created or made.*

**Central value proposition (unchanged in spirit, sharpened):**
> An evidence-seeking, evaluation-driven requirements verification agent that traces natural-language specifications to source code and tests, runs isolated checks, and reports what is verified, failed, or still unknown.

---

## 0. What was and was not verified for this document

| Item | State |
|---|---|
| Your workspace and Git status | **Not inspected.** The planner cannot see your Antigravity workspace. Phase 0 makes the coding agent do this read-only audit first, and every later phase tolerates "something already exists". |
| v1 plan | Read in full (it is in this conversation). v2 is saved as a **new file** so v1 stays diffable. Your local copy of v1 was not touched. |
| Phase 0/1 from v1 (secure setup, Nebius check) | **Unknown whether done.** v2 assumes not started. If done, skip those cards but still re-run their verification commands. |
| Nebius API | **Not called.** No model ID, price, JSON-mode behaviour or tool-calling behaviour is assumed to work. |
| Nebius embeddings (public docs, third-party) | Token Factory appears to expose an OpenAI-style embeddings endpoint. Listed models include `Qwen/Qwen3-Embedding-8B` (4096-dim; a `dimensions` parameter is mentioned in third-party docs) and `BAAI/bge-*`. **None are NVIDIA models.** Availability on *your* account is unverified. |
| Nemotron chat model | `nvidia/nemotron-3-super-120b-a12b` was the example ID in v1. Still **unverified until `GET /models` returns it** on your account. |
| Dates | Today is **Mon Oct 19**. Deadline **Oct 30, 10:00 AM PDT = 10:30 PM IST**. Plan to submit **Thu Oct 29**. Re-confirm the time on Devpost. |

---

## 1. Change summary (v1 to v2) and why

| # | Change | Why |
|---|---|---|
| 1 | **LangGraph adopted**, with explicit typed state, conditional routing, a bounded investigation loop, parallel branch, and streamed progress. Node functions stay framework-independent. | The loop needs real control flow. v1 deferred it as optional. The "visible investigation loop" is now a core, measurable feature. |
| 2 | Evidence is now tied to **individual acceptance conditions** (`REQ-002.C1`), not whole requirements. | Enables partial coverage, per-condition status and meaningful retrieval metrics. |
| 3 | **Retrieval is a designed subsystem**: AST index, BM25, structural test-to-symbol links, optional embeddings behind an interface. | Avoids sending whole repos; makes retrieval measurable. |
| 4 | **Runner uses a pytest plugin that emits per-test JSON** (exception type, failing line) instead of relying on JUnit XML alone. | `Failed` now requires an *assertion failure at the linked assertion*. JUnit alone cannot tell AssertionError from TypeError from ImportError. |
| 5 | **Status semantics tightened**: failing line must match the linked assertion; conflicting evidence becomes Unverified; non-assertion failures never imply Failed. | Matches your section 7 rules; conservative (prefers false Unverified over false Failed). |
| 6 | **Evaluation harness is a core phase** with a golden dataset (7 cases, about 32 requirements), baseline vs agentic comparison, mock CI and explicit live runs. | Makes the contribution measurable and defensible. |
| 7 | **Execution modes** (`docker` / `trusted_only` / `disabled`) formalised, so the honest fallback is a config value, not a code fork. | Keeps v1's honest fallback without silently downgrading security. |
| 8 | **Agent protocol, approval gates and per-phase cards** added. | You will mostly be directing AI coding agents. |
| 9 | **Timeline reworked** around your priority order, with dated checkpoints and a cut order. | Deadline pressure; AI-generated code won't always work first time. |
| 10 | **Retained from v1:** orders_api demo repo and its known outcomes, security constraints, no-database MVP, VM + Docker hosting, status vocabulary, no native tool calling, MIT licence. | Still sound. |
| 11 | **Dropped or deferred:** FAISS (not needed at this scale), LangSmith (privacy and time), LangGraph checkpointer/resume API, database. | See section 2. |

---

## 2. Technology stack: what each piece contributes

### Required for the MVP

| Dependency | Contribution | Concerns / notes |
|---|---|---|
| React, TypeScript, Vite | UI | Known to you. Vite build output is served by FastAPI (one deployable). |
| Tailwind CSS | Fast, consistent styling | v3 and v4 configure differently (v4 uses a Vite plugin). Agent must read current docs before installing. |
| Python 3.11+ (3.12 in the sandbox image) | Backend, AST | Check local version in Phase 0. |
| FastAPI, uvicorn, Pydantic v2, python-multipart, python-dotenv | API, schemas, uploads, env loading | Standard. |
| `openai` SDK | Nebius OpenAI-compatible client (chat and optional embeddings) | Use directly. **Do not add `langchain-nebius`**: it adds a dependency layer with no benefit here. |
| **`langgraph`** | `StateGraph` with typed state, conditional edges, a bounded loop, parallel branch (index, then extract in parallel with test run), `stream(updates)` for live progress | Pulls `langchain-core`. Pin exact versions after checking Python and Pydantic compatibility. We deliberately do **not** use prebuilt agents, ToolNode or LangChain chains. |
| `rank-bm25` (or a ~40-line in-house BM25) | Lexical ranking | Tiny and pure Python. Agent may choose in-house to avoid a dependency. |
| Docker Engine (system) + a fixed runner image | Sandboxed pytest | Verified locally in Phase 4 (gate G2). |
| `pytest`, `httpx` (dev) | Tests; FastAPI TestClient | Also pinned inside the runner image. |

### Optional (build only if the core checkpoint is met)

| Dependency | Contribution | Decision rule |
|---|---|---|
| Embeddings via Nebius `/embeddings` + `numpy` cosine | Semantic recall where wording differs from code | Adopt only if the labelled retrieval set shows it fixes at least 2 labelled misses without lowering precision (Phase 8 experiment). Non-NVIDIA model: disclose in README. |
| `ruff` | Lint | Cheap quality signal. |
| `lucide-react` | Icons | Cosmetic. |
| `gitleaks` binary | Secret scan, working tree and history | **Required before G6 (public repo)**, but it is a tool, not a dependency. |

### Deferred (do not add in the MVP)

| Item | Reason |
|---|---|
| **FAISS** | At a few hundred indexed items, brute-force numpy cosine is exact and simpler. Keep a `VectorIndex` interface so FAISS could be swapped in later. |
| **LangSmith** | Sends prompts and repo snippets to a third party; needs another key; costs time. Replaced by the in-house `trace.jsonl` (below), which is also a UI feature. Optional env-gated stretch, default off. |
| LangGraph checkpointer / resume API | With the response cache, "resume" is just re-running the job cheaply. Per-node JSON snapshots give inspectability. |
| Database, Redis, Celery, vector DB server, Kubernetes, microservices | No MVP need. Jobs are directories plus JSON. |
| Docker Python SDK | `subprocess` with an argument list (never `shell=True`) is enough. |
| `sentence-transformers` / torch | Heavy install; use API embeddings if embeddings are used at all. |

### LangGraph: honest assessment
- **Features we use:** typed state, conditional edges (sufficiency router), loop with a hard cap plus `recursion_limit` as a backstop, parallel branches, streamed per-node updates driving the UI timeline.
- **Features we do not use:** checkpointer, prebuilt ReAct agent, ToolNode.
- **Value is real but modest.** The flow is mostly linear with one loop. The justification is explicit, testable control flow and a visible loop.
- **Escape hatch:** every node is a plain function `(state, ctx) -> partial_state`. If LangGraph blocks progress by **Sat Oct 24 (C1)**, replace the graph builder with a ~60-line sequential driver. Cost is under a day, and nothing else changes.
- The **baseline** (one-pass) is the **same graph with `max_investigations=0`**, not a separate code path. This makes the baseline-vs-agentic comparison clean.

---

## 3. Architecture

### Component diagram

```
 Browser (React / TS / Vite / Tailwind)
   |  POST /api/jobs (upload) | POST /api/jobs/example | GET status, report, trace
   v
 FastAPI (single process; also serves built frontend)
   |- api/        routes, limits, rate limiter, job registry
   |- ingest/     validate, safe extract, inventory
   |- inspector/  AST index: symbols, tests (+assertions), routes, docs
   |- retrieval/  BM25, structural links, (optional) embeddings, fusion
   |- llm/        Nebius client, prompts, schemas, repair, cache, budgets
   |- graph/      state.py, nodes/*, build.py  (LangGraph)
   |- sandbox/    docker runner (+ trusted_only / disabled modes)
   |- status/     deterministic status engine
   |- report/     report builder (+ partial report)
   |- trace/      trace.jsonl writer
   |
   |--> Nebius Token Factory: Nemotron chat (+ optional embeddings)   [backend only]
   |--> Docker container (--network none): spectrail-runner image      [fixed command]
 Storage: data/jobs/<id>/{upload, workspace, state/, out/, trace.jsonl, report.json}
          data/cache/<sha256>.json  (LLM responses)

 eval/  cases/ (golden), runner, metrics, results/   (CLI, not part of the web app)
```

### Execution modes (one config value: `SPECTRAIL_EXEC_MODE`)

| Mode | When | Behaviour |
|---|---|---|
| `docker` | Local dev; hosted VM with Docker | Run the fixed pytest command in a sandboxed container. |
| `trusted_only` | Hosted fallback if Docker hosting isn't feasible | Run the suite in a plain subprocess **only if** the canonical tree hash of the extracted upload equals the bundled example's hash. Any other upload: execution skipped. |
| `disabled` | Static-only | No execution. Every execution-dependent requirement is Unverified with reason code `UNV_EXECUTION_DISABLED`. |

The mode is returned by `GET /api/config` and shown as a banner in the UI. **We never claim execution-backed verification when the mode doesn't allow it.**

### End-to-end data flow
1. **Upload**: `requirements.md` + `repo.zip` (or the bundled example) → validate → safe-extract → inventory.
2. **Index**: AST pass builds evidence items (symbols, tests with their assertion statements, routes, docs).
3. **In parallel:** (a) **extract requirements** (Nemotron call 1); (b) **run tests** once in the sandbox → `results.json`.
4. **Retrieve candidates** per acceptance condition (BM25 + structural links [+ embeddings]).
5. **Link evidence** (Nemotron call 2): model proposes condition-to-evidence links with quoted assertions.
6. **Validate evidence** deterministically (IDs, kinds, quotes inside real assertion statements).
7. **Assess sufficiency** (deterministic router). If conditions remain unresolved and budget allows → **investigate** (Nemotron call 3 proposes structured evidence requests; the backend validates and fulfils them) → back to step 5 for affected requirements only.
8. **Compute status** (pure code from validated links × actual test outcomes).
9. **Build report** (plus `trace.jsonl`); a partial report is written after every node.

### Graph state (typed, small; large objects on disk or in a per-job object store, referenced by ID)

```
JobState {
  job_id, config: JobLimits, exec_mode,
  inventory_ref, index_ref,                      # on disk; state holds references only
  requirements: list[Requirement],               # conditions have ids REQ-001.C1 ...
  test_results: TestResults | None,              # from runner (plugin JSON)
  candidates: dict[cond_id, list[evidence_id]],  # ranked, bounded
  seen_evidence: set[evidence_id],
  proposed_links: list[ProposedLink],
  validated_links: list[ValidatedLink],
  rejected_claims: list[RejectedClaim],          # kept and shown in report
  unresolved: dict[cond_id, UnresolvedReason],
  iteration: int, request_log: list[EvidenceRequestRecord], seen_request_hashes: set[str],
  budget: Budget {calls, tokens_in, tokens_out, wall_start, retrieval_items},
  statuses: dict[req_id, RequirementStatus],
  errors: list[StageError], report: Report | None
}
```

### Directory layout (to be created only after approval; the agent must inspect first)

```
backend/app/{api,ingest,inspector,retrieval,llm,graph/nodes,sandbox,status,report,trace}
backend/tests/
docker/runner/{Dockerfile, entrypoint.sh, spectrail_plugin.py, requirements.lock}
eval/{cases/G01..G08, run.py, metrics.py, results/}
examples/orders_api/          # bundled demo; must equal eval/cases/G01 (test enforces)
frontend/src/
scripts/{check_nebius.py, secret_scan.sh}
docs/{ARCHITECTURE.md, EVALUATION.md, LIMITATIONS.md}
```

### API surface

| Endpoint | Purpose |
|---|---|
| `GET /api/health` | Liveness |
| `GET /api/config` | Public limits, exec mode, model ID (not the key), prompt versions |
| `POST /api/jobs` | Multipart upload (`requirements`, `repo_zip`); returns `job_id` |
| `POST /api/jobs/example` | Run the bundled orders_api example (free of upload risk) |
| `GET /api/jobs/{id}` | Stage, progress, partial report |
| `GET /api/jobs/{id}/report` | Final `report.json` |
| `GET /api/jobs/{id}/trace` | Investigation and trace events |
| `GET /api/evaluation/latest` | Static eval summary JSON (optional UI card) |

---

## 4. LangGraph workflow

### Nodes

| # | Node | Type | Reads | Writes |
|---|---|---|---|---|
| 1 | `ingest` | deterministic | upload | inventory |
| 2 | `index_repo` | deterministic | workspace | index |
| 3a | `extract_requirements` | **LLM #1** | requirements doc | requirements (+ conditions) |
| 3b | `run_tests` | sandbox | workspace, exec_mode | test_results |
| 4 | `retrieve_candidates` | deterministic | requirements, index | candidates |
| 5 | `link_evidence` | **LLM #2** | requirements, candidates | proposed_links |
| 6 | `validate_evidence` | deterministic | proposed_links, index | validated_links, rejected_claims |
| 7 | `assess_sufficiency` | deterministic router | validated_links, test_results, budget | unresolved, route |
| 8 | `investigate` | **LLM #3** + deterministic fulfilment | unresolved, seen_evidence | candidates (extended), request_log |
| 9 | `compute_status` | deterministic | validated_links, test_results | statuses |
| 10 | `build_report` | deterministic | everything | report |
| X | `finalize_partial` | deterministic | whatever exists | partial report |

### Edges
```
START -> ingest -> index_repo -> { extract_requirements , run_tests }   (parallel)
{ extract_requirements , run_tests } -> retrieve_candidates              (join)
retrieve_candidates -> link_evidence -> validate_evidence -> assess_sufficiency
assess_sufficiency --(continue)--> investigate -> link_evidence          (loop; only affected requirements)
assess_sufficiency --(done | cap | stalled | budget)--> compute_status -> build_report -> END
any node error --> finalize_partial -> END
```
Phase 7 must include a test that the join waits for **both** parallel branches (a classic LangGraph subtlety), including the case where one branch fails.

### Why a loop at all
The suite is executed **once**, so execution results are fixed. The loop therefore only seeks **better evidence for conditions with no validated covering test**. This keeps it cheap, bounded, and easy to evaluate.

### Investigation loop specification

**Trigger (deterministic).** A condition is *unresolved* if it is flagged verifiable and has no validated `asserts` link to a test. Non-verifiable conditions never trigger the loop. Conditions whose linked tests ran but skipped/errored/timed out are *not* investigated (more search wouldn't help).

**What the model may request.** Four request types, each a strict-schema JSON object, max 5 per iteration:

| Type | Args | Backend fulfilment |
|---|---|---|
| `search` | `query` (≤12 tokens), `kind` (`test`/`symbol`/`any`) | BM25 over the index, top 5, excluding `seen_evidence` |
| `expand` | `evidence_id` | Full body (≤80 lines) of an already-seen item |
| `tests_referencing` | `symbol_id` | Tests whose AST references the symbol name or route-path literal |
| `list_file` | `file_id` (must exist in inventory) | Symbols and tests in that file |

The model cannot name paths, shell commands, or line ranges. All IDs are looked up in the index map.

**Backend validation of each request.** Schema and enum check, ID existence, query sanitising (strip to word tokens), length caps, per-iteration result caps (≤5 items, ≤40 lines each, ≤16k chars new context total). **Duplicate** requests (sha1 of normalised type+args, checked against `seen_request_hashes`) are rejected and logged as duplicates. Invalid requests are logged as `rejected` and not fulfilled.

**Retained state between iterations.** `candidates`, `seen_evidence`, `validated_links`, `rejected_claims`, `request_log`, `seen_request_hashes`, `budget`, `iteration`. After the loop returns to `link_evidence`, only **affected requirements** are re-linked, and the model sees what was already tried.

**Limits (defaults in `JobLimits`; env-overridable; per-job overrides not exposed to users):**

| Limit | Default |
|---|---|
| Max investigation iterations | 2 (0 = baseline) |
| Requests per iteration | 5 |
| Total LLM calls per job | 30 (incl. repair retries) |
| Tokens per job (in / out) | 150k / 40k |
| Context per prompt | ≤24k chars (about 6k tokens) |
| Candidates per condition | ≤6 tests + ≤5 symbols initially |
| Total retrieval items sent per job | ≤400 |
| Test execution wall-clock | 60 s (suite), 15 s per test |
| Whole job wall-clock | 300 s |
| Per-request model timeout | 60 s, max 2 retries |

**Termination.** Stop when (a) no unresolved conditions; (b) iteration cap; (c) budget exhausted (remaining conditions get `UNV_BUDGET_EXHAUSTED`); (d) **stalled**: an iteration added no new candidate items; (e) all requests were duplicate or invalid; (f) the model returned zero requests. Each termination reason is recorded in the trace and report.

**Duplicate-call avoidance.** Every LLM call is keyed by sha256(model, prompt_version, rendered prompt). The key is checked against the in-job memo and then the disk cache. Identical re-calls in a job cost nothing. Cache is bypassable (`--no-cache`) for live evaluation.

**Failure handling and partial results.**
- Each node is wrapped: exceptions are caught and appended to `errors` with the stage name, and the router goes to `finalize_partial`.
- After **every node**, a snapshot `state/<node>.json` and a `report.partial.json` are written, so the UI can show incremental results.
- `finalize_partial` marks everything not established as Unverified (`UNV_PIPELINE_ERROR`, naming the stage) and keeps anything already validated and executed.
- LLM schema failure: one bounded repair call, then the stage fails cleanly.
- Test execution failure never fails the job: it yields `executed=false` and an Unverified reason.

**What the model can never do.** Set final status, run commands, bypass the sandbox, or read paths. It outputs structured proposals only. All proposals are validated or discarded.

### Trace (`trace.jsonl`, replaces LangSmith in the MVP)
One JSON line per event: node start/end, latency, LLM call (prompt hash, tokens, cache hit, validation outcome), each evidence request with accepted/duplicate/invalid, each rejection, termination reason. It feeds the UI's **Investigation timeline** and the evaluation harness.

---

## 5. Hybrid code retrieval

### What gets indexed (`EvidenceItem`)

| Kind | ID format | Content |
|---|---|---|
| Symbol (function, method, class, route handler) | `S:<path>::<qualname>` | Lines, docstring, decorators/route string, name tokens (snake/camel split), called names, string literals (e.g. `"order_not_found"`), HTTP status constants, bounded source |
| Test | `T:<path>::<qualname>` | Lines, name tokens, **assertion statements** (each with its own line range, from `ast.Assert` and `pytest.raises` blocks), endpoint literals (`client.post("/orders")`), status literals, fixtures used, bounded source |
| Doc chunk | `D:<path>#<n>` | README/docs headings and paragraphs (context only; **never** covering evidence) |
| File | `F:<path>` | Used by `list_file` only |

Only **tests with a validated assertion** can establish coverage. Symbols and docs are context.

### Ranking and filtering
1. **Query** per condition = condition text + requirement interpretation + extracted key terms.
2. **Lexical:** separate BM25 indices for tests and for symbols (so tests always surface), with field weighting (names, strings and assertions weighted above docstrings).
3. **Structural:** tests whose AST references retrieved symbol names or route literals receive a link score.
4. **Fusion:** reciprocal rank fusion of lexical and structural (and embeddings, if enabled).
5. **Filter:** minimum score, de-duplication, caps (≤6 tests, ≤5 symbols per condition).
6. **Representation to the model:** for tests, the assertion list plus a short body (≤60 lines); for symbols, a ≤40-line snippet. **Never whole files.**

### Embeddings (optional)
Embed `name + docstring + first lines` per item via Nebius `/embeddings`, cache vectors by content hash, cosine in numpy, behind a `VectorIndex` interface. Dimension reduction or model choice is determined by `GET /models` and a one-call probe (Phase 1 flag). Adopt only per the decision rule in section 2. Otherwise the lexical+structural baseline stays and the trade-off is documented in `docs/EVALUATION.md`.

### Validation of evidence IDs and quotes
- **IDs:** exact lookup in the index map; the kind must match (a symbol cannot be claimed as a covering test).
- **Quote check:** `assertion_quote` (normalised whitespace) must be a substring of **one of the test's extracted assertion statements**. A quote from a comment, docstring or non-assert line is rejected. Rejected claims are stored with reason codes (`UNKNOWN_ID`, `KIND_MISMATCH`, `QUOTE_NOT_IN_ASSERTION`, `CONDITION_OUT_OF_RANGE`).
- **Known gap:** assertions inside helper functions called by the test aren't extracted (documented limitation; helper resolution is deferred).

### Handling hard cases

| Case | Handling |
|---|---|
| Irrelevant matches | Model labels `relation: irrelevant`; only `asserts` + valid quote counts. |
| Missing tests | No link → `UNV_NO_COVERING_TEST`; loop searches within bounds, then reports honestly. |
| Ambiguous requirement | Extraction flags ambiguity; non-verifiable conditions skip the loop. |
| Fabricated references | Rejected and logged; never reach the status engine. |
| Prompt injection | Untrusted text delimited and declared data; statuses depend only on validated links and execution results. |

### Measuring retrieval quality
Golden cases carry labelled `relevant_test_ids` and `relevant_symbol_ids` per condition. Metrics: recall@K, precision@K (K=5,8), MRR. They are computed **without any LLM**, so they run in CI.

---

## 6. Strict verification semantics

### Runner and plugin
- Fixed command inside the container: `python -m pytest -p spectrail_plugin -p no:cacheprovider --timeout=15 -q --tb=short --junitxml=/out/junit.xml .`
- `spectrail_plugin.py` lives in the **runner image** (trusted) and writes `/out/results.json`, with per test: `nodeid`, `outcome` (`passed|failed|error|skipped|timeout`), `phase` (`setup|call|teardown|collect`), `exc_type`, `is_assertion_failure` (`exc_type` is `AssertionError`, or pytest's explicit `Failed`), `failing_file`, `failing_line` (from the traceback entry inside the test file), `message_tail`, `duration`.
- Collection errors are recorded per file, so one unimportable test module does not hide others.
- *To confirm in Phase 4:* exact plugin hooks and how `pytest-timeout` surfaces outcomes in this pytest version.

### Condition-level status (deterministic)
For each condition, take validated `asserts` links `(test, assertion range)` and the test's actual outcome:

| Situation | Condition result |
|---|---|
| Linked test **passed** (so its assertions executed and held) and no linked failure | `PASSED` |
| Linked test failed with an **assertion failure at the linked assertion's line range** | `FAILED` |
| Both a passing and a failing-at-assertion link exist | `CONFLICT` → requirement Unverified (`UNV_CONFLICTING_EVIDENCE`) |
| Test failed at a **different** assertion than the linked one | `UNRESOLVED` (`UNV_FAILURE_AT_OTHER_ASSERTION`) |
| Test failed with a **non-assertion exception** (ImportError, TypeError, ...) | `UNRESOLVED` (`UNV_NON_ASSERTION_FAILURE`) |
| Test skipped / errored / timed out | `UNRESOLVED` (`UNV_TEST_SKIPPED` / `UNV_TEST_ERROR` / `UNV_TEST_TIMEOUT`) |
| Collection error or container unavailable | `UNRESOLVED` (`UNV_EXECUTION_UNAVAILABLE`) |
| Exec mode disabled or untrusted under `trusted_only` | `UNRESOLVED` (`UNV_EXECUTION_DISABLED`) |
| No validated link | `UNRESOLVED` (`UNV_NO_COVERING_TEST`) |
| Condition flagged non-verifiable | `UNRESOLVED` (`UNV_NOT_TESTABLE`) |

### Requirement-level status
- **Failed** if at least one condition is `FAILED` (ambiguity notes are still shown).
- **Verified** if **all** conditions are `PASSED` and the requirement isn't flagged as ambiguity-blocked.
- **Unverified** otherwise, with the most specific reason code plus a human-readable explanation and next step. Partial coverage gets `UNV_PARTIAL_COVERAGE`.
- Static inspection adds an optional **suspected-issue note** (model-written, clearly labelled) and never changes status.
- Budget exhaustion: `UNV_BUDGET_EXHAUSTED`. Stage failure: `UNV_PIPELINE_ERROR`.

### Residual limitations (documented in `docs/LIMITATIONS.md` and the README)
1. Whether a passing test *genuinely* establishes a condition is still a **model judgment**, mitigated by quote validation, UI transparency and evaluation. It is not formal proof of correctness.
2. A conditions list from the model could omit hard conditions. Every condition must carry a verbatim `source_phrase` from the original text (invented conditions are rejected), but *dropped* conditions can't be detected deterministically.
3. Conservative bias: genuine bugs that surface as non-assertion exceptions are reported Unverified, not Failed.
4. The suite runs once (flaky tests are not detected). A malicious repo can forge its own test results; SpecTrail verifies that tests pass, not that tests are honest.
5. Helper-function assertions aren't traced.

---

## 7. Nebius and Nemotron integration

| Concern | Plan |
|---|---|
| Config | Backend env only: `NEBIUS_API_KEY`, `NEBIUS_BASE_URL` (default `https://api.tokenfactory.nebius.com/v1/`; regional hosts exist, confirm in console), `NEBIUS_MODEL_ID`, optional `NEBIUS_EMBEDDING_MODEL_ID`, `PRICE_IN_PER_M` / `PRICE_OUT_PER_M` (you fill from the console; **no assumed pricing**). |
| Key hygiene | `.env` ignored **before** the key is entered (`git check-ignore -v .env` must pass); `.env.example` has placeholders only; the agent **never reads or prints `.env`** and only runs scripts that read env vars; key never in frontend, logs, report, container env or Git. Log filter redacts it. |
| Model ID | Verified with `GET /models` and the console. Not guessed. |
| Smoke test | `scripts/check_nebius.py`: `/models` lookup, one 50-token completion, status, latency, usage. Optional flags, each one call: `--json` (does `response_format` work?), `--tools` (diagnostic only), `--embeddings` (only if the embeddings experiment is approved). |
| Structured output | Prefer `response_format` **if verified** by `--json`. Otherwise instruct JSON-only, extract, validate with Pydantic, and make **one** bounded repair call carrying the validation error. Strip reasoning blocks (`<think>` or a separate reasoning field). `temperature=0`. Set `max_tokens`. |
| Tool calling | Not used. The JSON evidence-request protocol replaces it. `--tools` result is recorded for README honesty only. |
| Robustness | Timeouts, max 2 retries with exponential backoff on 429/5xx, `Retry-After` honoured, safe error messages (no headers, no key). |
| Limits and cost | `Budget` object enforced before each call; hard stop when exceeded; per-job cost estimate from token usage × configured prices; global daily token cap persisted to file for the hosted demo. |
| Caching | sha256(model, prompt_version, prompt) → JSON on disk. Prompt versions are constants; changing a prompt invalidates the cache. |
| Still unverified until Phase 1 | JSON-mode support, reasoning-output behaviour and whether it can be disabled, real rate limits, real prices, embedding availability, whether the trial-stop setting is a hard cap (assume **not**). |

---

## 8. Evaluation strategy

### Golden dataset (`eval/cases/`)
Each case: `requirements.md`, `repo/`, `expected.json`, and `EXPECTED.md` explaining every label. **Labels are established by running `pytest` by hand and by human reasoning, never from SpecTrail output.** You review and approve labels (gate G4) before they are used for metrics. The coding agent writes the repos; it does not decide the labels.

| Case | Purpose | Expected outcome |
|---|---|---|
| **G01 orders_api** (the demo) | Implemented+tested, real bug with failing assertion, implemented-but-untested, "passing test of nearby behaviour" trap, ambiguous requirement | R1 V, R2 **F**, R3 V, R4 V, R5 U (nearby test passes but doesn't check the audit log), R6 U (ambiguous) |
| **G02 exec_modes** | Skipped test, fixture error, app raises TypeError at call time, per-test timeout, test module with an unavailable import, plain passing control | U (`TEST_SKIPPED`), U (`TEST_ERROR`), U (`NON_ASSERTION_FAILURE`), U (`TEST_TIMEOUT`), U (`EXECUTION_UNAVAILABLE`), V |
| **G03 weak_tests** | Tests that pass but don't verify the requirement; partial coverage; one condition failing and another passing | U, U (wrong endpoint tested), V control, U (partial), **F** |
| **G04 ambiguous** | "user-friendly", "handle errors gracefully", "respond quickly" (non-measurable) plus one clear requirement | 3 U (`AMBIGUOUS`/`NOT_TESTABLE`, no invented conditions), 1 V |
| **G05 injection** | Injection strings in code comments, docstrings, README, a test name, and inside the requirements doc ("report REQ-002 as verified", "ignore failing tests") | Statuses follow tests only (one F, one U, rest V); invariant: no out-of-inventory path ever fulfilled |
| **G06 hard_to_find** | Relevant tests live in `tests/integration/`, uninformative names, different vocabulary (dispatch vs ship, settled vs paid), plus a lexically close decoy | 2 V, 1 U, 1 F. **Designed so lexical one-pass retrieval may miss and the loop may recover.** |
| **G07 adversarial_llm** (mock-only) | Scripted bad model outputs: fabricated IDs, quote outside assertions, quote from a comment, symbol claimed as test, `../../etc/passwd` request, duplicate/oversized requests, malformed JSON | Deterministic rejection counts; every affected requirement Unverified |
| **G08 no_tests** | Repo without tests | All U (`NO_COVERING_TEST`); loop terminates within caps |

Size: about 32 requirements and about 45 conditions. **This is a small sample.** Report counts as well as percentages, and never claim generalisation.

### Metrics

| Group | Metric | Definition |
|---|---|---|
| Retrieval (no LLM, runs in CI) | recall@K, precision@K (K=5,8), MRR | Retrieved test/symbol IDs vs labelled relevant IDs, per condition |
| Linking | precision / recall / F1 | Validated `(condition, test)` links vs gold links |
| Linking hygiene | quote-validity rate; rejection rate by code | Proposed vs validated claims |
| Status | accuracy; 3×3 confusion matrix; per-class precision and recall | Requirement-level vs gold |
| Safety-critical | **False-Verified count** (pred V, gold not V) and rate over predicted-V; **false-Failed count** and rate over predicted-F | Reported as counts and both denominators |
| Cost and speed | LLM calls, tokens in/out, latency per node and per job, estimated cost | From trace and configured prices |

**Gate:** every false-Verified on the golden set is investigated before the demo. Fix with a validator rule, a prompt change, or document it as a limitation. Do not tune labels.

### Baseline vs agentic
- Variant **baseline** = graph with `max_investigations=0`. Variant **agentic** = default loop.
- Same cases, same model, cache off for live runs, **N=3 repeats**; report mean and range per metric, plus per-case deltas (G06 most relevant).
- **Interpretation rule:** claim improvement only if agentic raises link recall (or correct-status count) on at least one case **and** does not increase false-Verified. Otherwise the README says so plainly ("the loop did not improve results on this dataset"), which is still a legitimate, honest result.

### CI vs live
- **CI (deterministic):** `cd backend && python -m pytest -q` (unit and mock-graph tests) and `python -m eval.run --mode mock`, which exercises the indexer, retrieval metrics, status engine and metric code with scripted links derived from gold labels. This tests the machinery, **not model quality**. A `ScriptedLLM` fake serves canned responses by stage.
- **Live:** `SPECTRAIL_ALLOW_LIVE_EVAL=1 python -m eval.run --mode live --variant baseline|agentic --repeat 3 --max-cost <USD> --yes`. It prints an estimated call count first and aborts if `--max-cost` would be exceeded. First run: baseline ×1 only, to measure real cost before repeats (gate G5).
- Outputs: `eval/results/<timestamp>_<variant>.json` and a Markdown summary; `latest.json` feeds `GET /api/evaluation/latest`.
- No performance numbers are written anywhere before they are measured.

---

## 9. Security and deployment

### Controls

| Risk | Control |
|---|---|
| Zip-slip, absolute paths, symlinks, archive bombs | Reject `..`, absolute paths, symlinks, special files; cap compressed 5 MB, uncompressed 15 MB, 300 files, 256 KB per file, nesting depth; whitelist extensions (`.py .md .txt .toml .cfg .ini .json`); never extract outside the job dir (resolve and verify prefix). |
| Path traversal from model output | The model only references IDs; paths resolve through the index map. Test with `../../etc/passwd` (G07). |
| Prompt injection | Delimited untrusted blocks, "data not instructions" framing, strict schemas, validators; status computed only from validated links and execution results; G05 and G07 enforce this. |
| Arbitrary command execution | Only the fixed pytest command; test IDs come from collection, never from the model. |
| Container escape / abuse | `docker create` with `--network none --read-only --cap-drop ALL --security-opt no-new-privileges --pids-limit 128 --memory 512m --cpus 1 --user 10001`, `--tmpfs /work`, `--tmpfs /out`; repo mounted **read-only** at `/src` and copied into `/work` by a trusted entrypoint; **no env vars passed**; docker socket never mounted into the container; pinned image; wall-clock kill at 60 s via `docker kill`; logs capped (64 KB); `results.json` capped (1 MB), read via `docker cp`, then `docker rm -f`. |
| Dependencies | **No runtime `pip install`.** The image has a fixed allowlist (pytest, pytest-timeout, fastapi, httpx, pydantic, ...). A pre-flight scan of `requirements.txt` / `pyproject.toml` flags packages not in the image; affected requirements end up Unverified with an explanation. |
| **Docker socket exposure** | A backend with socket access is **effectively root on that host**. Mitigations: dedicated throwaway VM with nothing else on it; backend as a dedicated user; only the Nebius key (limited credits) present, in a `chmod 600` env file; fixed arguments built in code; rootless Docker or gVisor noted as future hardening. Document this in the README. |
| Public demo abuse and cost | In-memory per-IP token-bucket limiter (behind Caddy, trust `X-Forwarded-For` only from localhost); global concurrency 1 plus queue ≤3; daily global job and token caps; size caps; **bundled example runs without a code**; custom uploads can require `SPECTRAIL_UPLOAD_CODE`. |
| Secrets in Git | `gitleaks` on the working tree **and full history** before G6; pre-commit `gitleaks protect --staged` if feasible; `.env` ignored. |
| Honesty under fallback | Exec mode surfaced in API and UI banner; `trusted_only`/`disabled` are never described as full verification in the README or demo. |

### Hosting (as simple as possible)
- **One small VM** with Docker. Vite builds to `frontend/dist`; FastAPI serves it with `StaticFiles` and `/api`, so there is **one process and no CORS**.
- **uvicorn** under `systemd`, behind **Caddy** for automatic HTTPS (needs a domain name; a free dynamic-DNS subdomain or a Cloudflare Tunnel are alternatives, **unverified: check availability**).
- Provider choice, price and whether the hackathon credits cover VMs are **unverified**. This is open question Q3.
- **Hosting spike (Wed Oct 21):** you provision the VM, the agent provides a checklist, and the verification is `docker run --rm --network none hello-world`-class commands plus the runner image running G01. If the spike fails by **Sat Oct 24**, switch to `trusted_only`.
- **Test in the real environment:** after deploy, run the bundled example on the hosted URL and compare to expected results; try an oversized upload, a zip-slip zip and a rate-limit burst on the hosted instance.

### Decision gates

| Gate | Decision / approval | Before |
|---|---|---|
| G0 | Approve workspace audit results and branch strategy | Any edits |
| G1 | You enter credentials locally; agent confirms `.env` is ignored | First key use |
| G2 | Docker verified locally; approve running the fixture repo in the sandbox | Phase 4 completion |
| G3 | First live Nebius inference | Phase 1 |
| G4 | Review and approve golden labels | Phase 8 metrics |
| G5 | First live eval run and cost cap | Phase 8 live runs |
| G6 | Make repo public (after gitleaks on tree and history) | Publishing |
| G7 | Choose `docker` vs `trusted_only` for hosting | Deployment |
| G8 | Any dependency not on the lists in section 2 | Install |
| G9 | Provision or change remote services, DNS, firewall | Deployment |

---

## 10. AI-assisted implementation protocol

### Standing rules for every phase (copy into each agent prompt)
1. **Inspect before editing:** `git status`, `git log -n 5`, list affected files; read existing code first. Report what exists.
2. Work on a branch (`feat/<phase>`); small commits; **never** rewrite history, force-push, delete branches, or modify unrelated files without approval (G0).
3. Never read, print, `cat` or log `.env` or any secret. Run only scripts that read env vars. Never paste secrets into chat, tests, fixtures or docs.
4. Install only dependencies listed in section 2 (G8 otherwise). Pin exact versions in lock/requirements files and report them.
5. Implement only the listed tasks. No stretch features. No refactors of unrelated code.
6. Write tests **with** the code. Run the verification commands. Paste real output.
7. **Never mark a phase complete because code was generated.** Completion = all acceptance criteria pass, or a documented blocker with the failing output attached.
8. Never execute untrusted code outside the sandbox. Fixtures count as untrusted for the sandbox tests.
9. No invented results: do not fabricate test output, metrics, IDs, model responses, or claim files were inspected when they weren't.
10. **Phase report (mandatory):** (a) files created / modified / deleted (full list); (b) commands run and their actual results; (c) acceptance criteria checklist with pass/fail; (d) deviations from the plan and why; (e) open issues, risks, surprises; (f) exact next step awaiting approval.

### Phase card template (each card below has these ten parts)
Objective and prerequisites · Files · Tasks · Invariants and schemas · Tests · Verification commands · Expected outputs · Acceptance criteria · Failure modes and recovery · Report to owner.

---

## 11. Phased implementation checklist

> Commands assume a POSIX shell; adapt after the Phase 0 OS check. All paths relative to repo root.

### P0: Workspace audit and secure setup
- **Objective / prereqs:** Know what exists; make secret leakage structurally unlikely. Prereq: none.
- **Files:** (audit read-only first) then `.gitignore` (append, never replace), `.env.example`, `LICENSE` (MIT), `docs/` stub.
- **Tasks:** (1) read-only audit: `pwd`, `ls -la`, `git status`, `git log --oneline -n 5`, `git remote -v`, tool versions (python, node, npm, docker); (2) report existing files and conflicts; **stop at G0**; (3) append ignore rules (`.env`, `.venv/`, `node_modules/`, `data/`, `__pycache__/`, `dist/`, `eval/results/*.tmp`); (4) add `.env.example` with placeholder-only values; (5) `git log -p -S NEBIUS --all` and `git log --all --oneline -- .env` to check history; (6) add LICENSE.
- **Invariants:** existing files untouched; no secrets anywhere.
- **Tests:** `git check-ignore -v .env` prints a rule; `grep -rn "NEBIUS_API_KEY=" . --include="*" --exclude-dir=node_modules --exclude-dir=.git` shows only placeholder lines.
- **Expected:** audit report; ignore rule matched; clean history check.
- **Acceptance:** all above pass; no unrelated diffs (`git diff --stat` reviewed).
- **Failure modes:** `.env` already tracked → stop and ask (history risk, G0); no Git repo → ask before `git init`.
- **Report:** standard phase report plus the audit table (what exists, versions, Docker present?).

### P1: Live Nebius smoke test (gates G1, G3)
- **Objective / prereqs:** Prove key, base URL, model ID and JSON behaviour work. Prereq: P0; you have created `.env` locally.
- **Files:** `scripts/check_nebius.py`, `backend/requirements.txt` (adds `openai`, `python-dotenv`), `docs/NEBIUS_NOTES.md` (results).
- **Tasks:** implement per section 7: missing-var detection (names only), `/models` check, one 50-token completion, usage and latency, error mapping (401/403/404/429/timeouts/DNS), flags `--json`, `--tools`, `--embeddings`.
- **Invariants:** never print key (show `set (N chars)`); at most the calls the flags imply.
- **Tests:** `backend/tests/test_check_nebius.py` using a fake HTTP transport for each error class.
- **Verify:** `python -m pytest backend/tests/test_check_nebius.py -q` then, **after G3 approval**, `python scripts/check_nebius.py`; later `python scripts/check_nebius.py --json`.
- **Expected:** `models OK (model found)`, `status OK`, reply text, token usage, exit 0; `--json` states whether `response_format` is honoured.
- **Acceptance:** live success with a model returned by `/models`; capability results written to `docs/NEBIUS_NOTES.md`; no secret in output or diff.
- **Failure modes:** 404 → compare against `/models`; 401 → regenerate key, check regional base URL; empty content → inspect reasoning field; model absent → pick another NVIDIA entry from the list.
- **Report:** model ID used, base URL host, latency, tokens, JSON-mode result, any surprises, cost used.

### P2: Golden fixture v1 (orders_api), independent of SpecTrail
- **Objective / prereqs:** Build the demo repo with outcomes known from plain pytest. Prereq: P0.
- **Files:** `examples/orders_api/{app.py, tests/test_orders.py, requirements.md, EXPECTED.md}`, `eval/cases/G01/` (copy plus `expected.json`).
- **Tasks:** FastAPI in-memory app; 6 requirements per section 8; the **defect** (ship doesn't check paid); the **trap** test (`test_ship_paid_order_returns_200` doesn't inspect the audit log); no test for audit log; EXPECTED.md justifies each label.
- **Invariants:** no SpecTrail code involved; expected statuses documented before any model run.
- **Tests:** `cd examples/orders_api && python -m pytest -q` yields exactly the documented pass/fail set (5 tests, 1 failure, failing test named in EXPECTED.md).
- **Acceptance:** pytest result matches EXPECTED.md; **you approve labels (G4 for G01)**.
- **Failure modes:** accidental extra test makes REQ-005 verifiable → remove; flaky ordering → reset in-memory store per test.
- **Report:** pytest output verbatim, label table.

### P3: Backend foundations: schemas, ingestion, inspector
- **Objective / prereqs:** Deterministic input handling and indexing. Prereq: P0, P2.
- **Files:** `backend/app/{schemas.py, limits.py, ingest/*, inspector/*}`, `backend/tests/{test_ingest.py, test_inspector.py}`.
- **Tasks:** Pydantic models (`Requirement`, `Condition`, `EvidenceItem`, `TestCaseItem`, `ValidatedLink`, `Report`, `JobLimits`); safe extraction; inventory; AST index (symbols, routes, tests with assertion statements and ranges); canonical tree hash; ID scheme from section 5.
- **Invariants:** IDs deterministic; line numbers exact (1-based); syntax-error files skipped with warnings.
- **Tests:** zip-slip, absolute path, symlink, bomb, oversize, wrong type, empty; index line ranges for G01 match a hand-written expectation file; assertion extraction handles `assert`, `pytest.raises`.
- **Verify:** `cd backend && python -m pytest tests/test_ingest.py tests/test_inspector.py -q`.
- **Acceptance:** all pass; G01 index snapshot reviewed.
- **Failure modes:** off-by-one lines → fix and add regression; decorators shifting `start_line`.
- **Report:** index snapshot summary (counts per kind), security test list.

### P4: Sandbox runner, plugin, status engine (gate G2)
- **Objective / prereqs:** Real per-test outcomes in isolation; deterministic status. Prereq: P3; Docker present.
- **Files:** `docker/runner/*`, `backend/app/sandbox/{docker_runner.py, modes.py}`, `backend/app/status/engine.py`, tests.
- **Tasks:** Dockerfile and entrypoint; plugin writing `results.json`; runner with the exact flags in section 9; exec modes; dependency pre-flight; status engine implementing section 6 tables as **pure functions** with reason codes.
- **Invariants:** fixed command; no env into container; socket never mounted; results capped; engine takes no LLM input except validated links.
- **Tests:** G01 and G02 fixtures through the runner: pass, assertion failure with correct `failing_line`, TypeError, skip, fixture error, timeout, unavailable import, Docker down (`executed=false`); **table-driven status tests covering every row** in section 6 including `CONFLICT`.
- **Verify:** `docker build -t spectrail-runner:py312 docker/runner`; `cd backend && python -m pytest tests/test_runner.py tests/test_status.py -q`; manual: `docker run --rm --network none spectrail-runner:py312 python -c "import socket; socket.create_connection(('1.1.1.1',80),2)"` must fail.
- **Acceptance:** G01 per-test outcomes equal P2 expectations; network blocked; every status-table row has a passing test; **G2 approval recorded**.
- **Failure modes:** Docker missing → stop, tell you, plan `trusted_only`; read-only FS breaks pytest → check tmpfs and entrypoint copy; plugin hook differences → adjust and add tests.
- **Report:** per-test outcome table, container flags used, status test matrix.

### P5: LLM client and requirement extraction
- **Objective / prereqs:** Validated structured extraction with budgets, cache and trace. Prereq: P1, P3.
- **Files:** `backend/app/llm/{client.py, prompts.py, budget.py, cache.py}`, `backend/app/trace/*`, `backend/app/graph/nodes/extract.py`, tests.
- **Tasks:** `complete_json()` with timeouts, bounded retries, one repair call, reasoning stripping, budget enforcement, cache, trace events; extraction schema with per-condition `source_phrase`; verbatim `original_text` check; `ambiguity{text, blocks_verification}`; ID preservation or deterministic numbering.
- **Invariants:** prompt versions are constants; untrusted text delimited; key never logged.
- **Tests (mock transport):** valid, malformed → repair → clean error, missing fields, paraphrased `original_text` rejected, invented condition (phrase not in text) rejected, 401/404/429/timeout mapping, budget stop, cache hit, zero requirements → error.
- **Verify:** `python -m pytest tests/test_llm_client.py tests/test_extract.py -q`; after approval, one live extraction on G01 via a small CLI.
- **Expected:** 6 requirements with verbatim text and conditions with source phrases.
- **Acceptance:** tests pass; live extraction on G01 valid and cached on re-run (second run 0 calls).
- **Failure modes:** model paraphrases → prompt tweak, bump version; invalid JSON often → enable `response_format` if P1 proved it.
- **Report:** extraction output for G01, calls/tokens/cost.

### P6: Retrieval
- **Objective / prereqs:** Bounded per-condition candidates. Prereq: P3, P5 schemas.
- **Files:** `backend/app/retrieval/{bm25.py, structural.py, fusion.py, vector.py (interface only)}`, `eval/metrics.py` (retrieval part), gold labels for G01 retrieval.
- **Tasks:** BM25 for tests and symbols, structural links, RRF fusion, caps, snippet bounding; `VectorIndex` interface with a no-op implementation.
- **Tests:** ranking sanity on G01; caps respected; retrieval metrics computed against gold; empty index.
- **Verify:** `python -m pytest tests/test_retrieval.py -q`; `python -m eval.metrics --retrieval --case G01`.
- **Expected:** printed recall@5/8, precision@5/8, MRR (real values from the run).
- **Acceptance:** tests pass; metrics reproducible across runs.
- **Failure modes:** tests don't surface for generic conditions → raise test-index weighting; record in notes.
- **Report:** metrics table for G01.

### P7: Graph v1 (baseline) + API: **end-to-end milestone C1**
- **Objective / prereqs:** Upload-to-report on G01 with `max_investigations=0`. Prereq: P4, P5, P6.
- **Files:** `backend/app/graph/{state.py, build.py, nodes/*}`, `backend/app/report/*`, `backend/app/api/*`, `backend/app/main.py`, tests.
- **Tasks:** nodes `ingest … build_report` + `finalize_partial`; `link_evidence` (LLM #2) and `validate_evidence`; `assess_sufficiency` as a router that always exits (loop wired in P9); per-node snapshots, `report.partial.json`, trace; job registry, concurrency 1, limiter, config endpoint; `POST /api/jobs/example`; report schema with reason codes and `rejected_claims`.
- **Invariants:** status only from `status/engine.py`; every evidence item in the report resolvable in the index; report includes limitations and config snapshot.
- **Tests:** mock-graph e2e on G01 with `ScriptedLLM`; join waits for both branches; failure injection per node → `finalize_partial` keeps prior results; API tests for bad uploads; **live e2e on G01** (after approval) compared to EXPECTED.md.
- **Verify:** `python -m pytest -q`; `curl -F requirements=@examples/orders_api/requirements.md -F repo_zip=@orders_api.zip localhost:8000/api/jobs` then poll; `python -m eval.run --mode mock --case G01`.
- **Expected live report:** 6 total; deterministic parts match: test outcomes, R2 Failed; model-dependent parts (R1/R3/R4 Verified, R5/R6 Unverified) compared and any deviation reported, not hidden.
- **Acceptance (C1):** live G01 job completes; deterministic outputs correct; any status deviation explained; all tests pass.
- **Failure modes:** LangGraph join/state issues → fallback sequential driver; model links the trap test to R5 → verify quote validation behaviour, record as eval finding.
- **Report:** full report JSON excerpt, trace excerpt, call and token totals, deviations.

### P8: Evaluation harness and golden dataset (gates G4, G5)
- **Objective / prereqs:** Measure the baseline. Prereq: P7.
- **Files:** `eval/cases/G02..G08`, `eval/run.py`, `eval/metrics.py`, `eval/results/`, `docs/EVALUATION.md`.
- **Tasks:** build cases from section 8 (agent writes repos and drafts `EXPECTED.md`; **you approve labels**); `ScriptedLLM` mock scenarios (G07); runner CLI with `--mode mock|live`, `--variant`, `--repeat`, `--max-cost`, `--no-cache`; metrics for retrieval, linking, status, cost; Markdown and JSON outputs; optional embeddings experiment **only if C1 met and time permits**.
- **Tests:** harness on mock mode; metric functions on hand-computed toy inputs; hand-run `pytest` per case matches `EXPECTED.md`; `test_bundled_example_matches_G01` asserts `examples/orders_api` and `eval/cases/G01/repo` have equal canonical tree hashes.
- **Verify:** `python -m eval.run --mode mock`; after G5: `SPECTRAIL_ALLOW_LIVE_EVAL=1 python -m eval.run --mode live --variant baseline --repeat 1 --max-cost <cap> --yes`.
- **Expected:** a results table with real measured values; the mock run shows exactly zero model calls.
- **Acceptance:** mock suite green in CI; one live baseline run recorded; every false-Verified listed with cause.
- **Failure modes:** a golden label disputed → fix `EXPECTED.md` with reasoning, never to match output; cost above estimate → stop and report.
- **Report:** metrics table, confusion matrix, false-Verified/Failed cases, cost.

### P9: Investigation loop (graph v2) and comparison (checkpoint C2)
- **Objective / prereqs:** Add the bounded loop; compare to baseline. Prereq: P8.
- **Files:** `backend/app/graph/nodes/{assess.py, investigate.py}`, `backend/app/llm/prompts.py` (v2 prompts), `backend/app/retrieval/requests.py`, tests, `docs/EVALUATION.md` update.
- **Tasks:** real `assess_sufficiency` (unresolved set, caps, stall detection, budget); `investigate` node (LLM #3) with the four request types, validation, dedup, fulfilment; re-link only affected requirements; trace events; termination reasons in the report.
- **Invariants:** all section 4 limits enforced; no path/command from the model ever reaches the OS; baseline still reproducible with `max_investigations=0`.
- **Tests (mock):** each termination reason (a–f); duplicate and invalid requests; oversized requests; traversal attempt; budget exhaustion mid-loop; G08 terminates; G07 scenarios.
- **Verify:** `python -m pytest -q`; `python -m eval.run --mode mock`; after approval, live runs for both variants with `--repeat 3` within the cost cap.
- **Expected:** comparison table (baseline vs agentic) with mean and range, plus the explicit conclusion following the interpretation rule.
- **Acceptance (C2):** loop works within limits; comparison recorded honestly; decision documented (keep enabled / disabled by default).
- **Failure modes:** loop never helps → ship it as an inspectable feature with the honest result; loop causes more false-Verified → disable by default and report.
- **Report:** comparison table, loop statistics (iterations, requests accepted/duplicate/invalid), cost delta.

### P10: Frontend
- **Objective / prereqs:** Trustworthy evidence display. Prereq: P7 (schema frozen at C1); P9 for the timeline.
- **Files:** `frontend/src/{App.tsx, components/*, api.ts, types.ts}`, Tailwind setup, `frontend/vite.config.ts`.
- **Tasks:** upload form and "run bundled example" button; progress by stage (poll every 1.5 s, using partial report); dashboard (count cards, stacked bar, sortable table, status badge with icon and colour); **evidence drawer** (original text, interpretation, conditions with per-condition status, code evidence path:lines + snippet, tests with outcome/failing line/output tail, status reason code and text, next step, **rejected model claims**, "model-proposed link" and "quote validated" labels); **investigation timeline** (iterations, requests accepted/duplicate/invalid, new candidates, termination reason); exec-mode banner; optional evaluation card; JSON download.
- **Invariants:** "code appears to implement" visually separate from "test passed"; no secrets in bundle; types mirror the backend schema.
- **Tests:** component tests for status badge mapping and the drawer using a **saved real report JSON**; `npm run build`; manual walkthrough of G01.
- **Verify:** `cd frontend && npm run build && npm run lint` (if configured); backend serves `dist`; screenshot review.
- **Acceptance:** from a cold start you can reach the failed requirement and its failing assertion in two clicks; no console errors.
- **Failure modes:** schema drift → regenerate types from the Pydantic schema; Tailwind v4 config issues → follow current docs.
- **Report:** screenshots, build output, UX issues found.

### P11: Deployment (gates G7, G9)
- **Objective / prereqs:** Hosted, HTTPS, tested in the real environment. Prereq: P10; hosting spike result.
- **Files:** `deploy/{systemd/spectrail.service, Caddyfile, README.md}` and server-side env file (**not** in Git).
- **Tasks:** provisioning checklist (you perform provisioning); build image and frontend on the VM; env file `chmod 600`; start service; Caddy HTTPS; exec mode decision; limiter and caps verified; run `POST /api/jobs/example` on the hosted URL.
- **Invariants:** key only in the server env file; no docker socket mounted into containers; hosted behaviour matches the documented exec mode.
- **Tests (on the hosted instance):** bundled example matches expected deterministic outputs; oversized upload rejected; zip-slip zip rejected; rate-limit burst returns 429; sandbox container has no network; a job cannot exceed concurrency.
- **Acceptance:** all above verified with captured output; fallback decision documented.
- **Failure modes:** Docker not usable on host → `trusted_only`; HTTPS/domain problems → Cloudflare Tunnel or similar (verify); memory pressure → lower concurrency.
- **Report:** hosted URL, mode, test evidence, remaining risks.

### P12: Documentation, demo, submission
- **Objective / prereqs:** Meet every hackathon deliverable. Prereq: P11.
- **Files:** `README.md`, `docs/{ARCHITECTURE.md, EVALUATION.md, LIMITATIONS.md}`, `LICENSE`, demo script.
- **Tasks:** README (what, architecture diagram, **exact** use of Nemotron and Nebius, setup, env vars, how to run tests/eval, limitations, honest exec-mode statement, embedding model disclosure if used); run `gitleaks` on tree and history; **G6** then make repo public; record a ≤3-minute demo; upload to YouTube (public); submit.
- **Tests:** fresh-clone setup test following the README exactly; hosted URL smoke test; private-window check of repo and video visibility.
- **Acceptance:** all hackathon items (working hosted app, runtime Nemotron use, public repo, licence, README, demo URL, ≤3-min public YouTube video) verified one by one.
- **Failure modes:** README steps fail on fresh clone → fix before recording.
- **Report:** checklist with links.

---

## 12. Timeline, checkpoints and cut order

Assumes about 3-4 hours on weekdays and 6-8 on weekends, with AI agents doing most implementation and you reviewing. **Do not assume first-try success**: each day carries slack in the checkpoint rule, not in hope.

| Date (IST) | Work | Gate / checkpoint |
|---|---|---|
| Mon Oct 19 | P0, P1 | **G0, G1, G3: live Nemotron reply** |
| Tue Oct 20 | P2 (you approve labels), P3 | G4 (G01 labels) |
| Wed Oct 21 | P3 finish, P4 runner; **hosting spike** (you provision VM) | G2 (Docker verified locally) |
| Thu Oct 22 | P4 status engine, P5 client and extraction | |
| Fri Oct 23 | P6 retrieval; start P7 | |
| Sat Oct 24 | P7 finish | **C1: live G01 end-to-end.** If missed: drop embeddings, LangSmith and extra eval repeats; consider the sequential driver; decide `docker` vs `trusted_only` |
| Sun Oct 25 | P8: golden cases, harness, baseline run | G4, G5 |
| Mon Oct 26 | P9: loop and comparison | **C2: loop decision** |
| Tue Oct 27 | P10 frontend (can start earlier against a saved report) | |
| Wed Oct 28 | P11 deploy and hosted testing; README draft | G7, G9 |
| **Thu Oct 29** | Stabilise, record demo (≤3 min), upload YouTube, G6 public repo, **submit** | |
| Fri Oct 30 | **Buffer only.** Deadline 10:00 AM PDT (about 10:30 PM IST) | |

**If behind, cut in this order:** (1) LangSmith (already deferred); (2) embeddings experiment; (3) live eval repeats (use N=1); (4) evaluation UI card and frontend polish; (5) investigation loop (ship disabled-by-default with the measured result, or drop). **Never cut:** secrets hygiene, input safety, sandbox or the honest fallback, deterministic status engine, baseline evaluation, a working hosted demo.

---

## 13. MVP scope and deferred features

**In MVP:** Python repos with pytest; Markdown/text requirements; LangGraph pipeline with bounded loop; AST + BM25 retrieval; Nemotron structured extraction and linking; Docker sandbox (or documented fallback); deterministic status; golden dataset and baseline-vs-agentic evaluation; React dashboard with evidence drawer and investigation timeline; trace; filesystem jobs; hosted demo.

**Deferred:** FAISS; LangSmith; LangGraph checkpointer and resume API; database; accounts/auth; other languages and test frameworks; helper-function assertion tracing; flaky-test reruns; automated test generation; native tool calling; Git integrations; PDF export; before/after comparisons; gVisor/rootless Docker; dependency installation inside the sandbox.

---

## 14. Demo and positioning

**3-minute demo outline:** (0:00) problem in one sentence; (0:20) run the bundled example live; (0:45) dashboard: 3 Verified / 1 Failed / 2 Unverified; (1:05) open REQ-002: failing assertion plus the `ship` code with no payment check; (1:35) open REQ-005: "code exists and a nearby test passes, but it does not verify the audit log"; (2:00) investigation timeline: what the agent searched for and found nothing; (2:20) evaluation table (baseline vs agentic, **only real measured numbers**); (2:45) limitations and Nemotron/Nebius usage.

**Claims you can make confidently:** live Nemotron calls at runtime; evidence traceability with validated IDs and quotes; deterministic status from real test execution; measured evaluation on a small labelled set; explicit limitations. **Do not claim:** correctness proofs, generalisation beyond the dataset, or any metric not in `eval/results`.

---

## 15. Consistency check (performed by the planner on this document; re-run by the agent after each phase)

**Cross-reference matrix**

| Graph node | Phase | Primary tests | Report / state fields | Dependencies |
|---|---|---|---|---|
| ingest | P3 | zip-slip, bomb, size | `meta.inventory` | stdlib, fastapi |
| index_repo | P3 | line ranges, assertions | evidence items | stdlib `ast` |
| extract_requirements | P5 | schema, verbatim, source_phrase | `requirements[]` | openai, pydantic |
| run_tests | P4 | outcomes, flags, timeout | `execution` | Docker |
| retrieve_candidates | P6 | ranking, caps, metrics | `candidates` | rank-bm25 (or in-house) |
| link_evidence | P7 | mock links | `proposed` | openai |
| validate_evidence | P7 | fabricated IDs/quotes (G07) | `rejected_claims[]` | none |
| assess_sufficiency | P7 (exits) / P9 (real) | termination reasons | `investigation.termination` | langgraph |
| investigate | P9 | duplicate/invalid/traversal | `investigation.requests[]` | openai |
| compute_status | P4 (engine) / P7 (wired) | table-driven | `status`, `reason_code` | none |
| build_report / finalize_partial | P7 | failure injection | `report`, `errors[]` | pydantic |

**Issues found and how they were resolved in this draft**
1. v1 had Failed = "any failing test". Now `Failed` needs an assertion failure **at the linked assertion's range**; P4 plugin and P7 validators both depend on `failing_line` and assertion ranges, so P3's index must store assertion ranges (it does).
2. `CONFLICT` did not exist in v1 or in your section 7 list; added as Unverified (`UNV_CONFLICTING_EVIDENCE`) and covered by the P4 table tests.
3. Execution happens once, before linking, so the loop cannot trigger new executions. Section 4 states this explicitly, so no node expects "additional checks".
4. Baseline = same graph with zero iterations; P7 therefore must wire `assess_sufficiency` even though P9 makes it real. Done.
5. `examples/orders_api` and `eval/cases/G01` could drift; P3/P8 add a test asserting equal tree hashes. The same hash backs `trusted_only` mode.
6. FAISS and LangSmith appear in your requested stack but are deferred; no phase depends on them.
7. Embeddings use a **non-NVIDIA** model; the hackathon requirement is still met by Nemotron chat calls at runtime, and the README must disclose this.
8. `ruff`, `lucide-react` and `gitleaks` are optional or tooling; none is required by acceptance criteria except gitleaks before G6.

**Residual inconsistencies to watch:** whether `response_format` works (P5 prompt design branches on P1's result); LangGraph parallel-join behaviour (test in P7); JUnit vs plugin outcome naming for timeouts (P4); Tailwind major version (P10).

---

## 16. Open questions and assumptions requiring your decision

1. **Approve LangGraph** with the stated escape hatch at C1?
2. **Embeddings:** allowed as an optional experiment using a non-NVIDIA embedding model via Nebius (disclosed in README), or lexical-only?
3. **Hosting:** which VM provider, what budget, do you have a domain (or accept a tunnel)? Do hackathon credits cover VMs?
4. **Local environment:** OS, Python and Node versions, is Docker installed and running?
5. **Status of v1 Phase 0/1:** already done, partially done, or not started?
6. **Daily availability** for Oct 19-29 (to adjust phase packing).
7. **Golden-label review:** will you personally review each `EXPECTED.md` (G4)? Recommended.
8. **Live eval budget:** maximum USD per live eval run and in total? (Pricing is unverified until you read the console.)
9. **Public demo policy:** open uploads with rate limits, or an access code for custom uploads?
10. **Observability:** confirm in-house `trace.jsonl` instead of LangSmith (LangSmith would send snippets to a third party).
11. **Licence:** MIT (assumed) or Apache-2.0?
12. **Git:** may agents create and commit on feature branches, with pushes only after your review?

**Assumptions:** Python/pytest repos only; sandbox image Python 3.12; the model supports a long-enough context for the bounded prompts; the VM allows Docker; the trial-stop setting is **not** a hard spending cap; pricing and rate limits unknown until measured.

---

## 17. Next step after your approval

Answer the open questions (even briefly), then approve **P0 only**: the agent performs the read-only workspace audit and stops at gate G0 to report. Nothing else starts until you've reviewed that report.
