"""
backend/app/graph/nodes/index_repo.py
======================================
Graph node 2: Unified static repository indexing (multi-language).

Indexes Python files with the existing inspect_repository() so Python
results remain byte-for-byte identical, and indexes non-Python files
(.java, .js, .ts, .tsx, .cpp, .cc, .cxx, .hpp, .h, .hh) by routing each
file to its registered LanguageAdapter and merging the resulting
language-independent IR into the shared RepositoryIndex via ir_to_index.

Unsupported files and parse failures are recorded explicitly as
InspectionWarning entries (never silently dropped). No adapter interferes
with another: each file is handled by exactly one adapter selected by
extension, and EvidenceItem ids are deduplicated (Python path wins on
collision so Python behavior is unchanged).

On success writes:
  - index: RepositoryIndex (Python + non-Python symbols, tests, docs, files)
  - index_warnings: list[dict] — unsupported / partially parsed files
  - indexed_languages: list[str] — languages detected in repo

On failure appends to state["errors"] and sets state["failed_stage"].
"""

from __future__ import annotations

import datetime
import logging
import os
from pathlib import Path
from typing import Any

from backend.app.inspector.ast_inspector import (
    InspectionWarning,
    inspect_repository,
)
from backend.app.lang import get_adapter_registry
from backend.app.lang.ir_to_index import build_file_warnings, merge_ir_into_index
from backend.app.lang.adapter import LanguageAdapter
from backend.app.graph.reliability import (
    JobCancelled,
    PipelineDeadlineExceeded,
    check_deadline_or_cancelled,
    route_on_deadline_or_cancelled,
    parse_file_with_timeout,
    run_with_process_timeout,
    _run_adapter_analysis_worker,
)

logger = logging.getLogger(__name__)

# Per-adapter analysis timeout (seconds). Prevents a pathological file from
# blocking the entire indexing pipeline indefinitely.
ADAPTER_ANALYSIS_TIMEOUT_SECONDS = 60.0

# Extensions handled by language adapters (non-Python). Python (.py) keeps
# the existing inspect_repository() path so results are unchanged.
ADAPTER_EXTENSIONS = {
    ".java", ".js", ".jsx", ".ts", ".tsx",
    ".cpp", ".cc", ".cxx", ".hpp", ".h", ".hh",
}


def _collect_adapter_modules(repo_root: Path, registry) -> tuple[dict[str, Any], list[InspectionWarning]]:
    """Run each registered adapter over the repository; merge into one RepositoryIR.

    Each adapter's analyze_repository() scans the whole repo but only picks up
    files its can_handle() accepts (by extension), so adapters never interfere
    with one another. Python (.py) is excluded here and handled by
    inspect_repository() so Python results remain unchanged.

    Returns (merged_repo_ir, per_file_warnings).
    """
    from backend.app.lang.ir import RepositoryIR

    merged = RepositoryIR(repo_path=str(repo_root), languages=[])
    file_warnings: list[InspectionWarning] = []
    parsed_paths: set[str] = set()

    for adapter in registry.get_adapters_for_extensions(ADAPTER_EXTENSIONS):
        info = adapter.get_language_info()
        try:
            lang_ir = run_with_process_timeout(
                _run_adapter_analysis_worker,
                (adapter.__module__, adapter.__class__.__name__, str(repo_root)),
                timeout_seconds=ADAPTER_ANALYSIS_TIMEOUT_SECONDS,
                error_message=f"Adapter {info.name} timed out after {ADAPTER_ANALYSIS_TIMEOUT_SECONDS}s",
            )
        except TimeoutError as exc:
            logger.warning("Adapter %s timed out: %s", info.name, exc)
            file_warnings.append(InspectionWarning(f"<{info.name}>", f"Adapter timed out: {exc}"))
            continue
        except Exception as exc:
            logger.warning("Adapter %s failed: %s", info.name, exc)
            file_warnings.append(InspectionWarning(f"<{info.name}>", f"Adapter raised: {exc}"))
            continue

        if not lang_ir.modules:
            continue

        merged.languages.append(info.name)
        merged.modules.update(lang_ir.modules)
        merged.functions.update(lang_ir.functions)
        merged.classes.update(lang_ir.classes)
        merged.test_cases.extend(lang_ir.test_cases)
        for path in lang_ir.modules:
            parsed_paths.add(path)

    # Report supported-extension files that no adapter parsed.
    for dirpath, dirnames, filenames in os.walk(repo_root):
        dirnames[:] = [d for d in dirnames if not d.startswith(".")]
        for fn in filenames:
            full_path = Path(dirpath) / fn
            ext = full_path.suffix.lower()
            if ext in ADAPTER_EXTENSIONS:
                rel = full_path.relative_to(repo_root).as_posix()
                if rel not in parsed_paths:
                    file_warnings.append(
                        InspectionWarning(rel, "Supported extension but not parsed by any adapter")
                    )

    return merged, file_warnings


def node_index_repo(state: dict[str, Any]) -> dict[str, Any]:
    """
    Node 2: Build unified repository index.

    Reads:  repo_dir
    Writes: index, index_warnings, indexed_languages, trace_events,
            errors (on failure)
    """
    stage = "index_repo"
    trace_events: list[dict] = []

    trace_events.append({
        "ts": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds"),
        "type": "node_start",
        "stage": stage,
    })

    try:
        # Enforce deadline and cancellation before doing work
        check_deadline_or_cancelled(state, stage)

        repo_dir: Path | None = state.get("repo_dir")
        if not repo_dir:
            raise ValueError("repo_dir is not set in state — ingest must run first")

        # --- Python path (unchanged): inspect_repository handles .py + .md ---
        index = inspect_repository(repo_dir)
        n_symbols = len(index.get_symbols())
        n_tests = len(index.get_tests())
        n_docs = len(index.get_docs())

        # --- Non-Python adapter path ---
        registry = get_adapter_registry()
        merged_ir, adapter_warnings = _collect_adapter_modules(repo_dir, registry)

        # Merge adapter IR into the same RepositoryIndex.
        merge_warnings = merge_ir_into_index(index, merged_ir)

        # Collect file-level warnings (unsupported + parse failures).
        supported_exts = set(registry.get_supported_extensions()) | ADAPTER_EXTENSIONS
        file_warnings = build_file_warnings(merged_ir, supported_exts, repo_dir)

        all_warnings = adapter_warnings + merge_warnings + file_warnings
        index_warnings = [
            {"path": w.path, "message": w.message} for w in all_warnings
        ]

        # Persist warnings on index for downstream visibility.
        try:
            index.warnings.extend(all_warnings)
        except Exception:
            pass

        indexed_languages = sorted(set(merged_ir.languages) | {"python"})
        if adapter_warnings or merge_warnings or file_warnings:
            logger.info(
                "Multi-language index: %d adapter warnings, %d merge warnings, %d file warnings",
                len(adapter_warnings), len(merge_warnings), len(file_warnings),
            )

        n_symbols = len(index.get_symbols())
        n_tests = len(index.get_tests())
        logger.info(
            "Unified index built: %d symbols, %d tests, %d docs, languages=%s",
            n_symbols, n_tests, n_docs, indexed_languages,
        )

        trace_events.append({
            "ts": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds"),
            "type": "node_end",
            "stage": stage,
            "outcome": "success",
            "symbols": n_symbols,
            "tests": n_tests,
            "docs": n_docs,
            "languages": indexed_languages,
            "warnings": len(index_warnings),
        })

        return {
            "index": index,
            "index_warnings": index_warnings,
            "indexed_languages": indexed_languages,
            "trace_events": trace_events,
            "completed_stages": state.get("completed_stages", []) + [stage],
            "errors": [],
        }

    except (PipelineDeadlineExceeded, JobCancelled) as exc:
        logger.warning("Node '%s' %s: %s", stage, type(exc).__name__, exc)
        return route_on_deadline_or_cancelled(state, stage, exc)
    except Exception as exc:
        logger.exception("Node '%s' failed: %s", stage, exc)
        error_record = {
            "ts": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds"),
            "stage": stage,
            "error": str(exc),
            "type": "stage_error",
        }
        trace_events.append(error_record)
        return {
            "failed_stage": stage,
            "errors": [error_record],
            "trace_events": trace_events,
            "completed_stages": state.get("completed_stages", []),
        }
