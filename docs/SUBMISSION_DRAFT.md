# SpecTrail — Hackathon Submission Draft

**Hackathon Track**: Best Apps and Agents  
**Project Title**: SpecTrail — Evidence-Seeking Requirements Verification Platform  
**Repository**: `https://github.com/cressica18/Spectrail`  
**Live Demo**: `[INSERT HOSTED DEMO URL, e.g. https://spectrail-demo.onrender.com]`  
**Video Walkthrough (≤ 3 min)**: `[INSERT YOUTUBE / LOOM LINK]`  

---

## 1. Project Overview & Elevator Pitch

### The Problem
As AI coding assistants generate vast amounts of software, engineering teams face a growing verification bottleneck: **How do we prove that generated code actually adheres to formal requirements?** 

Naive LLM-based verifiers suffer from severe hallucination risks: they declare code "compliant" based on superficial plausibility, mistake passing decoy tests for real proof, and hallucinate test executions.

### The Solution: SpecTrail
SpecTrail is an evidence-seeking verification platform that links natural language software specifications to verifiable source code AST constructs and isolated test executions. 

SpecTrail enforces **deterministic verification semantics**:
- **Verified**: Directly linked AST assertion proof in source code + passing test execution.
- **Failed**: A linked assertion triggered a genuine test failure at that exact code line.
- **Unverified**: Missing tests, ambiguous clauses, or unexecuted checks.

**Crucially, the LLM never determines the verification status.** Verification verdicts are computed strictly by deterministic Python rules from verified AST evidence and test outcomes.

---

## 2. Integration with Nebius Token Factory & NVIDIA Nemotron

SpecTrail leverages **Nebius Token Factory** using OpenAI-compatible endpoints:
- **Base URL**: `https://api.tokenfactory.nebius.com/v1/`
- **Model**: `nvidia/NVIDIA-Nemotron-3-Nano-30B-A3B` (licensed under the NVIDIA Open Model License Agreement).

### Specific Roles of NVIDIA Nemotron:
1. **Natural Language Requirement Extraction**: Parses unstructured requirement documents into structured acceptance conditions (`Condition(id, description, source_phrase)`).
2. **Bounded Agentic Investigation**: When requirements lack initial evidence, a LangGraph-coordinated investigation loop prompts Nemotron to propose targeted BM25 searches and symbol lookups (max 2 iterations, 5 requests per iteration).

### Fail-Safe & Deterministic Architecture:
- If API credentials are unset or the call fails, the pipeline cleanly falls back to deterministic markdown parsing without crashing.
- Every model-proposed evidence link is validated against the AST: if an assertion quote is not found verbatim in the code, it is rejected outright.
- Transparent AI telemetry: The frontend displays the exact model, provider, token usage, live call counts, and fallback states.

---

## 3. Architecture & Key Features

- **State Machine Pipeline**: Coordinated by **LangGraph** across indexing, test execution, candidate retrieval, evidence linking, and status computation.
- **High-Performance AST Indexing**: Scans Python functions, classes, imports, and `ast.Assert` statements.
- **Multi-Layered Security Boundary**:
  - In public hosted mode (`hosted_demo`), user-submitted code is strictly analysis-only and never executed.
  - Test execution is strictly restricted to trusted pre-bundled examples.
  - Option C architecture prepared for containerized worker execution with gVisor / Firecracker isolation.
- **Intentional Defect Demonstration**: In `examples/orders_api`, an order shipment bug is caught: REQ-002 deterministically reports `Failed` backed by real test assertion failure proof.
- **Comprehensive Test Coverage**: 285 passing backend tests, 61 passing frontend tests, 100% golden benchmark accuracy with zero false-verified outcomes.

---

## 4. Verification & Reproducibility Checklist for Judges

1. Open the hosted demo URL or run locally:
   ```bash
   git clone https://github.com/cressica18/Spectrail.git
   cd Spectrail
   python3 -m venv .venv && source .venv/bin/activate
   pip install -r backend/requirements.txt
   cd frontend && npm install && npm run build && cd ..
   .venv/bin/uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
   ```
2. Navigate to `http://localhost:8000`.
3. Click **"Run bundled orders_api example"**.
4. Observe the results:
   - **REQ-002 is `Failed`**: Click row to view the real failed assertion proof (`assert ship_resp.status_code == 400`).
   - **REQ-005 is `Unverified`**: Honest reporting of missing audit log test.
   - **AI Usage Strip**: Telemetry displaying NVIDIA Nemotron on Nebius Token Factory.
