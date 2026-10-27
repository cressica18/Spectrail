# SpecTrail — 3-Minute Video Demo Script & Walkthrough

This script provides a step-by-step narrative for recording a compelling, honest 3-minute hackathon demo of SpecTrail.

> **Honest pre-flight note:** The bundled `orders_api` example uses pre-extracted requirements and **does not trigger a live Nemotron call** during extraction. The LangGraph investigate loop still fires if conditions are unresolved. To show Nemotron live, follow the **Optional Extended Segment** below after the main timeline.

---

## Pre-Flight Checklist

Before recording, verify:
- [ ] `NEBIUS_API_KEY` is set in `.env` (for optional live segment)
- [ ] `NEBIUS_MODEL_ID=nvidia/NVIDIA-Nemotron-3-Nano-30B-A3B` is set
- [ ] Backend running: `.venv/bin/uvicorn backend.app.main:app --host 127.0.0.1 --port 8000`
- [ ] Browser at `http://localhost:8000`
- [ ] Browser DevTools **closed** (no distraction on screen)
- [ ] Screen recorder started **before** opening the browser

---

## Demo Timeline (3 Minutes)

| Time | Scene | Screen / Action | Voiceover / Talking Points |
|---|---|---|---|
| **0:00 – 0:35** | **The Problem & Solution** | Landing Page (`localhost:8000`) | *"LLMs writing code is now common — but verifying whether a codebase actually satisfies written requirements is still slow and error-prone. Naive LLM verifiers hallucinate: they claim tests pass or code works when it doesn't. SpecTrail solves this by tracing requirements directly to AST code elements and real test runner proof — never to model opinions."* |
| **0:35 – 1:15** | **Live Verification Flow** | Click **"Run bundled orders_api example"** | *"Here's an e-commerce FastAPI service with 6 requirements, genuine bugs, and decoy tests. One click triggers the full pipeline: LangGraph indexes the repository AST in parallel with isolated pytest execution in a sandboxed container, then BM25 retrieves covering candidates and validates assertion quotes."* |
| **1:15 – 2:05** | **Results Dashboard** | Results Page (summary cards & table) | *"The dashboard surfaces deterministic truth: 3 Verified, 1 Failed, 2 Unverified. REQ-002 is marked Failed because `test_ship_unpaid_order_fails` triggered a real assertion failure at line 51. SpecTrail proves it with exact line numbers and quotes — not model confidence."* |
| **2:05 – 2:40** | **Evidence Drawer & Honesty** | Click REQ-002, then REQ-005 | *"The Evidence Drawer for REQ-002 shows the exact assertion quote `assert ship_resp.status_code == 400`. REQ-005 (Audit Logging) is honestly Unverified — nearby shipping tests pass, but none assert audit log creation, so SpecTrail won't hallucinate proof."* |
| **2:40 – 3:00** | **Trace Log & Conclusion** | Expand **"Execution Trace"** | *"Every step — AST indexing, sandbox execution, BM25 retrieval, and any NVIDIA Nemotron investigation requests — is logged in an immutable sanitized trace. SpecTrail was built for the Nebius × NVIDIA Hackathon. Thank you!"* |

---

## Optional Extended Segment — Live Nemotron Call (~90 seconds)

Add this **after** the main 3-minute demo if time permits, or record separately to show the real AI integration. This triggers a live Nemotron call that is visible in the trace.

### Setup
1. Create a minimal requirements file `my_spec.md`:
   ```markdown
   # Checkout API Requirements
   REQ-001: The checkout endpoint must return HTTP 200 for valid orders.
   REQ-002: The checkout endpoint must reject unpaid orders with HTTP 400.
   ```
2. Zip your `examples/orders_api/` folder: `zip -r orders_api.zip examples/orders_api/`

### Steps
1. On the Landing Page, choose **Upload ZIP + Spec** (custom upload flow)
2. Upload `orders_api.zip` and `my_spec.md`
3. Watch the **Progress Page** — the trace will show:
   - `node_start: extract_requirements` → **Nemotron call fires here**
   - `llm_call: stage=extract, tokens_in=..., tokens_out=...` (visible in trace)
4. The results will show the same deterministic evidence — the LLM extracted the conditions, but never set the final status.

### What this shows
- NVIDIA Nemotron on Nebius Token Factory is called in real-time
- The model output (requirement conditions) goes through AST validation before affecting results
- The final status (`Verified / Failed / Unverified`) is still set by the deterministic rule engine

---

## Reproducible Command Sequence for Demo

To rehearse locally:

1. **Build frontend and start server**:
   ```bash
   cd frontend && npm run build && cd ..
   .venv/bin/uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
   ```
2. **Open browser**: Navigate to `http://localhost:8000`.
3. **Trigger bundled example**: Click `Run bundled orders_api example`.
4. **Inspect results**:
   - Verify summary: 3 Verified, 1 Failed, 2 Unverified.
   - Click row `REQ-002` → show the failed assertion proof (`assert ship_resp.status_code == 400`).
   - Click row `REQ-005` → show why it is honestly Unverified (`UNV_NO_COVERING_TEST`).
   - Expand `Execution Trace` → show pipeline event log.
5. *(Optional)* Upload a custom spec to show live Nemotron extraction (see above).

---

## Key Talking Points for Video

| Point | What to Say |
|---|---|
| **What SpecTrail does** | Connects written specs to AST proof — Verified, Failed, or Unverified based on test execution, never LLM opinion |
| **NVIDIA Nemotron's role** | Extracts structured conditions from natural-language requirements; proposes targeted searches in the investigation loop |
| **Why deterministic** | LLM suggestions are validated against actual AST nodes — a claim not in the codebase is rejected outright |
| **Bundled example** | Uses pre-extracted requirements; Nemotron fires when you upload your own spec file |
| **REQ-002 (the defect)** | Intentional bug: unpaid orders can be shipped. SpecTrail catches it with the real test assertion at line 51 |
| **Nebius Token Factory** | Standard OpenAI-compatible endpoint: `https://api.tokenfactory.nebius.com/v1/` |
