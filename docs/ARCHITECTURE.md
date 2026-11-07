# SpecTrail Architecture & System Design

SpecTrail is an evidence-seeking requirements verification engine that connects written software specifications to source code AST elements and isolated test runner execution.

---

## 1. Core Verification Philosophy

```
  ┌──────────────────────┐        ┌──────────────────────┐
  │ Requirements Doc     │        │ Python Codebase      │
  │ (.md / .txt)         │        │ (.zip / local repo)  │
  └──────────┬───────────┘        └──────────┬───────────┘
             │                               │
             ▼                               ▼
    Requirements Ingestion           AST & Symbolic Indexing
    (Deterministic Clauses)         (Functions, Classes, Tests, Asserts)
             │                               │
             └───────────────┬───────────────┘
                             ▼
                  Hybrid Candidate Retrieval
                     (BM25 + Semantic AST)
                             │
                             ▼
               Isolated Sandboxed Test Execution
               (Docker: --network none, read-only)
                             │
                             ▼
                   Evidence Linking & Claims
                (Deterministic Assertion Mapping)
                             │
                             ▼
              Deterministic Status Computation
          (Verified / Failed / Unverified Engine)
```

In SpecTrail:
- **Statuses are deterministic facts computed by Python code**, never opinions hallucinated by an LLM.
- **Verified** requires validated covering assertion evidence in source code and a passing test execution.
- **Failed** requires an assertion failure at the linked assertion line range.
- **Unverified** is the honest outcome when covering evidence is missing, conflicting, ambiguous, or untestable.
- The LLM assists with structured requirement parsing and targeted retrieval proposals, but cannot declare or override a verification status.

---

## 2. LangGraph State Machine Workflow

SpecTrail uses LangGraph to coordinate the verification pipeline as a directed state machine:

```mermaid
graph TD
    A[ingest] --> B[index_repo]
    B --> C[run_tests]
    B --> D[extract_requirements]
    C --> E[retrieve_candidates]
    D --> E
    E --> F[link_evidence]
    F --> G[validate_evidence]
    G --> H{assess_sufficiency}
    H -->|Unresolved conditions & budget remains| I[investigate]
    I --> G
    H -->|Sufficient / Budget exhausted| J[compute_status]
    J --> K[build_report]
    
    %% Error handling
    C -.->|Error| L[finalize_partial]
    D -.->|Error| L
    G -.->|Error| L
    L --> K
```

### Node Descriptions
1. **`ingest`**: Unpacks archive or points to local repository fixture. Validates archive security bounds (size, depth, file count, disallowed extensions).
2. **`index_repo`**: Walks Python AST to extract functions, classes, decorators, endpoints, and exact assertion statements (`AssertionStatement(line, end_line, source, quote)`).
3. **`run_tests`**: Runs pytest inside the isolated Docker sandbox (or `trusted_only` fallback) with fixed command parameters and captures node-level outcomes.
4. **`extract_requirements`**: Deconstructs requirements into testable acceptance conditions (`Condition(id, description, source_phrase)`).
5. **`retrieve_candidates`**: Hybrid BM25 retriever ranks tests, code symbols, and doc sections for each acceptance condition.
6. **`link_evidence`**: Matches acceptance conditions with retrieved candidate tests and code context.
7. **`validate_evidence`**: Validates assertion quotes against the AST assertion index, rejecting fabricated claims, comment quotes, or missing line ranges.
8. **`assess_sufficiency`**: Determines if unresolved conditions remain and if investigation iterations remain within limits (`max_investigations`).
9. **`investigate`**: Bounded agentic loop that requests targeted BM25 searches or symbol references for unresolved conditions.
10. **`compute_status`**: Pure deterministic engine that computes `Verified`, `Failed`, or `Unverified` and assigns precise `ReasonCode` values.
11. **`build_report`**: Generates full JSON report conforming to Pydantic v2 `Report` schema and writes trace log (`trace.jsonl`).

---

## 3. Security Boundaries & Invariants

| Component | Invariant / Security Policy |
|---|---|
| **Archive Ingestion** | Max 5 MB compressed, max 15 MB uncompressed, max 300 files, max 256 KB per file, max 10 directory levels. Rejects symlinks, absolute paths, and zip-slip path traversal (`..`). |
| **Sandbox Execution** | Pinned Docker runner image (`docker/runner`). Executes with `--network none`, `--read-only`, `--cap-drop ALL`, `--security-opt no-new-privileges`, `--pids-limit 128`, `--memory 512m`, `--cpus 1`, `--user 10001`. |
| **Fixed Commands** | Tests execute only the predefined pytest command with custom plugin (`spectrail_plugin.py`). Model cannot supply shell commands. |
| **API Secret Hygiene** | `GEMINI_API_KEY` and `GROQ_API_KEY` are loaded from the environment and never returned via API, never rendered in the frontend, never saved to disk in traces or reports, and excluded from version control. |
| **Deterministic Rule Engine** | Model proposed links must match exact normalized AST quotes. If an assertion is not found, the claim is rejected as `QUOTE_NOT_IN_ASSERTION`. |
