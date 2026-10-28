# SpecTrail: Hosted-Demo (Option B) Implementation Prompt for Antigravity

You are working in the SpecTrail repository (React + TypeScript + Vite frontend; Python + FastAPI + LangGraph + Pydantic backend; Nebius Token Factory with `nvidia/NVIDIA-Nemotron-3-Nano-30B-A3B`). Read this whole prompt before touching anything.

## 0. Hard rules (non-negotiable)

**You must NOT, without the owner's separate written approval in this session:**
- deploy, create cloud resources, or log in to any hosting provider;
- make live network calls to Nebius or any LLM API (all tests must use mocks/fixtures; run with `NEBIUS_API_KEY` unset or a dummy value);
- spend credits or start paid services;
- `git commit`, `git push`, `git tag`, publish anything, or rewrite Git history;
- print, log, copy, or echo any secret. A real `.env` exists in the working tree. Never `cat` it, never include its values in output, tests, fixtures, docs, or the final report. If you need to know whether a key is set, check only presence/length programmatically.

**You must NOT:**
- redesign the frontend or rewrite the architecture. The UI is finished; make only the minimal additions listed in Phase 6.
- fix the intentional bug in `examples/orders_api/app.py` (unpaid orders can ship). **REQ-002 must remain `Failed`** when the bundled example is analysed through the trusted path with tests executed. Do not edit the example's app code or its tests.
- change the deterministic status engine's verdict semantics (`backend/app/status/engine.py`) other than adding a clearly-named reason code if one is genuinely missing (see Phase 3). The LLM must never decide a verdict.
- delete Option C infrastructure (Docker runner, execution modes, test-result processing, schemas, Docker configs, related tests). Fix it; don't remove it.

**Working method:**
- Work in small phases. After each phase: run the relevant tests, run `git diff --stat`, and save the phase diff outside the repo (e.g. `../spectrail-phase-patches/phase-N.patch`) so any phase can be reverted without commits. Then continue.
- Inspect before changing. Where this prompt states a finding, **re-verify it against the code** and correct it in your report if the code disagrees.
- Prefer the smallest change that fixes the problem. Keep public API response shapes backward compatible (add optional fields with defaults; don't rename).
- If something here conflicts with what you find, stop and report it instead of guessing.

## 1. Product context and decisions already made

SpecTrail ingests a requirements document and a Python repo, extracts requirements and testable conditions (LLM-assisted), indexes code with AST analysis, retrieves candidate evidence (BM25 + structural), links and validates evidence, and a **deterministic engine** assigns `Verified` / `Failed` / `Unverified`.

**Hosted demo = "Option B":** users upload their own spec and source ZIP; SpecTrail performs real Nemotron-backed analysis **without executing the uploaded code or its tests**. Requirements that need runtime evidence stay `Unverified` (never fabricate test results, never imply uploaded code ran). The bundled `examples/orders_api` stays available as the demonstration; its tests may run only through a verified, explicitly trusted path. The hosted app must never claim arbitrary uploads are executed.

**Option C = future product:** uploaded tests executed in a properly isolated worker. Preserve and fix the existing Docker runner infrastructure; document the future design in `docs/FUTURE_EXECUTION_ARCHITECTURE.md`.

**Hosting:** single inexpensive service serving the built frontend and FastAPI together (Render is the leading candidate; Oracle is off the table). Do not assume a free tier supports every feature (see Phase 7). Minimise cost and risk of surprise billing.

**Hackathon requirements** that the final repo must satisfy: working Nebius-hosted NVIDIA model integration, Best Apps and Agents track, public repo with open-source license (`LICENSE` exists, verify its type), setup instructions, model attribution, and explanation of Nebius usage. Judges must see a genuinely working app, not a mock-only report.

## 2. Pre-verified findings (re-verify each; these are from a prior inspection)

Test baseline observed in a **clean venv** (Python 3.12, `pip install -r backend/requirements.txt langgraph`, no editable plugin install, no API key): **243 passed, 9 failed.**

| # | Finding | Evidence seen | Severity |
|---|---|---|---|
| F1 | **`langgraph` is missing from `backend/requirements.txt`**, yet `backend/app/graph/build.py` imports it. A clean Docker build would crash at import. | grep of requirements vs imports | Blocker |
| F2 | **`Dockerfile.backend` builder stage is `python:3.12-slim` but runs `npm ci` / `npm run build`**; Node is not installed, so the build fails. | Dockerfile.backend | Blocker |
| F3 | **Backend image omits `examples/`, `docker/runner/`, `eval/`.** The runtime image only copies `backend/` and `frontend/dist`. `/api/jobs/example` returns 404 ("Bundled example not found"), `/api/evaluation/latest` fails, and the trusted-hash allowlist has nothing to compare against. | Dockerfile.backend, routes.py | Blocker |
| F4 | **Trusted-only runner cannot import `spectrail_plugin`.** `sandbox/runner.py` builds a `clean_env` with only `PATH` and `SPECTRAIL_RESULTS_PATH`, then runs `pytest -p spectrail_plugin`. The plugin lives at `docker/runner/spectrail_plugin.py` and is not on any import path unless a dev ran `pip install -e docker/runner` (a stray `spectrail_plugin.egg-info` suggests that is why it worked locally). In a clean env pytest fails, `results.json` is never written, all 6 example requirements become `Unverified`, and **REQ-002 never reaches `Failed`.** This explains the 9 baseline failures (`test_runner_mode_trusted_only_executes_bundled_orders_api`, `test_pipeline_on_orders_api`, `test_api_jobs_example_and_report`, `test_graph_pipeline_e2e_orders_api`, two `test_graph_p9`, `test_retrieval_p6` integration, two `test_evaluation` CLI tests). | clean-venv pytest run | Blocker |
| F5 | **Trusted-hash bypass in `canonical_tree_hash`.** The hash ignores any directory ending `.egg-info`, plus `__pycache__`, `.pytest_cache`, `.git`, `.venv`, `.DS_Store`, and `*.pyc`. Proof of concept: copy `examples/orders_api`, add `x.egg-info/test_poc2.py`; the hash is identical, and `pytest --collect-only` collects the extra test (6 instead of 5). `__pycache__/` is also hash-ignored (in the PoC pytest did not collect from it, but treat it as unsafe regardless). So an upload matching the bundled example plus extra files in an ignored dir passes the allowlist and executes attacker code on the host. The `.py` extension is on the upload allowlist, so the bypass is reachable. | PoC run | High (only exploitable if trusted_only runs for uploads; Phase 2 removes that path, but fix the hash anyway) |
| F6 | **Upload path is not forced to analysis-only.** `run_tests` node uses `exec_mode` from env for every job, including ZIP uploads. `get_configured_exec_mode()` auto-selects `DOCKER` when a Docker daemon is reachable and `SPECTRAIL_EXEC_MODE` is unset. `docker-compose.prod.yml` sets `SPECTRAIL_EXEC_MODE=docker`. Nothing ties execution permission to *job source* (bundled vs uploaded). `DISABLED` exists but is global, so it would also disable the trusted example. | modes.py, run_tests.py, pipeline.py | High |
| F7 | **Docker-mode runner has functional bugs** (Option C): (a) `--tmpfs /out` means `results.json` is written inside the container and never reaches the host `out_dir`, so the host always reports "results.json was not produced"; (b) `entrypoint.sh` uses `rsync` but the runner image installs only `curl`; (c) `--junitxml=/out/junitxml` has no extension (the host `.docker_out/` sample suggests `junit.xml` was intended); (d) the backend image has no Docker CLI and the compose file passes host paths for `-v repo:/src:ro`, which breaks under Docker-outside-of-Docker. | runner.py, runner Dockerfile, entrypoint.sh | Medium (Option C) |
| F8 | **Frontend never sends `X-Upload-Code`.** `frontend/src/api/client.ts` builds headers with only `Accept`. The backend requires the header on `POST /api/jobs`, `POST /api/jobs/example`, **and** (via `_verify_job_ownership`) on `GET /api/jobs/{id}`, `/report`, `/trace` whenever `SPECTRAIL_UPLOAD_CODE` is set. So with an upload code configured, every UI call fails. | client.ts, routes.py | High |
| F9 | **Setting `SPECTRAIL_UPLOAD_CODE` silently turns on "production mode"** (`_validate_startup_config`), which then `sys.exit(1)`s unless `SPECTRAIL_ADMIN_SECRET`, `SPECTRAIL_OWNERSHIP_HMAC_SECRET`, `NEBIUS_API_KEY`, `NEBIUS_MODEL_ID` are set and CORS is not `*`. A deploy that sets only the upload code will crash-loop. | main.py | Medium (deploy gotcha) |
| F10 | **`get_readiness` uses `JSONResponse` without importing it** (`routes.py`): the 503 paths raise `NameError`. | grep | Medium |
| F11 | **`POST /api/jobs` is `async def` but runs the whole synchronous pipeline inline**, blocking the event loop for the entire job (including `/api/health`). `RequestTimeoutMiddleware` uses `asyncio.wait_for` and cannot interrupt a blocked thread. `JobLimits.max_job_duration_seconds` (60s) exists: verify whether it is enforced anywhere. | routes.py, pipeline.py | High on a small instance |
| F12 | **Job-slot leak:** in `run_verification_pipeline`, an exception from `parse_requirements` (before the `try` around `graph.invoke`) leaves `_active_job_count` incremented forever. | pipeline.py | Medium |
| F13 | **Silent LLM fallback.** In `node_extract_requirements`, an `ExtractionError` (auth failure, budget exhausted, bad JSON) falls back to `parse_requirements()` output and the node completes with outcome `fallback`. The `Report` schema has **no AI-usage block** (no model id, live calls, cache hits, fallbacks, tokens); the report/frontend do not distinguish live inference, cache hits, and fallback. A dead API key yields a normal-looking report. (`Budget.to_dict()` already tracks calls/cache_hits/tokens; it just never reaches the report.) | extract_requirements.py, schemas.py, build_report.py, frontend grep | High (honesty) |
| F14 | **Investigation loop off by default** (`max_investigations=0` on both job endpoints), and the value is a **client-controlled query parameter with no server-side cap**. | routes.py | Medium |
| F15 | **Example workflow never verified with live Nemotron**; evaluation is mock-only (`eval/`). The repo's docs must not imply otherwise. | eval/, docs | High (submission) |
| F16 | **Missing `.dockerignore`** (verify): `COPY backend /app/backend` would bake `backend/data/jobs/*` (prior uploaded repos, reports, traces) and `backend/data/cache/*` into the image; `COPY frontend` would copy host `node_modules`. `.env` must never enter an image. | file listing | High (privacy) |
| F17 | **Repo hygiene:** `.gitignore` has `data/`, `eval/results/*.json|*.md`, but ~683 `eval/results/*` files and `.docker_out/*`, `frontend/tsconfig.tsbuildinfo` are **already tracked**, so the ignore rules are ineffective for them. `data/` (unanchored) ignores *every* directory named `data` anywhere; re-scope it. `.pytest_cache/` and `*.egg-info/` exist on disk. `docker/runner/spectrail_plugin.py`, `examples/`, `eval/cases/` are tracked (keep it that way). | git ls-files | Low-Medium |
| F18 | **Secrets:** a working-tree `.env` holds a real-looking `NEBIUS_API_KEY` (not tracked, not found in Git history; only placeholder values appear in history). Because the project ZIP was shared, the owner should rotate that key. Do not reproduce it. | masked scan | Owner action |
| F19 | **Other items to check:** upload code compared with `!=` (use `hmac.compare_digest`); raw upload code held in `JOBS_STORE`; all holders of the shared code can read all jobs (UUIDs are unguessable but ownership is coarse); `max_investigations` and rate-limit dict growth (per-IP list never evicted); `SPECTRAIL_TRUSTED_PROXY_COUNT` defaults to 0, so behind Render's proxy every visitor shares one rate-limit bucket; daily token cap counts **input tokens only** and lives in an ephemeral file; `/api/admin/*` are open if the secret is unset; privacy page and README claims about sandboxing vs. reality; dev bytecode shows Python 3.14 while the image is 3.12 (test on 3.12); `/api/jobs/example` always says "completed successfully" even for a partial/failed job. | various | Mixed |

Also look for anything I missed.

## 3. Phases

### Phase 0: Inspect and baseline (no code changes)
1. Map the repo (`git ls-files`, `backend/app/**`, `frontend/src/**`, `docker/**`, `deploy/**`, `docs/**`, compose files, Caddyfile, `.env.example`).
2. Create a clean venv on Python 3.12, install requirements **plus `langgraph`**, run `pytest backend/tests -q` with no API key. Confirm the 9 failures and their cause. Run frontend `npm ci && npx tsc --noEmit && npm test -- --run && npm run build`. Record results.
3. Re-verify every finding F1 to F19. Report any that are wrong.
4. Read `status/engine.py` and `sandbox`/`graph` code to confirm: with `executed=False`, can any requirement become `Verified` or `Failed`? (It must not.) Record which `ReasonCode` is emitted for "tests exist but were not executed".

### Phase 1: Make the clean build work (F1, F2, F3, F10, F12, F16, F17)
- Pin `langgraph` (and any other missing/unpinned runtime dep) in `backend/requirements.txt`. Confirm a fresh venv imports `backend.app.main`.
- Fix `Dockerfile.backend`: use a Node stage for the frontend build and a Python stage for deps; runtime image includes `examples/`, `eval/results/latest.json` (or make the endpoint degrade gracefully if absent), and the trusted plugin (`docker/runner/spectrail_plugin.py`) at a fixed path such as `/opt/spectrail`. Bind uvicorn to `${PORT:-8000}`; fix the HEALTHCHECK to use the same port. Keep the non-root user.
- Add a root `.dockerignore`: `.env*` (except `.env.example`), `.git`, `.venv`, `node_modules`, `frontend/dist`, `data/`, `backend/data/`, `eval/results/`, `.pytest_cache`, `__pycache__`, `*.egg-info`, `.docker_out`.
- Fix the `JSONResponse` import; release the job slot on every early exit (wrap everything after `_reserve_job_slot()` in `try/finally`).
- `.gitignore`: anchor data dirs (`/data/`, `/backend/data/`); keep secrets/venvs/caches/build output ignored; **do not** ignore source needed by Option C (`docker/runner/*.py`, `eval/cases/**`, `examples/**`). Do **not** run `git rm`. Instead list the already-tracked noise (`eval/results/*`, `.docker_out/*`, `frontend/tsconfig.tsbuildinfo`) and give the owner the exact `git rm --cached` commands to run themselves; keep `eval/results/latest.json` decision explicit.
- Checkpoint: tests unchanged or better; `docker build` only if a local Docker daemon exists (local build, no push). If not, skip and say so.

### Phase 2: Backend-enforced analysis-only mode (F6, F4, F5, F7)
Design (adapt to what you find, keep it small and central):
1. Introduce a job-source concept: `JobSource.BUNDLED_EXAMPLE` vs `JobSource.USER_UPLOAD`, set **server-side** by the route/pipeline, never by client input. Public endpoints must not be able to pass `exec_mode`, `repo_dir_override`, or `trusted_hashes`. Verify there is no such parameter exposed; add a test that proves it.
2. Add one policy function (e.g. `sandbox/policy.py::resolve_execution(source, configured_mode, profile)`) used by `pipeline.py` **and** re-checked inside `sandbox/runner.run_tests` (defense in depth). Rules:
   - Hosted profile (new env, e.g. `SPECTRAIL_DEPLOYMENT_PROFILE=hosted_demo`, default **hosted-safe when `SPECTRAIL_PRODUCTION` is set**): `USER_UPLOAD` ⇒ forced `DISABLED`, whatever `SPECTRAIL_EXEC_MODE` says; `DOCKER` is never selected, never auto-detected. `BUNDLED_EXAMPLE` ⇒ `TRUSTED_ONLY` with verified hash.
   - Without the hosted profile, behaviour stays as today (local dev / Option C), except that `get_configured_exec_mode()` must **fail closed** (no silent auto-upgrade to Docker for uploads unless explicitly configured).
   - Add an explicit refusal path that yields `TestResults(executed=False, exec_mode="disabled"/"analysis_only", raw_error=<clear text>)`.
3. Fix `canonical_tree_hash`: hash **every** regular file, including `.egg-info`, `__pycache__`, hidden files; stop ignoring directories. For the trusted example, run from a **pristine copy** under the job directory (copy first, hash the copy, then execute the copy, set `PYTHONDONTWRITEBYTECODE=1`), so execution cannot mutate `examples/` and there is no check-then-use race. Also make the extractor reject (not silently skip) `__pycache__`, `*.egg-info`, `.pyc` entries for uploads.
4. Fix the trusted runner (F4): set `PYTHONPATH` to the directory holding `spectrail_plugin.py` only (not project dirs), pass the plugin path from config, add `PYTHONDONTWRITEBYTECODE`, run pytest in its own process group with a hard kill on timeout, and keep the minimal env (no host secrets: assert `NEBIUS_*` never reaches the child).
5. Fix Option C Docker path (F7) **without enabling it publicly**: bind-mount a host `out_dir` at `/out` (or use `docker cp`), replace `rsync` with `cp -a` (or install `rsync`), fix `junit.xml`, document the Docker-outside-of-Docker path problem, keep all hardening flags (`--network none`, `--read-only`, `--cap-drop ALL`, `no-new-privileges`, pids/mem/cpu limits, non-root). Unit-test it with `subprocess` mocked; only run a real container smoke test if a local daemon exists and nothing touches the network.
6. Report truthfulness: add to the report an `execution` block (all optional with defaults): `mode`, `source`, `uploaded_code_executed: false` for analysis-only, `reason`. Make `limitations`/summary text say plainly: "Uploaded code and tests were not executed in this hosted demo; verdicts requiring runtime evidence are Unverified." Update the hard-coded "Verification statuses reflect static AST analysis and sandboxed test execution" sentence in `build_report.py` so it is true for every mode.
7. Verdict semantics: confirm (and add tests proving) that with `executed=False` no requirement is `Verified`/`Failed`, even if the repo contains passing-looking tests. If a distinct reason code for "execution disabled in hosted demo" is genuinely missing, add it to `ReasonCode`, `frontend/src/types/api.ts`, and `frontend/src/utils/format.ts` (label + test), nothing else.
8. **Regression tests (must be added):**
   - upload in hosted profile never invokes `subprocess`/Docker (patch `subprocess.run`/`Popen`, assert not called) for every `SPECTRAIL_EXEC_MODE` value, including `docker`, `trusted_only`, unset-with-Docker-available;
   - upload whose tree equals the bundled example **plus** `x.egg-info/test_x.py` or `__pycache__/` files is not executed and has a different hash;
   - bundled example executes in a clean env (no editable plugin install) and yields 4 passed / 1 failed, REQ-001/003/004 `Verified`, **REQ-002 `Failed`**, REQ-005/006 `Unverified`;
   - clients cannot influence `exec_mode`/`trusted_hashes`/`repo_dir_override`;
   - child process env contains no `NEBIUS_*`/secret variables;
   - the 9 baseline failures now pass in a clean venv.

### Phase 3: Honest AI usage reporting (F13, F14, F15)
1. Add an optional `ai_usage` block to `Report` (and mirrored TS type): `llm_configured`, `provider` ("Nebius Token Factory"), `model_id`, `live_calls`, `cache_hits`, `tokens_in`, `tokens_out`, `extraction_source` (`"llm_live" | "llm_cache" | "parser_fallback"`), `fallback_used`, `fallback_reasons` (sanitised, no secrets/URLs with keys), `investigation_enabled`, `investigation_iterations`. Populate from `Budget.to_dict()` and trace events, which already record `cache_hit`.
2. A fallback must be visible in the report, in `limitations`, and in the trace; it must never be reported as "AI analysis completed". If extraction fell back, say so in the summary line.
3. `/api/config`: add booleans `llm_configured`, `analysis_only` (for uploads), `example_executes_tests`, `deployment_profile`. Never return keys or key-derived values.
4. Cap `max_investigations` server-side (config, e.g. `SPECTRAIL_MAX_INVESTIGATIONS`, hard ceiling) and choose a documented hosted default (the owner wants real agentic investigation visible in the demo; set a small value such as 1 to 2 *if* the worst-case token budget fits `SPECTRAIL_DAILY_TOKENS_CAP`, and show the arithmetic). Verify with mock-LLM tests that the loop works with `executed=False` and terminates within budget.
5. Count output tokens toward the daily cap (or document why not); make cap behaviour observable (`UNV_BUDGET_EXHAUSTED`) and honest in `ai_usage`.
6. Provide `scripts/smoke_live.py` (owner-run only): requires an explicit `--confirm-live` flag, refuses to run otherwise, reads the key from the environment, prints **aggregates only** (never the key), runs the bundled example, and asserts: `ai_usage.live_calls > 0`, `fallback_used == false`, REQ-002 `Failed`, REQ-006 `Unverified`. Do **not** run it. Reuse `scripts/check_nebius.py` where sensible.
7. Tests: mock LLM success / auth failure / budget exhaustion / cache hit / malformed JSON; assert `ai_usage` and limitations in each.

### Phase 4: API hardening for a public demo (F8-F9, F11, F19)
- Make job creation non-blocking for the server: either convert `create_job`/`create_example_job` to plain `def` (threadpool) or use `run_in_threadpool`, and enforce `max_job_duration_seconds` with a cooperative deadline checked between nodes/LLM calls (a blocked thread can't be killed, so check deadlines at call boundaries and set LLM client timeouts). If the frontend poller (`useJobPoller`) already tolerates it, consider returning quickly and running the job in a background thread; do this only if it doesn't change the API contract the UI depends on. Add a test that `/api/health` responds during a running job.
- Auth model for the public demo (make it **configurable**, document the recommended setting):
  - `SPECTRAIL_EXAMPLE_PUBLIC=true`: example endpoint needs no code but keeps rate limits and token caps;
  - uploads: either public with strict per-IP limits + daily cap, or gated by `SPECTRAIL_UPLOAD_CODE`;
  - decouple "production mode" from upload-code presence (F9) with an explicit `SPECTRAIL_PRODUCTION`, and make the startup error messages say exactly what to set.
- Frontend: minimal plumbing to send `X-Upload-Code` on **all** job calls (create, status, report, trace) when the user has entered one. An optional small input stored in `sessionStorage`, shown only when the server config says a code is required. No redesign.
- Ownership: keep the HMAC scheme; don't store the raw code in memory (store only the HMAC/hash); use `hmac.compare_digest` for upload and admin secrets; document that the shared code is coarse-grained ownership. If a per-job token is cheap to add without UI churn, propose it in the report rather than implementing.
- Rate limiting: evict idle IP keys; honour `SPECTRAIL_TRUSTED_PROXY_COUNT` and document setting it to `1` behind Render; add a global concurrency ceiling suitable for 0.1-0.5 CPU / 512 MB (document recommended `SPECTRAIL_MAX_CONCURRENT_JOBS=1` or `2`).
- Admin endpoints: required secret when production; consider an env switch to disable them entirely.
- Uploaded-data hygiene: delete the extracted `repo/` directory when the job finishes (keep report/trace until TTL); shorter hosted TTL (e.g. 1 hour); never store uploaded content in the LLM cache beyond what the cache key/response already is, and confirm cache files contain no raw source. Redact secrets in traces.
- Verify the ZIP extractor against: zip-slip, absolute paths, symlinks, duplicate names, case-collision names, decompression bombs, extension allowlist, nesting, file-count limits. Add tests for any gap found.
- Tests for every change above.

### Phase 5: Deployment configuration (do NOT deploy)
Choose and justify the host from what you find in the repo plus **current** provider docs (web-check them; don't trust this prompt's numbers). Known facts to verify: Render free web services spin down after ~15 min idle with roughly a one-minute cold start, have an ephemeral filesystem, 512 MB RAM / 0.1 CPU, a monthly instance-hour budget, and cannot attach disks; the smallest always-on paid instance has been about $7/month. A hackathon judge hitting a cold start or a 0.1-CPU instance running a multi-minute job is a real risk. Present at least: (a) free tier (cost $0, risks listed), (b) the cheapest always-on paid option for the judging window with a monthly cost estimate and how to avoid unexpected billing (spend limits, bandwidth, no autoscaling), (c) which one you recommend and why. The owner decides.
Deliverables (files only, nothing applied):
- `render.yaml` (Docker runtime, one web service, `healthCheckPath: /api/health`, `plan` left explicit, secrets as `sync: false`, no persistent disk, autoscaling off) if Render is still the recommendation after your check; otherwise the equivalent for the better option;
- `deploy/env.production.example` updated with **every** required variable, placeholder values only: `NEBIUS_API_KEY`, `NEBIUS_MODEL_ID`, `NEBIUS_BASE_URL`, `SPECTRAIL_PRODUCTION`, `SPECTRAIL_DEPLOYMENT_PROFILE=hosted_demo`, `SPECTRAIL_EXEC_MODE` (hosted-safe value), upload/admin/HMAC secrets, `SPECTRAIL_CORS_ORIGINS` (set to the final same-origin URL), `SPECTRAIL_DAILY_TOKENS_CAP`, `SPECTRAIL_MAX_CONCURRENT_JOBS`, `SPECTRAIL_TRUSTED_PROXY_COUNT`, `SPECTRAIL_MAX_INVESTIGATIONS`, TTL, rate limits;
- reconcile or clearly mark as non-hosted the existing Caddy/systemd/compose-prod files (`docker-compose.prod.yml` currently sets `SPECTRAIL_EXEC_MODE=docker`; that must not be the hosted default);
- a token-budget worked example: tokens per example run (from existing cached/mock data), runs per day allowed by the cap, and estimated Nebius cost range **only if you can source current Token Factory pricing; otherwise say "verify on Nebius pricing page"**.

### Phase 6: Minimal frontend honesty changes (no redesign)
Only: (1) an "Analysis-only: uploaded code was not executed" notice on results for uploads and a "tests executed (bundled trusted example)" label for the example; (2) a compact AI-usage strip (model, live calls, cache hits, fallback yes/no) fed from `ai_usage`; (3) the optional upload-code plumbing from Phase 4; (4) copy fixes where text overclaims (landing/privacy/README: "sandboxed execution" must be conditional). Update/add vitest tests; run `tsc`, `vitest`, `vite build`. Keep existing components and styling.

### Phase 7: Documentation
- **`docs/FUTURE_EXECUTION_ARCHITECTURE.md`** (create or update): how Option C is implemented later. Cover: isolated worker design (separate service/VM or microVM, never the public web process; no Docker socket in the web tier); request/job flow (API enqueues, signed job manifest, worker pulls, results callback with size-limited `results.json`); threat model; security controls (no network or allow-listed egress, read-only root, non-root, dropped capabilities, seccomp/gVisor/Firecracker options, fixed command, pre-baked dependencies, no `pip install` at runtime, hash/manifest verification, no secrets in the worker environment, per-job ephemeral filesystem); resource limits (CPU, memory, pids, wall-clock, output size, disk); secret handling (Nebius key stays in the API tier only); cleanup (destroy on completion, TTL sweeps, orphan reaper); hosting requirements and **verified-current** cost estimates (state the date checked and the source; if unverified, label as estimates); abuse controls (queue depth, per-user quotas); and an **acceptance test list** (network egress blocked, fork-bomb contained, memory bomb killed, infinite loop times out, file-system escape attempts fail, secret env absent, oversized results rejected, concurrent job isolation, cleanup verified, hosted-demo profile still refuses uploads).
- Update `README.md`: what the hosted demo does and does not do (analysis-only for uploads, bundled example executes tests), setup (local + Docker), env vars, **model attribution** (NVIDIA Nemotron via Nebius Token Factory, with license links verified from the model card), explanation of how Nebius is used (extraction, investigation; deterministic verdicts), open-source license, the REQ-002 intentional-bug explanation, honest eval status (mock-only vs live). Update `docs/LIMITATIONS.md`, `docs/NEBIUS_NOTES.md`, `docs/DEMO_SCRIPT.md` (≤3-minute script that shows: example run with live AI badge, REQ-002 Failed, an upload analysed with "not executed" notice, Nebius/NVIDIA usage callouts), and `deploy/README.md` with exact manual deployment steps for the owner.
- Add a short submission-draft file (`docs/SUBMISSION_DRAFT.md`): project description (what/why/how), track, Nebius/NVIDIA usage, repo/demo/video placeholders. No fabricated claims or numbers.

## 4. Acceptance criteria (all must hold before you report done)
- Clean-venv backend tests (Python 3.12, no editable plugin, no API key) pass fully, including the 9 previously failing; frontend `tsc`, tests, and build pass.
- In the hosted profile no code path from a public endpoint reaches `subprocess`/Docker for uploaded code, proven by tests; the policy is enforced on the backend and rechecked in `run_tests`.
- Bundled example: REQ-002 `Failed`, 001/003/004 `Verified`, 005/006 `Unverified` (offline mock-LLM test), with tests executed via the trusted path from a pristine copy.
- Any LLM failure/fallback/cache-hit is visible in the report, UI strip, and limitations.
- Docker image builds from a clean checkout (or you state it couldn't be verified locally and why); contains the example and plugin; contains no `.env`, no `data/`; runs as non-root.
- Option C files are still present and fixed; `docs/FUTURE_EXECUTION_ARCHITECTURE.md` complete.
- No secrets in any file, diff, or output. `git status` shows only intended changes; **nothing committed or pushed.**

## 5. Final report format (print at the end)
1. **Findings table**: F1-F19 each marked Confirmed / Corrected / Not reproducible, plus any new findings.
2. **Changed files** (grouped by phase) and **new files**.
3. **Test results**: commands and pass/fail counts before and after (backend, frontend, build, Docker if run).
4. **Design decisions** (execution policy, auth model, investigation default and budget arithmetic, hosting recommendation with cost comparison and sources/dates).
5. **Unresolved risks** (e.g. cold starts, 0.1-CPU latency, ephemeral cache/caps resetting on redeploy, shared-code ownership, live inference still unverified).
6. **Owner actions required**: rotate the Nebius API key found in the local `.env` (shared via ZIP); generate strong upload/admin/HMAC secrets; the `git rm --cached` commands for tracked noise; set provider env vars; the one-time live smoke test (`scripts/smoke_live.py --confirm-live`) and its expected output; deployment prerequisites; exact manual deployment steps; pre-submission checklist (public repo, license, YouTube video ≤3 min, demo URL, project description).
7. Confirmation that no action from section 0 was taken.

Stop after printing the report. Do not deploy, commit, push, or call live APIs.
