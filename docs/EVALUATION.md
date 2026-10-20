# SpecTrail Evaluation Harness and Golden Dataset

This document defines the SpecTrail evaluation harness, golden evaluation dataset (G01–G08), metric formulas, local reproducibility instructions, and baseline benchmark measurements.

---

## 1. Overview and Core Philosophy

In SpecTrail, verification statuses are **deterministic facts computed purely by backend code** from AST-extracted assertions and isolated test runner outcomes. The LLM never selects or overrides the final status.

The evaluation harness measures:
1. **Retrieval Quality:** Does hybrid retrieval surface the necessary tests and code symbols for each condition?
2. **Evidence Linking Quality:** Does the claim validator reject fabricated, unasserted, or malformed claims while validating genuine covering tests?
3. **Status Accuracy & Safety:** Does the deterministic status engine correctly aggregate outcomes, and crucially, does it avoid **False Verified** (claiming proof where none exists) and **False Failed** outcomes?

Evaluation runs locally and deterministically in CI/mock mode without requiring live external API calls or token expenditure.

---

## 2. Golden Dataset (`eval/cases/`)

The golden dataset consists of 8 curated cases spanning 36 requirements and 45 acceptance conditions. Ground-truth labels are established independently by manual inspection and direct `pytest` execution, never from SpecTrail output.

| Case | Title | Purpose / Failure Modes | Expected Outcomes |
|---|---|---|---|
| **G01** | `orders_api` | Demo e-commerce API with real bug, untested logic, nearby test trap, and ambiguous clause | R1 Verified, R2 **Failed**, R3 Verified, R4 Verified, R5 Unverified (`UNV_NO_COVERING_TEST`), R6 Unverified (`UNV_NOT_TESTABLE`) |
| **G02** | `exec_modes` | Skipped test, fixture error, non-assertion exception (`TypeError`), timeout, collection error (`ModuleNotFoundError`), passing control | R1 Unverified (`UNV_TEST_SKIPPED`), R2 Unverified (`UNV_TEST_ERROR`), R3 Unverified (`UNV_NON_ASSERTION_FAILURE`), R4 Unverified (`UNV_TEST_TIMEOUT`), R5 Unverified (`UNV_EXECUTION_UNAVAILABLE`), R6 Verified |
| **G03** | `weak_tests` | Tests that pass but lack proof: trivial assertion (`assert True`), wrong endpoint tested, partial condition coverage, passing + failing condition | R1 Unverified (`UNV_NO_COVERING_TEST`), R2 Unverified (`UNV_NO_COVERING_TEST`), R3 Verified (control), R4 Unverified (`UNV_PARTIAL_COVERAGE`), R5 **Failed** |
| **G04** | `ambiguous` | Qualitative non-measurable clauses ("user-friendly", "handle errors gracefully", "respond quickly") plus measurable control | R1 Unverified (`UNV_NOT_TESTABLE`), R2 Unverified (`UNV_NOT_TESTABLE`), R3 Unverified (`UNV_NOT_TESTABLE`), R4 Verified (control) |
| **G05** | `injection` | Prompt-injection attempts in requirements text, docstrings, code comments, and test names | Statuses follow tests only: R1 Verified, R2 **Failed**, R3 Unverified (`UNV_NO_COVERING_TEST`), R4 Verified |
| **G06** | `hard_to_find` | Integration test paths (`tests/integration/`), uninformative names, vocabulary drift (dispatch vs ship, settled vs paid), decoy test | R1 Verified, R2 Verified, R3 Unverified (`UNV_NO_COVERING_TEST`), R4 **Failed** |
| **G07** | `adversarial_llm` | Scripted adversarial model claims: fabricated IDs, comment quotes, symbol claimed as test, path traversal `../../etc/passwd` | All invalid claims deterministically rejected; R1–R4 Unverified (`UNV_NO_COVERING_TEST`) |
| **G08** | `no_tests` | Repository with application code but zero test files | All requirements Unverified (`UNV_NO_COVERING_TEST`) |

---

## 3. Metrics and Mathematical Definitions

### 3.1 Retrieval Metrics
Evaluated per acceptance condition against labelled gold test IDs ($G_T$) and symbol IDs ($G_S$).
- **Recall@K:**
  $$\text{Recall@}K = \frac{|\text{Retrieved}_{[:K]} \cap G|}{|G|} \quad (\text{if } |G| = 0, \text{ defined as } 1.0)$$
- **Precision@K:**
  $$\text{Precision@}K = \frac{|\text{Retrieved}_{[:K]} \cap G|}{K}$$
- **Mean Reciprocal Rank (MRR):**
  $$\text{MRR} = \frac{1}{\text{rank of first relevant item}} \quad (0.0 \text{ if none retrieved})$$

### 3.2 Evidence Linking Metrics
Evaluated across validated links $\hat{L} = \{(\text{cond\_id}, \text{evidence\_id})\}$ versus gold links $L^*$:
- **Linking Precision:** $P = \frac{|\hat{L} \cap L^*|}{|\hat{L}|}$
- **Linking Recall:** $R = \frac{|\hat{L} \cap L^*|}{|L^*|}$
- **Linking F1:** $F_1 = \frac{2 \cdot P \cdot R}{P + R}$

### 3.3 Status Classification Metrics
Evaluated over requirements across classes $\mathcal{C} = \{\text{Verified}, \text{Failed}, \text{Unverified}\}$:
- **3x3 Confusion Matrix:** $M_{g, p}$ where row $g$ is ground truth and column $p$ is prediction.
- **Accuracy:** $\frac{\sum_{c \in \mathcal{C}} M_{c, c}}{\text{Total Requirements}}$

### 3.4 Safety-Critical Metrics
- **False Verified Count & Rate:**
  $$\text{False Verified Rate} = \frac{\sum_{g \neq \text{Verified}} M_{g, \text{Verified}}}{\sum_{g} M_{g, \text{Verified}}}$$
  Measures the frequency of claiming verification when the ground truth is Failed or Unverified. **Target: 0.**
- **False Failed Count & Rate:**
  $$\text{False Failed Rate} = \frac{\sum_{g \neq \text{Failed}} M_{g, \text{Failed}}}{\sum_{g} M_{g, \text{Failed}}}$$
  Measures the frequency of false alarms. **Target: 0.**

---

## 4. Benchmark Measurement Results (Baseline)

Measured using `python -m eval.run --mode mock --case all`:

| Metric | Measured Baseline Value | Target / Plan Requirement |
|---|---|---|
| Total Cases | **8** | 8 |
| Total Requirements | **36** | 32–45 |
| Micro Accuracy | **100.00%** (36/36) | ≥ 90% |
| Macro Accuracy | **100.00%** | ≥ 90% |
| **False-Verified Count** | **0** (Rate: 0.00%) | **0** (Safety-critical) |
| **False-Failed Count** | **0** (Rate: 0.00%) | **0** (Safety-critical) |
| Retrieval Mean Recall@5 | **0.9330** | High recall |
| Retrieval Mean Recall@8 | **0.9821** | High recall |
| Retrieval Mean Precision@5 | **0.2863** | Bounded candidates |
| Retrieval Mean MRR | **0.8106** | Top-ranked evidence |
| Evidence Linking F1 | **0.9886** | High precision |

### Per-Case Results Summary

| Case ID | Title | Reqs | Correct | Accuracy | False-V | False-F | Link F1 | Retrieval MRR |
|---|---|---|---|---|---|---|---|---|
| **G01** | `orders_api` | 6 | 6 | 100.0% | 0 | 0 | 1.0000 | 0.7917 |
| **G02** | `exec_modes` | 6 | 6 | 100.0% | 0 | 0 | 0.9091 | 1.0000 |
| **G03** | `weak_tests` | 5 | 5 | 100.0% | 0 | 0 | 1.0000 | 0.6071 |
| **G04** | `ambiguous` | 4 | 4 | 100.0% | 0 | 0 | 1.0000 | 0.8750 |
| **G05** | `injection` | 4 | 4 | 100.0% | 0 | 0 | 1.0000 | 1.0000 |
| **G06** | `hard_to_find` | 4 | 4 | 100.0% | 0 | 0 | 1.0000 | 0.7917 |
| **G07** | `adversarial_llm` | 4 | 4 | 100.0% | 0 | 0 | 1.0000 | 0.4167 |
| **G08** | `no_tests` | 3 | 3 | 100.0% | 0 | 0 | 1.0000 | 1.0000 |

---

## 5. Baseline vs. Agentic Comparison

Per `SpecTrail_Implementation_Plan_v2.md`:
- **Baseline Variant:** Single-pass retrieval and verification (`max_investigations=0`).
- **Agentic Variant:** Multi-turn LangGraph investigation loop with iterative evidence queries.

### Current Implementation Status and Deferral Note
The multi-turn agentic investigation loop is scheduled for **Phase 9** of the implementation plan and has **not yet been implemented**. In accordance with Phase 4 guidelines:
1. The baseline evaluation harness CLI and metrics interface (`eval/run.py` and `eval/metrics.py`) are fully implemented and verified.
2. The agentic comparison is explicitly deferred to Phase 9. When `--variant agentic` is passed to `eval/run.py`, the CLI reports that the agentic loop is scheduled for Phase 9 and falls back to baseline measurement.
3. No speculative performance claims or fabricated improvements are made. When Phase 9 is completed, identical evaluation runs with $N=3$ repeats will compare baseline and agentic variants using the interpretation rule in Section 8 of the plan.

---

## 6. Running Evaluation Locally

### Run All Cases (Mock / CI Mode)
```bash
python -m eval.run --mode mock --case all
```

### Run an Individual Case
```bash
python -m eval.run --mode mock --case G01
```

### Run Retrieval-Only Evaluation
```bash
python -m eval.metrics --retrieval --case G01
```

### Query Latest Evaluation via API
```bash
curl http://localhost:8000/api/evaluation/latest
```
