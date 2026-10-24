# SpecTrail — 3-Minute Video Demo Script & Walkthrough

This script provides a concise, step-by-step narrative and walkthrough for recording a 3-minute hackathon video demo of SpecTrail using the bundled `orders_api` demonstration project.

---

## Demo Timeline (3 Minutes)

| Time | Scene | Screen / Action | Voiceover / Talking Points |
|---|---|---|---|
| **0:00 – 0:35** | **The Problem & Solution** | Landing Page (`localhost:8000`) | *"LLMs writing code is common, but verifying whether a codebase actually satisfies written requirements is still manual, slow, and error-prone. Naive LLM verifiers suffer from hallucinations, claiming tests passed or code works when it doesn't. SpecTrail solves this by connecting requirements directly to AST code elements and test runner proof. It reports Verified, Failed, or Unverified based strictly on deterministic execution rules — never on LLM opinions."* |
| **0:35 – 1:15** | **Live Verification Flow** | Click **"Run bundled orders_api example"** | *"Here we have an e-commerce FastAPI service with 6 requirements, genuine bugs, and decoy tests. We trigger verification with one click. The LangGraph state machine indexes the repository AST, executes tests in an isolated sandbox, retrieves covering candidates via BM25, and validates covering assertions."* |
| **1:15 – 2:05** | **Results Dashboard** | Results Page (`summary cards & table`) | *"The dashboard immediately surfaces the deterministic truth: 3 Verified, 1 Failed, and 2 Unverified. Notice that REQ-002 is marked Failed because `test_ship_unpaid_order_fails` triggered an assertion failure at line 51. SpecTrail proves the failure with exact line numbers and quotes."* |
| **2:05 – 2:40** | **Evidence Drawer & Honesty** | Click REQ-002, then REQ-005 | *"Opening the Evidence Drawer for REQ-002 shows the exact assertion quote `assert ship_resp.status_code == 400`. For REQ-005 (Audit Logging), nearby shipping tests pass, but because none assert audit log creation, SpecTrail honestly reports `Unverified (UNV_NO_COVERING_TEST)`. It never hallucinates proof."* |
| **2:40 – 3:00** | **Trace Log & Conclusion** | Expand **"Execution Trace"** | *"Every step — from AST indexing to sandbox execution and bounded investigation requests — is logged in an immutable, sanitized trace. SpecTrail was built for the Nebius × NVIDIA Hackathon using NVIDIA Nemotron on Nebius Token Factory. Thank you!"* |

---

## Reproducible Command Sequence for Demo

To rehearse or present locally:

1. **Build frontend and start server**:
   ```bash
   cd frontend && npm run build && cd ..
   .venv/bin/uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
   ```
2. **Open browser**:
   Navigate to `http://localhost:8000`.
3. **Trigger bundled example**:
   Click `Run bundled orders_api example`.
4. **Inspect results**:
   - Verify summary: 3 Verified, 1 Failed, 2 Unverified.
   - Click row `REQ-002` to show the failed assertion proof.
   - Click row `REQ-005` to show why it is honestly unverified.
   - Expand `Execution Trace` at the bottom to show the pipeline event trace.
