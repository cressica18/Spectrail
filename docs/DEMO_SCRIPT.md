# SpecTrail — 3-Minute Video Demo Script & Walkthrough

This script provides an exact 3-minute narrative for recording an engaging, honest hackathon demo of SpecTrail for the **Nebius × NVIDIA Global AI Hackathon**.

---

## Pre-Flight Checklist

Before recording:
- [ ] Backend running: `.venv/bin/uvicorn backend.app.main:app --host 127.0.0.1 --port 8000`
- [ ] Browser open at `http://localhost:8000` with clean cache and DevTools closed
- [ ] Screen recording resolution set to 1080p (1920x1080), 60fps
- [ ] Optional: If recording with live Nebius API, verify `NEBIUS_API_KEY` in environment

---

## 3-Minute Presentation Timeline

| Timestamp | Screen / Action | Voiceover / Talking Points |
|---|---|---|
| **0:00 – 0:35** (35s) | **Landing Page** (`localhost:8000`)<br>- Point out clean design, architecture overview, and ingestion limits. | *"Welcome to SpecTrail. Today, AI writes thousands of lines of code, but verifying whether that code actually adheres to software specifications is still manual and error-prone. Naive LLM verifiers hallucinate: they claim tests pass when they don't. SpecTrail solves this by grounding verification in verifiable AST assertions and sandboxed test execution — computing deterministic statuses that never rely on model opinion."* |
| **0:35 – 1:15** (40s) | **Run Bundled Example**<br>- Click **"Run bundled orders_api example"**.<br>- Observe live LangGraph stages progressing. | *"Let's test an e-commerce order service. In one click, our LangGraph pipeline kicks off: indexing the repository's AST in parallel with test runner execution. Then BM25 candidate retrieval links written requirements to covering AST functions and tests. In the trace, you can see real-time events streamed from the pipeline."* |
| **1:15 – 1:55** (40s) | **Results Dashboard & AI Strip**<br>- Point out the **AI Usage Strip** (`nvidia/NVIDIA-Nemotron-3-Nano-30B-A3B`, Nebius Token Factory, token counts).<br>- Highlight **REQ-002 Failed**.<br>- Open Evidence Drawer for REQ-002. | *"Here are our results: 3 Verified, 1 Failed, 2 Unverified. Notice the AI telemetry strip showing NVIDIA Nemotron via Nebius Token Factory with honest token tracking. Most importantly, REQ-002 is marked **Failed**! Why? The order shipping route has an intentional defect where payment status is never checked. SpecTrail links the failure to the exact test assertion: `assert ship_resp.status_code == 400`, which failed. No hallucinated passes."* |
| **1:55 – 2:30** (35s) | **Unverified Honesty & Custom Upload**<br>- Click REQ-005 (Audit Logging).<br>- Navigate back to Landing Page.<br>- Upload a sample custom repository ZIP. | *"For REQ-005, shipping tests exist, but none assert audit log creation. SpecTrail honestly marks it **Unverified** instead of guessing. Now, let's look at user uploads. In our hosted public demo, untrusted code is safely ingested and analyzed statically, but never executed. Notice the prominent badge: **'Analysis-only: uploaded code was not executed'**."* |
| **2:30 – 3:00** (30s) | **Sanitized Trace & Wrap-up**<br>- Expand **Execution Trace**.<br>- Show sanitized event entries and conclude. | *"Every pipeline decision is recorded in an immutable, sanitized trace with secret redaction. In summary, SpecTrail combines NVIDIA Nemotron on Nebius Token Factory for natural language understanding with deterministic AST ground-truth for unshakeable verification. Thank you!"* |

---

## Key Takeaways to Emphasize

1. **Deterministic Verdict Semantics**: Final statuses (`Verified`, `Failed`, `Unverified`) are calculated by a deterministic rule engine from AST nodes and test outcomes. The LLM never hallucinates a pass.
2. **NVIDIA Nemotron via Nebius Token Factory**: Used for natural language condition extraction and bounded investigation proposals over the OpenAI-compatible endpoint.
3. **Execution Security**: Uploaded code is strictly analysis-only on the hosted demo; test execution is reserved for the trusted bundled example or isolated self-hosted Option C environments.
4. **Honest Telemetry**: AI model ID, live call counts, token consumption, and fallback states are transparently surfaced on the UI.
