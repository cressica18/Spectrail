"""
backend/app/pipeline.py
=======================
Deterministic verification pipeline orchestrator.
Coordinates archive ingestion, AST inspection, test runner, evidence linking,
status computation, and structured report synthesis.
"""

from __future__ import annotations

import datetime
import json
import os
import re
import uuid
from pathlib import Path
from typing import Any

from backend.app.ingest.extractor import canonical_tree_hash, safe_extract_zip
from backend.app.ingest.requirements_parser import parse_requirements
from backend.app.inspector.ast_inspector import inspect_repository, RepositoryIndex
from backend.app.limits import JobLimits, DEFAULT_LIMITS
from backend.app.retrieval.linker import link_requirements_to_evidence, validate_proposed_claim
from backend.app.retrieval.retriever import HybridRetriever
from backend.app.sandbox.modes import ExecutionMode, get_configured_exec_mode
from backend.app.sandbox.runner import run_tests
from backend.app.status.engine import (
    compute_condition_status,
    compute_requirement_status,
)
from backend.app.schemas import (
    Condition,
    EvidenceKind,
    JobStage,
    JobStatusResponse,
    ReasonCode,
    RejectedClaim,
    Report,
    ReportSummary,
    Requirement,
    RequirementStatus,
    RequirementVerification,
    TestResults,
    ValidatedLink,
)


# In-memory registry for jobs and partial reports
JOBS_STORE: dict[str, dict[str, Any]] = {}


def link_evidence_deterministically(
    requirements: list[Requirement],
    index: RepositoryIndex,
) -> tuple[list[ValidatedLink], list[RejectedClaim]]:
    """Convenience wrapper delegating to HybridRetriever and link_requirements_to_evidence."""
    retriever = HybridRetriever(index)
    _, v_links, r_claims = link_requirements_to_evidence(requirements, index, retriever)
    return v_links, r_claims


def run_verification_pipeline(
    requirements_text: str | None = None,
    zip_bytes: bytes | None = None,
    job_id: str | None = None,
    exec_mode: ExecutionMode | None = None,
    data_dir: Path | None = None,
    repo_dir_override: Path | None = None,
    limits: JobLimits = DEFAULT_LIMITS,
    proposed_claims: list[dict[str, Any]] | None = None,
    trusted_hashes: set[str] | None = None,
    requirements: list[Requirement] | None = None,
) -> Report:
    """Execute the end-to-end verification pipeline synchronously and save report."""
    job_id = job_id or str(uuid.uuid4())
    exec_mode = exec_mode or get_configured_exec_mode()
    data_dir = data_dir or Path(os.environ.get("SPECTRAIL_DATA_DIR", "data/jobs"))
    job_dir = (data_dir / job_id).resolve()
    job_dir.mkdir(parents=True, exist_ok=True)

    repo_dir = job_dir / "repo"
    out_dir = job_dir / "out"

    # Track job status in store
    JOBS_STORE[job_id] = {
        "stage": JobStage.INDEXING,
        "progress": 0.1,
        "error": None,
        "report": None,
        "trace": [f"[{datetime.datetime.now(datetime.timezone.utc).isoformat()}] Job created. Mode={exec_mode.value}"],
    }

    # 1. Ingestion / Extraction
    if repo_dir_override:
        # Use existing directory directly (e.g. bundled example)
        repo_dir = repo_dir_override
    elif zip_bytes:
        JOBS_STORE[job_id]["trace"].append("Extracting uploaded ZIP archive...")
        safe_extract_zip(zip_bytes, repo_dir, limits=limits)
    else:
        raise ValueError("Either zip_bytes or repo_dir_override must be provided")

    if requirements is None:
        if requirements_text is None:
            raise ValueError("Either requirements or requirements_text must be provided")
        requirements = parse_requirements(requirements_text)
    JOBS_STORE[job_id]["trace"].append(f"Loaded {len(requirements)} requirements.")

    # 2. Static AST Inspection
    JOBS_STORE[job_id]["stage"] = JobStage.INDEXING
    JOBS_STORE[job_id]["progress"] = 0.3
    index = inspect_repository(repo_dir)
    JOBS_STORE[job_id]["trace"].append(
        f"AST Index built: {len(index.get_symbols())} symbols, {len(index.get_tests())} tests, {len(index.get_docs())} docs."
    )

    # 3. Isolated Pytest Execution
    JOBS_STORE[job_id]["stage"] = JobStage.RUNNING_TESTS
    JOBS_STORE[job_id]["progress"] = 0.5
    test_results = run_tests(
        repo_dir=repo_dir,
        out_dir=out_dir,
        mode=exec_mode,
        trusted_hashes=trusted_hashes,
        limits=limits,
    )
    JOBS_STORE[job_id]["trace"].append(
        f"Test execution finished: executed={test_results.executed}, passed={test_results.passed}, failed={test_results.failed}."
    )

    # 4. Evidence Retrieval & Linking (Hybrid BM25 + Structural + Quote Validation)
    JOBS_STORE[job_id]["stage"] = JobStage.LINKING_EVIDENCE
    JOBS_STORE[job_id]["progress"] = 0.7

    retriever = HybridRetriever(index, limits=limits)
    # Per-condition candidate retrieval (Node 4)
    from backend.app.graph.nodes.retrieve import retrieve_candidates
    candidate_sets = retrieve_candidates(requirements, index, retriever=retriever, limits=limits)

    if proposed_claims is not None:
        known_cond_ids = {c.id for req in requirements for c in req.conditions}
        validated_links = []
        rejected_claims = []
        for claim in proposed_claims:
            v_l, r_c = validate_proposed_claim(
                condition_id=claim.get("condition_id", ""),
                evidence_id=claim.get("evidence_id", ""),
                relation=claim.get("relation", "asserts"),
                assertion_quote=claim.get("assertion_quote"),
                index=index,
                known_condition_ids=known_cond_ids,
                proposed_line_range=claim.get("line_range"),
            )
            if v_l:
                validated_links.append(v_l)
            if r_c:
                rejected_claims.append(r_c)
    else:
        candidate_sets, validated_links, rejected_claims = link_requirements_to_evidence(
            requirements=requirements,
            index=index,
            retriever=retriever,
            candidate_sets=candidate_sets,
        )
    JOBS_STORE[job_id]["trace"].append(
        f"Evidence linking: {len(validated_links)} validated links, {len(rejected_claims)} rejected claims."
    )

    # 5. Deterministic Status Computation
    JOBS_STORE[job_id]["stage"] = JobStage.COMPUTING_STATUS
    JOBS_STORE[job_id]["progress"] = 0.9

    links_by_cond: dict[str, list[ValidatedLink]] = {}
    for l in validated_links:
        links_by_cond.setdefault(l.condition_id, []).append(l)

    verified_reqs: list[RequirementVerification] = []
    for req in requirements:
        cond_verifs = []
        for cond in req.conditions:
            cond_links = links_by_cond.get(cond.id, [])
            c_cand = candidate_sets.get(cond.id)
            cand_ids = c_cand.all_candidate_ids if c_cand else []

            c_verif = compute_condition_status(
                condition=cond,
                links=cond_links,
                test_results=test_results,
                is_ambiguous=req.ambiguity_blocked,
            )
            c_verif.candidate_evidence_ids = cand_ids
            cond_verifs.append(c_verif)

        req_verif = compute_requirement_status(req, cond_verifs)
        verified_reqs.append(req_verif)

    # 6. Report Generation
    summary = ReportSummary(
        total_requirements=len(verified_reqs),
        verified_count=sum(1 for r in verified_reqs if r.status == RequirementStatus.VERIFIED),
        failed_count=sum(1 for r in verified_reqs if r.status == RequirementStatus.FAILED),
        unverified_count=sum(1 for r in verified_reqs if r.status == RequirementStatus.UNVERIFIED),
        total_tests=test_results.total,
        tests_passed=test_results.passed,
        tests_failed=test_results.failed,
    )

    report_candidates = {cid: c.all_candidate_ids for cid, c in candidate_sets.items()}

    report = Report(
        job_id=job_id,
        created_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),
        exec_mode=exec_mode.value,
        summary=summary,
        requirements=verified_reqs,
        test_results=test_results,
        evidence_items=list(index.items.values()),
        candidate_sets=report_candidates,
        validated_links=validated_links,
        rejected_claims=rejected_claims,
        limitations=[
            "Verification statuses reflect static AST analysis and sandboxed test execution.",
            "Helper-function assertions outside test functions are not traced.",
            "Untested quality/performance statements remain Unverified.",
        ],
    )

    # Save report to disk and in memory
    report_path = job_dir / "report.json"
    with open(report_path, "w", encoding="utf-8") as f:
        f.write(report.model_dump_json(indent=2))

    JOBS_STORE[job_id]["stage"] = JobStage.COMPLETED
    JOBS_STORE[job_id]["progress"] = 1.0
    JOBS_STORE[job_id]["report"] = report
    JOBS_STORE[job_id]["trace"].append("Verification pipeline completed successfully.")

    return report
